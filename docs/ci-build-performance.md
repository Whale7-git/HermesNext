# HermesNext CI build performance — round 1

Measured 2026-12-05, UTC timestamps. Original build1 run [47498011559](https://github.com/Whale7-git/HermesNext/actions/runs/47498011559): 976 s end-to-end.
Controlled benchmark [47500023926](https://github.com/Whale7-git/HermesNext/actions/runs/47500023926), commit `098c25f090c92dd8e5242f324a9e825dae3c2301`, Xcode 27.1 (27A9275), same xcode-27 runner class. All seven jobs succeeded. No official release was produced.

## Results

Job seconds below are rounded elapsed time between first and last timestamped job log lines (includes setup, compilation, cache transfer, packaging and upload; excludes queue time). Xcode seconds are the benchmark script's measured xcodebuild duration. Reduction uses the contemporary no-cache baseline (776 seconds), not the slower historical build1.

| Job | Job seconds | Xcode seconds | Job reduction | Exact compiler log hit/miss lines | IPA bytes |
|---|---:|---:|---:|---:|---:|
| Cold baseline WMO | 776 | 741 | 0% | n/a | 31185303 |
| Cold WMO + CAS | 896 | 861 | -15.5% | 0/345 | 31185302 |
| Cold singlefile -O + CAS | 730 | 693 | 5.9% | 0/385 | 30753571 |
| Warm WMO + CAS | 166 | 106 | 78.6% | 345/0 | 31185304 |
| Warm singlefile -O + CAS | 141 | 87 | 81.8% | 385/0 | 30753568 |
| Edit WMO + CAS | 588 | 538 | 24.2% | 342/3 | 31185302 |
| Edit singlefile -O + CAS | 585 | 535 | 24.6% | 364/21 | 30753575 |

Each warm/edit job ran on a fresh hosted runner and restored the exact cold-run cache key, without restoring DerivedData. The edit appends an unused private function to App/Design/Palette.swift in the disposable checkout and changes CURRENT_PROJECT_VERSION from 1 to 2. Palette.swift is shared across app/notification content/widget targets, so the edit is not representative of every leaf-file change. Source-edit and build-number effects have not yet been isolated.

## Cache evidence

- WMO compressed cache: 348690568 bytes (~333 MiB); cold save ~9 s; warm/edit restore ~16–19 s from action start through restored-key message.
- Singlefile compressed cache: 360049525 bytes (~343 MiB); cold save ~10 s; warm/edit restore ~11–17 s.
- Exact compiler log records are standalone `Cache hit` / `Cache miss` lines. The benchmark script's diagnostic counter incorrectly required a remark/note prefix, so its zero counters are not valid. Counts above were recovered directly from the complete job logs. They are record counts, not time-weighted hit rates or necessarily unique files.
- WMO warm: SwiftCompile aggregate task duration 3.300 s, versus baseline 679.704 s and edit 480.283 s.
- Singlefile warm: SwiftCompile aggregate duration 6.742 s; edit 1129.196 s. Tasks can execute in parallel; aggregate duration is not wall time.
- All jobs generated and validated four arm64 executables (app + three extensions), expected bundle IDs, versions, IPA ZIP integrity and SHA256SUMS, and uploaded an artifact.
- This verifies packaging, not signing, device behavior, launch/scroll performance, or runtime equivalence.

## Recommendation

Keep Release -O and upstream WMO. Enable Xcode's native compilation cache and persist CAS plus cloned Swift packages across CI runs. Use a stable workspace/temp path and cache identity incorporating Xcode build, SDK, architecture, configuration, overlay and dependency lock inputs; restore compatible older keys, save a fresh key on successful builds. Scope access to trusted builds; avoid persisting arbitrary DerivedData by default. Treat a miss as a normal cold build, not a release failure. Do not reuse the benchmark's intentionally run-specific cache key scheme in production. Retain single-candidate IPA promotion.

Do not switch the formal release to singlefile mode yet: it changes the optimization strategy, offers only a three-second edited-build improvement over WMO in this test, and runtime performance is unverified. WMO cache already exceeds the 40% unchanged warm-build target (78.6% reduction) while preserving upstream optimization settings. Edited builds remain roughly 9:48 (24.2% reduction versus contemporary baseline), not the aspirational five-minute goal. Cold WMO CAS is slower than baseline in this one sample. Do not advertise all builds as two minutes.

Further experiments if needed: isolate build-number-only versus app-leaf versus shared-file changes; repeat to account for runner variance; evaluate incremental build-state reuse only with clean-build comparisons and strict invalidation. Before adopting in formal CI, test production cache keys across separate runs and branch scope, confirm compatibility with final signing and test on device. Formal release workflow and upstream app sources remain unchanged.

## Evidence

- [All jobs](https://github.com/Whale7-git/HermesNext/actions/runs/47500023926)
- Baseline job 145611712439; WMO cold 145611712452; WMO warm 145615615811; WMO edit 145615615785; singlefile cold 145611712232; singlefile warm 145615615778; singlefile edit 145615615771.
- Seven artifacts include logs, metrics, toolchain, checksums and unsigned IPA; retention 14 days. Logs remain the authoritative evidence when artifacts expire.
