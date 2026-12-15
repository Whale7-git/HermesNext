"""#97: which kept photos a stored message shows (build-time patch bodies).

Words alone don't say it: two photo messages can read the same, and a page, a relaunch or a
compaction shows one of them without the others. The store keeps each send's photos with the stored
row Hermes gave its message, and the resolver in
`Customizations/Components/HermesNextImageOwnership.swift` only shows a group it can tie to a row.
"""

import pathlib

COMPONENT = "Customizations/Components/HermesNextImageOwnership.swift"
COMPONENT_TARGET = "App/HermesNext/HermesNextImageOwnership.swift"
STORE = "App/Model/ImageAttachment.swift"
MODEL = "App/Model/ConversationModel.swift"


def _replace(text, old, new, label):
    if text.count(old) != 1:
        raise ValueError(f"{label}: anchor changed")
    return text.replace(old, new, 1)


# --- App/Model/ImageAttachment.swift: the store keeps the row each send got ------------------

OLD_INDEX = """    private var index: [String: [[String]]] = [:]
    private var loaded = false
"""

NEW_INDEX = """    private var index: [String: [Group]] = [:]
    /// The group each send waits for, by the message's own id (`submissionID`), until a receipt
    /// names the stored row Hermes gave it (`user_row_id`).
    private var pending: [String: String] = [:]
    /// The highest stored row this chat showed. A compaction rewrites a chat's rows, and a row id
    /// kept from before then stands for another message (`noteHighRow`).
    private var highRows: [String: Int] = [:]
    private var loaded = false
"""

OLD_GROUPS = """    private static func key(conversation: String, text: String) -> String {
        conversation + "\\u{1F}" + text.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    func remember(_ images: [ImageAttachment], conversation: String, text: String) {
        guard !images.isEmpty else { return }
        loadIfNeeded()
        let files = images.map { (name: $0.id.uuidString + ".jpg", data: $0.jpegData) }
        let names = files.map(\\.name)
        for (image, name) in zip(images, names) { recent[name] = image }
        index[Self.key(conversation: conversation, text: text), default: []].append(names)
        // Written off the main thread, in order; until then `recent` answers for them.
        let directory = self.directory, indexURL = self.indexURL, index = self.index
        Self.writes.async { [weak self] in
            do {
                try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
                for file in files {
                    try file.data.write(to: directory.appending(path: file.name), options: .atomic)
                }
                try JSONEncoder().encode(index).write(to: indexURL, options: .atomic)
            } catch {
                // Losing a local preview is harmless; the message itself was sent.
            }
            Task { @MainActor [weak self] in
                for name in names { self?.recent[name] = nil }
            }
        }
    }

    /// Images for the `occurrence`-th user message with this text in the conversation.
    func images(conversation: String, text: String, occurrence: Int) -> [ImageAttachment] {
        slots(conversation: conversation, text: text, occurrence: occurrence).compactMap { slot in
            switch slot {
            case .ready(let image): image
            case .file(let id, let url): (try? Data(contentsOf: url)).flatMap { ImageAttachment(jpegData: $0, id: id) }
            }
        }
    }

    /// One of a message's images: in memory already, or a file to read.
    enum Slot {
        case ready(ImageAttachment)
        case file(id: UUID, url: URL)
    }

    /// `images` without reading anything: what's at hand, and which files hold the rest (for
    /// `read`, off the main thread).
    func slots(conversation: String, text: String, occurrence: Int) -> [Slot] {
        loadIfNeeded()
        guard let sets = index[Self.key(conversation: conversation, text: text)], occurrence < sets.count else { return [] }
        return sets[occurrence].map { name in
            if let image = recent[name] { return .ready(image) }
            return .file(id: UUID(uuidString: String(name.dropLast(4))) ?? UUID(), url: directory.appending(path: name))
        }
    }
"""

NEW_GROUPS = """    /// One send's photos: the files, the words they went with, and the stored row Hermes gave the
    /// message once a receipt named one. A group without a row is only shown when it is the one
    /// message that can be it (`HermesNextImageOwnership`).
    nonisolated struct Group: Codable, Equatable, Sendable {
        var id: String
        var names: [String]
        var text: String
        var row: Int?

        var token: String { id }
    }

    /// What the index holds on disk: this build's groups, the sends waiting for a row, and the
    /// highest row each chat showed.
    nonisolated struct Stored: Codable, Sendable {
        var groups: [String: [Group]]
        var pending: [String: String]?
        var highRows: [String: Int]?
    }

    private static let separator = "\\u{1F}"

    private static func key(conversation: String, text: String) -> String {
        conversation + separator + text.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// Keeps these photos for the message `submission` is sending and answers its group's token, so
    /// the stored row Hermes gives it can be bound to them (`bind(submission:row:)`). One submission
    /// keeps one group: a retried send never keeps its photos twice.
    @discardableResult
    func remember(_ images: [ImageAttachment], conversation: String, text: String, submission: String? = nil) -> String? {
        guard !images.isEmpty else { return nil }
        loadIfNeeded()
        if let submission, let token = pending[submission],
           index.values.contains(where: { groups in groups.contains { $0.id == token } }) {
            return token
        }
        let files = images.map { (name: $0.id.uuidString + ".jpg", data: $0.jpegData) }
        let names = files.map(\\.name)
        let group = Group(id: UUID().uuidString, names: names, text: text, row: nil)
        for (image, name) in zip(images, names) { recent[name] = image }
        index[Self.key(conversation: conversation, text: text), default: []].append(group)
        if let submission { pending[submission] = group.id }
        // Until the files are on disk `recent` answers for them.
        save(files, clearRecent: names)
        return group.id
    }

    /// Binds the photos a send kept to the stored row Hermes gave its message.
    func bind(submission: String, row: Int) {
        loadIfNeeded()
        guard let token = pending[submission] else { return }
        pending[submission] = nil
        for (key, groups) in index {
            guard let position = groups.firstIndex(where: { $0.id == token }) else { continue }
            index[key]?[position].row = row
            break
        }
        save()
    }

    /// The groups this chat kept, as `HermesNextImageOwnership` reads them.
    func groups(conversation: String) -> [HermesNextImageGroup] {
        loadIfNeeded()
        var kept: [HermesNextImageGroup] = []
        for key in index.keys.filter({ $0.hasPrefix(conversation + Self.separator) }).sorted() {
            for group in index[key] ?? [] where !group.names.isEmpty {
                kept.append(HermesNextImageGroup(token: group.id, text: group.text,
                                                 count: group.names.count, row: group.row))
            }
        }
        return kept
    }

    /// Notes the highest stored row this chat showed: when it falls, a compaction rewrote the chat
    /// and the rows kept here stand for other messages, so they're forgotten.
    func noteHighRow(_ row: Int, conversation: String) {
        guard row > 0 else { return }
        loadIfNeeded()
        if let seen = highRows[conversation], row < seen {
            forgetRows(conversation: conversation)
        }
        if highRows[conversation] != row {
            highRows[conversation] = row
            save()
        }
    }

    /// Forgets which stored rows bound this chat's groups (a compaction rewrote them).
    func forgetRows(conversation: String) {
        loadIfNeeded()
        let prefix = conversation + Self.separator
        var changed = false
        for (key, groups) in index where key.hasPrefix(prefix) {
            guard groups.contains(where: { $0.row != nil }) else { continue }
            index[key] = groups.map { group in
                var unbound = group
                unbound.row = nil
                return unbound
            }
            changed = true
        }
        if changed { save() }
    }

    /// One group's images: in memory already, or a file to read (`read`).
    enum Slot {
        case ready(ImageAttachment)
        case file(id: UUID, url: URL)
    }

    /// Images for the `occurrence`-th user message with this text in the conversation (a normal
    /// chat's lookup, unchanged).
    func images(conversation: String, text: String, occurrence: Int) -> [ImageAttachment] {
        slots(conversation: conversation, text: text, occurrence: occurrence).compactMap { slot in
            switch slot {
            case .ready(let image): image
            case .file(let id, let url): (try? Data(contentsOf: url)).flatMap { ImageAttachment(jpegData: $0, id: id) }
            }
        }
    }

    /// `images` without reading anything: what's at hand, and which files hold the rest (for
    /// `read`, off the main thread).
    func slots(conversation: String, text: String, occurrence: Int) -> [Slot] {
        loadIfNeeded()
        guard let sets = index[Self.key(conversation: conversation, text: text)], occurrence < sets.count else { return [] }
        return slots(of: sets[occurrence].id)
    }

    /// The slots of one group: what's at hand, and which files hold the rest (for `read`, off the
    /// main thread).
    func slots(of token: String) -> [Slot] {
        loadIfNeeded()
        guard let group = group(token) else { return [] }
        return group.names.map { name in
            if let image = recent[name] { return .ready(image) }
            return .file(id: UUID(uuidString: String(name.dropLast(4))) ?? UUID(), url: directory.appending(path: name))
        }
    }

    /// A group's images, reading its files.
    func images(of token: String) -> [ImageAttachment] {
        slots(of: token).compactMap { slot in
            switch slot {
            case .ready(let image): image
            case .file(let id, let url): (try? Data(contentsOf: url)).flatMap { ImageAttachment(jpegData: $0, id: id) }
            }
        }
    }

    private func group(_ token: String) -> Group? {
        for groups in index.values {
            if let group = groups.first(where: { $0.id == token }) { return group }
        }
        return nil
    }

    /// Writes the index, and any new files before it, off the main thread in order.
    private func save(_ files: [(name: String, data: Data)] = [], clearRecent names: [String] = []) {
        let directory = self.directory, indexURL = self.indexURL
        let encodedIndex = try? JSONEncoder().encode(Stored(groups: index, pending: pending, highRows: highRows))
        Self.writes.async { [weak self] in
            do {
                try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
                for file in files {
                    try file.data.write(to: directory.appending(path: file.name), options: .atomic)
                }
            } catch {
                // Losing a local preview is harmless; the message itself was sent.
            }
            if let encodedIndex {
                try? encodedIndex.write(to: indexURL, options: .atomic)
            }
            if !names.isEmpty {
                Task { @MainActor [weak self] in
                    for name in names { self?.recent[name] = nil }
                }
            }
        }
    }
"""

OLD_LOAD = """    private func loadIfNeeded() {
        guard !loaded else { return }
        loaded = true
        if let data = try? Data(contentsOf: indexURL), let stored = try? JSONDecoder().decode([String: [[String]]].self, from: data) {
            index = stored
        }
    }
"""

NEW_LOAD = """    private func loadIfNeeded() {
        guard !loaded else { return }
        loaded = true
        guard let data = try? Data(contentsOf: indexURL) else { return }
        if let stored = try? JSONDecoder().decode(Stored.self, from: data) {
            index = stored.groups
            pending = stored.pending ?? [:]
            highRows = stored.highRows ?? [:]
            return
        }
        // Kept by a build from before #97: the groups stay, unbound, so the resolver shows one only
        // where it is the only message that can be it.
        guard let legacy = try? JSONDecoder().decode([String: [[String]]].self, from: data) else { return }
        var converted: [String: [Group]] = [:]
        for (key, sets) in legacy {
            let text: String
            if let mark = key.range(of: Self.separator)?.upperBound {
                text = String(key[mark...])
            } else {
                text = ""
            }
            let groups = sets.filter { !$0.isEmpty }.map {
                Group(id: UUID().uuidString, names: $0, text: text, row: nil)
            }
            if !groups.isEmpty { converted[key] = groups }
        }
        index = converted
    }
"""

OLD_MOVE = """        let indexURL = self.indexURL, index = self.index
        Self.writes.async { try? JSONEncoder().encode(index).write(to: indexURL, options: .atomic) }
"""

NEW_MOVE = """        if let row = highRows[old] {
            highRows[old] = nil
            highRows[new] = row
        }
        save()
"""


def transform_store(text):
    """`SentImageStore` keeps the stored row each send got, and only shows a group it can tie."""
    for old, new, label in (
        (OLD_INDEX, NEW_INDEX, "sent image store index"),
        (OLD_GROUPS, NEW_GROUPS, "sent image store groups"),
        (OLD_LOAD, NEW_LOAD, "sent image store load"),
        (OLD_MOVE, NEW_MOVE, "sent image store move"),
    ):
        text = _replace(text, old, new, label)
    return text


# --- App/Model/ConversationModel.swift: resolve and bind --------------------------------------

OLD_RESOLVE = """    /// The images `resolveImages` would read for these rows, read off the main thread first, so
    /// building the rows finds them in memory. (Rows aren't redrawn for images that arrive later.)
    private func preloadImages(for items: [TranscriptItem]) async {
        guard let store = workspace?.imageStore, let key = stableKey else { return }
        var wanted: [(entryID: String, slots: [SentImageStore.Slot])] = []
        var occurrences: [String: Int] = [:]
        for item in items {
            guard case .user(let entry) = item, entry.imagePlaceholderCount > 0 else { continue }
            let occurrence = occurrences[entry.text, default: 0]
            occurrences[entry.text] = occurrence + 1
            guard userImages[entry.id] == nil else { continue }
            let slots = store.slots(conversation: key, text: entry.text, occurrence: occurrence)
            if !slots.isEmpty { wanted.append((entry.id, slots)) }
        }
        let files = wanted.flatMap(\\.slots).compactMap { slot -> URL? in
            if case .file(_, let url) = slot { url } else { nil }
        }
        guard !files.isEmpty else { return }
        let contents = await SentImageStore.read(files)
        for (entryID, slots) in wanted where userImages[entryID] == nil {
            let images = slots.compactMap { slot -> ImageAttachment? in
                switch slot {
                case .ready(let image): image
                case .file(let id, let url): contents[url].flatMap { ImageAttachment(jpegData: $0, id: id) }
                }
            }
            if !images.isEmpty { userImages[entryID] = images }
        }
    }

    /// Re-attaches locally kept images to user messages the server stored with photo lines
    /// (`@image:` paths and `[screenshot]` placeholders, ``StoredImages``).
    private func resolveImages(in items: [TranscriptItem]) {
        guard let store = workspace?.imageStore, let key = stableKey else { return }
        var occurrences: [String: Int] = [:]
        for item in items {
            guard case .user(let entry) = item, entry.imagePlaceholderCount > 0 else { continue }
            let occurrence = occurrences[entry.text, default: 0]
            occurrences[entry.text] = occurrence + 1
            if userImages[entry.id] == nil {
                let images = store.images(conversation: key, text: entry.text, occurrence: occurrence)
                if !images.isEmpty { userImages[entry.id] = images }
            }
        }
    }
"""

NEW_RESOLVE = """    /// The photos a Bot row shows: only the group a receipt bound to that row (#97). A photo sent
    /// without words reads like the next one, so nothing here guesses by words, order or count: a
    /// row that can't be tied to a group keeps its placeholder instead of another message's photo.
    private func imageClaims(_ items: [TranscriptItem]) -> [(entryID: String, token: String)] {
        guard isBotChat, let store = workspace?.imageStore, let key = stableKey else { return [] }
        var rows: [HermesNextImageOwnership.Row] = []
        for item in items {
            guard case .user(let entry) = item, entry.imagePlaceholderCount > 0 else { continue }
            rows.append(HermesNextImageOwnership.Row(entryID: entry.id, text: entry.text,
                                                     count: entry.imagePlaceholderCount,
                                                     row: HermesNextImageOwnership.rowID(ofEvent: entry.id)))
        }
        guard !rows.isEmpty else { return [] }
        // A compaction rewrites a chat's rows: the chat's newest row falls, and the ids kept before
        // it then stand for other messages. The chat's newest row, not the loaded page's.
        store.noteHighRow(rawMessages.compactMap(\\.id).max() ?? 0, conversation: key)
        let claims = HermesNextImageOwnership.claims(rows: rows, groups: store.groups(conversation: key))
        return rows.compactMap { row in claims[row.entryID].map { (entryID: row.entryID, token: $0) } }
    }

    /// The images `resolveImages` would read for these rows, read off the main thread first, so
    /// building the rows finds them in memory. (Rows aren't redrawn for images that arrive later.)
    private func preloadImages(for items: [TranscriptItem]) async {
        guard let store = workspace?.imageStore, let key = stableKey else { return }
        var wanted: [(entryID: String, slots: [SentImageStore.Slot])] = []
        if isBotChat {
            for claim in imageClaims(items) where userImages[claim.entryID] == nil {
                let slots = store.slots(of: claim.token)
                if !slots.isEmpty { wanted.append((claim.entryID, slots)) }
            }
        } else {
            var occurrences: [String: Int] = [:]
            for item in items {
                guard case .user(let entry) = item, entry.imagePlaceholderCount > 0 else { continue }
                let occurrence = occurrences[entry.text, default: 0]
                occurrences[entry.text] = occurrence + 1
                guard userImages[entry.id] == nil else { continue }
                let slots = store.slots(conversation: key, text: entry.text, occurrence: occurrence)
                if !slots.isEmpty { wanted.append((entry.id, slots)) }
            }
        }
        let files = wanted.flatMap(\\.slots).compactMap { slot -> URL? in
            if case .file(_, let url) = slot { url } else { nil }
        }
        guard !files.isEmpty else { return }
        let contents = await SentImageStore.read(files)
        for (entryID, slots) in wanted where userImages[entryID] == nil {
            let images = slots.compactMap { slot -> ImageAttachment? in
                switch slot {
                case .ready(let image): image
                case .file(let id, let url): contents[url].flatMap { ImageAttachment(jpegData: $0, id: id) }
                }
            }
            if !images.isEmpty { userImages[entryID] = images }
        }
    }

    /// Re-attaches locally kept images to user messages the server stored with photo lines
    /// (`@image:` paths and `[screenshot]` placeholders, ``StoredImages``). A Bot row shows a group
    /// only where a receipt tied it to that row; a normal chat keeps its order-based lookup.
    private func resolveImages(in items: [TranscriptItem]) {
        guard let store = workspace?.imageStore, let key = stableKey else { return }
        if isBotChat {
            let claims = imageClaims(items)
            let claimed = Set(claims.map(\\.entryID))
            for claim in claims {
                let images = store.images(of: claim.token)
                userImages[claim.entryID] = images.isEmpty ? nil : images
            }
            // A page rebuilt with other photos bound (or with none) must not keep showing what this
            // device resolved for it earlier.
            for item in items {
                guard case .user(let entry) = item, entry.imagePlaceholderCount > 0 else { continue }
                guard !claimed.contains(entry.id), HermesNextImageOwnership.rowID(ofEvent: entry.id) != nil else { continue }
                userImages[entry.id] = nil
            }
            return
        }
        var occurrences: [String: Int] = [:]
        for item in items {
            guard case .user(let entry) = item, entry.imagePlaceholderCount > 0 else { continue }
            let occurrence = occurrences[entry.text, default: 0]
            occurrences[entry.text] = occurrence + 1
            if userImages[entry.id] == nil {
                let images = store.images(conversation: key, text: entry.text, occurrence: occurrence)
                if !images.isEmpty { userImages[entry.id] = images }
            }
        }
    }
"""

OLD_START = """        userImages[entry.id] = images
        armedSteers = []
"""

NEW_START = """        userImages[entry.id] = images
        if isBotChat, !images.isEmpty, let key = stableKey {
            // Kept under the message's own id, so the row Hermes gives it can be bound to them
            // (`bind(submission:row:)`, #97). A normal chat keeps its own order-based write.
            workspace?.imageStore.remember(images, conversation: key, text: text, submission: id.uuidString)
        }
        armedSteers = []
"""

OLD_RUN_TURN_REMEMBER = """                    if !remembered, !images.isEmpty, let key = stableKey {
                        workspace.imageStore.remember(images, conversation: key, text: text)
                        remembered = true
                    }
"""

_UNUSED_RUN_TURN_REMEMBER = """                    if !remembered, !images.isEmpty, let key = stableKey {
                        // Kept with the message already (`start`): a retried send re-registers the
                        // same submission instead of keeping its photos twice.
                        workspace.imageStore.remember(images, conversation: key, text: text,
                                                      submission: entryID.isEmpty ? nil : entryID)
                        remembered = true
                    }
"""

OLD_GATEWAY_REMEMBER = """                if !images.isEmpty, let key = stableKey {
                    workspace?.imageStore.remember(images, conversation: key, text: text)
                }
"""

NEW_GATEWAY_REMEMBER = """                if !images.isEmpty, let key = stableKey {
                    if isBotChat {
                        // One group per message: the same submission keeps one, and the row Hermes
                        // names below is bound to it (#97).
                        workspace?.imageStore.remember(images, conversation: key, text: text,
                                                       submission: messageID.uuidString)
                    } else {
                        workspace?.imageStore.remember(images, conversation: key, text: text)
                    }
                }
"""

OLD_OUTCOME = """                let outcome = SubmitAnswer(result: answer)
                guard outcome.ownsTheNextTurn else {
"""

NEW_OUTCOME = """                let outcome = SubmitAnswer(result: answer)
                if let row = outcome.userRowID {
                    // The message's stored row: only this says which bubble these photos are (#97).
                    workspace?.imageStore.bind(submission: messageID.uuidString, row: row)
                    hermesNextPendingImageSubmissionID = nil
                } else if isBotChat, !images.isEmpty {
                    // Session authority (.admitted) and gateway-forwarded (.queuedOnGateway) receipts
                    // omit user_row_id on submit (#112); bind once persisted_turn or admission reports it.
                    if outcome.ownsTheNextTurn {
                        hermesNextPendingImageSubmissionID = messageID.uuidString
                    }
                    switch outcome {
                    case .admitted(let admissionID), .queuedOnGateway(let admissionID):
                        if let admissionID, !admissionID.isEmpty {
                            hermesNextAdmissionImageSubmissions[admissionID] = messageID.uuidString
                        }
                    default:
                        break
                    }
                }
                guard outcome.ownsTheNextTurn else {
"""

OLD_HOLD_REMEMBER = """                if !item.images.isEmpty, let key = stableKey {
                    workspace?.imageStore.remember(item.images, conversation: key, text: item.text)
                }
"""

NEW_HOLD_REMEMBER = """                if !item.images.isEmpty, let key = stableKey {
                    workspace?.imageStore.remember(item.images, conversation: key, text: item.text,
                                                   submission: item.id.uuidString)
                }
"""

OLD_HOLD_RESULT = """                if SubmitAnswer(result: result).startedItsTurn {
"""

NEW_HOLD_RESULT = """                let hermesNextHoldOutcome = SubmitAnswer(result: result)
                if let row = hermesNextHoldOutcome.userRowID {
                    // A held message waits in Hermes's queue: when its answer names the stored row,
                    // its photos are bound to it (#97).
                    workspace?.imageStore.bind(submission: item.id.uuidString, row: row)
                } else if isBotChat, !item.images.isEmpty {
                    if hermesNextHoldOutcome.ownsTheNextTurn {
                        hermesNextPendingImageSubmissionID = item.id.uuidString
                    }
                    switch hermesNextHoldOutcome {
                    case .admitted(let admissionID), .queuedOnGateway(let admissionID):
                        if let admissionID, !admissionID.isEmpty {
                            hermesNextAdmissionImageSubmissions[admissionID] = item.id.uuidString
                        }
                    default:
                        break
                    }
                }
                if SubmitAnswer(result: result).startedItsTurn {
"""

OLD_SEND_AGAIN = """    /// Send Again: the same message as a new turn.
    func sendAgain(_ entry: UserEntry) {
        sendOrQueue(QueuedFollowUp(text: entry.text, parts: entry.parts, skills: entry.skillNames, images: images(for: entry)))
    }
"""

NEW_SEND_AGAIN = """    /// Send Again: the same message as a new turn. In a Bot Chat a message whose photos this device
    /// can't tie to it goes without them, never with another message's (#97): the card says so.
    func sendAgain(_ entry: UserEntry) {
        let images = images(for: entry)
        if isBotChat, entry.imagePlaceholderCount > images.count {
            addReceipt(String(localized: "Not sent · this message's photos can't be confirmed on this device. Add them again in the composer."), symbol: "info.circle")
            return
        }
        sendOrQueue(QueuedFollowUp(text: entry.text, parts: entry.parts, skills: entry.skillNames, images: images))
    }
"""


OLD_USER_IMAGES_PROP = """    @ObservationIgnored private var userImages: [String: [ImageAttachment]] = [:]
"""

NEW_USER_IMAGES_PROP = """    @ObservationIgnored private var userImages: [String: [ImageAttachment]] = [:]
    @ObservationIgnored private var hermesNextPendingImageSubmissionID: String?
    @ObservationIgnored private var hermesNextAdmissionImageSubmissions: [String: String] = [:]
"""

OLD_FINISH_PERSISTED = """                guard finished.persisted?.isStored(in: fetched.messages)
                        ?? TranscriptBuilder.holdsTurn(fetched.messages, after: newestBefore, stopped: stoppedByUser) else { continue }
                transcript = fetched
"""

NEW_FINISH_PERSISTED = """                guard finished.persisted?.isStored(in: fetched.messages)
                        ?? TranscriptBuilder.holdsTurn(fetched.messages, after: newestBefore, stopped: stoppedByUser) else { continue }
                if let row = finished.persisted?.userRowID, let submissionID = hermesNextPendingImageSubmissionID {
                    workspace?.imageStore.bind(submission: submissionID, row: row)
                    hermesNextPendingImageSubmissionID = nil
                }
                transcript = fetched
"""

OLD_FINISH_CLEAR_LIVE = """            pendingUser = nil
            redirectedParts = []
            live = nil
"""

NEW_FINISH_CLEAR_LIVE = """            if let row = finished.persisted?.userRowID, let submissionID = hermesNextPendingImageSubmissionID {
                workspace?.imageStore.bind(submission: submissionID, row: row)
            }
            hermesNextPendingImageSubmissionID = nil
            pendingUser = nil
            redirectedParts = []
            live = nil
"""

OLD_SESSION_REPORTED = """            // Another device switched this chat's model (`config.set`).
            sessionReported(event.payload)
"""

NEW_SESSION_REPORTED = """            // Another device switched this chat's model (`config.set`).
            sessionReported(event.payload)
            if !hermesNextAdmissionImageSubmissions.isEmpty, case .array(let pendingRows)? = event.payload["pending_submissions"] {
                for pendingRow in pendingRows {
                    guard let aid = pendingRow["admission_id"]?.stringValue,
                          let submissionID = hermesNextAdmissionImageSubmissions[aid],
                          let row = pendingRow["user_row_id"]?.truncatedIntValue else { continue }
                    workspace?.imageStore.bind(submission: submissionID, row: row)
                    hermesNextAdmissionImageSubmissions.removeValue(forKey: aid)
                }
            }
"""


def transform_model(text):
    """`ConversationModel` keeps photos under the message's own id and shows only tied rows."""
    for old, new, label in (
        (OLD_USER_IMAGES_PROP, NEW_USER_IMAGES_PROP, "image ownership pending state"),
        (OLD_RESOLVE, NEW_RESOLVE, "image resolve"),
        (OLD_START, NEW_START, "image remember on send"),
        (OLD_GATEWAY_REMEMBER, NEW_GATEWAY_REMEMBER, "image remember gateway turn"),
        (OLD_OUTCOME, NEW_OUTCOME, "image bind on receipt"),
        (OLD_HOLD_REMEMBER, NEW_HOLD_REMEMBER, "image remember held message"),
        (OLD_HOLD_RESULT, NEW_HOLD_RESULT, "image bind held receipt"),
        (OLD_FINISH_PERSISTED, NEW_FINISH_PERSISTED, "image bind on persisted turn"),
        (OLD_FINISH_CLEAR_LIVE, NEW_FINISH_CLEAR_LIVE, "image clear pending submission"),
        (OLD_SESSION_REPORTED, NEW_SESSION_REPORTED, "image bind on gateway admission"),
        (OLD_SEND_AGAIN, NEW_SEND_AGAIN, "send again guard"),
    ):
        text = _replace(text, old, new, label)
    return text


def transform(root):
    """The patched sources, or ValueError when any anchor changed (nothing is written)."""
    store = root / STORE
    model = root / MODEL
    return {
        store: transform_store(store.read_text()),
        model: transform_model(model.read_text()),
    }


def component_source(root):
    return root / COMPONENT


def component_target(root):
    return root / COMPONENT_TARGET
