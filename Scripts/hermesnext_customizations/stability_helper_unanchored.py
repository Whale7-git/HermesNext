"""Keep unanchored helper team attachment live-only and preserve actual completion timestamps (#159)."""
from .stability_common import warning


def apply_helper_team_unanchored_live_fix(root):
    """Prevent finished/failed historical unanchored teams from sticking to newer turns, and use actual completed_at timestamps (#159)."""
    store_target = root / "App/Model/HelperStore.swift"
    tracker_target = root / "Packages/HermesKit/Sources/HermesKit/Helpers/HelperTracker.swift"
    if not store_target.is_file() or not tracker_target.is_file():
        warning("helper team unanchored live fix: source missing; keeping upstream")
        return False

    store_patches = [
        (
            """    struct TeamKey: Equatable {
        let id: String
        let callID: String?
    }""",
            """    struct TeamKey: Equatable {
        let id: String
        let callID: String?
        let isLive: Bool
    }""",
        ),
        (
            """    func unanchoredTeamIDs(claimed: Set<String>) -> [String] {
        teamKeys.filter { key in !claimed.contains(key.id) && !(key.callID.map(claimed.contains) ?? false) }.map(\\.id)
    }""",
            """    func unanchoredTeamIDs(claimed: Set<String>) -> [String] {
        // HermesNext (#159): Only attach live unanchored teams to the latest reply so finished/failed
        // historical teams returned by `subagent.list` never cling to unrelated newer turns.
        teamKeys.filter { key in key.isLive && !claimed.contains(key.id) && !(key.callID.map(claimed.contains) ?? false) }.map(\\.id)
    }""",
        ),
        (
            """    private func updateKeys() {
        let keys = tracker.orderedTeams.map { TeamKey(id: $0.id, callID: $0.callID) }
        if keys != teamKeys { teamKeys = keys }
    }""",
            """    private func updateKeys() {
        let keys = tracker.orderedTeams.map { TeamKey(id: $0.id, callID: $0.callID, isLive: $0.isLive) }
        if keys != teamKeys { teamKeys = keys }
    }""",
        ),
    ]

    tracker_patches = [
        (
            """                if let done = row["completed_at"]?.doubleValue { helper.finishedAt = Date(timeIntervalSince1970: done) }
                team.upsert(helper)
                helperTeam[helper.id] = base
                if team.isFinished, team.finishedAt == nil { team.finishedAt = now }
                teams[base] = team""",
            """                if let done = row["completed_at"]?.doubleValue { helper.finishedAt = Date(timeIntervalSince1970: done) }
                team.upsert(helper)
                helperTeam[helper.id] = base
                // HermesNext (#159): Prefer actual helper completion timestamps over `now` so
                // reconciled historical failures do not accumulate fake wall-clock duration.
                if team.isFinished {
                    if let latestFinish = team.helpers.values.compactMap(\\.finishedAt).max() {
                        team.finishedAt = team.finishedAt.map { max($0, latestFinish) } ?? latestFinish
                    } else if team.finishedAt == nil {
                        team.finishedAt = now
                    }
                }
                teams[base] = team""",
        ),
    ]

    st_text = store_target.read_text(encoding="utf-8")
    tr_text = tracker_target.read_text(encoding="utf-8")
    if any(st_text.count(exp) != 1 for exp, _ in store_patches) or any(tr_text.count(exp) != 1 for exp, _ in tracker_patches):
        warning("helper team unanchored live fix: anchor changed; keeping upstream")
        return False

    for exp, rep in store_patches:
        st_text = st_text.replace(exp, rep, 1)
    for exp, rep in tracker_patches:
        tr_text = tr_text.replace(exp, rep, 1)
    store_target.write_text(st_text, encoding="utf-8")
    tracker_target.write_text(tr_text, encoding="utf-8")
    return True
