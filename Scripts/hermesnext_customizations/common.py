"""Shared helpers for HermesNext build-time customizations."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]


def warning(message):
    print("::warning::HermesNext UI overlay: " + message)


def patch(root, path, expected, replacement, name):
    target = root / path
    if not target.is_file():
        warning(f"{name}: source missing; keeping upstream")
        return False
    text = target.read_text()
    if text.count(expected) != 1:
        warning(f"{name}: anchor changed; keeping upstream")
        return False
    target.write_text(text.replace(expected, replacement, 1))
    return True


def patch_atomic(root, path, patches, name):
    target = root / path
    if not target.is_file():
        warning(f"{name}: source missing; keeping upstream")
        return False
    text = target.read_text()
    if any(text.count(expected) != 1 for expected, _ in patches):
        warning(f"{name}: anchor changed; keeping upstream")
        return False
    for expected, replacement in patches:
        text = text.replace(expected, replacement, 1)
    target.write_text(text)
    return True
