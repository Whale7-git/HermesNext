# HermesNext Multi-Agent Handoff Ledger

GitHub `main`, PRs, Actions, Releases, and repository docs are the single source of truth. Never rely on stale chat memory.

## 1. Alternating Collaboration Rules

1. **Always inspect live state first**: Check `origin/main` HEAD, `origin/upstream-sync`, open PRs, running Actions, `Scripts/hermesnext-release.json`, and latest Release before writing code.
2. **Zero upstream Git diff**: Never modify protected upstream paths (`App/`, `Packages/`, `Push/`, `UITests/`, `Share/`, `project.yml`, `Hermes.xcodeproj`, `CHANGELOG.md`) in Git. All behavior changes live in build-time overlays under `Scripts/` and `Customizations/`.
3. **Parallel Release Channels**: Hosted GitHub Actions (`Whale7-git/HermesNext/.github/workflows/hermesnext-ios.yml`) and self-hosted SweetPad CI (`Whale7-git/HermesNext-CI/.github/workflows/build-hermesnext.yml`) may run in parallel for the same version/SHA. The faster channel publishes the Release and triggers `hermesnext-sidestore-source.yml`; the slower channel detects the existing same-SHA Release and exits `0` without overwriting.
4. **Incremental `Localizable.xcstrings` Merging**: Merge by JSON key; preserve existing reviewed `zh-Hans` translations unless source context proves an error. Never overwrite newer `main` translations with an older branch copy.
5. **No force-push to `main`** and never delete/re-tag published Releases.
6. **Non-app changes skip IPA release**: Pure docs or non-release workflow PRs must not modify `Scripts/hermesnext-release.json`.

## 2. Active Tracked Items

- **Completed in Build 70 (`1.0.70`)**:
  - Synced upstream `vburojevic/hermes@33dce88` (PR #175).
  - Switched `upstream-sync.yml` to real overlay validation (`check-hermesnext-overlays.py --allow-degraded`).
  - Removed dead `PushCenter.swift` anchor check from `live_activity.py`.
  - Updated `HermesNext-CI` (`build-hermesnext.yml`) for parallel-safe same-SHA release publishing, SideStore source dispatch, and optional Bark notifications.
  - Verified dual-channel parallel run: hosted Run #91 published `build70`, SideStore Source Run #92 succeeded, and self-hosted Run #20 skipped duplicate publish and exited `0`.
- **Included in Build 71 (`1.0.71`)**:
  - `#179` (`settled_question_missing_anchor_fix`): prevent settled-question receipts with missing non-nil anchors from attaching to the newest reply; discard stale receipts once history is fully loaded.
  - `#183` (`persist_inbox_show`): persist the selected Chats origin filter (`InboxShow`) across app launches in Release.
  - `#182` (`code_block_wrap_toggle`): add a per-block Wrap / Unwrap toggle to `CodeBlockView` while keeping `>400`-char safety wrapping and full-code Copy.
- **Tracked externally / deferred (do not patch in client yet)**:
  - `#180` / `#181`: wait for upstream backend `created_source` contract (`NousResearch/hermes-agent#173293`) before classifying `local` sessions.
  - `#184`: remote/cross-device image attachments require an agreed gateway media retrieval contract.
  - `#185`: background helper status bar above composer — evaluate overlap with existing Live Activity / cards before building.
  - `#186`: upstream flaky pre-accept 403 recovery test (`hermes-agent#393`); track upstream only.
  - `#176` / `#177`: simulator UITest issues; out of scope for HermesNext overlay builds.

## 3. Verified Baseline (update after each release)

- **Latest Published Release**: `HermesNext 1.0.70 build70` (`cd389d8678486771b020ea9dbc3b0be989fe20ef`)
- **Next Release Target**: `HermesNext 1.0.71 build71`
- **Upstream `vburojevic/hermes` (`upstream-sync`)**: `33dce887b563e3d8bcf8cd72a6c1a378a2ab0b3e`
- **Build Channels**:
  - Hosted macOS: `Whale7-git/HermesNext/.github/workflows/hermesnext-ios.yml`
  - Self-hosted Linux SweetPad: `Whale7-git/HermesNext-CI/.github/workflows/build-hermesnext.yml` (`[self-hosted, Linux, X64, hermes-sweetpad]`)
