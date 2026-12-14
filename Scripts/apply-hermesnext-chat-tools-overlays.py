#!/usr/bin/env python3
"""Apply HermesNext build-time chat tools overlays (1.0.39: #70, #71, #72).

All edits happen strictly at build time in the disposable workspace; upstream
source files stay pristine in Git. Each feature is atomically degradable and
compile-time decoupled so partial rollback never breaks the remaining features.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import sys

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from hermesnext_customizations.bot_compaction import apply_bot_compact_single_flight
from hermesnext_customizations.chat_tools_common import (
    COMPONENT_FILES,
    SHARED_COMPONENT_FILES,
    _replace_once,
    _warn,
)
from hermesnext_customizations.chat_tools_outline_and_context import (
    apply_chat_context_usage,
    apply_chat_questions_outline,
)
from hermesnext_customizations.chat_tools_shell import (
    apply_chat_message_export,
    apply_chat_screen_shell,
)


def _copy_components(root: pathlib.Path) -> bool:
    src_dir = root / "Customizations/Components"
    dst_dir = root / "App/HermesNext"
    all_files = COMPONENT_FILES + SHARED_COMPONENT_FILES
    for name in all_files:
        if not (src_dir / name).is_file():
            _warn("chat_tools_components", f"Missing component file: {name}")
            return False
    dst_dir.mkdir(parents=True, exist_ok=True)
    for name in all_files:
        shutil.copyfile(src_dir / name, dst_dir / name)
    return True


def _remove_components(root: pathlib.Path) -> None:
    dst_dir = root / "App/HermesNext"
    for name in COMPONENT_FILES:
        p = dst_dir / name
        if p.is_file():
            p.unlink()


def apply_all(root: pathlib.Path) -> dict[str, bool]:
    ctx_ok, ctx_backup = apply_chat_context_usage(root)
    outline_ok, outline_backup = apply_chat_questions_outline(root)
    export_ok, export_backup = apply_chat_message_export(root)
    # #98 builds on #70's state: without it there is no single-flight flag to guard with.
    if ctx_ok:
        compact_ok, compact_backup = apply_bot_compact_single_flight(root)
    else:
        compact_ok, compact_backup = False, {}

    if ctx_ok or outline_ok or export_ok:
        if not _copy_components(root):
            for backup in (compact_backup, export_backup, outline_backup, ctx_backup):
                for path, content in backup.items():
                    path.write_text(content, encoding="utf-8")
            _remove_components(root)
            return {
                "chat_context_usage": False,
                "bot_compact_single_flight": False,
                "chat_questions_outline": False,
                "chat_message_export": False,
            }

        shell_ok = apply_chat_screen_shell(
            root,
            ctx_ok=ctx_ok,
            outline_ok=outline_ok,
            export_ok=export_ok,
        )
        if not shell_ok:
            for backup in (compact_backup, export_backup, outline_backup, ctx_backup):
                for path, content in backup.items():
                    path.write_text(content, encoding="utf-8")
            _remove_components(root)
            return {
                "chat_context_usage": False,
                "bot_compact_single_flight": False,
                "chat_questions_outline": False,
                "chat_message_export": False,
            }
    else:
        _remove_components(root)

    return {
        "chat_context_usage": ctx_ok,
        "bot_compact_single_flight": compact_ok,
        "chat_questions_outline": outline_ok,
        "chat_message_export": export_ok,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply HermesNext chat tools overlays.")
    parser.add_argument("--root", default=str(pathlib.Path(__file__).resolve().parents[1]))
    parser.add_argument("--report", default="")
    args = parser.parse_args()

    root = pathlib.Path(args.root).resolve()
    report = apply_all(root)
    if args.report:
        pathlib.Path(args.report).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
