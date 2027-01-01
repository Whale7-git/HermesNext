#!/usr/bin/env python3
"""Unit tests for HermesNext build-time UX overlays."""
import importlib.util
import pathlib
import contextlib
import io
import shutil
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("ux_overlays", ROOT / "Scripts/apply-hermesnext-ux-overlays.py")
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


def _copy_files(dst_root, rel_paths):
    for rel in rel_paths:
        dst = dst_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text((ROOT / rel).read_text())


class UXOverlayTests(unittest.TestCase):
    def test_apps_and_tools_cancel_fix_and_atomic_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _copy_files(root, ["App/Model/AppsAndToolsModel.swift"])

            self.assertTrue(MOD.apply_apps_and_tools_cancel_fix(root))
            patched = (root / "App/Model/AppsAndToolsModel.swift").read_text()
            self.assertEqual(patched.count("catch is CancellationError"), 8)

            target = root / "App/Model/AppsAndToolsModel.swift"
            target.write_text("final class AppsAndToolsModel {}\n")
            self.assertFalse(MOD.apply_apps_and_tools_cancel_fix(root))
            self.assertEqual(target.read_text(), "final class AppsAndToolsModel {}\n")

    def test_relative_time_localization_and_atomic_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _copy_files(root, ["App/Support/Formatting.swift"])

            self.assertTrue(MOD.apply_relative_time_localization(root))
            patched = (root / "App/Support/Formatting.swift").read_text()
            self.assertIn('String(localized: "\\(Int(interval / 60))m")', patched)
            self.assertIn('String(localized: "\\(Int(interval / 3600))h")', patched)

            target = root / "App/Support/Formatting.swift"
            target.write_text("enum Formatting {}\n")
            self.assertFalse(MOD.apply_relative_time_localization(root))
            self.assertEqual(target.read_text(), "enum Formatting {}\n")

    def test_session_branch_omit_messages_fix_idempotent_and_atomic_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _copy_files(root, ["App/Model/ConversationModel.swift"])
            target = root / "App/Model/ConversationModel.swift"

            # Positive injection
            self.assertTrue(MOD.apply_session_branch_omit_messages_fix(root))
            patched = target.read_text()
            branch_call = patched.split('roster.request("session.branch", [', 1)[1].split("])", 1)[0]
            self.assertNotIn("omit_messages", branch_call)
            self.assertIn('"session_id": .string(runtime)', branch_call)
            self.assertIn('"count": .number(Double(count))', branch_call)
            self.assertIn('"idempotency_key": .string(UUID().uuidString)', branch_call)
            # Other omit_messages uses (e.g. session.resume) stay untouched
            self.assertIn('"omit_messages": .bool(true)', patched)

            # Idempotent on second run
            stderr_buf = io.StringIO()
            with contextlib.redirect_stderr(stderr_buf):
                self.assertTrue(MOD.apply_session_branch_omit_messages_fix(root))
            self.assertEqual(target.read_text(), patched)
            self.assertEqual(stderr_buf.getvalue(), "")

            # Atomic rollback + warning on anchor mismatch
            target.write_text("final class ConversationModel {}\n")
            stderr_buf = io.StringIO()
            with contextlib.redirect_stderr(stderr_buf):
                self.assertFalse(MOD.apply_session_branch_omit_messages_fix(root))
            self.assertEqual(target.read_text(), "final class ConversationModel {}\n")
            self.assertIn("::warning::HermesNext UX overlay:", stderr_buf.getvalue())

    def test_composer_attachment_send_race_and_atomic_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            files = ["App/Model/ConversationModel.swift", "App/Views/Composer/ComposerView.swift", "App/Views/Composer/PillTextView.swift"]
            _copy_files(root, files)

            self.assertTrue(MOD.apply_composer_attachment_send_race(root))
            conv = (root / "App/Model/ConversationModel.swift").read_text()
            comp = (root / "App/Views/Composer/ComposerView.swift").read_text()
            self.assertIn("private(set) var pendingAttachmentLoads = 0", conv)
            self.assertIn("guard pendingAttachmentLoads > 0 else { return false }", conv)
            self.assertEqual(conv.count("if deferSendWhileAttachmentsLoad("), 2)
            self.assertIn("pendingCount: conversation.pendingAttachmentLoads", comp)
            self.assertIn("conversation.attachments.count + conversation.pendingAttachmentLoads", comp)
            self.assertEqual(comp.count("await begun.value"), 2)
            self.assertGreaterEqual(comp.count("beginAttachmentLoad("), 7)
            self.assertGreaterEqual(comp.count("endAttachmentLoad("), 7)
            pill = (root / "App/Views/Composer/PillTextView.swift").read_text()
            paste = pill[pill.index("guard let finish = pasteFiles?(files.count)"):]
            self.assertLess(paste.index("pasteFiles?(files.count)"), paste.index("await PastedFiles.copy(files)"))
            self.assertIn("defer { pasted.remove() }", paste)
            self.assertIn("guard !Task.isCancelled, urls.count == count", comp)
            self.assertIn("defer { owner.endAttachmentLoad(count: count) }", comp)
            self.assertIn("let owner = conversation", comp)

            # Atomic rollback if second file fails
            _copy_files(root, files)
            orig_conv = (root / "App/Model/ConversationModel.swift").read_text()
            (root / "App/Views/Composer/ComposerView.swift").write_text("struct ComposerView {}\n")
            self.assertFalse(MOD.apply_composer_attachment_send_race(root))
            self.assertEqual((root / "App/Model/ConversationModel.swift").read_text(), orig_conv)

    def test_edit_queued_draft_restore_and_atomic_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _copy_files(root, ["App/Model/ConversationModel.swift"])

            self.assertTrue(MOD.apply_edit_queued_draft_restore(root))
            conv = (root / "App/Model/ConversationModel.swift").read_text()
            if "private var stashedDraft: ComposerDraft<ImageAttachment, FileAttachment>?" in conv:
                self.assertIn("composerDraft = stashed.restored(beside: replyingTo)", conv)
            else:
                self.assertIn("attachments: [ImageAttachment], files: [FileAttachment], skills: [String]", conv)
                self.assertIn("attachments = stashed.attachments", conv)
                self.assertIn("files = stashed.files", conv)
                self.assertIn("skills = stashed.skills", conv)

            target = root / "App/Model/ConversationModel.swift"
            target.write_text("final class ConversationModel {}\n")
            self.assertFalse(MOD.apply_edit_queued_draft_restore(root))
            self.assertEqual(target.read_text(), "final class ConversationModel {}\n")

    def test_gateway_scoped_queue_key_and_persist_queue_paused_compose_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            files = [
                "App/Model/ConversationModel.swift",
                "App/Model/BotWorkspace.swift",
                "Customizations/Components/HermesNextComposerQueueHelpers.swift",
            ]
            _copy_files(root, files)

            self.assertTrue(MOD.apply_gateway_scoped_queue_key(root))
            self.assertTrue(MOD.apply_persist_queue_paused(root))

            conv = (root / "App/Model/ConversationModel.swift").read_text()
            ws = (root / "App/Model/BotWorkspace.swift").read_text()
            helper = (root / "App/HermesNext/HermesNextComposerQueueHelpers.swift").read_text()
            self.assertIn("static func scopedQueueKey(gatewayID: UUID?, stableKey: String) -> String", conv)
            self.assertIn("Self.scopedQueueKey(gatewayID: workspace?.id, stableKey: stableKey)", conv)
            self.assertIn("HermesNextQueueStorage.loadAndMigrate(", conv)
            self.assertIn("HermesNextQueueStorage.loadPaused(key: key)", conv)
            self.assertIn("ConversationModel.scopedQueueKey(gatewayID: bot.id, stableKey: session.stableID)", ws)
            self.assertIn("hermesnext.queuePaused.", helper)
            self.assertIn("hermesnext.queuePaused.gw-", ws)
            # #129: other-bot-chat convenience init must reload/reset queuePaused from otherQueueKey
            other_init = conv.split("convenience init(roster: BotRoster, botName: String, chatID: String?, workspace: BotWorkspace?)", 1)[1].split("    }", 1)[0]
            self.assertIn('let otherQueueKey = "bot-\\(roster.botID.uuidString)-\\(key)"', other_init)
            self.assertIn("queuePaused = queue.isEmpty ? false : Self.loadQueuePaused(key: otherQueueKey)", other_init)

    def test_queue_store_safe_write_and_atomic_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _copy_files(root, ["App/Model/FollowUps.swift"])

            self.assertTrue(MOD.apply_queue_store_safe_write(root))
            patched = (root / "App/Model/FollowUps.swift").read_text()
            self.assertIn("try blob.data.write(to: url, options: .atomic)", patched)
            self.assertIn("try data.write(to: folder.appending(path: \"queue.json\"), options: .atomic)", patched)
            self.assertIn("only pruned after blobs and queue.json commit cleanly", patched)

            target = root / "App/Model/FollowUps.swift"
            target.write_text("enum FollowUpQueueStore {}\n")
            self.assertFalse(MOD.apply_queue_store_safe_write(root))
            self.assertEqual(target.read_text(), "enum FollowUpQueueStore {}\n")

    def test_bot_image_ownership_and_atomic_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _copy_files(root, [
                "App/Model/ConversationModel.swift",
                "App/Model/ImageAttachment.swift",
                "Customizations/Components/HermesNextImageOwnership.swift",
            ])

            self.assertTrue(MOD.apply_bot_image_ownership(root))
            store = (root / "App/Model/ImageAttachment.swift").read_text()
            conv = (root / "App/Model/ConversationModel.swift").read_text()
            component = root / "App/HermesNext/HermesNextImageOwnership.swift"
            self.assertTrue(component.is_file(), "resolver component must be copied")

            # The store keeps each send's row and answers per group, not per "nth message".
            self.assertIn("struct Group: Codable, Equatable, Sendable {", store)
            self.assertIn("var id: String", store)
            self.assertIn("Group(id: UUID().uuidString, names: names, text: text, row: nil)", store)
            self.assertIn("struct Stored: Codable, Sendable {", store)
            # A normal chat keeps the order-based lookup it had.
            self.assertIn("func images(conversation: String, text: String, occurrence: Int) -> [ImageAttachment] {", store)
            self.assertIn("func remember(_ images: [ImageAttachment], conversation: String, text: String, submission: String? = nil) -> String?", store)
            self.assertIn("func bind(submission: String, row: Int) {", store)
            self.assertIn("func groups(conversation: String) -> [HermesNextImageGroup] {", store)
            self.assertIn("func slots(of token: String) -> [Slot] {", store)
            self.assertIn("func slots(conversation: String, text: String, occurrence: Int) -> [Slot] {", store)
            self.assertIn("func noteHighRow(_ row: Int, conversation: String) {", store)
            self.assertNotIn("occurrence: Int) -> [Slot] {\n        loadIfNeeded()\n        guard let sets = index[Self.key(conversation: conversation, text: text)], occurrence < sets.count else { return [] }\n        return slots(of: sets[occurrence].id)", store.replace("return slots(of: sets[occurrence].id)", "return []"))

            # The chat resolves through the resolver, keeps photos under the message's own id, and
            # binds the row Hermes names.
            self.assertIn("private func imageClaims(_ items: [TranscriptItem]) -> [(entryID: String, token: String)] {", conv)
            self.assertIn("guard isBotChat, let store = workspace?.imageStore, let key = stableKey else { return [] }", conv)
            self.assertIn("if isBotChat, entry.imagePlaceholderCount > images.count {", conv)
            self.assertIn("store.noteHighRow(rawMessages.compactMap(\\.id).max() ?? 0, conversation: key)", conv)
            self.assertIn("HermesNextImageOwnership.claims(rows: rows, groups: store.groups(conversation: key))", conv)
            self.assertIn("workspace?.imageStore.remember(images, conversation: key, text: text, submission: id.uuidString)", conv)
            self.assertIn("workspace?.imageStore.bind(submission: messageID.uuidString, row: row)", conv)
            self.assertIn("workspace?.imageStore.bind(submission: item.id.uuidString, row: row)", conv)
            self.assertIn("func sendAgain(_ entry: UserEntry) {\n        let images = images(for: entry)", conv)
            self.assertIn("can't be confirmed on this device", conv)
            # Nothing may call the store's old, order-based lookups.
            self.assertIn("store.images(conversation: key, text: entry.text, occurrence: occurrence)", conv)
            self.assertIn("store.slots(conversation: key, text: entry.text, occurrence: occurrence)", conv)
            self.assertEqual(conv.count("store.noteHighRow("), 1)

            # Atomic rollback: one changed anchor leaves both files and the components untouched.
            _copy_files(root, ["App/Model/ConversationModel.swift", "App/Model/ImageAttachment.swift"])
            component.unlink()
            before = (root / "App/Model/ConversationModel.swift").read_text()
            model = root / "App/Model/ConversationModel.swift"
            model.write_text(before.replace("private func resolveImages(in items: [TranscriptItem]) {",
                                            "private func resolveImagesRenamed(in items: [TranscriptItem]) {", 1))
            changed = model.read_text()
            self.assertFalse(MOD.apply_bot_image_ownership(root))
            self.assertEqual(model.read_text(), changed)
            self.assertNotIn("struct Group: Codable", (root / "App/Model/ImageAttachment.swift").read_text())
            self.assertFalse(component.exists(), "a failed patch must not leave the component")

    def test_bot_image_ownership_resolver_rules(self):
        """#97: a Bot row shows a group only when a receipt bound it (mirror of HermesNextImageOwnership.claims)."""

        def claims(rows, groups):
            resolved, used = {}, set()
            for row in rows:
                if row["row"] is None:
                    continue
                for group in groups:
                    if group["row"] == row["row"] and group["token"] not in used and group["count"] == row["count"]:
                        resolved[row["entryID"]] = group["token"]
                        used.add(group["token"])
                        break
            return resolved

        def row(entry, count, text="", row_id=None):
            return {"entryID": entry, "text": text, "count": count, "row": row_id}

        def group(token, count, text="", row_id=None):
            return {"token": token, "text": text, "count": count, "row": row_id}

        # The reviewer's counterexample: this device only kept A (one photo, no words) and another
        # device sent B (one photo, no words) which the chat now shows. Nothing ties A to B's row, so
        # B's bubble shows no photo — never A, and Send Again has nothing wrong to send.
        self.assertEqual(claims([row("m12", 1, row_id=12)], [group("A", 1)]), {})
        # Same words, same count, two kept groups: still nothing to decide with.
        self.assertEqual(claims([row("m11", 1, row_id=11), row("m12", 1, row_id=12)],
                                [group("A", 1), group("B", 1)]), {})
        # An empty caption and one photo on both sides is exactly the reported case: no guess.
        self.assertEqual(claims([row("m11", 2, row_id=11)], [group("A", 1), group("BC", 2)]), {})

        # A receipt's row is decisive, whatever the words, the order or the page.
        self.assertEqual(claims([row("m11", 1, row_id=11), row("m12", 1, row_id=12)],
                                [group("A", 1, row_id=12), group("B", 1, row_id=11)]),
                         {"m11": "B", "m12": "A"})
        # The photos the row Hermes named, even when the older message isn't loaded.
        self.assertEqual(claims([row("m11", 2, row_id=11)], [group("A", 1, row_id=10), group("BC", 2, row_id=11)]),
                         {"m11": "BC"})

        # A bound row whose photo count disagrees with the stored row is never shown.
        self.assertEqual(claims([row("m22", 2, row_id=22)], [group("X", 1, row_id=22)]), {})
        # After a compaction rewrote the row ids the store forgets its bindings, so the group no
        # longer claims the row that now wears its old id.
        self.assertEqual(claims([row("m5", 2, row_id=5)], [group("A", 2, row_id=5)]), {"m5": "A"})
        self.assertEqual(claims([row("m5", 2, row_id=5)], [group("A", 2)]), {})

        # The Swift resolver carries these rules and nothing else.
        swift = (ROOT / "Customizations/Components/HermesNextImageOwnership.swift").read_text()
        self.assertIn("guard group.count == row.count else { continue }", swift)
        self.assertIn("static func rowID(ofEvent entryID: String) -> Int? {", swift)
        for guess in ("possible.count == 1", "waiting.count == candidates.count", "zip(waiting, candidates)"):
            self.assertNotIn(guess, swift, f"the resolver must not guess by order or count: {guess}")
        store = (ROOT / "Scripts/hermesnext_customizations/image_ownership.py").read_text()
        self.assertIn("if isBotChat", store)
        self.assertIn("occurrence: occurrence", store)

    def test_plugin_survey_resilience_and_atomic_rollback(self):
        rel_files = [
            "Packages/HermesKit/Sources/HermesKit/Plugins/AppPlugins.swift",
            "App/Model/AppPluginsModel.swift",
            "App/Views/Plugins/PluginProfilesView.swift",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _copy_files(root, rel_files)
            self.assertTrue(MOD.apply_plugin_survey_resilience(root))

            app_plugins = (root / rel_files[0]).read_text()
            self.assertIn("hermesNextIsConnectionDrop", app_plugins)
            self.assertIn("hermesNextReadIncremental", app_plugins)
            self.assertIn("if Self.hermesNextIsConnectionDrop(error)", app_plugins)

            model = (root / rel_files[1]).read_text()
            self.assertIn("struct HermesNextCheckProgress", model)
            self.assertIn("func check(profiles targetProfiles: Set<String>? = nil) async", model)
            self.assertIn("hermesNextReconnectRetries < 3", model)
            self.assertIn("await self?.check(profiles: retryTargets)", model)
            self.assertIn("hermesNextCheckingProfiles", model)
            self.assertIn("hermesNextFinishWorkAndDrainReconnect", model)
            self.assertIn("subtracting(failedProfiles)", model)
            self.assertIn("hermesNextMissingProfilesForResume", model)

            view = (root / rel_files[2]).read_text()
            self.assertIn("if let progress = model.hermesNextCheckProgress", view)
            self.assertIn("Task { await model.check(profiles: profiles.isEmpty ? nil : profiles) }", view)
            self.assertIn(".disabled(model.isBusy || !model.isOnline)", view)

        # Anchor mismatch in PluginProfilesView must roll back all 3 files atomically
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _copy_files(root, rel_files)
            orig_plugins = (root / rel_files[0]).read_text()
            orig_model = (root / rel_files[1]).read_text()
            (root / rel_files[2]).write_text("struct PluginProfilesView {}\n")
            self.assertFalse(MOD.apply_plugin_survey_resilience(root))
            self.assertEqual((root / rel_files[0]).read_text(), orig_plugins)
            self.assertEqual((root / rel_files[1]).read_text(), orig_model)

    def test_all_ux_overlays_apply_together(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _copy_files(root, [
                "App/Model/AppsAndToolsModel.swift",
                "App/Support/Formatting.swift",
                "App/Model/ConversationModel.swift",
                "App/Model/ImageAttachment.swift",
                "App/Model/FileAttachment.swift",
                "App/Model/InboxList.swift",
                "App/Views/Composer/ComposerView.swift",
                "App/Views/Composer/PillTextView.swift",
                "App/Views/Markdown/CodeBlockView.swift",
                "App/Model/BotWorkspace.swift",
                "App/Model/FollowUps.swift",
                "Customizations/Components/HermesNextImageOwnership.swift",
                "Customizations/Components/HermesNextForwardedQueue.swift",
                "Customizations/Components/HermesNextComposerQueueHelpers.swift",
                "Customizations/Components/HermesNextPhotoVideoAttachment.swift",
                "Packages/HermesKit/Sources/HermesKit/Plugins/AppPlugins.swift",
                "App/Model/AppPluginsModel.swift",
                "App/Views/Plugins/PluginProfilesView.swift",
            ])
            if (ROOT / "UITests/ToolbarButtonsUITests.swift").is_file():
                _copy_files(root, ["UITests/ToolbarButtonsUITests.swift"])
            result = MOD.apply(root)
            self.assertEqual(len(result), 16)
            self.assertTrue(result["plugin_survey_resilience"])
            self.assertTrue(result["bot_chat_title_uitest_fix"])
            if (root / "UITests/ToolbarButtonsUITests.swift").is_file():
                uitest = (root / "UITests/ToolbarButtonsUITests.swift").read_text()
                self.assertIn('buttons["Edit Bot…"]', uitest)
            self.assertTrue(result["session_branch_omit_messages_fix"])
            self.assertTrue(all(result.values()), f"Expected all UX overlays to pass: {result}")
            conv = (root / "App/Model/ConversationModel.swift").read_text()
            self.assertIn("cancelDeferredSend()", conv)
            branch_call = conv.split('roster.request("session.branch", [', 1)[1].split("])", 1)[0]
            self.assertNotIn("omit_messages", branch_call)
            self.assertIn("let draftSnapshot = draft", conv)
            self.assertIn("HermesNextQueueStorage.loadAndMigrate(", conv)
            queue_helpers = (root / "App/HermesNext/HermesNextComposerQueueHelpers.swift").read_text()
            self.assertIn("let legacyQueue = FollowUpQueueStore.load(key: stableKey)", queue_helpers)
            migration = conv.split("private func waitingChatCreated", 1)[1].split("private func waitingChatLeft", 1)[0]
            self.assertLess(migration.index("stageWaitingMigration"), migration.index("guard workspace.keepWaiting"))
            self.assertLess(migration.index("guard workspace.keepWaiting"), migration.index("save([], key: before)"))
            self.assertEqual(conv.count("try waitingChatLeft()"), 2)
            ws = (root / "App/Model/BotWorkspace.swift").read_text().split("private func restoreWaitingChats", 1)[1]
            self.assertLess(ws.index("guard WaitingChatStore.save(merged"), ws.index("for key in oldKeysAfterCommit"))
            self.assertIn("waitingChats += SavedChatsMerge.joining(kept, current: waitingChats)", ws)
            self.assertNotIn("!current.contains", ws)
            self.assertLess(ws.index("for key in oldKeysAfterCommit"), ws.index("conversation.sendWaiting(message)"))
            store = (root / "App/Model/FollowUps.swift").read_text()
            self.assertIn("samePayload($0.0.message, $0.1.message)", store)
            self.assertIn("verifiedMigrationRead", store)
            img_store = (root / "App/Model/ImageAttachment.swift").read_text()
            self.assertIn("nonisolated struct Group: Codable, Equatable, Sendable", img_store)
            self.assertIn("nonisolated struct Stored: Codable, Sendable", img_store)
            self.assertIn("let encodedIndex = try? JSONEncoder().encode(", img_store)
            self.assertIn("hermesNextForwarded = HermesNextForwardedQueue<QueuedFollowUp>()", conv)
            self.assertIn("hermesNextForwarded.markPendingConfirmation()", conv)
            resume = conv.split("private func applyResumeSnapshot(", 1)[1].split("switch VoiceHeldTurnCoordinator.planAttach(", 1)[0]
            self.assertIn("hermesNextForwarded.markPendingConfirmation()", resume)
            self.assertIn("if case .queuedOnGateway(let admissionID) = outcome, repurposed?.heldToken == nil", conv)
            self.assertIn("holdOnGateway(item.line, item: item, voiceRedirectToken: repurposed?.heldToken)", conv)
            self.assertIn("$0.kind == .fromQueue", conv)
            self.assertIn("hermesNextForwarded.applyPendingSubmissions(in: event.payload)", conv)
            self.assertIn("hermesNextForwarded.reconcile(stored: messages)", conv)
            self.assertTrue((root / "App/HermesNext/HermesNextForwardedQueue.swift").is_file())
            self.assertTrue((root / "App/HermesNext/HermesNextPhotoVideoAttachment.swift").is_file())
            composer = (root / "App/Views/Composer/ComposerView.swift").read_text()
            self.assertIn("matching: .any(of: [.images, .videos])", composer)
            self.assertIn("await conversation.attachPhotoPickerItem(item)", composer)




    def test_persist_inbox_show_applies_and_restores(self):
        import sys as _sys
        from pathlib import Path as _Path
        _sys.path.insert(0, str(_Path(__file__).resolve().parent))
        from hermesnext_customizations.ux_misc import apply_persist_inbox_show
        repo_root = _Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = _Path(tmp)
            for rel in ("App/Model/InboxList.swift", "App/Model/BotWorkspace.swift"):
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(repo_root / rel, dst)
            self.assertTrue(apply_persist_inbox_show(root))
            inbox = (root / "App/Model/InboxList.swift").read_text(encoding="utf-8")
            ws = (root / "App/Model/BotWorkspace.swift").read_text(encoding="utf-8")
            if "InboxFilterPreferences.save(show: inboxShow, gatewayID: id)" not in ws:
                self.assertIn('static let savedKey = "hermesnext.inbox.show"', inbox)
                self.assertIn("return restored()", inbox)
                self.assertIn("UserDefaults.standard.set(inboxShow.rawValue, forKey: InboxShow.savedKey)", ws)

    def test_code_block_wrap_toggle_applies_cleanly(self):
        import sys as _sys
        from pathlib import Path as _Path
        _sys.path.insert(0, str(_Path(__file__).resolve().parent))
        from hermesnext_customizations.ux_misc import apply_code_block_wrap_toggle
        repo_root = _Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = _Path(tmp)
            rel = "App/Views/Markdown/CodeBlockView.swift"
            dst = root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(repo_root / rel, dst)
            self.assertTrue(apply_code_block_wrap_toggle(root))
            cb = dst.read_text(encoding="utf-8")
            self.assertIn("@State private var wrapLines = false", cb)
            self.assertIn("if !forcedWrap {", cb)
            self.assertIn("if CodeBlockLayout.wraps(shown.text) || wrapLines {", cb)
            self.assertIn("Pasteboard.copy(code)", cb)


    def test_photo_video_attachment_and_atomic_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _copy_files(root, [
                "App/Views/Composer/ComposerView.swift",
                "App/Model/FileAttachment.swift",
                "Customizations/Components/HermesNextPhotoVideoAttachment.swift",
            ])
            self.assertTrue(MOD.apply_photo_video_attachment(root))
            self.assertTrue(MOD.apply_photo_video_attachment(root))
            composer = (root / "App/Views/Composer/ComposerView.swift").read_text()
            file_att = (root / "App/Model/FileAttachment.swift").read_text()
            self.assertIn("matching: .any(of: [.images, .videos])", composer)
            self.assertIn("await conversation.attachPhotoPickerItem(item)", composer)
            self.assertIn('if isVideo { return "film" }', file_att)
            self.assertTrue((root / "App/HermesNext/HermesNextPhotoVideoAttachment.swift").is_file())

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _copy_files(root, [
                "App/Views/Composer/ComposerView.swift",
                "App/Model/FileAttachment.swift",
                "Customizations/Components/HermesNextPhotoVideoAttachment.swift",
            ])
            file_att_path = root / "App/Model/FileAttachment.swift"
            file_att_path.write_text(file_att_path.read_text().replace('isPDF ? "doc.richtext.fill" : "doc.text"', '""'))
            composer_before = (root / "App/Views/Composer/ComposerView.swift").read_text()
            self.assertFalse(MOD.apply_photo_video_attachment(root))
            self.assertEqual((root / "App/Views/Composer/ComposerView.swift").read_text(), composer_before)
            self.assertFalse((root / "App/HermesNext/HermesNextPhotoVideoAttachment.swift").exists())


if __name__ == "__main__":
    unittest.main()
