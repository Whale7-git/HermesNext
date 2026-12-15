#!/usr/bin/env python3
"""Prepare an independent unsigned iOS build in the disposable CI checkout.

Keep upstream files pristine in Git; only edit the generated build inputs at build time.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

root = pathlib.Path(__file__).resolve().parents[1]
project = root / "project.yml"
release = json.loads((root / "Scripts/hermesnext-release.json").read_text())
text = project.read_text()
bundle = "com.whale7.hermesnext"
team = os.environ.get("HERMES_SIGNING_TEAM", "").strip()
build = os.environ.get("BUILD_NUMBER", "").strip() or str(release["build"])
version = os.environ.get("MARKETING_VERSION", "").strip() or str(release["version"])
if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
    sys.exit("MARKETING_VERSION must be major.minor.patch")
if not re.fullmatch(r"[1-9][0-9]{0,8}", build):
    sys.exit("BUILD_NUMBER must be a positive integer (1–9 digits)")
if team and not re.fullmatch(r"[A-Z0-9]{10}", team):
    sys.exit("HERMES_SIGNING_TEAM must be a 10-character Apple team ID")

def replace_required(old, new):
    global text
    if old not in text:
        sys.exit("Upstream project setting changed: " + old)
    text = text.replace(old, new)

replace_required("bundleIdPrefix: co.caffeinatedcode", "bundleIdPrefix: com.whale7")
replace_required("co.caffeinatedcode.hermes", bundle)
replace_required("HERMES_KEYCHAIN_PREFIX: 29ZNGBT83H.", 'HERMES_KEYCHAIN_PREFIX: "' + (team + "." if team else "") + '"')
replace_required("DEVELOPMENT_TEAM: 29ZNGBT83H", 'DEVELOPMENT_TEAM: "' + team + '"')
replace_required('MARKETING_VERSION: "1.0"', 'MARKETING_VERSION: "' + version + '"')
replace_required('CURRENT_PROJECT_VERSION: "1"', 'CURRENT_PROJECT_VERSION: "' + build + '"')
replace_required("INFOPLIST_KEY_CFBundleDisplayName: Hermes\n", "INFOPLIST_KEY_CFBundleDisplayName: HermesNext\n")
replace_required("INFOPLIST_KEY_CFBundleDisplayName: Hermes Dev", "INFOPLIST_KEY_CFBundleDisplayName: HermesNext Dev")
# An independent URL scheme would also need upstream pairing parser changes.
# Preserve the upstream scheme for now; avoid changing chat/pairing business code.
# A sideloaded app cannot assume that it has the official iCloud capability.
replace_required("HERMES_ICLOUD_KEY_VALUE_SYNC: YES", "HERMES_ICLOUD_KEY_VALUE_SYNC: NO")
# Do not point a separately distributed Mac build at the official update feed.
replace_required("HERMES_APPCAST_URL: https://github.com/vburojevic/hermes-releases/releases/latest/download/appcast.xml", 'HERMES_APPCAST_URL: ""')
replace_required("HERMES_SPARKLE_PUBLIC_KEY: IUPLRKpg3gIVLpvG7a59SUTYCB6j707Jwmk9oYNlP4c=", 'HERMES_SPARKLE_PUBLIC_KEY: ""')
# Route HermesShare extension hand-offs directly to HermesNext in Release builds while keeping main app's
# HERMES_URL_SCHEME as hermesapp (apply_url_scheme appends hermesnext so both schemes remain registered).
replace_required(
    "        CODE_SIGN_ENTITLEMENTS: Share/Share.entitlements\n"
    "        HERMES_URL_SCHEME: hermesapp\n",
    "        CODE_SIGN_ENTITLEMENTS: Share/Share.entitlements\n"
    "        HERMES_URL_SCHEME: hermesnext\n",
)
replace_required(
    "        Release:\n"
    "          HERMES_URL_SCHEME: hermesapp\n"
    '          "CODE_SIGN_STYLE[sdk=iphoneos*]": Manual\n'
    '          "CODE_SIGN_IDENTITY[sdk=iphoneos*]": Apple Distribution\n'
    '          "PROVISIONING_PROFILE_SPECIFIER[sdk=iphoneos*]": Hermes Share App Store\n',
    "        Release:\n"
    "          HERMES_URL_SCHEME: hermesnext\n"
    '          "CODE_SIGN_STYLE[sdk=iphoneos*]": Manual\n'
    '          "CODE_SIGN_IDENTITY[sdk=iphoneos*]": Apple Distribution\n'
    '          "PROVISIONING_PROFILE_SPECIFIER[sdk=iphoneos*]": Hermes Share App Store\n',
)
project.write_text(text)

# Build-time overlaid CHANGELOG.md: prepend HermesNext release history above upstream's "## 1.0 beta"
# so Settings -> Version History shows HermesNext builds on top while keeping Git CHANGELOG.md untouched.
hn_changelog = root / "Customizations/CHANGELOG-hermesnext.md"
upstream_changelog = root / "CHANGELOG.md"
if hn_changelog.is_file() and upstream_changelog.is_file():
    up_text = upstream_changelog.read_text(encoding="utf-8")
    hn_text = hn_changelog.read_text(encoding="utf-8").strip()
    marker = "\n## 1.0 beta\n"
    if marker in up_text and "## HermesNext " not in up_text:
        upstream_changelog.write_text(
            up_text.replace(marker, "\n" + hn_text + "\n" + marker, 1),
            encoding="utf-8",
        )

stability_test = root / "Scripts/test-hermesnext-stability-overlays.py"
stability_apply = root / "Scripts/apply-hermesnext-stability-overlays.py"
if stability_test.is_file():
    subprocess.run([sys.executable, str(stability_test)], check=True)
if stability_apply.is_file():
    subprocess.run([sys.executable, str(stability_apply), "--report", str(root / ".hermesnext-stability-report.json")], check=True)

voice_test = root / "Scripts/test-hermesnext-voice-overlays.py"
voice_apply = root / "Scripts/apply-hermesnext-voice-overlays.py"
if voice_test.is_file():
    subprocess.run([sys.executable, str(voice_test)], check=True)
if voice_apply.is_file():
    subprocess.run([sys.executable, str(voice_apply), "--report", str(root / ".hermesnext-voice-report.json")], check=True)

ux_test = root / "Scripts/test-hermesnext-ux-overlays.py"
ux_apply = root / "Scripts/apply-hermesnext-ux-overlays.py"
if ux_test.is_file():
    subprocess.run([sys.executable, str(ux_test)], check=True)
if ux_apply.is_file():
    subprocess.run([sys.executable, str(ux_apply), "--report", str(root / ".hermesnext-ux-report.json")], check=True)

chat_tools_test = root / "Scripts/test-hermesnext-chat-tools-overlays.py"
chat_tools_apply = root / "Scripts/apply-hermesnext-chat-tools-overlays.py"
if chat_tools_test.is_file():
    subprocess.run([sys.executable, str(chat_tools_test)], check=True)
if chat_tools_apply.is_file():
    subprocess.run([sys.executable, str(chat_tools_apply), "--report", str(root / ".hermesnext-chat-tools-report.json")], check=True)

swift_logic_test = root / "Scripts/test-hermesnext-swift-logic.swift"
if swift_logic_test.is_file() and shutil.which("swiftc"):
    import tempfile
    pure_components = [
        root / "Customizations/Components/HermesNextPureLogic.swift",
        root / "Customizations/Components/HermesNextImageOwnership.swift",
    ]
    existing_components = [str(p) for p in pure_components if p.is_file()]
    with tempfile.TemporaryDirectory(prefix="hermesnext-swift-logic-") as tmp_dir:
        bin_path = str(pathlib.Path(tmp_dir) / "hermesnext-swift-logic-tests")
        subprocess.run(["swiftc", "-O", *existing_components, str(swift_logic_test), "-o", bin_path], check=True)
        subprocess.run([bin_path], check=True)

waiting_migration_test = root / "Scripts/test-hermesnext-waiting-queue-migration.py"
if waiting_migration_test.is_file() and shutil.which("swift"):
    subprocess.run([sys.executable, str(waiting_migration_test)], check=True)

print("HermesNext build", build, "prepared; upstream source remains unchanged in Git.")
