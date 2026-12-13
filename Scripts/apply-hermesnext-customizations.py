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



def apply_bot_model_controls(root):
    """Enable real Bot Chat /model & /reasoning via config.set, Bot menu Switch Model, and Edit Bot Default Model."""
    source = root / "Customizations/Components/HermesNextBotModelControls.swift"
    destination = root / "App/HermesNext/HermesNextBotModelControls.swift"
    files = [
        root / "App/Model/ConversationModel.swift",
        root / "App/Model/SlashCatalog.swift",
        root / "App/Views/Chat/ChatScreen.swift",
        root / "App/Views/Bots/BotSheet.swift",
        root / "App/Model/AppModel.swift",
    ]
    if not source.is_file() or destination.exists() or not all(f.is_file() for f in files):
        warning("bot model controls: component or target file unavailable; keeping upstream")
        return False

    cm_efforts_old = (
        "    var offeredEfforts: [ReasoningEffort] {\n"
        "        ReasoningEffort.offered(declared: workspace?.modelOptions?.declaredEfforts(for: model))\n"
        "    }\n"
        "\n"
        "    /// The level Hermes runs for this chat: the one asked for, brought down to the nearest\n"
        "    /// level the model declares, as Hermes does.\n"
        "    var effectiveEffort: ReasoningEffort? {\n"
        "        reasoningEffort?.clamped(to: workspace?.modelOptions?.declaredEfforts(for: model))\n"
        "    }"
    )
    cm_efforts_new = (
        "    private var hermesNextEffectiveModel: ModelSelection? {\n"
        "        model ?? HermesNextBotModelHelpers.profileModel(roster: roster, botName: botName)\n"
        "    }\n"
        "\n"
        "    var offeredEfforts: [ReasoningEffort] {\n"
        "        ReasoningEffort.offered(declared: workspace?.modelOptions?.declaredEfforts(for: hermesNextEffectiveModel))\n"
        "    }\n"
        "\n"
        "    /// The level Hermes runs for this chat: the one asked for, brought down to the nearest\n"
        "    /// level the model declares, as Hermes does.\n"
        "    var effectiveEffort: ReasoningEffort? {\n"
        "        reasoningEffort?.clamped(to: workspace?.modelOptions?.declaredEfforts(for: hermesNextEffectiveModel))\n"
        "    }"
    )

    cm_init_old = (
        "    init(roster: BotRoster, botName: String, workspace: BotWorkspace?) {\n"
        "        self.workspace = workspace\n"
        "        self.roster = roster\n"
        "        self.botName = botName\n"
        "        self.stableKey = \"bot:\\(botName)\"\n"
    )
    cm_init_new = (
        "    init(roster: BotRoster, botName: String, workspace: BotWorkspace?) {\n"
        "        self.workspace = workspace\n"
        "        self.roster = roster\n"
        "        self.botName = botName\n"
        "        self.stableKey = \"bot:\\(botName)\"\n"
        "        self.reasoningEffort = HermesNextBotModelSettings.shared.reasoningEffort(gatewayID: roster.botID, botName: botName)\n"
    )

    cm_cmd_old = (
        "        case \"model\":\n"
        "            guard hasArgument else { draft = \"/model \"; return }\n"
        "            if let selection = modelSelection(for: argument!) {\n"
        "                pickModel(selection)\n"
        "                appendLocal(.command(CommandEntry(name: name, argument: argument, outcome: .note(String(localized: \"Model changed to \\(ModelNames.display(selection.model))\")))))\n"
        "            } else {\n"
        "                // docs/errors.md §8.6 model.unknown\n"
        "                appendLocal(.command(CommandEntry(name: name, argument: argument, outcome: .failed(.modelUnknown(name: argument!)))))\n"
        "            }\n"
        "            return\n"
        "        case \"reasoning\":\n"
        "            guard hasArgument else { draft = \"/reasoning \"; return }\n"
        "            let wanted = argument!.lowercased()\n"
        "            if let level = ReasoningEffort(rawValue: wanted) ?? ReasoningEffort.allCases.first(where: { ReasoningNames.title(for: $0).lowercased() == wanted }) ?? (wanted == \"off\" ? .off : nil) {\n"
        "                reasoningEffort = level\n"
        "                appendLocal(.command(CommandEntry(name: name, argument: argument, outcome: .note(String(localized: \"Reasoning set to \\(ReasoningNames.title(for: level))\")))))\n"
        "            } else if wanted == \"auto\" {\n"
        "                reasoningEffort = nil\n"
        "                appendLocal(.command(CommandEntry(name: name, argument: argument, outcome: .note(String(localized: \"Reasoning set to Auto\")))))\n"
        "            } else {\n"
        "                // docs/errors.md §8.6 model.reasoningSilent: a value that isn't a level says so.\n"
        "                let levels = [\"auto\", \"off\"] + ReasoningEffort.allCases.filter { $0 != .off }.map(\\.rawValue)\n"
        "                appendLocal(.command(CommandEntry(name: name, argument: argument, outcome: .failed(.reasoningInvalid(value: argument!, levels: levels)))))\n"
        "            }\n"
        "            return"
    )
    cm_cmd_new = (
        "        case \"model\":\n"
        "            guard hasArgument else { draft = \"/model \"; return }\n"
        "            if let selection = modelSelection(for: argument!) {\n"
        "                if isBotChat {\n"
        "                    let entry = CommandEntry(name: name, argument: argument, outcome: .running(nil))\n"
        "                    appendLocal(.command(entry))\n"
        "                    Task { await hermesNextSwitchBotModel(selection, commandEntryID: entry.id) }\n"
        "                } else {\n"
        "                    pickModel(selection)\n"
        "                    appendLocal(.command(CommandEntry(name: name, argument: argument, outcome: .note(String(localized: \"Model changed to \\(ModelNames.display(selection.model))\")))))\n"
        "                }\n"
        "            } else {\n"
        "                // docs/errors.md §8.6 model.unknown\n"
        "                appendLocal(.command(CommandEntry(name: name, argument: argument, outcome: .failed(.modelUnknown(name: argument!)))))\n"
        "            }\n"
        "            return\n"
        "        case \"reasoning\":\n"
        "            guard hasArgument else { draft = \"/reasoning \"; return }\n"
        "            let wanted = argument!.lowercased()\n"
        "            if let level = ReasoningEffort(rawValue: wanted) ?? ReasoningEffort.allCases.first(where: { ReasoningNames.title(for: $0).lowercased() == wanted }) ?? (wanted == \"off\" ? .off : nil) {\n"
        "                if isBotChat {\n"
        "                    let entry = CommandEntry(name: name, argument: argument, outcome: .running(nil))\n"
        "                    appendLocal(.command(entry))\n"
        "                    Task { await hermesNextSwitchBotReasoning(level, commandEntryID: entry.id) }\n"
        "                } else {\n"
        "                    reasoningEffort = level\n"
        "                    appendLocal(.command(CommandEntry(name: name, argument: argument, outcome: .note(String(localized: \"Reasoning set to \\(ReasoningNames.title(for: level))\")))))\n"
        "                }\n"
        "            } else if wanted == \"auto\" {\n"
        "                if isBotChat {\n"
        "                    let entry = CommandEntry(name: name, argument: argument, outcome: .running(nil))\n"
        "                    appendLocal(.command(entry))\n"
        "                    Task { await hermesNextSwitchBotReasoning(nil, commandEntryID: entry.id) }\n"
        "                } else {\n"
        "                    reasoningEffort = nil\n"
        "                    appendLocal(.command(CommandEntry(name: name, argument: argument, outcome: .note(String(localized: \"Reasoning set to Auto\")))))\n"
        "                }\n"
        "            } else {\n"
        "                // docs/errors.md §8.6 model.reasoningSilent: a value that isn't a level says so.\n"
        "                let levels = [\"auto\", \"off\"] + ReasoningEffort.allCases.filter { $0 != .off }.map(\\.rawValue)\n"
        "                appendLocal(.command(CommandEntry(name: name, argument: argument, outcome: .failed(.reasoningInvalid(value: argument!, levels: levels)))))\n"
        "            }\n"
        "            return"
    )

    cm_turn_old = (
        "                if !isBotChat {\n"
        "                    await applyRunSettings(runtime: runtime, roster: roster)\n"
        "                }\n"
    )
    cm_turn_new = (
        "                if !isBotChat {\n"
        "                    await applyRunSettings(runtime: runtime, roster: roster)\n"
        "                } else {\n"
        "                    await hermesNextApplyBotRunSettings(runtime: runtime, roster: roster)\n"
        "                }\n"
    )

    cm_methods_anchor = "    func pickModel(_ selection: ModelSelection?) {\n"
    cm_methods_new = (
        "    /// Apply explicit Bot Chat model/reasoning overrides over the gateway socket without\n"
        "    /// clobbering the Bot's profile default when no session override was picked.\n"
        "    private func hermesNextApplyBotRunSettings(runtime: String, roster: BotRoster) async {\n"
        "        let previous = appliedRunSettings\n"
        "        var applied = previous ?? RunSettings(model: nil, effort: nil)\n"
        "        var notApplied: [(setting: String, error: any Error)] = []\n"
        "        if let model, model != previous?.model {\n"
        "            let modelValue = model.provider.isEmpty ? model.model : \"\\(model.model) --provider \\(model.provider)\"\n"
        "            var result: JSONValue?\n"
        "            do {\n"
        "                result = try await roster.request(\"config.set\", [\n"
        "                    \"session_id\": .string(runtime), \"key\": .string(\"model\"),\n"
        "                    \"value\": .string(modelValue),\n"
        "                ])\n"
        "                if result?[\"confirm_required\"]?.boolValue == true {\n"
        "                    let message = result?[\"confirm_message\"]?.stringValue ?? result?[\"warning\"]?.stringValue ?? \"\"\n"
        "                    modelConfirmation = ModelConfirmation(selection: model, message: message)\n"
        "                    self.model = previous?.model\n"
        "                    applied.model = previous?.model\n"
        "                } else {\n"
        "                    applied.model = model\n"
        "                }\n"
        "            } catch {\n"
        "                notApplied.append((model.shortName, error))\n"
        "                applied.model = previous?.model\n"
        "            }\n"
        "        }\n"
        "        if let desiredEffort = effectiveEffort, desiredEffort != previous?.effort {\n"
        "            do {\n"
        "                _ = try await roster.request(\"config.set\", [\n"
        "                    \"session_id\": .string(runtime), \"key\": .string(\"reasoning\"), \"value\": .string(desiredEffort.rawValue),\n"
        "                ])\n"
        "                applied.effort = desiredEffort\n"
        "            } catch {\n"
        "                notApplied.append((String(localized: \"\\(desiredEffort == .off ? \"off\" : desiredEffort.rawValue) reasoning\"), error))\n"
        "                applied.effort = previous?.effort\n"
        "            }\n"
        "        } else if effectiveEffort == nil, previous?.effort != nil {\n"
        "            do {\n"
        "                _ = try await roster.request(\"config.set\", [\n"
        "                    \"session_id\": .string(runtime), \"key\": .string(\"reasoning\"), \"value\": .string(\"auto\"),\n"
        "                ])\n"
        "                applied.effort = nil\n"
        "            } catch {\n"
        "                notApplied.append((String(localized: \"auto reasoning\"), error))\n"
        "                applied.effort = previous?.effort\n"
        "            }\n"
        "        }\n"
        "        appliedRunSettings = applied\n"
        "        if let first = notApplied.first {\n"
        "            showBanner(Problem.runSettingNotApplied(first.setting, cause: problem(first.error, .backend)).withoutButtons)\n"
        "        }\n"
        "    }\n"
        "\n"
        "    /// Immediately applies a session-level model switch for a Bot Chat via `config.set`.\n"
        "    /// Returns an error description if the switch failed, or `nil` on success / confirmation-required.\n"
        "    @discardableResult\n"
        "    func hermesNextSwitchBotModel(_ selection: ModelSelection, commandEntryID: String? = nil, confirmExpensive: Bool = false, showBannerOnError: Bool = true) async -> String? {\n"
        "        guard let roster = gatewayRoster else {\n"
        "            let err = Problem.runSettingNotApplied(selection.shortName, cause: problem(GatewaySocket.Failure.notConnected, .backend))\n"
        "            if let id = commandEntryID {\n"
        "                updateCommand(id) { $0.outcome = .failed(err) }\n"
        "            } else if showBannerOnError {\n"
        "                showBanner(err.withoutButtons)\n"
        "            }\n"
        "            return err.message\n"
        "        }\n"
        "        let modelValue = selection.provider.isEmpty ? selection.model : \"\\(selection.model) --provider \\(selection.provider)\"\n"
        "        do {\n"
        "            let runtime = try await ensureRuntime()\n"
        "            var params: [String: JSONValue] = [\n"
        "                \"session_id\": .string(runtime), \"key\": .string(\"model\"),\n"
        "                \"value\": .string(modelValue),\n"
        "            ]\n"
        "            if confirmExpensive {\n"
        "                params[\"confirm_expensive_model\"] = .bool(true)\n"
        "            }\n"
        "            let result = try await roster.request(\"config.set\", params)\n"
        "            if result[\"confirm_required\"]?.boolValue == true {\n"
        "                let message = result[\"confirm_message\"]?.stringValue ?? result[\"warning\"]?.stringValue ?? \"\"\n"
        "                modelConfirmation = ModelConfirmation(selection: selection, message: message)\n"
        "                if let id = commandEntryID {\n"
        "                    updateCommand(id) { $0.outcome = .note(String(localized: \"Confirmation required for \\(ModelNames.display(selection.model))\")) }\n"
        "                }\n"
        "                return nil\n"
        "            }\n"
        "            pickModel(selection)\n"
        "            appliedRunSettings = RunSettings(model: selection, effort: appliedRunSettings?.effort)\n"
        "            modelFollow.sent(selection)\n"
        "            let note = String(localized: \"Model changed to \\(ModelNames.display(selection.model))\")\n"
        "            if let id = commandEntryID {\n"
        "                updateCommand(id) { $0.outcome = .note(note) }\n"
        "            } else {\n"
        "                appendLocal(.command(CommandEntry(name: \"model\", argument: modelValue, outcome: .note(note))))\n"
        "            }\n"
        "            return nil\n"
        "        } catch {\n"
        "            let err = Problem.runSettingNotApplied(selection.shortName, cause: problem(error, .backend))\n"
        "            if let id = commandEntryID {\n"
        "                updateCommand(id) { $0.outcome = .failed(err) }\n"
        "            } else if showBannerOnError {\n"
        "                showBanner(err.withoutButtons)\n"
        "            }\n"
        "            return err.message\n"
        "        }\n"
        "    }\n"
        "\n"
        "    /// Clears any session-level model override so a Bot Chat follows its BotProfile default again.\n"
        "    func hermesNextClearBotModelOverride() {\n"
        "        model = nil\n"
        "        appliedRunSettings = RunSettings(model: nil, effort: appliedRunSettings?.effort)\n"
        "        modelFollow.sent(nil)\n"
        "    }\n"
        "\n"
        "    /// Immediately applies a session-level reasoning effort change (including Auto) for a Bot Chat via `config.set`.\n"
        "    func hermesNextSwitchBotReasoning(_ level: ReasoningEffort?, commandEntryID: String? = nil) async {\n"
        "        let wireValue = level?.rawValue ?? \"auto\"\n"
        "        let setting: String = if let level {\n"
        "            String(localized: \"\\(level == .off ? \"off\" : level.rawValue) reasoning\")\n"
        "        } else {\n"
        "            String(localized: \"auto reasoning\")\n"
        "        }\n"
        "        guard let roster = gatewayRoster else {\n"
        "            let err = Problem.runSettingNotApplied(setting, cause: problem(GatewaySocket.Failure.notConnected, .backend))\n"
        "            if let id = commandEntryID {\n"
        "                updateCommand(id) { $0.outcome = .failed(err) }\n"
        "            } else {\n"
        "                showBanner(err.withoutButtons)\n"
        "            }\n"
        "            return\n"
        "        }\n"
        "        do {\n"
        "            let runtime = try await ensureRuntime()\n"
        "            _ = try await roster.request(\"config.set\", [\n"
        "                \"session_id\": .string(runtime), \"key\": .string(\"reasoning\"), \"value\": .string(wireValue),\n"
        "            ])\n"
        "            reasoningEffort = level\n"
        "            appliedRunSettings = RunSettings(model: appliedRunSettings?.model, effort: effectiveEffort)\n"
        "            if let botName {\n"
        "                HermesNextBotModelSettings.shared.setReasoningEffort(level, gatewayID: roster.botID, botName: botName)\n"
        "            }\n"
        "            if let id = commandEntryID {\n"
        "                let note = level.map { String(localized: \"Reasoning set to \\(ReasoningNames.title(for: $0))\") }\n"
        "                    ?? String(localized: \"Reasoning set to Auto\")\n"
        "                updateCommand(id) { $0.outcome = .note(note) }\n"
        "            }\n"
        "        } catch {\n"
        "            let err = Problem.runSettingNotApplied(setting, cause: problem(error, .backend))\n"
        "            if let id = commandEntryID {\n"
        "                updateCommand(id) { $0.outcome = .failed(err) }\n"
        "            } else {\n"
        "                showBanner(err.withoutButtons)\n"
        "            }\n"
        "        }\n"
        "    }\n\n"
        + cm_methods_anchor
    )

    patches = [
        (
            root / "App/Model/ConversationModel.swift",
            [
                (cm_efforts_old, cm_efforts_new),
                (cm_init_old, cm_init_new),
                (cm_cmd_old, cm_cmd_new),
                (cm_turn_old, cm_turn_new),
                (cm_methods_anchor, cm_methods_new),
            ],
        ),
        (
            root / "App/Model/SlashCatalog.swift",
            [
                (
                    "            let current = conversation.model ?? defaults\n",
                    "            let current = conversation.model\n"
                    "                ?? HermesNextBotModelHelpers.profileModel(roster: workspace.roster, botName: conversation.botName)\n"
                    "                ?? defaults\n",
                ),
            ],
        ),
        (
            root / "App/Views/Chat/ChatScreen.swift",
            [
                (
                    "    @State private var botCardsLayerFrame: CGRect = .zero\n",
                    "    @State private var botCardsLayerFrame: CGRect = .zero\n"
                    "    @State private var hermesNextShowsBotModelPicker = false\n",
                ),
                (
                    "        .restartWarning($conversation.pendingRestart)\n",
                    "        .restartWarning($conversation.pendingRestart)\n"
                    "        .sheet(isPresented: $hermesNextShowsBotModelPicker) {\n"
                    "            HermesNextBotModelPickerSheet(\n"
                    "                mode: .session(conversation: conversation),\n"
                    "                workspace: workspace\n"
                    "            ) {\n"
                    "                hermesNextShowsBotModelPicker = false\n"
                    "            }\n"
                    "        }\n",
                ),
                (
                    "                if conversation.inspector.offersOpenScreen {\n"
                    "                    Button(\"Open Screen\", systemImage: InspectorTab.Kind.screen.symbol) {\n"
                    "                        conversation.inspector.open(.screen)\n"
                    "                    }\n"
                    "                }\n",
                    "                if conversation.inspector.offersOpenScreen {\n"
                    "                    Button(\"Open Screen\", systemImage: InspectorTab.Kind.screen.symbol) {\n"
                    "                        conversation.inspector.open(.screen)\n"
                    "                    }\n"
                    "                }\n"
                    "                Button(\"Switch Model…\", systemImage: \"cpu\") {\n"
                    "                    hermesNextShowsBotModelPicker = true\n"
                    "                }\n"
                    "                .disabled(conversation.isWorking || conversation.isBotTurnOpen || conversation.hermesNextIsCompacting)\n",
                ),
            ],
        ),
        (
            root / "App/Views/Bots/BotSheet.swift",
            [
                (
                    "                // Edit Bot → What <Bot> Remembers (`editBot`): the Bot's own memory.\n",
                    "                if let editingName, let workspace {\n"
                    "                    HermesNextBotEditModelSection(roster: roster, botName: editingName, workspace: workspace)\n"
                    "                }\n"
                    "                // Edit Bot → What <Bot> Remembers (`editBot`): the Bot's own memory.\n",
                ),
            ],
        ),
        (
            root / "App/Model/AppModel.swift",
            [
                (
                    '        let inspectorKeys = ["inspector.pins.\\(botID.uuidString)", "inspector.tabs.\\(botID.uuidString)."]',
                    '        let inspectorKeys = ["inspector.pins.\\(botID.uuidString)", "inspector.tabs.\\(botID.uuidString).", "hermesnext.bot.effort.\\(botID.uuidString).", "hermesnext.queuePaused.gw-\\(botID.uuidString)-", "hermesnext.queuePaused.bot-\\(botID.uuidString)-"]',
                ),
            ],
        ),
    ]

    staged = []
    for path, file_patches in patches:
        content = path.read_text(encoding="utf-8")
        for expected, replacement in file_patches:
            if content.count(expected) != 1:
                warning(f"bot model controls: anchor changed in {path.relative_to(root)}; keeping upstream")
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
        "bot_model_controls": apply_bot_model_controls(root),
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
