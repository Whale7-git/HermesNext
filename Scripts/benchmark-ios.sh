#!/bin/bash
# Benchmark-only. Never signs, publishes or modifies committed product sources.
set -euo pipefail
mode="${1:?baseline, wmo-cas, singlefile-cas}"
phase="${2:?cold, warm, edit}"
case "$mode" in baseline|wmo-cas|singlefile-cas) ;; *) exit 2;; esac
case "$phase" in cold|warm|edit) ;; *) exit 2;; esac
out="$GITHUB_WORKSPACE/benchmark-out"
mkdir -p "$out"
export BUILD_NUMBER=1
if [[ "$phase" == edit ]]; then
  export BUILD_NUMBER=2
  # A new, unused function models a small app-source edit without changing user behavior.
  # It is never committed or released.
  printf '\nprivate func hermesNextCIBenchmarkProbe() -> Int { 42 }\n' >> App/Design/Palette.swift
fi
python3 Scripts/prepare-hermesnext.py
xcodegen generate
dd="$RUNNER_TEMP/hermesnext-build"
test ! -e "$dd"
flags=("-showBuildTimingSummary")
if [[ "$mode" != baseline ]]; then
  mkdir -p "$RUNNER_TEMP/hermesnext-cas" "$RUNNER_TEMP/hermesnext-spm"
  flags+=("-clonedSourcePackagesDirPath" "$RUNNER_TEMP/hermesnext-spm"
    "COMPILATION_CACHE_ENABLE_CACHING=YES"
    "COMPILATION_CACHE_ENABLE_DIAGNOSTIC_REMARKS=YES"
    "COMPILATION_CACHE_CAS_PATH=$RUNNER_TEMP/hermesnext-cas")
fi
if [[ "$mode" == singlefile-cas ]]; then
  flags+=("SWIFT_COMPILATION_MODE=singlefile" "SWIFT_OPTIMIZATION_LEVEL=-O")
fi
echo "mode=$mode phase=$phase build=$BUILD_NUMBER"
xcodebuild -version | tee "$out/toolchain.txt"
xcrun --sdk iphoneos --show-sdk-build-version | tee -a "$out/toolchain.txt"
sw_vers | tee -a "$out/toolchain.txt"
sysctl hw.ncpu hw.memsize | tee -a "$out/toolchain.txt"
start="$(date +%s)"
set +e
xcodebuild -project Hermes.xcodeproj -scheme Hermes -configuration Release \
  -destination 'generic/platform=iOS' -derivedDataPath "$dd" \
  CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY="" \
  DEVELOPMENT_TEAM="" PROVISIONING_PROFILE_SPECIFIER="" PROVISIONING_PROFILE="" \
  COMPILER_INDEX_STORE_ENABLE=NO "${flags[@]}" build \
  2>&1 | tee "$out/xcodebuild.log"
rc=${PIPESTATUS[0]}
set -e
elapsed=$(( $(date +%s) - start ))
printf 'mode=%s\nphase=%s\nsource=%s\nbuild=%s\nxcode_seconds=%s\nxcode_exit=%s\n' \
  "$mode" "$phase" "$GITHUB_SHA" "$BUILD_NUMBER" "$elapsed" "$rc" > "$out/metrics.txt"
echo "XCODE_SECONDS=$elapsed"
if [[ "$rc" != 0 ]]; then cat "$out/metrics.txt" >> "$GITHUB_STEP_SUMMARY"; exit "$rc"; fi
grep -F '** BUILD SUCCEEDED **' "$out/xcodebuild.log"
app="$dd/Build/Products/Release-iphoneos/Hermes.app"
export APP_PATH="$app"
python3 - <<'PY'
import os, pathlib, plistlib, subprocess
app=pathlib.Path(os.environ["APP_PATH"])
bundles=[(app,"com.whale7.hermesnext")]
for name in ("HermesNotificationService","HermesNotificationContent","HermesWidgets"):
    bundles.append((app/"PlugIns"/(name+".appex"),"com.whale7.hermesnext."+name.removeprefix("Hermes")))
for bundle,expected in bundles:
    with (bundle/"Info.plist").open("rb") as f: p=plistlib.load(f)
    assert p["CFBundleIdentifier"]==expected, (bundle,p["CFBundleIdentifier"])
    assert p["CFBundleVersion"]==os.environ["BUILD_NUMBER"]
    assert "iPhoneOS" in p["CFBundleSupportedPlatforms"]
    exe=bundle/p["CFBundleExecutable"]
    assert exe.is_file()
    arches=subprocess.check_output(["lipo","-archs",str(exe)],text=True).split()
    assert "arm64" in arches, (exe,arches)
    print(expected,p["CFBundleShortVersionString"],p["CFBundleVersion"],arches,exe.stat().st_size)
assert len(list((app/"PlugIns").glob("*.appex")))==3
PY
mkdir -p "$RUNNER_TEMP/benchmark-ipa/Payload"
ditto "$app" "$RUNNER_TEMP/benchmark-ipa/Payload/Hermes.app"
ipa="$out/HermesNext-benchmark.ipa"
(cd "$RUNNER_TEMP/benchmark-ipa" && zip -q -r -y "$ipa" Payload)
unzip -tq "$ipa"
(cd "$out" && shasum -a 256 HermesNext-benchmark.ipa > SHA256SUMS)
printf 'ipa_bytes=%s\n' "$(stat -f%z "$ipa")" >> "$out/metrics.txt"
# Count cache diagnostics from actual log, do not infer hits from successful compilation.
python3 - <<'PY'
import pathlib,re
p=pathlib.Path("benchmark-out")
s=(p/"xcodebuild.log").read_text(errors="replace")
lines=[l for l in s.splitlines() if re.search(r"cache.*(?:hit|miss)|(?:hit|miss).*cache",l,re.I) and re.search(r"remark:|note:",l,re.I)]
(p/"cache-diagnostics.txt").write_text("\n".join(lines)+"\n")
with (p/"metrics.txt").open("a") as f:
    for word in ("hit","miss"):
        f.write(f"diagnostic_{word}_lines={sum(bool(re.search(r'\\b'+word+r's?\\b',l,re.I)) for l in lines)}\n")
PY
for d in "$RUNNER_TEMP/hermesnext-cas" "$RUNNER_TEMP/hermesnext-spm"; do
  if [[ -d "$d" ]]; then du -sk "$d" | tee -a "$out/cache-sizes.txt"; fi
done
cat "$out/metrics.txt"
{
  echo "### $mode / $phase"
  echo '~~~'
  cat "$out/metrics.txt" "$out/toolchain.txt" "$out/SHA256SUMS"
  [[ ! -f "$out/cache-sizes.txt" ]] || cat "$out/cache-sizes.txt"
  echo '~~~'
} >> "$GITHUB_STEP_SUMMARY"
