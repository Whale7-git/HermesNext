"""Make generated queue and waiting index persistence acknowledge disk success."""

def _replace(text, before, after):
    if text.count(before) != 1:
        raise ValueError("State-write anchor changed: " + before.splitlines()[0])
    return text.replace(before, after, 1)

def report_write_results(source):
    a = source.index("enum FollowUpQueueStore {")
    b = source.index("enum WaitingChatStore {", a)
    q = source[a:b]
    q = _replace(q, '''    static func save(_ queue: [QueuedFollowUp], key: String) {''', '''    @discardableResult
    static func save(_ queue: [QueuedFollowUp], key: String) -> Bool {''')
    q = _replace(q, '''    static func saveOutbox(_ items: [OutboxItem], key: String) {''', '''    @discardableResult
    static func saveOutbox(_ items: [OutboxItem], key: String) -> Bool {''')
    q = _replace(q, '''    private static func read(key: String, in root: String) -> [OutboxItem] {
        let path = path(for: key, in: root)
        if let pending = unwritten[path] { return pending.items }
        let stored = preloaded.take(path) ?? StoredFolder(reading: folderToRead(for: key, in: root))''', '''    private static func read(key: String, in root: String) -> [OutboxItem] {
        let path = path(for: key, in: root)
        if let pending = unwritten[path] { return pending.items }
        if let stored = preloaded.take(path) { return decode(stored) }
        return readFromDisk(key: key, in: root)
    }

    private static func readFromDisk(key: String, in root: String) -> [OutboxItem] {
        decode(StoredFolder(reading: folderToRead(for: key, in: root)))
    }

    private static func decode(_ stored: StoredFolder) -> [OutboxItem] {''')
    q = _replace(q, '''    private static func write(_ items: [OutboxItem], key: String, in root: String) {
        let path = path(for: key, in: root)
        tickets += 1
        let ticket = tickets
        unwritten[path] = (items, ticket)
        preloaded.wrote(path)
        var blobs: [(name: String, data: Data)] = []''', '''    private static func makeWrite(_ items: [OutboxItem], key: String, in root: String) -> Write {
        var blobs: [(name: String, data: Data)] = []''')
    q = _replace(q, '''        let write = Write(folder: folder(for: key, in: root), entries: entries, blobs: blobs)
        let previous = lastWrite
        lastWrite = Task {
            await previous?.value
            await perform(write)
            if unwritten[path]?.ticket == ticket { unwritten[path] = nil }
        }
    }''', '''        return Write(folder: folder(for: key, in: root), entries: entries, blobs: blobs)
    }

    @discardableResult
    private static func write(_ items: [OutboxItem], key: String, in root: String) -> Bool {
        let path = path(for: key, in: root)
        tickets += 1
        let ticket = tickets
        unwritten[path] = (items, ticket)
        preloaded.wrote(path)
        let write = makeWrite(items, key: key, in: root)
        let previous = lastWrite
        lastWrite = Task {
            await previous?.value
            await perform(write)
            if unwritten[path]?.ticket == ticket { unwritten[path] = nil }
        }
        return true
    }

    private static func writeSync(_ items: [OutboxItem], key: String, in root: String) -> Bool {
        let write = makeWrite(items, key: key, in: root)
        guard performSync(write) else { return false }
        let path = path(for: key, in: root)
        tickets += 1
        unwritten[path] = nil
        preloaded.wrote(path)
        return true
    }''')
    q = _replace(q, '''    @concurrent
    private nonisolated static func perform(_ write: Write) async {
        let folder = write.folder
        let manager = FileManager.default
        if write.entries.isEmpty {
            try? manager.removeItem(at: folder)
            return
        }''', '''    @concurrent
    private nonisolated static func perform(_ write: Write) async {
        _ = performSync(write)
    }

    private nonisolated static func performSync(_ write: Write) -> Bool {
        let folder = write.folder
        let manager = FileManager.default
        if write.entries.isEmpty {
            do {
                if manager.fileExists(atPath: folder.path) { try manager.removeItem(at: folder) }
                return true
            } catch { return false }
        }''')
    failed = "        } catch {\n            return\n        }"
    if q.count(failed) != 2:
        raise ValueError("Expected both failure exits in the safe-write overlay")
    q = q.replace(failed, "        } catch {\n            return false\n        }")
    q = _replace(q, '''            try? manager.removeItem(at: folder.appending(path: name))
        }
    }''', '''            try? manager.removeItem(at: folder.appending(path: name))
        }
        return true
    }''')
    index = _replace(source[b:], '''    static func save(_ chats: [WaitingChat], gateway: UUID) {''', '''    @discardableResult
    static func save(_ chats: [WaitingChat], gateway: UUID) -> Bool {''')
    index = _replace(index, '''        guard !chats.isEmpty else {
            disk.async { try? FileManager.default.removeItem(at: file) }
            return
        }
        guard let data = try? JSONEncoder().encode(chats) else { return }
        disk.async {
            try? FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
            try? data.write(to: file, options: .atomic)
        }''', '''        return disk.sync {
            do {
                let manager = FileManager.default
                if chats.isEmpty {
                    if manager.fileExists(atPath: file.path) { try manager.removeItem(at: file) }
                } else {
                    try manager.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
                    try JSONEncoder().encode(chats).write(to: file, options: .atomic)
                }
                return true
            } catch {
                return false
            }
        }''')
    return source[:a] + q + index


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Anchor mismatch: " + old.splitlines()[0])
    return text.replace(old, new, 1)

def transform_conversation(text):
    start = text.index("    private func waitingChatCreated(")
    stop = text.index("    /// The message is going out to Hermes", start)
    text = text[:start] + r'''    private func waitingChatCreated(_ stored: String) throws {
        guard var chat = waitingChat else { return }
        let before = chat.sessionID.map { Self.scopedQueueKey(gatewayID: workspace?.id, stableKey: $0) } ?? chat.key
        let destination = Self.scopedQueueKey(gatewayID: workspace?.id, stableKey: stored)
        guard before != destination else { return }
        guard let workspace else { throw CocoaError(.fileWriteUnknown) }

        let pending = delivery == .waiting || outgoingIsKept
        let outbox = keptFromBefore + (pending ? outgoing.map { [$0] } ?? [] : [])
        guard FollowUpQueueStore.stageWaitingMigration(queue, outbox: outbox, to: destination) else {
            throw CocoaError(.fileWriteUnknown)
        }
        chat.created(stored)
        // The waiting index is the commit point: restart must still read the old key until it succeeds.
        guard workspace.keepWaiting(chat, in: self) else { throw CocoaError(.fileWriteUnknown) }
        waitingChat = chat
        FollowUpQueueStore.save([], key: before)
        FollowUpQueueStore.saveOutbox([], key: before)
        let oldPausedKey = "hermesnext.queuePaused.\(before)"
        if UserDefaults.standard.bool(forKey: oldPausedKey) {
            UserDefaults.standard.set(true, forKey: "hermesnext.queuePaused.\(destination)")
        }
        UserDefaults.standard.removeObject(forKey: oldPausedKey)
    }

''' + text[stop:]
    text = replace(text, '''        sessionID = session.id
        stableKey = session.stableID
        waitingChatCreated(session.stableID)''','''        try waitingChatCreated(session.stableID)
        sessionID = session.id
        stableKey = session.stableID''')
    text = replace(text, '''        runtimeSessionID = runtime
        replayCursor = ReplayCursor()
        appliedRunSettings''','''        try waitingChatCreated(stored)
        runtimeSessionID = runtime
        replayCursor = ReplayCursor()
        appliedRunSettings''')
    text = replace(text, '''        waitingChatCreated(stored)
        if let workspace''','''        if let workspace''')
    text = replace(text, '''    private func waitingChatLeft() {
        guard var chat = waitingChat, let sessionID else { return }
        chat.left(in: sessionID)
        waitingChat = chat
        keepWaitingChat()
    }''','''    private func waitingChatLeft() throws {
        guard var chat = waitingChat, let sessionID else { return }
        chat.left(in: sessionID)
        if delivery == .waiting {
            guard let workspace, workspace.keepWaiting(chat, in: self) else {
                throw CocoaError(.fileWriteUnknown)
            }
        }
        waitingChat = chat
    }''')
    if text.count("    waitingChatLeft()") != 2:
        raise ValueError("Send boundary changed")
    return text.replace("    waitingChatLeft()", "    try waitingChatLeft()")

def transform_workspace(text):
    old='''    func keepWaiting(_ chat: WaitingChat, in conversation: ConversationModel) {
        if let index = waitingChats.firstIndex(where: { $0.key == chat.key }) {
            guard waitingChats[index] != chat else { return }
            waitingChats[index] = chat
        } else {
            waitingChats.append(chat)
            TalkCenter.shared.keepCalls(of: conversation, under: chat.key)
        }
        WaitingChatStore.save(waitingChats, gateway: id)'''
    new='''    @discardableResult
    func keepWaiting(_ chat: WaitingChat, in conversation: ConversationModel) -> Bool {
        var updated = waitingChats
        let isNew: Bool
        if let index = updated.firstIndex(where: { $0.key == chat.key }) {
            guard updated[index] != chat else { return true }
            updated[index] = chat
            isNew = false
        } else {
            updated.append(chat)
            isNew = true
        }
        guard WaitingChatStore.save(updated, gateway: id) else { return false }
        waitingChats = updated
        if isNew {
            TalkCenter.shared.keepCalls(of: conversation, under: chat.key)
        }'''
    text=replace(text,old,new)
    pivot="    /// Hermes has the message, or it went back to the person."
    a=text.index(pivot)
    before=text[:a]
    at=before.rindex("    }")
    text=before[:at]+"        return true\n"+before[at:]+text[a:]
    text=replace(text,'''        var restored: [WaitingChat] = []
        var sends: [(ConversationModel, QueuedFollowUp)] = []''','''        var restored: [WaitingChat] = []
        var sends: [(ConversationModel, QueuedFollowUp)] = []
        var oldKeysAfterCommit: [String] = []''')
    text=replace(text,'''                    FollowUpQueueStore.saveOutbox([OutboxItem(message: message, sentAt: chat.sentAt)], key: resent.key)
                    FollowUpQueueStore.save(queue, key: resent.key)
                    FollowUpQueueStore.saveOutbox([], key: activeKey)
                    FollowUpQueueStore.save([], key: activeKey)''','''                    let outbox = FollowUpQueueStore.loadOutbox(key: activeKey)
                    guard FollowUpQueueStore.stageWaitingMigration(queue, outbox: outbox, to: resent.key) else {
                        restored.append(chat)
                        continue
                    }
                    oldKeysAfterCommit.append(activeKey)''')
    old = """                if let scopedMsg = FollowUpQueueStore.loadOutbox(key: scopedKey).first?.message {
                    activeKey = scopedKey
                    message = scopedMsg
                } else if legacyKey != scopedKey, let legacyMsg = FollowUpQueueStore.loadOutbox(key: legacyKey).first?.message {
                    activeKey = legacyKey
                    message = legacyMsg
                } else {
                    continue
                }
                let queue = FollowUpQueueStore.load(key: activeKey)"""
    new = """                guard let scopedOutbox = FollowUpQueueStore.migrationOutbox(key: scopedKey) else {
                    restored.append(chat)
                    continue
                }
                let activeOutbox: [OutboxItem]
                if !scopedOutbox.isEmpty {
                    activeKey = scopedKey
                    activeOutbox = scopedOutbox
                } else if legacyKey != scopedKey, let legacy = FollowUpQueueStore.migrationOutbox(key: legacyKey), !legacy.isEmpty {
                    activeKey = legacyKey
                    activeOutbox = legacy
                } else {
                    restored.append(chat)
                    continue
                }
                guard let first = activeOutbox.first, let queue = FollowUpQueueStore.migrationQueue(key: activeKey) else {
                    restored.append(chat)
                    continue
                }
                message = first.message"""
    text = replace(text, old, new)
    text = replace(text, "let outbox = FollowUpQueueStore.loadOutbox(key: activeKey)\n                    guard FollowUpQueueStore.stageWaitingMigration(queue, outbox: outbox", "guard FollowUpQueueStore.stageWaitingMigration(queue, outbox: activeOutbox")
    text=replace(text,'''        waitingChats += restored
        WaitingChatStore.save(waitingChats, gateway: id)
        ConnectionLog.logger.notice''','''        let merged = waitingChats + restored
        guard WaitingChatStore.save(merged, gateway: id) else {
            waitingChats += SavedChatsMerge.joining(kept, current: waitingChats)
            return
        }
        waitingChats = merged
        for key in oldKeysAfterCommit {
            FollowUpQueueStore.saveOutbox([], key: key)
            FollowUpQueueStore.save([], key: key)
        }
        ConnectionLog.logger.notice''')
    return text

def transform_store(text):
    text = report_write_results(text)
    old="    private static func read(key: String, in root: String) -> [OutboxItem] {"
    func='''    // Stage a complete copy before the caller commits the waiting-chat index. An existing copy
    // from an interrupted attempt is reusable; unrelated data at the destination is never erased.
    static func stageWaitingMigration(_ queue: [QueuedFollowUp], outbox: [OutboxItem], to key: String) -> Bool {
        guard let existingQueue = migrationQueue(key: key),
              let existingOutbox = migrationOutbox(key: key) else { return false }
        guard existingQueue.isEmpty || existingQueue.map(\\.id) == queue.map(\\.id),
              existingOutbox.isEmpty || existingOutbox.map({ $0.message.id }) == outbox.map({ $0.message.id }) else { return false }
        guard (queue.isEmpty || writeSync(queue.map { OutboxItem(message: $0, sentAt: .distantPast) }, key: key, in: queues)),
              (outbox.isEmpty || writeSync(outbox, key: key, in: outboxes)) else { return false }
        guard let savedQueue = migrationQueue(key: key),
              let savedOutbox = migrationOutbox(key: key) else { return false }
        guard savedQueue.count == queue.count, savedOutbox.count == outbox.count else { return false }
        return zip(savedQueue, queue).allSatisfy { samePayload($0.0, $0.1) }
            && zip(savedOutbox, outbox).allSatisfy {
                samePayload($0.0.message, $0.1.message)
                    && $0.0.sentAt == $0.1.sentAt && $0.0.knownNewestID == $0.1.knownNewestID
            }
    }

    /// Synchronously writes a queue to disk (bypassing async memory staging) for safe migration (#149).
    static func saveSync(_ queue: [QueuedFollowUp], key: String) -> Bool {
        writeSync(queue.map { OutboxItem(message: $0, sentAt: .distantPast) }, key: key, in: queues)
    }

    /// Synchronously writes an outbox to disk (bypassing async memory staging) for safe migration (#149).
    static func saveOutboxSync(_ items: [OutboxItem], key: String) -> Bool {
        writeSync(items, key: key, in: outboxes)
    }

    static func migrationQueue(key: String) -> [QueuedFollowUp]? {
        verifiedMigrationRead(key: key, in: queues)?.map { $0.message }
    }

    static func migrationOutbox(key: String) -> [OutboxItem]? {
        verifiedMigrationRead(key: key, in: outboxes)
    }

    private static func verifiedMigrationRead(key: String, in root: String) -> [OutboxItem]? {
        let folder = folderToRead(for: key, in: root)
        let index = folder.appending(path: "queue.json")
        if !FileManager.default.fileExists(atPath: index.path) { return [] }
        guard let data = try? Data(contentsOf: index),
              let entries = try? JSONDecoder().decode([Entry].self, from: data) else { return nil }
        let loaded = readFromDisk(key: key, in: root)
        guard loaded.count == entries.count,
              zip(loaded, entries).allSatisfy({
                  $0.0.message.id == $0.1.id && $0.0.message.images.count == $0.1.images.count
                      && $0.0.message.files.count == $0.1.files.count
              }) else { return nil }
        return loaded
    }

    private static func samePayload(_ a: QueuedFollowUp, _ b: QueuedFollowUp) -> Bool {
        a.id == b.id && a.text == b.text && a.parts == b.parts && a.skills == b.skills
            && a.isHeld == b.isHeld && a.note?.storedKey == b.note?.storedKey
            && a.images.map(\\.jpegData) == b.images.map(\\.jpegData)
            && a.files.map(\\.name) == b.files.map(\\.name) && a.files.map(\\.data) == b.files.map(\\.data)
    }

'''
    return replace(text,old,func+old)
