#if os(iOS)
import Foundation
import HermesKit
#if HERMES_PUSH
import HermesPush
#endif
import UIKit

/// A pinned Home Screen quick action for a chat currently driving the app icon badge
/// (a pending "needs you" approval/question or an unread chat/Bot/group).
struct HermesNextBadgeShortcut: Equatable, Sendable {
    enum Kind: String, Equatable, Sendable {
        case session
        case bot
        case botChat
        case group
    }

    let gatewayID: UUID
    let gatewayName: String
    let kind: Kind
    let targetID: String
    let title: String
    let needsYou: Bool
    let since: Date
}

/// One tap of a pinned badge quick action. A unique `id` lets repeated taps of the same target fire again.
struct HermesNextBadgeShortcutRequest: Equatable, Sendable {
    let id = UUID()
    let gatewayID: UUID
    let kind: HermesNextBadgeShortcut.Kind
    let targetID: String
}

/// Publishes up to 2 pinned "Needs You" / "Unread" items at the top of the iOS Home Screen
/// quick-actions menu, filling the remaining slots (up to iOS's 4-item limit) with the stock
/// "Message <Bot>" shortcuts.
@MainActor
enum HermesNextBadgeQuickActions {
    static let shortcutType = "com.whale7.hermesnext.open-badge"
    static let maxPinned = 2
    static let maxTotal = BotMessageShortcut.limit

    static func collect(from model: AppModel) -> [HermesNextBadgeShortcut] {
        let includeUnread: Bool
        #if HERMES_PUSH
        includeUnread = PushShared.current.badgeMode == .unreadChats
        #else
        includeUnread = true
        #endif

        let orderedBots = model.bots.filter { $0.id == model.selectedBotID }
            + model.bots.filter { $0.id != model.selectedBotID }

        var candidates: [HermesNextBadgeShortcut] = []
        var seen: Set<String> = []

        func dedupKey(gatewayID: UUID, kind: HermesNextBadgeShortcut.Kind, targetID: String) -> String {
            "\(gatewayID.uuidString)|\(kind.rawValue)|\(targetID)"
        }

        for bot in orderedBots {
            guard let workspace = model.workspaces[bot.id] else { continue }
            let visibleBotNames = Set(workspace.roster?.visibleBots.map(\.name) ?? [])

            // Tier 1: chats waiting on the user (approvals / questions).
            for (key, line) in workspace.activity.lines where line.needsYou {
                guard let resolved = resolve(
                    key: key,
                    workspace: workspace,
                    gatewayID: bot.id,
                    gatewayName: bot.name,
                    visibleBotNames: visibleBotNames,
                    needsYou: true,
                    fallbackDate: .now
                ) else { continue }
                let idKey = dedupKey(gatewayID: resolved.gatewayID, kind: resolved.kind, targetID: resolved.targetID)
                if seen.insert(idKey).inserted {
                    candidates.append(resolved)
                }
            }

            // Tier 2: unread chats counted toward the icon badge.
            guard includeUnread else { continue }
            for chat in workspace.unread.badgeChats() {
                guard !chat.key.hasPrefix("push:") else { continue }
                guard let resolved = resolve(
                    key: chat.key,
                    workspace: workspace,
                    gatewayID: bot.id,
                    gatewayName: bot.name,
                    visibleBotNames: visibleBotNames,
                    needsYou: false,
                    fallbackDate: chat.since
                ) else { continue }
                let idKey = dedupKey(gatewayID: resolved.gatewayID, kind: resolved.kind, targetID: resolved.targetID)
                if seen.insert(idKey).inserted {
                    candidates.append(resolved)
                }
            }
        }

        candidates.sort { lhs, rhs in
            if lhs.needsYou != rhs.needsYou { return lhs.needsYou }
            if lhs.since != rhs.since { return lhs.since > rhs.since }
            if lhs.gatewayID != rhs.gatewayID { return lhs.gatewayID.uuidString < rhs.gatewayID.uuidString }
            return lhs.targetID < rhs.targetID
        }

        return Array(candidates.prefix(maxPinned))
    }

    private static func resolve(
        key: String,
        workspace: BotWorkspace,
        gatewayID: UUID,
        gatewayName: String,
        visibleBotNames: Set<String>,
        needsYou: Bool,
        fallbackDate: Date
    ) -> HermesNextBadgeShortcut? {
        if key.hasPrefix("bot:") {
            let profile = String(key.dropFirst(4))
            guard !profile.isEmpty else { return nil }
            if !visibleBotNames.isEmpty && !visibleBotNames.contains(profile) { return nil }
            let botProfile = workspace.roster?.bot(named: profile)
            let rawTitle = botProfile?.title.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            let title = rawTitle.isEmpty ? profile : rawTitle
            let since = botProfile?.chatActivity ?? fallbackDate
            return HermesNextBadgeShortcut(
                gatewayID: gatewayID,
                gatewayName: gatewayName,
                kind: .bot,
                targetID: profile,
                title: title,
                needsYou: needsYou,
                since: since
            )
        }
        if key.hasPrefix("group:") {
            let roomID = String(key.dropFirst(6))
            guard !roomID.isEmpty else { return nil }
            let room = workspace.roster?.groupRooms.room(roomID)
            let rawTitle = room?.name.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            let title = rawTitle.isEmpty ? roomID : rawTitle
            let since = room?.updatedAt ?? fallbackDate
            return HermesNextBadgeShortcut(
                gatewayID: gatewayID,
                gatewayName: gatewayName,
                kind: .group,
                targetID: roomID,
                title: title,
                needsYou: needsYou,
                since: since
            )
        }
        if let parsed = BotChats.parse(key: key) {
            if !visibleBotNames.isEmpty && !visibleBotNames.contains(parsed.bot) { return nil }
            let otherChat = workspace.roster?.otherChats[parsed.bot]?.first(where: { $0.id == parsed.chatID })
            let botProfile = workspace.roster?.bot(named: parsed.bot)
            let botTitle = botProfile?.title.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            let chatTitle = otherChat?.title?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            let title: String
            if !chatTitle.isEmpty {
                title = chatTitle
            } else if !botTitle.isEmpty {
                title = botTitle
            } else {
                title = parsed.bot
            }
            let since = otherChat?.time ?? botProfile?.chatActivity ?? fallbackDate
            return HermesNextBadgeShortcut(
                gatewayID: gatewayID,
                gatewayName: gatewayName,
                kind: .botChat,
                targetID: key,
                title: title,
                needsYou: needsYou,
                since: since
            )
        }
        guard let session = workspace.session(forKey: key) else { return nil }
        return HermesNextBadgeShortcut(
            gatewayID: gatewayID,
            gatewayName: gatewayName,
            kind: .session,
            targetID: session.stableID,
            title: session.displayTitle,
            needsYou: needsYou,
            since: session.lastActive ?? fallbackDate
        )
    }

    static func publish(botShortcuts: [BotMessageShortcut], from model: AppModel) {
        let pinned = collect(from: model)
        let showGatewaySubtitle = model.bots.count > 1

        let pinnedItems: [UIApplicationShortcutItem] = pinned.map { item in
            let title = item.needsYou
                ? String(localized: "Needs You: \(item.title)")
                : String(localized: "Unread: \(item.title)")
            let iconName = item.needsYou ? "exclamationmark.bubble" : "message.badge"
            return UIApplicationShortcutItem(
                type: shortcutType,
                localizedTitle: title,
                localizedSubtitle: showGatewaySubtitle ? item.gatewayName : nil,
                icon: UIApplicationShortcutIcon(systemImageName: iconName),
                userInfo: [
                    "gateway": item.gatewayID.uuidString as NSString,
                    "kind": item.kind.rawValue as NSString,
                    "target": item.targetID as NSString,
                ]
            )
        }

        let pinnedBotKeys = Set(
            pinned
                .filter { $0.kind == .bot }
                .map { "\($0.gatewayID.uuidString)|\($0.targetID)" }
        )

        let remainingSlots = max(0, maxTotal - pinnedItems.count)
        let botItems: [UIApplicationShortcutItem] = botShortcuts
            .filter { !pinnedBotKeys.contains("\($0.gatewayID.uuidString)|\($0.profile)") }
            .prefix(remainingSlots)
            .map { shortcut in
                UIApplicationShortcutItem(
                    type: BotMessageShortcut.type,
                    localizedTitle: String(localized: "Message \(shortcut.title)"),
                    localizedSubtitle: shortcut.subtitle,
                    icon: UIApplicationShortcutIcon(systemImageName: "message"),
                    userInfo: shortcut.userInfo.mapValues { $0 as NSString }
                )
            }

        UIApplication.shared.shortcutItems = pinnedItems + botItems
    }

    static func parse(_ item: UIApplicationShortcutItem) -> HermesNextBadgeShortcutRequest? {
        guard item.type == shortcutType else { return nil }
        let info = item.userInfo ?? [:]
        guard let gatewayRaw = info["gateway"] as? String,
              let gatewayID = UUID(uuidString: gatewayRaw),
              let kindRaw = info["kind"] as? String,
              let kind = HermesNextBadgeShortcut.Kind(rawValue: kindRaw),
              let target = info["target"] as? String,
              !target.isEmpty else {
            return nil
        }
        return HermesNextBadgeShortcutRequest(gatewayID: gatewayID, kind: kind, targetID: target)
    }

    static func open(
        _ request: HermesNextBadgeShortcutRequest,
        app: AppModel,
        windowID: UUID,
        currentGatewayID: UUID?
    ) async {
        guard let workspace = app.workspaces[request.gatewayID] else { return }
        if currentGatewayID != request.gatewayID {
            app.select(request.gatewayID, in: windowID)
        }
        workspace.roster?.connectIfNeeded(quietly: true)

        let deadline = ContinuousClock.now.advanced(by: .seconds(5))
        var refreshedSessionsOnce = false
        while !Task.isCancelled {
            switch request.kind {
            case .session:
                if workspace.session(forKey: request.targetID) != nil {
                    workspace.sidebarMode = .chats
                    workspace.selection = .session(request.targetID)
                    return
                }
                if workspace.hasFetchedSessions {
                    if !refreshedSessionsOnce {
                        refreshedSessionsOnce = true
                        await workspace.refreshSessions()
                        continue
                    }
                    workspace.showChatList()
                    return
                }
                if ContinuousClock.now >= deadline {
                    workspace.showChatList()
                    return
                }
            case .bot:
                if let roster = workspace.roster, roster.hasLoaded {
                    if roster.profiles.contains(where: { $0.name == request.targetID }) {
                        workspace.sidebarMode = .bots
                        workspace.selection = .bot(request.targetID)
                        return
                    }
                    if roster.hasLiveList || ContinuousClock.now >= deadline {
                        workspace.showChatList()
                        return
                    }
                } else if ContinuousClock.now >= deadline {
                    workspace.showChatList()
                    return
                }
            case .botChat:
                guard let parsed = BotChats.parse(key: request.targetID) else {
                    workspace.showChatList()
                    return
                }
                if let roster = workspace.roster, roster.hasLoaded {
                    if roster.profiles.contains(where: { $0.name == parsed.bot }) {
                        workspace.sidebarMode = .bots
                        workspace.pick(.botChat(parsed.bot, parsed.chatID))
                        return
                    }
                    if roster.hasLiveList || ContinuousClock.now >= deadline {
                        workspace.showChatList()
                        return
                    }
                } else if ContinuousClock.now >= deadline {
                    workspace.showChatList()
                    return
                }
            case .group:
                if let roster = workspace.roster, roster.hasLoaded {
                    if roster.groupRooms.room(request.targetID) != nil {
                        workspace.sidebarMode = .bots
                        workspace.selection = .group(request.targetID)
                        return
                    }
                    if roster.hasLiveList || ContinuousClock.now >= deadline {
                        workspace.showChatList()
                        return
                    }
                } else if ContinuousClock.now >= deadline {
                    workspace.showChatList()
                    return
                }
            }
            try? await Task.sleep(for: .milliseconds(250))
        }
    }
}
#endif
