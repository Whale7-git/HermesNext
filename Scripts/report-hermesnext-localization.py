#!/usr/bin/env python3
"""Report actual Swift compiler-extracted app & module keys; never auto-translate or publish them."""
import argparse
import json
import pathlib
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[1]


def collect_stringsdata(directory, root=ROOT):
    keys = defaultdict(set)
    parsed = 0
    skipped = []
    if not directory.exists():
        return keys, parsed, skipped
    for path in sorted(directory.rglob("*.stringsdata")):
        try:
            data = json.loads(path.read_text())
            tables = data["tables"]
            if not isinstance(tables, dict):
                raise ValueError("unrecognized compiler table format")
            source = str(data.get("source", path.name))
            prefix = str(root) + "/"
            if source.startswith(prefix):
                source = source[len(prefix):]
            for item in tables.get("Localizable", []):
                key = item.get("key")
                if key:
                    keys[key].add(source)
            parsed += 1
        except (ValueError, KeyError, TypeError, OSError):
            skipped.append(path.name)
    return keys, parsed, skipped


def is_translated(catalog, key):
    item = catalog.get(key, {})
    if item.get("shouldTranslate") is False:
        return False
    return item.get("localizations", {}).get("zh-Hans", {}).get("stringUnit", {}).get("state") == "translated"


def collect_module_inventories(derived_data, catalog, root=ROOT):
    """Inspect .stringsdata emitted for Swift packages and iOS extension targets."""
    intermediates = derived_data / "Build/Intermediates.noindex"
    if not intermediates.exists():
        return {}
    main_app_dir = intermediates / "Hermes.build/Release-iphoneos/Hermes.build"
    grouped = defaultdict(lambda: {"keys": defaultdict(set), "parsed": 0, "skipped": []})

    for path in sorted(intermediates.rglob("*.stringsdata")):
        if main_app_dir in path.parents:
            continue
        rel = path.relative_to(intermediates)
        # Identify target name from *.build path component (e.g. HermesKit.build, HermesWidgets.build)
        target = next((part[:-6] for part in rel.parts if part.endswith(".build") and part != "Hermes.build"), rel.parts[0])
        bucket = grouped[target]
        try:
            data = json.loads(path.read_text())
            tables = data["tables"]
            if not isinstance(tables, dict):
                raise ValueError("unrecognized compiler table format")
            source = str(data.get("source", path.name))
            prefix = str(root) + "/"
            if source.startswith(prefix):
                source = source[len(prefix):]
            for item in tables.get("Localizable", []):
                key = item.get("key")
                if key:
                    bucket["keys"][key].add(source)
            bucket["parsed"] += 1
        except (ValueError, KeyError, TypeError, OSError):
            bucket["skipped"].append(path.name)

    summary = {}
    for target in sorted(grouped):
        bucket = grouped[target]
        keys = bucket["keys"]
        relevant = [k for k in keys if catalog.get(k, {}).get("shouldTranslate") is not False]
        missing = {k: sorted(keys[k]) for k in sorted(relevant) if not is_translated(catalog, k)}
        summary[target] = {
            "parsed_files": bucket["parsed"],
            "unparsed_files": bucket["skipped"],
            "extracted_keys": len(keys),
            "matched_in_main_catalog": sum(is_translated(catalog, k) for k in relevant),
            "missing_in_main_catalog_count": len(missing),
            "missing_in_main_catalog": missing,
        }
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--derived-data", required=True, type=pathlib.Path)
    p.add_argument("--overlay-report", required=True, type=pathlib.Path)
    p.add_argument("--output", required=True, type=pathlib.Path)
    a = p.parse_args()
    overlay = json.loads(a.overlay_report.read_text())
    target = overlay.get("catalog")
    catalog = json.loads((ROOT / target).read_text())["strings"] if target else {}

    # Main iOS app target (backward-compatible top-level summary)
    app_objects = a.derived_data / "Build/Intermediates.noindex/Hermes.build/Release-iphoneos/Hermes.build"
    keys, parsed, skipped = collect_stringsdata(app_objects, ROOT)
    relevant = [key for key in keys if catalog.get(key, {}).get("shouldTranslate") is not False]
    missing = {k: sorted(keys[k]) for k in sorted(relevant) if not is_translated(catalog, k)}

    # Additional Swift package & iOS extension targets (advisory inventory)
    modules = collect_module_inventories(a.derived_data, catalog, ROOT)

    data = {
        "scope": "iOS main app + advisory per-module/extension Swift compiler Localizable tables",
        "status": "ok" if parsed and keys and not skipped else "incomplete",
        "parsed_files": parsed,
        "unparsed_files": skipped,
        "extracted_keys": len(keys),
        "translated_extracted_keys": sum(is_translated(catalog, k) for k in relevant),
        "missing_or_unfinished": missing,
        "catalog_keys_not_seen_in_this_build": sorted(set(catalog) - set(keys)),
        "all_extracted_key_contexts": {k: sorted(v) for k, v in sorted(keys.items())},
        "module_inventories": modules,
        "overlay": overlay,
    }
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    mod_note = ", ".join(f"{name}:{info['matched_in_main_catalog']}/{info['extracted_keys']}" for name, info in modules.items()) or "none"
    print(f"Localization report: {data['status']}; {parsed} main app files; {len(keys)} keys; {len(missing)} missing/unfinished; modules=[{mod_note}] (advisory).")
    if data["status"] != "ok":
        print("::warning::Incomplete compiler localization inventory; do not infer coverage.")


if __name__ == "__main__":
    main()
