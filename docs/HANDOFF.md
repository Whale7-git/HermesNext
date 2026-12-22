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

- **Latest Published Release**: [`HermesNext 1.0.71 build71`](https://github.com/Whale7-git/HermesNext/releases/tag/build71) (`93f4bd1c7d038b72e8b72267c1a338e52b98a794`, published `2026-12-20T16:44:13Z`)
- **Overlay Count**: 59 items (`Customizations/README.md` ↔ `Scripts/hermesnext_customizations/manifest.py`)
- **Integrated upstream baseline on `main`**: `5be79fe47174c8dc6ca5d74af40e8eb9e087c4f2` (merged via PR [#189](https://github.com/Whale7-git/HermesNext/pull/189) at `933765b1753afdcaf5902e14e251a492d1fd36df`; zero protected-path diff verified).
- **Latest `upstream-sync` mirror**: `c3814b4bfafe9c67b9413b2af1f5127c85a505b3` — open [PR #190](https://github.com/Whale7-git/HermesNext/pull/190) (overlay compatibility failures on `composer_attachment_send_race` and `waiting_queue_migration`, plus `SidebarView.swift` anchor #3 warning; not yet merged).
- **In-Flight Release (`1.0.74` / `build74`)**:
  - Release commit: `2364b4c766538d99e871e8b7745044150d7e2d79` (PR [#191](https://github.com/Whale7-git/HermesNext/pull/191) — fixes Linux Swift `SIGSEGV` in `Scripts/test-hermesnext-waiting-queue-migration.py` and same-SHA duplicate release handling in `hermesnext-ios.yml`).
  - Self-hosted SweetPad [Run #24](https://github.com/Whale7-git/HermesNext-CI/actions/runs/51095451526): IPA compiled and validated; publishing draft `build74` Release. Promote `build74` to **Latest Published Release** here once published and `HermesNext SideStore Source` succeeds.
  - Hosted macOS [Run #98](https://github.com/Whale7-git/HermesNext/actions/runs/51095389954): `build` job cancelled.
  - Build 72 and Build 73 were never published (superseded by Build 74).
- **Build Channels**:
  - Hosted macOS: `Whale7-git/HermesNext/.github/workflows/hermesnext-ios.yml` (`xcode-27`)
  - Self-hosted Linux SweetPad: `Whale7-git/HermesNext-CI/.github/workflows/build-hermesnext.yml` (`[self-hosted, Linux, X64, hermes-sweetpad]`)

## 3. Recent Completed Releases

- **Build 71 (`1.0.71`)** — closed `#179`, `#182`, `#183`, `#187`:
  - `#187`: Refreshed `docs/HANDOFF.md`.
  - `#179` (`settled_question_missing_anchor_fix`): Prevented settled-question receipts with missing non-nil anchors from attaching to the newest reply; wait while earlier pages remain unloaded and prune stale receipts once history is fully loaded.
  - `#183` (`persist_inbox_show`): Persisted selected Chats origin filter (`InboxShow`) across launches in Release, falling back to `.thisApp` if unset/invalid.
  - `#182` (`code_block_wrap_toggle`): Added per-block Wrap / Unwrap toggle to `CodeBlockView` while keeping `>400`-char safety wrap and full-code Copy. (Uses `Theme.primaryText` — upstream `Theme` has no `accent`.)
- **Build 70 (`1.0.70`)** — upstream sync `33dce88` (PR #175), real overlay validation in `upstream-sync.yml`, dead `PushCenter.swift` anchor removal, parallel same-SHA safe `HermesNext-CI`.

## 4. Open / Deferred Issues (Do Not Patch Without Explicit Direction)

- `#180` / `#181`: Wait for upstream backend `created_source` contract before classifying `local` sessions / diagnosing pinned-only chats list.
- `#184`: Remote/cross-device image attachments require an agreed gateway media retrieval contract.
- `#185`: Background helper status bar above composer — evaluate overlap with existing Live Activity / cards before building.
- `#186`: Upstream flaky pre-accept 403 recovery test (`hermes-agent#393`); track upstream only.
- `#176` / `#177`: Simulator UITest issues; out of scope for HermesNext overlay builds.
