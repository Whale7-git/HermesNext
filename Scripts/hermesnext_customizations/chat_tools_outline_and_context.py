"""Chat context usage (#70) and questions outline (#71) build-time overlays."""
from __future__ import annotations

import pathlib

from .chat_tools_common import _replace_once, _warn


def apply_chat_context_usage(root: pathlib.Path) -> tuple[bool, dict[pathlib.Path, str]]:
    """#70: Add safe, draft-preserving compact helper on ConversationModel."""
    cm_path = root / "App/Model/ConversationModel.swift"
    if not cm_path.is_file():
        _warn("chat_context_usage", "ConversationModel.swift not found")
        return False, {}

    original = cm_path.read_text(encoding="utf-8")
    marker = "func hermesNextCompactSafely()"
    if marker in original:
        return True, {}

    anchor = r"""    private func executeOnGateway(_ entry: CommandEntry, roster: BotRoster) async {
        let commandLine = entry.argument.map { "\(entry.name) \($0)" } ?? entry.name
        do {
            let runtime = try await ensureRuntime()
            do {
                let result = try await roster.request("slash.exec", ["session_id": .string(runtime), "command": .string(commandLine)], timeout: .seconds(120))
                // Hermes reroutes some commands (goal, plan, queue, steer, retry, undo, compress,
                // skills, bundles) to command.dispatch itself and answers with its directive.
                if result["type"]?.stringValue != nil {
                    apply(directive: result, to: entry, commandLine: commandLine)
                } else {
                    finishCommand(entry, output: result["output"]?.stringValue, warning: result["warning"]?.stringValue)
                }
                return
            } catch is GatewayRPCError {
                // Older gateways refuse those with an error instead: ask command.dispatch.
            }
            var params: [String: JSONValue] = ["name": .string(entry.name), "arg": .string(entry.argument ?? ""), "session_id": .string(runtime)]
            if let gatewayProfile { params["profile"] = .string(gatewayProfile) }
            let directive = try await roster.request("command.dispatch", params, timeout: .seconds(120))
            apply(directive: directive, to: entry, commandLine: commandLine)
        } catch {
            // docs/errors.md §8.6 cmd.failed: Hermes's own words, or the cause in short, never empty.
            let failure = Problem.command(name: entry.name, error: error, in: problemContext(.backend))
            updateCommand(entry.id) { $0.outcome = .failed(failure) }
        }
    }"""

    injection = r"""    private(set) var hermesNextIsCompacting = false

    var hermesNextCanCompactSafely: Bool {
        !hermesNextIsCompacting
            && !isWorking
            && !isBotTurnOpen
            && !queuePaused
            && followUps.isEmpty
            && recoveryTask == nil
            && pendingUser == nil
            && (runtimeSessionID ?? sessionID) != nil
            && (gatewayRoster?.state.isOnline == true)
    }

    var hermesNextCompactUnavailableReason: String? {
        if hermesNextIsCompacting {
            return String(localized: "Compacting context…")
        }
        if isWorking || isBotTurnOpen || pendingUser != nil {
            return String(localized: "Wait for the current turn to finish before compacting.")
        }
        if queuePaused || !followUps.isEmpty {
            return String(localized: "Clear or finish queued messages before compacting.")
        }
        if recoveryTask != nil {
            return String(localized: "Wait for session recovery to finish before compacting.")
        }
        if (runtimeSessionID ?? sessionID) == nil {
            return String(localized: "No active session to compact yet.")
        }
        if gatewayRoster?.state.isOnline != true {
            return String(localized: "Gateway connection is not ready.")
        }
        return nil
    }

    private static func hermesNextCompactUncertain(_ failure: GatewaySocket.Failure) -> Bool {
        switch failure {
        case .timedOut, .closed, .notConnected: return true
        default: return false
        }
    }

    func hermesNextCompactSafely() {
        guard hermesNextCanCompactSafely, let gateway = gatewayRoster,
              let runtime = runtimeSessionID ?? sessionID else { return }
        let bot = isBotChat
        guard !bot || roster != nil else { return }

        hermesNextIsCompacting = true
        let usage = HermesNextContextUsageStore.shared
        let scope = usage.compactionStarted(for: self)
        let entry = CommandEntry(name: "compress", argument: nil, outcome: .running(nil))
        appendLocal(.command(entry))
        Task { @MainActor in
            defer {
                self.hermesNextIsCompacting = false
                usage.compactionEnded(scope, for: self)
            }
            guard bot else {
                await self.executeOnGateway(entry, roster: gateway)
                return
            }
            do {
                try await self.compactBotChat(runtime: runtime, wasReset: false, surfaceRefusal: false)
                self.finishCommand(entry, output: String(localized: "Compacted the conversation."), warning: nil)
            } catch {
                if let socket = error as? GatewaySocket.Failure, Self.hermesNextCompactUncertain(socket) {
                    self.finishCommand(entry, output: nil, warning: String(localized: "Compaction could not be confirmed. Check Context Usage before retrying."))
                } else {
                    let failure = Problem.command(name: entry.name, error: error, in: self.problemContext(.backend))
                    self.updateCommand(entry.id) { $0.outcome = .failed(failure) }
                }
            }
        }
    }

    private func executeOnGateway(_ entry: CommandEntry, roster: BotRoster) async {
        let commandLine = entry.argument.map { "\(entry.name) \($0)" } ?? entry.name
        let isCompactCommand = entry.name == "compress" || entry.name == "compact"
        let requestTimeout: Duration = isCompactCommand ? .seconds(300) : .seconds(120)
        do {
            let runtime = try await ensureRuntime()
            do {
                let result = try await roster.request("slash.exec", ["session_id": .string(runtime), "command": .string(commandLine)], timeout: requestTimeout)
                // Hermes reroutes some commands (goal, plan, queue, steer, retry, undo, compress,
                // skills, bundles) to command.dispatch itself and answers with its directive.
                if result["type"]?.stringValue != nil {
                    apply(directive: result, to: entry, commandLine: commandLine)
                } else {
                    finishCommand(entry, output: result["output"]?.stringValue, warning: result["warning"]?.stringValue)
                }
                return
            } catch is GatewayRPCError {
                // Older gateways refuse those with an error instead: ask command.dispatch.
            }
            var params: [String: JSONValue] = ["name": .string(entry.name), "arg": .string(entry.argument ?? ""), "session_id": .string(runtime)]
            if let gatewayProfile { params["profile"] = .string(gatewayProfile) }
            let directive = try await roster.request("command.dispatch", params, timeout: requestTimeout)
            apply(directive: directive, to: entry, commandLine: commandLine)
        } catch {
            if isCompactCommand, let socketFailure = error as? GatewaySocket.Failure, Self.hermesNextCompactUncertain(socketFailure) {
                finishCommand(
                    entry,
                    output: nil,
                    warning: String(localized: "Compaction confirmation timed out. Hermes may still be processing in the background — check Context Usage shortly.")
                )
                return
            }
            // docs/errors.md §8.6 cmd.failed: Hermes's own words, or the cause in short, never empty.
            let failure = Problem.command(name: entry.name, error: error, in: problemContext(.backend))
            updateCommand(entry.id) { $0.outcome = .failed(failure) }
        }
    }"""

    updated, ok = _replace_once(original, anchor, injection)
    if not ok:
        _warn("chat_context_usage", "ConversationModel executeOnGateway anchor mismatch")
        return False, {}

    bot_signature = "private func compactBotChat(runtime: String, wasReset: Bool) async throws {"
    updated, ok = _replace_once(
        updated, bot_signature + "\n        guard let roster else { return }",
        "private func compactBotChat(runtime: String, wasReset: Bool, surfaceRefusal: Bool = true) async throws {\n"
        "        guard let roster else {\n"
        "            if !surfaceRefusal { throw GatewaySocket.Failure.notConnected }\n"
        "            return\n"
        "        }",
    )
    if not ok:
        _warn("chat_context_usage", "Bot compaction signature changed")
        return False, {}
    bot_region = updated.index("private func compactBotChat(")
    before = updated[:bot_region]
    after, ok = _replace_once(
        updated[bot_region:],
        "} catch where error is GatewayRPCError || error is SessionMutation.Refusal {",
        "} catch where error is GatewayRPCError || error is SessionMutation.Refusal {\n            if !surfaceRefusal { throw error }",
    )
    if not ok:
        _warn("chat_context_usage", "Bot compaction refusal anchor changed")
        return False, {}
    updated = before + after
    for signature in ("    func send() {", "    func sendFollowUp(_ mode: FollowUpMode? = nil) {"):
        updated, ok = _replace_once(
            updated, signature + "\n",
            signature + "\n"
            "        guard !hermesNextIsCompacting else {\n"
            '            addReceipt(String(localized: "Compacting context…"), symbol: "info.circle")\n'
            "            return\n"
            "        }\n",
        )
        if not ok:
            _warn("chat_context_usage", "Composer send guard anchor changed")
            return False, {}
    cm_path.write_text(updated, encoding="utf-8")
    return True, {cm_path: original}


def apply_chat_questions_outline(root: pathlib.Path) -> tuple[bool, dict[pathlib.Path, str]]:
    """#71: Add jump target on ConversationModel and bounded land(on:) hook in TranscriptView."""
    cm_path = root / "App/Model/ConversationModel.swift"
    tv_path = root / "App/Views/Chat/TranscriptView.swift"
    if not cm_path.is_file() or not tv_path.is_file():
        _warn("chat_questions_outline", "ConversationModel.swift or TranscriptView.swift not found")
        return False, {}

    cm_orig = cm_path.read_text(encoding="utf-8")
    tv_orig = tv_path.read_text(encoding="utf-8")

    if "var hermesNextJumpTarget:" in cm_orig and "hermesNextLandOnJumpTarget()" in tv_orig:
        return True, {}

    cm_anchor = "    var searchFocus: SearchFocus?"
    cm_inject = """    var searchFocus: SearchFocus?

    struct HermesNextJumpTarget: Equatable {
        let nonce: UUID
        let rowID: String
        let displayID: String
        let isReply: Bool
    }
    var hermesNextJumpTarget: HermesNextJumpTarget?
    var hermesNextJumpNotice: String?
    var hermesNextJumpNoticeIsReply = false"""

    cm_new, ok1 = _replace_once(cm_orig, cm_anchor, cm_inject)
    if not ok1:
        _warn("chat_questions_outline", "ConversationModel searchFocus anchor mismatch")
        return False, {}

    tv_anchor1 = "        .task(id: conversation.searchFocus?.id) { await landOnSearchMatch() }"
    tv_inject1 = (
        "        .task(id: conversation.searchFocus?.id) { await landOnSearchMatch() }\n"
        "        .task(id: conversation.hermesNextJumpTarget?.nonce) { await hermesNextLandOnJumpTarget() }"
    )
    tv_step1, ok2 = _replace_once(tv_orig, tv_anchor1, tv_inject1)
    if not ok2:
        _warn("chat_questions_outline", "TranscriptView searchFocus task anchor mismatch")
        return False, {}

    tv_anchor2 = "        if conversation.searchFocus?.id == focus.id { conversation.searchFocus = nil }\n    }"
    tv_inject2 = """        if conversation.searchFocus?.id == focus.id { conversation.searchFocus = nil }
    }

    private func hermesNextLandOnJumpTarget() async {
        guard let target = conversation.hermesNextJumpTarget else { return }
        let expectedSession = conversation.stableKey
        for _ in 0..<60 where isPrepending || isFillDue {
            try? await Task.sleep(for: .milliseconds(20))
            guard !Task.isCancelled, conversation.hermesNextJumpTarget?.nonce == target.nonce, conversation.stableKey == expectedSession else { return }
        }
        guard !Task.isCancelled, conversation.hermesNextJumpTarget?.nonce == target.nonce, conversation.stableKey == expectedSession else { return }
        let matched = conversation.rows.first(where: { $0.id == target.rowID })
            ?? conversation.rows.first(where: { conversation.displayID(for: $0) == target.displayID })
        if let matched {
            await land(on: matched)
        } else {
            conversation.hermesNextJumpNoticeIsReply = target.isReply
            conversation.hermesNextJumpNotice = target.isReply
                ? String(localized: "That reply is outside the currently loaded range.")
                : String(localized: "That question is outside the currently loaded range.")
        }
        if conversation.hermesNextJumpTarget?.nonce == target.nonce {
            conversation.hermesNextJumpTarget = nil
        }
    }"""

    tv_new, ok3 = _replace_once(tv_step1, tv_anchor2, tv_inject2)
    if not ok3:
        _warn("chat_questions_outline", "TranscriptView landOnSearchMatch anchor mismatch")
        return False, {}

    cm_path.write_text(cm_new, encoding="utf-8")
    tv_path.write_text(tv_new, encoding="utf-8")
    return True, {cm_path: cm_orig, tv_path: tv_orig}
