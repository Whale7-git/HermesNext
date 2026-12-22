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

- **Latest Published Release**: [`HermesNext 1.0.75 build75`](https://github.com/Whale7-git/HermesNext/releases/tag/build75) (`f7eef4aabf6e3569a4d053f7320924fa2bae87df`, published `2026-12-22T16:25:25Z`, IPA SHA-256 `a227f6a6a23cc0db56ae94d5363b7a5ad6086f50b03948172d06c0f408dcb0b2`)
- **Overlay Count**: 59 items (`Customizations/README.md` ↔ `Scripts/hermesnext_customizations/manifest.py`)
- **Published Upstream Baseline**: `ca83208f8baf08f6f5164d055cb388a6e2c0ca9d` (merged via PR [#192](https://github.com/Whale7-git/HermesNext/pull/192), superseding closed PR [#190](https://github.com/Whale7-git/HermesNext/pull/190); zero protected-path diff verified)
- **Latest `upstream-sync` Mirror**: `ca83208f8baf08f6f5164d055cb388a6e2c0ca9d` (in sync with `main`)
- **Build Channels**:
  - Self-hosted Linux SweetPad: `Whale7-git/HermesNext-CI/.github/workflows/build-hermesnext.yml` ([Run #26](https://github.com/Whale7-git/HermesNext-CI/actions/runs/51106490571) `success` in 514s for `build75`)
  - Hosted macOS: `Whale7-git/HermesNext/.github/workflows/hermesnext-ios.yml` (`xcode-27`; [Run #100](https://github.com/Whale7-git/HermesNext/actions/runs/51106493366))
- **Device-level acceptance**: Pending physical iPhone verification of installation, live voice engines, and forwarded/waiting queue behavior. CI and SideStore publication do not establish runtime device acceptance.

## 3. Recent Completed Releases

- **Build 75 (`1.0.75`)** — PR [#192](https://github.com/Whale7-git/HermesNext/pull/192) + `f7eef4a` (superseded PR [#190](https://github.com/Whale7-git/HermesNext/pull/190)):
  - Integrated upstream `vburojevic/hermes` to `ca83208` (iPad Inspector Review Desk, small-screen Composer keyboard-safe layout and readable error banners, faster Mac gateway switching, animated PNG inside SVG, off-main-thread skill editor diffing, Version History scroll-to-build, raw-number widget chart consistency).
  - Adapted `chat_list_style`, `composer_attachment_send_race`, `waiting_queue_migration`, `bot_compact_single_flight`, `chat_context_usage` (`problem(refusal, .backend)`), and the executable Swift queue-migration fixture (`PreloadedReads.swift`).
- **Build 74 (`1.0.74`)** — PR [#189](https://github.com/Whale7-git/HermesNext/pull/189) + PR [#191](https://github.com/Whale7-git/HermesNext/pull/191) (supersedes unpublished Build 72 / 73):
  - Integrated upstream `vburojevic/hermes` to `5be79fe` and fixed Linux Swift `SIGSEGV` in `Scripts/test-hermesnext-waiting-queue-migration.py` plus same-SHA duplicate Release protection.
- **Build 71 (`1.0.71`)** — closed `#179`, `#182`, `#183`, `#187`.
- **Build 70 (`1.0.70`)** — upstream sync `33dce88` (PR #175), real overlay validation in `upstream-sync.yml`, dead `PushCenter.swift` anchor removal, parallel same-SHA safe `HermesNext-CI`.

## 4. Open / Deferred Issues (Do Not Patch Without Explicit Direction)

- `#180` / `#181`: Wait for upstream backend `created_source` contract before classifying `local` sessions / diagnosing pinned-only chats list.
- `#184`: Remote/cross-device image attachments require an agreed gateway media retrieval contract.
- `#185`: Background helper status bar above composer — evaluate overlap with existing Live Activity / cards before building.
- `#186`: Upstream flaky pre-accept 403 recovery test (`hermes-agent#393`); track upstream only.
- `#176` / `#177`: Simulator UITest issues; out of scope for HermesNext overlay builds.
