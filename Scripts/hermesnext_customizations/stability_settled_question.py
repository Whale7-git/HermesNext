"""Settled-question missing-anchor stability overlay (#179)."""
from .common import apply_atomic_patches

SQ_PATH = "Packages/HermesKit/Sources/HermesKit/Transcript/SettledQuestion.swift"
CM_PATH = "App/Model/ConversationModel.swift"

SQ_OLD = """            let anchor = after.flatMap { id in items.firstIndex { $0.id == id } }
            let replies = replies(around: anchor, in: items)"""

SQ_NEW = """            let anchor: Int?
            if let after {
                guard let resolved = items.firstIndex(where: { $0.id == after }) else {
                    // #179: non-nil historical anchor absent from loaded transcript.
                    // Never fall through to replies(around: nil), which attaches to the newest reply.
                    continue
                }
                anchor = resolved
            } else {
                anchor = nil
            }
            let replies = replies(around: anchor, in: items)"""

CM_OLD = """        return QuestionPlacement.place(questions, in: merged)
    }"""

CM_NEW = """        // #179: when history is fully loaded, drop settled-question receipts whose non-nil anchor no longer exists.
        if !hasEarlierMessages {
            let liveAnchors = Set(merged.flatMap { row -> [String] in
                if let alias = rowAliases[row.id] { return [row.id, alias] }
                return [row.id]
            })
            let staleIDs = Set(questions.compactMap { after, notice -> String? in
                guard let after, !liveAnchors.contains(after) else { return nil }
                return notice.id
            })
            if !staleIDs.isEmpty {
                localItems.removeAll { staleIDs.contains($0.item.id) }
                for id in staleIDs { localItemDates.removeValue(forKey: id) }
                questions.removeAll { staleIDs.contains($0.notice.id) }
            }
        }
        let resolvedQuestions = questions.map { after, notice -> (after: String?, notice: Notice) in
            guard let after else { return (nil, notice) }
            if let live = merged.first(where: { $0.id == after || rowAliases[$0.id] == after })?.id {
                return (live, notice)
            }
            return (after, notice)
        }
        return QuestionPlacement.place(resolvedQuestions, in: merged)
    }"""


def apply_settled_question_missing_anchor_fix(root):
    """#179: prevent settled-question receipts with missing non-nil anchors from attaching to the newest reply."""
    return apply_atomic_patches(
        [
            (root / SQ_PATH, [(SQ_OLD, SQ_NEW)]),
            (root / CM_PATH, [(CM_OLD, CM_NEW)]),
        ],
        "settled question missing anchor fix",
    )
