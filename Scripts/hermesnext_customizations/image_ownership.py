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
    struct Group: Codable, Equatable {
        var names: [String]
        var text: String
        var row: Int?

        var token: String { names.first ?? "" }
    }

    /// What the index holds on disk: this build's groups, the sends waiting for a row, and the
    /// highest row each chat showed.
    struct Stored: Codable {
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
           index.values.contains(where: { groups in groups.contains { $0.token == token } }) {
            return token
        }
        let files = images.map { (name: $0.id.uuidString + ".jpg", data: $0.jpegData) }
        let names = files.map(\\.name)
        let group = Group(names: names, text: text, row: nil)
        for (image, name) in zip(images, names) { recent[name] = image }
        index[Self.key(conversation: conversation, text: text), default: []].append(group)
        if let submission { pending[submission] = group.token }
        save(files)
        // Until the files are on disk `recent` answers for them.
        Task { @MainActor [weak self] in
            for name in names { self?.recent[name] = nil }
        }
        return group.token
    }

    /// Binds the photos a send kept to the stored row Hermes gave its message.
    func bind(submission: String, row: Int) {
        loadIfNeeded()
        guard let token = pending[submission] else { return }
        pending[submission] = nil
        for (key, groups) in index {
            guard let position = groups.firstIndex(where: { $0.token == token }) else { continue }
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
                kept.append(HermesNextImageGroup(token: group.token, text: group.text,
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

    /// The slots of one group: what's at hand, and which files hold the rest (for `read`, off the
    /// main thread).
    func slots(of token: String) -> [Slot] {
        loadIfNeeded()
        guard let group = index.values.first(where: { groups in groups.contains { $0.token == token } })?
            .first(where: { $0.token == token }) else { return [] }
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

    /// Writes the index, and any new files before it, off the main thread in order.
    private func save(_ files: [(name: String, data: Data)] = []) {
        let directory = self.directory, indexURL = self.indexURL
        let stored = Stored(groups: index, pending: pending, highRows: highRows)
        Self.writes.async {
            do {
                try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
                for file in files {
                    try file.data.write(to: directory.appending(path: file.name), options: .atomic)
                }
            } catch {
                // Losing a local preview is harmless; the message itself was sent.
            }
            if let data = try? JSONEncoder().encode(stored) {
                try? data.write(to: indexURL, options: .atomic)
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
            let groups = sets.filter { !$0.isEmpty }.map { Group(names: $0, text: text, row: nil) }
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

NEW_RESOLVE = """    /// The photos each stored row shows, as far as their ownership is confirmed (#97): a group the
    /// row Hermes named is bound to, or the one group that can only be this row. A row the store
    /// can't be tied to shows its placeholders instead of another message's photos.
    private func imageClaims(_ items: [TranscriptItem]) -> [(entryID: String, token: String)] {
        guard let store = workspace?.imageStore, let key = stableKey else { return [] }
        var rows: [HermesNextImageOwnership.Row] = []
        for item in items {
            guard case .user(let entry) = item, entry.imagePlaceholderCount > 0 else { continue }
            rows.append(HermesNextImageOwnership.Row(entryID: entry.id, text: entry.text,
                                                     count: entry.imagePlaceholderCount,
                                                     row: HermesNextImageOwnership.rowID(ofEvent: entry.id)))
        }
        guard !rows.isEmpty else { return [] }
        // A compaction rewrites a chat's rows: the ids kept before it then stand for other messages.
        let highest = items.compactMap { HermesNextImageOwnership.rowID(ofEvent: $0.id) }.max() ?? 0
        store.noteHighRow(highest, conversation: key)
        let claims = HermesNextImageOwnership.claims(rows: rows, groups: store.groups(conversation: key))
        return rows.compactMap { row in claims[row.entryID].map { (entryID: row.entryID, token: $0) } }
    }

    /// The images `resolveImages` would read for these rows, read off the main thread first, so
    /// building the rows finds them in memory. (Rows aren't redrawn for images that arrive later.)
    private func preloadImages(for items: [TranscriptItem]) async {
        guard let store = workspace?.imageStore else { return }
        var wanted: [(entryID: String, slots: [SentImageStore.Slot])] = []
        for claim in imageClaims(items) where userImages[claim.entryID] == nil {
            let slots = store.slots(of: claim.token)
            if !slots.isEmpty { wanted.append((claim.entryID, slots)) }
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

    /// Re-attaches the photos this device kept for the user rows the server stored with photo lines
    /// (`@image:` paths and `[screenshot]` placeholders, ``StoredImages``).
    private func resolveImages(in items: [TranscriptItem]) {
        guard let store = workspace?.imageStore else { return }
        for claim in imageClaims(items) where userImages[claim.entryID] == nil {
            let images = store.images(of: claim.token)
            if !images.isEmpty { userImages[claim.entryID] = images }
        }
    }
"""

OLD_START = """        userImages[entry.id] = images
        armedSteers = []
"""

NEW_START = """        userImages[entry.id] = images
        if !images.isEmpty, let key = stableKey {
            // Kept under the message's own id, so the row Hermes gives it can be bound to them
            // (`bind(submission:row:)`, #97).
            workspace?.imageStore.remember(images, conversation: key, text: text, submission: id.uuidString)
        }
        armedSteers = []
"""

OLD_RUN_TURN_REMEMBER = """                    if !remembered, !images.isEmpty, let key = stableKey {
                        workspace.imageStore.remember(images, conversation: key, text: text)
                        remembered = true
                    }
"""

NEW_RUN_TURN_REMEMBER = """                    if !remembered, !images.isEmpty, let key = stableKey {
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
                    // Kept with the message already (`start`), under its own id: the row Hermes
                    // gives it is bound to these photos (#97).
                    workspace?.imageStore.remember(images, conversation: key, text: text,
                                                   submission: messageID.uuidString)
                }
"""

OLD_OUTCOME = """                let outcome = SubmitAnswer(result: answer)
                guard outcome.ownsTheNextTurn else {
"""

NEW_OUTCOME = """                let outcome = SubmitAnswer(result: answer)
                if let row = outcome.userRowID {
                    // The message's stored row: only this says which bubble these photos are (#97).
                    workspace?.imageStore.bind(submission: messageID.uuidString, row: row)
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

NEW_HOLD_RESULT = """                if let row = SubmitAnswer(result: result).userRowID {
                    // A held message waits in Hermes's queue: when its answer names the stored row,
                    // its photos are bound to it (#97).
                    workspace?.imageStore.bind(submission: item.id.uuidString, row: row)
                }
                if SubmitAnswer(result: result).startedItsTurn {
"""

OLD_SEND_AGAIN = """    /// Send Again: the same message as a new turn.
    func sendAgain(_ entry: UserEntry) {
        sendOrQueue(QueuedFollowUp(text: entry.text, parts: entry.parts, skills: entry.skillNames, images: images(for: entry)))
    }
"""

NEW_SEND_AGAIN = """    /// Send Again: the same message as a new turn. A message whose photos this device can't tie to
    /// it goes without them, never with another message's (#97): the card says so instead.
    func sendAgain(_ entry: UserEntry) {
        let images = images(for: entry)
        guard entry.imagePlaceholderCount <= images.count else {
            addReceipt(String(localized: "Not sent · this message's photos can't be confirmed on this device. Add them again in the composer."), symbol: "info.circle")
            return
        }
        sendOrQueue(QueuedFollowUp(text: entry.text, parts: entry.parts, skills: entry.skillNames, images: images))
    }
"""


def transform_model(text):
    """`ConversationModel` keeps photos under the message's own id and shows only tied rows."""
    for old, new, label in (
        (OLD_RESOLVE, NEW_RESOLVE, "image resolve"),
        (OLD_START, NEW_START, "image remember on send"),
        (OLD_RUN_TURN_REMEMBER, NEW_RUN_TURN_REMEMBER, "image remember api turn"),
        (OLD_GATEWAY_REMEMBER, NEW_GATEWAY_REMEMBER, "image remember gateway turn"),
        (OLD_OUTCOME, NEW_OUTCOME, "image bind on receipt"),
        (OLD_HOLD_REMEMBER, NEW_HOLD_REMEMBER, "image remember held message"),
        (OLD_HOLD_RESULT, NEW_HOLD_RESULT, "image bind held receipt"),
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
