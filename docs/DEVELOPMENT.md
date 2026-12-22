# HermesNext Development & Customization Guide

Single source of truth for engineering rules, overlay conventions, localization, upstream sync, and release workflows in `Whale7-git/HermesNext`.

> **Precedence over upstream files:** Root `AGENTS.md` and `CLAUDE.md` belong to upstream `vburojevic/hermes`. **Never edit them**, and **ignore** their instructions to modify `App/`, `Packages/`, `Push/`, `UITests/`, `Share/`, `project.yml`, or run `Scripts/release.sh`. For all HermesNext work, this document takes precedence.

## Doc Map

| File | Purpose | Update When |
| :--- | :--- | :--- |
| `docs/DEVELOPMENT.md` | Authoritative rules, architecture, overlay checklist, dual-channel CI contract | Rules or workflow change |
| `docs/HANDOFF.md` | Live baseline (latest Release, upstream SHA, active/deferred issues) | After each verified release or triage |
| `Customizations/README.md` | CI-verified 59-item overlay table (bidirectional sync with `manifest.py`) | Any overlay added/removed/renamed |
| `Customizations/CHANGELOG-hermesnext.md` | HermesNext release history (overlaid onto What's New at build time) | Each release |
| `Customizations/Localization/README.md` | Simplified Chinese terminology & style guide | Terminology changes |
| `docs/hermesnext.md` | Historical archive index (Build 1–14 background & license attribution) | Rarely |

Upstream docs (`README.md`, `AGENTS.md`, `CLAUDE.md`, `CHANGELOG.md`, `CONTRIBUTING.md`, and other files under `docs/`) are untouched mirrors of `vburojevic/hermes`.

---

## 1. Repository Boundaries (Zero Upstream Git Diff)

- **Protected upstream paths (never modify in Git)**:
  `App/`, `Packages/`, `Push/`, `UITests/`, `Share/`, `project.yml`, `Hermes.xcodeproj`, `CHANGELOG.md`.
  - CI checks `git diff --exit-code $(git merge-base HEAD origin/upstream-sync) HEAD -- ...`. Never disable or weaken this check.
- **HermesNext-owned paths**:
  - `Customizations/` — Components, localization resources, theme tokens, changelog, overlay index.
  - `Scripts/` — Build-time overlay runners, `hermesnext_customizations/*`, release metadata, and unit tests.
  - `.github/workflows/{hermesnext-ios,hermesnext-sidestore-source,upstream-sync,codemagic-bridge}.yml` — Fork CI.
  - `docs/{DEVELOPMENT,HANDOFF,hermesnext}.md` — Fork documentation.
- **Self-hosted CI repository**: `Whale7-git/HermesNext-CI` (private) — Linux SweetPad runner (`[self-hosted, Linux, X64, hermes-sweetpad]`) that builds `Whale7-git/HermesNext` and publishes Releases directly to it.

### When an upstream source change seems needed
1. Confirm whether upstream (`vburojevic/hermes`) already supports it.
2. Implement the change as a build-time overlay in `Scripts/hermesnext_customizations/` + `Customizations/` with atomic rollback (`apply_atomic_patches` / `_apply_atomic_patches`).
3. If an anchor drifts upstream, fail safe by refusing partial writes and emitting `::warning::HermesNext ...`.

## 2. Five-Layer Customization Architecture

Choose the lowest-coupling layer that solves the problem:

1. **Resources** (`Customizations/Localization/`): Native Apple String Catalog (`Localizable.xcstrings`, `zh-Hans`, `zh-Hans-hermesnext.json`, `InfoPlist.xcstrings`).
2. **Theme** (`Customizations/Theme/tokens.json`): Exact line-matched token overlay on `App/Design/Theme.swift` (atomic fallback on drift).
   - **Monochrome theme rule**: `App/Design/Theme.swift` has **no** `Theme.accent`. Use `Theme.primaryText` for active/highlighted controls, `Theme.secondaryText` for quiet labels, and `Theme.link` for links.
3. **Components** (`Customizations/Components/`): Self-contained SwiftUI views copied into `App/HermesNext/` and wired via unique anchors.
4. **Build-time Overlays** (`Scripts/hermesnext_customizations/`): Grouped under stability (`apply-hermesnext-stability-overlays.py`), UX (`apply-hermesnext-ux-overlays.py`), voice (`apply-hermesnext-voice-overlays.py`), chat tools (`apply-hermesnext-chat-tools-overlays.py`), and core UI/catalogs (`apply-hermesnext-customizations.py`).
5. **Minimal Upstream Hooks** (last resort): Small, auditable, documented hooks.

## 3. Explicit Non-Goals

Do not port legacy HermesBuild subsystems unless explicitly re-authorized for a verified defect:
- Message send state machines, anti-duplicate send guards, queue locks, or recovery centers.
- Custom chat scroll or Markdown engines replacing upstream.
- Client-side text heuristics to hide server-side `Automation` (`internal_notification`) labels.
- Simulator-only UITest issues (`#176`, `#177`) or upstream-blocked tracking issues (see `docs/HANDOFF.md`).

## 4. Native Localization Rules

- Use Apple native localization (`Localizable.xcstrings`, `zh-Hans`, `UIPrefersShowingLanguageSettings = true`).
- Never reintroduce global `AppLanguage.text()` wrappers, Bundle hooks, or runtime translation SDKs.
- Preserve existing reviewed `zh-Hans` entries when merging by JSON key.
- Keep technical terms per `Customizations/Localization/README.md` (`Bot`, `Bot 模式`, `Inspector`, `Hermes Voice`, `Realtime`, `MCP 服务器`; never translate `Bot` as `机器人`).
- Preserve all printf/Swift format specifiers (`%@`, `%lld`, `%1$@`, `%%`, etc.).
- Every manifest title in `Scripts/hermesnext_customizations/manifest.py` and every new UI string must have a `zh-Hans` entry in `Customizations/Localization/zh-Hans-hermesnext.json`.

## 5. Overlay Addition & Release Checklist

When adding or modifying an overlay (`patch_id`), update these together:

1. **Overlay module**: `Scripts/hermesnext_customizations/*.py` (atomic rollback, explicit anchors, no `Theme.accent`).
2. **Runner wiring**: `Scripts/apply-hermesnext-{stability,ux,voice,chat-tools,customizations}.py`.
3. **Manifest**: `Scripts/hermesnext_customizations/manifest.py`.
4. **Localization**: `Customizations/Localization/zh-Hans-hermesnext.json`.
5. **Unit tests**:
   - `Scripts/test-hermesnext-customizations.py`: update `len(patch_ids)`.
   - `Scripts/test-hermesnext-stability-overlays.py` / `Scripts/test-hermesnext-ux-overlays.py`: copy **every** source file touched by the overlay into the temporary test fixture; for new UX overlays, update `len(result)` in `test_all_ux_overlays_apply_together`.
6. **Docs & release metadata**:
   - `Customizations/README.md` (bidirectional ID match with `manifest.py`, version/build, `upstream_sha`).
   - `Customizations/CHANGELOG-hermesnext.md`.
   - `Scripts/hermesnext-release.json` (`version`, `build`, `upstream_sha`; keep `notes` and `release_notes` identical).
   - `docs/HANDOFF.md`: update **only after** Release publication and `HermesNext SideStore Source` verification pass. Never push interim/queued CI run logs onto `main` before a release finishes.
7. **Dual-channel trigger**: For every formal app release, trigger both channels in parallel for the same release commit as specified in Section 7.

> **Push order rule:** Commit code, manifest, localization, and unit tests **before** (or in the same commit as) `Scripts/hermesnext-release.json`. Pushing `release.json` alone auto-triggers `hermesnext-ios.yml`, which will fail immediately if test counts are stale.
> **Non-app changes:** Pure docs or non-release workflow edits must **not** touch `Scripts/hermesnext-release.json`.

## 6. Upstream Sync Contract

- `.github/workflows/upstream-sync.yml` runs on `ubuntu-latest` every 6 hours (and via `workflow_dispatch`).
- When `vburojevic/hermes` has 0 new commits relative to `origin/upstream-sync`, it exits immediately at zero macOS cost.
- When new commits exist, it fast-forwards `upstream-sync`, opens a `sync/upstream-<short-sha>` PR against `main`, and runs real overlay compatibility validation (`check-hermesnext-overlays.py --allow-degraded`).
- Pushing to an `integration/upstream-*` branch runs the `validate_candidate` job on `ubuntu-latest` (upstream boundary diff check, all 6 independent Python test suites, and strict overlay validation with zero degraded overlays allowed).
- Sync PRs are **never auto-merged** and **never modify `Scripts/hermesnext-release.json`**.
- Keep upstream workflows (`.github/workflows/{ci,pr-check,release}.yml`) disabled in GitHub Actions; sync workflow changes via GitHub Sync fork or `POST /repos/Whale7-git/HermesNext/merge-upstream`.

## 7. Dual-Channel Parallel Release Pipeline

Every formal app release **must trigger both CI channels in parallel for the same release commit**:

- **Hosted macOS**: `Whale7-git/HermesNext/.github/workflows/hermesnext-ios.yml` (`xcode-27`, auto-triggered by pushing `Scripts/hermesnext-release.json` to `main`, builds unsigned Release IPA, validates checksums/provenance, publishes Release, triggers `hermesnext-sidestore-source.yml`, optional Bark via `secrets.BARK_URL`).
- **Self-hosted Linux SweetPad**: `Whale7-git/HermesNext-CI/.github/workflows/build-hermesnext.yml` (`[self-hosted, Linux, X64, hermes-sweetpad]`), triggered **directly via `workflow_dispatch` on `main`** with inputs: `build_mode: incremental`, `clean_cache: false`, `debug_symbols: false`, `publish_release: true`, `ref: <exact release commit SHA>`.

### Strict Release Hygiene Rules
- **Never create temporary branches or one-off dispatch workflows** (e.g. `release-dispatch/*`) in `Whale7-git/HermesNext-CI` to work around `workflow_dispatch`. If direct `workflow_dispatch` is unavailable in the current toolset, report that to the user instead of pushing stray branches/workflows.
- Whichever channel finishes first publishes the Release and dispatches `hermesnext-sidestore-source.yml`. The slower channel detects the existing same-SHA Release and exits `0` without overwriting.
- Update `docs/HANDOFF.md` **after** Release publication and `HermesNext SideStore Source` verification succeed.
- Never force-push `main`, and never delete or re-tag a published Release.
