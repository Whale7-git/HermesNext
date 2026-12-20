#!/usr/bin/env python3
"""Verify HermesNext stability overlays apply cleanly and roll back atomically on anchor mismatch."""
import importlib.util
import pathlib
import shutil
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("stability_overlay", ROOT / "Scripts/apply-hermesnext-stability-overlays.py")
overlay = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(overlay)


class StabilityOverlayTests(unittest.TestCase):
    def _copy_sources(self, dest, relpaths):
        for rel in relpaths:
            dst = dest / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, dst)

    def test_helper_team_dedup_overlay(self):
        rel = "Packages/HermesKit/Sources/HermesKit/Helpers/HelperTracker.swift"
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, [rel])
            self.assertTrue(overlay.apply_helper_team_dedup(root))
            patched = (root / rel).read_text()
            self.assertIn('if delegation != nil, call != nil { openCalls.removeFirst() }', patched)
            self.assertIn('let callTeamIDs = teamOrder.filter', patched)
            self.assertIn('oldTeam.order.removeAll { $0 == id }', patched)
            self.assertIn('if oldTeam.helpers.isEmpty', patched)

    def test_helper_team_dedup_atomic_fallback(self):
        rel = "Packages/HermesKit/Sources/HermesKit/Helpers/HelperTracker.swift"
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, [rel])
            target = root / rel
            mutated = target.read_text().replace("if call != nil { openCalls.removeFirst() }", "if false {}")
            target.write_text(mutated)
            self.assertFalse(overlay.apply_helper_team_dedup(root))
            self.assertEqual(target.read_text(), mutated)

    def test_resting_and_local_items_overlay(self):
        rels = [
            "App/Model/ConversationModel.swift",
            "App/Views/Chat/TranscriptView.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            self.assertTrue(overlay.apply_resting_and_local_items_fix(root))
            model = (root / rels[0]).read_text()
            view = (root / rels[1]).read_text()
            self.assertIn("private var localItemDates: [String: Date] = [:]", model)
            self.assertIn("row.id == anchorID || rowAliases[row.id] == anchorID", model)
            self.assertIn("case .command(let command) = item, case .failed = command.outcome", model)
            self.assertIn("if isResting { isResting = false }", model)
            self.assertNotIn('addReceipt(String(localized: "This chat was resting', model)
            self.assertIn('id: "hermesnext-resting-state"', view)
            self.assertIn("if conversation.isResting, !conversation.isWorking, !conversation.items.isEmpty", view)

    def test_resting_and_local_items_atomic_fallback(self):
        rels = [
            "App/Model/ConversationModel.swift",
            "App/Views/Chat/TranscriptView.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            model_target = root / rels[0]
            view_target = root / rels[1]
            original_model = model_target.read_text()
            mutated_view = view_target.read_text().replace("LostTurn(line: failure.message) == nil", "false")
            view_target.write_text(mutated_view)
            self.assertFalse(overlay.apply_resting_and_local_items_fix(root))
            self.assertEqual(model_target.read_text(), original_model)
            self.assertEqual(view_target.read_text(), mutated_view)

    def test_inspector_team_tab_fix_overlay(self):
        rels = [
            "App/Model/Inspector/InspectorModel.swift",
            "App/Views/Helpers/TeamViews.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            self.assertTrue(overlay.apply_inspector_team_tab_fix(root))
            inspector = (root / rels[0]).read_text()
            team_view = (root / rels[1]).read_text()
            self.assertIn('tab.key.hasPrefix("call-") || tab.key.hasPrefix("team-")', inspector)
            self.assertIn("let lastTeamID = cleaned.last(where: { $0.kind == .team })?.id", inspector)
            self.assertIn("let staleTeamIDs = ownTabs.filter { $0.kind == .team && $0.id != targetID }.map(\\.id)", inspector)
            self.assertIn("return store.team(forCall: String(teamID.dropFirst(5)))", team_view)
            self.assertNotIn("prefersChinese", team_view)
            self.assertIn('String(localized: "Team unavailable")', team_view)
            self.assertIn("@State private var loadFinished = false", team_view)
            self.assertIn("await store.listSavedTrees()", team_view)
            self.assertIn("await store.loadTree(delegationID: teamID)", team_view)
            self.assertIn("store.backfillFromTranscript(teamID: existing.id)", team_view)
            self.assertIn('conversation.items.count', team_view)
            self.assertIn('String(localized: "This helper team is no longer active or has no saved record.")', team_view)
            self.assertIn('String(localized: "1 earlier helper finished while the app was away.")', team_view)

    def test_inspector_team_tab_fix_atomic_fallback(self):
        rels = [
            "App/Model/Inspector/InspectorModel.swift",
            "App/Views/Helpers/TeamViews.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            inspector_target = root / rels[0]
            team_view_target = root / rels[1]
            original_inspector = inspector_target.read_text()
            mutated_view = team_view_target.read_text().replace(".task { await store.loadStatus() }", ".task {}")
            team_view_target.write_text(mutated_view)
            self.assertFalse(overlay.apply_inspector_team_tab_fix(root))
            self.assertEqual(inspector_target.read_text(), original_inspector)
            self.assertEqual(team_view_target.read_text(), mutated_view)

    def test_helper_team_completeness_overlay(self):
        rels = [
            "Packages/HermesKit/Sources/HermesKit/Helpers/HelperTracker.swift",
            "App/Model/HelperStore.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            self.assertTrue(overlay.apply_helper_team_dedup(root))
            self.assertTrue(overlay.apply_helper_team_completeness_fix(root))
            tracker = (root / rels[0]).read_text()
            store = (root / rels[1]).read_text()
            self.assertIn("public static func extractGoals(result: JSONValue?, arguments: JSONValue?) -> [String]", tracker)
            self.assertIn("public static func goalsMatch(_ a: String, _ b: String) -> Bool", tracker)
            self.assertIn("public mutating func backfillFromDelegation(teamID: String, result: JSONValue?, arguments: JSONValue? = nil) -> Bool", tracker)
            self.assertIn("public mutating func backfillFromFinishedHelpers(teamID: String, helpers finished: [FinishedHelper]) -> Bool", tracker)
            self.assertIn('resObj?["results"]', tracker)
            self.assertIn("tree.helpers.count > existing.helpers.count || existing.topLevel.count < existing.total", tracker)
            self.assertIn("private var savedHelperCounts: [String: Int] = [:]", store)
            self.assertIn("func backfillFromTranscript(teamID: String)", store)
            self.assertIn("tool.output.flatMap", store)
            self.assertIn("notice.work.compactMap", store)
            self.assertIn("HelperTracker.goalsMatch", store)
            self.assertIn("entry.count > $0.helpers.count", store)

    def test_helper_team_completeness_atomic_fallback(self):
        rels = [
            "Packages/HermesKit/Sources/HermesKit/Helpers/HelperTracker.swift",
            "App/Model/HelperStore.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            tracker_target = root / rels[0]
            store_target = root / rels[1]
            original_tracker = tracker_target.read_text()
            mutated_store = store_target.read_text().replace("private var saving: Set<String> = []", "private var saving: Set<Int> = []")
            store_target.write_text(mutated_store)
            self.assertFalse(overlay.apply_helper_team_completeness_fix(root))
            self.assertEqual(tracker_target.read_text(), original_tracker)
            self.assertEqual(store_target.read_text(), mutated_store)


    def test_model_settings_fix_overlay(self):
        rels = [
            "App/Model/ConversationModel.swift",
            "App/Views/Composer/ComposerView.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            self.assertTrue(overlay.apply_model_settings_fix(root))
            conv = (root / rels[0]).read_text()
            composer = (root / rels[1]).read_text()
            self.assertIn("reasoningEffort: effectiveEffort?.rawValue", conv)
            self.assertIn("let desiredEffort = effectiveEffort", conv)
            self.assertIn("let wanted = RunSettings(model: model, effort: desiredEffort)", conv)
            self.assertIn("let wireModel: ModelSelection? = model ?? (previous?.model != nil ? defaultSelection : nil)", conv)
            self.assertIn("workspace.rememberModelChoice(conversation.model, effort: $0)", composer)

    def test_model_settings_fix_atomic_fallback(self):
        rels = [
            "App/Model/ConversationModel.swift",
            "App/Views/Composer/ComposerView.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            conv_target = root / rels[0]
            composer_target = root / rels[1]
            original_conv = conv_target.read_text()
            mutated_composer = composer_target.read_text().replace("set: { conversation.reasoningEffort = $0 }", "set: { _ = $0 }")
            composer_target.write_text(mutated_composer)
            self.assertFalse(overlay.apply_model_settings_fix(root))
            self.assertEqual(conv_target.read_text(), original_conv)
            self.assertEqual(composer_target.read_text(), mutated_composer)



    def test_helper_team_unanchored_live_fix_overlay(self):
        rels = [
            "App/Model/HelperStore.swift",
            "Packages/HermesKit/Sources/HermesKit/Helpers/HelperTracker.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            self.assertTrue(overlay.apply_helper_team_dedup(root))
            self.assertTrue(overlay.apply_helper_team_completeness_fix(root))
            self.assertTrue(overlay.apply_helper_team_unanchored_live_fix(root))
            store = (root / rels[0]).read_text()
            tracker = (root / rels[1]).read_text()
            self.assertIn("let isLive: Bool", store)
            self.assertIn("key.isLive && !claimed.contains(key.id)", store)
            self.assertIn("TeamKey(id: $0.id, callID: $0.callID, isLive: $0.isLive)", store)
            self.assertIn("team.helpers.values.compactMap(\\.finishedAt).max()", tracker)

    def test_helper_team_unanchored_live_fix_atomic_fallback(self):
        rels = [
            "App/Model/HelperStore.swift",
            "Packages/HermesKit/Sources/HermesKit/Helpers/HelperTracker.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            store_target = root / rels[0]
            tracker_target = root / rels[1]
            original_store = store_target.read_text()
            mutated_tracker = tracker_target.read_text().replace(
                "if team.isFinished, team.finishedAt == nil { team.finishedAt = now }",
                "if false {}",
            )
            tracker_target.write_text(mutated_tracker)
            self.assertFalse(overlay.apply_helper_team_unanchored_live_fix(root))
            self.assertEqual(store_target.read_text(), original_store)
            self.assertEqual(tracker_target.read_text(), mutated_tracker)

    def test_retryable_turn_error_cleanup_overlay(self):
        rel = "App/Model/ConversationModel.swift"
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, [rel])
            self.assertTrue(overlay.apply_retryable_turn_error_cleanup(root))
            conv = (root / rel).read_text(encoding="utf-8")
            self.assertIn("private var hermesNextTurnErrorAt: Date?", conv)
            self.assertIn('latest.role == "assistant"', conv)
            self.assertIn("latestAt > errorAt", conv)
            self.assertNotIn("if turnError?.canRetry == false { turnError = nil }", conv)

    def test_retryable_turn_error_cleanup_atomic_fallback(self):
        rel = "App/Model/ConversationModel.swift"
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, [rel])
            target = root / rel
            mutated = target.read_text(encoding="utf-8").replace(
                "if turnError?.canRetry == false, heldOver?.endUnheard != true { turnError = nil }",
                "if false {}",
            )
            target.write_text(mutated, encoding="utf-8")
            self.assertFalse(overlay.apply_retryable_turn_error_cleanup(root))
            self.assertEqual(target.read_text(encoding="utf-8"), mutated)

    def test_aside_and_background_stale_fix_overlay(self):
        rels = [
            "App/Model/ConversationModel.swift",
            "App/Views/Chat/FollowUpTranscript.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            self.assertTrue(overlay.apply_aside_and_background_stale_fix(root))
            conv = (root / rels[0]).read_text(encoding="utf-8")
            view = (root / rels[1]).read_text(encoding="utf-8")
            self.assertIn("func dismissBackground(_ record: FollowUpRecord)", conv)
            self.assertIn("private func hermesNextClearPendingSideRuns()", conv)
            self.assertEqual(conv.count("hermesNextClearPendingSideRuns()"), 3)
            self.assertIn("var onDismiss: (() -> Void)? = nil", view)
            self.assertIn("conversation.dismissBackground(record)", view)

    def test_aside_and_background_stale_fix_atomic_fallback(self):
        rels = [
            "App/Model/ConversationModel.swift",
            "App/Views/Chat/FollowUpTranscript.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            conv_target = root / rels[0]
            view_target = root / rels[1]
            original_conv = conv_target.read_text(encoding="utf-8")
            mutated_view = view_target.read_text(encoding="utf-8").replace(
                "BackgroundStartedLine(prompt: record.text)",
                "EmptyView()",
            )
            view_target.write_text(mutated_view, encoding="utf-8")
            self.assertFalse(overlay.apply_aside_and_background_stale_fix(root))
            self.assertEqual(conv_target.read_text(encoding="utf-8"), original_conv)
            self.assertEqual(view_target.read_text(encoding="utf-8"), mutated_view)

    def test_goal_gateway_scope_fix_overlay(self):
        rel = "App/Model/ConversationModel.swift"
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, [rel])
            self.assertTrue(overlay.apply_goal_gateway_scope_fix(root))
            conv = (root / rel).read_text(encoding="utf-8")
            self.assertIn("private var hermesNextGoalStorageKey: String?", conv)
            self.assertIn("hermesNextLoadGoal(gatewayID: workspace.id, stableKey: key, allowLegacyFallback: true)", conv)
            self.assertIn('hermesNextLoadGoal(gatewayID: roster.botID, stableKey: "bot:\(botName)", allowLegacyFallback: false)', conv)
            self.assertIn("hermesNextLoadGoal(gatewayID: roster.botID, stableKey: key, allowLegacyFallback: false)", conv)

    def test_goal_gateway_scope_fix_atomic_fallback(self):
        rel = "App/Model/ConversationModel.swift"
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, [rel])
            target = root / rel
            mutated = target.read_text(encoding="utf-8").replace(
                'self.goal = UserDefaults.standard.string(forKey: "goal.bot:\(botName)")',
                'self.goal = nil',
            )
            target.write_text(mutated, encoding="utf-8")
            self.assertFalse(overlay.apply_goal_gateway_scope_fix(root))
            self.assertEqual(target.read_text(encoding="utf-8"), mutated)

    def test_helper_store_session_reset_fix_overlay(self):
        rels = [
            "Packages/HermesKit/Sources/HermesKit/Helpers/HelperTracker.swift",
            "App/Model/HelperStore.swift",
            "App/Model/ConversationModel.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            self.assertTrue(overlay.apply_helper_team_dedup(root))
            self.assertTrue(overlay.apply_helper_team_completeness_fix(root))
            self.assertTrue(overlay.apply_helper_team_unanchored_live_fix(root))
            self.assertTrue(overlay.apply_helper_store_session_reset_fix(root))
            store = (root / rels[1]).read_text(encoding="utf-8")
            conv = (root / rels[2]).read_text(encoding="utf-8")
            self.assertIn("teamKeys.last(where: { tracker.team(id: $0.id)?.isLive == true })?.id", store)
            self.assertIn("func resetForSessionChange()", store)
            self.assertEqual(conv.count("helperStore?.resetForSessionChange()"), 2)

    def test_helper_store_session_reset_fix_atomic_fallback(self):
        rels = [
            "App/Model/HelperStore.swift",
            "App/Model/ConversationModel.swift",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, rels)
            store_target = root / rels[0]
            conv_target = root / rels[1]
            original_store = store_target.read_text(encoding="utf-8")
            mutated_conv = conv_target.read_text(encoding="utf-8").replace(
                "if let cacheKey { await TranscriptCache.removeNow(cacheKey) }",
                "if false {}",
            )
            conv_target.write_text(mutated_conv, encoding="utf-8")
            self.assertFalse(overlay.apply_helper_store_session_reset_fix(root))
            self.assertEqual(store_target.read_text(encoding="utf-8"), original_store)
            self.assertEqual(conv_target.read_text(encoding="utf-8"), mutated_conv)


    def test_push_apns_reregister_fix_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            dst = root / "Push/App/PushCenter.swift"
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / "Push/App/PushCenter.swift", dst)
            self.assertTrue(overlay.apply_push_apns_reregister_fix(root))
            text = dst.read_text(encoding="utf-8")
            self.assertIn("if canNotify, deviceToken == nil", text)
            self.assertIn("UIApplication.shared.registerForRemoteNotifications()", text)
            dst.write_text("// drifted\n", encoding="utf-8")
            self.assertFalse(overlay.apply_push_apns_reregister_fix(root))
            self.assertEqual(dst.read_text(encoding="utf-8"), "// drifted\n")

    def test_push_duplicate_gateway_guard_and_rollback(self):
        rels = [
            "App/Model/AppModel.swift",
            "Packages/HermesKit/Sources/HermesPush/PushShared.swift",
            "Push/App/PushCenter.swift",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for rel in rels:
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / rel, dst)
            self.assertTrue(overlay.apply_push_duplicate_gateway_guard(root))
            self.assertIn("hermesNextNormalizedGatewayURL", (root / "App/Model/AppModel.swift").read_text(encoding="utf-8"))
            self.assertIn("activeAppIDs: Set<UUID>? = nil", (root / "Packages/HermesKit/Sources/HermesPush/PushShared.swift").read_text(encoding="utf-8"))
            self.assertIn("activeAppIDs: model.map", (root / "Push/App/PushCenter.swift").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for rel in rels:
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / rel, dst)
            orig_app = (root / "App/Model/AppModel.swift").read_text(encoding="utf-8")
            (root / "Push/App/PushCenter.swift").write_text("// drifted\n", encoding="utf-8")
            self.assertFalse(overlay.apply_push_duplicate_gateway_guard(root))
            self.assertEqual((root / "App/Model/AppModel.swift").read_text(encoding="utf-8"), orig_app)

    def test_push_widget_and_away_hardening_and_rollback(self):
        rels = [
            "Push/Widgets/HermesWidgets.swift",
            "Push/App/PushCenter.swift",
            "Push/App/PushCenter+Conversations.swift",
            "Push/App/PushResponder.swift",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for rel in rels:
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / rel, dst)
            self.assertTrue(overlay.apply_push_widget_and_away_hardening(root))
            self.assertIn("let fresh = PushShared.current.keys(for: gateway)", (root / "Push/Widgets/HermesWidgets.swift").read_text(encoding="utf-8"))
            pc = (root / "Push/App/PushCenter.swift").read_text(encoding="utf-8")
            self.assertIn("let pending: [Task<(UUID, AppPushClient.PresenceAnswer)?, Never>] = onlineTargets.map", pc)
            self.assertIn("func removeDelivered(requests ids: Set<String>, gateway: String? = nil) async", pc)
            self.assertIn("gateway: notice.gateway?.id", pc)
            self.assertIn("gateway: gw", (root / "Push/App/PushCenter+Conversations.swift").read_text(encoding="utf-8"))
            self.assertIn("gateway: installation", (root / "Push/App/PushResponder.swift").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for rel in rels:
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / rel, dst)
            orig_widget = (root / "Push/Widgets/HermesWidgets.swift").read_text(encoding="utf-8")
            (root / "Push/App/PushResponder.swift").write_text("// drifted\n", encoding="utf-8")
            self.assertFalse(overlay.apply_push_widget_and_away_hardening(root))
            self.assertEqual((root / "Push/Widgets/HermesWidgets.swift").read_text(encoding="utf-8"), orig_widget)

    def test_chat_storage_gateway_scope_fix_and_rollback(self):
        rels = [
            "App/Model/ConversationModel.swift",
            "App/Views/Chat/TranscriptView.swift",
            "App/Model/AppModel.swift",
            "App/Model/FollowUps.swift",
            "App/Model/BotWorkspace.swift",
            "App/Model/BotRoster.swift",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for rel in rels:
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / rel, dst)
            self.assertTrue(overlay.apply_chat_storage_gateway_scope_fix(root))
            cm = (root / "App/Model/ConversationModel.swift").read_text(encoding="utf-8")
            self.assertIn("hermesNextPartsStorageKey", cm)
            self.assertIn("var hermesNextQuoteChatKey: String?", cm)
            self.assertIn("hermesNextForgetScopedStorage()", cm)
            self.assertIn("processes.cleared.\(gatewayID.uuidString).\(base)", cm)
            self.assertEqual(cm.count('if !isBotChat { UserDefaults.standard.removeObject(forKey: "parts.\(stableKey)") }'), 2)
            self.assertIn("chat: conversation.hermesNextQuoteChatKey", (root / "App/Views/Chat/TranscriptView.swift").read_text(encoding="utf-8"))
            am = (root / "App/Model/AppModel.swift").read_text(encoding="utf-8")
            self.assertIn("hermesNextGatewayPrefixes", am)
            self.assertIn("FollowUpQueueStore.hermesNextRemoveAll(gateway: botID)", am)
            self.assertIn("static func hermesNextRemoveAll(gateway: UUID)", (root / "App/Model/FollowUps.swift").read_text(encoding="utf-8"))
            self.assertIn("HermesNextQueueStorage.forgetChatStorage(gatewayID: bot.id, stableKey: session.stableID)", (root / "App/Model/BotWorkspace.swift").read_text(encoding="utf-8"))
            self.assertIn("HermesNextQueueStorage.forgetBotOtherChatStorage(gatewayID: botID, key: key)", (root / "App/Model/BotRoster.swift").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for rel in rels:
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / rel, dst)
            orig_cm = (root / "App/Model/ConversationModel.swift").read_text(encoding="utf-8")
            (root / "App/Model/AppModel.swift").write_text("// drifted\n", encoding="utf-8")
            self.assertFalse(overlay.apply_chat_storage_gateway_scope_fix(root))
            self.assertEqual((root / "App/Model/ConversationModel.swift").read_text(encoding="utf-8"), orig_cm)



    def test_settled_question_missing_anchor_fix_applies_atomically(self):
        import sys as _sys
        from pathlib import Path as _Path
        _sys.path.insert(0, str(_Path(__file__).resolve().parent))
        from hermesnext_customizations.stability_conversation import apply_resting_and_local_items_fix
        from hermesnext_customizations.stability_settled_question import apply_settled_question_missing_anchor_fix
        repo_root = _Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = _Path(tmp)
            for rel in (
                "Packages/HermesKit/Sources/HermesKit/Transcript/SettledQuestion.swift",
                "App/Model/ConversationModel.swift",
                "App/Views/Chat/TranscriptView.swift",
            ):
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(repo_root / rel, dst)
            # Run resting_and_local_items_fix first (mirrors prepare-hermesnext.py order)
            self.assertTrue(apply_resting_and_local_items_fix(root))
            self.assertTrue(apply_settled_question_missing_anchor_fix(root))
            sq = (root / "Packages/HermesKit/Sources/HermesKit/Transcript/SettledQuestion.swift").read_text(encoding="utf-8")
            cm = (root / "App/Model/ConversationModel.swift").read_text(encoding="utf-8")
            self.assertIn("guard let resolved = items.firstIndex(where: { $0.id == after }) else {", sq)
            self.assertIn("if !hasEarlierMessages {", cm)
            self.assertIn("QuestionPlacement.place(resolvedQuestions, in: merged)", cm)
            # Re-applying is cleanly rejected (non-idempotent anchor check)
            self.assertFalse(apply_settled_question_missing_anchor_fix(root))


if __name__ == "__main__":
    unittest.main()
