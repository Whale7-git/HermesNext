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

- **Completed in PR #8–#13**:
  - Added `.github/workflows/upstream-sync.yml`, `docs/DEVELOPMENT.md`, `docs/HANDOFF.md`, and multi-module localization inventory.
  - Shipped `1.0.8 / build8` (`2,034` entries), `1.0.9 / build9` (`2,608` entries), `1.0.10 / build10` (`4,105` entries, `95.7%` main-app match), and `1.0.11 / build11` (scoped `HermesPush` `Bundle.module` localization + `InfoPlist.xcstrings` for all 6 iOS permission prompts).
- **In progress for `1.0.12 / build12`**:
  - Added atomic build-time overlay `apply_keyboard_send` in `Scripts/apply-hermesnext-customizations.py` wiring iOS soft-keyboard Return key (`returnKeyType` + `UITextViewDelegate`) to HermesNext's existing `sendWithReturn` preference with Chinese IME composition protection (`markedTextRange == nil`), plus unit test coverage in `Scripts/test-hermesnext-customizations.py`.
- **Tracked externally (do not patch in client)**:
  - **Gateway `Automation` label on manual `/v1/runs` messages**: Confirmed in `NousResearch/hermes-agent#156802`. Project owner decided not to patch local `v0.23.0` Gateway or add client heuristics; monitor upstream fix.
  - **Sideloaded APNs push**: Free Apple ID signing lacks `aps-environment` and independent bundle ID cannot use official `push.hermesapp.dev` relay; Bark with `url=hermesapp://` deep link is recommended for free offline notifications.

## 3. Verified Baseline (update after each release)

- **Target Release**: `HermesNext 1.0.12 build12`
- **Upstream `vburojevic/hermes` (`upstream-sync`)**: `5cf0a5435c65b61ec4cea730e8edecd9eb77544b` (0 commits behind)
- **Active Release Owner**: Gemini (`1.0.12 / build12`)
