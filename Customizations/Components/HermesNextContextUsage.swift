import HermesKit
import SwiftUI

nonisolated struct HermesNextContextCategory: Identifiable, Hashable, Sendable {
    let id: String
    let label: String
    let tokens: Int
    let estimated: Bool
}

nonisolated struct HermesNextContextBreakdown: Sendable {
    let contextUsed: Int?
    let contextMax: Int?
    let contextPercent: Double?
    let contextSource: String?
    let contextEstimated: Bool
    let estimatedTotal: Int?
    let categories: [HermesNextContextCategory]

    var remainingTokens: Int? {
        guard let used = contextUsed, let max = contextMax, max > 0 else { return nil }
        return HermesNextPureLogic.remainingTokens(used: used, max: max)
    }

    var effectivePercent: Double? {
        if let pct = contextPercent { return Swift.min(Swift.max(pct, 0), 100) }
        guard let used = contextUsed, let max = contextMax, max > 0 else { return nil }
        return Swift.min(Swift.max(Double(used) / Double(max) * 100.0, 0), 100)
    }

    var categoryDenominator: Int {
        if let total = estimatedTotal, total > 0 { return total }
        let sum = categories.reduce(0) { $0 + Swift.max(0, $1.tokens) }
        return Swift.max(sum, 1)
    }

    var denominatorIsEstimatedTotal: Bool {
        if let total = estimatedTotal, total > 0 { return true }
        return false
    }

    static func parse(_ json: JSONValue) -> HermesNextContextBreakdown {
        let used = intValue(json["context_used"]) ?? intValue(json["used_tokens"]) ?? intValue(json["used"])
        let maxVal = intValue(json["context_max"]) ?? intValue(json["max_tokens"]) ?? intValue(json["limit"])
        let pct = doubleValue(json["context_percent"]) ?? doubleValue(json["percent"])
        let source = json["context_source"]?.stringValue ?? json["source"]?.stringValue
        let estimated = boolValue(json["context_estimated"]) ?? true
        let estTotal = intValue(json["estimated_total"]) ?? intValue(json["categories_total"])

        var items: [HermesNextContextCategory] = []
        if case .array(let rawCategories)? = json["categories"] {
            for (idx, entry) in rawCategories.enumerated() {
                let id = entry["id"]?.stringValue ?? entry["key"]?.stringValue ?? "cat-\(idx)"
                let label = entry["label"]?.stringValue ?? entry["name"]?.stringValue ?? id
                let tokens = intValue(entry["tokens"]) ?? intValue(entry["value"]) ?? 0
                let catEstimated = boolValue(entry["estimated"]) ?? estimated
                items.append(HermesNextContextCategory(
                    id: id,
                    label: label,
                    tokens: Swift.max(0, tokens),
                    estimated: catEstimated
                ))
            }
        }
        return HermesNextContextBreakdown(
            contextUsed: used,
            contextMax: maxVal,
            contextPercent: pct,
            contextSource: source,
            contextEstimated: estimated,
            estimatedTotal: estTotal,
            categories: items
        )
    }

    private static func intValue(_ value: JSONValue?) -> Int? {
        guard let value else { return nil }
        switch value {
        case .number(let n): return Int(n.rounded())
        case .string(let s): return Int(s)
        default: return nil
        }
    }

    private static func doubleValue(_ value: JSONValue?) -> Double? {
        guard let value else { return nil }
        switch value {
        case .number(let n): return n
        case .string(let s): return Double(s)
        default: return nil
        }
    }

    private static func boolValue(_ value: JSONValue?) -> Bool? {
        guard let value else { return nil }
        if case .bool(let b) = value { return b }
        return nil
    }
}

enum HermesNextContextFormatters {
    static func tokens(_ count: Int) -> String {
        HermesNextPureLogic.formatTokens(count)
    }

    static func percent(_ value: Double) -> String {
        HermesNextPureLogic.formatPercent(value)
    }

    /// Resolves the effective model name for a chat (explicit session override first, else BotProfile default).
    static func effectiveModelName(for conversation: ConversationModel) -> String? {
        if let explicit = conversation.model?.model, !explicit.isEmpty {
            return explicit
        }
        if let botName = conversation.botName,
           let profileModel = conversation.workspace?.roster?.bot(named: botName)?.model,
           !profileModel.isEmpty {
            return profileModel
        }
        return nil
    }

    /// Returns context window usage preferring turns matching the current model (allowing provider-prefix
    /// and versioned-alias equivalence, #114), falling back to the latest turn with context usage rather
    /// than hiding the ring on opaque aliases; never substitutes cumulative totalTokens.
    static func latestContextUsage(in conversation: ConversationModel) -> TokenUsage? {
        let currentModel = effectiveModelName(for: conversation)
        var latestAny: TokenUsage?
        for item in conversation.rows.reversed() {
            guard case .assistant(let turn) = item, let usage = turn.usage else { continue }
            guard usage.contextUsed != nil || usage.contextPercent != nil else { continue }
            if latestAny == nil { latestAny = usage }
            if let currentModel, let usageModel = usage.model, !usageModel.isEmpty,
               !HermesNextPureLogic.modelsMatch(usageModel, currentModel) {
                continue
            }
            return usage
        }
        return latestAny
    }

    static func ringPercent(for usage: TokenUsage?) -> Double? {
        guard let usage else { return nil }
        if let pct = usage.contextPercent { return Swift.min(Swift.max(pct, 0), 100) }
        if let used = usage.contextUsed, let max = usage.contextMax, max > 0 {
            return Swift.min(Swift.max(Double(used) / Double(max) * 100.0, 0), 100)
        }
        return nil
    }

    static func ringColor(for percent: Double) -> Color {
        if percent >= 92 { return Theme.danger }
        if percent >= 80 { return .orange }
        return .accentColor
    }

    static func localizedCategoryLabel(_ category: HermesNextContextCategory) -> String {
        let key = category.id.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let labelKey = category.label.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        switch key {
        case "system", "system_prompt", "instructions":
            return String(localized: "System Prompt")
        case "tools", "tool_definitions", "tool_schemas":
            return String(localized: "Tool Definitions")
        case "tool_results", "tool_outputs":
            return String(localized: "Tool Results")
        case "memory", "memories":
            return String(localized: "Memory")
        case "skills":
            return String(localized: "Skills")
        case "messages", "history", "conversation", "chat_history":
            return String(localized: "Conversation")
        case "user", "user_messages":
            return String(localized: "User Messages")
        case "assistant", "assistant_messages":
            return String(localized: "Assistant Messages")
        case "files", "attachments", "media":
            return String(localized: "Attachments")
        case "summary", "compaction", "compaction_summary":
            return String(localized: "Compaction Summary")
        case "other", "misc":
            return String(localized: "Other")
        default:
            switch labelKey {
            case "system", "system prompt", "instructions":
                return String(localized: "System Prompt")
            case "tools", "tool definitions":
                return String(localized: "Tool Definitions")
            case "tool results", "tool outputs":
                return String(localized: "Tool Results")
            case "memory", "memories":
                return String(localized: "Memory")
            case "skills":
                return String(localized: "Skills")
            case "messages", "history", "conversation", "chat history":
                return String(localized: "Conversation")
            case "user", "user messages":
                return String(localized: "User Messages")
            case "assistant", "assistant messages":
                return String(localized: "Assistant Messages")
            case "files", "attachments", "media":
                return String(localized: "Attachments")
            case "summary", "compaction", "compaction summary":
                return String(localized: "Compaction Summary")
            case "other", "misc":
                return String(localized: "Other")
            default:
                return category.label
            }
        }
    }

    static func localizedContextSource(_ source: String) -> String {
        switch source.trimmingCharacters(in: .whitespacesAndNewlines).lowercased() {
        case "api", "provider", "usage", "provider_usage":
            return String(localized: "Provider Usage")
        case "tokenizer", "tiktoken", "exact":
            return String(localized: "Tokenizer")
        case "estimate", "estimated", "heuristic":
            return String(localized: "Estimated")
        case "gateway", "runtime", "session":
            return String(localized: "Gateway Live")
        default:
            return source
        }
    }
}

@MainActor
@Observable
final class HermesNextContextUsageStore {
    static let shared = HermesNextContextUsageStore()

    struct Snapshot {
        let percent: Double
        let assistantTurnCount: Int
        let completedCommandCount: Int
    }

    private var snapshots: [String: Snapshot] = [:]
    private var compactionGenerations: [String: Int] = [:]
    private var compactingScopes: Set<String> = []

    func compactionStarted(for conversation: ConversationModel) -> String? {
        guard let key = cacheKey(for: conversation) else { return nil }
        compactingScopes.insert(key)
        invalidate(key)
        return key
    }

    func compactionEnded(_ original: String?, for conversation: ConversationModel) {
        let current = cacheKey(for: conversation)
        for key in Set([original, current].compactMap { $0 }) {
            compactingScopes.remove(key)
            invalidate(key)
        }
    }

    private func invalidate(_ key: String) {
        snapshots.removeValue(forKey: key)
        let prefix = key + "|"
        attemptedTokens = attemptedTokens.filter { !$0.hasPrefix(prefix) }
        compactionGenerations[key, default: 0] += 1
    }

    func freshness(for conversation: ConversationModel) -> Int {
        guard let key = cacheKey(for: conversation) else { return 0 }
        return compactionGenerations[key, default: 0]
    }

    func isCompacting(_ conversation: ConversationModel) -> Bool {
        guard let key = cacheKey(for: conversation) else { return false }
        return compactingScopes.contains(key)
    }
    @ObservationIgnored private var inFlightTokens: Set<String> = []
    @ObservationIgnored private var attemptedTokens: Set<String> = []

    private init() {}

    func record(_ breakdown: HermesNextContextBreakdown, for conversation: ConversationModel) {
        guard !isCompacting(conversation), let percent = breakdown.effectivePercent, let key = cacheKey(for: conversation) else { return }
        snapshots[key] = Snapshot(
            percent: percent,
            assistantTurnCount: assistantTurnCount(in: conversation),
            completedCommandCount: completedCommandCount(in: conversation)
        )
    }

    func syncedPercent(for conversation: ConversationModel) -> Double? {
        guard let key = cacheKey(for: conversation), let snapshot = snapshots[key] else { return nil }
        guard snapshot.assistantTurnCount == assistantTurnCount(in: conversation),
              snapshot.completedCommandCount == completedCommandCount(in: conversation) else { return nil }
        return snapshot.percent
    }

    func prefetchIfNeeded(for conversation: ConversationModel) async {
        guard !conversation.isWorking, !isCompacting(conversation) else { return }
        // Background ring prefetch only queries an already-attached runtime session (#114),
        // avoiding cold 4001 RPC errors before the user opens the detail sheet.
        guard let sessionID = conversation.runtimeSessionID, !sessionID.isEmpty else { return }
        guard let roster = conversation.gatewayRosterForCheckpoints, roster.state.isOnline else { return }
        guard let key = cacheKey(for: conversation) else { return }

        let turns = assistantTurnCount(in: conversation)
        let cmds = completedCommandCount(in: conversation)
        let generation = freshness(for: conversation)
        let stateToken = "\(key)|\(turns)|\(cmds)|\(generation)"
        guard !inFlightTokens.contains(stateToken), !attemptedTokens.contains(stateToken) else { return }

        inFlightTokens.insert(stateToken)
        attemptedTokens.insert(stateToken)
        defer { inFlightTokens.remove(stateToken) }

        var params: [String: JSONValue] = ["session_id": .string(sessionID)]
        if let profile = conversation.gatewayProfileForCheckpoints, !profile.isEmpty {
            params["profile"] = .string(profile)
        }

        do {
            let result = try await HermesNextContextUsageSheet.requestWithBoundedTimeout(roster: roster, params: params, seconds: 8)
            guard !Task.isCancelled else {
                attemptedTokens.remove(stateToken)
                return
            }
            guard cacheKey(for: conversation) == key, freshness(for: conversation) == generation,
                  !isCompacting(conversation), assistantTurnCount(in: conversation) == turns,
                  completedCommandCount(in: conversation) == cmds else { return }
            let breakdown = HermesNextContextBreakdown.parse(result)
            record(breakdown, for: conversation)
        } catch is CancellationError {
            attemptedTokens.remove(stateToken)
        } catch {
            // A failed post-compaction fetch must not revive a historical percentage.
        }
    }

    func assistantTurnCount(in conversation: ConversationModel) -> Int {
        var count = 0
        for row in conversation.rows {
            if case .assistant = row { count += 1 }
        }
        return count
    }

    func completedCommandCount(in conversation: ConversationModel) -> Int {
        var count = 0
        for row in conversation.rows {
            if case .command(let entry) = row {
                if case .running = entry.outcome { continue }
                count += 1
            }
        }
        return count
    }

    private func cacheKey(for conversation: ConversationModel) -> String? {
        guard let sid = conversation.runtimeSessionID ?? conversation.sessionID, !sid.isEmpty else { return nil }
        let gw = (conversation.roster?.botID ?? conversation.workspace?.bot.id)?.uuidString ?? "none"
        let model = HermesNextContextFormatters.effectiveModelName(for: conversation) ?? "default"
        return "\(gw)|\(sid)|\(model)"
    }
}

struct HermesNextContextUsageRingButton: View {
    @Bindable var conversation: ConversationModel
    let action: () -> Void
    private let usageStore = HermesNextContextUsageStore.shared

    private var usage: TokenUsage? {
        HermesNextContextFormatters.latestContextUsage(in: conversation)
    }

    private var percent: Double? {
        if let synced = usageStore.syncedPercent(for: conversation) { return synced }
        guard usageStore.freshness(for: conversation) == 0 else { return nil }
        return HermesNextContextFormatters.ringPercent(for: usage)
    }

    private var prefetchTriggerKey: String {
        let gw = (conversation.roster?.botID ?? conversation.workspace?.bot.id)?.uuidString ?? "none"
        let sid = conversation.runtimeSessionID ?? conversation.sessionID ?? "none"
        let model = HermesNextContextFormatters.effectiveModelName(for: conversation) ?? "default"
        let online = conversation.gatewayRosterForCheckpoints?.state.isOnline == true ? "1" : "0"
        let working = conversation.isWorking ? "1" : "0"
        let turns = usageStore.assistantTurnCount(in: conversation)
        let cmds = usageStore.completedCommandCount(in: conversation)
        return "\(gw)|\(sid)|\(model)|\(online)|\(working)|\(turns)|\(cmds)|\(usageStore.freshness(for: conversation))"
    }

    var body: some View {
        Button(action: action) {
            if let percent {
                let progress = Swift.min(Swift.max(percent / 100.0, 0.02), 1.0)
                ZStack {
                    Circle()
                        .stroke(Theme.secondaryText.opacity(0.24), lineWidth: 2.5)
                    Circle()
                        .trim(from: 0, to: progress)
                        .stroke(
                            HermesNextContextFormatters.ringColor(for: percent),
                            style: StrokeStyle(lineWidth: 2.5, lineCap: .round)
                        )
                        .rotationEffect(.degrees(-90))
                }
                .frame(width: 18, height: 18)
                .padding(3)
            } else {
                Image(systemName: "gauge.with.dots.needle.33percent")
                    .foregroundStyle(Theme.secondaryText)
            }
        }
        .accessibilityLabel(accessibilityText)
        .accessibilityIdentifier("hermesnext.contextUsage")
        .help(accessibilityText)
        .task(id: prefetchTriggerKey) {
            await usageStore.prefetchIfNeeded(for: conversation)
        }
    }

    private var accessibilityText: String {
        if let percent {
            return String(localized: "Context Usage") + " " + HermesNextContextFormatters.percent(percent)
        }
        return String(localized: "Context Usage")
    }
}

struct HermesNextContextUsageSheet: View {
    @Bindable var conversation: ConversationModel
    let canCompact: Bool
    let compactUnavailableReason: String?
    let onCompact: (() -> Void)?

    @Environment(\.dismiss) private var dismiss
    @State private var loadState: LoadState = .idle
    @State private var refreshNonce = UUID()

    private enum FallbackReason {
        case noSession
        case httpOnly
        case disconnected
        case unsupportedRPC
        case timeout
        case failed(String)

        var message: String {
            switch self {
            case .noSession:
                return String(localized: "Send a message first to inspect context usage for this chat.")
            case .httpOnly:
                return String(localized: "This gateway is running in HTTP-only mode and does not provide category breakdown.")
            case .disconnected:
                return String(localized: "Gateway connection is not ready. Showing last known context summary if available.")
            case .unsupportedRPC:
                return String(localized: "This gateway version does not support detailed context breakdown yet.")
            case .timeout:
                return String(localized: "Context breakdown request timed out. Tap Refresh to try again.")
            case .failed(let detail):
                return detail
            }
        }
    }

    private enum LoadState {
        case idle
        case loading
        case compacting
        case loaded(HermesNextContextBreakdown)
        case fallback(TokenUsage?, FallbackReason)
    }

    private struct RequestToken: Equatable {
        let requestID: UUID
        let compactionGeneration: Int
        let gatewayID: UUID?
        let sessionID: String
        let model: String?
    }

    private nonisolated struct TimeoutError: Error {}

    var body: some View {
        NavigationStack {
            List {
                switch loadState {
                case .idle, .loading:
                    Section {
                        HStack(spacing: 12) {
                            ProgressView()
                            Text(String(localized: "Loading context breakdown…"))
                                .foregroundStyle(Theme.secondaryText)
                        }
                        .padding(.vertical, 6)
                    }
                case .compacting:
                    Section {
                        HStack(spacing: 12) {
                            ProgressView()
                            Text(String(localized: "Compacting context…"))
                                .foregroundStyle(Theme.secondaryText)
                        }
                        .padding(.vertical, 6)
                    }
                case .loaded(let breakdown):
                    summarySection(
                        used: breakdown.contextUsed,
                        max: breakdown.contextMax,
                        percent: breakdown.effectivePercent,
                        remaining: breakdown.remainingTokens,
                        source: breakdown.contextSource,
                        estimated: breakdown.contextEstimated
                    )
                    categoriesSection(breakdown)
                case .fallback(let usage, let reason):
                    if let usage, let pct = HermesNextContextFormatters.ringPercent(for: usage) {
                        let remaining: Int? = {
                            guard let used = usage.contextUsed, let max = usage.contextMax, max > 0 else { return nil }
                            return Swift.max(0, max - used)
                        }()
                        summarySection(
                            used: usage.contextUsed,
                            max: usage.contextMax,
                            percent: pct,
                            remaining: remaining,
                            source: nil,
                            estimated: true
                        )
                    }
                    Section {
                        Label(reason.message, systemImage: "info.circle")
                            .font(.subheadline)
                            .foregroundStyle(Theme.secondaryText)
                    }
                }

                if let onCompact {
                    Section {
                        Button {
                            dismiss()
                            onCompact()
                        } label: {
                            HStack {
                                Spacer()
                                Label(String(localized: "Compact Context"), systemImage: "arrow.down.right.and.arrow.up.left")
                                    .font(.headline)
                                Spacer()
                            }
                        }
                        .disabled(!canCompact)
                    } footer: {
                        if !canCompact, let compactUnavailableReason, !compactUnavailableReason.isEmpty {
                            Text(compactUnavailableReason)
                        } else {
                            Text(String(localized: "Compacting summarizes older turns to free context space without clearing your current draft."))
                        }
                    }
                }
            }
            .navigationTitle(String(localized: "Context Usage"))
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            #endif
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(String(localized: "Done")) { dismiss() }
                }
                ToolbarItem(placement: .primaryAction) {
                    Button {
                        refreshNonce = UUID()
                    } label: {
                        Image(systemName: "arrow.clockwise")
                    }
                    .accessibilityLabel(String(localized: "Refresh"))
                    .disabled(isLoading)
                }
            }
        }
        .presentationDetents([.medium, .large])
        .task(id: taskTriggerKey) {
            await loadBreakdown()
        }
    }

    private var isLoading: Bool {
        switch loadState {
        case .loading, .compacting: return true
        default: return false
        }
    }

    private var taskTriggerKey: String {
        let gw = (conversation.roster?.botID ?? conversation.workspace?.bot.id)?.uuidString ?? "none"
        let sid = conversation.runtimeSessionID ?? conversation.sessionID ?? "none"
        let model = HermesNextContextFormatters.effectiveModelName(for: conversation) ?? "default"
        let compacting = HermesNextContextUsageStore.shared.isCompacting(conversation) ? "1" : "0"
        return "\(gw)|\(sid)|\(model)|\(refreshNonce.uuidString)|\(compacting)|" + String(HermesNextContextUsageStore.shared.freshness(for: conversation))
    }

    @ViewBuilder
    private func summarySection(
        used: Int?,
        max: Int?,
        percent: Double?,
        remaining: Int?,
        source: String?,
        estimated: Bool
    ) -> some View {
        Section {
            VStack(alignment: .leading, spacing: 10) {
                HStack(alignment: .firstTextBaseline) {
                    if let used, let max, max > 0 {
                        Text("\(HermesNextContextFormatters.tokens(used)) / \(HermesNextContextFormatters.tokens(max))")
                            .font(.title3.weight(.semibold))
                            .monospacedDigit()
                    } else if let used {
                        Text(HermesNextContextFormatters.tokens(used))
                            .font(.title3.weight(.semibold))
                            .monospacedDigit()
                    } else {
                        Text("—")
                            .font(.title3.weight(.semibold))
                    }
                    Spacer()
                    if let percent {
                        Text(HermesNextContextFormatters.percent(percent))
                            .font(.headline)
                            .monospacedDigit()
                            .foregroundStyle(HermesNextContextFormatters.ringColor(for: percent))
                    }
                }

                if let percent {
                    ProgressView(value: Swift.min(Swift.max(percent / 100.0, 0), 1))
                        .tint(HermesNextContextFormatters.ringColor(for: percent))
                }

                HStack(spacing: 12) {
                    if let remaining {
                        Text(String(localized: "Remaining") + ": " + HermesNextContextFormatters.tokens(remaining))
                            .font(.footnote)
                            .foregroundStyle(Theme.secondaryText)
                            .monospacedDigit()
                    }
                    Spacer()
                    if let source, !source.isEmpty {
                        let sourceText = HermesNextContextFormatters.localizedContextSource(source)
                        Text(estimated && sourceText != String(localized: "Estimated") ? "\(String(localized: "Estimated")) · \(sourceText)" : sourceText)
                            .font(.caption)
                            .foregroundStyle(Theme.secondaryText)
                            .padding(.horizontal, 8)
                            .padding(.vertical, 3)
                            .background(Theme.surface, in: Capsule())
                    } else if estimated {
                        Text(String(localized: "Estimated"))
                            .font(.caption)
                            .foregroundStyle(Theme.secondaryText)
                            .padding(.horizontal, 8)
                            .padding(.vertical, 3)
                            .background(Theme.surface, in: Capsule())
                    }
                }
            }
            .padding(.vertical, 4)
        }
    }

    @ViewBuilder
    private func categoriesSection(_ breakdown: HermesNextContextBreakdown) -> some View {
        if !breakdown.categories.isEmpty {
            let denominator = breakdown.categoryDenominator
            Section {
                ForEach(breakdown.categories) { category in
                    let ratio = Swift.min(Swift.max(Double(category.tokens) / Double(denominator), 0), 1)
                    VStack(alignment: .leading, spacing: 6) {
                        HStack {
                            Text(HermesNextContextFormatters.localizedCategoryLabel(category))
                                .font(.subheadline)
                            Spacer()
                            Text(HermesNextContextFormatters.tokens(category.tokens))
                                .font(.subheadline.monospacedDigit())
                                .foregroundStyle(Theme.secondaryText)
                            Text("(\(HermesNextContextFormatters.percent(ratio * 100)))")
                                .font(.caption.monospacedDigit())
                                .foregroundStyle(Theme.tertiaryText)
                        }
                        ProgressView(value: ratio)
                            .tint(.accentColor)
                    }
                    .padding(.vertical, 2)
                }
            } header: {
                Text(String(localized: "Estimated Breakdown"))
            } footer: {
                if breakdown.denominatorIsEstimatedTotal {
                    Text(String(localized: "Category shares are estimated against estimated_total."))
                } else {
                    Text(String(localized: "Category shares are estimated against the sum of reported categories."))
                }
            }
        }
    }

    @MainActor
    private func loadBreakdown() async {
        let store = HermesNextContextUsageStore.shared
        guard !store.isCompacting(conversation) else {
            loadState = .compacting
            return
        }
        let fallbackUsage = store.freshness(for: conversation) == 0
            ? HermesNextContextFormatters.latestContextUsage(in: conversation) : nil
        guard let chatKey = conversation.sessionID ?? conversation.runtimeSessionID, !chatKey.isEmpty else {
            loadState = .fallback(nil, .noSession)
            return
        }
        guard let roster = conversation.gatewayRosterForCheckpoints else {
            loadState = .fallback(fallbackUsage, .httpOnly)
            return
        }
        guard roster.state.isOnline else {
            loadState = .fallback(fallbackUsage, .disconnected)
            return
        }

        let token = RequestToken(
            requestID: UUID(),
            compactionGeneration: store.freshness(for: conversation),
            gatewayID: conversation.roster?.botID ?? conversation.workspace?.bot.id,
            sessionID: chatKey,
            model: HermesNextContextFormatters.effectiveModelName(for: conversation)
        )
        loadState = .loading

        func makeParams(runtimeID: String) -> [String: JSONValue] {
            var params: [String: JSONValue] = ["session_id": .string(runtimeID)]
            if let profile = conversation.gatewayProfileForCheckpoints, !profile.isEmpty {
                params["profile"] = .string(profile)
            }
            return params
        }

        do {
            // Cold-opened historical chats have `sessionID` without a live runtime yet (#114);
            // attach via `ensureRuntime()` before querying `context.breakdown`.
            let runtimeID: String
            if let existing = conversation.runtimeSessionID, !existing.isEmpty {
                runtimeID = existing
            } else {
                runtimeID = try await conversation.hermesNextEnsureRuntime()
            }
            guard !Task.isCancelled, isCurrentToken(token) else { return }

            let result: JSONValue
            do {
                result = try await Self.requestWithBoundedTimeout(roster: roster, params: makeParams(runtimeID: runtimeID), seconds: 10)
            } catch let rpcError as GatewayRPCError where rpcError.code == 4001 {
                let refreshed = try await conversation.hermesNextEnsureRuntime(forceRefresh: true)
                guard !Task.isCancelled, isCurrentToken(token) else { return }
                result = try await Self.requestWithBoundedTimeout(roster: roster, params: makeParams(runtimeID: refreshed), seconds: 10)
            }
            guard !Task.isCancelled, isCurrentToken(token) else { return }
            let breakdown = HermesNextContextBreakdown.parse(result)
            HermesNextContextUsageStore.shared.record(breakdown, for: conversation)
            loadState = .loaded(breakdown)
        } catch is CancellationError {
            return
        } catch is TimeoutError {
            guard isCurrentToken(token) else { return }
            loadState = .fallback(fallbackUsage, .timeout)
        } catch let rpcError as GatewayRPCError {
            guard isCurrentToken(token) else { return }
            let desc = rpcError.localizedDescription
            if rpcError.code == -32601 || desc.contains("-32601") || desc.localizedCaseInsensitiveContains("method not found") {
                loadState = .fallback(fallbackUsage, .unsupportedRPC)
            } else {
                loadState = .fallback(fallbackUsage, .failed(desc))
            }
        } catch {
            guard isCurrentToken(token) else { return }
            loadState = .fallback(fallbackUsage, .failed(error.localizedDescription))
        }
    }

    private func isCurrentToken(_ token: RequestToken) -> Bool {
        let currentGW = conversation.roster?.botID ?? conversation.workspace?.bot.id
        let currentSID = conversation.sessionID ?? conversation.runtimeSessionID
        let currentModel = HermesNextContextFormatters.effectiveModelName(for: conversation)
        let store = HermesNextContextUsageStore.shared
        return currentGW == token.gatewayID && currentSID == token.sessionID && currentModel == token.model
            && store.freshness(for: conversation) == token.compactionGeneration && !store.isCompacting(conversation)
    }

    static func requestWithBoundedTimeout(
        roster: BotRoster,
        params: [String: JSONValue],
        seconds: Int
    ) async throws -> JSONValue {
        try await withThrowingTaskGroup(of: JSONValue.self) { group in
            group.addTask {
                try await roster.request("session.context_breakdown", params, timeout: .seconds(seconds))
            }
            group.addTask {
                try await Task.sleep(for: .seconds(seconds))
                throw TimeoutError()
            }
            let first = try await group.next()!
            group.cancelAll()
            return first
        }
    }
}
