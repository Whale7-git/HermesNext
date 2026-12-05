# HermesNext Multi-Agent Handoff Ledger

GitHub `main`, PRs, Actions, Releases, and repository docs are the single source of truth. Never rely on stale chat memory.

## 1. Alternating Collaboration Rules (ChatGPT / Gemini)

1. **Always inspect live state first**: Check `origin/main` HEAD, `origin/upstream-sync`, open PRs, running Actions, `Scripts/hermesnext-release.json`, and latest Release before writing code.
2. **Single Release Owner**: Only one agent may own a version bump / release at a time. Never start a parallel release build for the same version or bump `Scripts/hermesnext-release.json` while another release run is active.
3. **Branch Naming (recommended)**:
   - `gemini/<area>-<task>` / `chatgpt/<area>-<task>`
   - `sync/upstream-<short-sha>`
4. **Incremental `Localizable.xcstrings` Merging**: Merge by JSON key; preserve existing reviewed `zh-Hans` translations unless source context proves an error. Never overwrite newer `main` translations with an older branch copy.
5. **No force-push to `main`** and never delete/re-tag published Releases.
6. **Non-app changes skip IPA release**: Pure docs or non-release workflow PRs must not modify `Scripts/hermesnext-release.json`.

## 2. Active Tracked Items

- **Completed in PR #8 (`35ba9bc`)**:
  - Added `.github/workflows/upstream-sync.yml` (6-hour schedule + `workflow_dispatch`, Ubuntu-only overlay dry-run, PR creation without auto-merge or macOS build cost). Verified via live `workflow_dispatch` run `47522556282` (`success`, 0 new upstream commits, 0 macOS builds).
  - Added `docs/DEVELOPMENT.md` and `docs/HANDOFF.md`.
- **In progress for `1.0.8 / build8`**:
  - Extended `Scripts/report-hermesnext-localization.py` with per-module/extension `.stringsdata` inventory (`HermesKit`, `HermesPush`, iOS extensions) + unit test.
  - Added reviewed high-frequency `zh-Hans` translations for main-app views and `Packages/HermesKit` `Bundle.main` strings; aligned `Customizations/Localization/README.md`.
- **Next candidates (`build9+`)**:
  - Review `build8` multi-module localization report (`module_inventories`) to quantify extension-specific gaps (`NotificationService`, `NotificationContent`, `Widgets`) and `Info.plist` permission strings.
  - Custom UI / theme refinements or user-requested features under `Customizations/`.
- **Tracked externally (do not patch in client)**:
  - **Gateway `Automation` label on manual `/v1/runs` messages**: Root cause confirmed in `NousResearch/hermes-agent#156802` (`v0.23.0`–`v0.23.6` / `main`: `execute_admission` sets `event.internal = True` and `display_kind_for_event` persists `internal_notification`). Project owner decided not to patch local `v0.23.0` Gateway or add client heuristics; monitor upstream fix.

## 3. Verified Baseline (update after each release)

- **Target Release**: `HermesNext 1.0.8 build8`
- **Upstream `vburojevic/hermes` (`upstream-sync`)**: `5cf0a5435c65b61ec4cea730e8edecd9eb77544b` (0 commits behind)
- **Active Release Owner**: Gemini (`1.0.8 / build8`)
