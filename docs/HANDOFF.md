# HermesNext Multi-Agent Handoff Ledger

GitHub `main`, PRs, Actions, Releases, and repository docs are the single source of truth. Never rely on stale chat memory.

For engineering rules, overlay checklists, localization conventions, and CI architecture, see [`docs/DEVELOPMENT.md`](DEVELOPMENT.md).

## 1. Quick Operating Reminders

1. Inspect live state first: `origin/main` HEAD, `origin/upstream-sync`, open PRs/Issues, running Actions, `Scripts/hermesnext-release.json`, and latest Release.
2. Zero upstream Git diff — never modify protected upstream paths or root `AGENTS.md` / `CLAUDE.md`.
3. Pure docs / non-app commits must not modify `Scripts/hermesnext-release.json`.
4. Never push interim/queued CI logs to `docs/HANDOFF.md` before a release finishes, and never create temporary `release-dispatch/*` branches/workflows in `Whale7-git/HermesNext-CI`.
5. Never force-push `main` or delete/re-tag published Releases.

## 2. Verified Baseline

- **Latest Published Release**: [`HermesNext 1.0.77 build77`](https://github.com/Whale7-git/HermesNext/releases/tag/build77) (`bc3e9c5315053cd2e5b6fcdc9cf6a3e3ce467de8`, published `2026-12-27T09:05:45Z`, IPA SHA-256 `fddb9f188c514db6ee75fed379cad98884bd5f418e0624151a21a741f1c9d839`, Xcode 27.1 `27A9275`, `degraded=false`)
- **Overlay Count**: 59 items (`Customizations/README.md` ↔ `Scripts/hermesnext_customizations/manifest.py`)
- **Published Upstream Baseline**: `c8272da3cf6ea515bcb9361f76f9995f67aed605` (PR [#209](https://github.com/Whale7-git/HermesNext/pull/209); closed superseded PRs `#205`–`#208`)
- **Build Channels**:
  - Hosted macOS: `Whale7-git/HermesNext/.github/workflows/hermesnext-ios.yml` (`xcode-27`; [Run #104](https://github.com/Whale7-git/HermesNext/actions/runs/52083196286) `success` for `build77`, SideStore source updated in [Run #140](https://github.com/Whale7-git/HermesNext/actions/runs/52085584524))
  - Self-hosted Linux SweetPad: `Whale7-git/HermesNext-CI/.github/workflows/build-hermesnext.yml` (`0803eb9`; Run [#30](https://github.com/Whale7-git/HermesNext-CI/actions/runs/52083228865) compiled and packaged IPA in 566s; workflow updated to publish Release before artifact upload, skip duplicate private artifacts on `publish_release=true`, retain test artifacts 3 days, and auto-prune old artifacts; 18 old artifacts / ~658.2 MB pruned in [Run #31](https://github.com/Whale7-git/HermesNext-CI/actions/runs/52121563413))
- **Device-level acceptance**: Pending physical iPhone verification of installation, live voice engines, and forwarded/waiting queue behavior. CI and SideStore publication do not establish runtime device acceptance.

## 3. Recent Completed Releases

- **Build 77 (`1.0.77`)** — `bc3e9c53` (PR [#209](https://github.com/Whale7-git/HermesNext/pull/209)):
  - Integrated 30 upstream commits (`ca83208..c8272da`): native `created_source` local session classification (resolving `#180`), per-gateway persisted `InboxFilterPreferences`, redesigned Voice & Audio settings with inline previews, full live call captions/transcripts & per-chat call deletion (`CallLinesStore`), microphone readiness diagnostics & accurate live fallback notices, post-compaction paging fix, native `ComposerDraft` queued-edit preservation, Widget `views.json` migration fixes, Bot chat launch loading fix, and `MEMORY_APP` notification category.
  - Adapted `resting_and_local_items_fix`, `composer_attachment_send_race`, `persist_queue_paused`, `helper_store_session_reset_fix` (`fetchLatest`), and `waiting_queue_migration` (`SavedChatsMerge.joining` + `TalkCenter.shared.keepCalls`); recognized upstream native `InboxFilterPreferences` and `ComposerDraft`; added 54 new `zh-Hans` translations.
- **Build 76 (`1.0.76`)** — `7f0299ac` (closed `#193`–`#200`):
  - Single-return `PushCenter.swift` away-presence `Task` (`swiftlang/swift#92698`) + hard `check-awaited-result.py` and `py_compile -W error::SyntaxWarning` CI gates across all workflows and `HermesNext-CI`.
  - Preserved Keychain `accessHeaders` on duplicate gateway URL add, `uniquingKeysWith:` + `stableID` dedup in card-style Chats pagination, Bot default model `ok != false` check + live Composer anchor refresh, race-free `AttachmentLoader` + compact `ComposerCargo` loading count, and 44 new `zh-Hans` translations.
- **Build 75 (`1.0.75`)** — PR [#192](https://github.com/Whale7-git/HermesNext/pull/192) + `f7eef4a` (superseded PR [#190](https://github.com/Whale7-git/HermesNext/pull/190)):
  - Integrated upstream `vburojevic/hermes` to `ca83208` and adapted `chat_list_style`, `composer_attachment_send_race`, `waiting_queue_migration`, `bot_compact_single_flight`, `chat_context_usage`, and the Swift queue-migration fixture.
- **Build 74 (`1.0.74`)** — PR [#189](https://github.com/Whale7-git/HermesNext/pull/189) + PR [#191](https://github.com/Whale7-git/HermesNext/pull/191):
  - Integrated upstream `vburojevic/hermes` to `5be79fe` and fixed Linux Swift `SIGSEGV` in `Scripts/test-hermesnext-waiting-queue-migration.py` plus same-SHA duplicate Release protection.
- **Build 71 (`1.0.71`)** — closed `#179`, `#182`, `#183`, `#187`.

## 4. Open / Deferred Issues (Do Not Patch Without Explicit Direction)

- `#181`: Investigated at `c8272da` — `PushCenter.swift` `listedChats()` reports unfiltered `workspace.sessions`, whereas `InboxList.swift` `inboxSessions` filters by `inboxShow` and `projects.isScoped`; Build 77 integrated upstream `created_source` (`#389`) and persisted `InboxFilterPreferences` (`#328`). Keep open only for verification if reproduced under `Show: All Chats` (tracking `vburojevic/hermes#386`).
- `#184`: Remote/cross-device image attachments (`vburojevic/hermes#337`, open `triage:ready-for-agent`); track upstream rather than adding a divergent overlay.
- `#185`: Background helper status bar above composer (`vburojevic/hermes#358`, open `triage:ready-for-human`); wait for upstream design alignment.
- `#186`: Closed — upstream `vburojevic/hermes#393` was closed (`41b05b6a`, `dc34c4d5`, `f6b7f0c4` already merged) and HermesNext iOS CI does not run that SwiftPM test.
- `#176` / `#177`: Simulator UITest issues; out of scope for HermesNext overlay builds.
