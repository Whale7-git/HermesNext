#!/usr/bin/env python3
"""Apply HermesNext stability overlays (HelperTracker team dedup + resting/localItems + Inspector team tab fixes) to a disposable build checkout."""
import argparse
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def warning(message):
    print("::warning::HermesNext stability overlay: " + message)


def fix_bot_editor_escape(root):
    """Fix over-escaped quotes inside Swift string interpolation in apply-hermesnext-customizations.py (from build22)."""
    target = root / "Scripts/apply-hermesnext-customizations.py"
    if not target.is_file():
        return False
    text = target.read_text()
    bad = r'?? \\"Sign-in refused.\\")'
    good = r'?? "Sign-in refused.")'
    if bad not in text:
        return True
    target.write_text(text.replace(bad, good))
    return True


def apply_helper_team_dedup(root):
    """Prevent duplicate 'Waiting for free slot' helper team cards when spawn_requested arrives without delegation_id."""
    target = root / "Packages/HermesKit/Sources/HermesKit/Helpers/HelperTracker.swift"
    if not target.is_file():
        warning("helper team dedup: HelperTracker.swift missing; keeping upstream")
        return False

    patches = [
        (
            """    public mutating func delegationReturned(callID: String, result: JSONValue?, sessionID: String?, now: Date = .now) {
        let object = Self.object(result)
        guard let delegationID = object?["delegation_id"]?.stringValue, !delegationID.isEmpty else { return }
        var team = teams[delegationID] ?? HelperTeam(id: delegationID, callID: callID, sessionID: sessionID, startedAt: now)
        team.callID = callID
        if team.sessionID == nil { team.sessionID = sessionID }
        // The call names every helper before all have started (workers can start before it
        // returns): the ones not seen yet are waiting to start.
        if case .array(let goals)? = object?["goals"], case .array(let ids)? = object?["subagent_ids"], goals.count == ids.count {
            for (index, pair) in zip(goals, ids).enumerated() {
                guard let id = pair.1.stringValue, let goal = pair.0.stringValue, team.helpers[id] == nil else { continue }
                team.upsert(Helper(id: id, goal: goal, taskIndex: index, taskCount: goals.count, delegationID: delegationID, status: .queued, startedAt: nil))
                helperTeam[id] = delegationID
            }
        }
        team.finishedAt = team.isFinished ? team.finishedAt : nil
        insert(team)
        teams[delegationID] = team
        openCalls.removeAll { $0 == callID }
    }""",
            """    public mutating func delegationReturned(callID: String, result: JSONValue?, sessionID: String?, now: Date = .now) {
        let object = Self.object(result)
        guard let delegationID = object?["delegation_id"]?.stringValue, !delegationID.isEmpty else {
            openCalls.removeAll { $0 == callID }
            return
        }
        var team = teams[delegationID] ?? HelperTeam(id: delegationID, callID: callID, sessionID: sessionID, startedAt: now)
        team.callID = callID
        if team.sessionID == nil { team.sessionID = sessionID }

        // HermesNext: adopt any provisional team created for this call (`call-<callID>`) before
        // `delegation_id` arrived, preserving live helper states and pruning the empty shell.
        let callTeamIDs = teamOrder.filter { id in
            id != delegationID && (id == "call-\\(callID)" || teams[id]?.callID == callID)
        }
        for oldTeamID in callTeamIDs {
            guard let oldTeam = teams[oldTeamID] else { continue }
            if let oldStart = oldTeam.startedAt {
                if let current = team.startedAt {
                    if oldStart < current { team.startedAt = oldStart }
                } else {
                    team.startedAt = oldStart
                }
            }
            if team.sessionID == nil { team.sessionID = oldTeam.sessionID }
            for helperID in oldTeam.order {
                guard var moved = oldTeam.helpers[helperID] else { continue }
                moved.delegationID = delegationID
                if team.helpers[helperID] == nil {
                    team.upsert(moved)
                }
                helperTeam[helperID] = delegationID
            }
            teams.removeValue(forKey: oldTeamID)
            teamOrder.removeAll { $0 == oldTeamID }
        }

        // The call names every helper before all have started (workers can start before it
        // returns): the ones not seen yet are waiting to start. Also migrate any helper that
        // landed in an orphan `team-<id>` provisional team before `delegationReturned` arrived.
        if case .array(let goals)? = object?["goals"], case .array(let ids)? = object?["subagent_ids"], goals.count == ids.count {
            for (index, pair) in zip(goals, ids).enumerated() {
                guard let id = pair.1.stringValue, let goal = pair.0.stringValue else { continue }
                if let oldTeamID = helperTeam[id], oldTeamID != delegationID, var oldTeam = teams[oldTeamID] {
                    if var moved = oldTeam.helpers.removeValue(forKey: id) {
                        oldTeam.order.removeAll { $0 == id }
                        if moved.goal.isEmpty { moved.goal = goal }
                        moved.taskIndex = index
                        moved.taskCount = goals.count
                        moved.delegationID = delegationID
                        if team.helpers[id] == nil {
                            team.upsert(moved)
                        }
                    }
                    if oldTeam.helpers.isEmpty {
                        teams.removeValue(forKey: oldTeamID)
                        teamOrder.removeAll { $0 == oldTeamID }
                    } else {
                        teams[oldTeamID] = oldTeam
                    }
                }
                if var existing = team.helpers[id] {
                    if existing.goal.isEmpty { existing.goal = goal }
                    existing.taskIndex = index
                    existing.taskCount = goals.count
                    existing.delegationID = delegationID
                    team.upsert(existing)
                } else {
                    team.upsert(Helper(id: id, goal: goal, taskIndex: index, taskCount: goals.count, delegationID: delegationID, status: .queued, startedAt: nil))
                }
                helperTeam[id] = delegationID
            }
        }
        team.finishedAt = team.isFinished ? team.finishedAt : nil
        insert(team)
        teams[delegationID] = team
        openCalls.removeAll { $0 == callID }
    }""",
        ),
        (
            """        let delegation = payload["delegation_id"]?.stringValue.flatMap { $0.isEmpty ? nil : $0 }
        let id = delegation ?? openCalls.first.map { "call-\\($0)" } ?? "team-\\(helperID)"
        if teams[id] == nil {
            // The oldest `delegate_task` call still waiting for its team gets this one.
            let call = openCalls.first
            if call != nil { openCalls.removeFirst() }
            insert(HelperTeam(id: id, callID: call, sessionID: sessionID, startedAt: now))
        }
        helperTeam[helperID] = id
        return id""",
            """        let delegation = payload["delegation_id"]?.stringValue.flatMap { $0.isEmpty ? nil : $0 }
        let id = delegation ?? openCalls.first.map { "call-\\($0)" } ?? "team-\\(helperID)"
        if teams[id] == nil {
            // The oldest `delegate_task` call still waiting for its team gets this one.
            // HermesNext: when `delegation_id` is absent (e.g. `subagent.spawn_requested` before
            // `delegationReturned`), keep `call` in `openCalls` so sibling helpers from the same
            // `delegate_task` call share `call-<callID>` instead of spawning orphan `team-<id>` cards.
            let call = openCalls.first
            if delegation != nil, call != nil { openCalls.removeFirst() }
            insert(HelperTeam(id: id, callID: call, sessionID: sessionID, startedAt: now))
        }
        helperTeam[helperID] = id
        return id""",
        ),
    ]

    text = target.read_text()
    if any(text.count(exp) != 1 for exp, _ in patches):
        warning("helper team dedup: anchor changed; keeping upstream")
        return False
    for exp, rep in patches:
        text = text.replace(exp, rep, 1)
    target.write_text(text)
    return True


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
            "            runtimeSessionID = runtime\n"
            "            if !isBotChat { roster.attach(self) }",
            "            runtimeSessionID = runtime\n"
            "            if isResting { isResting = false }\n"
            "            if !isBotChat { roster.attach(self) }",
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
            "        connectionNote = nil\n"
            '        if Self.turnEvents.contains(event.type) || event.type == "message.complete" {',
            "        connectionNote = nil\n"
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


def apply_inspector_team_tab_fix(root):
    """Deduplicate Inspector team tabs, prune stale orphan team keys, and fix infinite skeleton loading in TeamView."""
    inspector_target = root / "App/Model/Inspector/InspectorModel.swift"
    team_view_target = root / "App/Views/Helpers/TeamViews.swift"
    if not inspector_target.is_file() or not team_view_target.is_file():
        warning("inspector team tab fix: source missing; keeping upstream")
        return False

    inspector_patches = [
        (
            """    /// Tabs saved before the Terminal listed every process had one tab per process.
    static func current(_ tabs: [InspectorTab]) -> [InspectorTab] {
        var seen: Set<String> = []
        return tabs.compactMap { tab in
            let tab = tab.kind == .terminal ? terminal : tab
            return seen.insert(tab.id).inserted ? tab : nil
        }
    }""",
            """    /// Tabs saved before the Terminal listed every process had one tab per process.
    /// HermesNext: also prune ephemeral `call-*` / `team-*` orphan keys and keep at most one `.team` tab.
    static func current(_ tabs: [InspectorTab]) -> [InspectorTab] {
        var seen: Set<String> = []
        let cleaned = tabs.compactMap { tab -> InspectorTab? in
            if tab.kind == .team && (tab.key.hasPrefix("call-") || tab.key.hasPrefix("team-")) {
                return nil
            }
            let tab = tab.kind == .terminal ? terminal : tab
            return seen.insert(tab.id).inserted ? tab : nil
        }
        let lastTeamID = cleaned.last(where: { $0.kind == .team })?.id
        return cleaned.filter { $0.kind != .team || $0.id == lastTeamID }
    }""",
        ),
        (
            """        ownTabs = InspectorTab.current(saved.tabs)
        selectedID = saved.selected.map { $0.hasPrefix("terminal:") ? InspectorTab.terminal.id : $0 }
        turnBase = saved.turnBase
    }""",
            """        ownTabs = InspectorTab.current(saved.tabs)
        let restoredSelected = saved.selected.map { $0.hasPrefix("terminal:") ? InspectorTab.terminal.id : $0 }
        if let restoredSelected, pins.contains(restoredSelected) || ownTabs.contains(where: { $0.id == restoredSelected }) {
            selectedID = restoredSelected
        } else {
            selectedID = ownTabs.last(where: { $0.kind == .team })?.id ?? tabs.first?.id
        }
        turnBase = saved.turnBase
        if ownTabs != saved.tabs || selectedID != saved.selected {
            save()
        }
    }""",
        ),
        (
            """    func openTeam(_ teamID: String) {
        conversation?.helpers.shownTeam = teamID
        open(.team, key: teamID, title: String(localized: "Team"))
    }""",
            """    func openTeam(_ teamID: String) {
        conversation?.helpers.shownTeam = teamID
        let targetID = "team:\\(teamID)"
        let staleTeamIDs = ownTabs.filter { $0.kind == .team && $0.id != targetID }.map(\\.id)
        for id in staleTeamIDs {
            ownTabs.removeAll { $0.id == id }
            hermesTabs.remove(id)
            unseenTabs.remove(id)
            detachedTabs.remove(id)
        }
        open(.team, key: teamID, title: String(localized: "Team"))
    }""",
        ),
    ]

    team_view_patches = [
        (
            "    private var team: HelperTeam? { store.team(id: teamID) }",
            """    private var team: HelperTeam? {
        if let exact = store.team(id: teamID) { return exact }
        if teamID.hasPrefix("call-") {
            return store.team(forCall: String(teamID.dropFirst(5)))
        }
        return nil
    }""",
        ),
        (
            """    @Environment(\\.inInspectorTab) private var inInspectorTab

    var body: some View {
        ScrollView {""",
            """    @Environment(\\.inInspectorTab) private var inInspectorTab
    @State private var loadFinished = false

    var body: some View {
        ScrollView {""",
        ),
        (
            """                if let team {
                    sections(team)
                } else {
                    SkeletonRows()
                        .frame(minHeight: 120, alignment: .top)
                }""",
            """                if let team {
                    sections(team)
                } else if loadFinished {
                    StateMessage(
                        symbol: "person.2",
                        title: String(localized: "Team unavailable"),
                        message: String(localized: "This helper team is no longer active or has no saved record."),
                        actionTitle: inInspectorTab ? String(localized: "Close Tab") : nil,
                        action: inInspectorTab ? { conversation.inspector.close("team:\\(teamID)") } : nil
                    )
                    .padding(.vertical, 20)
                } else {
                    SkeletonRows()
                        .frame(minHeight: 120, alignment: .top)
                }""",
        ),
        (
            "        .task { await store.loadStatus() }",
            """        .task(id: "\\(teamID)-\\(store.isConnected)") {
            await store.loadStatus()
            guard team == nil else {
                loadFinished = true
                return
            }
            guard store.isConnected else { return }
            loadFinished = false
            await store.reconcile()
            if team == nil {
                await store.listSavedTrees()
                await store.loadTree(delegationID: teamID)
            }
            loadFinished = true
        }""",
        ),
    ]

    i_text = inspector_target.read_text()
    t_text = team_view_target.read_text()
    if any(i_text.count(exp) != 1 for exp, _ in inspector_patches) or any(t_text.count(exp) != 1 for exp, _ in team_view_patches):
        warning("inspector team tab fix: anchor changed; keeping upstream")
        return False

    for exp, rep in inspector_patches:
        i_text = i_text.replace(exp, rep, 1)
    for exp, rep in team_view_patches:
        t_text = t_text.replace(exp, rep, 1)
    inspector_target.write_text(i_text)
    team_view_target.write_text(t_text)
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=pathlib.Path, default=ROOT)
    parser.add_argument("--report", type=pathlib.Path)
    args = parser.parse_args()

    result = {
        "bot_editor_escape_fix": fix_bot_editor_escape(args.root),
        "helper_team_dedup": apply_helper_team_dedup(args.root),
        "resting_and_local_items_fix": apply_resting_and_local_items_fix(args.root),
        "inspector_team_tab_fix": apply_inspector_team_tab_fix(args.root),
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
