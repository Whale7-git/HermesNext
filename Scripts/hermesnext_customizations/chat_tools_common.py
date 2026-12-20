"""Shared helpers and component lists for HermesNext chat tools overlays."""
from __future__ import annotations

import sys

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


def _replace_once(text: str, old: str, new: str) -> tuple[str, bool]:
    if old not in text:
        return text, False
    if text.count(old) != 1:
        return text, False
    return text.replace(old, new, 1), True
