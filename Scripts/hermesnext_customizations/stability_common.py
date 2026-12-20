"""Shared warning helper for HermesNext stability overlays (delegates to common.py, #172)."""
from __future__ import annotations

from .common import warning as _shared_warning


def warning(message: str) -> None:
    _shared_warning(message, prefix="HermesNext stability overlay")
