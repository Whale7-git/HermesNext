#!/bin/bash
# Experiments only. No release, signing, or persistent product-source modifications.
set -euo pipefail
mode="${1:?wmo or singlefile}"
phase="${2:?seed, version, resource, leaf, shared}"
state="${3:?cas or dd}"
case "$mode" in wmo|singlefile) ;; *) exit 2;; esac
case "$phase" in seed|version|resource|leaf|shared) ;; *) exit 2;; esac
case "$state" in cas|dd) ;; *) exit 2;; esac
out="$GITHUB_WORKSPACE/benchmark-v2-out"
mkdir -p "$out"
export BUILD_NUMBER=4 MARKETING_VERSION=1.0.4
if [[ "$phase" == version || "$phase" == leaf || "$phase" == shared ]]; then
  export BUILD_NUMBER=5 MARKETING_VERSION=1.0.5
fi
export BENCH_PHASE="$phase"
start="$(date +%s)"
# Exercise the same fork overlay and tests as production.
python3 Scripts/check-hermesnext-localization.py
python3 Scripts/test-hermesnext-customizations.py
python3 Scripts/prepare-hermesnext.py
python3 Scripts/apply-hermesnext-customizations.py --report "$RUNNER_TEMP/hermesnext-customizations.json"
python3 - <<'PY'
import json, os, pathlib
phase = os.environ["BENCH_PHASE"]
if phase == "resource":
    report = json.loads((pathlib.Path(os.environ["RUNNER_TEMP"])/"hermesnext-customizations.json").read_text())
    p = pathlib.Path(report["catalog"])
    j = json.loads(p.read_text())
    entry = j["strings"]["Interface language"]
    zh = entry["localizations"]["zh-Hans"]["stringUnit"]
    zh["value"] = "界面语言（构建实验V2）"
    p.write_text(json.dumps(j, ensure_ascii=False, indent=2)+"\n")
elif phase == "leaf":
    p = pathlib.Path("App/HermesNext/HermesNextLanguageSettings.swift")
    s = p.read_text()
    old = '.accessibilityIdentifier("HermesNextLanguage")'
    assert s.count(old) == 1
    p.write_text(s.replace(old, '.accessibilityIdentifier("HermesNextLanguageBenchmarkV2Probe")'))
elif phase == "shared":
    # A real color change in a source shared by the app and extensions.
    p = pathlib.Path("App/Design/Palette.swift")
    s = p.read_text()
    old = 'red: 0, green: 0, blue: 0, opacity: 0.0706'
    assert s.count(old) == 1
    p.write_text(s.replace(old, 'red: 0, green: 0, blue: 0, opacity: 0.0716'))
PY
xcodegen generate
dd="$RUNNER_TEMP/hermesnext-build"
cas="$RUNNER_TEMP/hermesnext-cas"
spm="$RUNNER_TEMP/hermesnext-packages"
mkdir -p "$cas" "$spm"
if [[ "$phase" == seed || "$state" == cas ]]; then
  test ! -e "$dd"
else
  test -d "$dd/Build/Intermediates.noindex/XCBuildData"
fi
echo "mode=$mode phase=$phase state=$state version=$MARKETING_VERSION build=$BUILD_NUMBER"
xcodebuild -version
# Keep package resolution as in the formal workflow, and measure separately.
t="$(date +%s)"
xcodebuild -resolvePackageDependencies -project Hermes.xcodeproj -scheme Hermes \
  -clonedSourcePackagesDirPath "$spm" 2>&1 | tee "$out/resolve.log"
resolve_seconds=$(( $(date +%s) - t ))
flags=("-showBuildTimingSummary")
if [[ "$mode" == singlefile ]]; then
  flags+=("SWIFT_COMPILATION_MODE=singlefile" "SWIFT_OPTIMIZATION_LEVEL=-O")
fi
t="$(date +%s)"
xcodebuild "${flags[@]}" -project Hermes.xcodeproj -scheme Hermes -configuration Release \
  -destination 'generic/platform=iOS' -derivedDataPath "$dd" \
  -clonedSourcePackagesDirPath "$spm" -disableAutomaticPackageResolution \
  COMPILATION_CACHE_ENABLE_CACHING=YES COMPILATION_CACHE_ENABLE_DIAGNOSTIC_REMARKS=YES \
  "COMPILATION_CACHE_CAS_PATH=$cas" CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO \
  CODE_SIGN_IDENTITY="" DEVELOPMENT_TEAM="" PROVISIONING_PROFILE_SPECIFIER="" PROVISIONING_PROFILE="" \
  COMPILER_INDEX_STORE_ENABLE=NO build 2>&1 | tee "$out/xcodebuild.log"
xcode_seconds=$(( $(date +%s) - t ))
grep -F '** BUILD SUCCEEDED **' "$out/xcodebuild.log"
export APP_PATH="$dd/Build/Products/Release-iphoneos/Hermes.app"
python3 - <<'PY'
import hashlib, os, pathlib, plistlib, subprocess
app = pathlib.Path(os.environ["APP_PATH"])
bundles = [(app, "com.whale7.hermesnext")]
for name in ("HermesNotificationService", "HermesNotificationContent", "HermesWidgets"):
    bundles.append((app/"PlugIns"/(name+".appex"), "com.whale7.hermesnext."+name.removeprefix("Hermes")))
for bundle, expected in bundles:
    p = plistlib.loads((bundle/"Info.plist").read_bytes())
    assert p["CFBundleIdentifier"] == expected
    assert p["CFBundleVersion"] == os.environ["BUILD_NUMBER"]
    assert p["CFBundleShortVersionString"] == os.environ["MARKETING_VERSION"]
    assert "iPhoneOS" in p["CFBundleSupportedPlatforms"]
    exe = bundle/p["CFBundleExecutable"]
    assert exe.is_file()
    assert "arm64" in subprocess.check_output(["lipo","-archs",str(exe)],text=True).split()
    print(expected, p["CFBundleVersion"], p["CFBundleShortVersionString"], hashlib.sha256(exe.read_bytes()).hexdigest())
assert len(list((app/"PlugIns").glob("*.appex"))) == 3
strings = app/"zh-Hans.lproj/Localizable.strings"
assert strings.is_file()
s = plistlib.loads(subprocess.check_output(["plutil","-convert","xml1","-o","-",str(strings)]))
if os.environ["BENCH_PHASE"] == "resource":
    assert s["Interface language"] == "界面语言（构建实验V2）", s.get("Interface language")
if os.environ["BENCH_PHASE"] == "leaf":
    assert b"HermesNextLanguageBenchmarkV2Probe" in (app/"Hermes").read_bytes(), "stale executable"
print("Bundle and edited-resource/leaf assertions passed")
PY
mkdir -p "$RUNNER_TEMP/benchmark-v2-ipa/Payload"
ditto "$APP_PATH" "$RUNNER_TEMP/benchmark-v2-ipa/Payload/Hermes.app"
ipa="$out/HermesNext-benchmark.ipa"
(cd "$RUNNER_TEMP/benchmark-v2-ipa" && zip -q -r -y "$ipa" Payload)
unzip -tq "$ipa"
(cd "$out" && shasum -a 256 HermesNext-benchmark.ipa > SHA256SUMS)
printf 'mode=%s\nphase=%s\nstate=%s\nsource=%s\nresolve_seconds=%s\nxcode_seconds=%s\nscript_seconds=%s\nipa_bytes=%s\n' \
  "$mode" "$phase" "$state" "$GITHUB_SHA" "$resolve_seconds" "$xcode_seconds" "$(( $(date +%s) - start ))" "$(stat -f%z "$ipa")" > "$out/metrics.txt"
python3 - <<'PY'
import pathlib,re
p=pathlib.Path("benchmark-v2-out")
lines=(p/"xcodebuild.log").read_text(errors="replace").splitlines()
with (p/"metrics.txt").open("a") as f:
    for word in ("hit","miss"):
        standalone=sum(bool(re.fullmatch(r"\s*Cache "+word+r"\s*",l,re.I)) for l in lines)
        replay=sum(bool(re.search(r"note:\s*replay cache "+word+r"\b",l,re.I)) for l in lines)
        f.write(f"standalone_{word}={standalone}\nreplay_{word}={replay}\n")
PY
du -sk "$dd" "$cas" "$spm" | tee "$out/cache-sizes.txt"
cat "$out/metrics.txt"
{
  echo '~~~'
  cat "$out/metrics.txt" "$out/cache-sizes.txt" "$out/SHA256SUMS"
  echo '~~~'
} >> "$GITHUB_STEP_SUMMARY"
