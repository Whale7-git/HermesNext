"""Shared helpers and component lists for HermesNext chat tools overlays (#172)."""
from __future__ import annotations

import sys

from .common import replace_once as _replace_once

COMPONENT_FILES = [
    "HermesNextChatTools.swift",
    "HermesNextContextUsage.swift",
    "HermesNextQuestionsOutline.swift",
    "HermesNextMessageExport.swift",
    "HermesNextBotCompaction.swift",
]
SHARED_COMPONENT_FILES = [
    "HermesNextMagpieConsole.swift",
    "HermesNextMagpieQuota.swift",
    "HermesNextPureLogic.swift",
]


def _warn(feature: str, detail: str) -> None:
    print(f"::warning title=HermesNext {feature} skipped::{detail}", file=sys.stderr)


__all__ = ["COMPONENT_FILES", "SHARED_COMPONENT_FILES", "_warn", "_replace_once"]
