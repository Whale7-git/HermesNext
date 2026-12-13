import Foundation
import HermesKit

/// Tracks Bot messages forwarded to the gateway's own queue (`SubmitAnswer.queuedOnGateway`)
/// separately from single-session `GatewayHeldQueue` (#101).
///
/// Unlike `GatewayHeldQueue` (which mirrors `session.resume`'s single-slot `queued` head),
/// gateway-forwarded messages live in the gateway's own queue (`owner_forward.py`), are NOT
/// reported by `session.resume`, and may be pushed per-relay in `session.info`
/// (`pending_submissions`). Reconnecting therefore never treats a missing `session.resume` head
/// as "dropped by gateway" — entries stay in wait state until explicitly terminated by
/// `admission_id` or reconciled FIFO against newly stored user rows.
nonisolated struct HermesNextForwardedQueue<Item> {
    nonisolated struct Entry {
        let admissionID: String?
        let line: String
        let item: Item?
        let after: Int?
        var pendingConfirmation: Bool
    }

    private(set) var entries: [Entry] = []

    var lines: [String] { entries.map(\.line) }
    var isEmpty: Bool { entries.isEmpty }
    var count: Int { entries.count }

    mutating func hold(_ line: String, item: Item?, admissionID: String?, after: Int?) {
        if let admissionID, !admissionID.isEmpty, entries.contains(where: { $0.admissionID == admissionID }) {
            return
        }
        entries.append(Entry(
            admissionID: admissionID,
            line: line,
            item: item,
            after: after,
            pendingConfirmation: false
        ))
    }

    /// Reconnect (`session.resume`) cannot confirm gateway-forwarded items: mark them pending
    /// confirmation and keep them in wait state rather than returning them as dropped.
    mutating func markPendingConfirmation() {
        for index in entries.indices {
            entries[index].pendingConfirmation = true
        }
    }

    /// Process a `session.info` payload's `pending_submissions` array.
    ///
    /// Only updates or removes entries whose `admission_id` explicitly appears in this payload:
    /// - `queued`: confirmed still waiting (`pendingConfirmation = false`).
    /// - `started` / `running` / `completed` / `done`: remove silently (the turn already started).
    /// - `cancelled` / `dropped` / `failed`: remove and return so the caller can hand the whole
    ///   message back to Up Next (held, never auto-resubmitted).
    /// Entries whose `admission_id` is absent from this payload are NEVER removed, because
    /// `owner_forward.py` may push per-relay updates.
    mutating func applyPendingSubmissions(in info: JSONValue) -> [Entry] {
        guard case .array(let rows)? = info["pending_submissions"] else { return [] }
        var terminated: [Entry] = []
        for row in rows {
            guard let admissionID = row["admission_id"]?.stringValue, !admissionID.isEmpty else { continue }
            let status = row["status"]?.stringValue?.lowercased() ?? ""
            guard let index = entries.firstIndex(where: { $0.admissionID == admissionID }) else { continue }
            switch status {
            case "queued":
                entries[index].pendingConfirmation = false
            case "started", "running", "completed", "done":
                entries.remove(at: index)
            case "cancelled", "dropped", "failed":
                terminated.append(entries.remove(at: index))
            default:
                break
            }
        }
        return terminated
    }

    /// Reconcile against newly stored user rows in `rebuild(from:)`:
    /// removes the earliest matching entry (FIFO) for each stored user row with
    /// `id > after`, non-`hidden`, and `!isWaitingInQueue` whose normalized words contain the entry's line.
    @discardableResult
    mutating func reconcile(stored messages: [SessionMessage]) -> Int {
        guard !entries.isEmpty else { return 0 }
        var available: [(id: Int, words: String)] = messages.compactMap { msg in
            guard msg.role == "user",
                  msg.displayKind != "hidden",
                  !msg.isWaitingInQueue,
                  let id = msg.id else { return nil }
            let words = Self.words(msg.content.text)
            guard !words.isEmpty else { return nil }
            return (id: id, words: words)
        }
        guard !available.isEmpty else { return 0 }
        var removed = 0
        var remaining: [Entry] = []
        for entry in entries {
            let needle = Self.words(entry.line)
            guard !needle.isEmpty else {
                remaining.append(entry)
                continue
            }
            let minRow = entry.after ?? -1
            if let matchIndex = available.firstIndex(where: { $0.id > minRow && $0.words.contains(needle) }) {
                if let range = available[matchIndex].words.range(of: needle) {
                    available[matchIndex].words.removeSubrange(range)
                }
                removed += 1
            } else {
                remaining.append(entry)
            }
        }
        entries = remaining
        return removed
    }

    mutating func removeAll() {
        entries = []
    }

    private static func words(_ text: String) -> String {
        text.split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }
}

extension HermesNextForwardedQueue: Sendable where Item: Sendable {}
extension HermesNextForwardedQueue.Entry: Sendable where Item: Sendable {}
