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
    /// (with `isHeld = true` on migrated queue items) once verified on disk.
    static func loadAndMigrate(gatewayID: UUID, stableKey: String) -> (queue: [QueuedFollowUp], outbox: [OutboxItem]) {
        let scoped = ConversationModel.scopedQueueKey(gatewayID: gatewayID, stableKey: stableKey)
        var loadedQueue = FollowUpQueueStore.load(key: scoped)
        var loadedOutbox = FollowUpQueueStore.loadOutbox(key: scoped)
        if loadedQueue.isEmpty && loadedOutbox.isEmpty {
            let legacyQueue = FollowUpQueueStore.load(key: stableKey)
            let legacyOutbox = FollowUpQueueStore.loadOutbox(key: stableKey)
            if !legacyQueue.isEmpty {
                let migrated = legacyQueue.map { item -> QueuedFollowUp in
                    var copy = item
                    copy.isHeld = true
                    return copy
                }
                FollowUpQueueStore.save(migrated, key: scoped)
                let verified = FollowUpQueueStore.load(key: scoped)
                if !verified.isEmpty {
                    loadedQueue = verified
                    FollowUpQueueStore.save([], key: stableKey)
                } else {
                    loadedQueue = migrated
                }
            }
            if !legacyOutbox.isEmpty {
                FollowUpQueueStore.saveOutbox(legacyOutbox, key: scoped)
                let verifiedOutbox = FollowUpQueueStore.loadOutbox(key: scoped)
                if !verifiedOutbox.isEmpty {
                    loadedOutbox = verifiedOutbox
                    FollowUpQueueStore.saveOutbox([], key: stableKey)
                } else {
                    loadedOutbox = legacyOutbox
                }
            }
        }
        return (loadedQueue, loadedOutbox)
    }
}
