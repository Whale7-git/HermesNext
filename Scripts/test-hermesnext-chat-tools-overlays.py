#!/usr/bin/env python3
"""Regression and rollback tests for apply-hermesnext-chat-tools-overlays.py."""
from __future__ import annotations

import importlib.util
import pathlib
import shutil
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]

spec = importlib.util.spec_from_file_location(
    "chat_tools_overlays",
    REPO / "Scripts/apply-hermesnext-chat-tools-overlays.py",
)
mod = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(mod)

FILES_TO_COPY = [
    "App/Model/ConversationModel.swift",
    "App/Views/Chat/ChatScreen.swift",
    "App/Views/Chat/TranscriptView.swift",
    "App/Views/Chat/UserBubble.swift",
    "App/Views/Chat/VoiceMessageViews.swift",
    "App/Views/Chat/AssistantTurnView.swift",
    "Customizations/Components/HermesNextChatTools.swift",
    "Customizations/Components/HermesNextContextUsage.swift",
    "Customizations/Components/HermesNextQuestionsOutline.swift",
    "Customizations/Components/HermesNextMessageExport.swift",
    "Customizations/Components/HermesNextMagpieConsole.swift",
    "Customizations/Components/HermesNextMagpieQuota.swift",
    "Customizations/Components/HermesNextBotCompaction.swift",
    "Customizations/Components/HermesNextPureLogic.swift",
]


def _make_sandbox() -> pathlib.Path:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="hn-chat-tools-test-"))
    for rel in FILES_TO_COPY:
        src = REPO / rel
        dst = tmp / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    return tmp


def test_full_apply_and_idempotency() -> None:
    tmp = _make_sandbox()
    try:
        r1 = mod.apply_all(tmp)
        assert r1 == {
            "chat_context_usage": True,
            "bot_compact_single_flight": True,
            "chat_questions_outline": True,
            "chat_message_export": True,
        }, f"Expected all True, got {r1}"

        # All 5 components copied
        for name in mod.COMPONENT_FILES:
            assert (tmp / "App/HermesNext" / name).is_file(), f"Missing copied {name}"

        # Verify injected symbols
        cm = (tmp / "App/Model/ConversationModel.swift").read_text(encoding="utf-8")
        assert "func hermesNextCompactSafely()" in cm
        assert "func hermesNextEnsureRuntime(forceRefresh: Bool = false) async throws -> String" in cm
        assert "HermesNextContextUsageStore.shared.isCompacting(self)" in cm
        assert (tmp / "App/HermesNext/HermesNextPureLogic.swift").is_file()
        assert "var hermesNextJumpTarget:" in cm
        compaction_comp = (tmp / "App/HermesNext/HermesNextBotCompaction.swift").read_text(encoding="utf-8")
        assert "HermesNextCompactionPolicy.canCompactSafely(" in cm and "hasFollowUps: !followUps.isEmpty" in cm
        assert "!queuePaused" in compaction_comp and "!hasFollowUps" in compaction_comp
        assert 'let isCompactCommand = entry.name == "compress" || entry.name == "compact"' in cm
        assert "let requestTimeout: Duration = isCompactCommand ? .seconds(300) : .seconds(120)" in cm
        assert "HermesNextCompactionPolicy.gatewayTimeoutWarning()" in cm
        assert "Compaction confirmation timed out." in compaction_comp
        assert cm.count("guard !hermesNextIsCompacting else {") == 3
        manual = cm.split("func hermesNextCompactSafely()", 1)[1].split("private func executeOnGateway", 1)[0]
        assert "defer {" in manual and "usage.compactionEnded(scope, for: self)" in manual
        assert "try? await self.compactBotChat" not in manual
        assert "let runtime = try await self.ensureRuntime()" in manual
        assert "self.problem(refusal, .backend)" in manual
        assert "surfaceRefusal: false" in manual and "HermesNextCompactionPolicy.panelUncertainWarning()" in manual
        assert "Compaction could not be confirmed." in compaction_comp

        # #98 & #107: one Bot compaction at a time, no retry of uncertain compactions, and `/compact`
        # preserves upstream `start(text: "/compact")` (`ensureRuntime()` + refusal banner).
        assert "struct HermesNextCompactBusy: Error, Sendable {}" in compaction_comp
        # `compactBotChat` owns the flag for Bot chats; normal chats still guard `executeOnGateway`.
        assert manual.count("hermesNextIsCompacting = true") == 1
        assert "error is HermesNextCompactBusy" in manual
        assert "HermesNextCompactionPolicy.refusal4009Message()" in manual
        assert "hermesNextCompactUnavailableReason" in manual
        assert "if hermesNextIsCompacting { throw HermesNextCompactBusy() }" in cm
        assert "defer { hermesNextIsCompacting = false }" in cm
        assert 'case "compress" where isBotChat:' in cm
        assert 'case "compress", "compact" where isBotChat:' not in cm
        compress_case = cm.split('case "compress" where isBotChat:', 1)[1].split('case "retry":', 1)[0]
        assert "guard !hermesNextIsCompacting else {" in compress_case
        assert 'start(text: "/compact", images: [], files: [])' in compress_case
        assert "hermesNextCompactSafely()" not in compress_case
        assert "func hermesNextReportCompactFailure(_ error: any Error) async {" in cm
        assert "HermesNextCompactionPolicy.failureReceipt(for: error)" in cm
        assert "guard bot else {\n                self.hermesNextIsCompacting = true" in cm
        assert ("                    } catch {\n"
                "                        await hermesNextReportCompactFailure(error)\n"
                "                    }\n") in cm
        assert "HermesNextCompactionPolicy.refusal4009Message()" in cm
        assert "This Bot is busy with a reply or a compaction" in compaction_comp
        assert "Compaction could not be confirmed yet. Check Context Usage before trying again." in compaction_comp
        # The compaction never goes back around the send loop.
        compaction = cm.split('if isBotChat, ["/new", "/reset", "/compact", "/compress"].contains(command) {', 1)[1]
        assert "await applyRunSettings(runtime: runtime, roster: roster)" in compaction
        compaction = compaction.split("await applyRunSettings(runtime: runtime, roster: roster)", 1)[0]
        assert "continue sending" not in compaction
        assert "hermesNextReportCompactFailure(error)" in compaction
        # A second compaction command is answered instead of asking Hermes.
        gateway = cm.split("private func executeOnGateway(_ entry: CommandEntry, roster: BotRoster) async {", 1)[1]
        gateway = gateway.split("let requestTimeout", 1)[0]
        assert "isCompactCommand, isBotChat, hermesNextIsCompacting" in gateway
        model = (tmp / "App/HermesNext/HermesNextContextUsage.swift").read_text()
        assert "freshness(for: conversation) == generation" in model
        assert "snapshot.completedCommandCount == completedCommandCount(in: conversation)" in model
        assert "guard usageStore.freshness(for: conversation) == 0 else { return nil }" in model

        cs = (tmp / "App/Views/Chat/ChatScreen.swift").read_text(encoding="utf-8")
        assert "HermesNextChatToolsPresenter(" in cs
        assert "hermesNextNormalChatToolsMenu" in cs
        assert "HermesNextContextUsageRingButton(" in cs
        assert "onOpenMagpie: { hermesNextChatSheet = .magpie(tab: $0) }" in cs
        assert "onOpenMagpieSettings: { hermesNextChatSheet = .magpieSettings }" in cs

        tv = (tmp / "App/Views/Chat/TranscriptView.swift").read_text(encoding="utf-8")
        assert "hermesNextLandOnJumpTarget()" in tv

        for bubble in ("UserBubble.swift", "VoiceMessageViews.swift", "AssistantTurnView.swift"):
            txt = (tmp / "App/Views/Chat" / bubble).read_text(encoding="utf-8")
            assert "hermesNextStartMultiSelect" in txt, f"Missing multi-select hook in {bubble}"

        # Idempotent re-run
        r2 = mod.apply_all(tmp)
        assert r2 == r1, f"Re-run not idempotent: {r2}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_partial_rollback_context_usage_compile_decoupling() -> None:
    """When #70 anchor fails, #71 and #72 still apply and ChatScreen does NOT reference #70 injected methods."""
    tmp = _make_sandbox()
    try:
        cm = tmp / "App/Model/ConversationModel.swift"
        cm.write_text(
            cm.read_text(encoding="utf-8").replace(
                "private func executeOnGateway(",
                "private func executeOnGatewayRenamed(",
            ),
            encoding="utf-8",
        )
        r = mod.apply_all(tmp)
        assert r == {
            "chat_context_usage": False,
            "bot_compact_single_flight": False,
            "chat_questions_outline": True,
            "chat_message_export": True,
        }, f"Unexpected partial report: {r}"

        cs = (tmp / "App/Views/Chat/ChatScreen.swift").read_text(encoding="utf-8")
        assert "hermesNextCompactSafely" not in cs, "ChatScreen must not reference missing #70 method"
        assert "hermesNextCanCompactSafely" not in cs
        assert "contextUsage: false" in cs
        assert "questionsOutline: true" in cs
        assert "messageExport: true" in cs
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_partial_rollback_questions_outline_compile_decoupling() -> None:
    """When #71 anchor fails, #70 and #72 still apply and ChatScreen does NOT reference #71 injected properties."""
    tmp = _make_sandbox()
    try:
        tv = tmp / "App/Views/Chat/TranscriptView.swift"
        tv.write_text(
            tv.read_text(encoding="utf-8").replace(
                "await landOnSearchMatch()",
                "await landOnSearchMatchRenamed()",
            ),
            encoding="utf-8",
        )
        r = mod.apply_all(tmp)
        assert r == {
            "chat_context_usage": True,
            "bot_compact_single_flight": True,
            "chat_questions_outline": False,
            "chat_message_export": True,
        }, f"Unexpected partial report: {r}"

        # ConversationModel must also not have #71 jump target
        cm = (tmp / "App/Model/ConversationModel.swift").read_text(encoding="utf-8")
        assert "hermesNextJumpTarget" not in cm
        cs = (tmp / "App/Views/Chat/ChatScreen.swift").read_text(encoding="utf-8")
        assert "hermesNextJumpTarget" not in cs
        assert "hermesNextJumpNotice" not in cs
        assert "questionsOutline: false" in cs
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_partial_rollback_message_export() -> None:
    """When #72 VoiceMessageBubble anchor fails, UserBubble & AssistantTurnView roll back cleanly."""
    tmp = _make_sandbox()
    try:
        vm = tmp / "App/Views/Chat/VoiceMessageViews.swift"
        vm.write_text(
            vm.read_text(encoding="utf-8").replace(
                "var fill = Theme.surface\n\n    @Environment(\\.clipBackend) private var backend",
                "var fill = Theme.surface\n\n    @Environment(\\.clipBackendRenamed) private var backend",
            ),
            encoding="utf-8",
        )
        r = mod.apply_all(tmp)
        assert r == {
            "chat_context_usage": True,
            "bot_compact_single_flight": True,
            "chat_questions_outline": True,
            "chat_message_export": False,
        }, f"Unexpected partial report: {r}"

        ub = (tmp / "App/Views/Chat/UserBubble.swift").read_text(encoding="utf-8")
        at = (tmp / "App/Views/Chat/AssistantTurnView.swift").read_text(encoding="utf-8")
        assert "hermesNextStartMultiSelect" not in ub
        assert "hermesNextStartMultiSelect" not in at
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_shell_failure_rolls_back_all() -> None:
    """When ChatScreen shell anchor fails, all 3 features roll back completely with zero leftovers."""
    tmp = _make_sandbox()
    try:
        cs = tmp / "App/Views/Chat/ChatScreen.swift"
        cs.write_text(
            cs.read_text(encoding="utf-8").replace(
                "@State private var showsPermissions = false",
                "@State private var showsPermissionsRenamed = false",
            ),
            encoding="utf-8",
        )
        r = mod.apply_all(tmp)
        assert r == {
            "chat_context_usage": False,
            "bot_compact_single_flight": False,
            "chat_questions_outline": False,
            "chat_message_export": False,
        }, f"Expected all False on shell failure, got {r}"

        assert not (tmp / "App/HermesNext/HermesNextChatTools.swift").exists()
        cm = (tmp / "App/Model/ConversationModel.swift").read_text(encoding="utf-8")
        assert "hermesNextCompactSafely" not in cm
        assert "hermesNextJumpTarget" not in cm
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_bot_compact_single_flight_rollback() -> None:
    """When a #98 anchor fails, the whole patch rolls back and the rest keeps applying."""
    tmp = _make_sandbox()
    try:
        cm = tmp / "App/Model/ConversationModel.swift"
        r = mod.apply_all(tmp)
        assert r == {
            "chat_context_usage": True,
            "bot_compact_single_flight": True,
            "chat_questions_outline": True,
            "chat_message_export": True,
        }, f"Unexpected report before rollback: {r}"
        # A second pass is a no-op.
        assert mod.apply_all(tmp) == r

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    tmp = _make_sandbox()
    try:
        cm = tmp / "App/Model/ConversationModel.swift"
        original = cm.read_text(encoding="utf-8")
        # The upstream anchor the single-flight guard inserts into is gone: #98 stays off, the rest
        # still lands, and nothing of the failed patch is left behind.
        cm.write_text(original.replace(
            "        pendingUser = nil\n        apply(.status(String(localized: \"Compacting context…\")))",
            "        pendingUser = nil\n        apply(.statusRenamed(String(localized: \"Compacting context…\")))",
            1,
        ), encoding="utf-8")
        r = mod.apply_all(tmp)
        assert r == {
            "chat_context_usage": True,
            "bot_compact_single_flight": False,
            "chat_questions_outline": True,
            "chat_message_export": True,
        }, f"Unexpected partial report: {r}"
        text = cm.read_text(encoding="utf-8")
        assert "HermesNextCompactBusy" not in text, "a failed #98 patch must not leave any of it"
        assert "hermesNextReportCompactFailure" not in text
        assert 'case "compress", "compact" where isBotChat:' not in text
        assert 'case "compress" where isBotChat:' in text
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_component_invariants() -> None:
    """Static checks on Swift component invariants from #75 and Magpie console."""
    ctx = (REPO / "Customizations/Components/HermesNextContextUsage.swift").read_text(encoding="utf-8")
    assert 'roster.request("session.context_breakdown"' in ctx
    assert "withThrowingTaskGroup" in ctx
    assert "hermesNextEnsureRuntime()" in ctx
    assert "rpcError.code == 4001" in ctx
    assert "HermesNextPureLogic.modelsMatch" in ctx
    prefetch_region = ctx[ctx.index("func prefetchIfNeeded"):ctx.index("func assistantTurnCount")]
    assert "hermesNextEnsureRuntime" not in prefetch_region
    assert "nonisolated struct HermesNextContextBreakdown" in ctx

    exp = (REPO / "Customizations/Components/HermesNextMessageExport.swift").read_text(encoding="utf-8")
    assert "nonisolated struct HermesNextExportDocument: Transferable" in exp
    assert "stripMediaLinesOutsideCodeFences" in exp
    assert "ReplySplitter.readableText(turn.answer)" in exp
    assert "HermesNextExportFormat.allCases" in exp

    magpie = (REPO / "Customizations/Components/HermesNextMagpieConsole.swift").read_text(encoding="utf-8")
    assert "enum HermesNextMagpieTab: String, CaseIterable" in magpie
    assert "final class HermesNextMagpieSettings" in magpie
    assert "timeoutInterval: 10" in magpie
    assert "NSURLErrorCancelled" in magpie
    assert "dismantleUIView" in magpie
    assert "dismantleNSView" in magpie


if __name__ == "__main__":
    test_full_apply_and_idempotency()
    test_partial_rollback_context_usage_compile_decoupling()
    test_partial_rollback_questions_outline_compile_decoupling()
    test_partial_rollback_message_export()
    test_shell_failure_rolls_back_all()
    test_bot_compact_single_flight_rollback()
    test_component_invariants()
    print("All chat tools overlay tests passed.")
