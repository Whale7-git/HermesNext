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

- **Latest Published Release**: [`HermesNext 1.0.76 build76`](https://github.com/Whale7-git/HermesNext/releases/tag/build76) (`7f0299ac6fd3b9590c86f68865e453f7aeebdaa6`, published `2026-12-22T17:37:05Z`, IPA SHA-256 `c9374d83c10896a779c1b11b685bf09169e2b38b68e30780e53a8ee5e487252e`)
- **Overlay Count**: 59 items (`Customizations/README.md` ↔ `Scripts/hermesnext_customizations/manifest.py`)
- **Published Upstream Baseline**: `ca83208f8baf08f6f5164d055cb388a6e2c0ca9d` (Build 76; Build 77 advances `main` to `4a35fffb634325b1f0944968bc626e380c56f79d` via PR [#204](https://github.com/Whale7-git/HermesNext/pull/204))
- **Build Channels**:
  - Self-hosted Linux SweetPad: `Whale7-git/HermesNext-CI/.github/workflows/build-hermesnext.yml` ([Run #27](https://github.com/Whale7-git/HermesNext-CI/actions/runs/51123494410) `success` in 260s incremental for `build76`)
  - Hosted macOS: `Whale7-git/HermesNext/.github/workflows/hermesnext-ios.yml` (`xcode-27`; [Run #101](https://github.com/Whale7-git/HermesNext/actions/runs/51123440212) timed out after 15m queued)
- **Device-level acceptance**: Pending physical iPhone verification of installation, live voice engines, and forwarded/waiting queue behavior. CI and SideStore publication do not establish runtime device acceptance.

## 3. Recent Completed Releases

- **Build 76 (`1.0.76`)** — `7f0299ac` (closed `#193`–`#200`):
  - Single-return `PushCenter.swift` away-presence `Task` (`swiftlang/swift#92698`) + hard `check-awaited-result.py` and `py_compile -W error::SyntaxWarning` CI gates across all workflows and `HermesNext-CI`.
  - Preserved Keychain `accessHeaders` on duplicate gateway URL add, `uniquingKeysWith:` + `stableID` dedup in card-style Chats pagination, Bot default model `ok != false` check + live Composer anchor refresh, race-free `AttachmentLoader` + compact `ComposerCargo` loading count, and 44 new `zh-Hans` translations.
- **Build 75 (`1.0.75`)** — PR [#192](https://github.com/Whale7-git/HermesNext/pull/192) + `f7eef4a` (superseded PR [#190](https://github.com/Whale7-git/HermesNext/pull/190)):
  - Integrated upstream `vburojevic/hermes` to `ca83208` and adapted `chat_list_style`, `composer_attachment_send_race`, `waiting_queue_migration`, `bot_compact_single_flight`, `chat_context_usage`, and the Swift queue-migration fixture.
- **Build 74 (`1.0.74`)** — PR [#189](https://github.com/Whale7-git/HermesNext/pull/189) + PR [#191](https://github.com/Whale7-git/HermesNext/pull/191):
  - Integrated upstream `vburojevic/hermes` to `5be79fe` and fixed Linux Swift `SIGSEGV` in `Scripts/test-hermesnext-waiting-queue-migration.py` plus same-SHA duplicate Release protection.
- **Build 71 (`1.0.71`)** — closed `#179`, `#182`, `#183`, `#187`.

## 4. Open / Deferred Issues (Do Not Patch Without Explicit Direction)

- `#181`: Diagnose chats list showing only pinned sessions after connection recovery.
- `#184`: Remote/cross-device image attachments require an agreed gateway media retrieval contract.
- `#185`: Background helper status bar above composer — evaluate overlap with existing Live Activity / cards before building.
- `#186`: Upstream flaky pre-accept 403 recovery test (`hermes-agent#393`); track upstream only.
- `#176` / `#177`: Simulator UITest issues; out of scope for HermesNext overlay builds.
