import Foundation
import HermesKit

/// Tracks Bot messages forwarded to the gateway's own queue (`SubmitAnswer.queuedOnGateway`)
/// separately from single-session `GatewayHeldQueue` (#101, #111).
///
/// Unlike `GatewayHeldQueue` (which mirrors `session.resume`'s single-slot `queued` head),
/// gateway-forwarded messages live in the gateway's own queue (`owner_forward.py`), are NOT
/// reported by `session.resume`, and `pending_submissions` only lists still-queued items (or `[]`
/// once drained). Entries therefore stay in wait state across reconnects and settle via:
/// 1. Explicit `pending_submissions` status or `prompt.receipt` lookup when an `admission_id`
///    disappears from `pending_submissions`, and
/// 2. FIFO reconciliation against newly stored user rows (supporting text, image, file, and voice).
nonisolated struct HermesNextForwardedQueue<Item> {
    nonisolated struct Entry {
        let admissionID: String?
        let line: String
        let rawText: String
        let imageCount: Int
        let fileNames: [String]
        let isVoice: Bool
        let item: Item?
        let after: Int?
        var pendingConfirmation: Bool
    }

    private(set) var entries: [Entry] = []

    var lines: [String] { entries.map(\.line) }
    var isEmpty: Bool { entries.isEmpty }
    var count: Int { entries.count }

    mutating func hold(
        _ line: String,
        item: Item?,
        admissionID: String?,
        after: Int?,
        rawText: String = "",
        imageCount: Int = 0,
        fileNames: [String] = [],
        isVoice: Bool = false
    ) {
        if let admissionID, !admissionID.isEmpty, entries.contains(where: { $0.admissionID == admissionID }) {
            return
        }
        entries.append(Entry(
            admissionID: admissionID,
            line: line,
            rawText: rawText,
            imageCount: imageCount,
            fileNames: fileNames,
            isVoice: isVoice,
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
    /// Updates or removes entries whose `admission_id` explicitly appears in this payload:
    /// - `queued`: confirmed still waiting (`pendingConfirmation = false`).
    /// - `started` / `running` / `completed` / `done`: remove silently (the turn already started).
    /// - `cancelled` / `dropped` / `failed`: remove and return so the caller can hand the whole
    ///   message back to Up Next (held, never auto-resubmitted).
    /// Entries absent from `pending_submissions` are NOT blindly dropped here; callers inspect
    /// `missingAdmissionIDs(in:)` to verify them via `prompt.receipt` (#111).
    mutating func applyPendingSubmissions(in info: JSONValue) -> [Entry] {
        guard case .array(let rows)? = info["pending_submissions"] else { return [] }
        var terminated: [Entry] = []
        for row in rows {
            guard let admissionID = row["admission_id"]?.stringValue, !admissionID.isEmpty else { continue }
            let status = row["status"]?.stringValue?.lowercased() ?? ""
            if let returned = applyReceipt(admissionID: admissionID, status: status) {
                terminated.append(returned)
            }
        }
        return terminated
    }

    /// Returns tracked `admission_id`s that are absent from a `session.info` `pending_submissions`
    /// array so the caller can query `prompt.receipt` to settle them (#111).
    func missingAdmissionIDs(in info: JSONValue) -> [String] {
        guard !entries.isEmpty, case .array(let rows)? = info["pending_submissions"] else { return [] }
        let present = Set(rows.compactMap { $0["admission_id"]?.stringValue }.filter { !$0.isEmpty })
        return entries.compactMap { entry in
            guard let aid = entry.admissionID, !aid.isEmpty, !present.contains(aid) else { return nil }
            return aid
        }
    }

    /// Applies an authoritative status (from `pending_submissions` or `prompt.receipt`) for a
    /// tracked `admission_id`. Returns the removed entry only when it was terminated without
    /// starting a turn so the caller can return it to Up Next.
    @discardableResult
    mutating func applyReceipt(admissionID: String, status: String) -> Entry? {
        guard let index = entries.firstIndex(where: { $0.admissionID == admissionID }) else { return nil }
        switch status.trimmingCharacters(in: .whitespacesAndNewlines).lowercased() {
        case "queued", "pending":
            entries[index].pendingConfirmation = false
            return nil
        case "started", "running", "completed", "done", "delivered", "accepted":
            entries.remove(at: index)
            return nil
        case "cancelled", "canceled", "dropped", "failed", "rejected", "expired", "not_found", "unknown":
            return entries.remove(at: index)
        default:
            return nil
        }
    }

    /// Reconcile against newly stored user rows in `rebuild(from:)`:
    /// removes the earliest matching entry (FIFO) for each stored user row with
    /// `id > after`, non-`hidden`, and `!isWaitingInQueue`, supporting text, image-only,
    /// file-only, and voice-only forwarded messages (#111).
    @discardableResult
    mutating func reconcile(stored messages: [SessionMessage]) -> Int {
        guard !entries.isEmpty else { return 0 }
        var available: [(id: Int, raw: String, words: String, hasImages: Bool, hasVoice: Bool)] = messages.compactMap { msg in
            guard msg.role == "user",
                  msg.displayKind != "hidden",
                  !msg.isWaitingInQueue,
                  let id = msg.id else { return nil }
            let raw = msg.typedAsk ?? msg.content.text
            let words = Self.words(raw)
            let hasImages = !msg.content.imageURLs.isEmpty || Self.looksLikeImageMessage(raw)
            let hasVoice = Self.looksLikeVoiceMessage(raw)
            guard !words.isEmpty || hasImages || hasVoice else { return nil }
            return (id: id, raw: raw, words: words, hasImages: hasImages, hasVoice: hasVoice)
        }
        guard !available.isEmpty else { return 0 }
        var removed = 0
        var remaining: [Entry] = []
        for entry in entries {
            let minRow = entry.after ?? -1
            let rawWords = Self.words(entry.rawText)
            if !rawWords.isEmpty {
                if let matchIndex = available.firstIndex(where: { $0.id > minRow && $0.words.contains(rawWords) }) {
                    if let range = available[matchIndex].words.range(of: rawWords) {
                        available[matchIndex].words.removeSubrange(range)
                    }
                    removed += 1
                } else {
                    remaining.append(entry)
                }
            } else if entry.isVoice {
                if let matchIndex = available.firstIndex(where: { candidate in
                    candidate.id > minRow && (
                        candidate.hasVoice
                        || entry.fileNames.contains(where: { candidate.raw.localizedCaseInsensitiveContains($0) })
                    )
                }) {
                    available.remove(at: matchIndex)
                    removed += 1
                } else {
                    remaining.append(entry)
                }
            } else if !entry.fileNames.isEmpty {
                if let matchIndex = available.firstIndex(where: { candidate in
                    candidate.id > minRow && entry.fileNames.contains(where: { candidate.raw.localizedCaseInsensitiveContains($0) })
                }) {
                    available.remove(at: matchIndex)
                    removed += 1
                } else {
                    remaining.append(entry)
                }
            } else if entry.imageCount > 0 {
                if let matchIndex = available.firstIndex(where: { $0.id > minRow && $0.hasImages }) {
                    available.remove(at: matchIndex)
                    removed += 1
                } else {
                    remaining.append(entry)
                }
            } else {
                let needle = Self.words(entry.line)
                guard !needle.isEmpty else {
                    remaining.append(entry)
                    continue
                }
                if let matchIndex = available.firstIndex(where: { $0.id > minRow && $0.words.contains(needle) }) {
                    if let range = available[matchIndex].words.range(of: needle) {
                        available[matchIndex].words.removeSubrange(range)
                    }
                    removed += 1
                } else {
                    remaining.append(entry)
                }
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

    private static func looksLikeImageMessage(_ raw: String) -> Bool {
        raw.contains("[screenshot]")
            || raw.localizedCaseInsensitiveContains("@image:")
            || raw.localizedCaseInsensitiveContains("[image")
            || raw.contains("![")
            || raw.localizedCaseInsensitiveContains("<image")
    }

    private static func looksLikeVoiceMessage(_ raw: String) -> Bool {
        raw.contains("MEDIA:")
            || raw.localizedCaseInsensitiveContains(".m4a")
            || raw.localizedCaseInsensitiveContains(".ogg")
            || raw.localizedCaseInsensitiveContains(".wav")
            || raw.localizedCaseInsensitiveContains(".mp3")
            || raw.localizedCaseInsensitiveContains("[voice")
            || raw.localizedCaseInsensitiveContains("[audio")
    }
}

extension HermesNextForwardedQueue: Sendable where Item: Sendable {}
extension HermesNextForwardedQueue.Entry: Sendable where Item: Sendable {}
