"""Chat lifecycle stability overlays (#162, #163, #164, #165): retryable turnError cleanup, aside/background stale recovery, gateway-scoped /goal storage, and HelperStore session reset."""
from .stability_common import warning


def apply_retryable_turn_error_cleanup(root):
    """Clear stale retryable turnError when a remote/unheard/held turn runs or a newer assistant reply is stored (#162)."""
    target = root / "App/Model/ConversationModel.swift"
    if not target.is_file():
        warning("retryable turn error cleanup: source missing; keeping upstream")
        return False

    patches = [
        (
            """    private(set) var turnError: TurnFailure? {
        didSet { if turnError != oldValue { workspace?.activity.conversationChanged() } }
    }""",
            """    private(set) var turnError: TurnFailure? {
        didSet {
            if turnError != oldValue {
                hermesNextTurnErrorAt = turnError == nil ? nil : Date()
                workspace?.activity.conversationChanged()
            }
        }
    }
    @ObservationIgnored private var hermesNextTurnErrorAt: Date?""",
        ),
        (
            """    private func joinUnheardRun(_ runID: String, client: HermesClient) {
        unconfirmed = nil
        if turnError?.canRetry == false { turnError = nil }""",
            """    private func joinUnheardRun(_ runID: String, client: HermesClient) {
        unconfirmed = nil
        // HermesNext (#162): A live run supersedes any earlier retryable failure card.
        turnError = nil""",
        ),
        (
            """        // Not while a turn that lost its run is held: the stored rows don't say how it ended yet.
        if turnError?.canRetry == false, heldOver?.endUnheard != true { turnError = nil }""",
            """        // Not while a turn that lost its run is held: the stored rows don't say how it ended yet.
        if heldOver?.endUnheard != true {
            if turnError?.canRetry == false {
                turnError = nil
            } else if turnError != nil,
                      let errorAt = hermesNextTurnErrorAt,
                      let latest = rawMessages.last,
                      latest.role == "assistant",
                      let latestAt = latest.timestamp,
                      latestAt > errorAt {
                // HermesNext (#162): Clear stale retryable error once a newer assistant reply is stored.
                turnError = nil
            }
        }""",
        ),
        (
            """        items[index] = .assistant(turn)
        if turnError?.canRetry == false { turnError = nil }
        recoveryTask?.cancel()""",
            """        items[index] = .assistant(turn)
        turnError = nil
        recoveryTask?.cancel()""",
        ),
        (
            """    private func beginRemoteTurn(
        startedAt: Date? = nil,
        continuingStored: Bool = true,
        promoteExpected: Bool = true,
        executionGeneration: Int? = nil
    ) {
        // A turn running on the gateway answers "how did it end?" (and "did Hermes get it?").
        unconfirmed = nil
        if turnError?.canRetry == false { turnError = nil }""",
            """    private func beginRemoteTurn(
        startedAt: Date? = nil,
        continuingStored: Bool = true,
        promoteExpected: Bool = true,
        executionGeneration: Int? = nil
    ) {
        // A turn running on the gateway answers "how did it end?" (and "did Hermes get it?").
        unconfirmed = nil
        // HermesNext (#162): A newer remote turn supersedes any earlier retryable failure card.
        turnError = nil""",
        ),
    ]

    text = target.read_text(encoding="utf-8")
    if any(text.count(exp) != 1 for exp, _ in patches):
        warning("retryable turn error cleanup: anchor changed; keeping upstream")
        return False

    for exp, rep in patches:
        text = text.replace(exp, rep, 1)
    target.write_text(text, encoding="utf-8")
    return True


def apply_aside_and_background_stale_fix(root):
    """Clear pending asides/background runs on session reclaim/reset and add a manual dismiss button to BackgroundStartedLine (#163)."""
    model_target = root / "App/Model/ConversationModel.swift"
    view_target = root / "App/Views/Chat/FollowUpTranscript.swift"
    if not model_target.is_file() or not view_target.is_file():
        warning("aside and background stale fix: source missing; keeping upstream")
        return False

    model_patches = [
        (
            """    func dismissAside(_ aside: Aside) {
        asides.removeAll { $0.id == aside.id }
    }""",
            """    func dismissAside(_ aside: Aside) {
        asides.removeAll { $0.id == aside.id }
    }

    /// HermesNext (#163): Allow dismissing a stuck background run row when its completion event was missed.
    func dismissBackground(_ record: FollowUpRecord) {
        followUps.removeAll { $0.id == record.id }
        if let taskID = record.taskID { backgroundPrompts.removeValue(forKey: taskID) }
    }

    /// HermesNext (#163): Clear unanswered asides and pending background runs when the runtime session is reclaimed or reset.
    private func hermesNextClearPendingSideRuns() {
        asides.removeAll { $0.answer == nil }
        followUps.removeAll { record in
            if case .background(nil) = record.state {
                if let taskID = record.taskID { backgroundPrompts.removeValue(forKey: taskID) }
                return true
            }
            return false
        }
    }""",
        ),
        (
            """            replayCursor = ReplayCursor()
            nextTurn = NextTurnHold()
            appliedRunSettings = nil""",
            """            replayCursor = ReplayCursor()
            nextTurn = NextTurnHold()
            appliedRunSettings = nil
            hermesNextClearPendingSideRuns()""",
        ),
        (
            """        runtimeSessionID = nil
        attachedSubscriptionID = nil
        cancelAll()
        if let stableKey {""",
            """        runtimeSessionID = nil
        attachedSubscriptionID = nil
        cancelAll()
        hermesNextClearPendingSideRuns()
        if let stableKey {""",
        ),
    ]

    view_patches = [
        (
            """struct BackgroundStartedLine: View {
    let prompt: String

    var body: some View {
        // The person's own words, without the quotes they went with.
        ShimmerText(text: String(localized: "Working in the background: \\(Self.lowercasedFirst(QuotedReply.parse(prompt)?.message ?? prompt))"), font: .footnote, tone: .row)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.vertical, 4)
    }""",
            """struct BackgroundStartedLine: View {
    let prompt: String
    var onDismiss: (() -> Void)? = nil

    var body: some View {
        HStack(alignment: .center, spacing: 8) {
            // The person's own words, without the quotes they went with.
            ShimmerText(text: String(localized: "Working in the background: \\(Self.lowercasedFirst(QuotedReply.parse(prompt)?.message ?? prompt))"), font: .footnote, tone: .row)
                .frame(maxWidth: .infinity, alignment: .leading)
            if let onDismiss {
                Button(action: onDismiss) {
                    Image(systemName: "xmark")
                        .font(.caption2.weight(.semibold))
                        .foregroundStyle(Theme.tertiaryText)
                        .padding(6)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(String(localized: "Dismiss"))
            }
        }
        .padding(.vertical, 4)
    }""",
        ),
        (
            """                    } else {
                        BackgroundStartedLine(prompt: record.text)
                    }""",
            """                    } else {
                        BackgroundStartedLine(prompt: record.text) {
                            withAnimation(Theme.spring) { conversation.dismissBackground(record) }
                        }
                    }""",
        ),
    ]

    m_text = model_target.read_text(encoding="utf-8")
    v_text = view_target.read_text(encoding="utf-8")
    if any(m_text.count(exp) != 1 for exp, _ in model_patches) or any(v_text.count(exp) != 1 for exp, _ in view_patches):
        warning("aside and background stale fix: anchor changed; keeping upstream")
        return False

    for exp, rep in model_patches:
        m_text = m_text.replace(exp, rep, 1)
    for exp, rep in view_patches:
        v_text = v_text.replace(exp, rep, 1)
    model_target.write_text(m_text, encoding="utf-8")
    view_target.write_text(v_text, encoding="utf-8")
    return True


def apply_goal_gateway_scope_fix(root):
    """Scope /goal UserDefaults storage by gateway UUID so multi-gateway bots never collide (#164)."""
    target = root / "App/Model/ConversationModel.swift"
    if not target.is_file():
        warning("goal gateway scope fix: source missing; keeping upstream")
        return False

    patches = [
        (
            """    /// The standing goal set with `/goal`, pinned above the composer until cleared.
    var goal: String? {
        didSet {
            guard goal != oldValue, let key = stableKey else { return }
            UserDefaults.standard.set(goal, forKey: "goal.\\(key)")
        }
    }""",
            """    /// HermesNext (#164): Gateway-scoped UserDefaults key for `/goal` so multi-gateway bots never collide.
    private var hermesNextGoalStorageKey: String? {
        guard let key = stableKey else { return nil }
        return Self.hermesNextGoalStorageKey(gatewayID: roster?.botID ?? workspace?.id, stableKey: key)
    }

    private static func hermesNextGoalStorageKey(gatewayID: UUID?, stableKey: String) -> String {
        if let gatewayID {
            return "goal.\\(gatewayID.uuidString).\\(stableKey)"
        }
        return "goal.\\(stableKey)"
    }

    private static func hermesNextLoadGoal(gatewayID: UUID?, stableKey: String, allowLegacyFallback: Bool) -> String? {
        let scopedKey = hermesNextGoalStorageKey(gatewayID: gatewayID, stableKey: stableKey)
        if let value = UserDefaults.standard.string(forKey: scopedKey) {
            return value
        }
        guard allowLegacyFallback else { return nil }
        let legacyKey = "goal.\\(stableKey)"
        if let legacy = UserDefaults.standard.string(forKey: legacyKey) {
            if scopedKey != legacyKey {
                UserDefaults.standard.set(legacy, forKey: scopedKey)
                UserDefaults.standard.removeObject(forKey: legacyKey)
            }
            return legacy
        }
        return nil
    }

    /// The standing goal set with `/goal`, pinned above the composer until cleared.
    var goal: String? {
        didSet {
            guard goal != oldValue, let key = stableKey else { return }
            let scopedKey = hermesNextGoalStorageKey ?? "goal.\\(key)"
            UserDefaults.standard.set(goal, forKey: scopedKey)
            if goal == nil && scopedKey != "goal.\\(key)" {
                UserDefaults.standard.removeObject(forKey: "goal.\\(key)")
            }
        }
    }""",
        ),
        (
            """    func forgetLocalData() {
        if let stableKey {
            UserDefaults.standard.removeObject(forKey: "parts.\\(stableKey)")
            UserDefaults.standard.removeObject(forKey: "goal.\\(stableKey)")
        }""",
            """    func forgetLocalData() {
        if let stableKey {
            UserDefaults.standard.removeObject(forKey: "parts.\\(stableKey)")
            UserDefaults.standard.removeObject(forKey: "goal.\\(stableKey)")
            if let goalKey = hermesNextGoalStorageKey {
                UserDefaults.standard.removeObject(forKey: goalKey)
            }
        }""",
        ),
        (
            '            goal = UserDefaults.standard.string(forKey: "goal.\\(key)")',
            '            goal = Self.hermesNextLoadGoal(gatewayID: workspace.id, stableKey: key, allowLegacyFallback: true)',
        ),
        (
            '        self.goal = UserDefaults.standard.string(forKey: "goal.bot:\\(botName)")',
            '        self.goal = Self.hermesNextLoadGoal(gatewayID: roster.botID, stableKey: "bot:\\(botName)", allowLegacyFallback: false)',
        ),
        (
            """        stableKey = key
        goal = UserDefaults.standard.string(forKey: "goal.\\(key)")""",
            """        stableKey = key
        goal = Self.hermesNextLoadGoal(gatewayID: roster.botID, stableKey: key, allowLegacyFallback: false)""",
        ),
        (
            """        if let stableKey {
            UserDefaults.standard.removeObject(forKey: "parts.\\(stableKey)")
            UserDefaults.standard.removeObject(forKey: "goal.\\(stableKey)")
        }
        keptTurn = KeptTurn()
        if let cacheKey {""",
            """        if let stableKey {
            UserDefaults.standard.removeObject(forKey: "parts.\\(stableKey)")
            UserDefaults.standard.removeObject(forKey: "goal.\\(stableKey)")
            if let goalKey = hermesNextGoalStorageKey {
                UserDefaults.standard.removeObject(forKey: goalKey)
            }
        }
        keptTurn = KeptTurn()
        if let cacheKey {""",
        ),
    ]

    text = target.read_text(encoding="utf-8")
    if any(text.count(exp) != 1 for exp, _ in patches):
        warning("goal gateway scope fix: anchor changed; keeping upstream")
        return False

    for exp, rep in patches:
        text = text.replace(exp, rep, 1)
    target.write_text(text, encoding="utf-8")
    return True


def apply_helper_store_session_reset_fix(root):
    """Prefer live/anchored teams in HelperStore.latestTeamID and reset HelperStore on compaction/fresh-start (#165)."""
    store_target = root / "App/Model/HelperStore.swift"
    conv_target = root / "App/Model/ConversationModel.swift"
    if not store_target.is_file() or not conv_target.is_file():
        warning("helper store session reset fix: source missing; keeping upstream")
        return False

    store_patches = [
        (
            """    /// The latest team, for ⌥⌘T.
    var latestTeamID: String? { teamKeys.last?.id }""",
            """    /// The latest team, for ⌥⌘T (HermesNext #165: prefer live teams, then anchored delegate_task teams).
    var latestTeamID: String? {
        teamKeys.last(where: { tracker.team(id: $0.id)?.isLive == true })?.id
            ?? teamKeys.last(where: { $0.callID != nil })?.id
            ?? teamKeys.last?.id
    }

    /// HermesNext (#165): Reset cached helper state when the owning chat compacts or starts fresh.
    func resetForSessionChange() {
        publishTask?.cancel()
        publishTask = nil
        listing?.cancel()
        listing = nil
        for task in tailTasks.values { task.cancel() }
        tailTasks.removeAll()
        for task in treeLoads.values { task.cancel() }
        treeLoads.removeAll()
        staged = HelperTracker()
        tracker = HelperTracker()
        teamKeys = []
        tails = [:]
        notes = [:]
        savedTrees = [:]
        loadingTree = nil
        listedTrees = false
        saving.removeAll()
        savedHelperCounts.removeAll()
        shownTeam = nil
        shownHelper = nil
        pushedHelper = nil
    }""",
        ),
    ]

    conv_patches = [
        (
            """        if compaction.changed, let botName, let stored = sessionID, let transcript = try? await roster.transcript(storedSessionID: stored, profile: botName) {
            apply(transcript)
        }""",
            """        if compaction.changed, let botName, let stored = sessionID, let transcript = try? await roster.transcript(storedSessionID: stored, profile: botName) {
            apply(transcript)
            helperStore?.resetForSessionChange()
        }""",
        ),
        (
            "        if let cacheKey { await TranscriptCache.removeNow(cacheKey) }",
            """        helperStore?.resetForSessionChange()
        if let cacheKey { await TranscriptCache.removeNow(cacheKey) }""",
        ),
    ]

    st_text = store_target.read_text(encoding="utf-8")
    c_text = conv_target.read_text(encoding="utf-8")
    if any(st_text.count(exp) != 1 for exp, _ in store_patches) or any(c_text.count(exp) != 1 for exp, _ in conv_patches):
        warning("helper store session reset fix: anchor changed; keeping upstream")
        return False

    for exp, rep in store_patches:
        st_text = st_text.replace(exp, rep, 1)
    for exp, rep in conv_patches:
        c_text = c_text.replace(exp, rep, 1)
    store_target.write_text(st_text, encoding="utf-8")
    conv_target.write_text(c_text, encoding="utf-8")
    return True
