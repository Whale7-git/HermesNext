#!/usr/bin/env python3
"""Build-time UX overlays for HermesNext (keeps upstream Git tree untouched)."""
import argparse
import json
import pathlib
import shutil
import sys

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from hermesnext_customizations import forwarded_queue, image_ownership, waiting_queue_migration
from hermesnext_customizations.ux_common import _apply_atomic_patches, warning
from hermesnext_customizations.ux_composer_attachments import (
    apply_composer_attachment_send_race,
    apply_photo_video_attachment,
)
from hermesnext_customizations.ux_misc import (
    apply_apps_and_tools_cancel_fix,
    apply_bot_chat_title_uitest_fix,
    apply_code_block_wrap_toggle,
    apply_persist_inbox_show,
    apply_relative_time_localization,
    apply_session_branch_omit_messages_fix,
)
from hermesnext_customizations.ux_plugin_survey import apply_plugin_survey_resilience
from hermesnext_customizations.ux_queue_persistence import (
    apply_edit_queued_draft_restore,
    apply_gateway_scoped_queue_key,
    apply_persist_queue_paused,
    apply_queue_store_safe_write,
)

ROOT = pathlib.Path(__file__).resolve().parents[1]


def apply_waiting_queue_migration(root):
    paths = [(root / "App/Model/FollowUps.swift", waiting_queue_migration.transform_store),
             (root / "App/Model/ConversationModel.swift", waiting_queue_migration.transform_conversation),
             (root / "App/Model/BotWorkspace.swift", waiting_queue_migration.transform_workspace)]
    patches = []
    try:
        for path, transform in paths:
            before = path.read_text()
            patches.append((path, [(before, transform(before))]))
    except (OSError, ValueError) as error:
        warning(f"waiting queue migration: {error}; refusing a partial migration patch")
        return False
    return _apply_atomic_patches(patches, "waiting queue migration")


def apply_bot_image_ownership(root):
    """#97: show a bubble's photos only when its stored message is known, and never re-send another's."""
    try:
        staged = image_ownership.transform(root)
    except (OSError, ValueError) as error:
        warning(f"bot image ownership: {error}; refusing a partial patch")
        return False
    source = image_ownership.component_source(root)
    target = image_ownership.component_target(root)
    if not source.is_file():
        warning("bot image ownership: component missing; keeping upstream previews")
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    for path, content in staged.items():
        path.write_text(content)
    return True


def apply_bot_forwarded_queue(root):
    """#101: keep gateway-forwarded Bot messages out of single-slot GatewayHeldQueue drop logic."""
    try:
        staged = forwarded_queue.transform(root)
    except (OSError, ValueError) as error:
        warning(f"bot forwarded queue: {error}; refusing a partial patch")
        return False
    source = forwarded_queue.component_source(root)
    target = forwarded_queue.component_target(root)
    if not source.is_file():
        warning("bot forwarded queue: component missing; keeping upstream queue")
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    for path, content in staged.items():
        path.write_text(content)
    return True


def apply(root):
    result = {
        "apps_and_tools_cancel_fix": apply_apps_and_tools_cancel_fix(root),
        "relative_time_localization": apply_relative_time_localization(root),
        "session_branch_omit_messages_fix": apply_session_branch_omit_messages_fix(root),
        "composer_attachment_send_race": apply_composer_attachment_send_race(root),
        "edit_queued_draft_restore": apply_edit_queued_draft_restore(root),
        "gateway_scoped_queue_key": apply_gateway_scoped_queue_key(root),
        "persist_queue_paused": apply_persist_queue_paused(root),
        "queue_store_safe_write": apply_queue_store_safe_write(root),
        "bot_image_ownership": apply_bot_image_ownership(root),
        "bot_forwarded_queue": apply_bot_forwarded_queue(root),
        "plugin_survey_resilience": apply_plugin_survey_resilience(root),
        "bot_chat_title_uitest_fix": apply_bot_chat_title_uitest_fix(root),
        "persist_inbox_show": apply_persist_inbox_show(root),
        "code_block_wrap_toggle": apply_code_block_wrap_toggle(root),
        "photo_video_attachment": apply_photo_video_attachment(root),
    }
    result["waiting_queue_migration"] = (
        result["queue_store_safe_write"] and result["gateway_scoped_queue_key"]
        and apply_waiting_queue_migration(root)
    )
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=pathlib.Path)
    args = parser.parse_args()
    result = apply(ROOT)
    print(json.dumps(result))
    if args.report:
        args.report.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
