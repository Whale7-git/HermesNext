import Foundation
import HermesKit
import SwiftUI

/// Per-Bot default reasoning effort preference stored on-device and applied automatically
/// via `config.set {session_id, key: "reasoning", value}` before Bot Chat turns.
@Observable @MainActor
final class HermesNextBotModelSettings {
    static let shared = HermesNextBotModelSettings()

    private(set) var revision: Int = 0

    private init() {}

    private func storageKey(gatewayID: UUID, botName: String) -> String {
        "hermesnext.bot.effort.\(gatewayID.uuidString).\(botName)"
    }

    func reasoningEffort(gatewayID: UUID, botName: String) -> ReasoningEffort? {
        _ = revision
        guard let raw = UserDefaults.standard.string(forKey: storageKey(gatewayID: gatewayID, botName: botName)),
              !raw.isEmpty else {
            return nil
        }
        return ReasoningEffort(rawValue: raw)
    }

    func setReasoningEffort(_ effort: ReasoningEffort?, gatewayID: UUID, botName: String) {
        let key = storageKey(gatewayID: gatewayID, botName: botName)
        if let effort {
            UserDefaults.standard.set(effort.rawValue, forKey: key)
        } else {
            UserDefaults.standard.removeObject(forKey: key)
        }
        revision &+= 1
    }
}

@MainActor
enum HermesNextBotModelHelpers {
    /// Resolves a Bot's configured profile model and provider from the roster.
    static func profileModel(roster: BotRoster?, botName: String?) -> ModelSelection? {
        guard let botName, let bot = roster?.bot(named: botName),
              let model = bot.model, !model.isEmpty else {
            return nil
        }
        return ModelSelection(provider: bot.provider ?? "", model: model)
    }

    /// The active model for a Bot Chat: explicit session override first, else Bot profile model.
    static func effectiveModel(conversation: ConversationModel, workspace: BotWorkspace?) -> ModelSelection? {
        if let explicit = conversation.model {
            return explicit
        }
        return profileModel(roster: workspace?.roster, botName: conversation.botName)
    }

    /// Human-readable provider display name for a provider slug/alias.
    static func providerDisplayName(_ provider: String?, options: ModelOptions?) -> String? {
        guard let provider, !provider.isEmpty else { return nil }
        if let match = options?.providers.first(where: { $0.matches(provider: provider) }) {
            return match.name
        }
        return provider
    }

    /// Returns all currently loaded conversations for `botName` (main Bot Chat if loaded,
    /// plus any loaded other chats) without lazily instantiating an unopened Bot Chat.
    static func loadedConversations(in roster: BotRoster, for botName: String) -> [ConversationModel] {
        var result: [ConversationModel] = []
        if let main = roster.botConversations[botName] {
            result.append(main)
        }
        for (key, conversation) in roster.loadedChatConversations {
            if BotChats.parse(key: key)?.bot == botName {
                result.append(conversation)
            }
        }
        return result
    }

    /// Persists a Bot's default model/provider via `profiles.configure`.
    static func configureBotDefaultModel(
        roster: BotRoster,
        botName: String,
        selection: ModelSelection,
        confirmExpensive: Bool = false
    ) async throws -> JSONValue {
        var params: [String: JSONValue] = [
            "name": .string(botName),
            "model": .string(selection.model),
            "provider": .string(selection.provider),
        ]
        if confirmExpensive {
            params["confirm_expensive_model"] = .bool(true)
        }
        let result = try await roster.request("profiles.configure", params, timeout: .seconds(60))
        if result["confirm_required"]?.boolValue != true {
            await roster.refresh()
            for conversation in loadedConversations(in: roster, for: botName) {
                conversation.hermesNextClearBotModelOverride()
            }
        }
        return result
    }
}

/// Shared model picker list content, usable either inside a sheet (`HermesNextBotModelPickerSheet`)
/// or pushed onto `BotSheet`'s `NavigationStack` via `NavigationLink`.
struct HermesNextBotModelPickerContent: View {
    let mode: HermesNextBotModelPickerSheet.Mode
    let workspace: BotWorkspace
    let showsCloseButton: Bool
    let onDone: () -> Void

    @State private var query = ""
    @State private var isRefreshing = false
    @State private var isApplying = false
    @State private var errorMessage: String?
    @State private var pendingConfirmation: (selection: ModelSelection, message: String)?
    @State private var pendingConfirmClearsOverride = false

    private var providers: [ModelProvider] {
        workspace.modelOptions?.usableProviders ?? []
    }

    private var currentSelection: ModelSelection? {
        switch mode {
        case .session(let conversation):
            return HermesNextBotModelHelpers.effectiveModel(conversation: conversation, workspace: workspace)
        case .profileDefault(let roster, let botName):
            return HermesNextBotModelHelpers.profileModel(roster: roster, botName: botName)
        }
    }

    private var navigationTitleText: String {
        switch mode {
        case .session:
            return String(localized: "Switch Model")
        case .profileDefault:
            return String(localized: "Default Model")
        }
    }

    private var footerNote: String {
        switch mode {
        case .session:
            return String(localized: "Only affects this conversation. Default settings stay in Edit Bot.")
        case .profileDefault:
            return String(localized: "Saved permanently to this Bot's profile configuration.")
        }
    }

    var body: some View {
        List {
            if let errorMessage {
                Section {
                    Label(errorMessage, systemImage: "xmark.octagon.fill")
                        .foregroundStyle(Theme.danger)
                        .font(.footnote)
                }
            }

            if case .session(let conversation) = mode,
               conversation.model != nil,
               let profileModel = HermesNextBotModelHelpers.profileModel(roster: workspace.roster, botName: conversation.botName) {
                Section {
                    Button {
                        Task {
                            errorMessage = nil
                            isApplying = true
                            if let err = await conversation.hermesNextSwitchBotModel(
                                profileModel,
                                commandEntryID: nil,
                                confirmExpensive: false,
                                showBannerOnError: false
                            ) {
                                errorMessage = err
                                isApplying = false
                            } else if let confirmation = conversation.modelConfirmation, confirmation.selection == profileModel {
                                conversation.modelConfirmation = nil
                                pendingConfirmClearsOverride = true
                                pendingConfirmation = (profileModel, confirmation.message)
                                isApplying = false
                            } else {
                                if conversation.model == profileModel {
                                    conversation.hermesNextClearBotModelOverride()
                                }
                                isApplying = false
                                onDone()
                            }
                        }
                    } label: {
                        HStack(spacing: 10) {
                            Image(systemName: "arrow.uturn.backward.circle")
                                .foregroundStyle(Color.accentColor)
                            VStack(alignment: .leading, spacing: 2) {
                                Text(String(localized: "Reset to Bot Default"))
                                    .foregroundStyle(Theme.primaryText)
                                Text(ModelNames.display(profileModel.model))
                                    .font(.caption)
                                    .foregroundStyle(Theme.secondaryText)
                                    .lineLimit(1)
                            }
                            Spacer()
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .disabled(isApplying)
                }
            }

            if providers.isEmpty {
                Section {
                    Text(String(localized: "No available models reported by this gateway."))
                        .foregroundStyle(Theme.secondaryText)
                }
            } else {
                ForEach(providers) { provider in
                    let models = filteredModels(for: provider)
                    if !models.isEmpty {
                        Section(provider.name) {
                            ForEach(models, id: \.self) { model in
                                let isCurrent = isCurrentModel(model, provider: provider)
                                let unavailable = provider.isUnavailable(model)
                                Button {
                                    select(ModelSelection(provider: provider.slug, model: model))
                                } label: {
                                    HStack(spacing: 10) {
                                        VStack(alignment: .leading, spacing: 2) {
                                            Text(ModelNames.display(model))
                                                .foregroundStyle(unavailable ? Theme.tertiaryText : Theme.primaryText)
                                            Text(subtitle(for: model, provider: provider, isCurrent: isCurrent))
                                                .font(.caption)
                                                .foregroundStyle(Theme.secondaryText)
                                                .lineLimit(1)
                                        }
                                        Spacer()
                                        if isCurrent {
                                            Image(systemName: "checkmark")
                                                .font(.footnote.weight(.semibold))
                                                .foregroundStyle(Color.accentColor)
                                        }
                                    }
                                    .contentShape(Rectangle())
                                }
                                .buttonStyle(.plain)
                                .disabled(unavailable || isApplying)
                            }
                        }
                    }
                }
            }

            Section {
                EmptyView()
            } footer: {
                Text(footerNote)
            }
        }
        #if os(iOS)
        .listStyle(.insetGrouped)
        #endif
        .searchable(text: $query, prompt: Text(String(localized: "Search models")))
        .navigationTitle(navigationTitleText)
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
        .navigationBarBackButtonHidden(!showsCloseButton && isApplying)
        .toolbar {
            if showsCloseButton {
                ToolbarItem(placement: .cancellationAction) {
                    Button(String(localized: "Close")) { onDone() }
                        .disabled(isApplying)
                }
            }
            ToolbarItem(placement: .primaryAction) {
                if isRefreshing || isApplying {
                    ProgressView()
                } else {
                    Button {
                        Task {
                            isRefreshing = true
                            await workspace.loadModelOptions(refresh: true)
                            isRefreshing = false
                        }
                    } label: {
                        Image(systemName: "arrow.clockwise")
                    }
                    .accessibilityLabel(String(localized: "Refresh models"))
                }
            }
        }
        .task {
            if workspace.modelOptions == nil {
                isRefreshing = true
                await workspace.loadModelOptions()
                isRefreshing = false
            }
        }
        .alert(
            String(localized: "Switch to \(ModelNames.display(pendingConfirmation?.selection.model ?? ""))?"),
            isPresented: Binding(
                get: { pendingConfirmation != nil },
                set: { if !$0 { pendingConfirmation = nil } }
            ),
            presenting: pendingConfirmation
        ) { pending in
            Button(String(localized: "Switch")) {
                confirmExpensiveSelection(pending.selection)
            }
            Button(String(localized: "Keep Current Model"), role: .cancel) {
                pendingConfirmClearsOverride = false
            }
        } message: { pending in
            Text(pending.message.isEmpty ? String(localized: "Hermes asks before switching to this model.") : pending.message)
        }
    }

    private func filteredModels(for provider: ModelProvider) -> [String] {
        let needle = query.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        guard !needle.isEmpty else { return provider.models }
        return provider.models.filter { model in
            model.lowercased().contains(needle)
                || ModelNames.display(model).lowercased().contains(needle)
                || provider.name.lowercased().contains(needle)
                || provider.slug.lowercased().contains(needle)
        }
    }

    private func isCurrentModel(_ model: String, provider: ModelProvider) -> Bool {
        guard let current = currentSelection else { return false }
        let modelMatches = current.model == model
            || ModelSelection(provider: provider.slug, model: model).shortName == current.model
        guard modelMatches else { return false }
        return current.provider.isEmpty || provider.matches(provider: current.provider)
    }

    private func subtitle(for model: String, provider: ModelProvider, isCurrent: Bool) -> String {
        var parts: [String] = []
        if isCurrent {
            parts.append(String(localized: "Current"))
        }
        parts.append(model)
        if let price = provider.pricing?[model] {
            if price.free == true {
                parts.append(String(localized: "Free"))
            } else if let input = price.input, let output = price.output {
                parts.append("\(input) / \(output)")
            }
        }
        return parts.joined(separator: " · ")
    }

    private func select(_ selection: ModelSelection) {
        errorMessage = nil
        switch mode {
        case .session(let conversation):
            isApplying = true
            Task {
                if let err = await conversation.hermesNextSwitchBotModel(
                    selection,
                    commandEntryID: nil,
                    confirmExpensive: false,
                    showBannerOnError: false
                ) {
                    errorMessage = err
                    isApplying = false
                } else if let confirmation = conversation.modelConfirmation, confirmation.selection == selection {
                    conversation.modelConfirmation = nil
                    pendingConfirmClearsOverride = false
                    pendingConfirmation = (selection, confirmation.message)
                    isApplying = false
                } else {
                    isApplying = false
                    onDone()
                }
            }
        case .profileDefault(let roster, let botName):
            isApplying = true
            Task {
                do {
                    let result = try await HermesNextBotModelHelpers.configureBotDefaultModel(
                        roster: roster,
                        botName: botName,
                        selection: selection,
                        confirmExpensive: false
                    )
                    if result["confirm_required"]?.boolValue == true {
                        let msg = result["confirm_message"]?.stringValue ?? result["warning"]?.stringValue ?? ""
                        pendingConfirmation = (selection, msg)
                    } else {
                        onDone()
                    }
                } catch {
                    errorMessage = BotRoster.describe(error)
                }
                isApplying = false
            }
        }
    }

    private func confirmExpensiveSelection(_ selection: ModelSelection) {
        let clearOverride = pendingConfirmClearsOverride
        pendingConfirmClearsOverride = false
        switch mode {
        case .session(let conversation):
            isApplying = true
            errorMessage = nil
            Task {
                if let err = await conversation.hermesNextSwitchBotModel(
                    selection,
                    commandEntryID: nil,
                    confirmExpensive: true,
                    showBannerOnError: false
                ) {
                    errorMessage = err
                    isApplying = false
                } else {
                    if clearOverride, conversation.model == selection {
                        conversation.hermesNextClearBotModelOverride()
                    }
                    isApplying = false
                    onDone()
                }
            }
        case .profileDefault(let roster, let botName):
            isApplying = true
            errorMessage = nil
            Task {
                do {
                    _ = try await HermesNextBotModelHelpers.configureBotDefaultModel(
                        roster: roster,
                        botName: botName,
                        selection: selection,
                        confirmExpensive: true
                    )
                    onDone()
                } catch {
                    errorMessage = BotRoster.describe(error)
                }
                isApplying = false
            }
        }
    }
}

/// Model picker sheet for Bot Chat `···` ("Switch Model…").
struct HermesNextBotModelPickerSheet: View {
    enum Mode {
        case session(conversation: ConversationModel)
        case profileDefault(roster: BotRoster, botName: String)
    }

    let mode: Mode
    let workspace: BotWorkspace
    let onDone: () -> Void

    var body: some View {
        NavigationStack {
            HermesNextBotModelPickerContent(
                mode: mode,
                workspace: workspace,
                showsCloseButton: true,
                onDone: onDone
            )
        }
        #if os(iOS)
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.visible)
        #endif
    }
}

private struct HermesNextBotDefaultModelDestination: View {
    let roster: BotRoster
    let botName: String
    let workspace: BotWorkspace

    @Environment(\.dismiss) private var dismiss

    var body: some View {
        HermesNextBotModelPickerContent(
            mode: .profileDefault(roster: roster, botName: botName),
            workspace: workspace,
            showsCloseButton: false
        ) {
            dismiss()
        }
    }
}

/// Edit Bot form section for configuring a Bot's persistent default model (`profiles.configure`)
/// and per-Bot preferred reasoning effort (applied via `config.set` in its Bot Chat).
struct HermesNextBotEditModelSection: View {
    let roster: BotRoster
    let botName: String
    let workspace: BotWorkspace

    @Bindable private var settings = HermesNextBotModelSettings.shared

    private var bot: BotProfile? {
        roster.bot(named: botName)
    }

    private var currentModel: ModelSelection? {
        HermesNextBotModelHelpers.profileModel(roster: roster, botName: botName)
    }

    private var modelDisplayTitle: String {
        if let model = bot?.model, !model.isEmpty {
            return ModelNames.display(model)
        }
        return String(localized: "Gateway default")
    }

    private var providerDisplayTitle: String? {
        HermesNextBotModelHelpers.providerDisplayName(bot?.provider, options: workspace.modelOptions)
    }

    private var offeredEfforts: [ReasoningEffort] {
        ReasoningEffort.offered(declared: workspace.modelOptions?.declaredEfforts(for: currentModel))
    }

    private var effortBinding: Binding<String> {
        Binding(
            get: {
                let declared = workspace.modelOptions?.declaredEfforts(for: currentModel)
                return settings.reasoningEffort(gatewayID: roster.botID, botName: botName)?
                    .clamped(to: declared)?.rawValue ?? "auto"
            },
            set: { raw in
                let effort = raw == "auto" ? nil : ReasoningEffort(rawValue: raw)
                settings.setReasoningEffort(effort, gatewayID: roster.botID, botName: botName)
                for conversation in HermesNextBotModelHelpers.loadedConversations(in: roster, for: botName) where !conversation.isWorking {
                    conversation.reasoningEffort = effort
                }
            }
        )
    }

    var body: some View {
        Section {
            NavigationLink {
                HermesNextBotDefaultModelDestination(
                    roster: roster,
                    botName: botName,
                    workspace: workspace
                )
            } label: {
                HStack {
                    Text(String(localized: "Default Model"))
                        .foregroundStyle(Theme.primaryText)
                    Spacer()
                    VStack(alignment: .trailing, spacing: 2) {
                        Text(modelDisplayTitle)
                            .foregroundStyle(Theme.secondaryText)
                            .lineLimit(1)
                        if let providerDisplayTitle {
                            Text(providerDisplayTitle)
                                .font(.caption)
                                .foregroundStyle(Theme.tertiaryText)
                                .lineLimit(1)
                        }
                    }
                }
                .task {
                    if workspace.modelOptions == nil {
                        await workspace.loadModelOptions()
                    }
                }
            }
            .disabled(!roster.isConnected)

            Picker(String(localized: "Reasoning Effort"), selection: effortBinding) {
                Text(String(localized: "Auto")).tag("auto")
                ForEach(offeredEfforts) { level in
                    Text(ReasoningNames.title(for: level)).tag(level.rawValue)
                }
            }
        } header: {
            Text(String(localized: "Model"))
        } footer: {
            Text(String(localized: "Default model is saved to this Bot's profile. Reasoning effort applies automatically in this Bot's chat."))
        }
    }
}
