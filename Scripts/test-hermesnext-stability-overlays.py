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

    def test_bot_editor_escape_fix(self):
        rel = "Scripts/apply-hermesnext-customizations.py"
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            self._copy_sources(root, [rel])
            self.assertTrue(overlay.fix_bot_editor_escape(root))
            patched = (root / rel).read_text()
            self.assertNotIn(r'?? \\"Sign-in refused.\\")', patched)
            self.assertIn(r'?? "Sign-in refused.")', patched)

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
            self.assertIn("private var prefersChinese: Bool", team_view)
            self.assertIn("@State private var loadFinished = false", team_view)
            self.assertIn("await store.listSavedTrees()", team_view)
            self.assertIn("await store.loadTree(delegationID: teamID)", team_view)
            self.assertIn("store.backfillFromTranscript(teamID: existing.id)", team_view)
            self.assertIn('conversation.items.count', team_view)
            self.assertIn("协作团队不可用", team_view)
            self.assertIn("个助手在后台期间已完成。", team_view)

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


if __name__ == "__main__":
    unittest.main()
