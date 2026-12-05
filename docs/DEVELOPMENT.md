# HermesNext Development & Customization Guide

This document defines the engineering boundaries, customization architecture, localization rules, upstream sync contract, and release workflow for `Whale7-git/HermesNext`.

Read the untouched upstream `AGENTS.md` and `docs/hermesnext.md` alongside this guide. Never overwrite the root upstream `AGENTS.md`.

## 1. Repository Boundaries

- **Upstream product source (protected)**: `App/`, `Packages/`, `Push/`, `UITests/`, `project.yml`, `Hermes.xcodeproj`.
  - CI verifies `git diff --exit-code $(git merge-base HEAD origin/upstream-sync) HEAD -- App Packages Push UITests project.yml Hermes.xcodeproj`.
  - Never delete this boundary check to make CI pass.
- **HermesNext customization layer**: `Customizations/`
- **Build/overlay/validation scripts**: `Scripts/`
- **Workflows & fork docs**: `.github/workflows/hermesnext-ios.yml`, `.github/workflows/upstream-sync.yml`, `docs/hermesnext.md`, `docs/DEVELOPMENT.md`, `docs/HANDOFF.md`.

### When an upstream source change is unavoidable
If an explicit user-requested feature cannot be built purely through `Customizations/`:
1. Verify whether upstream (`vburojevic/hermes`) already supports it.
2. Isolate the new logic in `Customizations/` and touch the minimum possible upstream hook.
3. Document the exact modified upstream path and rationale in `docs/hermesnext.md` and the PR.
4. Update the boundary policy explicitly rather than disabling checks wholesale.

## 2. Five-Layer Customization Architecture

Build customizations from lowest coupling to highest coupling. Do not create empty placeholder directories in advance—add them only when a real feature needs them.

1. **Resources** (`Customizations/Localization/`): Native Apple String Catalog (`Localizable.xcstrings`, `zh-Hans`) and terminology guide (`README.md`).
2. **Theme** (`Customizations/Theme/tokens.json`): Exact line-matched token overlay on `App/Design/Theme.swift`. Atomic fallback to upstream theme if any anchor drifts.
3. **Components** (`Customizations/Components/`): Self-contained SwiftUI views (e.g., `HermesNextLanguageSettings.swift`) injected at single unique anchors in a disposable checkout.
4. **Independent Features / Preferences** (future, on demand: `Customizations/Features/`, `Customizations/Preferences/`, `Customizations/Integration/`): Self-contained modules consuming upstream public models.
5. **Minimal Upstream Patches** (last resort): Small, auditable, documented hooks.

## 3. Explicit Non-Goals

Unless explicitly re-authorized for a verified defect, **do not** port HermesBuild's legacy subsystems into HermesNext:
- Message send state machines, anti-duplicate send guards, queue locks, or recovery centers.
- Custom chat scroll or Markdown engines replacing upstream.
- Client-side text heuristics to hide server-side `Automation` (`internal_notification`) labels (tracked upstream at `NousResearch/hermes-agent#156802`).

## 4. Native Localization Rules

- Use Apple native localization (`Localizable.xcstrings`, `zh-Hans`, `UIPrefersShowingLanguageSettings = True`).
- Never reintroduce global `AppLanguage.text()` wrappers, Bundle hooks, or runtime translation SDKs.
- Follow `Customizations/Localization/README.md` terminology (keep `Bot`, `Bot 模式`, `Inspector`, `Hermes Voice`, `Realtime`, `MCP 服务器`; do not translate `Bot` as `机器人`).
- Preserve all printf/Swift format specifiers (`%@`, `%lld`, `%1$@`, `%%`, etc.).
- Never translate API fields, tool IDs, shell commands, file paths, model names, session IDs, user/agent messages, or model prompts.
- Always run `python3 Scripts/check-hermesnext-localization.py` and `python3 Scripts/test-hermesnext-customizations.py` before opening a PR.

## 5. Upstream Sync Contract

- `.github/workflows/upstream-sync.yml` runs on `ubuntu-latest` every 6 hours (and via `workflow_dispatch`).
- When `vburojevic/hermes` has 0 new commits relative to `origin/upstream-sync`, it exits immediately with zero macOS build cost.
- When new upstream commits exist, it fast-forwards `upstream-sync`, opens a `sync/upstream-<short-sha>` PR against `main`, and runs a disposable overlay compatibility dry-run (`prepare-hermesnext.py`, `apply-hermesnext-customizations.py`, localization & customization tests).
- Sync PRs are **never auto-merged** and **never modify `Scripts/hermesnext-release.json`**.

## 6. Single-Build Release Pipeline

- `.github/workflows/hermesnext-ios.yml` builds once on `xcode-27` (with SPM + Xcode Compiler CAS cache) when `Scripts/hermesnext-release.json` changes on `main` (or via `workflow_dispatch`).
- Keep version/build aligned in all three places:
  1. `Scripts/hermesnext-release.json`
  2. `.github/workflows/hermesnext-ios.yml` (`inputs` + `env` defaults and Release Notes)
  3. `Scripts/prepare-hermesnext.py` (`BUILD_NUMBER` / `MARKETING_VERSION` defaults)
- The `release` job promotes the exact verified IPA artifact from the `build` job after checking `SHA256SUMS` and `source.txt`, refuses to overwrite an existing tag, and sends an optional Bark notification via `secrets.BARK_URL`.
- Never trigger a formal IPA release solely for documentation or workflow-only changes.
