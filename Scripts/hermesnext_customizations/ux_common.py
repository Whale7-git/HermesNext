"""Shared atomic-patch helper for HermesNext UX overlays."""
import sys


def warning(message):
    print(f"::warning::HermesNext UX overlay: {message}", file=sys.stderr)


def _apply_atomic_patches(file_patches, label):
    """Apply (path, [(expected, replacement), ...]) atomically across one or more files."""
    staged = []
    for path, patches in file_patches:
        if not path.is_file():
            warning(f"{label}: {path.name} missing; keeping upstream")
            return False
        updated = path.read_text()
        for idx, (expected, replacement) in enumerate(patches, start=1):
            if updated.count(expected) != 1:
                warning(f"{label}: anchor #{idx} in {path.name} changed; keeping upstream")
                return False
            updated = updated.replace(expected, replacement, 1)
        staged.append((path, updated))
    for path, content in staged:
        path.write_text(content)
    return True
