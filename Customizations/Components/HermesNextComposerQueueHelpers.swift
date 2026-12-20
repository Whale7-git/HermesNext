import Foundation

/// Pure storage and migration helpers for gateway-scoped follow-up queues and persisted queuePaused state (#61).
@MainActor
enum HermesNextQueueStorage {
    static func loadPaused(key: String) -> Bool {
        UserDefaults.standard.bool(forKey: "hermesnext.queuePaused.\(key)")
    }

    static func savePaused(_ paused: Bool, key: String) {
        let storageKey = "hermesnext.queuePaused.\(key)"
        if paused {
            UserDefaults.standard.set(true, forKey: storageKey)
        } else {
            UserDefaults.standard.removeObject(forKey: storageKey)
        }
    }

    /// Loads a normal chat's gateway-scoped queue and outbox, migrating legacy unscoped entries
    /// independently (with `isHeld = true` on migrated queue items) only after synchronous disk
    /// write and direct-from-disk verification succeed (#149).
    static func loadAndMigrate(gatewayID: UUID, stableKey: String) -> (queue: [QueuedFollowUp], outbox: [OutboxItem]) {
        let scoped = ConversationModel.scopedQueueKey(gatewayID: gatewayID, stableKey: stableKey)
        var loadedQueue = FollowUpQueueStore.load(key: scoped)
        var loadedOutbox = FollowUpQueueStore.loadOutbox(key: scoped)
        if loadedQueue.isEmpty {
            let legacyQueue = FollowUpQueueStore.load(key: stableKey)
            if !legacyQueue.isEmpty {
                let migrated = legacyQueue.map { item -> QueuedFollowUp in
                    var copy = item
                    copy.isHeld = true
                    return copy
                }
                if FollowUpQueueStore.saveSync(migrated, key: scoped),
                   let verified = FollowUpQueueStore.migrationQueue(key: scoped),
                   verified.count == migrated.count {
                    loadedQueue = verified
                    FollowUpQueueStore.save([], key: stableKey)
                } else {
                    loadedQueue = migrated
                }
            }
        }
        if loadedOutbox.isEmpty {
            let legacyOutbox = FollowUpQueueStore.loadOutbox(key: stableKey)
            if !legacyOutbox.isEmpty {
                if FollowUpQueueStore.saveOutboxSync(legacyOutbox, key: scoped),
                   let verifiedOutbox = FollowUpQueueStore.migrationOutbox(key: scoped),
                   verifiedOutbox.count == legacyOutbox.count {
                    loadedOutbox = verifiedOutbox
                    FollowUpQueueStore.saveOutbox([], key: stableKey)
                } else {
                    loadedOutbox = legacyOutbox
                }
            }
        }
        return (loadedQueue, loadedOutbox)
    }

    /// Removes gateway-scoped per-chat UserDefaults entries when a single chat is deleted (#171).
    static func forgetChatStorage(gatewayID: UUID, stableKey: String) {
        let defaults = UserDefaults.standard
        defaults.removeObject(forKey: "goal.\(gatewayID.uuidString).\(stableKey)")
        defaults.removeObject(forKey: "parts.\(gatewayID.uuidString).\(stableKey)")
        defaults.removeObject(forKey: "processes.cleared.\(gatewayID.uuidString).\(stableKey)")
        defaults.removeObject(forKey: "quotes.\(gatewayID.uuidString).\(stableKey)")
    }

    /// Removes queue, outbox, paused flag, and gateway-scoped storage for a deleted Bot other-chat (#171).
    static func forgetBotOtherChatStorage(gatewayID: UUID, key: String) {
        let queueKey = "bot-\(gatewayID.uuidString)-\(key)"
        FollowUpQueueStore.save([], key: queueKey)
        FollowUpQueueStore.saveOutbox([], key: queueKey)
        savePaused(false, key: queueKey)
        forgetChatStorage(gatewayID: gatewayID, stableKey: key)
    }
}
