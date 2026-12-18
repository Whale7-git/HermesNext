"""Bot model picker and default-model controls build-time overlays."""
import shutil

from .common import patch_atomic, warning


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
