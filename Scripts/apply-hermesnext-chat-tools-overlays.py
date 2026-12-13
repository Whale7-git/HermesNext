#!/usr/bin/env python3
"""Apply HermesNext build-time chat tools overlays (1.0.39: #70, #71, #72).

All edits happen strictly at build time in the disposable workspace; upstream
source files stay pristine in Git. Each feature is atomically degradable and
compile-time decoupled so partial rollback never breaks the remaining features.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import sys

COMPONENT_FILES = [
    "HermesNextChatTools.swift",
    "HermesNextContextUsage.swift",
    "HermesNextQuestionsOutline.swift",
    "HermesNextMessageExport.swift",
]
SHARED_COMPONENT_FILES = [
    "HermesNextMagpieConsole.swift",
]


def _warn(feature: str, detail: str) -> None:
    print(f"::warning title=HermesNext {feature} skipped::{detail}", file=sys.stderr)


def _replace_once(text: str, old: str, new: str) -> tuple[str, bool]:
    if old not in text:
        return text, False
    if text.count(old) != 1:
        return text, False
    return text.replace(old, new, 1), True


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


def apply_chat_message_export(root: pathlib.Path) -> tuple[bool, dict[pathlib.Path, str]]:
    """#72: Add 'Multi-Select Messages' contextMenu entry across UserBubble, VoiceMessageBubble, and AssistantTurnView."""
    ub_path = root / "App/Views/Chat/UserBubble.swift"
    vm_path = root / "App/Views/Chat/VoiceMessageViews.swift"
    at_path = root / "App/Views/Chat/AssistantTurnView.swift"
    if not (ub_path.is_file() and vm_path.is_file() and at_path.is_file()):
        _warn("chat_message_export", "Bubble view files not found")
        return False, {}

    ub_orig = ub_path.read_text(encoding="utf-8")
    vm_orig = vm_path.read_text(encoding="utf-8")
    at_orig = at_path.read_text(encoding="utf-8")

    if (
        "hermesNextStartMultiSelect" in ub_orig
        and "hermesNextStartMultiSelect" in vm_orig
        and "hermesNextStartMultiSelect" in at_orig
    ):
        return True, {}

    # 1. UserBubble.swift: env + text bubble menu + imageGrid menu
    ub_step1, ok1 = _replace_once(
        ub_orig,
        "    @Environment(\\.quoteActions) private var quoteActions",
        "    @Environment(\\.quoteActions) private var quoteActions\n"
        "    @Environment(\\.hermesNextStartMultiSelect) private var hermesNextStartMultiSelect",
    )
    if not ok1:
        _warn("chat_message_export", "UserBubble env anchor mismatch")
        return False, {}

    ub_step2, ok2 = _replace_once(
        ub_step1,
        "            if !images.isEmpty {\n                imageGrid\n            }",
        "            if !images.isEmpty {\n"
        "                imageGrid\n"
        "                    .contextMenu {\n"
        "                        if let hermesNextStartMultiSelect, !entry.id.hasPrefix(\"local-\") {\n"
        "                            Button(String(localized: \"Multi-Select Messages\"), systemImage: \"checklist\") {\n"
        "                                hermesNextStartMultiSelect(entry.id)\n"
        "                            }\n"
        "                        }\n"
        "                    }\n"
        "            }",
    )
    if not ok2:
        _warn("chat_message_export", "UserBubble imageGrid anchor mismatch")
        return False, {}

    ub_new, ok3 = _replace_once(
        ub_step2,
        "                    ShareLink(item: parts.plainText)\n                }",
        "                    ShareLink(item: parts.plainText)\n"
        "                    if let hermesNextStartMultiSelect, !entry.id.hasPrefix(\"local-\") {\n"
        "                        Divider()\n"
        "                        Button(String(localized: \"Multi-Select Messages\"), systemImage: \"checklist\") {\n"
        "                            hermesNextStartMultiSelect(entry.id)\n"
        "                        }\n"
        "                    }\n"
        "                }",
    )
    if not ok3:
        _warn("chat_message_export", "UserBubble contextMenu anchor mismatch")
        return False, {}

    # 2. VoiceMessageViews.swift: env + VoiceMessageBubble contextMenu
    vm_step1, ok4 = _replace_once(
        vm_orig,
        "    var fill = Theme.surface\n\n    @Environment(\\.clipBackend) private var backend",
        "    var fill = Theme.surface\n\n    @Environment(\\.clipBackend) private var backend\n"
        "    @Environment(\\.hermesNextStartMultiSelect) private var hermesNextStartMultiSelect",
    )
    if not ok4:
        _warn("chat_message_export", "VoiceMessageBubble env anchor mismatch")
        return False, {}

    vm_new, ok5 = _replace_once(
        vm_step1,
        "            if let url = clip.localURL {\n"
        "                Button(\"Save Audio…\", systemImage: \"square.and.arrow.down\") { exporting = true }\n"
        "                ShareLink(item: url)\n"
        "            }\n"
        "        }",
        "            if let url = clip.localURL {\n"
        "                Button(\"Save Audio…\", systemImage: \"square.and.arrow.down\") { exporting = true }\n"
        "                ShareLink(item: url)\n"
        "            }\n"
        "            if let hermesNextStartMultiSelect, !entry.id.hasPrefix(\"local-\") {\n"
        "                Divider()\n"
        "                Button(String(localized: \"Multi-Select Messages\"), systemImage: \"checklist\") {\n"
        "                    hermesNextStartMultiSelect(entry.id)\n"
        "                }\n"
        "            }\n"
        "        }",
    )
    if not ok5:
        _warn("chat_message_export", "VoiceMessageBubble contextMenu anchor mismatch")
        return False, {}

    # 3. AssistantTurnView.swift: env + replyMenu
    at_step1, ok6 = _replace_once(
        at_orig,
        "    @Environment(\\.quoteActions) private var quoteActions",
        "    @Environment(\\.quoteActions) private var quoteActions\n"
        "    @Environment(\\.hermesNextStartMultiSelect) private var hermesNextStartMultiSelect",
    )
    if not ok6:
        _warn("chat_message_export", "AssistantTurnView env anchor mismatch")
        return False, {}

    at_new, ok7 = _replace_once(
        at_step1,
        "        ShareLink(item: turn.copyableText) { Label(\"Share…\", systemImage: \"square.and.arrow.up\") }",
        "        ShareLink(item: turn.copyableText) { Label(\"Share…\", systemImage: \"square.and.arrow.up\") }\n"
        "        if let hermesNextStartMultiSelect, !turn.isWorking {\n"
        "            Button(String(localized: \"Multi-Select Messages\"), systemImage: \"checklist\") {\n"
        "                hermesNextStartMultiSelect(turn.id)\n"
        "            }\n"
        "        }",
    )
    if not ok7:
        _warn("chat_message_export", "AssistantTurnView replyMenu anchor mismatch")
        return False, {}

    ub_path.write_text(ub_new, encoding="utf-8")
    vm_path.write_text(vm_new, encoding="utf-8")
    at_path.write_text(at_new, encoding="utf-8")
    return True, {ub_path: ub_orig, vm_path: vm_orig, at_path: at_orig}


def apply_chat_screen_shell(
    root: pathlib.Path,
    *,
    ctx_ok: bool,
    outline_ok: bool,
    export_ok: bool,
) -> bool:
    """Wire the unified HermesNextChatTools shell into ChatScreen.swift using ONLY succeeded features."""
    if not (ctx_ok or outline_ok or export_ok):
        return True

    cs_path = root / "App/Views/Chat/ChatScreen.swift"
    if not cs_path.is_file():
        _warn("chat_tools_shell", "ChatScreen.swift not found")
        return False

    original = cs_path.read_text(encoding="utf-8")
    if "hermesNextChatSheet" in original:
        return True

    # 1. State property
    step1, ok1 = _replace_once(
        original,
        "    @State private var showsPermissions = false",
        "    @State private var showsPermissions = false\n"
        "    @State private var hermesNextChatSheet: HermesNextChatSheet?",
    )
    if not ok1:
        _warn("chat_tools_shell", "ChatScreen state anchor mismatch")
        return False

    # 2. Presenter modifier + optional jump notice alert
    can_compact_expr = "conversation.hermesNextCanCompactSafely" if ctx_ok else "false"
    compact_reason_expr = "conversation.hermesNextCompactUnavailableReason" if ctx_ok else "nil"
    on_compact_expr = "{ conversation.hermesNextCompactSafely() }" if ctx_ok else "nil"
    on_jump_expr = (
        "{ rowID, displayID, isReply in conversation.hermesNextJumpTarget = .init(nonce: UUID(), rowID: rowID, displayID: displayID, isReply: isReply) }"
        if outline_ok
        else "nil"
    )
    jump_notice_args = (
        ",\n"
        "                jumpNotice: Binding(get: { conversation.hermesNextJumpNotice }, set: { conversation.hermesNextJumpNotice = $0 }),\n"
        "                jumpNoticeIsReply: conversation.hermesNextJumpNoticeIsReply"
        if outline_ok
        else ""
    )

    presenter_inject = (
        "        .modifier(CheckpointSheets(model: conversation.checkpoints))\n"
        "        .modifier(\n"
        "            HermesNextChatToolsPresenter(\n"
        "                conversation: conversation,\n"
        "                activeSheet: $hermesNextChatSheet,\n"
        f"                availability: HermesNextChatToolsAvailability(contextUsage: {'true' if ctx_ok else 'false'}, questionsOutline: {'true' if outline_ok else 'false'}, messageExport: {'true' if export_ok else 'false'}),\n"
        f"                canCompact: {can_compact_expr},\n"
        f"                compactUnavailableReason: {compact_reason_expr},\n"
        f"                onCompact: {on_compact_expr},\n"
        f"                onJumpToRow: {on_jump_expr}{jump_notice_args}\n"
        "            )\n"
        "        )"
    )
    step2, ok2 = _replace_once(
        step1,
        "        .modifier(CheckpointSheets(model: conversation.checkpoints))",
        presenter_inject,
    )
    if not ok2:
        _warn("chat_tools_shell", "ChatScreen CheckpointSheets anchor mismatch")
        return False

    # 3. Toolbar: macOS branch
    mac_anchor = (
        "        ToolbarItem(placement: .primaryAction) {\n"
        "            newChatButton\n"
        "        }\n"
        "        .hidden(isBotChat)"
    )
    mac_ring = (
        "        ToolbarItem(placement: .primaryAction) {\n"
        "            HermesNextContextUsageRingButton(conversation: conversation) { hermesNextChatSheet = .contextUsage }\n"
        "        }\n"
        "        .hidden(windowIsNarrow || dynamicTypeSize.isAccessibilitySize)\n"
        if ctx_ok
        else ""
    )
    mac_inject = (
        mac_ring
        + "        ToolbarItem(placement: .primaryAction) {\n"
        "            hermesNextNormalChatToolsMenu\n"
        "        }\n"
        "        .hidden(isBotChat)\n"
        + mac_anchor
    )
    step3, ok3 = _replace_once(step2, mac_anchor, mac_inject)
    if not ok3:
        _warn("chat_tools_shell", "ChatScreen macOS toolbar anchor mismatch")
        return False

    # 4. Toolbar: iOS horizontal branch
    ios_anchor = (
        "            ToolbarItem(placement: .primaryAction) {\n"
        "                if isBotChat {\n"
        "                    botMenu\n"
        "                } else {\n"
        "                    newChatButton\n"
        "                }\n"
        "            }"
    )
    ios_ring = (
        "            if !windowIsNarrow, !dynamicTypeSize.isAccessibilitySize {\n"
        "                ToolbarItem(placement: .primaryAction) {\n"
        "                    HermesNextContextUsageRingButton(conversation: conversation) { hermesNextChatSheet = .contextUsage }\n"
        "                }\n"
        "            }\n"
        if ctx_ok
        else ""
    )
    ios_inject = (
        ios_ring
        + "            if !isBotChat {\n"
        "                ToolbarItem(placement: .primaryAction) {\n"
        "                    hermesNextNormalChatToolsMenu\n"
        "                }\n"
        "            }\n"
        + ios_anchor
    )
    step4, ok4 = _replace_once(step3, ios_anchor, ios_inject)
    if not ok4:
        _warn("chat_tools_shell", "ChatScreen iOS horizontal toolbar anchor mismatch")
        return False

    # 5. Toolbar: iPhone Duo verticalToolbar branch
    duo_anchor = (
        "        if isBotChat {\n"
        "            ToolbarItem(placement: .primaryAction) {\n"
        "                botMenu\n"
        "            }\n"
        "        }"
    )
    duo_ring = (
        "        if !windowIsNarrow, !dynamicTypeSize.isAccessibilitySize {\n"
        "            ToolbarItem(placement: .primaryAction) {\n"
        "                HermesNextContextUsageRingButton(conversation: conversation) { hermesNextChatSheet = .contextUsage }\n"
        "            }\n"
        "        }\n"
        if ctx_ok
        else ""
    )
    duo_inject = (
        duo_ring
        + "        if !isBotChat {\n"
        "            ToolbarItem(placement: .primaryAction) {\n"
        "                hermesNextNormalChatToolsMenu\n"
        "            }\n"
        "        }\n"
        + duo_anchor
    )
    step5, ok5 = _replace_once(step4, duo_anchor, duo_inject)
    if not ok5:
        _warn("chat_tools_shell", "ChatScreen verticalToolbar anchor mismatch")
        return False

    # 6. Bot chat ··· menu + helper property for normal chat menu
    bot_menu_anchor = (
        "                Button(\"Compact Chat\", systemImage: \"arrow.down.right.and.arrow.up.left\") {\n"
        "                    conversation.draft = \"/compact\"\n"
        "                    conversation.send()\n"
        "                }\n"
        "                .disabled(conversation.isWorking || conversation.sessionID == nil)\n"
        "            }"
    )
    bot_compact_button = (
        "                Button(\"Compact Chat\", systemImage: \"arrow.down.right.and.arrow.up.left\") {\n"
        "                    conversation.hermesNextCompactSafely()\n"
        "                }\n"
        "                .disabled(!conversation.hermesNextCanCompactSafely)\n"
        if ctx_ok
        else
        "                Button(\"Compact Chat\", systemImage: \"arrow.down.right.and.arrow.up.left\") {\n"
        "                    conversation.draft = \"/compact\"\n"
        "                    conversation.send()\n"
        "                }\n"
        "                .disabled(conversation.isWorking || conversation.sessionID == nil)\n"
    )
    bot_menu_inject = (
        bot_compact_button
        + "                Divider()\n"
        "                HermesNextChatToolsMenuItems(\n"
        f"                    availability: HermesNextChatToolsAvailability(contextUsage: {'true' if ctx_ok else 'false'}, questionsOutline: {'true' if outline_ok else 'false'}, messageExport: {'true' if export_ok else 'false'}),\n"
        "                    onOpenContextUsage: { hermesNextChatSheet = .contextUsage },\n"
        "                    onOpenQuestionsOutline: { hermesNextChatSheet = .questionsOutline },\n"
        "                    onOpenMessageExport: { hermesNextChatSheet = .messageExport(preselectID: nil) },\n"
        "                    onOpenMagpie: { hermesNextChatSheet = .magpie(tab: $0) },\n"
        "                    onOpenMagpieSettings: { hermesNextChatSheet = .magpieSettings }\n"
        "                )\n"
        "            }"
    )
    step6, ok6 = _replace_once(step5, bot_menu_anchor, bot_menu_inject)
    if not ok6:
        _warn("chat_tools_shell", "ChatScreen botMenu anchor mismatch")
        return False

    helper_anchor = "    private var newChatButton: some View {"
    helper_inject = (
        "    private var hermesNextNormalChatToolsMenu: some View {\n"
        "        HermesNextNormalChatToolsMenu(\n"
        f"            availability: HermesNextChatToolsAvailability(contextUsage: {'true' if ctx_ok else 'false'}, questionsOutline: {'true' if outline_ok else 'false'}, messageExport: {'true' if export_ok else 'false'}),\n"
        "            onOpenContextUsage: { hermesNextChatSheet = .contextUsage },\n"
        "            onOpenQuestionsOutline: { hermesNextChatSheet = .questionsOutline },\n"
        "            onOpenMessageExport: { hermesNextChatSheet = .messageExport(preselectID: nil) },\n"
        "            onOpenMagpie: { hermesNextChatSheet = .magpie(tab: $0) },\n"
        "            onOpenMagpieSettings: { hermesNextChatSheet = .magpieSettings }\n"
        "        )\n"
        "    }\n\n"
        + helper_anchor
    )
    step7, ok7 = _replace_once(step6, helper_anchor, helper_inject)
    if not ok7:
        _warn("chat_tools_shell", "ChatScreen newChatButton anchor mismatch")
        return False

    cs_path.write_text(step7, encoding="utf-8")
    return True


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


def _copy_components(root: pathlib.Path) -> bool:
    src_dir = root / "Customizations/Components"
    dst_dir = root / "App/HermesNext"
    all_files = COMPONENT_FILES + SHARED_COMPONENT_FILES
    for name in all_files:
        if not (src_dir / name).is_file():
            _warn("chat_tools_components", f"Missing component file: {name}")
            return False
    dst_dir.mkdir(parents=True, exist_ok=True)
    for name in all_files:
        shutil.copyfile(src_dir / name, dst_dir / name)
    return True


def _remove_components(root: pathlib.Path) -> None:
    dst_dir = root / "App/HermesNext"
    for name in COMPONENT_FILES:
        p = dst_dir / name
        if p.is_file():
            p.unlink()


def apply_all(root: pathlib.Path) -> dict[str, bool]:
    ctx_ok, ctx_backup = apply_chat_context_usage(root)
    outline_ok, outline_backup = apply_chat_questions_outline(root)
    export_ok, export_backup = apply_chat_message_export(root)
    # #98 builds on #70's state: without it there is no single-flight flag to guard with.
    if ctx_ok:
        compact_ok, compact_backup = apply_bot_compact_single_flight(root)
    else:
        compact_ok, compact_backup = False, {}

    if ctx_ok or outline_ok or export_ok:
        if not _copy_components(root):
            for backup in (compact_backup, export_backup, outline_backup, ctx_backup):
                for path, content in backup.items():
                    path.write_text(content, encoding="utf-8")
            _remove_components(root)
            return {
                "chat_context_usage": False,
                "bot_compact_single_flight": False,
                "chat_questions_outline": False,
                "chat_message_export": False,
            }

        shell_ok = apply_chat_screen_shell(
            root,
            ctx_ok=ctx_ok,
            outline_ok=outline_ok,
            export_ok=export_ok,
        )
        if not shell_ok:
            for backup in (compact_backup, export_backup, outline_backup, ctx_backup):
                for path, content in backup.items():
                    path.write_text(content, encoding="utf-8")
            _remove_components(root)
            return {
                "chat_context_usage": False,
                "bot_compact_single_flight": False,
                "chat_questions_outline": False,
                "chat_message_export": False,
            }
    else:
        _remove_components(root)

    return {
        "chat_context_usage": ctx_ok,
        "bot_compact_single_flight": compact_ok,
        "chat_questions_outline": outline_ok,
        "chat_message_export": export_ok,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply HermesNext chat tools overlays.")
    parser.add_argument("--root", default=str(pathlib.Path(__file__).resolve().parents[1]))
    parser.add_argument("--report", default="")
    args = parser.parse_args()

    root = pathlib.Path(args.root).resolve()
    report = apply_all(root)
    if args.report:
        pathlib.Path(args.report).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
