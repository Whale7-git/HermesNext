import HermesKit
import Observation
import SwiftUI

/// Persists user-toggleable HermesNext UI preferences in UserDefaults.
@MainActor
@Observable
final class HermesNextPreferences {
    static let shared = HermesNextPreferences()
    private static let chatCardStyleKey = "hermesnext.chatCardStyleEnabled"

    var chatCardStyleEnabled: Bool {
        didSet {
            UserDefaults.standard.set(chatCardStyleEnabled, forKey: Self.chatCardStyleKey)
        }
    }

    private init() {
        if UserDefaults.standard.object(forKey: Self.chatCardStyleKey) == nil {
            self.chatCardStyleEnabled = true
        } else {
            self.chatCardStyleEnabled = UserDefaults.standard.bool(forKey: Self.chatCardStyleKey)
        }
    }
}

extension EnvironmentValues {
    /// Active only on iPhone compact Chats list (never on Bots, Search, iPad, or Mac).
    @Entry var hermesNextChatCardStyle = false
}

/// Encapsulates compact iPhone card-list chrome so `SidebarView.body` stays simple to type-check.
struct HermesNextChatListChrome: ViewModifier {
    let isCompact: Bool
    let isChatList: Bool

    func body(content: Content) -> some View {
        let cardActive = isCompact && isChatList && HermesNextPreferences.shared.chatCardStyleEnabled
        let backgroundVisibility: Visibility = (isCompact && !cardActive) ? .automatic : .hidden
        let backgroundColor: Color = cardActive ? Theme.groupedBackground : .clear

        content
            .scrollContentBackground(backgroundVisibility)
            .background(backgroundColor)
            .environment(\.hermesNextChatCardStyle, cardActive)
    }
}

/// One-row 3-pill shortcut bar (Tasks / Skills / Projects) for the compact iPhone Chats list.
struct HermesNextQuickPillsRow: View {
    let workspace: BotWorkspace

    var body: some View {
        HStack(spacing: 8) {
            pillButton(title: String(localized: "Tasks"), symbol: "calendar.badge.clock") {
                workspace.pick(.tasks)
            }
            pillButton(title: String(localized: "Skills"), symbol: "book.closed") {
                workspace.pick(.skills)
            }
            if workspace.showsProjects, let projects = workspace.projects, projects.isAvailable {
                let count = projects.activeProjects.count
                pillButton(
                    title: count > 0 ? String(localized: "Projects \(count)") : String(localized: "Projects"),
                    symbol: "folder"
                ) {
                    workspace.pick(.allProjects)
                }
            }
        }
        .padding(.top, 2)
        .padding(.bottom, 4)
        .listRowInsets(EdgeInsets(top: 0, leading: 14, bottom: 0, trailing: 14))
        .listRowSeparator(.hidden)
        .listRowBackground(Color.clear)
    }

    private func pillButton(title: String, symbol: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 5) {
                Image(systemName: symbol)
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Theme.secondaryText)
                Text(title)
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Theme.primaryText)
                    .lineLimit(1)
            }
            .frame(maxWidth: .infinity, minHeight: 36)
            .padding(.horizontal, 8)
            .background(
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .fill(Theme.groupedCell)
            )
            .overlay(
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .strokeBorder(Theme.hairline, lineWidth: 0.5)
            )
            .contentShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
        }
        .buttonStyle(.plain)
    }
}

/// Time buckets for compact iPhone Chats list: Pinned (if any), Today, Yesterday, Earlier.
struct HermesNextChatBucket: Identifiable {
    enum Kind: String {
        case pinned, today, yesterday, earlier

        var title: String {
            switch self {
            case .pinned: String(localized: "Pinned")
            case .today: String(localized: "Today")
            case .yesterday: String(localized: "Yesterday")
            case .earlier: String(localized: "Earlier")
            }
        }
    }

    let kind: Kind
    let sessions: [HermesSession]
    var id: String { kind.rawValue }
    var title: String { kind.title }

    @MainActor
    static func group<S: Sequence>(_ sessions: S, workspace: BotWorkspace, calendar: Calendar = .current) -> [HermesNextChatBucket] where S.Element == HermesSession {
        var pinned: [HermesSession] = []
        var today: [HermesSession] = []
        var yesterday: [HermesSession] = []
        var earlier: [HermesSession] = []
        var seen = Set<String>()

        for session in sessions {
            guard seen.insert(session.stableID).inserted else { continue }
            if session.pinned {
                pinned.append(session)
            } else if let date = workspace.rowTime(session) {
                if calendar.isDateInToday(date) {
                    today.append(session)
                } else if calendar.isDateInYesterday(date) {
                    yesterday.append(session)
                } else {
                    earlier.append(session)
                }
            } else {
                earlier.append(session)
            }
        }

        var result: [HermesNextChatBucket] = []
        if !pinned.isEmpty { result.append(.init(kind: .pinned, sessions: pinned)) }
        if !today.isEmpty { result.append(.init(kind: .today, sessions: today)) }
        if !yesterday.isEmpty { result.append(.init(kind: .yesterday, sessions: yesterday)) }
        if !earlier.isEmpty { result.append(.init(kind: .earlier, sessions: earlier)) }
        return result
    }
}
