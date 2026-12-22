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
- **Integrated upstream baseline on `main`**: `5be79fe47174c8dc6ca5d74af40e8eb9e087c4f2` (merged PR #189 at `933765b1753afdcaf5902e14e251a492d1fd36df`; zero protected-path diff verified).
- **Current `upstream-sync` mirror**: `c3814b4bfafe9c67b9413b2af1f5127c85a505b3`; [PR #190](https://github.com/Whale7-git/HermesNext/pull/190) is open and excluded from this release retry.
- Build 72 [50847405685](https://github.com/Whale7-git/HermesNext/actions/runs/50847405685) and Build 73's first hosted attempt failed; neither has a verified published Release. Build 71 remains the latest verified publication.
- **Build Channels**:
  - Hosted macOS: `Whale7-git/HermesNext/.github/workflows/hermesnext-ios.yml` (Run #95 `success` for `build71`; SideStore Source Run #97 `success`)
  - Self-hosted Linux SweetPad: `Whale7-git/HermesNext-CI/.github/workflows/build-hermesnext.yml` (`[self-hosted, Linux, X64, hermes-sweetpad]`)

## Build 74 dual-channel release (not yet published)

- **Immutable release source SHA**: `2364b4c766538d99e871e8b7745044150d7e2d79` (PR [#191](https://github.com/Whale7-git/HermesNext/pull/191), manually merged after [strict validation 51094635465](https://github.com/Whale7-git/HermesNext/actions/runs/51094635465) passed; identical candidate and merge trees).
- **Hosted macOS**: [51095389954](https://github.com/Whale7-git/HermesNext/actions/runs/51095389954), triggered 2026-12-22 15:25:42 UTC, source SHA verified, pending at check.
- **Linux SweetPad**: [51095451526](https://github.com/Whale7-git/HermesNext-CI/actions/runs/51095451526), explicitly dispatched 15:25:58 UTC with `ref: 2364b4c766538d99e871e8b7745044150d7e2d79`, `build_mode: incremental`, `clean_cache: false`, `debug_symbols: false`, `publish_release: true`. [Dispatch 51095407319](https://github.com/Whale7-git/HermesNext-CI/actions/runs/51095407319) on isolated branch `release-dispatch/build74-2364b4c`; queued at check. Confirm actual app checkout SHA in runner logs.
- Both release channels have actual Run IDs; do not dispatch duplicates. Latest verified published baseline remains Build 71 until release asset/provenance and SideStore checks pass. Older Build 73 hosted retry may still be queued; do not overwrite or retag any published Release.


- Build 73 Linux run [51092134040](https://github.com/Whale7-git/HermesNext-CI/actions/runs/51092134040) failed before IPA compilation: Swift 6.4.2 `swift-frontend -interpret` crashed in dictionary mutation during the executable queue-migration fault test. The fixture did not reproduce the app's default MainActor isolation and did not wait for asynchronous writes before disk inspection. The repair uses explicit MainActor isolation, waits for `lastWrite`, adds disk assertions and compiles then executes the same fixture. No storage tests are skipped. Validate on both channels.
- Repair hosted same-source duplicate Release handling; never overwrite published assets. Reserve Build 74 because the Build 73 hosted retry targets a different immutable source SHA and may still be queued. Keep PR #190 out of this release repair.
- Run strict candidate CI, then merge manually and dispatch both channels for the exact release commit; record both Run IDs and verify Release assets and SideStore source before updating the published baseline.

## Integrated Build 73 (dual-channel release retry, 2026-12-22)

- **Immutable app source SHA for both channels**: `933765b1753afdcaf5902e14e251a492d1fd36df`. Subsequent main changes through `40bb67ccd7f7699d7a117a017667b5a11f9458a3` are documentation only. Retry the unpublished Build 73 without re-tagging any release or changing version metadata.
- **Hosted macOS**: [run 50849444873, attempt 2](https://github.com/Whale7-git/HermesNext/actions/runs/50849444873/attempts/2), queued as of 2026-12-22 15:11:44 UTC, verified `head_sha` equals the immutable app source SHA.
- **Self-hosted Linux SweetPad**: [run 51092134040](https://github.com/Whale7-git/HermesNext-CI/actions/runs/51092134040), failed at the queue migration fault fixture on 2026-12-22. Explicit `workflow_dispatch` with `ref: 933765b1753afdcaf5902e14e251a492d1fd36df`, `build_mode: incremental`, `clean_cache: false`, `debug_symbols: false`, `publish_release: true`. [Dispatch evidence 51092098086](https://github.com/Whale7-git/HermesNext-CI/actions/runs/51092098086) succeeded; Linux workflow repository SHA is distinct from its pinned app source SHA. Confirm the actual checkout SHA in the build logs when available.
- Dispatch used an isolated CI repository branch `release-dispatch/build73-933765b` (commit `08b67ce7654410057c8a9b5bf1e800c6e2793a37`), without changing either default-branch workflow. No repeat dispatch is needed.
- **Known release workflow discrepancy**: Linux skips an existing same-source Release; the hosted workflow at this immutable SHA instead fails its existing-tag check. Neither should overwrite the published Release. Fix and test hosted same-SHA idempotency separately; do not alter the running release commit. Verify IPA assets, source provenance, Release, SideStore source and both run outcomes before updating the verified published baseline.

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
