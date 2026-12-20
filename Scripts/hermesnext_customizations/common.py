"""Shared atomic-patch and warning helpers for HermesNext build-time overlays (#172)."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]


def warning(message: str, prefix: str = "HermesNext UI overlay", *, to_stderr: bool = False) -> None:
    stream = sys.stderr if to_stderr else sys.stdout
    print(f"::warning::{prefix}: {message}", file=stream)


def replace_once(text: str, old: str, new: str) -> tuple[str, bool]:
    if old not in text or text.count(old) != 1:
        return text, False
    return text.replace(old, new, 1), True


def apply_atomic_patches(
    file_patches: list[tuple[pathlib.Path, list[tuple[str, str]]]],
    label: str,
    prefix: str = "HermesNext overlay",
    *,
    to_stderr: bool = False,
) -> bool:
    """Apply (path, [(expected, replacement), ...]) atomically across one or more files."""
    staged: list[tuple[pathlib.Path, str]] = []
    for path, patches in file_patches:
        if not path.is_file():
            warning(f"{label}: {path.name} missing; keeping upstream", prefix=prefix, to_stderr=to_stderr)
            return False
        updated = path.read_text(encoding="utf-8")
        for idx, (expected, replacement) in enumerate(patches, start=1):
            if updated.count(expected) != 1:
                warning(f"{label}: anchor #{idx} in {path.name} changed; keeping upstream", prefix=prefix, to_stderr=to_stderr)
                return False
            updated = updated.replace(expected, replacement, 1)
        staged.append((path, updated))
    for path, content in staged:
        path.write_text(content, encoding="utf-8")
    return True


def patch(root: pathlib.Path, path: str, expected: str, replacement: str, name: str) -> bool:
    return apply_atomic_patches([(root / path, [(expected, replacement)])], name, prefix="HermesNext UI overlay")


def patch_atomic(root: pathlib.Path, path: str, patches: list[tuple[str, str]], name: str) -> bool:
    return apply_atomic_patches([(root / path, patches)], name, prefix="HermesNext UI overlay")
