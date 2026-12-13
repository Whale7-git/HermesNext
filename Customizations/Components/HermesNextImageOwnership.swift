import Foundation

/// Which kept photos belong to which stored message (#97).
///
/// A stored user row says only how many photos its message carried (`[screenshot]` markers or
/// `@image:` lines, ``StoredImages``), never which files they were: the app keeps its own copy
/// (`SentImageStore`) and has to say which of them a bubble shows. Words and order are not enough.
/// Two photo messages can read the same (a photo sent without words has an empty text part), and a
/// page, a relaunch or a compaction shows one of them without the others, so "the first message
/// with these words" is a different message than the one the photos went with.
///
/// So a group of kept photos carries the stored row Hermes gave its message when a receipt named one
/// (`user_row_id`), and a Bot chat shows a group only where that row matches. It never guesses by
/// words, order or count: anything unconfirmed stays a placeholder, because a wrong photo is worse
/// than none and Send Again must never send another message's.
struct HermesNextImageGroup: Equatable, Sendable {
    /// The group's first file name: its identity in the store.
    let token: String
    /// The words the photos went with (empty for a photo sent without words).
    let text: String
    /// How many photos it holds.
    let count: Int
    /// The stored row Hermes gave the message, when a receipt named one.
    let row: Int?
}

enum HermesNextImageOwnership {
    /// A stored row that shows photos, as the resolver needs it.
    struct Row: Equatable, Sendable {
        let entryID: String
        let text: String
        let count: Int
        let row: Int?
    }

    /// entryID → token of the group it shows. A row that no receipt tied to a group gets none: a
    /// photo sent without words (an empty text part) reads like the next one, so words, order and
    /// count can't say which bubble a kept group belongs to.
    static func claims(rows: [Row], groups: [HermesNextImageGroup]) -> [String: String] {
        var claims: [String: String] = [:]
        var used: Set<String> = []
        for row in rows {
            guard let rowID = row.row else { continue }
            guard let group = groups.first(where: { $0.row == rowID && !used.contains($0.token) }) else { continue }
            guard group.count == row.count else { continue }
            claims[row.entryID] = group.token
            used.insert(group.token)
        }
        return claims
    }

    /// The stored row a transcript entry stands for: Hermes's rows are `m<row id>`, a steered one
    /// `m<row id>-p`; a `local-` one is this device's own and isn't stored yet.
    static func rowID(ofEvent entryID: String) -> Int? {
        guard entryID.hasPrefix("m") else { return nil }
        let digits = entryID.dropFirst().prefix(while: { $0.isNumber })
        guard !digits.isEmpty else { return nil }
        let rest = entryID.dropFirst(1 + digits.count)
        guard rest.isEmpty || rest == "-p" else { return nil }
        return Int(digits)
    }
}
