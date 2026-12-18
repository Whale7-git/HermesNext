"""Magpie WebView console and badge quick-action build-time overlays."""
import plistlib
import shutil

from .common import patch, patch_atomic, warning


def apply_magpie_console(root):
    """Install Magpie WebView console + native read-only quota components and allow plain HTTP inside WKWebView."""
    source = root / "Customizations/Components/HermesNextMagpieConsole.swift"
    quota_source = root / "Customizations/Components/HermesNextMagpieQuota.swift"
    plist_path = root / "App/Resources/Info.plist"
    if not source.is_file() or not quota_source.is_file() or not plist_path.is_file():
        warning("magpie console component or Info.plist unavailable; keeping upstream")
        return False
    destination = root / "App/HermesNext/HermesNextMagpieConsole.swift"
    quota_destination = root / "App/HermesNext/HermesNextMagpieQuota.swift"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    shutil.copyfile(quota_source, quota_destination)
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
                    "        .task(id: TalkCenter.shared.widgetRequest) {\n",
                    "        #if os(iOS) && HERMES_PUSH\n"
                    "        .task(id: quickActionScene.request) { await openBotShortcut(quickActionScene.request) }\n"
                    "        .task(id: quickActionScene.badgeRequest) {\n"
                    "            guard let req = quickActionScene.badgeRequest else { return }\n"
                    "            await HermesNextBadgeQuickActions.open(req, app: app, windowID: router.windowID, currentGatewayID: gatewayID)\n"
                    "            quickActionScene.badgeRequest = nil\n"
                    "        }\n"
                    "        .task(id: TalkCenter.shared.widgetRequest) {\n",
                ),
            ],
        ),
        (
            root / "Push/App/PushCenter.swift",
            [
                (
                    "        do {\n"
                    "            try await UNUserNotificationCenter.current().setBadgeCount(badge)\n"
                    "            badgeTracker.didApply(badge, generation: generation)\n"
                    "        } catch {\n"
                    "            // Allow retry on the next reconciliation; badges stay quiet (§15.5).\n"
                    "            badgeTracker.didFail()\n"
                    "            Self.logQuiet(\"badge\", error)\n"
                    "        }\n"
                    "        #else\n",
                    "        do {\n"
                    "            try await UNUserNotificationCenter.current().setBadgeCount(badge)\n"
                    "            badgeTracker.didApply(badge, generation: generation)\n"
                    "        } catch {\n"
                    "            // Allow retry on the next reconciliation; badges stay quiet (§15.5).\n"
                    "            badgeTracker.didFail()\n"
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
