"""ConversationModel resting/localItems and model settings stability overlays."""
from .stability_common import warning


def apply_resting_and_local_items_fix(root):
    """Make resting notice state-driven (auto-clears on wake/send) and stop orphaned localItems from dropping below newer replies."""
    model_target = root / "App/Model/ConversationModel.swift"
    view_target = root / "App/Views/Chat/TranscriptView.swift"
    if not model_target.is_file() or not view_target.is_file():
        warning("resting & local items fix: source missing; keeping upstream")
        return False

    model_patches = [
        (
            "    @ObservationIgnored private var localItems: [(after: String?, item: TranscriptItem)] = []",
            "    @ObservationIgnored private var localItems: [(after: String?, item: TranscriptItem)] = []\n"
            "    @ObservationIgnored private var localItemDates: [String: Date] = [:]",
        ),
        (
            """    private func mergeLocalItems(into built: [TranscriptItem]) -> [TranscriptItem] {
        guard !localItems.isEmpty else { return built }
        var merged = built
        let ids = Set(built.map(\\.id))
        var questions: [(after: String?, notice: Notice)] = []
        for (anchor, item) in localItems where !ids.contains(item.id) {
            if case .notice(let notice) = item, notice.question != nil {
                questions.append((anchor, notice))
                continue
            }
            if let index = anchor.flatMap({ id in merged.firstIndex { $0.id == id } }) {
                var insertAt = index + 1
                // Keep several local items after the same anchor in the order they were made.
                while insertAt < merged.count, localItems.contains(where: { $0.item.id == merged[insertAt].id }) { insertAt += 1 }
                merged.insert(item, at: insertAt)
            } else {
                merged.append(item)
            }
        }
        return QuestionPlacement.place(questions, in: merged)
    }

    private func appendLocal(_ item: TranscriptItem) {
        localItems.append((items.last?.id, item))
        if case .notice(let notice) = item, notice.question != nil {
            items = QuestionPlacement.place([(items.last?.id, notice)], in: items)
        } else {
            items.append(item)
        }
    }

    private func updateCommand(_ id: String, _ change: (inout CommandEntry) -> Void) {
        if let index = items.firstIndex(where: { $0.id == id }), case .command(var entry) = items[index] {
            change(&entry)
            items[index] = .command(entry)
            if let local = localItems.firstIndex(where: { $0.item.id == id }) {
                localItems[local].item = .command(entry)
            }
        }
    }

    /// Try Again on a command that didn't run (`docs/errors.md` §8.6): its card goes and the
    /// command runs again.
    func retryCommand(_ entry: CommandEntry) {
        guard !holdsForFreshStart else { return }
        removeLocal(entry.id)
        runCommand(entry.name, argument: entry.argument)
    }

    private func removeLocal(_ id: String) {
        items.removeAll { $0.id == id }
        localItems.removeAll { $0.item.id == id }
    }""",
            """    private static func itemTimestamp(_ row: TranscriptItem) -> Date? {
        switch row {
        case .user(let entry): entry.timestamp
        case .assistant(let turn): turn.startedAt
        case .command(let command): command.timestamp
        case .notice(let notice): notice.timestamp
        }
    }

    private func mergeLocalItems(into built: [TranscriptItem]) -> [TranscriptItem] {
        guard !localItems.isEmpty else { return built }
        var merged = built
        let ids = Set(built.map(\\.id))
        let localIDSet = Set(localItems.map(\\.item.id))
        let earliestBuiltDate = built.compactMap(Self.itemTimestamp).first
        let latestBuiltDate = built.compactMap(Self.itemTimestamp).last
        var questions: [(after: String?, notice: Notice)] = []
        for (anchor, item) in localItems where !ids.contains(item.id) {
            if case .notice(let notice) = item, notice.question != nil {
                questions.append((anchor, notice))
                continue
            }
            let resolvedIndex: Int? = anchor.flatMap { anchorID in
                merged.firstIndex { row in
                    row.id == anchorID || rowAliases[row.id] == anchorID
                }
            }
            if let index = resolvedIndex {
                var insertAt = index + 1
                // Keep several local items after the same anchor in the order they were made.
                while insertAt < merged.count, localIDSet.contains(merged[insertAt].id) { insertAt += 1 }
                merged.insert(item, at: insertAt)
                continue
            }
            if merged.isEmpty {
                merged.append(item)
                continue
            }
            let createdAt = localItemDates[item.id] ?? Self.itemTimestamp(item)
            // Older than the current loaded page: keep hidden until earlier pages load.
            if let createdAt, let earliestBuiltDate, createdAt < earliestBuiltDate {
                continue
            }
            // Orphaned failed commands should never drop below newer replies.
            if case .command(let command) = item, case .failed = command.outcome,
               let createdAt, let latestBuiltDate, createdAt <= latestBuiltDate {
                continue
            }
            // Within the current window's time span: place chronologically instead of appending to the end.
            if let createdAt, let latestBuiltDate, createdAt <= latestBuiltDate {
                if let timeAnchor = merged.lastIndex(where: { row in
                    !localIDSet.contains(row.id) && (Self.itemTimestamp(row).map { $0 <= createdAt } ?? false)
                }) {
                    var insertAt = timeAnchor + 1
                    while insertAt < merged.count, localIDSet.contains(merged[insertAt].id) { insertAt += 1 }
                    merged.insert(item, at: insertAt)
                }
                continue
            }
            // Only append to the end when explicitly unanchored or strictly newer than the latest stored item.
            if anchor == nil {
                merged.append(item)
            } else if let createdAt, let latestBuiltDate, createdAt > latestBuiltDate {
                merged.append(item)
            }
        }
        return QuestionPlacement.place(questions, in: merged)
    }

    private func appendLocal(_ item: TranscriptItem) {
        let localIDSet = Set(localItems.map(\\.item.id))
        let serverAnchor = items.last(where: { !localIDSet.contains($0.id) })?.id
        localItemDates[item.id] = .now
        localItems.append((serverAnchor, item))
        if case .notice(let notice) = item, notice.question != nil {
            items = QuestionPlacement.place([(serverAnchor, notice)], in: items)
        } else {
            items.append(item)
        }
    }

    private func updateCommand(_ id: String, _ change: (inout CommandEntry) -> Void) {
        if let index = items.firstIndex(where: { $0.id == id }), case .command(var entry) = items[index] {
            change(&entry)
            items[index] = .command(entry)
            if let local = localItems.firstIndex(where: { $0.item.id == id }) {
                localItems[local].item = .command(entry)
            }
        }
    }

    /// Try Again on a command that didn't run (`docs/errors.md` §8.6): its card goes and the
    /// command runs again.
    func retryCommand(_ entry: CommandEntry) {
        guard !holdsForFreshStart else { return }
        removeLocal(entry.id)
        runCommand(entry.name, argument: entry.argument)
    }

    private func removeLocal(_ id: String) {
        items.removeAll { $0.id == id }
        localItems.removeAll { $0.item.id == id }
        localItemDates.removeValue(forKey: id)
    }""",
        ),
        (
            "        start(text: parts.body, images: images, files: documents, skills: parts.skills, parts: parts)\n"
            "        sentPast(passing)",
            "        if isResting { isResting = false }\n"
            "        start(text: parts.body, images: images, files: documents, skills: parts.skills, parts: parts)\n"
            "        sentPast(passing)",
        ),
        (
            "        runtimeSessionID = runtime\n"
            "        if !isBotChat { roster.attach(self) }",
            "        runtimeSessionID = runtime\n"
            "        if isResting { isResting = false }\n"
            "        if !isBotChat { roster.attach(self) }",
        ),
        (
            """        if event.type == "session.reclaimed" {
            // The gateway put this idle chat to sleep; the next message resumes it.
            isResting = true
            runtimeSessionID = nil
            replayCursor = ReplayCursor()
            nextTurn = NextTurnHold()
            appliedRunSettings = nil
            if !items.isEmpty {
                addReceipt(String(localized: "This chat was resting · it picks up where you left off"), symbol: "moon.zzz")
            }
            return
        }""",
            """        if event.type == "session.reclaimed" {
            // The gateway put this idle chat to sleep; the next message resumes it.
            // HermesNext: drive the resting notice purely from `isResting` state in TranscriptView
            // so it never duplicates or drops below newer replies in `localItems`.
            isResting = true
            runtimeSessionID = nil
            replayCursor = ReplayCursor()
            nextTurn = NextTurnHold()
            appliedRunSettings = nil
            return
        }""",
        ),
        (
            "        if connectionNote != nil { connectionNote = nil }\n"
            '        if Self.turnEvents.contains(event.type) || event.type == "message.complete" {',
            "        if connectionNote != nil { connectionNote = nil }\n"
            "        if isResting { isResting = false }\n"
            '        if Self.turnEvents.contains(event.type) || event.type == "message.complete" {',
        ),
    ]

    view_expected = (
        "                    // While a turn runs the card is about an earlier one, and its Try Again can't act yet.\n"
        "                    // A turn the app lost track of says so in its own header, with Reload.\n"
        "                    if let failure = conversation.turnError, !conversation.isWorking, LostTurn(line: failure.message) == nil {"
    )
    view_replacement = (
        "                    if conversation.isResting, !conversation.isWorking, !conversation.items.isEmpty {\n"
        "                        ReceiptRow(\n"
        "                            notice: Notice(\n"
        '                                id: "hermesnext-resting-state",\n'
        '                                kind: "receipt:moon.zzz",\n'
        '                                text: String(localized: "This chat was resting · it picks up where you left off")\n'
        "                            ),\n"
        "                            conversation: conversation\n"
        "                        )\n"
        "                        .transition(.opacity.animation(.smooth(duration: 0.25)))\n"
        "                    }\n"
        "                    // While a turn runs the card is about an earlier one, and its Try Again can't act yet.\n"
        "                    // A turn the app lost track of says so in its own header, with Reload.\n"
        "                    if let failure = conversation.turnError, !conversation.isWorking, LostTurn(line: failure.message) == nil {"
    )

    m_text = model_target.read_text()
    v_text = view_target.read_text()
    if any(m_text.count(exp) != 1 for exp, _ in model_patches) or v_text.count(view_expected) != 1:
        warning("resting & local items fix: anchor changed; keeping upstream")
        return False

    for exp, rep in model_patches:
        m_text = m_text.replace(exp, rep, 1)
    v_text = v_text.replace(view_expected, view_replacement, 1)
    model_target.write_text(m_text)
    view_target.write_text(v_text)
    return True


def apply_model_settings_fix(root):
    """Clamp wire effort without replacing upstream's session.mutate, reset, or confirmation logic."""
    target = root / "App/Model/ConversationModel.swift"
    if not target.is_file():
        warning("model settings fix: source missing; keeping upstream")
        return False
    patches = [
        ("            reasoningEffort: reasoningEffort?.rawValue, cwd: cwd, title: newChatTitle", "            reasoningEffort: effectiveEffort?.rawValue, cwd: cwd, title: newChatTitle"),
        ("        appliedRunSettings = RunSettings(model: model, effort: reasoningEffort)", "        appliedRunSettings = RunSettings(model: model, effort: effectiveEffort)"),
        ("        let wanted = RunSettings(model: model ?? baseline, effort: reasoningEffort)", "        let desiredEffort = effectiveEffort\n        let wanted = RunSettings(model: model ?? baseline, effort: desiredEffort)"),
        ("        let needsEffortResetToAuto = reasoningEffort == nil && previous?.effort != nil", "        let needsEffortResetToAuto = desiredEffort == nil && previous?.effort != nil"),
        ("        if let reasoningEffort, (reasoningEffort != previous?.effort || modelSwitched) {", "        if let reasoningEffort = desiredEffort, (reasoningEffort != previous?.effort || modelSwitched) {"),
        ("        ReasoningEffort.offered(declared: workspace?.modelOptions?.declaredEfforts(for: model))", "        ReasoningEffort.offered(declared: workspace?.modelOptions?.declaredEfforts(for: model ?? effectiveBaselineModel))"),
        ("        reasoningEffort?.clamped(to: workspace?.modelOptions?.declaredEfforts(for: model))", "        reasoningEffort?.clamped(to: workspace?.modelOptions?.declaredEfforts(for: model ?? effectiveBaselineModel))"),
    ]
    text = target.read_text(encoding="utf-8")
    if any(text.count(expected) != 1 for expected, _ in patches):
        warning("model settings fix: anchor changed; keeping upstream")
        return False
    for expected, replacement in patches:
        text = text.replace(expected, replacement, 1)
    target.write_text(text, encoding="utf-8")
    return True
