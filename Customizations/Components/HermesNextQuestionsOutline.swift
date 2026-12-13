import HermesKit
import SwiftUI

struct HermesNextQuestionItem: Identifiable, Hashable {
    var id: String { rowID }
    let rowID: String
    let displayID: String
    let ordinal: Int
    let timestamp: Date?
    let previewText: String
    let searchText: String
    let isSteer: Bool
}

struct HermesNextReplyHeading: Identifiable, Hashable {
    let id: String
    let rowID: String
    let displayID: String
    let replyOrdinal: Int
    let level: Int
    let title: String
    let timestamp: Date?
}

struct HermesNextReplyOutlineGroup: Identifiable, Hashable {
    var id: String { rowID }
    let rowID: String
    let displayID: String
    let replyOrdinal: Int
    let timestamp: Date?
    let headings: [HermesNextReplyHeading]
}

enum HermesNextQuestionOutlineBuilder {
    static func items(in conversation: ConversationModel) -> [HermesNextQuestionItem] {
        var result: [HermesNextQuestionItem] = []
        var ordinal = 0
        for item in conversation.rows {
            guard case .user(let entry) = item, entry.isFromPerson else { continue }
            ordinal += 1
            let rawText = entry.text.trimmingCharacters(in: .whitespacesAndNewlines)
            let preview = previewLabel(for: entry, rawText: rawText)
            let search = searchBody(for: entry, rawText: rawText, fallback: preview)
            result.append(HermesNextQuestionItem(
                rowID: entry.id,
                displayID: conversation.displayID(for: item),
                ordinal: ordinal,
                timestamp: entry.timestamp,
                previewText: preview,
                searchText: search,
                isSteer: entry.isSteer
            ))
        }
        return result
    }

    static func formatTimestamp(_ date: Date?, now: Date = .now) -> String? {
        guard let date else { return nil }
        let calendar = Calendar.current
        if calendar.isDate(date, inSameDayAs: now) {
            return date.formatted(.dateTime.hour(.twoDigits(amPM: .omitted)).minute(.twoDigits))
        }
        if calendar.component(.year, from: date) == calendar.component(.year, from: now) {
            return date.formatted(.dateTime.month(.twoDigits).day(.twoDigits).hour(.twoDigits(amPM: .omitted)).minute(.twoDigits))
        }
        return date.formatted(.dateTime.year().month(.twoDigits).day(.twoDigits).hour(.twoDigits(amPM: .omitted)).minute(.twoDigits))
    }

    private static func previewLabel(for entry: UserEntry, rawText: String) -> String {
        if !rawText.isEmpty {
            return rawText.replacingOccurrences(of: "\n", with: " ")
        }
        var badges: [String] = []
        if entry.voicePath != nil {
            badges.append("[\(String(localized: "Voice Message"))]")
        }
        let imageCount = entry.imagePlaceholderCount + entry.inlineImageURLs.count
        if imageCount > 0 {
            badges.append("[\(String(localized: "Image")) ×\(imageCount)]")
        }
        if !entry.fileNames.isEmpty {
            let names = entry.fileNames.prefix(2).joined(separator: ", ")
            let suffix = entry.fileNames.count > 2 ? " +\(entry.fileNames.count - 2)" : ""
            badges.append("[\(String(localized: "File")): \(names)\(suffix)]")
        }
        if !entry.skillNames.isEmpty {
            badges.append("[\(entry.skillNames.map { "/\($0)" }.joined(separator: " "))]")
        }
        return badges.isEmpty ? "[\(String(localized: "Message"))]" : badges.joined(separator: " ")
    }

    private static func searchBody(for entry: UserEntry, rawText: String, fallback: String) -> String {
        var parts: [String] = []
        if !rawText.isEmpty { parts.append(rawText) }
        if !entry.fileNames.isEmpty { parts.append(entry.fileNames.joined(separator: " ")) }
        if !entry.skillNames.isEmpty { parts.append(entry.skillNames.joined(separator: " ")) }
        if parts.isEmpty { parts.append(fallback) }
        return parts.joined(separator: " ")
    }
}

enum HermesNextReplyOutlineBuilder {
    static func groups(in conversation: ConversationModel) -> [HermesNextReplyOutlineGroup] {
        var groups: [HermesNextReplyOutlineGroup] = []
        var replyOrdinal = 0
        for item in conversation.rows {
            guard case .assistant(let turn) = item else { continue }
            guard turn.state != .streaming && turn.state != .waitingForApproval else { continue }
            let readable = ReplySplitter.readableText(turn.answer)
            let trimmed = readable.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !trimmed.isEmpty else { continue }
            replyOrdinal += 1

            let parsed = extractHeadings(from: trimmed)
            guard !parsed.isEmpty else { continue }

            let displayID = conversation.displayID(for: item)
            let timestamp = turn.finishedAt ?? turn.startedAt
            let headings = parsed.enumerated().map { idx, entry in
                HermesNextReplyHeading(
                    id: "\(turn.id)#h\(idx)",
                    rowID: turn.id,
                    displayID: displayID,
                    replyOrdinal: replyOrdinal,
                    level: entry.level,
                    title: entry.title,
                    timestamp: timestamp
                )
            }
            groups.append(HermesNextReplyOutlineGroup(
                rowID: turn.id,
                displayID: displayID,
                replyOrdinal: replyOrdinal,
                timestamp: timestamp,
                headings: headings
            ))
        }
        return groups
    }

    static func extractHeadings(from markdown: String) -> [(level: Int, title: String)] {
        var results: [(level: Int, title: String)] = []
        var inFence = false
        var fenceChar: Character = "`"
        var fenceLength = 0

        for rawLine in markdown.split(separator: "\n", omittingEmptySubsequences: false) {
            let trimmedLeading = rawLine.drop(while: { $0 == " " || $0 == "\t" })
            if let first = trimmedLeading.first, first == "`" || first == "~" {
                let runCount = trimmedLeading.prefix(while: { $0 == first }).count
                if runCount >= 3 {
                    if !inFence {
                        inFence = true
                        fenceChar = first
                        fenceLength = runCount
                        continue
                    } else if first == fenceChar && runCount >= fenceLength {
                        let rest = trimmedLeading.dropFirst(runCount).trimmingCharacters(in: .whitespaces)
                        if rest.isEmpty {
                            inFence = false
                            continue
                        }
                    }
                }
            }
            if inFence { continue }

            guard trimmedLeading.first == "#" else { continue }
            let hashes = trimmedLeading.prefix(while: { $0 == "#" }).count
            guard (1...4).contains(hashes) else { continue }
            let afterHashes = trimmedLeading.dropFirst(hashes)
            guard let sep = afterHashes.first, sep == " " || sep == "\t" else { continue }

            var title = String(afterHashes).trimmingCharacters(in: .whitespacesAndNewlines)
            while title.hasSuffix("#") {
                let without = title.dropLast()
                if without.isEmpty || without.last == " " || without.last == "\t" || without.last == "#" {
                    title = String(without).trimmingCharacters(in: .whitespacesAndNewlines)
                } else {
                    break
                }
            }
            title = cleanInlineMarkdown(title)
            guard !title.isEmpty else { continue }
            results.append((level: hashes, title: title))
        }
        return results
    }

    private static func cleanInlineMarkdown(_ text: String) -> String {
        var s = text
        for token in ["**", "__", "`"] {
            s = s.replacingOccurrences(of: token, with: "")
        }
        return s.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}

struct HermesNextQuestionsOutlineSheet: View {
    @Bindable var conversation: ConversationModel
    let onSelectQuestion: (String, String, Bool) -> Void

    private enum OutlineTab: String, CaseIterable, Identifiable {
        case questions
        case replies

        var id: String { rawValue }
    }

    @Environment(\.dismiss) private var dismiss
    @State private var selectedTab: OutlineTab = .questions
    @State private var query = ""

    private var allItems: [HermesNextQuestionItem] {
        HermesNextQuestionOutlineBuilder.items(in: conversation)
    }

    private var filteredItems: [HermesNextQuestionItem] {
        let trimmed = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return allItems }
        return allItems.filter { item in
            item.searchText.localizedCaseInsensitiveContains(trimmed)
        }
    }

    private var allReplyGroups: [HermesNextReplyOutlineGroup] {
        HermesNextReplyOutlineBuilder.groups(in: conversation)
    }

    private var filteredReplyGroups: [HermesNextReplyOutlineGroup] {
        let trimmed = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return allReplyGroups }
        return allReplyGroups.compactMap { group in
            let matched = group.headings.filter { $0.title.localizedCaseInsensitiveContains(trimmed) }
            guard !matched.isEmpty else { return nil }
            return HermesNextReplyOutlineGroup(
                rowID: group.rowID,
                displayID: group.displayID,
                replyOrdinal: group.replyOrdinal,
                timestamp: group.timestamp,
                headings: matched
            )
        }
    }

    var body: some View {
        NavigationStack {
            List {
                switch selectedTab {
                case .questions:
                    questionsSections
                case .replies:
                    replyOutlineSections
                }

                if conversation.hasEarlierMessages {
                    Section {
                        Button {
                            Task { await conversation.loadEarlier() }
                        } label: {
                            HStack {
                                Spacer()
                                if conversation.isLoadingEarlier {
                                    ProgressView()
                                        .padding(.trailing, 6)
                                    Text(selectedTab == .questions ? String(localized: "Loading earlier questions…") : String(localized: "Loading earlier messages…"))
                                } else {
                                    Label(selectedTab == .questions ? String(localized: "Load Earlier Questions") : String(localized: "Load Earlier Messages"), systemImage: "arrow.up.circle")
                                }
                                Spacer()
                            }
                        }
                        .disabled(conversation.isLoadingEarlier)
                    }
                }
            }
            .safeAreaInset(edge: .top, spacing: 0) {
                Picker("", selection: $selectedTab) {
                    Text(String(localized: "My Questions")).tag(OutlineTab.questions)
                    Text(String(localized: "Reply Outline")).tag(OutlineTab.replies)
                }
                .pickerStyle(.segmented)
                .padding(.horizontal, 16)
                .padding(.vertical, 8)
                .background(.bar)
            }
            .searchable(
                text: $query,
                prompt: Text(selectedTab == .questions ? String(localized: "Search questions…") : String(localized: "Search headings…"))
            )
            .navigationTitle(selectedTab == .questions ? String(localized: "My Questions") : String(localized: "Reply Outline"))
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            #endif
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(String(localized: "Done")) { dismiss() }
                }
            }
        }
        .presentationDetents([.medium, .large])
    }

    @ViewBuilder
    private var questionsSections: some View {
        Section {
            if filteredItems.isEmpty {
                ContentUnavailableView {
                    Label(
                        query.isEmpty ? String(localized: "No Questions Yet") : String(localized: "No Matching Questions"),
                        systemImage: query.isEmpty ? "text.bubble" : "magnifyingglass"
                    )
                } description: {
                    if query.isEmpty {
                        Text(String(localized: "Your sent questions in this loaded conversation will appear here."))
                    } else {
                        Text(String(localized: "Try a different keyword or load earlier messages."))
                    }
                }
                .listRowBackground(Color.clear)
            } else {
                ForEach(filteredItems.reversed()) { item in
                    Button {
                        onSelectQuestion(item.rowID, item.displayID, false)
                        dismiss()
                    } label: {
                        VStack(alignment: .leading, spacing: 4) {
                            HStack(spacing: 6) {
                                Text("#\(item.ordinal)")
                                    .font(.caption.weight(.semibold))
                                    .monospacedDigit()
                                    .foregroundStyle(Theme.secondaryText)
                                if let ts = HermesNextQuestionOutlineBuilder.formatTimestamp(item.timestamp) {
                                    Text(ts)
                                        .font(.caption)
                                        .monospacedDigit()
                                        .foregroundStyle(Theme.tertiaryText)
                                }
                                if item.isSteer {
                                    Text(String(localized: "Steer"))
                                        .font(.caption2.weight(.medium))
                                        .foregroundStyle(Color.accentColor)
                                        .padding(.horizontal, 6)
                                        .padding(.vertical, 2)
                                        .background(Color.accentColor.opacity(0.12), in: Capsule())
                                }
                                Spacer()
                            }
                            Text(item.previewText)
                                .font(.subheadline)
                                .foregroundStyle(Theme.primaryText)
                                .lineLimit(2)
                                .multilineTextAlignment(.leading)
                        }
                        .padding(.vertical, 3)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                }
            }
        } header: {
            HStack {
                Text(String(localized: "Loaded \(allItems.count) questions"))
                if conversation.hasEarlierMessages {
                    Text("·")
                    Text(String(localized: "Earlier history not loaded"))
                }
            }
            .font(.caption)
        }
    }

    @ViewBuilder
    private var replyOutlineSections: some View {
        if filteredReplyGroups.isEmpty {
            Section {
                ContentUnavailableView {
                    Label(
                        query.isEmpty ? String(localized: "No Headings Yet") : String(localized: "No Matching Headings"),
                        systemImage: query.isEmpty ? "list.bullet.rectangle" : "magnifyingglass"
                    )
                } description: {
                    if query.isEmpty {
                        Text(String(localized: "Assistant replies with Markdown headings (## / ###) will appear here."))
                    } else {
                        Text(String(localized: "Try a different keyword or load earlier messages."))
                    }
                }
                .listRowBackground(Color.clear)
            } header: {
                HStack {
                    Text(String(localized: "Loaded \(allReplyGroups.count) replies with headings"))
                    if conversation.hasEarlierMessages {
                        Text("·")
                        Text(String(localized: "Earlier history not loaded"))
                    }
                }
                .font(.caption)
            }
        } else {
            ForEach(filteredReplyGroups.reversed()) { group in
                Section {
                    ForEach(group.headings) { heading in
                        Button {
                            onSelectQuestion(heading.rowID, heading.displayID, true)
                            dismiss()
                        } label: {
                            HStack(alignment: .firstTextBaseline, spacing: 8) {
                                Text("H\(heading.level)")
                                    .font(.caption2.weight(.semibold))
                                    .monospacedDigit()
                                    .foregroundStyle(heading.level <= 2 ? Color.accentColor : Theme.tertiaryText)
                                    .frame(width: 22, alignment: .leading)
                                Text(heading.title)
                                    .font(heading.level <= 2 ? .subheadline.weight(.medium) : .subheadline)
                                    .foregroundStyle(Theme.primaryText)
                                    .lineLimit(2)
                                    .multilineTextAlignment(.leading)
                                Spacer(minLength: 4)
                            }
                            .padding(.leading, CGFloat(Swift.max(0, heading.level - 1)) * 10)
                            .padding(.vertical, 2)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                    }
                } header: {
                    HStack(spacing: 6) {
                        Text(String(localized: "Reply #\(group.replyOrdinal)"))
                        if let ts = HermesNextQuestionOutlineBuilder.formatTimestamp(group.timestamp) {
                            Text("·")
                            Text(ts)
                        }
                        Spacer()
                        Text(group.headings.count == 1 ? String(localized: "1 heading") : String(localized: "\(group.headings.count) headings"))
                    }
                    .font(.caption)
                }
            }
        }
    }
}
