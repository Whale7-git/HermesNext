import Foundation

/// Pure-Foundation helpers shared between HermesNext UI components and standalone
/// `swiftc` logic tests (#117), keeping a single source of truth for export sanitization,
/// context-usage formatting, and model-ID matching.
nonisolated enum HermesNextPureLogic {
    /// Strips `MEDIA:` internal audio lines only outside fenced code blocks (` ``` ` / `~~~`).
    static func stripMediaLinesOutsideCodeFences(_ text: String) -> String {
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

    static func sanitizeFilename(_ raw: String, dateTag: String) -> String {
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

    static func formatTokens(_ count: Int) -> String {
        let value = Swift.max(0, count)
        if value >= 1_000_000 {
            return String(format: "%.1fM", Double(value) / 1_000_000.0)
        }
        if value >= 1_000 {
            return String(format: "%.1fK", Double(value) / 1_000.0)
        }
        return "\(value)"
    }

    static func formatPercent(_ value: Double) -> String {
        let clamped = Swift.min(Swift.max(value, 0), 100)
        if clamped < 10 && clamped > 0 {
            return String(format: "%.1f%%", clamped)
        }
        return String(format: "%.0f%%", clamped.rounded())
    }

    static func remainingTokens(used: Int, max: Int) -> Int {
        Swift.max(0, max - used)
    }

    /// Normalizes a provider-qualified or suffixed model identifier for loose matching (#114).
    /// Examples:
    /// - `"anthropic/claude-sonnet-4-20250514"` -> `"claude-sonnet-4-20250514"`
    /// - `"openrouter/openai/gpt-5.4:free"` -> `"gpt-5.4"`
    static func normalizedModelID(_ raw: String) -> String {
        var value = raw.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if let slash = value.lastIndex(of: "/") {
            value = String(value[value.index(after: slash)...])
        }
        if let colon = value.firstIndex(of: ":") {
            value = String(value[..<colon])
        }
        return value
    }

    /// Returns true when two model identifiers refer to the same model or versioned alias
    /// (e.g. `"claude-sonnet-4"` vs `"anthropic/claude-sonnet-4-20250514"`).
    static func modelsMatch(_ lhs: String, _ rhs: String) -> Bool {
        let a = normalizedModelID(lhs)
        let b = normalizedModelID(rhs)
        guard !a.isEmpty, !b.isEmpty else { return false }
        if a == b { return true }
        let shorter = a.count <= b.count ? a : b
        let longer = a.count <= b.count ? b : a
        guard longer.hasPrefix(shorter) else { return false }
        let nextIndex = longer.index(longer.startIndex, offsetBy: shorter.count)
        let sep = longer[nextIndex]
        return sep == "-" || sep == "@" || sep == "."
    }
}
