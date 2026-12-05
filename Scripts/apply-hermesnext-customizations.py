#!/usr/bin/env python3
"""Apply optional UI-only customizations to a disposable build checkout."""
import argparse
import json
import pathlib
import plistlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[1]

def warning(message):
    print("::warning::HermesNext UI overlay: " + message)

def patch(root, path, expected, replacement, name):
    target = root / path
    if not target.is_file():
        warning(f"{name}: source missing; keeping upstream")
        return False
    text = target.read_text()
    if text.count(expected) != 1:
        warning(f"{name}: anchor changed; keeping upstream")
        return False
    target.write_text(text.replace(expected, replacement, 1))
    return True

def apply_theme(root):
    tokens = json.loads((root / "Customizations/Theme/tokens.json").read_text())
    target = root / "App/Design/Theme.swift"
    if not target.is_file():
        warning("theme source missing; keeping upstream theme")
        return False
    text = target.read_text()
    lines = text.splitlines(keepends=True)
    expected = {item["expected"]: item["replacement"] for item in tokens}
    counts = {key: sum(line.rstrip("\r\n") == key for line in lines) for key in expected}
    if any(count != 1 for count in counts.values()):
        warning("theme token changed; keeping complete upstream theme")
        return False
    result = []
    for line in lines:
        body = line.rstrip("\r\n")
        result.append(expected.get(body, body) + line[len(body):])
    target.write_text("".join(result))
    return True

def apply_catalog(root):
    app = root / "App"
    source = root / "Customizations/Localization/Localizable.xcstrings"
    local = json.loads(source.read_text())
    # Draft/unreviewed translations never enter the compiled fork resource.
    for entry in local["strings"].values():
        zh = entry.get("localizations", {}).get("zh-Hans")
        if zh and zh.get("stringUnit", {}).get("state") != "translated":
            del entry["localizations"]["zh-Hans"]
    catalogs = sorted(app.rglob("Localizable.xcstrings"))
    legacy = list(app.rglob("Localizable.strings")) + list(app.rglob("Localizable.stringsdict"))
    if legacy or len(catalogs) > 1:
        warning("upstream localization layout changed; leaving upstream resources untouched")
        return None
    if catalogs:
        target = catalogs[0]
        original = json.loads(target.read_text())
        if original.get("sourceLanguage") != local.get("sourceLanguage"):
            warning("upstream development language changed; keeping upstream catalog")
            return None
        for key, entry in local["strings"].items():
            existing = original["strings"].get(key)
            if existing is None:
                original["strings"][key] = entry
            elif existing.get("shouldTranslate", True):
                incoming = entry.get("localizations", {}).get("zh-Hans")
                if incoming:
                    existing.setdefault("localizations", {}).setdefault("zh-Hans", incoming)
        target.write_text(json.dumps(original, ensure_ascii=False, indent=2) + "\n")
    else:
        target = app / "Resources/Localizable.xcstrings"
        target.write_text(json.dumps(local, ensure_ascii=False, indent=2) + "\n")
    return str(target.relative_to(root))

def apply_language_entry(root):
    destination = root / "App/HermesNext/HermesNextLanguageSettings.swift"
    if destination.exists():
        warning("language component path occupied; keeping upstream Settings")
        return {}
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / "Customizations/Components/HermesNextLanguageSettings.swift", destination)
    settings = "App/Views/Settings/SettingsView.swift"
    results = {}
    a = "            Form {\n                GatewaysSection(editing: $editing, isAddingBot: $isAddingBot)"
    results["phone_settings"] = patch(root, settings, a, a.replace("                GatewaysSection", "                HermesNextLanguageSection()\n                GatewaysSection"), "iPhone Settings")
    a = "        default:\n            Form {\n                AppearanceSection()\n                AboutSection()"
    results["split_settings"] = patch(root, settings, a, a.replace("                AppearanceSection()", "                HermesNextLanguageSection()\n                AppearanceSection()"), "split Settings")
    a = '        Form {\n            Section {\n                Picker("Appearance", selection: $appearance) {'
    results["mac_settings"] = patch(root, "App/Views/Settings/MacSettingsView.swift", a, a.replace("            Section {", "            HermesNextLanguageSection()\n            Section {", 1), "Mac Settings")
    welcome = "App/Views/Welcome/WelcomeTour.swift"
    a = "                WelcomeBrand()\n                    .frame(maxWidth: .infinity, alignment: .leading)\n                    .padding(.horizontal, 20)\n                    .padding(.top, 8)"
    b = "                HStack {\n                    WelcomeBrand()\n                    Spacer(minLength: 8)\n                    HermesNextLanguageButton(iconOnly: true)\n                }\n                .padding(.horizontal, 20)\n                .padding(.top, 8)"
    results["phone_welcome"] = patch(root, welcome, a, b, "iPhone welcome")
    a = "                WelcomeBrand(size: 26)\n                    .padding(.bottom, 26)"
    b = "                HStack {\n                    WelcomeBrand(size: 26)\n                    Spacer(minLength: 8)\n                    HermesNextLanguageButton(iconOnly: true)\n                }\n                .padding(.bottom, 26)"
    results["pad_welcome"] = patch(root, welcome, a, b, "iPad welcome")
    return results

def apply(root):
    catalog = apply_catalog(root)
    plist_path = root / "App/Resources/Info.plist"
    with plist_path.open("rb") as f:
        plist = plistlib.load(f)
    plist["UIPrefersShowingLanguageSettings"] = True
    with plist_path.open("wb") as f:
        plistlib.dump(plist, f, sort_keys=False)
    return {"catalog": catalog, "native_language_settings": True,
            "theme": apply_theme(root), "language_entry": apply_language_entry(root)}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=pathlib.Path)
    args = parser.parse_args()
    result = apply(ROOT)
    print(json.dumps(result, indent=2))
    if args.report:
        args.report.write_text(json.dumps(result, indent=2) + "\n")

if __name__ == "__main__":
    main()
