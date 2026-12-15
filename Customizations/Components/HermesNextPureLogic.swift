import Foundation

/// Pure-Foundation helpers shared between HermesNext UI components and standalone
/// `swiftc` logic tests (#117, #134), keeping a single source of truth for export sanitization,
/// context-usage formatting, model-ID matching, and Magpie read-only quota parsing/matching.
private nonisolated struct HermesNextLossyQuotaCard: Decodable {
    let card: HermesNextMagpieQuotaCard?

    init(from decoder: Decoder) throws {
        self.card = try? HermesNextMagpieQuotaCard(from: decoder)
    }
}

private nonisolated struct HermesNextLossyQuotaWindow: Decodable {
    let window: HermesNextMagpieQuotaWindow?

    init(from decoder: Decoder) throws {
        self.window = try? HermesNextMagpieQuotaWindow(from: decoder)
    }
}

private extension KeyedDecodingContainer {
    nonisolated func decodeFlexibleBalance(forKey key: Key) -> String? {
        if let str = try? decodeIfPresent(String.self, forKey: key) {
            return str
        }
        if let intVal = try? decodeIfPresent(Int.self, forKey: key) {
            return String(intVal)
        }
        if let dblVal = try? decodeIfPresent(Double.self, forKey: key) {
            return HermesNextPureLogic.formatBalanceNumber(dblVal)
        }
        return nil
    }
}

nonisolated struct HermesNextMagpieQuotaResponse: Codable, Sendable, Equatable {
    let object: String?
    let data: [HermesNextMagpieQuotaCard]
}

extension HermesNextMagpieQuotaResponse {
    private enum CodingKeys: String, CodingKey {
        case object, data
    }

    nonisolated init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        self.object = try container.decodeIfPresent(String.self, forKey: .object)
        // Per-card fault tolerance (#136): require `data` to be a valid JSON array,
        // while safely skipping individual unknown/malformed cards so one provider cannot break the whole list.
        let rawCards = try container.decode([HermesNextLossyQuotaCard].self, forKey: .data)
        self.data = rawCards.compactMap(\.card)
    }
}

nonisolated struct HermesNextMagpieErrorEnvelope: Codable, Sendable, Equatable {
    struct Detail: Codable, Sendable, Equatable {
        let code: String?
        let message: String?
    }
    let error: Detail?
}

nonisolated struct HermesNextMagpieQuotaWindow: Codable, Sendable, Identifiable, Equatable {
    let name: String
    let used: Double?
    let remaining: Double?
    let resetsAt: String?
    let pool: String?
    let aside: Bool?
    let display: String?
    let amount: Double?
    let limit: Double?
    let unit: String?
    let balance: String?
    let text: Bool?
    let unlimited: Bool?
    let error: String?

    var id: String {
        "\(pool ?? "")|\(name)"
    }

    /// True only when this window represents a numeric percentage quota (never for text-only,
    /// wallet/balance, unlimited, or error windows — even when placeholder used/remaining exist, #136).
    var isPercentWindow: Bool {
        if text == true || unlimited == true { return false }
        if let err = error, !err.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { return false }
        if let bal = balance, !bal.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { return false }
        return used != nil || remaining != nil
    }

    var remainingPercent: Double? {
        guard isPercentWindow else { return nil }
        if let rem = remaining {
            return Swift.min(Swift.max(rem, 0), 100)
        }
        if let u = used {
            return Swift.min(Swift.max(100 - u, 0), 100)
        }
        return nil
    }

    var usedPercent: Double? {
        guard isPercentWindow else { return nil }
        if let u = used {
            return Swift.min(Swift.max(u, 0), 100)
        }
        if let rem = remaining {
            return Swift.min(Swift.max(100 - rem, 0), 100)
        }
        return nil
    }

    var nonPercentSummaryText: String? {
        if let err = error?.trimmingCharacters(in: .whitespacesAndNewlines), !err.isEmpty {
            return err
        }
        if let d = display?.trimmingCharacters(in: .whitespacesAndNewlines), !d.isEmpty {
            return d
        }
        if let b = balance?.trimmingCharacters(in: .whitespacesAndNewlines), !b.isEmpty {
            if let u = unit?.trimmingCharacters(in: .whitespacesAndNewlines), !u.isEmpty,
               !b.localizedCaseInsensitiveContains(u) {
                return "\(b) \(u)"
            }
            return b
        }
        if unlimited == true {
            return "Unlimited"
        }
        if let amount, let limit {
            let unitSuffix = unit.map { " \($0)" } ?? ""
            return String(format: "%.0f / %.0f%@", amount, limit, unitSuffix)
        }
        return nil
    }
}

extension HermesNextMagpieQuotaWindow {
    private enum CodingKeys: String, CodingKey {
        case name, used, remaining, resetsAt, pool, aside, display, amount, limit, unit, balance, text, unlimited, error
    }

    nonisolated init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        self.name = try container.decode(String.self, forKey: .name)
        self.used = try container.decodeIfPresent(Double.self, forKey: .used)
        self.remaining = try container.decodeIfPresent(Double.self, forKey: .remaining)
        self.resetsAt = try container.decodeIfPresent(String.self, forKey: .resetsAt)
        self.pool = try container.decodeIfPresent(String.self, forKey: .pool)
        self.aside = try container.decodeIfPresent(Bool.self, forKey: .aside)
        self.display = try container.decodeIfPresent(String.self, forKey: .display)
        self.amount = try container.decodeIfPresent(Double.self, forKey: .amount)
        self.limit = try container.decodeIfPresent(Double.self, forKey: .limit)
        self.unit = try container.decodeIfPresent(String.self, forKey: .unit)
        self.balance = container.decodeFlexibleBalance(forKey: .balance)
        self.text = try container.decodeIfPresent(Bool.self, forKey: .text)
        self.unlimited = try container.decodeIfPresent(Bool.self, forKey: .unlimited)
        self.error = try container.decodeIfPresent(String.self, forKey: .error)
    }
}

nonisolated struct HermesNextMagpieQuotaCard: Codable, Sendable, Identifiable, Equatable {
    let provider: String
    let name: String?
    let kind: String?
    let plan: String?
    let user: String?
    let alias: String?
    let windows: [HermesNextMagpieQuotaWindow]?
    let display: String?
    let amount: Double?
    let limit: Double?
    let unit: String?
    let balance: String?
    let text: Bool?
    let unlimited: Bool?
    let error: String?
    let readError: String?
    let asOf: String?
    let readAt: String?
    let readDeferred: Bool?
    let readWhenAsked: Bool?
    let lastServedAt: String?
    let last: Bool?

    var id: String {
        "\(provider)|\(alias ?? "")|\(user ?? "")|\(name ?? "")"
    }

    var displayTitle: String {
        for candidate in [name, alias, provider] {
            if let s = candidate?.trimmingCharacters(in: .whitespacesAndNewlines), !s.isEmpty {
                return s
            }
        }
        return provider
    }

    var shortProviderTitle: String {
        let lower = provider.lowercased()
        if lower == "agy-cli" || lower == "agy-tui" {
            return "Antigravity"
        }
        if let n = name?.trimmingCharacters(in: .whitespacesAndNewlines), !n.isEmpty {
            if let paren = n.firstIndex(of: "(") {
                let prefix = n[..<paren].trimmingCharacters(in: .whitespacesAndNewlines)
                if !prefix.isEmpty { return prefix }
            }
            return n
        }
        return provider
    }

    var isDeferredCacheOnly: Bool {
        readDeferred == true || readWhenAsked == true
    }

    var effectiveReadAt: String? {
        readAt ?? asOf
    }

    var effectiveError: String? {
        for candidate in [error, readError] {
            if let s = candidate?.trimmingCharacters(in: .whitespacesAndNewlines), !s.isEmpty {
                return s
            }
        }
        return nil
    }
}

extension HermesNextMagpieQuotaCard {
    private enum CodingKeys: String, CodingKey {
        case provider, name, kind, plan, user, alias, windows, display, amount, limit, unit, balance
        case text, unlimited, error, readError, asOf, readAt, readDeferred, readWhenAsked, lastServedAt, last
    }

    nonisolated init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        self.provider = try container.decode(String.self, forKey: .provider)
        self.name = try container.decodeIfPresent(String.self, forKey: .name)
        self.kind = try container.decodeIfPresent(String.self, forKey: .kind)
        self.plan = try container.decodeIfPresent(String.self, forKey: .plan)
        self.user = try container.decodeIfPresent(String.self, forKey: .user)
        self.alias = try container.decodeIfPresent(String.self, forKey: .alias)
        if let rawWindows = try container.decodeIfPresent([HermesNextLossyQuotaWindow].self, forKey: .windows) {
            self.windows = rawWindows.compactMap(\.window)
        } else {
            self.windows = nil
        }
        self.display = try container.decodeIfPresent(String.self, forKey: .display)
        self.amount = try container.decodeIfPresent(Double.self, forKey: .amount)
        self.limit = try container.decodeIfPresent(Double.self, forKey: .limit)
        self.unit = try container.decodeIfPresent(String.self, forKey: .unit)
        self.balance = container.decodeFlexibleBalance(forKey: .balance)
        self.text = try container.decodeIfPresent(Bool.self, forKey: .text)
        self.unlimited = try container.decodeIfPresent(Bool.self, forKey: .unlimited)
        self.error = try container.decodeIfPresent(String.self, forKey: .error)
        self.readError = try container.decodeIfPresent(String.self, forKey: .readError)
        self.asOf = try container.decodeIfPresent(String.self, forKey: .asOf)
        self.readAt = try container.decodeIfPresent(String.self, forKey: .readAt)
        self.readDeferred = try container.decodeIfPresent(Bool.self, forKey: .readDeferred)
        self.readWhenAsked = try container.decodeIfPresent(Bool.self, forKey: .readWhenAsked)
        self.lastServedAt = try container.decodeIfPresent(String.self, forKey: .lastServedAt)
        self.last = try container.decodeIfPresent(Bool.self, forKey: .last)
    }
}

nonisolated struct HermesNextMagpieMenuLabels: Sendable, Equatable {
    let justNow: String
    let minutesAgoFormat: String
    let hoursAgoFormat: String
    let daysAgoFormat: String
    let staleTag: String

    static let english = HermesNextMagpieMenuLabels(
        justNow: "just now",
        minutesAgoFormat: "%dm ago",
        hoursAgoFormat: "%dh ago",
        daysAgoFormat: "%dd ago",
        staleTag: "stale"
    )

    static let chinese = HermesNextMagpieMenuLabels(
        justNow: "刚刚",
        minutesAgoFormat: "%d分钟前",
        hoursAgoFormat: "%d小时前",
        daysAgoFormat: "%d天前",
        staleTag: "已过期"
    )
}

nonisolated enum HermesNextMagpieQuotaMatchMode: Sendable, Equatable {
    case direct(provider: String)
    case fallbackAliasOrGroup(rawModel: String?)
    case unmatchedProvider(provider: String)
}

nonisolated struct HermesNextMagpieQuotaMatch: Sendable, Equatable {
    let mode: HermesNextMagpieQuotaMatchMode
    let primaryCard: HermesNextMagpieQuotaCard?
    let peerCards: [HermesNextMagpieQuotaCard]
    let otherCards: [HermesNextMagpieQuotaCard]
    let primaryPoolName: String?
    let primaryWindows: [HermesNextMagpieQuotaWindow]
    let secondaryWindows: [HermesNextMagpieQuotaWindow]
}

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

    // MARK: - Magpie Read-Only Quota Helpers (#134)

    /// Parses RFC 3339 timestamps with arbitrary fractional second precision (0–9 digits, e.g. Go
    /// 7-digit nanoseconds `2026-12-15T16:19:27.6442696+08:00` or whole seconds `2026-12-15T10:48:16Z`).
    static func parseRFC3339(_ raw: String?) -> Date? {
        guard let raw else { return nil }
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return nil }

        // Separate optional fractional seconds before timezone suffix (Z, +HH:MM, -HH:MM)
        var baseString = trimmed
        var extraSeconds: TimeInterval = 0
        if let dotIdx = trimmed.firstIndex(of: ".") {
            let afterDot = trimmed.index(after: dotIdx)
            var digitEnd = afterDot
            while digitEnd < trimmed.endIndex && trimmed[digitEnd].isNumber {
                digitEnd = trimmed.index(after: digitEnd)
            }
            let fracDigits = trimmed[afterDot..<digitEnd]
            if !fracDigits.isEmpty, let fracValue = Double("0.\(fracDigits)") {
                extraSeconds = fracValue
            }
            baseString = String(trimmed[..<dotIdx]) + String(trimmed[digitEnd...])
        }

        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime]
        guard let baseDate = formatter.date(from: baseString) else { return nil }
        return baseDate.addingTimeInterval(extraSeconds)
    }

    /// Canonical origin string (`scheme://host:port`) used for Keychain binding & cache isolation.
    static func magpieOriginKey(for url: URL) -> String? {
        guard let scheme = url.scheme?.lowercased(),
              (scheme == "http" || scheme == "https"),
              let host = url.host?.lowercased(),
              !host.isEmpty else {
            return nil
        }
        let port = url.port ?? (scheme == "https" ? 443 : 80)
        return "\(scheme)://\(host):\(port)"
    }

    /// Extracts `<provider>` and `<modelSuffix>` from `<provider>/<model>`, excluding `auto/*` and `group/*`.
    static func extractMagpieProvider(from modelName: String?) -> (provider: String, modelSuffix: String)? {
        guard let raw = modelName?.trimmingCharacters(in: .whitespacesAndNewlines),
              !raw.isEmpty,
              let slash = raw.firstIndex(of: "/") else {
            return nil
        }
        let prefix = raw[..<slash].trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let suffix = raw[raw.index(after: slash)...].trimmingCharacters(in: .whitespacesAndNewlines)
        guard !prefix.isEmpty, !suffix.isEmpty, prefix != "auto", prefix != "group" else {
            return nil
        }
        return (prefix, suffix)
    }

    /// Determines the preferred Antigravity (`agy-cli` / `agy-tui`) quota pool from the model suffix.
    static func preferredAntigravityPool(for modelSuffix: String) -> String? {
        let lower = modelSuffix.lowercased()
        if lower.contains("gemini") {
            return "Gemini"
        }
        if lower.contains("claude") || lower.contains("gpt") {
            return "Claude & GPT"
        }
        return nil
    }

    /// Sorts cards prioritizing `last == true`, then newest `lastServedAt`, then stable display title.
    static func sortMagpieCards(_ cards: [HermesNextMagpieQuotaCard]) -> [HermesNextMagpieQuotaCard] {
        cards.sorted { lhs, rhs in
            let lLast = lhs.last == true
            let rLast = rhs.last == true
            if lLast != rLast { return lLast }
            let lDate = parseRFC3339(lhs.lastServedAt) ?? .distantPast
            let rDate = parseRFC3339(rhs.lastServedAt) ?? .distantPast
            if lDate != rDate { return lDate > rDate }
            return lhs.displayTitle.localizedCaseInsensitiveCompare(rhs.displayTitle) == .orderedAscending
        }
    }

    /// Orders windows so shorter horizons (e.g. 5 hours) appear before longer horizons (e.g. 7 days).
    static func sortMagpieWindows(_ windows: [HermesNextMagpieQuotaWindow]) -> [HermesNextMagpieQuotaWindow] {
        func rank(_ name: String) -> Int {
            let tail = (name.components(separatedBy: "·").last ?? name)
                .trimmingCharacters(in: .whitespacesAndNewlines)
                .lowercased()
            if tail.contains("minute") || tail.hasSuffix("min") || tail.hasSuffix("m") { return 0 }
            if tail.contains("hour") || tail.hasSuffix("h") { return 1 }
            if tail.contains("day") || tail.hasSuffix("d") { return 2 }
            if tail.contains("week") || tail.hasSuffix("w") { return 3 }
            if tail.contains("month") || tail.hasSuffix("mo") { return 4 }
            return 5
        }
        return windows.enumerated().sorted { lhs, rhs in
            let lr = rank(lhs.element.name)
            let rr = rank(rhs.element.name)
            if lr != rr { return lr < rr }
            return lhs.offset < rhs.offset
        }.map(\.element)
    }

    /// Matches the active chat model against Magpie quota cards and splits Antigravity pools when applicable.
    static func matchMagpieQuota(cards: [HermesNextMagpieQuotaCard], modelName: String?) -> HermesNextMagpieQuotaMatch {
        let sortedAll = sortMagpieCards(cards)
        guard let extracted = extractMagpieProvider(from: modelName) else {
            return HermesNextMagpieQuotaMatch(
                mode: .fallbackAliasOrGroup(rawModel: modelName?.trimmingCharacters(in: .whitespacesAndNewlines)),
                primaryCard: nil,
                peerCards: [],
                otherCards: sortedAll,
                primaryPoolName: nil,
                primaryWindows: [],
                secondaryWindows: []
            )
        }

        let matching = sortedAll.filter { $0.provider.lowercased() == extracted.provider }
        guard let primary = matching.first else {
            return HermesNextMagpieQuotaMatch(
                mode: .unmatchedProvider(provider: extracted.provider),
                primaryCard: nil,
                peerCards: [],
                otherCards: sortedAll,
                primaryPoolName: nil,
                primaryWindows: [],
                secondaryWindows: []
            )
        }

        let peers = Array(matching.dropFirst())
        let others = sortedAll.filter { $0.provider.lowercased() != extracted.provider }
        let allWindows = primary.windows ?? []

        if (extracted.provider == "agy-cli" || extracted.provider == "agy-tui"),
           let preferredPool = preferredAntigravityPool(for: extracted.modelSuffix) {
            let inPool = allWindows.filter { ($0.pool ?? "").caseInsensitiveCompare(preferredPool) == .orderedSame }
            if !inPool.isEmpty {
                let outPool = allWindows.filter { ($0.pool ?? "").caseInsensitiveCompare(preferredPool) != .orderedSame }
                return HermesNextMagpieQuotaMatch(
                    mode: .direct(provider: extracted.provider),
                    primaryCard: primary,
                    peerCards: peers,
                    otherCards: others,
                    primaryPoolName: preferredPool,
                    primaryWindows: sortMagpieWindows(inPool),
                    secondaryWindows: sortMagpieWindows(outPool)
                )
            }
        }

        return HermesNextMagpieQuotaMatch(
            mode: .direct(provider: extracted.provider),
            primaryCard: primary,
            peerCards: peers,
            otherCards: others,
            primaryPoolName: nil,
            primaryWindows: sortMagpieWindows(allWindows),
            secondaryWindows: []
        )
    }

    static func isResetTimeStale(_ resetsAt: String?, now: Date) -> Bool {
        guard let resetDate = parseRFC3339(resetsAt) else { return false }
        return resetDate < now
    }

    /// Short window tag for compact menu subtitles (`"Gemini · 5 hours"` -> `"5h"`, `"7 days"` -> `"7d"`).
    static func shortWindowLabel(_ name: String) -> String {
        let tail = name.components(separatedBy: "·").last?.trimmingCharacters(in: .whitespacesAndNewlines) ?? name
        let lower = tail.lowercased()
        let parts = lower.split(separator: " ")
        if parts.count >= 2, let n = Int(parts[0]) {
            let unit = parts[1]
            if unit.hasPrefix("hour") || unit == "hr" || unit == "hrs" { return "\(n)h" }
            if unit.hasPrefix("day") { return "\(n)d" }
            if unit.hasPrefix("min") { return "\(n)m" }
            if unit.hasPrefix("week") { return "\(n)w" }
            if unit.hasPrefix("month") { return "\(n)mo" }
        }
        return String(tail.prefix(8))
    }

    /// Formats a numeric wallet balance cleanly (`10.9585` -> `"10.96"`, `12.50` -> `"12.5"`, `100.0` -> `"100"`).
    static func formatBalanceNumber(_ value: Double) -> String {
        guard value.isFinite else { return "0" }
        if value.rounded() == value {
            return String(format: "%.0f", value)
        }
        var formatted = String(format: "%.2f", value)
        while formatted.contains(".") && (formatted.hasSuffix("0") || formatted.hasSuffix(".")) {
            formatted.removeLast()
        }
        return formatted
    }

    /// Compact relative age string for cached read timestamps using localized labels (#136).
    static func compactAgeString(
        from raw: String?,
        now: Date,
        labels: HermesNextMagpieMenuLabels
    ) -> String? {
        guard let date = parseRFC3339(raw) else { return nil }
        let seconds = Swift.max(0, Int(now.timeIntervalSince(date)))
        if seconds < 60 { return labels.justNow }
        if seconds < 3600 {
            return String(format: labels.minutesAgoFormat, seconds / 60)
        }
        if seconds < 86_400 {
            return String(format: labels.hoursAgoFormat, seconds / 3600)
        }
        return String(format: labels.daysAgoFormat, seconds / 86_400)
    }

    static func compactAgeString(from raw: String?, now: Date, chinese: Bool = false) -> String? {
        compactAgeString(from: raw, now: now, labels: chinese ? .chinese : .english)
    }

    /// Builds a concise title suffix + subtitle for the `···` menu item.
    static func compactQuotaMenuSummary(
        match: HermesNextMagpieQuotaMatch,
        now: Date,
        labels: HermesNextMagpieMenuLabels
    ) -> (titleSuffix: String?, subtitle: String?) {
        guard let card = match.primaryCard else {
            return (nil, nil)
        }
        let titleSuffix: String
        if let pool = match.primaryPoolName {
            titleSuffix = "\(card.shortProviderTitle) (\(pool))"
        } else {
            titleSuffix = card.shortProviderTitle
        }

        if let err = card.effectiveError {
            return (titleSuffix, String(err.prefix(32)))
        }

        let primarySlice = Array(match.primaryWindows.prefix(2))
        var segments: [String] = []
        for win in primarySlice {
            let tag = shortWindowLabel(win.name)
            if let rem = win.remainingPercent {
                segments.append("\(tag) \(formatPercent(rem))")
            } else if let text = win.nonPercentSummaryText {
                segments.append("\(tag) \(String(text.prefix(16)))")
            }
        }
        if segments.isEmpty {
            if let d = card.display?.trimmingCharacters(in: .whitespacesAndNewlines), !d.isEmpty {
                segments.append(String(d.prefix(24)))
            } else if let b = card.balance?.trimmingCharacters(in: .whitespacesAndNewlines), !b.isEmpty {
                segments.append(String(b.prefix(24)))
            }
        }
        let resettable = primarySlice.filter { $0.resetsAt != nil }
        if !resettable.isEmpty && resettable.allSatisfy({ isResetTimeStale($0.resetsAt, now: now) }) {
            segments.append(labels.staleTag)
        }
        if let age = compactAgeString(from: card.effectiveReadAt, now: now, labels: labels) {
            segments.append(age)
        }
        let subtitle = segments.isEmpty ? nil : segments.joined(separator: " · ")
        return (titleSuffix, subtitle)
    }

    static func compactQuotaMenuSummary(
        match: HermesNextMagpieQuotaMatch,
        now: Date,
        chinese: Bool = false
    ) -> (titleSuffix: String?, subtitle: String?) {
        compactQuotaMenuSummary(match: match, now: now, labels: chinese ? .chinese : .english)
    }
}
