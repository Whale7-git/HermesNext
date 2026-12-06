# HermesNext

Independent distribution of vburojevic/hermes. The upstream MIT license and attribution remain intact.
The upstream-sync branch tracks untouched upstream source. main carries only our small independent additions.
Initial upstream commit: 5cf0a5435c65b61ec4cea730e8edecd9eb77544b.

## Development rules

Read upstream AGENTS.md first. Do not import HermesBuild's message state machine, send guards,
recovery center, queue locks, scroll engine, historical issues or release gates. Keep upstream chat,
protocols, UI, tests and feature behavior intact. Add user-visible features only for concrete needs,
after checking whether upstream already offers them. Prefer isolated changes and upstream fixes.
Never run the studio's signed release pipeline or use its signing credentials.

## iOS distribution

GitHub Actions uses xcode-27, XcodeGen and an unsigned Release build for generic iOS devices.
Scripts/prepare-hermesnext.py adjusts build settings only in the disposable checkout, not in
committed upstream files. The app is HermesNext, bundle ID com.whale7.hermesnext, version 1.0
(initial upstream marketing version), build 1 initially; all three extensions are retained.
The CI artifact includes an IPA, checksum and source metadata. On main the release job publishes
the same IPA from that run. Future builds use manual dispatch on main with a fresh build number;
do not overwrite a published release. For build1, main promotes the already verified setup-branch artifact from run 47498011559
without recompilation, after checking source differences and the pinned IPA checksum.

The IPA is unsigned; re-signing is required. The app and all three extensions need compatible
provisioning and shared App Group and Keychain access groups. Optionally set repository variable
HERMES_SIGNING_TEAM to your own 10-character Apple team ID before building so the embedded
Keychain group has the correct prefix. If the signer changes identifiers, the embedded
HermesAppGroup and HermesKeychainGroup values must match the final signing entitlements.
Do not use the upstream team's identity. Official APNs, associated domains, communication
notifications, shared extension data, iCloud and Live Activities depend on the user's signing
capabilities and have not been validated; iCloud plugin preference sync is disabled in our build.
The upstream pairing URL scheme is intentionally unchanged for compatibility and may conflict
if the official app is also installed. The original Mac update feed is disabled in the overlay.
This workflow distributes iOS only. Test installation and credentials persistence on a device.

Optional release notification: set repository Actions secret BARK_URL to your own Bark device
endpoint (including device key); never put it in Git. If absent, skip notification.
No automatic upstream merge is configured initially: fetch upstream, update upstream-sync
without local changes, review a merge into main, build and test, then release a fresh build number.

## 1.0.2 (build2)

Device-local language preference (system, Simplified Chinese, English) is available in Settings and before gateway setup. The App String Catalog covers common UI vocabulary; untranslated text, dynamic strings and server content may remain English. The fork theme uses the HermesBuild color and size reference while preserving upstream navigation, chat and access-control logic. Check Chinese/English switching, appearance, credentials, active chat and accessibility on a real device; no real-device validation yet. CI caches resolved Swift packages and separates dependency resolution from compilation. The version branch builds a single candidate; only a successful run may merge its matching PR and publish the verified artifact. No upstream business-state code is imported.

## 1.0.3 (build3) — build infrastructure only

Benchmark: https://github.com/Whale7-git/HermesNext/actions/runs/47500023926. Keep upstream Release optimization and use Xcode compiler CAS plus the separate existing Swift package cache. CAS compatibility includes the toolchain (Xcode, SDK, OS, architecture, XcodeGen), package manifests and the unmodified upstream project configuration; bump the explicit CAS schema prefix when compiler flags or build-overlay compatibility changes. Do not hash the overlay's version defaults, since these change each release. Unique run/attempt keys allow refreshed snapshots; the matching prefix allows restoring earlier compatible snapshots. Successful validated IPA builds save the CAS. Cache restore/save action errors are non-blocking; a missing cache uses normal cold compilation. Compiler failures still stop the release. Diagnostics count replay-hit and replay-miss lines (not unique tasks or a measured hit rate).

Release builds run on main after a reviewed PR has merged, so future releases can reuse the default branch cache. A change to Scripts/hermesnext-release.json explicitly requests the release via push; update matching workflow defaults and overlay defaults for future versions, or dispatch main with a fresh build number and version. No automatic builds from old feature branches. The same verified artifact is released, without a second compilation. The first production CAS build is cold; benchmark branch caches are deliberately isolated. Product source, Swift optimization mode, signing behavior, and app identifier are unchanged from build2.

## 1.0.4 (build4) — native localization and customization boundaries

The tracked App, Packages, Push, UITests, project.yml and generated project are identical to
the integrated upstream base. The build checks this before modifying its disposable checkout.
Fork resources live in Customizations/Localization, Customizations/Theme and
Customizations/Components. The overlay applies exact anchors; if a theme anchor changes,
use the complete upstream theme, and if a language-entry anchor changes, keep that upstream
view. An explicit warning is emitted. Never replace an upstream screen wholesale.
The language picker and custom Bundle lookup are removed; iOS uses its per-app language
settings (public openSettingsURLString, UIPrefersShowingLanguageSettings), with an in-app
Settings link and welcome entry. macOS uses System Settings language selection (guidance in
General). iOS may restart the app when changing language. The old internal selection is not
migrated; select the preferred language once in system settings.
The reviewed 528-entry catalog includes all 526 prior translations plus two new UI strings.
The normal compiler emits .stringsdata; an advisory report inventories main-app Localizable
keys, source contexts, missing/unfinished and unobserved keys. It never changes translations,
automatically sends strings to a translator, or blocks releases because of coverage. Review
contexts before adding translations; protocol values, identifiers, prompts and content must
not be translated. For native Xcode localization export use xcodebuild -exportLocalizations
in a prepared disposable checkout. Separate package/extension catalogs and full Mac
extraction remain future work. A future upstream catalog retains its own translations and
new functionality; conflicting legacy resource layouts retain upstream resources with a warning.
New independent components should live in Customizations; any unavoidable tracked source
change needs explicit review and an updated boundary policy. Upstream synchronization itself
still requires review; the release checks report divergence from upstream-sync but do not
automatically merge upstream main. Keep the same single-build CAS, IPA validation and Bark
pipeline. Real-device language switching and layout have not yet been validated.

## 1.0.5 (build5) — Simplified Chinese expansion

Expanded the reviewed catalog from 528 to 1229 entries using the build4 iOS compiler inventory (3,788 extracted keys; 498 originally matched). Prioritize settings, connection/pairing, voice, notification, browser, apps/tools, Bot and common chat controls. Bot Mode is “Bot 模式”; Bot is distinct from the generic agent. Preserve server content, API values and command text. Compiler-discovered strings are not automatically all safe to translate; missing strings still fall back to English. The app's Swift source, overlay implementation and build cache strategy are unchanged. Coverage and UI rendering require the build5 inventory and device validation.

## 1.0.6 (build6) — Chinese chat and onboarding

Added 284 reviewed resource entries based on the build5 compiler report, focusing on chat rows, source labels, approvals, file changes, voice controls and onboarding. Automation is translated as 自动化; the origin classifier is untouched. Do not infer human authorship from message text or hide genuine automation. The build5 report matched 1,196 of 3,788 main app compiler keys; missing translations still use English. No core source changes.

## 1.0.7 (build7) — additional native Chinese resources

Merged 264 unique UI translation entries into the independently published build6 catalog, keeping existing main translations unchanged (including Automation and its reply caption). Prioritize chat, onboarding, Bot routines, boards and Inspector. The 122 overlapping entries from the parallel translation pass retain main's existing translations. No change to message-origin recognition or upstream product source. Actual localization coverage and on-device rendering require the new build report and device validation.

## 1.0.8 (build8) — localization convergence, multi-module inventory & upstream sync

Expanded reviewed Simplified Chinese resources for high-frequency main-app views (Chat, Composer, Sidebar, Bot Chat, Request cards) and `Packages/HermesKit` strings that resolve via `Bundle.main` (Board status/activity, transcript/recovery states, gateway setup & updates, voice, browser steps, widget answers, and notification copy). Extended `Scripts/report-hermesnext-localization.py` to inventory Swift packages (`HermesKit`, `HermesPush`) and iOS extension targets alongside the main app without modifying upstream product source. Added `.github/workflows/upstream-sync.yml` (Ubuntu-only 6-hour & manual upstream check + overlay compatibility dry-run PRs without auto-merge or macOS build cost), `docs/DEVELOPMENT.md`, and `docs/HANDOFF.md`. Aligned `Customizations/Localization/README.md` terminology. Upstream product source and message-origin classification remain untouched; real-device validation remains outstanding.

## 1.0.9 (build9) — Settings subpages & HermesKit localization sweep

Incrementally added reviewed Simplified Chinese (`zh-Hans`) translations covering Settings subpages (`App/Views/Web/` Browser & Passwords/Vault, `App/Views/Plugins/` Plugin Catalog & Review, `App/Views/Memory/` Memory & Review Queue, `App/Views/Checkpoints/` Undo for Files, `App/Views/Talk/` Voice Calls, `App/Views/Onboarding/` & `Welcome/`) as well as `HermesKit`/`HermesPush` dynamic notification and status copy. Preserved all 2,034 existing translations intact. Upstream product source and message-origin classification remain untouched; real-device validation remains outstanding.

## 1.0.10 (build10) — core chat, tasks, search, Inspector & HermesKit localization

Incrementally added reviewed Simplified Chinese (`zh-Hans`) translations covering core chat/conversation/follow-up/talk models, tasks, search, references, push setup, connections, helpers, Inspector, memory/checkpoint/device-setup models, and high-frequency `HermesKit` status/error strings. Preserved all 2,608 existing translations intact and skipped model-bound prompts and pure format tokens. Upstream product source and message-origin classification remain untouched; real-device validation remains outstanding.

## 1.0.11 (build11) — HermesPush module bundle & iOS permission prompts localization

Extended `Scripts/apply-hermesnext-customizations.py` to inject the reviewed `Localizable.xcstrings` into `Packages/HermesKit/Sources/HermesPush/Resources/` at build time (resolving `bundle: .module` lookups such as Lock Screen / Dynamic Island notification wording without modifying tracked upstream files), and added `Customizations/Localization/InfoPlist.xcstrings` to localize all 6 iOS system permission prompts (`NSLocalNetworkUsageDescription`, `NSCameraUsageDescription`, `NSMicrophoneUsageDescription`, `NSSpeechRecognitionUsageDescription`, `NSFaceIDUsageDescription`, `NSPhotoLibraryAddUsageDescription`). Upstream product source and message-origin classification remain untouched; real-device validation remains outstanding.

## 1.0.12 (build12) — iOS soft-keyboard Return-to-send overlay

Extended `Scripts/apply-hermesnext-customizations.py` (`apply_keyboard_send`) to atomically wire `PillUITextView`'s iOS soft-keyboard Return key to HermesNext's existing `sendWithReturn` preference at build time without modifying tracked upstream files. When `Send with Return` is enabled (default), the on-screen keyboard displays the Send key (`.send`) and tapping it triggers `onKey(.send)` (while guarding Chinese IME composition via `textView.markedTextRange == nil` and preserving multi-line paste). When disabled in Settings, the keyboard dynamically reloads to `.default` and inserts newlines as before. Upstream product source and message-origin classification remain untouched; real-device validation remains outstanding.

## 1.0.13 (build13) — compact Chats list Fusion C & custom Gateway ordering

Added two atomic build-time UI overlays in `Scripts/apply-hermesnext-customizations.py` backed by isolated components in `Customizations/Components/` without modifying tracked upstream files:
- **Compact iPhone Chats list (`apply_chat_list_style`, `HermesNextChatListStyle.swift`)**: On the compact iPhone Chats tab (leaving Bots tab, Search, iPad/Mac, top large-title scroll behavior, and bottom Liquid Glass bar untouched), consolidates Tasks / Skills / Projects into a single 3-pill row, groups conversations into Pinned / Today / Yesterday / Earlier sections, and renders each conversation row as an independent 14pt rounded card with subtle hairline border (and soft accent highlight when live/running) while preserving native swipe actions and context menus.
- **Custom Gateway ordering (`apply_gateway_order`, `HermesNextGatewayOrder.swift`)**: Adds a Reorder / Done toggle with native drag-to-reorder in Settings → Hermes Gateways, persisted in `UserDefaults` (`hermesnext.gatewayOrder`) and mirrored in the top-left Gateway switcher menu (`GatewayMenuContent`) without mutating upstream `AppModel` or Keychain storage.

## 1.0.14 (build14) — M-unit token display & Bot Mode reconnect credential refresh

Added two atomic build-time overlays in `Scripts/apply-hermesnext-customizations.py` without modifying tracked upstream files:
- **`UsageFooter.compact` (`apply_usage_millions`)**: Formats token counts `>= 1,000,000` with an `M` suffix (e.g. `9.7M`) instead of thousands-of-K (`9,742.0K`).
- **`BotRoster.reconnectNow` (`apply_bot_reconnect_refresh`)**: Refreshes `BotRoster.client` from the latest Keychain `savedCredential()` before reconnecting so updating Bot Mode sign-in in Edit Gateway works immediately without deleting the gateway or restarting the app.
