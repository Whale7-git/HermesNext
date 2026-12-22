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

- **Latest Published Release**: [`HermesNext 1.0.74 build74`](https://github.com/Whale7-git/HermesNext/releases/tag/build74) (`2364b4c766538d99e871e8b7745044150d7e2d79`, published `2026-12-22T15:46:40Z`)
- **Overlay Count**: 59 items (`Customizations/README.md` ↔ `Scripts/hermesnext_customizations/manifest.py`)
- **Published Upstream Baseline**: `5be79fe47174c8dc6ca5d74af40e8eb9e087c4f2` (merged via PR [#189](https://github.com/Whale7-git/HermesNext/pull/189); zero protected-path diff verified)
- **Latest `upstream-sync` Mirror**: `c3814b4bfafe9c67b9413b2af1f5127c85a505b3` — open [PR #190](https://github.com/Whale7-git/HermesNext/pull/190) (overlay compatibility failures on `composer_attachment_send_race` and `waiting_queue_migration`, plus `SidebarView.swift` anchor #3 warning; not yet merged)
- **Build Channels**:
  - Self-hosted Linux SweetPad: `Whale7-git/HermesNext-CI/.github/workflows/build-hermesnext.yml` ([Run #24](https://github.com/Whale7-git/HermesNext-CI/actions/runs/51095451526) `success` for `build74`; SideStore Source [Run #110](https://github.com/Whale7-git/HermesNext/actions/runs/51100186152) `success`)
  - Hosted macOS: `Whale7-git/HermesNext/.github/workflows/hermesnext-ios.yml` (`xcode-27`; [Run #98](https://github.com/Whale7-git/HermesNext/actions/runs/51095389954) `build` cancelled for `build74`)

- **Device-level acceptance**: Pending physical iPhone verification of installation, live voice engines and forwarded/waiting queue behavior. CI and SideStore publication do not establish runtime device acceptance.
- **Build 74 provenance**: Linux job [157776293196](https://github.com/Whale7-git/HermesNext-CI/actions/runs/51095451526/job/157776293196) confirms checkout and generated `source.txt` at `2364b4c766538d99e871e8b7745044150d7e2d79`, IPA SHA-256 `af667a06b0af8b64cbc0b3ab1b0979a7dd15ba922303400d0450c3ea9fb7576c`, successful publication; hosted run targeted the same SHA but its build job was cancelled. SideStore verification succeeded and reported `build74: source already current`.

## 3. Recent Completed Releases

- **Build 74 (`1.0.74`)** — PR [#189](https://github.com/Whale7-git/HermesNext/pull/189) + PR [#191](https://github.com/Whale7-git/HermesNext/pull/191) (supersedes unpublished Build 72 / 73):
  - Integrated upstream `vburojevic/hermes` to `5be79fe` (live voice engines, model/reasoning session mutations, Tailscale recovery, inspector result tabs, chat pins, task delivery diagnostics) and adapted overlays + added 116 Simplified Chinese entries.
  - Fixed Linux Swift `SIGSEGV` in `Scripts/test-hermesnext-waiting-queue-migration.py` (explicit `MainActor` isolation + awaiting async writes + compiled fixture execution) and added same-SHA duplicate Release protection in `hermesnext-ios.yml`.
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
