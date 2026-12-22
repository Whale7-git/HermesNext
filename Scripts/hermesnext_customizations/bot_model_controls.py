"""Bot model picker and default-model controls build-time overlays."""
import shutil

from .common import patch_atomic, warning


def apply_bot_model_controls(root):
    """Keep immediate Bot Chat controls while delegating the wire protocol and per-turn settings to upstream."""
    source = root / "Customizations/Components/HermesNextBotModelControls.swift"
    destination = root / "App/HermesNext/HermesNextBotModelControls.swift"
    files = [
        root / "App/Model/ConversationModel.swift",
        root / "App/Model/SlashCatalog.swift",
        root / "App/Views/Chat/ChatScreen.swift",
        root / "App/Views/Bots/BotSheet.swift",
        root / "App/Model/AppModel.swift",
        root / "App/Views/Chat/ModelPicker.swift",
    ]
    if not source.is_file() or destination.exists() or not all(f.is_file() for f in files):
        warning("bot model controls: component or target file unavailable; keeping upstream")
        return False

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

    cm_methods_anchor = "    func pickModel(_ selection: ModelSelection?) {\n"
    cm_methods_new = (
        "    /// Immediately applies a session-level model switch for a Bot Chat via the upstream session protocol.\n"
        "    /// Returns an error description if the switch failed, or `nil` on success / confirmation-required.\n"
        "    @discardableResult\n"
        "    func hermesNextSwitchBotModel(_ selection: ModelSelection, commandEntryID: String? = nil, confirmExpensive: Bool = false, confirmToken: String? = nil, showBannerOnError: Bool = true) async -> String? {\n"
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
        "            let result = try await sendSessionModelChange(\n"
        "                runtime: runtime, roster: roster, selection: selection,\n"
        "                confirmToken: confirmToken, confirmExpensive: confirmExpensive\n"
        "            )\n"
        "            if result[\"confirm_required\"]?.boolValue == true || result[\"status\"]?.stringValue == \"confirmation_required\" {\n"
        "                let message = result[\"confirm_message\"]?.stringValue ?? result[\"warning\"]?.stringValue ?? \"\"\n"
        "                modelConfirmation = ModelConfirmation(selection: selection, message: message, confirmToken: result[\"confirm\"]?.stringValue)\n"
        "                if let id = commandEntryID {\n"
        "                    updateCommand(id) { $0.outcome = .note(String(localized: \"Confirmation required for \\(ModelNames.display(selection.model))\")) }\n"
        "                }\n"
        "                return nil\n"
        "            }\n"
        "            pickModel(selection)\n"
        "            // A model switch resets server reasoning; the next turn must apply it again.\n"
        "            appliedRunSettings = RunSettings(model: selection, effort: nil)\n"
        "            modelFollow.sent(selection)\n"
        "            lastTurnModelSelection = selection\n"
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
        "        pickModel(nil)\n"
        "        // Keep the last applied model so upstream can reset a live session on its next turn.\n"
        "    }\n"
        "\n"
        "    /// Immediately applies a session-level reasoning effort change (including Auto) for a Bot Chat via the upstream session protocol.\n"
        "    func hermesNextSwitchBotReasoning(_ level: ReasoningEffort?, commandEntryID: String? = nil) async {\n"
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
        "            if let level {\n"
        "                let value = level.clamped(to: workspace?.modelOptions?.declaredEfforts(for: model ?? effectiveBaselineModel))\n"
        "                let call = SessionWire.reasoningConfig(sessionID: runtime, value: value.rawValue, profile: gatewayProfile)\n"
        "                _ = try await roster.request(call.method, call.params)\n"
        "            } else if try await roster.sessionAuthority() {\n"
        "                let call = SessionWire.reasoningConfig(sessionID: runtime, value: \"reset\", profile: gatewayProfile)\n"
        "                _ = try await roster.request(call.method, call.params)\n"
        "            } else {\n"
        "                _ = try await sendSessionModelChange(runtime: runtime, roster: roster, selection: model, confirmExpensive: true)\n"
        "            }\n"
        "            reasoningEffort = level\n"
        "            appliedRunSettings = RunSettings(model: appliedRunSettings?.model, effort: effectiveEffort)\n"
        "            if let botName {\n"
        "                HermesNextBotModelSettings.shared.setReasoningEffort(level, gatewayID: roster.botID, botName: botName)\n"
        "                for conv in HermesNextBotModelHelpers.loadedConversations(in: roster, for: botName) where conv !== self && !conv.isWorking {\n"
        "                    conv.reasoningEffort = level\n"
        "                }\n"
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
        "    }\n"
        "\n"
        + cm_methods_anchor
    )

    patches = [
        (
            root / "App/Model/ConversationModel.swift",
            [
                (cm_cmd_old, cm_cmd_new),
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
                    "    @State private var cardsFrames = BotCardsFrames()\n",
                    "    @State private var cardsFrames = BotCardsFrames()\n"
                    "    @State private var hermesNextShowsBotModelPicker = false\n",
                ),
                (
                    "        .modifier(ChatAlerts(conversation: conversation, roster: roster))\n",
                    "        .modifier(ChatAlerts(conversation: conversation, roster: roster))\n"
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
                    "                if conversation.offersOpenScreen {\n"
                    "                    Button(\"Open Screen\", systemImage: InspectorTab.Kind.screen.symbol) {\n"
                    "                        conversation.inspector.open(.screen)\n"
                    "                    }\n"
                    "                }\n",
                    "                if conversation.offersOpenScreen {\n"
                    "                    Button(\"Open Screen\", systemImage: InspectorTab.Kind.screen.symbol) {\n"
                    "                        conversation.inspector.open(.screen)\n"
                    "                    }\n"
                    "                }\n"
                    "                Button(\"Switch Model…\", systemImage: \"cpu\") {\n"
                    "                    hermesNextShowsBotModelPicker = true\n"
                    "                }\n"
                    + (
                        "                .disabled(conversation.isWorking || conversation.isBotTurnOpen || conversation.hermesNextIsCompacting)\n"
                        if (root / "App/Model/ConversationModel.swift").is_file()
                        and "hermesNextIsCompacting" in (root / "App/Model/ConversationModel.swift").read_text(encoding="utf-8")
                        else "                .disabled(conversation.isWorking || conversation.isBotTurnOpen)\n"
                    ),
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
            root / "App/Views/Composer/ComposerView.swift",
            [
                (
                    "    private func resolveModelAnchor() -> ComposerModelAnchorResolver.Resolved {\n"
                    "        let _ = botDefaultsRevision",
                    "    private func resolveModelAnchor() -> ComposerModelAnchorResolver.Resolved {\n"
                    "        let _ = botDefaultsRevision\n"
                    "        let _ = HermesNextBotModelSettings.shared.revision",
                ),
            ],
        ),
        (
            root / "App/Views/Chat/ModelPicker.swift",
            [
                ("        UserDefaults.standard.string(forKey: effortKey(gateway: gateway, bot: bot)).flatMap(ReasoningEffort.init(rawValue:))", "        let defaults = UserDefaults.standard\n        let key = effortKey(gateway: gateway, bot: bot)\n        let legacy = \"hermesnext.bot.effort.\\(gateway.uuidString).\\(bot)\"\n        if let current = defaults.string(forKey: key) {\n            defaults.removeObject(forKey: legacy)\n            return ReasoningEffort(rawValue: current)\n        }\n        guard let raw = defaults.string(forKey: legacy) else { return nil }\n        let value = ReasoningEffort(rawValue: raw)\n        if let value { defaults.set(value.rawValue, forKey: key) }\n        defaults.removeObject(forKey: legacy)\n        return value"),
                ("        let defaults = UserDefaults.standard\n        if let effort {", "        let defaults = UserDefaults.standard\n        defaults.removeObject(forKey: \"hermesnext.bot.effort.\\(gateway.uuidString).\\(bot)\")\n        if let effort {"),
            ],
        ),
        (
            root / "App/Model/AppModel.swift",
            [
                (
                    '        let inspectorKeys = ["inspector.pins.\\(botID.uuidString)", "inspector.tabs.\\(botID.uuidString)."]',
                    '        let inspectorKeys = ["inspector.pins.\\(botID.uuidString)", "inspector.tabs.\\(botID.uuidString).", "hermesnext.bot.effort.\\(botID.uuidString).", "botEffort.\\(botID.uuidString).", "hermesnext.queuePaused.gw-\\(botID.uuidString)-", "hermesnext.queuePaused.bot-\\(botID.uuidString)-"]',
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
