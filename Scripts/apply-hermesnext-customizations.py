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
from hermesnext_customizations.catalogs import (
    _extract_module_patterns,
    _load_reviewed_catalog,
    _merge_or_write_catalog,
    apply_catalog,
    apply_hermespush_catalog,
    apply_infoplist_catalog,
    apply_notification_content_catalog,
    apply_tool_descriptor_localization,
    apply_widgets_catalog,
)
from hermesnext_customizations.common import ROOT, patch, patch_atomic, warning
from hermesnext_customizations.live_activity import apply_local_live_activity
from hermesnext_customizations.manifest import (
    _status_bool,
    apply_about_customizations,
    write_build_manifest,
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


def apply_magpie_console(root):
    """Install Magpie WebView console component and allow plain HTTP inside WKWebView."""
    source = root / "Customizations/Components/HermesNextMagpieConsole.swift"
    plist_path = root / "App/Resources/Info.plist"
    if not source.is_file() or not plist_path.is_file():
        warning("magpie console component or Info.plist unavailable; keeping upstream")
        return False
    destination = root / "App/HermesNext/HermesNextMagpieConsole.swift"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    with plist_path.open("rb") as f:
        plist = plistlib.load(f)
    ats = plist.get("NSAppTransportSecurity")
    if not isinstance(ats, dict):
        ats = {}
    ats["NSAllowsArbitraryLoadsInWebContent"] = True
    plist["NSAppTransportSecurity"] = ats
    with plist_path.open("wb") as f:
        plistlib.dump(plist, f, sort_keys=False)
    return True


def apply_badge_quick_actions(root):
    """Pin up to 2 Needs-You / Unread badge chats to the top of iOS Home Screen quick actions."""
    source = root / "Customizations/Components/HermesNextBadgeQuickActions.swift"
    destination = root / "App/HermesNext/HermesNextBadgeQuickActions.swift"
    files = [
        root / "App/Model/BotQuickActions.swift",
        root / "App/HermesApp.swift",
        root / "App/Views/RootView.swift",
        root / "Push/App/PushCenter.swift",
    ]
    if not source.is_file() or destination.exists() or not all(f.is_file() for f in files):
        warning("badge quick actions: component or target file unavailable; keeping upstream")
        return False

    patches = [
        (
            root / "App/Model/BotQuickActions.swift",
            [
                (
                    "final class BotQuickActionSceneDelegate: NSObject, UIWindowSceneDelegate, ObservableObject {\n"
                    "    @Published var request: BotShortcutRequest?\n",
                    "final class BotQuickActionSceneDelegate: NSObject, UIWindowSceneDelegate, ObservableObject {\n"
                    "    @Published var request: BotShortcutRequest?\n"
                    "    @Published var badgeRequest: HermesNextBadgeShortcutRequest?\n",
                ),
                (
                    "    private func take(_ item: UIApplicationShortcutItem) -> Bool {\n"
                    "        guard let target = BotQuickActions.target(for: item) else { return false }\n",
                    "    private func take(_ item: UIApplicationShortcutItem) -> Bool {\n"
                    "        if let badge = HermesNextBadgeQuickActions.parse(item) {\n"
                    "            badgeRequest = badge\n"
                    "            return true\n"
                    "        }\n"
                    "        guard let target = BotQuickActions.target(for: item) else { return false }\n",
                ),
            ],
        ),
        (
            root / "App/HermesApp.swift",
            [
                (
                    "        .onChange(of: model.botMessageShortcuts, initial: true) { _, shortcuts in\n"
                    "            BotQuickActions.publish(shortcuts)\n"
                    "        }\n",
                    "        .onChange(of: model.botMessageShortcuts, initial: true) { _, shortcuts in\n"
                    "            HermesNextBadgeQuickActions.publish(botShortcuts: shortcuts, from: model)\n"
                    "        }\n",
                ),
                (
                    "        .onChange(of: scenePhase) { _, phase in\n"
                    "            if phase == .background { model.didEnterBackground() }\n",
                    "        .onChange(of: scenePhase) { _, phase in\n"
                    "            if phase == .background { model.didEnterBackground() }\n"
                    "            #if os(iOS)\n"
                    "            HermesNextBadgeQuickActions.publish(botShortcuts: model.botMessageShortcuts, from: model)\n"
                    "            #endif\n",
                ),
            ],
        ),
        (
            root / "App/Views/RootView.swift",
            [
                (
                    "        #if os(iOS) && HERMES_PUSH\n"
                    "        .task(id: quickActionScene.request) { await openBotShortcut(quickActionScene.request) }\n"
                    "        #endif\n",
                    "        #if os(iOS) && HERMES_PUSH\n"
                    "        .task(id: quickActionScene.request) { await openBotShortcut(quickActionScene.request) }\n"
                    "        .task(id: quickActionScene.badgeRequest) {\n"
                    "            guard let req = quickActionScene.badgeRequest else { return }\n"
                    "            await HermesNextBadgeQuickActions.open(req, app: app, windowID: router.windowID, currentGatewayID: gatewayID)\n"
                    "            quickActionScene.badgeRequest = nil\n"
                    "        }\n"
                    "        #endif\n",
                ),
            ],
        ),
        (
            root / "Push/App/PushCenter.swift",
            [
                (
                    "        #if os(iOS)\n"
                    "        do {\n"
                    "            try await UNUserNotificationCenter.current().setBadgeCount(shared.badge)\n"
                    "        } catch {\n"
                    "            // The next notice sets the badge itself; badges stay quiet (§15.5).\n"
                    "            Self.logQuiet(\"badge\", error)\n"
                    "        }\n"
                    "        #else\n",
                    "        #if os(iOS)\n"
                    "        do {\n"
                    "            try await UNUserNotificationCenter.current().setBadgeCount(shared.badge)\n"
                    "        } catch {\n"
                    "            // The next notice sets the badge itself; badges stay quiet (§15.5).\n"
                    "            Self.logQuiet(\"badge\", error)\n"
                    "        }\n"
                    "        if let model {\n"
                    "            HermesNextBadgeQuickActions.publish(botShortcuts: model.botMessageShortcuts, from: model)\n"
                    "        }\n"
                    "        #else\n",
                ),
            ],
        ),
    ]

    staged = []
    for path, file_patches in patches:
        content = path.read_text(encoding="utf-8")
        for expected, replacement in file_patches:
            if content.count(expected) != 1:
                warning(f"badge quick actions: anchor changed in {path.relative_to(root)}; keeping upstream")
                return False
            content = content.replace(expected, replacement, 1)
        staged.append((path, content))

    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    for path, content in staged:
        path.write_text(content, encoding="utf-8")
    return True


def apply(root):
    catalog = apply_catalog(root)
    hermespush_catalog = apply_hermespush_catalog(root)
    widgets_catalog = apply_widgets_catalog(root)
    notification_content_catalog = apply_notification_content_catalog(root)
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
        "about_customizations": apply_about_customizations(root),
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
