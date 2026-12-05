#!/usr/bin/env python3
"""Check the local translation catalog and format placeholders without Xcode."""
import collections
import json
import pathlib
import re
root = pathlib.Path(__file__).resolve().parents[1]
def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate key: " + key)
        result[key] = value
    return result
catalog = json.loads((root / "App/Resources/Localizable.xcstrings").read_text(), object_pairs_hook=unique)
assert catalog["sourceLanguage"] == "en"
strings = catalog["strings"]
for key, entry in strings.items():
    unit = entry["localizations"]["zh-Hans"]["stringUnit"]
    assert unit["state"] == "translated" and unit["value"].strip(), key
    fmt = r"%(?:lld|@)"
    assert collections.Counter(re.findall(fmt, key)) == collections.Counter(re.findall(fmt, unit["value"])), key
for key in ("Settings", "Interface language", "System default", "New Chat", "Send", "Deny", "Allow Once"):
    assert key in strings, key
print(f"Validated {len(strings)} Simplified Chinese entries.")
