#!/usr/bin/env python3
"""Apply optional UI-only customizations to a disposable build checkout."""
import argparse
import json
import pathlib
import plistlib
import re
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

def _load_reviewed_catalog(source):
    local = json.loads(source.read_text())
    # Draft/unreviewed translations never enter the compiled fork resource.
    for entry in local["strings"].values():
        zh = entry.get("localizations", {}).get("zh-Hans")
        if zh and zh.get("stringUnit", {}).get("state") != "translated":
            del entry["localizations"]["zh-Hans"]
    return local

def _merge_or_write_catalog(local, search_dir, default_target, table_name, root):
    catalogs = sorted(search_dir.rglob(f"{table_name}.xcstrings"))
    legacy = list(search_dir.rglob(f"{table_name}.strings")) + list(search_dir.rglob(f"{table_name}.stringsdict"))
    if legacy or len(catalogs) > 1:
        warning(f"upstream {table_name} layout in {search_dir.relative_to(root)} changed; leaving upstream resources untouched")
        return None
    if catalogs:
        target = catalogs[0]
        original = json.loads(target.read_text())
        if original.get("sourceLanguage") != local.get("sourceLanguage"):
            warning(f"upstream development language in {target.relative_to(root)} changed; keeping upstream catalog")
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
        target = default_target
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(local, ensure_ascii=False, indent=2) + "\n")
    return str(target.relative_to(root))

def apply_catalog(root):
    app = root / "App"
    source = root / "Customizations/Localization/Localizable.xcstrings"
    local = _load_reviewed_catalog(source)
    return _merge_or_write_catalog(local, app, app / "Resources/Localizable.xcstrings", "Localizable", root)

def _extract_module_patterns(module_dir):
    """Collect regex patterns for String(localized:) literals used in a Swift package target."""
    patterns = []
    literal_re = re.compile(r'String\(localized:\s*"((?:[^"\\]|\\.)*)"')
    interp_re = re.compile(r'\\\([^)]*\)')
    for swift_file in sorted(module_dir.rglob("*.swift")):
        text = swift_file.read_text(errors="replace")
        for m in literal_re.finditer(text):
            raw = m.group(1)
            parts = interp_re.split(raw)
            unescaped = [p.replace('\\"', '"').replace('\\n', '\n').replace('\\\\', '\\') for p in parts]
            regex = "^" + r"%(?:\d+\$)?(?:ll|l)?[@dfs]".join(re.escape(p) for p in unescaped) + "$"
            patterns.append(re.compile(regex))
    return patterns

def apply_hermespush_catalog(root):
    """Inject only HermesPush-scoped reviewed strings into HermesPush's Bundle.module resources.

    Scoping to keys actually referenced by HermesPush avoids Xcode 27 GenerateStringSymbols
    case-collision errors from unrelated main-app strings.
    """
    push_dir = root / "Packages/HermesKit/Sources/HermesPush"
    push_res = push_dir / "Resources"
    if not push_res.is_dir():
        warning("HermesPush Resources dir missing; skipping module catalog")
        return None
    source = root / "Customizations/Localization/Localizable.xcstrings"
    local = _load_reviewed_catalog(source)
    patterns = _extract_module_patterns(push_dir)
    scoped_strings = {}
    for key, entry in local["strings"].items():
        if any(pat.match(key) for pat in patterns):
            scoped_strings[key] = entry
    scoped = {
        "sourceLanguage": local["sourceLanguage"],
        "strings": scoped_strings,
        "version": local.get("version", "1.0"),
    }
    return _merge_or_write_catalog(scoped, push_res, push_res / "Localizable.xcstrings", "Localizable", root)

def apply_infoplist_catalog(root):
    """Inject reviewed InfoPlist.xcstrings for iOS system permission prompts."""
    source = root / "Customizations/Localization/InfoPlist.xcstrings"
    if not source.is_file():
        return None
    app = root / "App"
    local = _load_reviewed_catalog(source)
    return _merge_or_write_catalog(local, app, app / "Resources/InfoPlist.xcstrings", "InfoPlist", root)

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

def apply_keyboard_send(root):
    """Wire iOS soft-keyboard Return key to sendWithReturn atomically."""
    target = root / "App/Views/Composer/PillTextView.swift"
    if not target.is_file():
        warning("keyboard send: source missing; keeping upstream")
        return False
    text = target.read_text()
    patches = [
        (
            '        view.accessibilityLabel = String(localized: "Message")',
            '        view.accessibilityLabel = String(localized: "Message")\n'
            '        view.sendWithReturn = sendWithReturn\n'
            '        view.returnKeyType = sendWithReturn ? .send : .default',
        ),
        (
            "        view.onKey = onKey\n"
            "        view.menuOpen = menuOpen\n"
            "        view.isEditable = isEnabled",
            "        view.onKey = onKey\n"
            "        view.menuOpen = menuOpen\n"
            "        view.sendWithReturn = sendWithReturn\n"
            "        let desiredReturnKey: UIReturnKeyType = sendWithReturn ? .send : .default\n"
            "        if view.returnKeyType != desiredReturnKey {\n"
            "            view.returnKeyType = desiredReturnKey\n"
            "            if view.isFirstResponder {\n"
            "                view.reloadInputViews()\n"
            "            }\n"
            "        }\n"
            "        view.isEditable = isEnabled",
        ),
        (
            "    func textView(_ textView: UITextView, shouldChangeTextIn range: NSRange, replacementText text: String) -> Bool {\n"
            '        // "@writer " typed out in full becomes the pill it names.',
            "    func textView(_ textView: UITextView, shouldChangeTextIn range: NSRange, replacementText text: String) -> Bool {\n"
            '        if text == "\\n", range.length == 0, parent.sendWithReturn, textView.markedTextRange == nil {\n'
            "            return !parent.onKey(.send)\n"
            "        }\n"
            '        // "@writer " typed out in full becomes the pill it names.',
        ),
    ]
    if any(text.count(expected) != 1 for expected, _ in patches):
        warning("keyboard send: anchor changed; keeping upstream")
        return False
    for expected, replacement in patches:
        text = text.replace(expected, replacement, 1)
    target.write_text(text)
    return True

def apply(root):
    catalog = apply_catalog(root)
    hermespush_catalog = apply_hermespush_catalog(root)
    infoplist_catalog = apply_infoplist_catalog(root)
    plist_path = root / "App/Resources/Info.plist"
    with plist_path.open("rb") as f:
        plist = plistlib.load(f)
    plist["UIPrefersShowingLanguageSettings"] = True
    with plist_path.open("wb") as f:
        plistlib.dump(plist, f, sort_keys=False)
    return {
        "catalog": catalog,
        "hermespush_catalog": hermespush_catalog,
        "infoplist_catalog": infoplist_catalog,
        "native_language_settings": True,
        "theme": apply_theme(root),
        "language_entry": apply_language_entry(root),
        "keyboard_send": apply_keyboard_send(root),
    }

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
