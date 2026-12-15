"""Queued draft restore, gateway-scoped queue key, queuePaused persistence, and safe queue write overlays."""
import shutil

from .ux_common import _apply_atomic_patches, warning


QUEUE_HELPER_COMPONENT = "HermesNextComposerQueueHelpers.swift"


def _copy_queue_helper_component(root, label):
    source = root / "Customizations/Components" / QUEUE_HELPER_COMPONENT
    target = root / "App/HermesNext" / QUEUE_HELPER_COMPONENT
    if not source.is_file():
        warning(f"{label}: {QUEUE_HELPER_COMPONENT} missing; keeping upstream")
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return True


def apply_edit_queued_draft_restore(root):
    """Preserve draft attachments, files, and skills when editing a queued follow-up message (#58)."""
    conv = root / "App/Model/ConversationModel.swift"
    patches = [
        (
            "    @ObservationIgnored private var stashedDraft: (text: String, references: [MessageReference], quotes: QuotedReply.Draft)?",
            "    @ObservationIgnored private var stashedDraft: (text: String, references: [MessageReference], quotes: QuotedReply.Draft, attachments: [ImageAttachment], files: [FileAttachment], skills: [String])?",
        ),
        (
            "        if hasDraftText || !replyingTo.isEmpty { stashedDraft = (draft, draftReferences, replyingTo) }",
            "        if hasDraftText || !replyingTo.isEmpty || !attachments.isEmpty || !files.isEmpty || !skills.isEmpty {\n"
            "            stashedDraft = (draft, draftReferences, replyingTo, attachments, files, skills)\n"
            "        }",
        ),
        (
            "    private func restoreStashedDraft() {\n"
            "        guard let stashed = stashedDraft else { return }\n"
            "        stashedDraft = nil\n"
            "        draft = stashed.text\n"
            "        draftReferences = MessageParts.valid(stashed.references, in: stashed.text)\n"
            "        replyingTo = replyingTo.merging(stashed.quotes)\n"
            "    }",
            "    private func restoreStashedDraft() {\n"
            "        guard let stashed = stashedDraft else { return }\n"
            "        stashedDraft = nil\n"
            "        draft = stashed.text\n"
            "        draftReferences = MessageParts.valid(stashed.references, in: stashed.text)\n"
            "        replyingTo = replyingTo.merging(stashed.quotes)\n"
            "        attachments = stashed.attachments\n"
            "        files = stashed.files\n"
            "        skills = stashed.skills\n"
            "    }",
        ),
    ]
    return _apply_atomic_patches([(conv, patches)], "edit queued draft restore")


def apply_gateway_scoped_queue_key(root):
    """Scope normal-chat queue and outbox storage keys by gateway UUID to prevent cross-gateway collisions."""
    conv = root / "App/Model/ConversationModel.swift"
    ws = root / "App/Model/BotWorkspace.swift"

    conv_patches = [
        (
            "    private var queueKey: String? {\n"
            "        if let botStoreKey { return botStoreKey }\n"
            "        return stableKey ?? waitingChat?.key\n"
            "    }",
            "    static func scopedQueueKey(gatewayID: UUID?, stableKey: String) -> String {\n"
            "        guard let gatewayID else { return stableKey }\n"
            '        return "gw-\\(gatewayID.uuidString)-\\(stableKey)"\n'
            "    }\n"
            "\n"
            "    private var queueKey: String? {\n"
            "        if let botStoreKey { return botStoreKey }\n"
            "        if let stableKey { return Self.scopedQueueKey(gatewayID: workspace?.id, stableKey: stableKey) }\n"
            "        return waitingChat?.key\n"
            "    }",
        ),
        (
            "        if let key = session?.stableID {\n"
            '            goal = UserDefaults.standard.string(forKey: "goal.\\(key)")\n'
            "            queue = FollowUpQueueStore.load(key: key)\n"
            "            keptFromBefore = FollowUpQueueStore.loadOutbox(key: key)\n"
            "        }",
            "        if let key = session?.stableID {\n"
            '            goal = UserDefaults.standard.string(forKey: "goal.\\(key)")\n'
            "            let loaded = HermesNextQueueStorage.loadAndMigrate(gatewayID: workspace.id, stableKey: key)\n"
            "            queue = loaded.queue\n"
            "            keptFromBefore = loaded.outbox\n"
            "        }",
        ),
        (
            "    private func waitingChatCreated(_ stored: String) {\n"
            "        guard var chat = waitingChat else { return }\n"
            "        let before = chat.outboxKey\n"
            "        chat.created(stored)\n"
            "        waitingChat = chat\n"
            "        guard before != stored else { return }\n"
            "        if !queue.isEmpty {\n"
            "            FollowUpQueueStore.save([], key: before)\n"
            "            FollowUpQueueStore.save(queue, key: stored)\n"
            "        }\n"
            "        if delivery == .waiting {\n"
            "            FollowUpQueueStore.saveOutbox([], key: before)\n"
            "            saveOutbox()\n"
            "        }\n"
            "        keepWaitingChat()\n"
            "    }",
            "    private func waitingChatCreated(_ stored: String) {\n"
            "        guard var chat = waitingChat else { return }\n"
            "        let before = chat.sessionID.map { Self.scopedQueueKey(gatewayID: workspace?.id, stableKey: $0) } ?? chat.key\n"
            "        let scopedStored = Self.scopedQueueKey(gatewayID: workspace?.id, stableKey: stored)\n"
            "        chat.created(stored)\n"
            "        waitingChat = chat\n"
            "        guard before != scopedStored else { return }\n"
            "        if !queue.isEmpty {\n"
            "            FollowUpQueueStore.save([], key: before)\n"
            "            FollowUpQueueStore.save(queue, key: scopedStored)\n"
            "        }\n"
            "        if delivery == .waiting {\n"
            "            FollowUpQueueStore.saveOutbox([], key: before)\n"
            "            saveOutbox()\n"
            "        }\n"
            "        keepWaitingChat()\n"
            "    }",
        ),
        (
            "        for key in Set([chat.key, chat.outboxKey]) {\n"
            "            FollowUpQueueStore.save([], key: key)\n"
            "            FollowUpQueueStore.saveOutbox([], key: key)\n"
            "        }",
            "        let scopedOutbox = chat.sessionID.map { Self.scopedQueueKey(gatewayID: workspace?.id, stableKey: $0) } ?? chat.key\n"
            "        for key in Set([chat.key, scopedOutbox]) {\n"
            "            FollowUpQueueStore.save([], key: key)\n"
            "            FollowUpQueueStore.saveOutbox([], key: key)\n"
            "        }",
        ),
    ]

    ws_patches = [
        (
            "            case .send:\n"
            "                guard let message = FollowUpQueueStore.loadOutbox(key: chat.outboxKey).first?.message else { continue }\n"
            "                let queue = FollowUpQueueStore.load(key: chat.outboxKey)\n"
            "                let resent = chat.resent\n"
            "                if chat.outboxKey != resent.key {\n"
            "                    // Kept under its own key again: the chat Hermes made over the socket was never\n"
            "                    // stored, and one made over the API server is asked for under the same id.\n"
            "                    FollowUpQueueStore.saveOutbox([OutboxItem(message: message, sentAt: chat.sentAt)], key: resent.key)\n"
            "                    FollowUpQueueStore.save(queue, key: resent.key)\n"
            "                    FollowUpQueueStore.saveOutbox([], key: chat.outboxKey)\n"
            "                    FollowUpQueueStore.save([], key: chat.outboxKey)\n"
            "                }",
            "            case .send:\n"
            "                let scopedKey = chat.sessionID.map { ConversationModel.scopedQueueKey(gatewayID: id, stableKey: $0) } ?? chat.key\n"
            "                let legacyKey = chat.outboxKey\n"
            "                let activeKey: String\n"
            "                let message: QueuedFollowUp\n"
            "                if let scopedMsg = FollowUpQueueStore.loadOutbox(key: scopedKey).first?.message {\n"
            "                    activeKey = scopedKey\n"
            "                    message = scopedMsg\n"
            "                } else if legacyKey != scopedKey, let legacyMsg = FollowUpQueueStore.loadOutbox(key: legacyKey).first?.message {\n"
            "                    activeKey = legacyKey\n"
            "                    message = legacyMsg\n"
            "                } else {\n"
            "                    continue\n"
            "                }\n"
            "                let queue = FollowUpQueueStore.load(key: activeKey)\n"
            "                let resent = chat.resent\n"
            "                if activeKey != resent.key {\n"
            "                    // Kept under its own key again: the chat Hermes made over the socket was never\n"
            "                    // stored, and one made over the API server is asked for under the same id.\n"
            "                    FollowUpQueueStore.saveOutbox([OutboxItem(message: message, sentAt: chat.sentAt)], key: resent.key)\n"
            "                    FollowUpQueueStore.save(queue, key: resent.key)\n"
            "                    FollowUpQueueStore.saveOutbox([], key: activeKey)\n"
            "                    FollowUpQueueStore.save([], key: activeKey)\n"
            '                    if UserDefaults.standard.bool(forKey: "hermesnext.queuePaused.\\(activeKey)") {\n'
            '                        UserDefaults.standard.set(true, forKey: "hermesnext.queuePaused.\\(resent.key)")\n'
            '                        UserDefaults.standard.removeObject(forKey: "hermesnext.queuePaused.\\(activeKey)")\n'
            "                    }\n"
            "                }",
        ),
        (
            "        // What waited to go in it goes with it.\n"
            "        FollowUpQueueStore.save([], key: session.stableID)\n"
            "        FollowUpQueueStore.saveOutbox([], key: session.stableID)",
            "        // What waited to go in it goes with it.\n"
            "        let scopedQueueKey = ConversationModel.scopedQueueKey(gatewayID: bot.id, stableKey: session.stableID)\n"
            "        FollowUpQueueStore.save([], key: scopedQueueKey)\n"
            "        FollowUpQueueStore.saveOutbox([], key: scopedQueueKey)",
        ),
    ]

    if not (root / "Customizations/Components" / QUEUE_HELPER_COMPONENT).is_file():
        warning(f"gateway scoped queue key: {QUEUE_HELPER_COMPONENT} missing; keeping upstream")
        return False
    if not _apply_atomic_patches(
        [(conv, conv_patches), (ws, ws_patches)],
        "gateway scoped queue key",
    ):
        return False
    return _copy_queue_helper_component(root, "gateway scoped queue key")


def apply_persist_queue_paused(root):
    """Persist user-initiated queuePaused state across app relaunches so stopped queues do not auto-send (#61)."""
    conv = root / "App/Model/ConversationModel.swift"
    ws = root / "App/Model/BotWorkspace.swift"

    conv_patches = [
        (
            "            guard queue != oldValue, let queueKey else { return }\n"
            "            FollowUpQueueStore.save(queue, key: queueKey)",
            "            guard queue != oldValue, let queueKey else { return }\n"
            "            FollowUpQueueStore.save(queue, key: queueKey)\n"
            "            if queue.isEmpty {\n"
            "                if queuePaused { queuePaused = false }\n"
            "                Self.saveQueuePaused(false, key: queueKey)\n"
            "            }",
        ),
        (
            "    /// Stop was pressed: the queue waits for a Send instead of draining.\n"
            "    private(set) var queuePaused = false",
            "    private static func loadQueuePaused(key: String) -> Bool {\n"
            "        HermesNextQueueStorage.loadPaused(key: key)\n"
            "    }\n"
            "\n"
            "    private static func saveQueuePaused(_ paused: Bool, key: String) {\n"
            "        HermesNextQueueStorage.savePaused(paused, key: key)\n"
            "    }\n"
            "\n"
            "    /// Stop was pressed: the queue waits for a Send instead of draining.\n"
            "    private(set) var queuePaused = false {\n"
            "        didSet {\n"
            "            guard queuePaused != oldValue, let queueKey else { return }\n"
            "            Self.saveQueuePaused(queuePaused && !queue.isEmpty, key: queueKey)\n"
            "        }\n"
            "    }",
        ),
        (
            "        if let queueKey {\n"
            "            FollowUpQueueStore.save([], key: queueKey)\n"
            "            FollowUpQueueStore.saveOutbox([], key: queueKey)\n"
            "        }",
            "        if let queueKey {\n"
            "            FollowUpQueueStore.save([], key: queueKey)\n"
            "            FollowUpQueueStore.saveOutbox([], key: queueKey)\n"
            "            Self.saveQueuePaused(false, key: queueKey)\n"
            "        }",
        ),
        (
            "        // The chat's own model, not the one this device last picked for new chats.\n"
            "        sessionRowReported(model: session?.model)",
            "        if !queue.isEmpty, let queueKey {\n"
            "            queuePaused = Self.loadQueuePaused(key: queueKey)\n"
            "        }\n"
            "        // The chat's own model, not the one this device last picked for new chats.\n"
            "        sessionRowReported(model: session?.model)",
        ),
        (
            "        self.waitingChat = waiting\n"
            "        self.queue = queue\n"
            "        self.keptFromRelaunch = true",
            "        self.waitingChat = waiting\n"
            "        self.queue = queue\n"
            "        self.keptFromRelaunch = true\n"
            "        if !queue.isEmpty, let queueKey {\n"
            "            self.queuePaused = Self.loadQueuePaused(key: queueKey)\n"
            "        }",
        ),
        (
            '        self.queue = FollowUpQueueStore.load(key: "bot-\\(roster.botID.uuidString)-\\(botName)")\n'
            '        self.keptFromBefore = FollowUpQueueStore.loadOutbox(key: "bot-\\(roster.botID.uuidString)-\\(botName)")',
            '        let botQueueKey = "bot-\\(roster.botID.uuidString)-\\(botName)"\n'
            "        self.queue = FollowUpQueueStore.load(key: botQueueKey)\n"
            "        self.keptFromBefore = FollowUpQueueStore.loadOutbox(key: botQueueKey)\n"
            "        if !self.queue.isEmpty {\n"
            "            self.queuePaused = Self.loadQueuePaused(key: botQueueKey)\n"
            "        }",
        ),
        (
            '        queue = FollowUpQueueStore.load(key: "bot-\\(roster.botID.uuidString)-\\(key)")\n'
            '        keptFromBefore = FollowUpQueueStore.loadOutbox(key: "bot-\\(roster.botID.uuidString)-\\(key)")\n'
            "    }",
            '        let otherQueueKey = "bot-\\(roster.botID.uuidString)-\\(key)"\n'
            "        queue = FollowUpQueueStore.load(key: otherQueueKey)\n"
            "        keptFromBefore = FollowUpQueueStore.loadOutbox(key: otherQueueKey)\n"
            "        queuePaused = queue.isEmpty ? false : Self.loadQueuePaused(key: otherQueueKey)\n"
            "    }",
        ),
    ]

    ws_patches = [
        (
            "        if selection == .session(session.stableID) {\n"
            "            closeSelection()\n"
            "        }",
            '        UserDefaults.standard.removeObject(forKey: "hermesnext.queuePaused.gw-\\(bot.id.uuidString)-\\(session.stableID)")\n'
            '        UserDefaults.standard.removeObject(forKey: "hermesnext.queuePaused.\\(session.stableID)")\n'
            "        if selection == .session(session.stableID) {\n"
            "            closeSelection()\n"
            "        }",
        ),
    ]

    if not (root / "Customizations/Components" / QUEUE_HELPER_COMPONENT).is_file():
        warning(f"persist queue paused: {QUEUE_HELPER_COMPONENT} missing; keeping upstream")
        return False
    if not _apply_atomic_patches(
        [(conv, conv_patches), (ws, ws_patches)],
        "persist queue paused",
    ):
        return False
    return _copy_queue_helper_component(root, "persist queue paused")


def apply_queue_store_safe_write(root):
    """Ensure FollowUpQueueStore.write commits all blobs and queue.json atomically before pruning old blobs (#65)."""
    target = root / "App/Model/FollowUps.swift"
    patches = [
        (
            "        try? manager.createDirectory(at: folder, withIntermediateDirectories: true)\n"
            '        var keep: Set<String> = ["queue.json"]\n'
            "        let isOutbox = root == outboxes\n"
            "        let entries = items.map { outboxItem in\n"
            "            let item = outboxItem.message\n"
            "            let images = item.images.map { image -> String in\n"
            '                let name = "\\(image.id.uuidString).jpg"\n'
            "                keep.insert(name)\n"
            "                let url = folder.appending(path: name)\n"
            "                if !manager.fileExists(atPath: url.path) { try? image.jpegData.write(to: url) }\n"
            "                return name\n"
            "            }\n"
            "            let files = item.files.map { file -> StoredFile in\n"
            '                let blob = "\\(file.id.uuidString).blob"\n'
            "                keep.insert(blob)\n"
            "                let url = folder.appending(path: blob)\n"
            "                if !manager.fileExists(atPath: url.path) { try? file.data.write(to: url) }\n"
            "                return StoredFile(name: file.name, blob: blob)\n"
            "            }\n"
            "            return Entry(id: item.id, text: item.text, parts: item.parts, skills: item.skills, images: images, files: files,\n"
            "                         sentAt: isOutbox ? outboxItem.sentAt : nil, knownNewestID: isOutbox ? outboxItem.knownNewestID : nil,\n"
            "                         held: item.isHeld ? true : nil, note: item.note?.storedKey)\n"
            "        }\n"
            "        if let data = try? JSONEncoder().encode(entries) {\n"
            '            try? data.write(to: folder.appending(path: "queue.json"), options: .atomic)\n'
            "        }\n"
            "        // Attachments of items that left.\n"
            "        for name in (try? manager.contentsOfDirectory(atPath: folder.path)) ?? [] where !keep.contains(name) {\n"
            "            try? manager.removeItem(at: folder.appending(path: name))\n"
            "        }",
            "        do {\n"
            "            try manager.createDirectory(at: folder, withIntermediateDirectories: true)\n"
            "        } catch {\n"
            "            return\n"
            "        }\n"
            '        var keep: Set<String> = ["queue.json"]\n'
            "        let isOutbox = root == outboxes\n"
            "        var entries: [Entry] = []\n"
            "        do {\n"
            "            for outboxItem in items {\n"
            "                let item = outboxItem.message\n"
            "                var images: [String] = []\n"
            "                for image in item.images {\n"
            '                    let name = "\\(image.id.uuidString).jpg"\n'
            "                    keep.insert(name)\n"
            "                    let url = folder.appending(path: name)\n"
            "                    if !manager.fileExists(atPath: url.path) {\n"
            "                        try image.jpegData.write(to: url, options: .atomic)\n"
            "                    }\n"
            "                    images.append(name)\n"
            "                }\n"
            "                var files: [StoredFile] = []\n"
            "                for file in item.files {\n"
            '                    let blob = "\\(file.id.uuidString).blob"\n'
            "                    keep.insert(blob)\n"
            "                    let url = folder.appending(path: blob)\n"
            "                    if !manager.fileExists(atPath: url.path) {\n"
            "                        try file.data.write(to: url, options: .atomic)\n"
            "                    }\n"
            "                    files.append(StoredFile(name: file.name, blob: blob))\n"
            "                }\n"
            "                entries.append(Entry(id: item.id, text: item.text, parts: item.parts, skills: item.skills, images: images, files: files,\n"
            "                                     sentAt: isOutbox ? outboxItem.sentAt : nil, knownNewestID: isOutbox ? outboxItem.knownNewestID : nil,\n"
            "                                     held: item.isHeld ? true : nil, note: item.note?.storedKey))\n"
            "            }\n"
            "            let data = try JSONEncoder().encode(entries)\n"
            '            try data.write(to: folder.appending(path: "queue.json"), options: .atomic)\n'
            "        } catch {\n"
            "            return\n"
            "        }\n"
            "        // Attachments of items that left (only pruned after blobs and queue.json commit cleanly).\n"
            "        for name in (try? manager.contentsOfDirectory(atPath: folder.path)) ?? [] where !keep.contains(name) {\n"
            "            try? manager.removeItem(at: folder.appending(path: name))\n"
            "        }",
        ),
    ]
    return _apply_atomic_patches([(target, patches)], "queue store safe write")
