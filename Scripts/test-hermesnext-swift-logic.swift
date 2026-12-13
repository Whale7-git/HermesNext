#!/usr/bin/env swift
// Standalone Foundation-only logic tests for HermesNext customization algorithms.
// Automatically executed by Scripts/prepare-hermesnext.py on macOS CI (xcode-27).

import Foundation

func check(_ condition: @autoclosure () -> Bool, _ message: String) {
    if !condition() {
        fputs("FAIL: \(message)\n", stderr)
        exit(1)
    }
}

// MARK: - 1. Export MEDIA: stripping outside fenced code blocks (#72)

func stripMediaLinesOutsideCodeFences(_ text: String) -> String {
    let lines = text.components(separatedBy: "\n")
    var inFence = false
    var fenceChar: Character = "`"
    var fenceCount = 0
    var kept: [String] = []

    for line in lines {
        let trimmed = line.trimmingCharacters(in: .whitespaces)
        if let first = trimmed.first, first == "`" || first == "~" {
            let runCount = trimmed.prefix(while: { $0 == first }).count
            if runCount >= 3 {
                if !inFence {
                    inFence = true
                    fenceChar = first
                    fenceCount = runCount
                } else if first == fenceChar && runCount >= fenceCount && trimmed.dropFirst(runCount).trimmingCharacters(in: .whitespaces).isEmpty {
                    inFence = false
                }
            }
        }
        if !inFence && trimmed.hasPrefix("MEDIA:") {
            continue
        }
        kept.append(line)
    }
    return kept.joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines)
}

let mediaSample = """
Here is the summary.
MEDIA: /tmp/voice-123.m4a
```txt
MEDIA: keep-inside-backtick-fence.m4a
```
~~~
MEDIA: keep-inside-tilde-fence.m4a
~~~
MEDIA: /tmp/another.m4a
Done.
"""
let stripped = stripMediaLinesOutsideCodeFences(mediaSample)
check(!stripped.contains("/tmp/voice-123.m4a"), "Top-level MEDIA: line should be stripped")
check(!stripped.contains("/tmp/another.m4a"), "Trailing MEDIA: line should be stripped")
check(stripped.contains("MEDIA: keep-inside-backtick-fence.m4a"), "MEDIA: inside ``` fence must be preserved")
check(stripped.contains("MEDIA: keep-inside-tilde-fence.m4a"), "MEDIA: inside ~~~ fence must be preserved")

// MARK: - 2. Export filename sanitization (#72)

func sanitizeFilename(_ raw: String, dateTag: String = "20261212") -> String {
    let invalid = CharacterSet(charactersIn: "/\\:*?\"<>|\n\r\t")
    let cleaned = raw
        .components(separatedBy: invalid)
        .joined(separator: " ")
        .replacingOccurrences(of: #"\s+"#, with: " ", options: .regularExpression)
        .trimmingCharacters(in: .whitespacesAndNewlines)
    guard !cleaned.isEmpty else { return "HermesNext-Export-\(dateTag)" }
    let truncated = String(cleaned.prefix(48)).trimmingCharacters(in: .whitespacesAndNewlines)
    return "\(truncated)-\(dateTag)"
}

check(sanitizeFilename("   \n/\\:*?\"<>|   ") == "HermesNext-Export-20261212", "Empty/invalid title should use fallback")
check(sanitizeFilename("A/B:C\nReport") == "A B C Report-20261212", "Illegal filename chars should be cleaned")
check(sanitizeFilename(String(repeating: "测", count: 80)).count == 48 + 1 + 8, "Long title should truncate to 48 chars")

// MARK: - 3. Context token & percentage formatting (#70)

func formatTokens(_ count: Int) -> String {
    let value = Swift.max(0, count)
    if value >= 1_000_000 { return String(format: "%.1fM", Double(value) / 1_000_000.0) }
    if value >= 1_000 { return String(format: "%.1fK", Double(value) / 1_000.0) }
    return "\(value)"
}

func formatPercent(_ value: Double) -> String {
    let clamped = Swift.min(Swift.max(value, 0), 100)
    if clamped < 10 && clamped > 0 { return String(format: "%.1f%%", clamped) }
    return String(format: "%.0f%%", clamped.rounded())
}

func remainingTokens(used: Int, max: Int) -> Int {
    Swift.max(0, max - used)
}

check(formatTokens(-10) == "0", "Negative tokens should clamp to 0")
check(formatTokens(950) == "950", "Sub-1K tokens should stay integer")
check(formatTokens(48_200) == "48.2K", "Thousand-scale tokens should use K")
check(formatTokens(1_500_000) == "1.5M", "Million-scale tokens should use M")
check(formatPercent(3.2) == "3.2%", "Small percent should keep 1 decimal")
check(formatPercent(24.4) == "24%", "Double-digit percent should round to integer")
check(formatPercent(140.0) == "100%", "Over-100 percent should clamp to 100%")
check(remainingTokens(used: 210_000, max: 200_000) == 0, "Remaining window must never go negative")
check(remainingTokens(used: 48_200, max: 200_000) == 151_800, "Remaining window should compute exact difference")

print("HermesNext Swift logic tests: ALL PASSED.")
