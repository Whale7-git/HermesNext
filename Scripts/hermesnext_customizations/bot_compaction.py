"""Bot compaction single-flight (#98) build-time overlay."""
from __future__ import annotations

import pathlib

from .chat_tools_common import _replace_once, _warn


def apply_bot_compact_single_flight(root: pathlib.Path) -> tuple[bool, dict[pathlib.Path, str]]:
    """#98: one Bot compaction at a time, and never a retry of one whose result isn't known."""
    cm_path = root / "App/Model/ConversationModel.swift"
    if not cm_path.is_file():
        _warn("bot_compact_single_flight", "ConversationModel.swift not found")
        return False, {}

    original = cm_path.read_text(encoding="utf-8")
    if "HermesNextCompactBusy" in original:
        return True, {}
    updated = original

    # One compaction in flight per chat: every entry (`/new`, `/compact`, the usage panel) comes
    # through `compactBotChat`, so the refusal is raised here rather than by Hermes (4009).
    updated, ok = _replace_once(
        updated,
        "    private(set) var hermesNextIsCompacting = false\n\n    var hermesNextCanCompactSafely: Bool {",
        "    private(set) var hermesNextIsCompacting = false\n\n"
        "    /// A compaction asked for while one runs (#98): it isn't sent to Hermes.\n"
        "    struct HermesNextCompactBusy: Error {}\n\n"
        "    var hermesNextCanCompactSafely: Bool {",
    )
    if not ok:
        _warn("bot_compact_single_flight", "compacting state anchor changed")
        return False, {}

    # `compactBotChat` owns the flag, so whichever entry starts first blocks the rest.
    updated, ok = _replace_once(
        updated,
        "    func hermesNextCompactSafely() {\n"
        "        guard hermesNextCanCompactSafely, let gateway = gatewayRoster,\n"
        "              let runtime = runtimeSessionID ?? sessionID else { return }\n",
        "    func hermesNextCompactSafely() {\n"
        "        guard let gateway = gatewayRoster, let runtime = runtimeSessionID ?? sessionID else { return }\n"
        "        guard hermesNextCanCompactSafely else {\n"
        "            // Why it can't right now, in the chat: `/compact` comes here too (#98).\n"
        "            if let reason = hermesNextCompactUnavailableReason {\n"
        "                addReceipt(reason, symbol: \"info.circle\")\n"
        "            }\n"
        "            return\n"
        "        }\n",
    )
    if not ok:
        _warn("bot_compact_single_flight", "safe compact entry anchor changed")
        return False, {}

    updated, ok = _replace_once(
        updated,
        "        hermesNextIsCompacting = true\n"
        "        let usage = HermesNextContextUsageStore.shared\n"
        "        let scope = usage.compactionStarted(for: self)\n"
        "        let entry = CommandEntry(name: \"compress\", argument: nil, outcome: .running(nil))\n"
        "        appendLocal(.command(entry))\n"
        "        Task { @MainActor in\n"
        "            defer {\n"
        "                self.hermesNextIsCompacting = false\n"
        "                usage.compactionEnded(scope, for: self)\n"
        "            }\n"
        "            guard bot else {\n"
        "                await self.executeOnGateway(entry, roster: gateway)\n"
        "                return\n"
        "            }\n",
        "        let usage = HermesNextContextUsageStore.shared\n"
        "        let scope = usage.compactionStarted(for: self)\n"
        "        let entry = CommandEntry(name: \"compress\", argument: nil, outcome: .running(nil))\n"
        "        appendLocal(.command(entry))\n"
        "        Task { @MainActor in\n"
        "            // `compactBotChat` owns `hermesNextIsCompacting` (#98): only one compaction runs,\n"
        "            // whichever entry asked for it, and the others say so instead of asking again.\n"
        "            defer {\n"
        "                usage.compactionEnded(scope, for: self)\n"
        "            }\n"
        "            guard bot else {\n"
        "                self.hermesNextIsCompacting = true\n"
        "                defer { self.hermesNextIsCompacting = false }\n"
        "                await self.executeOnGateway(entry, roster: gateway)\n"
        "                return\n"
        "            }\n",
    )
    if not ok:
        _warn("bot_compact_single_flight", "safe compact ownership anchor changed")
        return False, {}

    updated, ok = _replace_once(
        updated,
        "            } catch {\n"
        "                if let socket = error as? GatewaySocket.Failure, Self.hermesNextCompactUncertain(socket) {\n"
        "                    self.finishCommand(entry, output: nil, warning: String(localized: \"Compaction could not be confirmed. Check Context Usage before retrying.\"))\n",
        "            } catch {\n"
        "                if error is HermesNextCompactBusy {\n"
        "                    self.finishCommand(entry, output: nil, warning: String(localized: \"Compacting context…\"))\n"
        "                    return\n"
        "                }\n"
        "                if let socket = error as? GatewaySocket.Failure, Self.hermesNextCompactUncertain(socket) {\n"
        "                    self.finishCommand(entry, output: nil, warning: String(localized: \"Compaction could not be confirmed. Check Context Usage before retrying.\"))\n",
    )
    if not ok:
        _warn("bot_compact_single_flight", "safe compact refusal anchor changed")
        return False, {}

    # A Bot's `/compact` and `/compress` are the same guarded compaction as the panel's, never a
    # second `slash.exec` beside it; `/new` keeps its "compacted instead" note through the send.
    updated, ok = _replace_once(
        updated,
        "        case \"compress\" where isBotChat:\n"
        "            start(text: \"/compact\", images: [], files: [])\n"
        "            return\n",
        "        case \"compress\" where isBotChat:\n"
        "            // One way in (#98): the same guarded path as the usage panel, so a `/compact`\n"
        "            // typed while a `/new` compacts says so instead of compacting a second time.\n"
        "            hermesNextCompactSafely()\n"
        "            return\n",
    )
    if not ok:
        _warn("bot_compact_single_flight", "bot compact command anchor changed")
        return False, {}

    # The send that carries `/new` answers its compaction there: it never goes around the loop
    # again, where a send the socket "never took" would compact a chat already compacting.
    updated, ok = _replace_once(
        updated,
        "                if isBotChat, [\"/new\", \"/reset\", \"/compact\", \"/compress\"].contains(command) {\n"
        "                    endDelivery()\n"
        "                    try await compactBotChat(runtime: runtime, wasReset: command == \"/new\" || command == \"/reset\")\n"
        "                    isBotTurnOpen = false\n"
        "                    return\n"
        "                }\n",
        "                if isBotChat, [\"/new\", \"/reset\", \"/compact\", \"/compress\"].contains(command) {\n"
        "                    endDelivery()\n"
        "                    // Answered here, never replayed (#98): the send loop would compact a chat\n"
        "                    // whose first compaction may still be running.\n"
        "                    do {\n"
        "                        try await compactBotChat(runtime: runtime, wasReset: command == \"/new\" || command == \"/reset\")\n"
        "                    } catch {\n"
        "                        await hermesNextReportCompactFailure(error)\n"
        "                    }\n"
        "                    isBotTurnOpen = false\n"
        "                    return\n"
        "                }\n",
    )
    if not ok:
        _warn("bot_compact_single_flight", "bot compact send anchor changed")
        return False, {}

    updated, ok = _replace_once(
        updated,
        "    private func executeOnGateway(_ entry: CommandEntry, roster: BotRoster) async {\n"
        "        let commandLine = entry.argument.map { \"\\(entry.name) \\($0)\" } ?? entry.name\n"
        "        let isCompactCommand = entry.name == \"compress\" || entry.name == \"compact\"\n"
        "        let requestTimeout: Duration = isCompactCommand ? .seconds(300) : .seconds(120)\n",
        "    /// A compaction whose result isn't known settles what the chat showed of it (its status\n"
        "    /// line, the pending message, the busy flag) and asks the gateway again, read-only, so the\n"
        "    /// stored rows say what became of it (#98). It never runs a second compaction.\n"
        "    func hermesNextSettleFailedCompaction() {\n"
        "        live = nil\n"
        "        pendingUser = nil\n"
        "        isBotTurnOpen = false\n"
        "        turnGate.take()\n"
        "        Task { @MainActor in\n"
        "            guard let roster = self.roster, let stored = self.sessionID, let bot = self.botName else { return }\n"
        "            if let transcript = try? await roster.transcript(storedSessionID: stored, profile: bot) {\n"
        "                self.apply(transcript)\n"
        "            }\n"
        "        }\n"
        "    }\n\n"
        "    /// What a Bot compaction that didn't answer says (#98): a compaction already running, a chat\n"
        "    /// busy with a reply, or a result that can't be confirmed — never a retry of something that\n"
        "    /// may have compacted the chat already.\n"
        "    func hermesNextReportCompactFailure(_ error: any Error) async {\n"
        "        if error is HermesNextCompactBusy {\n"
        "            addReceipt(String(localized: \"Compacting context…\"), symbol: \"info.circle\")\n"
        "            return\n"
        "        }\n"
        "        hermesNextSettleFailedCompaction()\n"
        "        if (error as? GatewayRPCError)?.code == 4009 {\n"
        "            addReceipt(String(localized: \"This Bot is busy with a reply or a compaction. Wait for it to finish, then check Context Usage — nothing was sent again.\"), symbol: \"info.circle\")\n"
        "            return\n"
        "        }\n"
        "        if error is GatewayRPCError {\n"
        "            addReceipt(String(localized: \"Hermes could not compact this conversation.\"), symbol: \"info.circle\")\n"
        "            return\n"
        "        }\n"
        "        if let socket = error as? GatewaySocket.Failure, Self.hermesNextCompactUncertain(socket) {\n"
        "            addReceipt(String(localized: \"Compaction could not be confirmed yet. Check Context Usage before trying again.\"), symbol: \"info.circle\")\n"
        "            return\n"
        "        }\n"
        "        addReceipt(String(localized: \"Compaction could not be confirmed yet. Check Context Usage before trying again.\"), symbol: \"info.circle\")\n"
        "    }\n\n"
        "    private func executeOnGateway(_ entry: CommandEntry, roster: BotRoster) async {\n"
        "        let commandLine = entry.argument.map { \"\\(entry.name) \\($0)\" } ?? entry.name\n"
        "        let isCompactCommand = entry.name == \"compress\" || entry.name == \"compact\"\n"
        "        if isCompactCommand, isBotChat, hermesNextIsCompacting {\n"
        "            // One compaction at a time (#98): the card says so instead of asking Hermes.\n"
        "            finishCommand(entry, output: nil, warning: String(localized: \"Compacting context…\"))\n"
        "            return\n"
        "        }\n"
        "        let requestTimeout: Duration = isCompactCommand ? .seconds(300) : .seconds(120)\n",
    )
    if not ok:
        _warn("bot_compact_single_flight", "gateway command compact anchor changed")
        return False, {}

    # `compactBotChat` itself: one at a time, and Hermes's 4009 (a chat held for a reply or for a
    # compaction) never offers a retry that would compact it again.
    updated, ok = _replace_once(
        updated,
        "        pendingUser = nil\n"
        "        apply(.status(String(localized: \"Compacting context…\")))\n",
        "        // One compaction at a time (#98): a second request is answered here instead of being\n"
        "        // sent to Hermes, which would hold the session against it (4009) or compact twice.\n"
        "        if hermesNextIsCompacting { throw HermesNextCompactBusy() }\n"
        "        hermesNextIsCompacting = true\n"
        "        defer { hermesNextIsCompacting = false }\n"
        "        pendingUser = nil\n"
        "        apply(.status(String(localized: \"Compacting context…\")))\n",
    )
    if not ok:
        _warn("bot_compact_single_flight", "compact bot chat entry anchor changed")
        return False, {}

    updated, ok = _replace_once(
        updated,
        "            live = nil\n"
        "            showBanner(.compactFailed(cause: branchBanner(error))) { [weak self] in\n"
        "                self?.start(text: \"/compact\", images: [], files: [])\n"
        "            }\n"
        "            return\n",
        "            live = nil\n"
        "            if (error as? GatewayRPCError)?.code == 4009 {\n"
        "                // Hermes holds a chat either for a reply or for a compaction of its own, and its\n"
        "                // 4009 says the first. A retry here would compact a session that may already be\n"
        "                // compacting (#98), so the chat only says which one to wait for.\n"
        "                addReceipt(String(localized: \"This Bot is busy with a reply or a compaction. Wait for it to finish, then check Context Usage — nothing was sent again.\"), symbol: \"info.circle\")\n"
        "                return\n"
        "            }\n"
        "            showBanner(.compactFailed(cause: branchBanner(error))) { [weak self] in\n"
        "                self?.start(text: \"/compact\", images: [], files: [])\n"
        "            }\n"
        "            return\n",
    )
    if not ok:
        _warn("bot_compact_single_flight", "compact refusal banner anchor changed")
        return False, {}

    cm_path.write_text(updated, encoding="utf-8")
    return True, {cm_path: original}
