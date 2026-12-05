#!/usr/bin/env python3
"""Report actual Swift compiler-extracted app keys; never auto-translate or publish them."""
import argparse
import json
import pathlib
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[1]

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--derived-data", required=True, type=pathlib.Path)
    p.add_argument("--overlay-report", required=True, type=pathlib.Path)
    p.add_argument("--output", required=True, type=pathlib.Path)
    a = p.parse_args()
    overlay = json.loads(a.overlay_report.read_text())
    target = overlay.get("catalog")
    catalog = json.loads((ROOT / target).read_text())["strings"] if target else {}
    # Exclude package, extension and test targets; their catalogs have separate scopes.
    app_objects = a.derived_data / "Build/Intermediates.noindex/Hermes.build/Release-iphoneos/Hermes.build"
    keys = defaultdict(set)
    parsed = 0
    skipped = []
    for path in sorted(app_objects.rglob("*.stringsdata")):
        try:
            data = json.loads(path.read_text())
            tables = data["tables"]
            if not isinstance(tables, dict):
                raise ValueError("unrecognized compiler table format")
            source = str(data.get("source", path.name))
            if source.startswith(str(ROOT) + "/"):
                source = source[len(str(ROOT))+1:]
            for item in tables.get("Localizable", []):
                key = item["key"]
                if key:
                    keys[key].add(source)
            parsed += 1
        except (ValueError, KeyError, TypeError, OSError):
            skipped.append(path.name)
    def translated(key):
        item = catalog.get(key, {})
        if item.get("shouldTranslate") is False:
            return False
        return item.get("localizations", {}).get("zh-Hans", {}).get("stringUnit", {}).get("state") == "translated"
    relevant = [key for key in keys if catalog.get(key, {}).get("shouldTranslate") is not False]
    missing = {k: sorted(keys[k]) for k in sorted(relevant) if not translated(k)}
    data = {
        "scope": "iOS main app Swift compiler Localizable table only; not whole-product coverage",
        "status": "ok" if parsed and keys and not skipped else "incomplete",
        "parsed_files": parsed, "unparsed_files": skipped,
        "extracted_keys": len(keys),
        "translated_extracted_keys": sum(translated(k) for k in relevant),
        "missing_or_unfinished": missing,
        "catalog_keys_not_seen_in_this_build": sorted(set(catalog) - set(keys)),
        "all_extracted_key_contexts": {k: sorted(v) for k, v in sorted(keys.items())},
        "overlay": overlay,
    }
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(f"Localization report: {data['status']}; {parsed} compiler files; {len(keys)} keys; {len(missing)} missing/unfinished (advisory).")
    if data["status"] != "ok":
        print("::warning::Incomplete compiler localization inventory; do not infer coverage.")

if __name__ == "__main__":
    main()
