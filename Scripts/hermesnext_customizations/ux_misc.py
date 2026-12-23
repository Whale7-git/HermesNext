"""Miscellaneous HermesNext UX overlays (Apps & Tools cancel fix, relative time localization, session.branch compat)."""
from .ux_common import _apply_atomic_patches


def apply_apps_and_tools_cancel_fix(root):
    """Ignore CancellationError in AppsAndToolsModel refresh/load paths so pull-to-refresh or quick dismiss never flashes a false error."""
    target = root / "App/Model/AppsAndToolsModel.swift"
    patches = [
        (
            "            appsError = nil\n"
            "        } catch {\n"
            "            if ConnectorErrorReason(error: error) == .needsNousAuth {",
            "            appsError = nil\n"
            "        } catch is CancellationError {\n"
            "            return\n"
            "        } catch {\n"
            "            if ConnectorErrorReason(error: error) == .needsNousAuth {",
        ),
        (
            "            } else {\n"
            "                appsBlock = .signIn\n"
            "            }\n"
            "        } catch {\n"
            "            appsBlock = .signIn\n"
            "            appsError = .appsUnread(error, gateway: gatewayName)\n"
            "        }",
            "            } else {\n"
            "                appsBlock = .signIn\n"
            "            }\n"
            "        } catch is CancellationError {\n"
            "            return\n"
            "        } catch {\n"
            "            appsBlock = .signIn\n"
            "            appsError = .appsUnread(error, gateway: gatewayName)\n"
            "        }",
        ),
        (
            "                presetsError = nil\n"
            "            } catch {\n"
            '                presetsError = .pluginList(error, what: String(localized: "the suggested MCP servers"), gateway: gatewayName, stale: !presets.isEmpty)\n'
            "            }\n"
            "        } catch {\n"
            '            serversError = .pluginList(error, what: String(localized: "MCP servers"), gateway: gatewayName, stale: !gatewayServers.isEmpty)\n'
            "        }",
            "                presetsError = nil\n"
            "            } catch is CancellationError {\n"
            "                return\n"
            "            } catch {\n"
            '                presetsError = .pluginList(error, what: String(localized: "the suggested MCP servers"), gateway: gatewayName, stale: !presets.isEmpty)\n'
            "            }\n"
            "        } catch is CancellationError {\n"
            "            return\n"
            "        } catch {\n"
            '            serversError = .pluginList(error, what: String(localized: "MCP servers"), gateway: gatewayName, stale: !gatewayServers.isEmpty)\n'
            "        }",
        ),
        (
            "                catalogPlugins = try await client.catalogPlugins()\n"
            "            } catch {\n"
            '                pluginsDetailsError = .pluginList(error, what: String(localized: "the plugin catalog"), gateway: gatewayName, stale: true)\n'
            "            }",
            "                catalogPlugins = try await client.catalogPlugins()\n"
            "            } catch is CancellationError {\n"
            "                return\n"
            "            } catch {\n"
            '                pluginsDetailsError = .pluginList(error, what: String(localized: "the plugin catalog"), gateway: gatewayName, stale: true)\n'
            "            }",
        ),
        (
            "                skills = try await client.skillNames()\n"
            "            } catch {\n"
            "                // Each plugin keeps the tools and skills it listed last.",
            "                skills = try await client.skillNames()\n"
            "            } catch is CancellationError {\n"
            "                return\n"
            "            } catch {\n"
            "                // Each plugin keeps the tools and skills it listed last.",
        ),
        (
            "            pluginAdds = adds\n"
            "        } catch {\n"
            '            pluginsError = .pluginList(error, what: String(localized: "plugins"), gateway: gatewayName, stale: !gatewayPlugins.isEmpty)\n'
            "        }",
            "            pluginAdds = adds\n"
            "        } catch is CancellationError {\n"
            "            return\n"
            "        } catch {\n"
            '            pluginsError = .pluginList(error, what: String(localized: "plugins"), gateway: gatewayName, stale: !gatewayPlugins.isEmpty)\n'
            "        }",
        ),
        (
            "            gatewayToolsets = try await client.toolsets()\n"
            "            toolsetsError = nil\n"
            "        } catch {\n"
            '            toolsetsError = .pluginList(error, what: String(localized: "toolsets"), gateway: gatewayName, stale: !gatewayToolsets.isEmpty)\n'
            "        }",
            "            gatewayToolsets = try await client.toolsets()\n"
            "            toolsetsError = nil\n"
            "        } catch is CancellationError {\n"
            "            return\n"
            "        } catch {\n"
            '            toolsetsError = .pluginList(error, what: String(localized: "toolsets"), gateway: gatewayName, stale: !gatewayToolsets.isEmpty)\n'
            "        }",
        ),
    ]
    return _apply_atomic_patches([(target, patches)], "apps and tools cancel fix")


def apply_relative_time_localization(root):
    """Localize shortRelative minute/hour suffixes so zh-Hans lists do not mix Chinese and English."""
    target = root / "App/Support/Formatting.swift"
    patches = [
        (
            '        if interval < 3600 { return "\\(Int(interval / 60))m" }\n'
            '        if Calendar.current.isDateInToday(date) { return "\\(Int(interval / 3600))h" }',
            '        if interval < 3600 { return String(localized: "\\(Int(interval / 60))m") }\n'
            '        if Calendar.current.isDateInToday(date) { return String(localized: "\\(Int(interval / 3600))h") }',
        ),
    ]
    return _apply_atomic_patches([(target, patches)], "relative time localization")


def apply_session_branch_omit_messages_fix(root):
    """#109: drop unsupported omit_messages from legacy session.branch fallback on non-session_authority backends."""
    target = root / "App/Model/ConversationModel.swift"
    expected = (
        '                    let result = try await roster.request("session.branch", [\n'
        '                        "session_id": .string(runtime),\n'
        '                        "count": .number(Double(count)),\n'
        '                        "idempotency_key": .string(UUID().uuidString),\n'
        '                        "omit_messages": .bool(true),\n'
        '                    ])'
    )
    replacement = (
        '                    let result = try await roster.request("session.branch", [\n'
        '                        "session_id": .string(runtime),\n'
        '                        "count": .number(Double(count)),\n'
        '                        "idempotency_key": .string(UUID().uuidString),\n'
        '                    ])'
    )
    if target.is_file():
        current = target.read_text()
        if current.count(replacement) == 1 and expected not in current:
            return True
    return _apply_atomic_patches([(target, [(expected, replacement)])], "session branch omit_messages fix")


def apply_bot_chat_title_uitest_fix(root):
    """#142: adapt ToolbarButtonsUITests.testTheBotsTitleOpensItsSettings to BotChatTitle Menu (graceful no-op if upstream fixes it)."""
    target = root / "UITests/ToolbarButtonsUITests.swift"
    if not target.is_file():
        return True
    text = target.read_text(encoding="utf-8")
    if 'buttons["Edit Bot…"]' in text:
        return True
    old = (
        '        title.tap()\n'
        '        XCTAssertTrue(app.navigationBars["Edit Bot"].waitForExistence(timeout: 5), "the title didn\'t open Edit Bot")'
    )
    new = (
        '        title.tap()\n'
        '        let editBot = app.buttons["Edit Bot…"].firstMatch\n'
        '        if editBot.waitForExistence(timeout: 3) {\n'
        '            editBot.tap()\n'
        '        }\n'
        '        XCTAssertTrue(app.navigationBars["Edit Bot"].waitForExistence(timeout: 5), "the title didn\'t open Edit Bot")'
    )
    if text.count(old) != 1:
        # Upstream already refactored this test; treat as gracefully resolved.
        return True
    return _apply_atomic_patches([(target, [(old, new)])], "bot chat title uitest fix")


def apply_persist_inbox_show(root):
    """#183: persist the selected Chats origin filter (InboxShow) across app launches in Release."""
    workspace_path = root / "App/Model/BotWorkspace.swift"
    if workspace_path.is_file():
        workspace_text = workspace_path.read_text(encoding="utf-8")
        if "InboxFilterPreferences.save(show: inboxShow, gatewayID: id)" in workspace_text:
            # Upstream bf8e850 natively persists InboxShow/InboxFilter per gateway.
            return True
    inbox_old = """    /// Each launch starts with this app's chats. `-HERMES_INBOX_SHOW all|otherPlatforms|scheduled`
    /// starts with another choice, for screenshots.
    static var atLaunch: InboxShow {
        #if DEBUG
        UserDefaults.standard.string(forKey: "HERMES_INBOX_SHOW").flatMap(InboxShow.init(rawValue:)) ?? .thisApp
        #else
        .thisApp
        #endif
    }"""
    inbox_new = """    static let savedKey = "hermesnext.inbox.show"

    static func restored(from defaults: UserDefaults = .standard) -> InboxShow {
        defaults.string(forKey: savedKey).flatMap(InboxShow.init(rawValue:)) ?? .thisApp
    }

    /// Restores the last selected Chats filter across launches; in DEBUG, `-HERMES_INBOX_SHOW` overrides it for screenshots.
    static var atLaunch: InboxShow {
        #if DEBUG
        if let override = UserDefaults.standard.string(forKey: "HERMES_INBOX_SHOW").flatMap(InboxShow.init(rawValue:)) {
            return override
        }
        #endif
        return restored()
    }"""
    workspace_old = """    var inboxShow = InboxShow.atLaunch"""
    workspace_new = """    var inboxShow = InboxShow.atLaunch {
        didSet {
            UserDefaults.standard.set(inboxShow.rawValue, forKey: InboxShow.savedKey)
        }
    }"""
    return _apply_atomic_patches(
        [
            (root / "App/Model/InboxList.swift", [(inbox_old, inbox_new)]),
            (root / "App/Model/BotWorkspace.swift", [(workspace_old, workspace_new)]),
        ],
        "persist inbox show",
    )


def apply_code_block_wrap_toggle(root):
    """#182: add a per-block Wrap / Unwrap toggle to CodeBlockView while keeping >400-char safety wrap and full Copy."""
    state_old = """    @State private var copied = false"""
    state_new = """    @State private var copied = false
    @State private var wrapLines = false"""
    header_old = """                Spacer()
                Button {
                    Pasteboard.copy(code)"""
    header_new = """                Spacer()
                let forcedWrap = CodeBlockLayout.wraps(CodeBlockLayout.shown(code).text)
                if !forcedWrap {
                    Button {
                        withAnimation(Theme.snappy) { wrapLines.toggle() }
                    } label: {
                        Label(
                            wrapLines ? String(localized: "Unwrap") : String(localized: "Wrap"),
                            systemImage: wrapLines ? "arrow.right.to.line" : "arrow.turn.down.left"
                        )
                        .font(Theme.Typography.caption.weight(.medium))
                    }
                    .buttonStyle(.plain)
                    .foregroundStyle(wrapLines ? Theme.primaryText : Theme.secondaryText)
                    .accessibilityLabel(wrapLines ? Text("Scroll sideways") : Text("Wrap lines"))
                    .padding(.trailing, 10)
                }
                Button {
                    Pasteboard.copy(code)"""
    branch_old = """            if CodeBlockLayout.wraps(shown.text) {"""
    branch_new = """            if CodeBlockLayout.wraps(shown.text) || wrapLines {"""
    return _apply_atomic_patches(
        [
            (
                root / "App/Views/Markdown/CodeBlockView.swift",
                [(state_old, state_new), (header_old, header_new), (branch_old, branch_new)],
            )
        ],
        "code block wrap toggle",
    )
