#!/usr/bin/env python3
"""Validate our translation resource; missing translations never gate a release."""
import collections
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
CATALOG = ROOT / "Customizations/Localization/Localizable.xcstrings"

def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate key: " + key)
        result[key] = value
    return result

# Preserve argument types and order. Positional forms may reorder them explicitly.
# The reviewed resource uses %@ and %lld; support other standard printf forms too.
FORMAT = re.compile(r"%%|%(?:(\d+)\$)?([-+ #0]*\d*(?:\.\d+)?(?:hh|ll|h|l|z|t|j|L)?[diouxXfFeEgGaAcCsSp@])")

def signature(text):
    matches = [m for m in FORMAT.finditer(text) if m.group(0) != "%%"]
    positional = any(m.group(1) for m in matches)
    if positional and not all(m.group(1) for m in matches):
        raise ValueError("Mixed positional and sequential format arguments")
    # Include width, precision, length and type. Exact compatibility is intentional.
    return collections.Counter((int(m.group(1)) if positional else i, m.group(2))
                               for i, m in enumerate(matches, 1))

def validate(catalog):
    assert catalog["sourceLanguage"] == "en"
    translated = 0
    missing = 0
    for key, entry in catalog["strings"].items():
        if not entry.get("shouldTranslate", True):
            continue
        zh = entry.get("localizations", {}).get("zh-Hans")
        if not zh:
            missing += 1
            continue
        # Current fork resource is a reviewed flat catalog. Do not silently accept
        # complex substitutions/plurals until their format semantics are reviewed.
        unit = zh.get("stringUnit")
        if not unit:
            raise ValueError(f"Unsupported translation shape; review before importing: {key}")
        if unit.get("state") != "translated":
            missing += 1
            continue
        value = unit.get("value", "")
        if not value.strip():
            raise ValueError(f"Empty translation: {key}")
        if signature(key) != signature(value):
            raise ValueError(f"Format argument mismatch: {key!r}")
        translated += 1
    return translated, missing

OVERLAY_CATALOG = ROOT / "Customizations/Localization/Localizable.overlay.xcstrings"

# Existing reviewed wording overrides; exact layer/value tuples detect new conflicts without
# changing unrelated shipped translations.
REVIEWED_CROSS_LAYER_OVERRIDES = {'%lld earlier helpers finished while the app was away.': (('Localizable.overlay.xcstrings', '应用切后台期间有 %lld 个较早的助手已完成。'),
                                                           ('zh-Hans-hermesnext.json', '另有 %lld 个助手在后台期间已完成。')),
 '1 earlier helper finished while the app was away.': (('Localizable.overlay.xcstrings', '应用切后台期间有 1 个较早的助手已完成。'),
                                                       ('zh-Hans-hermesnext.json', '另有 1 个助手在后台期间已完成。')),
 'Active': (('Localizable.xcstrings', '已启用'), ('zh-Hans-hermesnext.json', '已生效')),
 'Close Tab': (('Localizable.xcstrings', '关闭标签页'), ('zh-Hans-hermesnext.json', '关闭标签')),
 'Enabled': (('Localizable.xcstrings', '已启用'), ('zh-Hans-hermesnext.json', '已开启')),
 "Hermes couldn't finish this reply": (('Localizable.overlay.xcstrings', 'Hermes 未能完成此次回复'),
                                       ('zh-Hans-upstream.json', 'Hermes 未能完成此回复')),
 'Hermes stopped waiting before your answer got there · %@': (('Localizable.xcstrings', '你的回复送达前，Hermes 已停止等待 · %@'),
                                                              ('zh-Hans-upstream.json', '你的回复送达前 Hermes 已停止等待 · %@')),
 'Steer': (('Localizable.xcstrings', '中途引导'), ('zh-Hans-upstream.json', '引导')),
 'Team unavailable': (('Localizable.overlay.xcstrings', '团队不可用'), ('zh-Hans-hermesnext.json', '协作团队不可用')),
 "This chat can't send pictures.": (('Localizable.overlay.xcstrings', '此对话不支持发送图片。'),
                                    ('zh-Hans-upstream.json', '此对话无法发送图片。')),
 'This helper team is no longer active or has no saved record.': (('Localizable.overlay.xcstrings',
                                                                   '该助手团队已不再活跃，或没有已保存的记录。'),
                                                                  ('zh-Hans-hermesnext.json', '该协作团队已结束或暂无保存记录。')),
 'Unknown': (('Localizable.overlay.xcstrings', '未知'), ('zh-Hans-hermesnext.json', '未知状态'))}


def validate_cross_layer(layers):
    by_key = {}
    for name, translations in layers:
        for key, value in translations.items():
            by_key.setdefault(key, []).append((name, value))
    conflicts = {
        key: tuple(entries)
        for key, entries in by_key.items()
        if len({value for _, value in entries}) > 1
    }
    for key in sorted(set(conflicts) | set(REVIEWED_CROSS_LAYER_OVERRIDES)):
        if conflicts.get(key) != REVIEWED_CROSS_LAYER_OVERRIDES.get(key):
            raise ValueError(f"Unreviewed cross-layer translation change for {key!r}: {conflicts.get(key)!r}")


def translated_values(catalog):
    values = {}
    for key, entry in catalog["strings"].items():
        unit = entry.get("localizations", {}).get("zh-Hans", {}).get("stringUnit", {})
        if unit.get("state") == "translated":
            values[key] = unit["value"]
    return values


if __name__ == "__main__":
    data = json.loads(CATALOG.read_text(), object_pairs_hook=unique)
    translated, missing = validate(data)
    layers = [(CATALOG.name, translated_values(data))]
    if OVERLAY_CATALOG.is_file():
        overlay_data = json.loads(OVERLAY_CATALOG.read_text(), object_pairs_hook=unique)
        ov_t, ov_m = validate(overlay_data)
        layers.append((OVERLAY_CATALOG.name, translated_values(overlay_data)))
        translated += ov_t
        missing += ov_m
    extra_count = 0
    for extra_json in sorted((ROOT / "Customizations/Localization").glob("zh-Hans-*.json")):
        mapping = json.loads(extra_json.read_text(), object_pairs_hook=unique)
        for key, value in mapping.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Empty or invalid translation in {extra_json.name}: {key!r}")
            if signature(key) != signature(value):
                raise ValueError(f"Format argument mismatch in {extra_json.name}: {key!r}")
            extra_count += 1
        layers.append((extra_json.name, mapping))
    validate_cross_layer(layers)
    print(f"Reviewed Chinese catalog: {translated} translated, {missing} missing/unfinished, {extra_count} extra zh-Hans JSON entries validated; missing translations are allowed.")
