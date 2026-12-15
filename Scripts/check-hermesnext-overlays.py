#!/usr/bin/env python3
"""Verify that all HermesNext build-time overlays applied cleanly before releasing (#116).

Checks:
1. Main customizations report (`hermesnext-customizations.json`) and all 4 auxiliary overlay
   reports (`.hermesnext-stability-report.json`, `.hermesnext-voice-report.json`,
   `.hermesnext-ux-report.json`, `.hermesnext-chat-tools-report.json`) exist and have every
   entry active (no `False`, `None`, empty string, or degraded nested entry).
2. Generated `App/HermesNext/HermesNextBuildManifest.swift` exists and has zero `applied: false` rows.
3. `Scripts/hermesnext_customizations/manifest.py` patch IDs match `Customizations/README.md`
   table IDs bidirectionally.

Pass `--allow-degraded` only for explicit emergency / diagnostic builds.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

AUX_REPORTS = (
    ".hermesnext-stability-report.json",
    ".hermesnext-voice-report.json",
    ".hermesnext-ux-report.json",
    ".hermesnext-chat-tools-report.json",
)


def _check_value(label: str, key: str, value: object, errors: list[str]) -> int:
    if isinstance(value, dict):
        if not value:
            errors.append(f"Empty nested dict in {label}: {key}")
            return 1
        checked = 0
        for sub_key, sub_val in sorted(value.items()):
            checked += _check_value(label, f"{key}.{sub_key}", sub_val, errors)
        return checked
    if isinstance(value, bool):
        if not value:
            errors.append(f"Degraded overlay in {label}: {key} = False")
        return 1
    if isinstance(value, str):
        if not value.strip():
            errors.append(f"Degraded overlay in {label}: {key} is empty")
        return 1
    if value is None:
        errors.append(f"Degraded overlay in {label}: {key} = null")
        return 1
    return 1


def _check_report(path: pathlib.Path, label: str, errors: list[str]) -> int:
    if not path.is_file():
        errors.append(f"Missing overlay report: {label} ({path})")
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"Invalid JSON in {label}: {exc}")
        return 0
    if not isinstance(data, dict) or not data:
        errors.append(f"Empty or non-object overlay report: {label}")
        return 0
    checked = 0
    for key, value in sorted(data.items()):
        checked += _check_value(label, key, value, errors)
    return checked


def _check_manifest_readme_sync(root: pathlib.Path, errors: list[str]) -> int:
    readme_path = root / "Customizations/README.md"
    manifest_py = root / "Scripts/hermesnext_customizations/manifest.py"
    if not readme_path.is_file() or not manifest_py.is_file():
        errors.append("Missing Customizations/README.md or manifest.py")
        return 0
    readme = readme_path.read_text(encoding="utf-8")
    src = manifest_py.read_text(encoding="utf-8")
    try:
        start = src.index("    specs = [", src.index("def write_build_manifest"))
        body = src[start:src.index("    rows = []", start)]
    except ValueError:
        errors.append("Could not locate specs table in manifest.py")
        return 0
    manifest_ids = set(re.findall(r'\("([a-z0-9_]+)",\s*"', body))
    readme_ids = set(re.findall(r"^\|\s*`([a-z0-9_]+)`\s*\|", readme, re.MULTILINE))
    missing_in_readme = sorted(manifest_ids - readme_ids)
    extra_in_readme = sorted(readme_ids - manifest_ids)
    if missing_in_readme:
        errors.append(f"Manifest IDs missing from Customizations/README.md: {', '.join(missing_in_readme)}")
    if extra_in_readme:
        errors.append(f"Customizations/README.md IDs missing from manifest.py: {', '.join(extra_in_readme)}")

    generated_manifest = root / "App/HermesNext/HermesNextBuildManifest.swift"
    if not generated_manifest.is_file():
        errors.append("Missing generated App/HermesNext/HermesNextBuildManifest.swift")
    else:
        gen_text = generated_manifest.read_text(encoding="utf-8")
        if "applied: false" in gen_text:
            degraded = re.findall(r'id:\s*"([^"]+)"[^\n]*applied:\s*false', gen_text)
            errors.append(f"Generated HermesNextBuildManifest.swift contains degraded entries: {', '.join(degraded) or 'unknown'}")
    return len(manifest_ids)


def verify(root: pathlib.Path, customizations_report: pathlib.Path) -> tuple[int, int, list[str]]:
    errors: list[str] = []
    total_flags = 0
    total_flags += _check_report(customizations_report, "hermesnext-customizations.json", errors)
    for name in AUX_REPORTS:
        total_flags += _check_report(root / name, name, errors)
    manifest_count = _check_manifest_readme_sync(root, errors)
    return total_flags, manifest_count, errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify all HermesNext build-time overlays applied cleanly.")
    parser.add_argument("--root", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1])
    parser.add_argument("--customizations", type=pathlib.Path, required=True)
    parser.add_argument("--allow-degraded", action="store_true", help="Warn instead of failing on degraded overlays.")
    args = parser.parse_args()

    total_flags, manifest_count, errors = verify(args.root.resolve(), args.customizations.resolve())
    if errors:
        for err in errors:
            prefix = "::warning::" if args.allow_degraded else "::error::"
            print(f"{prefix}{err}", file=sys.stderr)
        if not args.allow_degraded:
            sys.exit(f"Overlay verification failed ({len(errors)} issue(s)). Pass --allow-degraded only for explicit diagnostic builds.")
        print(f"Overlay verification completed with {len(errors)} warning(s) (--allow-degraded enabled).")
        return

    print(f"Overlay verification passed: {total_flags} overlay checks active, {manifest_count} manifest IDs in sync.")


if __name__ == "__main__":
    main()
