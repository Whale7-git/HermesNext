"""UI, theme, keyboard, chat list, gateway order, usage, and voice end-call overlays."""
import json
import shutil

from .common import patch, patch_atomic, warning


def apply_theme(root):
    tokens = json.loads((root / "Customizations/Theme/tokens.json").read_text())
    target = root / "App/Design/Theme.swift"
    if not target.is_file():
        warning("theme source missing; keeping upstream theme")
        return False
    text = target.read_text()
    lines = text.splitlines(keepends=True)
    expected = {item["expected"]: item["replacement"] for item in tokens}
    counts = {key: sum(line.rstrip("\r\n") == key for line in lines) for key in expected}
    if any(count != 1 for count in counts.values()):
        warning("theme token changed; keeping complete upstream theme")
        return False
    result = []
    for line in lines:
        body = line.rstrip("\r\n")
        result.append(expected.get(body, body) + line[len(body):])
    target.write_text("".join(result))
    return True


def apply_language_entry(root):
    destination = root / "App/HermesNext/HermesNextLanguageSettings.swift"
    if destination.exists():
        warning("language component path occupied; keeping upstream Settings")
        return {}
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / "Customizations/Components/HermesNextLanguageSettings.swift", destination)
    settings = "App/Views/Settings/SettingsView.swift"
    results = {}
    a = "            Form {\n                GatewaysSection(editing: $editing, isAddingBot: $isAddingBot)"
    results["phone_settings"] = patch(root, settings, a, a.replace("                GatewaysSection", "                HermesNextLanguageSection()\n                GatewaysSection"), "iPhone Settings")
    a = "        Form {\n            AppearanceSection()\n            AboutSection()\n        }"
    results["split_settings"] = patch(root, settings, a, a.replace("            AppearanceSection()", "            HermesNextLanguageSection()\n            AppearanceSection()"), "split Settings")
    a = '        Form {\n            Section {\n                Picker("Appearance", selection: $appearance) {'
    results["mac_settings"] = patch(root, "App/Views/Settings/MacSettingsView.swift", a, a.replace("            Section {", "            HermesNextLanguageSection()\n            Section {", 1), "Mac Settings")
    welcome = "App/Views/Welcome/WelcomeTour.swift"
    a = (
        "                WelcomeBrand()\n"
        "                    .frame(maxWidth: .infinity, alignment: .leading)\n"
        "                    .padding(.horizontal, 20)\n"
        "                    // With no status bar above it (iPhone Duo's outer display has it at the side),\n"
        "                    // the brand keeps its distance from the screen's edge.\n"
        "                    .padding(.top, geometry.safeAreaInsets.top < 20 ? 24 : 8)"
    )
    b = (
        "                HStack {\n"
        "                    WelcomeBrand()\n"
        "                    Spacer(minLength: 8)\n"
        "                    HermesNextLanguageButton(iconOnly: true)\n"
        "                }\n"
        "                .padding(.horizontal, 20)\n"
        "                // With no status bar above it (iPhone Duo's outer display has it at the side),\n"
        "                // the brand keeps its distance from the screen's edge.\n"
        "                .padding(.top, geometry.safeAreaInsets.top < 20 ? 24 : 8)"
    )
    results["phone_welcome"] = patch(root, welcome, a, b, "iPhone welcome")
    a = "                WelcomeBrand(size: 26)\n                    .padding(.bottom, 26)"
    b = "                HStack {\n                    WelcomeBrand(size: 26)\n                    Spacer(minLength: 8)\n                    HermesNextLanguageButton(iconOnly: true)\n                }\n                .padding(.bottom, 26)"
    results["pad_welcome"] = patch(root, welcome, a, b, "iPad welcome")
    return results


def apply_keyboard_send(root):
    """Wire iOS soft-keyboard Return key to sendWithReturn atomically."""
    patches = [
        (
            '        view.accessibilityLabel = String(localized: "Message")',
            '        view.accessibilityLabel = String(localized: "Message")\n'
            '        view.sendWithReturn = sendWithReturn\n'
            '        view.returnKeyType = sendWithReturn ? .send : .default',
        ),
        (
            "        view.onKey = onKey\n"
            "        view.menuOpen = menuOpen\n"
            "        view.isEditable = isEnabled",
            "        view.onKey = onKey\n"
            "        view.menuOpen = menuOpen\n"
            "        view.sendWithReturn = sendWithReturn\n"
            "        let desiredReturnKey: UIReturnKeyType = sendWithReturn ? .send : .default\n"
            "        if view.returnKeyType != desiredReturnKey {\n"
            "            view.returnKeyType = desiredReturnKey\n"
            "            if view.isFirstResponder {\n"
            "                view.reloadInputViews()\n"
            "            }\n"
            "        }\n"
            "        view.isEditable = isEnabled",
        ),
        (
            "    func textView(_ textView: UITextView, shouldChangeTextIn range: NSRange, replacementText text: String) -> Bool {\n"
            '        // "@writer " typed out in full becomes the pill it names.',
            "    func textView(_ textView: UITextView, shouldChangeTextIn range: NSRange, replacementText text: String) -> Bool {\n"
            '        if text == "\\n", range.length == 0, parent.sendWithReturn, textView.markedTextRange == nil {\n'
            "            return !parent.onKey(.send)\n"
            "        }\n"
            '        // "@writer " typed out in full becomes the pill it names.',
        ),
    ]
    return patch_atomic(root, "App/Views/Composer/PillTextView.swift", patches, "keyboard send")


def apply_chat_list_style(root):
    """Apply Fusion C style (3-pill bar + Today/Yesterday/Earlier + independent light cards) to compact iPhone Chats list only."""
    source = root / "Customizations/Components/HermesNextChatListStyle.swift"
    destination = root / "App/HermesNext/HermesNextChatListStyle.swift"
    if not source.is_file() or destination.exists():
        warning("chat list style component unavailable; keeping upstream")
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    patches = [
        (
            "            .listStyle(.plain)\n"
            "            .scrollContentBackground(isCompact ? .automatic : .hidden)\n"
            "            .environment(\\.defaultMinListRowHeight, 10)\n"
            "            .environment(\\.sidebarShowsSelection, !isCompact)",
            "            .listStyle(.plain)\n"
            "            .modifier(HermesNextChatListChrome(isCompact: isCompact, isChatList: botRoster == nil && !isSearching))\n"
            "            .environment(\\.defaultMinListRowHeight, 10)\n"
            "            .environment(\\.sidebarShowsSelection, !isCompact)",
        ),
        (
            "        if !isSearching {\n"
            "            navigationRows\n"
            "            if roster == nil, workspace.showsProjects {\n"
            "                ProjectSidebarSection(workspace: workspace)\n"
            "            }\n",
            "        if !isSearching {\n"
            "            if isCompact, roster == nil, HermesNextPreferences.shared.chatCardStyleEnabled {\n"
            "                HermesNextQuickPillsRow(workspace: workspace)\n"
            "            } else {\n"
            "                navigationRows\n"
            "                if roster == nil, workspace.showsProjects {\n"
            "                    ProjectSidebarSection(workspace: workspace)\n"
            "                }\n"
            "            }\n",
        ),
        (
            "private struct ChatSessionRows: View {\n"
            "    let workspace: BotWorkspace\n"
            "    let actions: SidebarActions\n"
            "\n"
            "    /// The chats listed: a screenful, then more as the person scrolls near the end of them. A Mac\n"
            "    /// list measures every row it lists, so the rest are listed only when a scroll reaches them\n"
            "    /// (`docs/inbox.md` §1).\n"
            "    @State private var limit = ChatListSnapshot.firstFrameRows\n"
            "\n"
            "    var body: some View {\n"
            "        let shown = workspace.inboxSessions\n"
            "        let listed = shown.prefix(limit)\n"
            "        // Each row learns the key of the row under it, so it can drop its hairline above the\n"
            "        // selection while the selection is still read only by the rows (`docs/inbox.md` §2).\n"
            "        // No `.equatable()` wrapper: SwiftUI already compares a row through its `==`, and the\n"
            "        // wrapper hides the row's insets, swipes and selected wash from the list.\n"
            "        ForEach(Array(InboxRowChrome.rowsBelow(listed) { $0.stableID }.enumerated()), id: \\.element.row.stableID) { index, pair in\n"
            "            ListedSessionRow(session: pair.row, below: pair.below, workspace: workspace, actions: actions)\n"
            "                .onAppear {\n"
            "                    let grown = ChatListSnapshot.limit(afterShowing: index, listed: limit, of: shown.count)\n"
            "                    if grown != limit { limit = grown }\n"
            "                }\n"
            "        }",
            "private struct ChatSessionRows: View {\n"
            "    let workspace: BotWorkspace\n"
            "    let actions: SidebarActions\n"
            "\n"
            "    /// The chats listed: a screenful, then more as the person scrolls near the end of them. A Mac\n"
            "    /// list measures every row it lists, so the rest are listed only when a scroll reaches them\n"
            "    /// (`docs/inbox.md` §1).\n"
            "    @State private var limit = ChatListSnapshot.firstFrameRows\n"
            "    @Environment(\\.hermesNextChatCardStyle) private var isCardStyle\n"
            "\n"
            "    var body: some View {\n"
            "        let shown = workspace.inboxSessions\n"
            "        let listed = shown.prefix(limit)\n"
            "        if isCardStyle {\n"
            "            let indexByID = Dictionary(listed.enumerated().map { ($1.stableID, $0) }, uniquingKeysWith: { first, _ in first })\n"
            "            ForEach(HermesNextChatBucket.group(listed, workspace: workspace)) { bucket in\n"
            "                SidebarSectionTitle(title: bucket.title)\n"
            "                ForEach(bucket.sessions, id: \\.stableID) { session in\n"
            "                    ListedSessionRow(session: session, below: nil, workspace: workspace, actions: actions)\n"
            "                        .onAppear {\n"
            "                            if let index = indexByID[session.stableID] {\n"
            "                                let grown = ChatListSnapshot.limit(afterShowing: index, listed: limit, of: shown.count)\n"
            "                                if grown != limit { limit = grown }\n"
            "                            }\n"
            "                        }\n"
            "                }\n"
            "            }\n"
            "        } else {\n"
            "            ForEach(Array(InboxRowChrome.rowsBelow(listed) { $0.stableID }.enumerated()), id: \\.element.row.stableID) { index, pair in\n"
            "                ListedSessionRow(session: pair.row, below: pair.below, workspace: workspace, actions: actions)\n"
            "                    .onAppear {\n"
            "                        let grown = ChatListSnapshot.limit(afterShowing: index, listed: limit, of: shown.count)\n"
            "                        if grown != limit { limit = grown }\n"
            "                    }\n"
            "            }\n"
            "        }",
        ),
        (
            "private struct SessionRow: View {\n"
            "    let session: HermesSession\n"
            "    /// The key of the chat under this one; nil for the last row.\n"
            "    let below: String?\n"
            "    let workspace: BotWorkspace\n"
            "\n"
            "    @Environment(\\.sidebarShowsSelection) private var showsSelection\n"
            "\n"
            "    var body: some View {\n"
            "        let item = SidebarItem.session(session.stableID)\n"
            "        let isSelected = workspace.selected.isSelected(item)\n"
            "        let separates = InboxRowChrome.showsSeparator(\n"
            "            isLit: isSelected && showsSelection,\n"
            "            rowBelowIsLit: showsSelection && below.map { workspace.selected.isSelected(.session($0)) } == true,\n"
            "            isLast: below == nil\n"
            "        )\n"
            "        Group {\n"
            "            if workspace.inboxFilter == .needsYou {\n"
            "                // Under Needs You a row opens what Hermes is asking (`docs/inbox.md` §5a).\n"
            "                InboxRequestRow(key: session.stableID, conversation: workspace.loadedConversation(forKey: session.stableID),\n"
            "                                workspace: workspace, asker: String(localized: \"Hermes\"), isSelected: isSelected,\n"
            "                                height: InboxMetrics.rowHeight, openChat: { workspace.pick(item) }) {\n"
            "                    ChatInboxRow(session: session, workspace: workspace)\n"
            "                }\n"
            "            } else {\n"
            "                SidebarRow(isSelected: isSelected, height: InboxMetrics.rowHeight) {\n"
            "                    workspace.pick(item)\n"
            "                } label: {\n"
            "                    ChatInboxRow(session: session, workspace: workspace)\n"
            "                }\n"
            "            }\n"
            "        }\n"
            "        // On the row's content, which the list insets to the text on both sides (`chatRow.rule`).\n"
            "        .overlay(alignment: .bottom) {\n"
            "            if separates { RowSeparator() }\n"
            "        }",
            "private struct SessionRow: View {\n"
            "    let session: HermesSession\n"
            "    /// The key of the chat under this one; nil for the last row.\n"
            "    let below: String?\n"
            "    let workspace: BotWorkspace\n"
            "\n"
            "    @Environment(\\.sidebarShowsSelection) private var showsSelection\n"
            "    @Environment(\\.hermesNextChatCardStyle) private var isCardStyle\n"
            "\n"
            "    var body: some View {\n"
            "        let item = SidebarItem.session(session.stableID)\n"
            "        let isSelected = workspace.selected.isSelected(item)\n"
            "        let separates = InboxRowChrome.showsSeparator(\n"
            "            isLit: isSelected && showsSelection,\n"
            "            rowBelowIsLit: showsSelection && below.map { workspace.selected.isSelected(.session($0)) } == true,\n"
            "            isLast: below == nil\n"
            "        )\n"
            "        Group {\n"
            "            if workspace.inboxFilter == .needsYou {\n"
            "                InboxRequestRow(key: session.stableID, conversation: workspace.loadedConversation(forKey: session.stableID),\n"
            "                                workspace: workspace, asker: String(localized: \"Hermes\"), isSelected: isSelected,\n"
            "                                height: InboxMetrics.rowHeight, openChat: { workspace.pick(item) }) {\n"
            "                    ChatInboxRow(session: session, workspace: workspace)\n"
            "                }\n"
            "                .overlay(alignment: .bottom) {\n"
            "                    if separates { RowSeparator() }\n"
            "                }\n"
            "            } else if isCardStyle {\n"
            "                let isLive = workspace.activity.line(for: session.stableID)?.isLive == true\n"
            "                Button {\n"
            "                    workspace.pick(item)\n"
            "                } label: {\n"
            "                    ChatInboxRow(session: session, workspace: workspace)\n"
            "                        .padding(.horizontal, 14)\n"
            "                        .padding(.vertical, 10)\n"
            "                        .frame(maxWidth: .infinity, minHeight: InboxMetrics.rowHeight, alignment: .leading)\n"
            "                        .background(\n"
            "                            RoundedRectangle(cornerRadius: 14, style: .continuous)\n"
            "                                .fill(isLive ? Theme.link.opacity(0.06) : Theme.groupedCell)\n"
            "                        )\n"
            "                        .overlay(\n"
            "                            RoundedRectangle(cornerRadius: 14, style: .continuous)\n"
            "                                .strokeBorder(isLive ? Theme.link.opacity(0.28) : Theme.hairline, lineWidth: isLive ? 1 : 0.5)\n"
            "                        )\n"
            "                        .contentShape(RoundedRectangle(cornerRadius: 14, style: .continuous))\n"
            "                }\n"
            "                .buttonStyle(.plain)\n"
            "                .foregroundStyle(Theme.primaryText)\n"
            "                .listRowInsets(EdgeInsets(top: 3.5, leading: 14, bottom: 3.5, trailing: 14))\n"
            "                .listRowSeparator(.hidden)\n"
            "                .listRowBackground(Color.clear)\n"
            "            } else {\n"
            "                SidebarRow(isSelected: isSelected, height: InboxMetrics.rowHeight) {\n"
            "                    workspace.pick(item)\n"
            "                } label: {\n"
            "                    ChatInboxRow(session: session, workspace: workspace)\n"
            "                }\n"
            "                .overlay(alignment: .bottom) {\n"
            "                    if separates { RowSeparator() }\n"
            "                }\n"
            "            }\n"
            "        }",
        ),
    ]
    ok = patch_atomic(root, "App/Views/Sidebar/SidebarView.swift", patches, "chat list style")
    if not ok and destination.exists():
        destination.unlink()
    return ok


def apply_gateway_order(root):
    """Enable drag-to-reorder gateways in Settings and sync order to top-left Gateway menu."""
    source = root / "Customizations/Components/HermesNextGatewayOrder.swift"
    destination = root / "App/HermesNext/HermesNextGatewayOrder.swift"
    if not source.is_file() or destination.exists():
        warning("gateway order component unavailable; keeping upstream")
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)

    settings_patches = [
        (
            "    @Environment(\\.dismiss) private var dismiss\n"
            "    @State private var editing: BotConfiguration?\n"
            "    @State private var isAddingBot = false",
            "    @Environment(\\.dismiss) private var dismiss\n"
            "    @State private var editing: BotConfiguration?\n"
            "    @State private var isAddingBot = false\n"
            "    #if os(iOS)\n"
            "    @State private var gatewayEditMode: EditMode = .inactive\n"
            "    #endif",
        ),
        (
            "            .formStyle(.grouped)\n"
            "            .onAppear {",
            "            .formStyle(.grouped)\n"
            "            #if os(iOS)\n"
            "            .environment(\\.editMode, $gatewayEditMode)\n"
            "            #endif\n"
            "            .onAppear {",
        ),
        (
            "private struct GatewaysSection: View {\n"
            "    @Environment(AppModel.self) private var app\n"
            "    @Environment(WindowRouter.self) private var router: WindowRouter?\n"
            "    @Binding var editing: BotConfiguration?\n"
            "    @Binding var isAddingBot: Bool\n"
            "    var inSidebar = false\n"
            "\n"
            "    var body: some View {\n"
            "        Section {\n"
            "            ForEach(app.bots) { bot in\n"
            "                Button {\n"
            "                    open(.editGateway(bot)) { editing = bot }\n"
            "                } label: {\n"
            "                    GatewayRow(bot: bot, workspace: app.workspaces[bot.id], inSidebar: inSidebar)\n"
            "                }\n"
            "                .buttonStyle(.plain)\n"
            "            }\n"
            '            Button("Add Gateway…", systemImage: "plus") {\n'
            "                open(.addGateway) { isAddingBot = true }\n"
            "            }\n"
            "        } header: {\n"
            '            Text("Hermes Gateways")\n'
            "        }",
            "private struct GatewaysSection: View {\n"
            "    @Environment(AppModel.self) private var app\n"
            "    @Environment(WindowRouter.self) private var router: WindowRouter?\n"
            "    @Binding var editing: BotConfiguration?\n"
            "    @Binding var isAddingBot: Bool\n"
            "    var inSidebar = false\n"
            "    #if os(iOS)\n"
            "    @Environment(\\.editMode) private var editMode\n"
            "    #endif\n"
            "\n"
            "    var body: some View {\n"
            "        let orderedBots = HermesNextGatewayOrder.shared.ordered(app.bots)\n"
            "        Section {\n"
            "            ForEach(orderedBots) { bot in\n"
            "                Button {\n"
            "                    open(.editGateway(bot)) { editing = bot }\n"
            "                } label: {\n"
            "                    GatewayRow(bot: bot, workspace: app.workspaces[bot.id], inSidebar: inSidebar)\n"
            "                }\n"
            "                .buttonStyle(.plain)\n"
            "                .deleteDisabled(true)\n"
            "            }\n"
            "            .onMove { source, destination in\n"
            "                HermesNextGatewayOrder.shared.move(in: app.bots, from: source, to: destination)\n"
            "            }\n"
            '            Button("Add Gateway…", systemImage: "plus") {\n'
            "                open(.addGateway) { isAddingBot = true }\n"
            "            }\n"
            "            .deleteDisabled(true)\n"
            "        } header: {\n"
            "            HStack {\n"
            '                Text("Hermes Gateways")\n'
            "                #if os(iOS)\n"
            "                if !inSidebar, app.bots.count > 1, HermesNextGatewayOrder.shared.isEnabled {\n"
            "                    Spacer()\n"
            '                    Button(editMode?.wrappedValue.isEditing == true ? String(localized: "Done") : String(localized: "Reorder")) {\n'
            "                        withAnimation {\n"
            "                            editMode?.wrappedValue = editMode?.wrappedValue.isEditing == true ? .inactive : .active\n"
            "                        }\n"
            "                    }\n"
            "                    .font(.footnote.weight(.medium))\n"
            "                    .textCase(nil)\n"
            "                }\n"
            "                #endif\n"
            "            }\n"
            "        }",
        ),
    ]

    sidebar_patches = [
        (
            '        Section("Hermes Gateways") {\n'
            "            ForEach(app.bots) { bot in",
            '        Section("Hermes Gateways") {\n'
            "            ForEach(HermesNextGatewayOrder.shared.ordered(app.bots)) { bot in",
        ),
    ]

    # Check both files atomically before modifying either.
    settings_target = root / "App/Views/Settings/SettingsView.swift"
    sidebar_target = root / "App/Views/Sidebar/SidebarView.swift"
    if not settings_target.is_file() or not sidebar_target.is_file():
        warning("gateway order: source missing; keeping upstream")
        destination.unlink()
        return False
    s_text = settings_target.read_text()
    sb_text = sidebar_target.read_text()
    if any(s_text.count(e) != 1 for e, _ in settings_patches) or any(sb_text.count(e) != 1 for e, _ in sidebar_patches):
        warning("gateway order: anchor changed; keeping upstream")
        destination.unlink()
        return False
    for e, r in settings_patches:
        s_text = s_text.replace(e, r, 1)
    for e, r in sidebar_patches:
        sb_text = sb_text.replace(e, r, 1)
    settings_target.write_text(s_text)
    sidebar_target.write_text(sb_text)
    return True


def apply_usage_millions(root):
    """Format token counts >= 1,000,000 with M suffix in UsageFooter."""
    expected = (
        "    static func compact(_ value: Int) -> String {\n"
        '        value >= 1000 ? (Double(value) / 1000).formatted(.number.precision(.fractionLength(1))) + "K" : "\\(value)"\n'
        "    }"
    )
    replacement = (
        "    static func compact(_ value: Int) -> String {\n"
        "        if value >= 1_000_000 {\n"
        '            return (Double(value) / 1_000_000).formatted(.number.precision(.fractionLength(1))) + "M"\n'
        "        }\n"
        '        return value >= 1000 ? (Double(value) / 1000).formatted(.number.precision(.fractionLength(1))) + "K" : "\\(value)"\n'
        "    }"
    )
    return patch(root, "App/Views/Chat/TurnExtras.swift", expected, replacement, "usage millions")


def apply_chinese_voice_end_call(root):
    """Extend EndCallIntent.isEndingCall to recognize conservative Simplified Chinese hang-up and farewell phrases."""
    expected = (
        "        // A question is never a closing, however it ends.\n"
        "        guard !words.contains(\"?\"), !words.contains(\"¿\") else { return false }\n"
        "        let said = SpokenAnswers.normalized(words).split(separator: \" \").map(String.init)\n"
        "        guard !said.isEmpty, said.count <= longest else { return false }\n"
        "        let named = Set(names.flatMap { SpokenAnswers.normalized($0).split(separator: \" \").map(String.init) })\n"
        "        var kinds: Set<Kind> = []\n"
        "        var index = 0\n"
        "        while index < said.count {\n"
        "            if let (kind, length) = phrase(in: said, at: index) {\n"
        "                kinds.insert(kind)\n"
        "                index += length\n"
        "            } else if fillers.contains(said[index]) || named.contains(said[index]) {\n"
        "                index += 1\n"
        "            } else {\n"
        "                return false\n"
        "            }\n"
        "        }\n"
        "        if kinds.contains(.hangUp) || kinds.contains(.farewell) { return true }\n"
        "        return kinds.contains(.done) && (kinds.contains(.thanks) || kinds.contains(.forNow))\n"
        "    }"
    )
    replacement = (
        "        // A question is never a closing, however it ends.\n"
        "        guard !words.contains(\"?\"), !words.contains(\"¿\"), !words.contains(\"？\") else { return false }\n"
        "        let said = SpokenAnswers.normalized(words).split(separator: \" \").map(String.init)\n"
        "        guard !said.isEmpty, said.count <= longest else { return false }\n"
        "        let named = Set(names.flatMap { SpokenAnswers.normalized($0).split(separator: \" \").map(String.init) })\n"
        "        var kinds: Set<Kind> = []\n"
        "        var index = 0\n"
        "        var englishMatched = true\n"
        "        while index < said.count {\n"
        "            if let (kind, length) = phrase(in: said, at: index) {\n"
        "                kinds.insert(kind)\n"
        "                index += length\n"
        "            } else if fillers.contains(said[index]) || named.contains(said[index]) {\n"
        "                index += 1\n"
        "            } else {\n"
        "                englishMatched = false\n"
        "                break\n"
        "            }\n"
        "        }\n"
        "        if englishMatched {\n"
        "            if kinds.contains(.hangUp) || kinds.contains(.farewell) { return true }\n"
        "            if kinds.contains(.done) && (kinds.contains(.thanks) || kinds.contains(.forNow)) { return true }\n"
        "        }\n"
        "        return isChineseEndingCall(words, names: names)\n"
        "    }\n\n"
        "    private static func isChineseEndingCall(_ words: String, names: [String]) -> Bool {\n"
        "        let hasCJK = words.unicodeScalars.contains { scalar in\n"
        "            (0x4E00...0x9FFF).contains(scalar.value) || (0x3400...0x4DBF).contains(scalar.value)\n"
        "        }\n"
        "        guard hasCJK else { return false }\n"
        "        let compact = SpokenAnswers.normalized(words).replacingOccurrences(of: \" \", with: \"\")\n"
        "        guard !compact.isEmpty, compact.count <= 16 else { return false }\n"
        "        let compactNames = names\n"
        "            .map { SpokenAnswers.normalized($0).replacingOccurrences(of: \" \", with: \"\") }\n"
        "            .filter { !$0.isEmpty }\n"
        "            .sorted { $0.count > $1.count }\n"
        "        var kinds: Set<Kind> = []\n"
        "        var cursor = compact.startIndex\n"
        "        while cursor < compact.endIndex {\n"
        "            let rest = compact[cursor...]\n"
        "            if let (token, kind) = zhPhrases.first(where: { rest.hasPrefix($0.0) }) {\n"
        "                kinds.insert(kind)\n"
        "                cursor = compact.index(cursor, offsetBy: token.count)\n"
        "            } else if let filler = zhFillers.first(where: { rest.hasPrefix($0) }) {\n"
        "                cursor = compact.index(cursor, offsetBy: filler.count)\n"
        "            } else if let name = compactNames.first(where: { rest.hasPrefix($0) }) {\n"
        "                cursor = compact.index(cursor, offsetBy: name.count)\n"
        "            } else {\n"
        "                return false\n"
        "            }\n"
        "        }\n"
        "        if kinds.contains(.hangUp) || kinds.contains(.farewell) { return true }\n"
        "        return kinds.contains(.done) && (kinds.contains(.thanks) || kinds.contains(.forNow))\n"
        "    }\n\n"
        "    private static let zhPhrases: [(String, Kind)] = {\n"
        "        let hangUp = [\n"
        "            \"挂断通话\", \"挂断电话\", \"结束通话\", \"结束语音\", \"挂掉电话\", \"挂掉通话\", \"挂电话\", \"挂断\", \"挂掉\",\n"
        "        ]\n"
        "        let farewell = [\n"
        "            \"先这样拜拜\", \"先这样再见\", \"一会儿见\", \"明天见\", \"回头见\", \"下次见\", \"再见\", \"拜拜\", \"晚安\",\n"
        "        ]\n"
        "        let done = [\n"
        "            \"今天就到这里\", \"今天就到这\", \"没有其他事\", \"没有别的事\", \"先到这里\", \"先到这\", \"先这样\", \"没别的了\", \"就这么多\", \"就这些\", \"没事了\",\n"
        "        ]\n"
        "        let thanks = [\"非常感谢\", \"谢谢你\", \"多谢\", \"谢谢\", \"感谢\"]\n"
        "        let forNow = [\"今天就\", \"今天\"]\n"
        "        let all = hangUp.map { ($0, Kind.hangUp) } + farewell.map { ($0, Kind.farewell) } + done.map { ($0, Kind.done) }\n"
        "            + thanks.map { ($0, Kind.thanks) } + forNow.map { ($0, Kind.forNow) }\n"
        "        return all.sorted { $0.0.count > $1.0.count }\n"
        "    }()\n\n"
        "    private static let zhFillers: [String] = [\n"
        "        \"hermes\", \"那就这样\", \"麻烦\", \"帮我\", \"一下\", \"现在\", \"咱们\", \"我们\", \"好的\", \"好吧\", \"好了\", \"行吧\", \"可以\", \"那就\",\n"
        "        \"好\", \"嗯\", \"行\", \"那\", \"吧\", \"啦\", \"呀\", \"啊\", \"哦\", \"哈\", \"了\", \"的\", \"请\", \"你\",\n"
        "    ]"
    )
    return patch(root, "Packages/HermesKit/Sources/HermesKit/Voice/EndCallIntent.swift", expected, replacement, "chinese voice end-call")
