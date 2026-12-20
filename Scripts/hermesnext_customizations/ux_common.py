"""Shared atomic-patch helper for HermesNext UX overlays (delegates to common.py, #172)."""
from __future__ import annotations

from .common import apply_atomic_patches as _shared_apply_atomic_patches
from .common import warning as _shared_warning


def warning(message: str) -> None:
    _shared_warning(message, prefix="HermesNext UX overlay", to_stderr=True)


def _apply_atomic_patches(file_patches, label: str) -> bool:
    return _shared_apply_atomic_patches(file_patches, label, prefix="HermesNext UX overlay", to_stderr=True)
