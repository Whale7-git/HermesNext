#!/usr/bin/env python3
"""Build-time stability overlays for Build 68:
- #151 push_apns_reregister_fix: Re-register APNs when notification permission is granted in iOS Settings.
- #154 push_duplicate_gateway_guard: Deduplicate same-baseURL gateways in addBot and protect active installation->appID mappings.
- #157 push_widget_and_away_hardening: Refresh stale Widget DeviceKey cache on decrypt failure, run reportAway concurrently with budget, and scope removeDelivered by gateway.
- #167 chat_storage_gateway_scope_fix: Scope parts, processes.cleared, and QuoteMemory by gateway UUID and clean up all gateway-scoped keys in AppModel.removeBot.
"""
from __future__ import annotations

import pathlib

from .stability_common import warning


def apply_atomic_edits(root: pathlib.Path, edits: dict[str, list[tuple[str, str]]], label: str) -> bool:
    staged: dict[pathlib.Path, str] = {}
    for rel, patches in edits.items():
        path = root / rel
        if not path.is_file():
            warning(f"{label}: {rel} missing; keeping upstream")
            return False
        text = path.read_text(encoding="utf-8")
        for idx, (old, new) in enumerate(patches, 1):
            count = text.count(old)
            if count != 1:
                warning(f"{label}: {rel} anchor #{idx} matched {count} times; rolling back")
                return False
            text = text.replace(old, new, 1)
        staged[path] = text
    for path, content in staged.items():
        path.write_text(content, encoding="utf-8")
    return True


def apply_push_apns_reregister_fix(root: pathlib.Path) -> bool:
    """#151: Call UIApplication.shared.registerForRemoteNotifications() in refreshAuthorization()
    when notification permission is active and deviceToken is still nil."""
    edits = {
        "Push/App/PushCenter.swift": [
            (
                "        unreadable = shared.unreadableNotices\n"
                "        reschedulePeriodicWake()\n"
                "    }\n",
                "        unreadable = shared.unreadableNotices\n"
                "        reschedulePeriodicWake()\n"
                "        #if os(iOS)\n"
                "        if canNotify, deviceToken == nil {\n"
                "            UIApplication.shared.registerForRemoteNotifications()\n"
                "        }\n"
                "        #endif\n"
                "    }\n",
            ),
        ],
    }
    return apply_atomic_edits(root, edits, "push_apns_reregister_fix")


def apply_push_duplicate_gateway_guard(root: pathlib.Path) -> bool:
    """#154: Deduplicate same-baseURL gateways in AppModel.addBot and prevent an active
    installation->appID mapping in PushShared.remember from being silently overwritten."""
    edits = {
        "App/Model/AppModel.swift": [
            (
                "    @discardableResult\n"
                "    func addBot(\n"
                "        name: String, baseURL: URL, apiKey: String, accent: BotAccent,\n"
                "        backend: BackendLink? = nil, backendCredential: BackendCredential? = nil,\n"
                "        access: GatewayAccess? = nil, accessSecret: String? = nil, certificate identity: ClientIdentity? = nil,\n"
                "        accessSession: AccessSession? = nil, accessHeaders: [String: String] = [:], startsSetup: Bool = true\n"
                "    ) throws -> BotConfiguration {\n"
                "        let isFirst = bots.isEmpty\n"
                "        let access = access.flatMap { $0.isEnabled ? $0 : nil }\n",
                "    private static func hermesNextNormalizedGatewayURL(_ url: URL) -> String {\n"
                "        guard var components = URLComponents(url: url, resolvingAgainstBaseURL: false) else {\n"
                "            return url.absoluteString.lowercased()\n"
                "        }\n"
                "        let scheme = components.scheme?.lowercased()\n"
                "        let host = components.host?.lowercased()\n"
                "        components.scheme = scheme\n"
                "        components.host = host\n"
                "        if let port = components.port,\n"
                "           (scheme == \"http\" && port == 80) || (scheme == \"https\" && port == 443) {\n"
                "            components.port = nil\n"
                "        }\n"
                "        let trimmed = components.path.trimmingCharacters(in: CharacterSet(charactersIn: \"/\"))\n"
                "        components.path = trimmed.isEmpty ? \"\" : \"/\" + trimmed\n"
                "        return components.string ?? url.absoluteString.lowercased()\n"
                "    }\n"
                "\n"
                "    @discardableResult\n"
                "    func addBot(\n"
                "        name: String, baseURL: URL, apiKey: String, accent: BotAccent,\n"
                "        backend: BackendLink? = nil, backendCredential: BackendCredential? = nil,\n"
                "        access: GatewayAccess? = nil, accessSecret: String? = nil, certificate identity: ClientIdentity? = nil,\n"
                "        accessSession: AccessSession? = nil, accessHeaders: [String: String] = [:], startsSetup: Bool = true\n"
                "    ) throws -> BotConfiguration {\n"
                "        let isFirst = bots.isEmpty\n"
                "        let access = access.flatMap { $0.isEnabled ? $0 : nil }\n"
                "        let normalizedURL = Self.hermesNextNormalizedGatewayURL(baseURL)\n"
                "        if let existing = bots.first(where: { Self.hermesNextNormalizedGatewayURL($0.baseURL) == normalizedURL }) {\n"
                "            var merged = existing\n"
                "            merged.name = name\n"
                "            merged.baseURL = baseURL\n"
                "            merged.accent = accent.rawValue\n"
                "            merged.backend = backend ?? existing.backend\n"
                "            merged.access = access ?? existing.access\n"
                "            try updateBot(\n"
                "                merged,\n"
                "                apiKey: apiKey.isEmpty ? nil : apiKey,\n"
                "                backendCredential: backendCredential,\n"
                "                accessSecret: accessSecret,\n"
                "                certificate: identity,\n"
                "                accessSession: accessSession.map(SessionChange.set) ?? .keep,\n"
                "                accessHeaders: accessHeaders.isEmpty ? nil : accessHeaders,\n"
                "                editing: existing\n"
                "            )\n"
                "            select(merged.id)\n"
                "            return merged\n"
                "        }\n",
            ),
        ],
        "Packages/HermesKit/Sources/HermesPush/PushShared.swift": [
            (
                "    /// Remembers a gateway, giving it the first free category slot.\n"
                "    @discardableResult\n"
                "    public func remember(installationID: String, appID: UUID, name: String) -> Gateway {\n"
                "        var all = gateways\n",
                "    /// Remembers a gateway, giving it the first free category slot.\n"
                "    @discardableResult\n"
                "    public func remember(installationID: String, appID: UUID, name: String, activeAppIDs: Set<UUID>? = nil) -> Gateway {\n"
                "        var all = gateways\n"
                "        if let existing = all[installationID], existing.appID != appID,\n"
                "           let activeAppIDs, activeAppIDs.contains(existing.appID) {\n"
                "            return existing\n"
                "        }\n",
            ),
        ],
        "Push/App/PushCenter.swift": [
            (
                "                shared.remember(installationID: registration.installationID, appID: id, name: workspace.bot.name)\n",
                "                shared.remember(installationID: registration.installationID, appID: id, name: workspace.bot.name, activeAppIDs: model.map { Set($0.bots.map(\\.id)) })\n",
            ),
            (
                "                    shared.remember(installationID: installation, appID: id, name: workspace.bot.name)\n",
                "                    shared.remember(installationID: installation, appID: id, name: workspace.bot.name, activeAppIDs: model.map { Set($0.bots.map(\\.id)) })\n",
            ),
            (
                "                shared.remember(installationID: installation, appID: id, name: workspace.bot.name)\n",
                "                shared.remember(installationID: installation, appID: id, name: workspace.bot.name, activeAppIDs: model.map { Set($0.bots.map(\\.id)) })\n",
            ),
        ],
    }
    return apply_atomic_edits(root, edits, "push_duplicate_gateway_guard")


def apply_push_widget_and_away_hardening(root: pathlib.Path) -> bool:
    """#157 (S2 + S4 + O5):
    - S2: Reload Widget DeviceKey cache from Keychain when sealed state decryption fails or local token rotates.
    - S4: Run PushCenter.reportAway concurrently with a 10s budget, cancellation checks, and defer activity.end().
    - O5: Namespace removeDelivered(requests:) by gateway installation ID so withdrawals don't cross gateways."""
    edits = {
        "Push/Widgets/HermesWidgets.swift": [
            (
                "    static func state(_ content: TurnActivityAttributes.ContentState, gateway: UUID) -> TurnActivityState {\n"
                "        let keys = cached[gateway] ?? PushShared.current.keys(for: gateway)\n"
                "        cached[gateway] = keys\n"
                "        if token == nil { token = PushShared.current.activityToken(creating: false) }\n"
                "        return content.state(keys: keys, token: token)\n"
                "    }\n",
                "    static func state(_ content: TurnActivityAttributes.ContentState, gateway: UUID) -> TurnActivityState {\n"
                "        if token == nil || (content.local != nil && content.token != nil && content.token != token) {\n"
                "            token = PushShared.current.activityToken(creating: false)\n"
                "        }\n"
                "        if let local = content.local, let t = content.token, let expected = token, t == expected {\n"
                "            return local\n"
                "        }\n"
                "        if let sealed = content.sealed {\n"
                "            let keys = cached[gateway] ?? PushShared.current.keys(for: gateway)\n"
                "            cached[gateway] = keys\n"
                "            for key in keys {\n"
                "                if let opened = try? key.open(TurnActivityState.self, from: sealed) { return opened }\n"
                "            }\n"
                "            let fresh = PushShared.current.keys(for: gateway)\n"
                "            cached[gateway] = fresh\n"
                "            for key in fresh {\n"
                "                if let opened = try? key.open(TurnActivityState.self, from: sealed) { return opened }\n"
                "            }\n"
                "        }\n"
                "        return content.state(keys: cached[gateway] ?? [], token: token)\n"
                "    }\n",
            ),
        ],
        "Push/App/PushCenter.swift": [
            (
                "        Task {\n"
                "            for (gateway, roster, chats, badge, others) in targets where roster.state.isOnline {\n"
                "                let answer: AppPushClient.PresenceAnswer?\n"
                "                do {\n"
                "                    answer = try await AppPushClient { try await roster.request($0, $1, timeout: .seconds(5)) }\n"
                "                        .setPresence(.away, deviceID: deviceID, sync: chats, unread: badge?.unread, muted: badge?.muted,\n"
                "                                     listed: badge?.listed, unmarked: badge?.unmarked, badgeOthers: badge == nil ? nil : others,\n"
                "                                     badge: badge == nil ? nil : shown)\n"
                "                } catch {\n"
                "                    // The app is leaving, so nothing could show it; the next notice carries the\n"
                "                    // gateway's count, and presence and read sync stay quiet (§15.5).\n"
                "                    Self.logQuiet(\"presence on leaving\", error)\n"
                "                    answer = nil\n"
                "                }\n"
                "                // The open requests as they are now: a count kept from a notice hours ago (a request\n"
                "                // answered elsewhere while the phone slept) leaves the icon here.\n"
                "                if let answer, let installation = installationID(for: gateway) {\n"
                "                    if older.contains(installation) {\n"
                "                        shared.recordLeavingOpen(answer.open, gateway: installation)\n"
                "                    } else {\n"
                "                        shared.recordOpen(answer.open, gateway: installation)\n"
                "                    }\n"
                "                }\n"
                "            }\n"
                "            await applyBadge()\n"
                "            activity.end()\n"
                "        }\n",
                "        Task {\n"
                "            defer { activity.end() }\n"
                "            let onlineTargets = targets.filter { $0.1.state.isOnline }\n"
                "            let deadline = ContinuousClock.now + .seconds(10)\n"
                "            let pending: [Task<(UUID, AppPushClient.PresenceAnswer)?, Never>] = onlineTargets.map { target in\n"
                "                let (gateway, roster, chats, badge, others) = target\n"
                "                return Task {\n"
                "                    guard !Task.isCancelled, ContinuousClock.now < deadline else { return nil }\n"
                "                    var outcome: (UUID, AppPushClient.PresenceAnswer)? = nil\n"
                "                    do {\n"
                "                        let answer = try await AppPushClient { try await roster.request($0, $1, timeout: .seconds(5)) }\n"
                "                            .setPresence(.away, deviceID: deviceID, sync: chats, unread: badge?.unread, muted: badge?.muted,\n"
                "                                         listed: badge?.listed, unmarked: badge?.unmarked, badgeOthers: badge == nil ? nil : others,\n"
                "                                         badge: badge == nil ? nil : shown)\n"
                "                        outcome = (gateway, answer)\n"
                "                    } catch {\n"
                "                        Self.logQuiet(\"presence on leaving\", error)\n"
                "                    }\n"
                "                    return outcome\n"
                "                }\n"
                "            }\n"
                "            for task in pending {\n"
                "                guard !Task.isCancelled, ContinuousClock.now < deadline else {\n"
                "                    task.cancel()\n"
                "                    continue\n"
                "                }\n"
                "                if let (gateway, answer) = await task.value,\n"
                "                   let installation = installationID(for: gateway) {\n"
                "                    if older.contains(installation) {\n"
                "                        shared.recordLeavingOpen(answer.open, gateway: installation)\n"
                "                    } else {\n"
                "                        shared.recordOpen(answer.open, gateway: installation)\n"
                "                    }\n"
                "                }\n"
                "            }\n"
                "            if !Task.isCancelled { await applyBadge() }\n"
                "        }\n",
            ),
            (
                "    /// Removes every delivered notice about these requests (answered here, or anywhere).\n"
                "    func removeDelivered(requests ids: Set<String>) async {\n"
                "        guard !ids.isEmpty else { return }\n"
                "        let center = UNUserNotificationCenter.current()\n"
                "        let delivered = await center.deliveredNotifications()\n"
                "        let gone = delivered.filter { notification in\n"
                "            let info = notification.request.content.userInfo\n"
                "            return (info[PushUserInfo.request] as? String).map(ids.contains) ?? ids.contains(notification.request.identifier)\n"
                "        }.map(\\.request.identifier)\n"
                "        center.removeDeliveredNotifications(withIdentifiers: gone + Array(ids))\n"
                "    }\n",
                "    /// Removes every delivered notice about these requests (answered here, or anywhere).\n"
                "    func removeDelivered(requests ids: Set<String>, gateway: String? = nil) async {\n"
                "        guard !ids.isEmpty else { return }\n"
                "        let center = UNUserNotificationCenter.current()\n"
                "        let delivered = await center.deliveredNotifications()\n"
                "        let gone = delivered.filter { notification in\n"
                "            let info = notification.request.content.userInfo\n"
                "            if let gateway, let noticeGateway = info[PushUserInfo.gateway] as? String,\n"
                "               !noticeGateway.isEmpty, noticeGateway != gateway {\n"
                "                return false\n"
                "            }\n"
                "            return (info[PushUserInfo.request] as? String).map(ids.contains) ?? ids.contains(notification.request.identifier)\n"
                "        }.map(\\.request.identifier)\n"
                "        if gateway != nil {\n"
                "            if !gone.isEmpty { center.removeDeliveredNotifications(withIdentifiers: gone) }\n"
                "        } else {\n"
                "            center.removeDeliveredNotifications(withIdentifiers: gone + Array(ids))\n"
                "        }\n"
                "    }\n",
            ),
            (
                "        let ids = Set(notice.ids)\n"
                "        await removeDelivered(requests: ids)\n",
                "        let ids = Set(notice.ids)\n"
                "        await removeDelivered(requests: ids, gateway: notice.gateway?.id)\n",
            ),
        ],
        "Push/App/PushCenter+Conversations.swift": [
            (
                "            // Answered (here or elsewhere): its notification goes now, not when the withdraw push lands.\n"
                "            Task { await removeDelivered(requests: [old.id]) }\n",
                "            // Answered (here or elsewhere): its notification goes now, not when the withdraw push lands.\n"
                "            let gw = workspace(of: conversation).flatMap { installationID(for: $0.id) }\n"
                "            Task { await removeDelivered(requests: [old.id], gateway: gw) }\n",
            ),
            (
                "        let gone = before.subtracting(now)\n"
                "        if !gone.isEmpty { Task { await removeDelivered(requests: gone) } }\n",
                "        let gone = before.subtracting(now)\n"
                "        let gw = workspace(of: conversation).flatMap { installationID(for: $0.id) }\n"
                "        if !gone.isEmpty { Task { await removeDelivered(requests: gone, gateway: gw) } }\n",
            ),
        ],
        "Push/App/PushResponder.swift": [
            (
                "            if let request = notice.requestID { await center.removeDelivered(requests: [request]) }\n",
                "            if let request = notice.requestID { await center.removeDelivered(requests: [request], gateway: notice.gateway?.id) }\n",
            ),
            (
                "            await center.removeDelivered(requests: [requestID])\n",
                "            await center.removeDelivered(requests: [requestID], gateway: installation)\n",
            ),
        ],
    }
    return apply_atomic_edits(root, edits, "push_widget_and_away_hardening")


def apply_chat_storage_gateway_scope_fix(root: pathlib.Path) -> bool:
    """#167: Scope parts, processes.cleared, and QuoteMemory by gateway UUID, and clean up
    all gateway-scoped UserDefaults keys (goal/parts/processes.cleared/quotes) on removeBot."""
    edits = {
        "App/Model/ConversationModel.swift": [
            (
                "    /// Keeps what the message was made of (skills, Bots and files inline) under both what the\n"
                "    /// gateway stores and what was typed, so a reload draws it the same way.\n"
                "    private func rememberParts(prompt: String, text: String, skills: [String]) {\n"
                "        guard let key = stableKey else { return }\n"
                "        let defaultsKey = \"parts.\\(key)\"\n",
                "    private func hermesNextPartsStorageKey(for key: String) -> String {\n"
                "        if let gatewayID = roster?.botID ?? workspace?.id {\n"
                "            return \"parts.\\(gatewayID.uuidString).\\(key)\"\n"
                "        }\n"
                "        return \"parts.\\(key)\"\n"
                "    }\n"
                "\n"
                "    var hermesNextQuoteChatKey: String? {\n"
                "        guard let chat = inboxKey else { return nil }\n"
                "        if let gatewayID = roster?.botID ?? workspace?.id {\n"
                "            return \"\\(gatewayID.uuidString).\\(chat)\"\n"
                "        }\n"
                "        return chat\n"
                "    }\n"
                "\n"
                "    private func hermesNextForgetScopedStorage() {\n"
                "        if let stableKey {\n"
                "            UserDefaults.standard.removeObject(forKey: hermesNextPartsStorageKey(for: stableKey))\n"
                "        }\n"
                "        if let key = clearedProcessesKey {\n"
                "            UserDefaults.standard.removeObject(forKey: key)\n"
                "        }\n"
                "        if let quoteChat = hermesNextQuoteChatKey {\n"
                "            UserDefaults.standard.removeObject(forKey: \"quotes.\\(quoteChat)\")\n"
                "        }\n"
                "    }\n"
                "\n"
                "    /// Keeps what the message was made of (skills, Bots and files inline) under both what the\n"
                "    /// gateway stores and what was typed, so a reload draws it the same way.\n"
                "    private func rememberParts(prompt: String, text: String, skills: [String]) {\n"
                "        guard let key = stableKey else { return }\n"
                "        let defaultsKey = hermesNextPartsStorageKey(for: key)\n",
            ),
            (
                "    private func restoreParts(in items: inout [TranscriptItem]) {\n"
                "        guard let key = stableKey,\n"
                "              let data = UserDefaults.standard.data(forKey: \"parts.\\(key)\"),\n"
                "              let stored = try? JSONDecoder().decode([String: SentParts].self, from: data), !stored.isEmpty else { return }\n",
                "    private func restoreParts(in items: inout [TranscriptItem]) {\n"
                "        guard let key = stableKey else { return }\n"
                "        let scopedKey = hermesNextPartsStorageKey(for: key)\n"
                "        let data: Data?\n"
                "        if let scoped = UserDefaults.standard.data(forKey: scopedKey) {\n"
                "            data = scoped\n"
                "        } else if !isBotChat, let legacy = UserDefaults.standard.data(forKey: \"parts.\\(key)\") {\n"
                "            UserDefaults.standard.set(legacy, forKey: scopedKey)\n"
                "            UserDefaults.standard.removeObject(forKey: \"parts.\\(key)\")\n"
                "            data = legacy\n"
                "        } else {\n"
                "            data = nil\n"
                "        }\n"
                "        guard let data,\n"
                "              let stored = try? JSONDecoder().decode([String: SentParts].self, from: data), !stored.isEmpty else { return }\n",
            ),
            (
                "    /// The chat's stable key: compression gives it a new session id.\n"
                "    private var clearedProcessesKey: String? {\n"
                "        (stableKey ?? sessionID).map { \"processes.cleared.\\($0)\" }\n"
                "    }\n",
                "    /// The chat's stable key: compression gives it a new session id.\n"
                "    private var clearedProcessesKey: String? {\n"
                "        guard let base = stableKey ?? sessionID else { return nil }\n"
                "        if let gatewayID = roster?.botID ?? workspace?.id {\n"
                "            return \"processes.cleared.\\(gatewayID.uuidString).\\(base)\"\n"
                "        }\n"
                "        return \"processes.cleared.\\(base)\"\n"
                "    }\n",
            ),
            (
                "        if let chat = inboxKey {\n"
                "            for passage in replyingTo.passages {\n"
                "                QuoteMemory.remember(passage.quote, author: passage.author, rowID: passage.rowID, chat: chat)\n"
                "            }\n"
                "        }\n",
                "        if let chat = hermesNextQuoteChatKey {\n"
                "            for passage in replyingTo.passages {\n"
                "                QuoteMemory.remember(passage.quote, author: passage.author, rowID: passage.rowID, chat: chat)\n"
                "            }\n"
                "        }\n",
            ),
            (
                "    func openQuoted(_ text: String) -> (draft: QuotedReply.Draft, message: String) {\n"
                "        let chat = inboxKey\n",
                "    func openQuoted(_ text: String) -> (draft: QuotedReply.Draft, message: String) {\n"
                "        let chat = hermesNextQuoteChatKey\n",
            ),
            (
                "    func forgetLocalData() {\n"
                "        if let stableKey {\n"
                "            UserDefaults.standard.removeObject(forKey: \"parts.\\(stableKey)\")\n",
                "    func forgetLocalData() {\n"
                "        hermesNextForgetScopedStorage()\n"
                "        if let stableKey {\n"
                "            if !isBotChat { UserDefaults.standard.removeObject(forKey: \"parts.\\(stableKey)\") }\n",
            ),
            (
                "        if let stableKey {\n"
                "            UserDefaults.standard.removeObject(forKey: \"parts.\\(stableKey)\")\n",
                "        if let stableKey {\n"
                "            if !isBotChat { UserDefaults.standard.removeObject(forKey: \"parts.\\(stableKey)\") }\n",
            ),
            (
                "        if let cacheKey { await TranscriptCache.removeNow(cacheKey) }\n"
                "    }\n",
                "        hermesNextForgetScopedStorage()\n"
                "        if let cacheKey { await TranscriptCache.removeNow(cacheKey) }\n"
                "    }\n",
            ),
        ],
        "App/Views/Chat/TranscriptView.swift": [
            (
                "            }, assistantName: botTitle ?? \"Hermes\", chat: conversation.inboxKey))\n",
                "            }, assistantName: botTitle ?? \"Hermes\", chat: conversation.hermesNextQuoteChatKey))\n",
            ),
        ],
        "App/Model/AppModel.swift": [
            (
                "        UserDefaults.standard.removeObject(forKey: \"model.\\(botID.uuidString)\")\n"
                "        UserDefaults.standard.removeObject(forKey: \"effort.\\(botID.uuidString)\")\n",
                "        UserDefaults.standard.removeObject(forKey: \"model.\\(botID.uuidString)\")\n"
                "        UserDefaults.standard.removeObject(forKey: \"effort.\\(botID.uuidString)\")\n"
                "        FollowUpQueueStore.hermesNextRemoveAll(gateway: botID)\n"
                "        let hermesNextGatewayPrefixes = [\n"
                "            \"goal.\\(botID.uuidString).\",\n"
                "            \"parts.\\(botID.uuidString).\",\n"
                "            \"processes.cleared.\\(botID.uuidString).\",\n"
                "            \"quotes.\\(botID.uuidString).\",\n"
                "        ]\n"
                "        for key in UserDefaults.standard.dictionaryRepresentation().keys where hermesNextGatewayPrefixes.contains(where: key.hasPrefix) {\n"
                "            UserDefaults.standard.removeObject(forKey: key)\n"
                "        }\n",
            ),
        ],
        "App/Model/FollowUps.swift": [
            (
                "    static func loadOutbox(key: String) -> [OutboxItem] {\n"
                "        read(key: key, in: outboxes)\n"
                "    }\n",
                "    static func loadOutbox(key: String) -> [OutboxItem] {\n"
                "        read(key: key, in: outboxes)\n"
                "    }\n"
                "\n"
                "    /// Removes all persisted queue and outbox folders (including attachment blobs) for a removed gateway (#171).\n"
                "    static func hermesNextRemoveAll(gateway: UUID) {\n"
                "        let prefixes = [\n"
                "            \"gw-\\(gateway.uuidString)-\",\n"
                "            \"bot-\\(gateway.uuidString)-\",\n"
                "        ]\n"
                "        let pathPrefixes = [queues, outboxes].flatMap { root in\n"
                "            prefixes.map { \"\\(root)/\\($0)\" }\n"
                "        }\n"
                "        tickets += 1\n"
                "        for key in Array(unwritten.keys) where pathPrefixes.contains(where: { key.hasPrefix($0) }) {\n"
                "            unwritten.removeValue(forKey: key)\n"
                "        }\n"
                "        let roots = [\n"
                "            HermesStorage.supportRoot.appending(path: queues, directoryHint: .isDirectory),\n"
                "            HermesStorage.supportRoot.appending(path: outboxes, directoryHint: .isDirectory),\n"
                "        ]\n"
                "        let previous = lastWrite\n"
                "        lastWrite = Task {\n"
                "            await previous?.value\n"
                "            await performRemoveGateway(prefixes: prefixes, roots: roots)\n"
                "        }\n"
                "    }\n"
                "\n"
                "    @concurrent\n"
                "    private nonisolated static func performRemoveGateway(prefixes: [String], roots: [URL]) async {\n"
                "        let manager = FileManager.default\n"
                "        for root in roots {\n"
                "            guard let items = try? manager.contentsOfDirectory(at: root, includingPropertiesForKeys: nil) else { continue }\n"
                "            for item in items where prefixes.contains(where: { item.lastPathComponent.hasPrefix($0) }) {\n"
                "                try? manager.removeItem(at: item)\n"
                "            }\n"
                "        }\n"
                "    }\n",
            ),
        ],
        "App/Model/BotWorkspace.swift": [
            (
                "        // What waited to go in it goes with it.\n",
                "        HermesNextQueueStorage.forgetChatStorage(gatewayID: bot.id, stableKey: session.stableID)\n"
                "        // What waited to go in it goes with it.\n",
            ),
        ],
        "App/Model/BotRoster.swift": [
            (
                "    private func dropChat(_ name: String, id: String) {\n"
                "        let key = BotChats.key(name, chatID: id)\n",
                "    private func dropChat(_ name: String, id: String) {\n"
                "        let key = BotChats.key(name, chatID: id)\n"
                "        HermesNextQueueStorage.forgetBotOtherChatStorage(gatewayID: botID, key: key)\n",
            ),
        ],
    }
    return apply_atomic_edits(root, edits, "chat_storage_gateway_scope_fix")
