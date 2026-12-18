"""Bot Keychain re-login and hermesnext:// URL scheme overlays."""
import plistlib
import shutil

from .common import warning


def apply_bot_reconnect_refresh(root):
    """Harden Bot Mode sign-in: clear stale credentials on mode/URL change or refusal, store password in Keychain for 1-shot auto-relogin, and show explicit inline errors in Edit Gateway."""
    store_source = root / "Customizations/Components/HermesNextBotPasswordStore.swift"
    store_dest = root / "App/HermesNext/HermesNextBotPasswordStore.swift"
    app_model_target = root / "App/Model/AppModel.swift"
    roster_target = root / "App/Model/BotRoster.swift"
    editor_target = root / "App/Views/Onboarding/BotEditorView.swift"
    if not store_source.is_file() or store_dest.exists():
        warning("bot reconnect refresh: password store component unavailable; keeping upstream")
        return False
    if not app_model_target.is_file() or not roster_target.is_file() or not editor_target.is_file():
        warning("bot reconnect refresh: source missing; keeping upstream")
        return False

    app_model_patches = [
        (
            "        let backendMoved = bot.backend == nil || bot.backend?.url != bots[index].backend?.url",
            "        let backendMoved = bot.backend == nil || bot.backend?.url != bots[index].backend?.url || bot.backend?.signIn != bots[index].backend?.signIn || bot.backend?.username != bots[index].backend?.username",
        ),
        (
            "            if let backendCredential {\n"
            "                try store.setBackendCredential(backendCredential, for: bot.id)\n"
            "            } else if backendMoved {\n"
            "                try? store.setBackendCredential(nil, for: bot.id)\n"
            "            }",
            "            if let backendCredential {\n"
            "                try store.setBackendCredential(backendCredential, for: bot.id)\n"
            "            } else if backendMoved {\n"
            "                try? store.setBackendCredential(nil, for: bot.id)\n"
            "            }\n"
            "            if bot.backend?.signIn != .password || backendMoved {\n"
            "                HermesNextBotPasswordStore.remove(for: bot.id)\n"
            "            }",
        ),
        (
            "    func removeBot(_ botID: UUID) throws {\n"
            "        var updated = bots\n"
            "        let certificate = bots.first { $0.id == botID }?.access?.clientCertificate?.fingerprint\n"
            "        updated.removeAll { $0.id == botID }\n"
            "        try store.save(updated)\n"
            "        try? store.removeAPIKey(for: botID)\n"
            "        try? store.setBackendCredential(nil, for: botID)",
            "    func clearBackendCredential(for botID: UUID) {\n"
            "        try? store.setBackendCredential(nil, for: botID)\n"
            "        HermesNextBotPasswordStore.remove(for: botID)\n"
            "    }\n\n"
            "    func removeBot(_ botID: UUID) throws {\n"
            "        var updated = bots\n"
            "        let certificate = bots.first { $0.id == botID }?.access?.clientCertificate?.fingerprint\n"
            "        updated.removeAll { $0.id == botID }\n"
            "        try store.save(updated)\n"
            "        try? store.removeAPIKey(for: botID)\n"
            "        try? store.setBackendCredential(nil, for: botID)\n"
            "        HermesNextBotPasswordStore.remove(for: botID)",
        ),
    ]

    roster_patches = [
        (
            "                guard link.signIn == .automatic else {\n"
            "                    state = .signInRequired(Problem.botSignInMissing(in: problemContext))\n"
            "                    return\n"
            "                }\n"
            "                _ = try await client.discoverSessionToken()",
            "                if link.signIn == .automatic {\n"
            "                    _ = try await client.discoverSessionToken()\n"
            "                } else if link.signIn == .password, let username = link.username,\n"
            "                          let password = HermesNextBotPasswordStore.load(for: botID, url: link.url, username: username) {\n"
            "                    try await client.signIn(username: username, password: password)\n"
            "                    await client.allowRequests()\n"
            "                } else {\n"
            "                    state = .signInRequired(Problem.botSignInMissing(in: problemContext))\n"
            "                    return\n"
            "                }",
        ),
        (
            "            let socket: GatewaySocket\n"
            "            do {\n"
            "                socket = try await client.connectGatewaySocket()\n"
            "                endStartingWatch()\n"
            "            } catch {\n"
            "                endStartingWatch()\n"
            "                throw error\n"
            "            }",
            "            let socket: GatewaySocket\n"
            "            do {\n"
            "                socket = try await client.connectGatewaySocket()\n"
            "                endStartingWatch()\n"
            "            } catch {\n"
            "                if link.signIn == .password, Self.mayNeedPassword(error),\n"
            "                   let username = link.username,\n"
            "                   let password = HermesNextBotPasswordStore.load(for: botID, url: link.url, username: username) {\n"
            "                    do {\n"
            "                        try await client.signIn(username: username, password: password)\n"
            "                        await client.allowRequests()\n"
            "                        socket = try await client.connectGatewaySocket()\n"
            "                        endStartingWatch()\n"
            "                    } catch {\n"
            "                        endStartingWatch()\n"
            "                        throw error\n"
            "                    }\n"
            "                } else {\n"
            "                    endStartingWatch()\n"
            "                    throw error\n"
            "                }\n"
            "            }",
        ),
        (
            "    func reconnectNow() async {\n"
            "        let refused = await client.isRefused\n"
            "        if stop != nil || refused {\n"
            "            stop = nil\n"
            "            await client.allowRequests()\n"
            "        }\n"
            "        disconnect()\n"
            "        reconnectAttempts = 0\n"
            "        startConnect()\n"
            "        await connectTask?.value\n"
            "    }",
            "    func reconnectNow() async {\n"
            "        let refused = await client.isRefused\n"
            "        if stop != nil || refused {\n"
            "            stop = nil\n"
            "            await client.allowRequests()\n"
            "        }\n"
            "        let previousClient = client\n"
            "        Task { await previousClient.invalidate() }\n"
            "        let generation = credentialGate.activate(url: link.url)\n"
            "        client = Self.makeClient(botID: botID, link: link, credential: savedCredential(), store: store, gate: credentialGate, generation: generation)\n"
            "        disconnect()\n"
            "        reconnectAttempts = 0\n"
            "        startConnect()\n"
            "        await connectTask?.value\n"
            "    }",
        ),
    ]

    editor_patches = [
        (
            "                var link: BackendLink?\n"
            "                var credential: BackendCredential?\n"
            "                var botModeStop: BotModeStop?\n"
            "                if botMode, let backendURL {",
            "                var link: BackendLink?\n"
            "                var credential: BackendCredential?\n"
            "                var botModeStop: BotModeStop?\n"
            "                var savedPassword: String?\n"
            "                if botMode, let backendURL {",
        ),
        (
            "                    var save = BotModeSave(link: typed, typedToken: backendToken, check: check, signInRefused: false)\n"
            "                    if save.stop == nil, check?.acceptsBotMode != false {\n"
            "                        let existing = keepsBackendCredential ? editingBot.flatMap { app.backendCredential(for: $0) } : nil\n"
            "                        do {\n"
            "                            let probe = try await registry.trying(trial.credentials, at: trial.addresses) {\n"
            "                                try await AppModel.probeBackend(\n"
            "                                    url: backendURL, signIn: signIn, token: backendToken.trimmingCharacters(in: .whitespacesAndNewlines),\n"
            "                                    username: backendUsername, password: backendPassword, existing: existing\n"
            "                                )\n"
            "                            }\n"
            "                            link = typed\n"
            "                            credential = keepsBackendCredential ? nil : probe.credential\n"
            '                            detail += probe.botCount == 1 ? " · 1 Bot" : " · \\(probe.botCount) Bots"\n'
            "                        } catch where Self.refusesSignIn(error) {\n"
            "                            save = BotModeSave(link: typed, typedToken: backendToken, check: check, signInRefused: true)\n"
            "                        } catch {\n"
            "                            // Bot Mode's own row, naming the backend's host (`editor.botMode`): a\n"
            "                            // withheld token gets its token steps, a backend that's down the\n"
            "                            // `hermes serve` line.\n"
            "                            let problem = Problem.of(error, in: context(backendURL, place: .backend))\n"
            "                            phase = .failed(problem.inForm(botMode: true), botMode: true)\n"
            "                            return\n"
            "                        }\n"
            "                    }",
            "                    let save = BotModeSave(link: typed, typedToken: backendToken, check: check, signInRefused: false)\n"
            "                    if save.stop == nil, check?.acceptsBotMode != false {\n"
            "                        let existing = (keepsBackendCredential && signIn != .automatic) ? editingBot.flatMap { app.backendCredential(for: $0) } : nil\n"
            "                        if signIn == .password, backendPassword.isEmpty {\n"
            "                            savedPassword = editingBot.flatMap { HermesNextBotPasswordStore.load(for: $0.id, url: backendURL, username: backendUsername) }\n"
            "                        }\n"
            '                        let initialPassword = (backendPassword.isEmpty && existing == nil) ? (savedPassword ?? "") : backendPassword\n'
            "                        do {\n"
            "                            let probe = try await registry.trying(trial.credentials, at: trial.addresses) {\n"
            "                                try await AppModel.probeBackend(\n"
            "                                    url: backendURL, signIn: signIn, token: backendToken.trimmingCharacters(in: .whitespacesAndNewlines),\n"
            "                                    username: backendUsername, password: initialPassword, existing: existing\n"
            "                                )\n"
            "                            }\n"
            "                            link = typed\n"
            "                            credential = probe.credential\n"
            '                            detail += probe.botCount == 1 ? " · 1 Bot" : " · \\(probe.botCount) Bots"\n'
            "                        } catch where Self.refusesSignIn(error) {\n"
            "                            if signIn == .password, existing != nil, backendPassword.isEmpty, let stored = savedPassword, !stored.isEmpty {\n"
            "                                do {\n"
            "                                    let retryProbe = try await registry.trying(trial.credentials, at: trial.addresses) {\n"
            "                                        try await AppModel.probeBackend(\n"
            '                                            url: backendURL, signIn: signIn, token: "",\n'
            "                                            username: backendUsername, password: stored, existing: nil\n"
            "                                        )\n"
            "                                    }\n"
            "                                    link = typed\n"
            "                                    credential = retryProbe.credential\n"
            '                                    detail += retryProbe.botCount == 1 ? " · 1 Bot" : " · \\(retryProbe.botCount) Bots"\n'
            "                                } catch {\n"
            "                                    if let bot = editingBot { app.clearBackendCredential(for: bot.id) }\n"
            "                                    let problem = Problem.of(error, in: context(backendURL, place: .backend))\n"
            "                                    phase = .failed(problem.inForm(botMode: true), botMode: true)\n"
            "                                    return\n"
            "                                }\n"
            "                            } else {\n"
            "                                if let bot = editingBot { app.clearBackendCredential(for: bot.id) }\n"
            "                                let problem = Problem.of(error, in: context(backendURL, place: .backend))\n"
            "                                phase = .failed(problem.inForm(botMode: true), botMode: true)\n"
            "                                return\n"
            "                            }\n"
            "                        } catch {\n"
            "                            let problem = Problem.of(error, in: context(backendURL, place: .backend))\n"
            "                            phase = .failed(problem.inForm(botMode: true), botMode: true)\n"
            "                            return\n"
            "                        }\n"
            "                    } else if save.stop == .refused {\n"
            "                        if let bot = editingBot { app.clearBackendCredential(for: bot.id) }\n"
            "                        let problem = Problem.of(BackendClient.Failure.signInRequired, in: context(backendURL, place: .backend))\n"
            "                        phase = .failed(problem.inForm(botMode: true), botMode: true)\n"
            "                        return\n"
            "                    }",
        ),
        (
            "                    if let botModeStop, let added { app.workspaces[added.id]?.roster?.stayStopped(botModeStop) }\n"
            "                }\n"
            "                try? await Task.sleep(for: .milliseconds(450))",
            "                    if let botModeStop, let added { app.workspaces[added.id]?.roster?.stayStopped(botModeStop) }\n"
            "                }\n"
            "                if let targetBotID = editingBot?.id ?? added?.id {\n"
            "                    if botMode, let backendURL, signIn == .password {\n"
            '                        let passwordToStore = !backendPassword.isEmpty ? backendPassword : (savedPassword ?? "")\n'
            "                        if !passwordToStore.isEmpty {\n"
            "                            HermesNextBotPasswordStore.save(passwordToStore, for: targetBotID, url: backendURL, username: backendUsername)\n"
            "                        }\n"
            "                    } else {\n"
            "                        HermesNextBotPasswordStore.remove(for: targetBotID)\n"
            "                    }\n"
            "                }\n"
            "                try? await Task.sleep(for: .milliseconds(450))",
        ),
    ]

    a_text = app_model_target.read_text()
    r_text = roster_target.read_text()
    e_text = editor_target.read_text()
    if (
        any(a_text.count(exp) != 1 for exp, _ in app_model_patches)
        or any(r_text.count(exp) != 1 for exp, _ in roster_patches)
        or any(e_text.count(exp) != 1 for exp, _ in editor_patches)
    ):
        warning("bot reconnect refresh: anchor changed; keeping upstream")
        return False

    store_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(store_source, store_dest)
    for exp, rep in app_model_patches:
        a_text = a_text.replace(exp, rep, 1)
    for exp, rep in roster_patches:
        r_text = r_text.replace(exp, rep, 1)
    for exp, rep in editor_patches:
        e_text = e_text.replace(exp, rep, 1)
    app_model_target.write_text(a_text)
    roster_target.write_text(r_text)
    editor_target.write_text(e_text)
    return True


def apply_url_scheme(root):
    """Append hermesnext:// URL scheme alongside upstream hermesapp:// for exclusive deep-link routing (Board, BotWidget, Share)."""
    plist_path = root / "App/Resources/Info.plist"
    pairing_path = root / "Packages/HermesKit/Sources/HermesKit/Storage/PairingLink.swift"
    board_path = root / "App/Model/BoardModel.swift"
    widget_path = root / "Push/Widgets/HermesWidgets.swift"
    share_path = root / "Share/ShareSession.swift"
    if not plist_path.is_file() or not pairing_path.is_file() or not board_path.is_file():
        warning("url scheme: source missing; keeping upstream")
        return False
    expected = '    public static let acceptedSchemes: Set<String> = [scheme, "hermesapp-dev"]'
    replacement = '    public static let acceptedSchemes: Set<String> = [scheme, "hermesapp-dev", "hermesnext"]'
    board_expected = (
        "        #if DEBUG\n"
        '        components.scheme = "hermesapp-dev"\n'
        "        #else\n"
        '        components.scheme = "hermesapp"\n'
        "        #endif"
    )
    board_replacement = (
        "        #if DEBUG\n"
        '        components.scheme = "hermesapp-dev"\n'
        "        #else\n"
        '        components.scheme = "hermesnext"\n'
        "        #endif"
    )
    bot_widget_expected = (
        "    private static var scheme: String {\n"
        "        #if DEBUG\n"
        '        "hermesapp-dev"\n'
        "        #else\n"
        '        "hermesapp"\n'
        "        #endif\n"
        "    }"
    )
    bot_widget_replacement = (
        "    private static var scheme: String {\n"
        "        #if DEBUG\n"
        '        "hermesapp-dev"\n'
        "        #else\n"
        '        "hermesnext"\n'
        "        #endif\n"
        "    }"
    )
    share_expected = '            .flatMap { $0.isEmpty ? nil : $0 } ?? "hermesapp"'
    share_replacement = '            .flatMap { $0.isEmpty ? nil : $0 } ?? "hermesnext"'

    p_text = pairing_path.read_text()
    b_text = board_path.read_text()
    if p_text.count(expected) != 1 or b_text.count(board_expected) != 1:
        warning("url scheme: anchor changed; keeping upstream")
        return False

    w_text = widget_path.read_text() if widget_path.is_file() else None
    if w_text is not None and w_text.count(bot_widget_expected) != 1:
        warning("url scheme: BotWidget scheme anchor changed; keeping upstream")
        return False

    s_text = share_path.read_text() if share_path.is_file() else None
    if s_text is not None and s_text.count(share_expected) != 1:
        warning("url scheme: ShareSession fallback anchor changed; keeping upstream")
        return False

    with plist_path.open("rb") as f:
        plist = plistlib.load(f)
    url_types = plist.get("CFBundleURLTypes")
    if not isinstance(url_types, list) or not url_types or not isinstance(url_types[0].get("CFBundleURLSchemes"), list):
        warning("url scheme: CFBundleURLTypes layout changed; keeping upstream Info.plist")
        return False
    pairing_path.write_text(p_text.replace(expected, replacement, 1))
    board_path.write_text(b_text.replace(board_expected, board_replacement, 1))
    if w_text is not None:
        widget_path.write_text(w_text.replace(bot_widget_expected, bot_widget_replacement, 1))
    if s_text is not None:
        share_path.write_text(s_text.replace(share_expected, share_replacement, 1))
    schemes = url_types[0]["CFBundleURLSchemes"]
    if "hermesnext" not in schemes:
        schemes.append("hermesnext")
    with plist_path.open("wb") as f:
        plistlib.dump(plist, f, sort_keys=False)
    return True
