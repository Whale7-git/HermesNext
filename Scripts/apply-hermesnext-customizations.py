#!/usr/bin/env python3
"""Apply build-time HermesNext customizations into the disposable CI checkout.

All upstream files stay untouched in Git; modular overlay implementations live
under Scripts/hermesnext_customizations/.
"""
import argparse
import json
import pathlib
import plistlib
import shutil
import sys

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from hermesnext_customizations.auth_and_links import (
    apply_bot_reconnect_refresh,
    apply_url_scheme,
)
from hermesnext_customizations.bot_model_controls import apply_bot_model_controls
from hermesnext_customizations.catalogs import (
    _extract_module_patterns,
    _load_reviewed_catalog,
    _merge_or_write_catalog,
    apply_catalog,
    apply_hermespush_catalog,
    apply_infoplist_catalog,
    apply_notification_content_catalog,
    apply_share_catalog,
    apply_tool_descriptor_localization,
    apply_widgets_catalog,
)
from hermesnext_customizations.common import ROOT, patch, patch_atomic, warning
from hermesnext_customizations.live_activity import apply_local_live_activity
from hermesnext_customizations.manifest import (
    _status_bool,
    apply_about_customizations,
    apply_changelog_overlay,
    write_build_manifest,
)
from hermesnext_customizations.quick_actions_and_console import (
    apply_badge_quick_actions,
    apply_magpie_console,
)
from hermesnext_customizations.ui_overlays import (
    apply_chat_list_style,
    apply_chinese_voice_end_call,
    apply_gateway_order,
    apply_keyboard_send,
    apply_language_entry,
    apply_theme,
    apply_usage_millions,
)


def apply(root):
    catalog = apply_catalog(root)
    hermespush_catalog = apply_hermespush_catalog(root)
    widgets_catalog = apply_widgets_catalog(root)
    notification_content_catalog = apply_notification_content_catalog(root)
    share_catalog = apply_share_catalog(root)
    infoplist_catalog = apply_infoplist_catalog(root)
    plist_path = root / "App/Resources/Info.plist"
    with plist_path.open("rb") as f:
        plist = plistlib.load(f)
    plist["UIPrefersShowingLanguageSettings"] = True
    with plist_path.open("wb") as f:
        plistlib.dump(plist, f, sort_keys=False)
    result = {
        "catalog": catalog,
        "hermespush_catalog": hermespush_catalog,
        "widgets_catalog": widgets_catalog,
        "notification_content_catalog": notification_content_catalog,
        "share_catalog": share_catalog,
        "infoplist_catalog": infoplist_catalog,
        "native_language_settings": True,
        "theme": apply_theme(root),
        "language_entry": apply_language_entry(root),
        "keyboard_send": apply_keyboard_send(root),
        "chat_list_style": apply_chat_list_style(root),
        "gateway_order": apply_gateway_order(root),
        "usage_millions": apply_usage_millions(root),
        "bot_reconnect_refresh": apply_bot_reconnect_refresh(root),
        "url_scheme": apply_url_scheme(root),
        "local_live_activity": apply_local_live_activity(root),
        "tool_descriptor_localization": apply_tool_descriptor_localization(root),
        "chinese_voice_end_call": apply_chinese_voice_end_call(root),
        "magpie_console": apply_magpie_console(root),
        "badge_quick_actions": apply_badge_quick_actions(root),
        "bot_model_controls": apply_bot_model_controls(root),
        "about_customizations": apply_about_customizations(root),
        "changelog_overlay": apply_changelog_overlay(root),
    }
    if result["about_customizations"]:
        result["build_manifest"] = write_build_manifest(root, result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=pathlib.Path)
    args = parser.parse_args()
    result = apply(ROOT)
    print(json.dumps(result, indent=2))
    if args.report:
        args.report.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
