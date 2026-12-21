# HermesNext Multi-Agent Handoff Ledger

GitHub `main`, PRs, Actions, Releases, and repository docs are the single source of truth. Never rely on stale chat memory.

For engineering rules, overlay checklists, localization conventions, and CI architecture, see [`docs/DEVELOPMENT.md`](DEVELOPMENT.md).

## 1. Quick Operating Reminders

1. Inspect live state first: `origin/main` HEAD, `origin/upstream-sync`, open PRs/Issues, running Actions, `Scripts/hermesnext-release.json`, and latest Release.
2. Zero upstream Git diff — never modify protected upstream paths or root `AGENTS.md` / `CLAUDE.md`.
3. Pure docs / non-app commits must not modify `Scripts/hermesnext-release.json`.
4. Never force-push `main` or delete/re-tag published Releases.

## 2. Verified Baseline

- **Latest Published Release**: [`HermesNext 1.0.71 build71`](https://github.com/Whale7-git/HermesNext/releases/tag/build71) (`93f4bd1c7d038b72e8b72267c1a338e52b98a794`, published `2026-12-20T16:44:13Z`)
- **Overlay Count**: 59 items (`Customizations/README.md` ↔ `Scripts/hermesnext_customizations/manifest.py`)
- **Published release upstream baseline**: `33dce887b563e3d8bcf8cd72a6c1a378a2ab0b3e`
- **Current `main` / `upstream-sync` upstream baseline**: `5be79fe47174c8dc6ca5d74af40e8eb9e087c4f2` (merged PR #189 at `933765b1753afdcaf5902e14e251a492d1fd36df`; zero protected-path diff verified). Build 73 release CI [50849444873](https://github.com/Whale7-git/HermesNext/actions/runs/50849444873) is pending; latest verified published Release remains Build 71. Earlier Build 72 run [50847405685](https://github.com/Whale7-git/HermesNext/actions/runs/50847405685) was still queued when checked.
- **Build Channels**:
  - Hosted macOS: `Whale7-git/HermesNext/.github/workflows/hermesnext-ios.yml` (Run #95 `success` for `build71`; SideStore Source Run #97 `success`)
  - Self-hosted Linux SweetPad: `Whale7-git/HermesNext-CI/.github/workflows/build-hermesnext.yml` (`[self-hosted, Linux, X64, hermes-sweetpad]`)

## Integrated Build 73 (release build pending)

- Branch `integration/upstream-ace3855` integrates all 27 later upstream commits at `5be79fe47174c8dc6ca5d74af40e8eb9e087c4f2` (the last commit is upstream changelog only). Protected paths are byte-identical to that upstream tree.
- Adapted model settings and Bot model controls to the upstream session mutation / reasoning protocol, retryable-turn error cleanup, composer attachments, Bot reconnect, forwarded-queue reconciliation, and compaction regression test boundaries. Added 116 new Simplified Chinese entries without replacing existing translations.
- Strict integration workflow verifies the upstream boundary, independent tests and all 59 overlay statuses in a disposable workspace. Final candidate validation [50849104603](https://github.com/Whale7-git/HermesNext/actions/runs/50849104603) passed before manual merge. IPA build and publication must pass before reporting a release. Previously queued Build 72 must not be re-tagged or overwritten; this full candidate reserves Build 73.
- Delegated voice requests retain the upstream token-aware held queue path; runtime behavior of the new live voice engines and forwarded queues still needs device-level verification.

## 3. Recent Completed Releases

- **Build 71 (`1.0.71`)** — closed `#179`, `#182`, `#183`, `#187`:
  - `#187`: Refreshed `docs/HANDOFF.md`.
  - `#179` (`settled_question_missing_anchor_fix`): Prevented settled-question receipts with missing non-nil anchors from attaching to the newest reply; wait while earlier pages remain unloaded and prune stale receipts once history is fully loaded.
  - `#183` (`persist_inbox_show`): Persisted selected Chats origin filter (`InboxShow`) across launches in Release, falling back to `.thisApp` if unset/invalid.
  - `#182` (`code_block_wrap_toggle`): Added per-block Wrap / Unwrap toggle to `CodeBlockView` while keeping `>400`-char safety wrap and full-code Copy. (Uses `Theme.primaryText` — upstream `Theme` has no `accent`.)
- **Build 70 (`1.0.70`)** — upstream sync `33dce88` (PR #175), real overlay validation in `upstream-sync.yml`, dead `PushCenter.swift` anchor removal, parallel same-SHA safe `HermesNext-CI`.

## 4. Open / Deferred Issues (Do Not Patch Without Explicit Direction)

- **Previous upstream sync blocker (fixed and merged, final release verification pending)**: [failed run 50813819238](https://github.com/Whale7-git/HermesNext/actions/runs/50813819238) at `ad93a59` failed `test_bot_model_controls_overlay_and_atomic_rollback`, `test_model_settings_fix_overlay`, and `test_retryable_turn_error_cleanup_overlay`; the Mac share URL-scheme test also failed transitively in prepare. The official upstream HEAD observed at triage was `ace38554bfc32505daa3c559703574ff01f8621d`. The integration branch adapts overlapping overlays against upstream #419's `session.mutate` / `SessionWire` contract and retryable-error cleanup. Strict core CI passed in [run 50848475664](https://github.com/Whale7-git/HermesNext/actions/runs/50848475664); verify the final candidate and release before closing.

- `#180` / `#181`: Wait for upstream backend `created_source` contract before classifying `local` sessions / diagnosing pinned-only chats list.
- `#184`: Remote/cross-device image attachments require an agreed gateway media retrieval contract.
- `#185`: Background helper status bar above composer — evaluate overlap with existing Live Activity / cards before building.
- `#186`: Upstream flaky pre-accept 403 recovery test (`hermes-agent#393`); track upstream only.
- `#176` / `#177`: Simulator UITest issues; out of scope for HermesNext overlay builds.
