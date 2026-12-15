// Standalone Foundation-only logic tests compiled directly against real HermesNext
// component files (HermesNextPureLogic.swift, HermesNextImageOwnership.swift) (#117).
// Automatically compiled and executed by Scripts/prepare-hermesnext.py on macOS CI.

import Foundation

private func check(_ condition: @autoclosure () -> Bool, _ message: String) {
    if !condition() {
        fputs("FAIL: \(message)\n", stderr)
        exit(1)
    }
}

@main
enum HermesNextSwiftLogicTests {
    static func main() {
        // MARK: - 1. Export MEDIA: stripping outside fenced code blocks (#72)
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
        let stripped = HermesNextPureLogic.stripMediaLinesOutsideCodeFences(mediaSample)
        check(!stripped.contains("/tmp/voice-123.m4a"), "Top-level MEDIA: line should be stripped")
        check(!stripped.contains("/tmp/another.m4a"), "Trailing MEDIA: line should be stripped")
        check(stripped.contains("MEDIA: keep-inside-backtick-fence.m4a"), "MEDIA: inside ``` fence must be preserved")
        check(stripped.contains("MEDIA: keep-inside-tilde-fence.m4a"), "MEDIA: inside ~~~ fence must be preserved")

        // MARK: - 2. Export filename sanitization (#72)
        check(HermesNextPureLogic.sanitizeFilename("   \n/\\:*?\"<>|   ", dateTag: "20261212") == "HermesNext-Export-20261212", "Empty/invalid title should use fallback")
        check(HermesNextPureLogic.sanitizeFilename("A/B:C\nReport", dateTag: "20261212") == "A B C Report-20261212", "Illegal filename chars should be cleaned")
        check(HermesNextPureLogic.sanitizeFilename(String(repeating: "测", count: 80), dateTag: "20261212").count == 48 + 1 + 8, "Long title should truncate to 48 chars")

        // MARK: - 3. Context token, percentage & model alias matching (#70, #114)
        check(HermesNextPureLogic.formatTokens(-10) == "0", "Negative tokens should clamp to 0")
        check(HermesNextPureLogic.formatTokens(950) == "950", "Sub-1K tokens should stay integer")
        check(HermesNextPureLogic.formatTokens(48_200) == "48.2K", "Thousand-scale tokens should use K")
        check(HermesNextPureLogic.formatTokens(1_500_000) == "1.5M", "Million-scale tokens should use M")
        check(HermesNextPureLogic.formatPercent(3.2) == "3.2%", "Small percent should keep 1 decimal")
        check(HermesNextPureLogic.formatPercent(24.4) == "24%", "Double-digit percent should round to integer")
        check(HermesNextPureLogic.formatPercent(140.0) == "100%", "Over-100 percent should clamp to 100%")
        check(HermesNextPureLogic.remainingTokens(used: 210_000, max: 200_000) == 0, "Remaining window must never go negative")
        check(HermesNextPureLogic.remainingTokens(used: 48_200, max: 200_000) == 151_800, "Remaining window should compute exact difference")

        check(HermesNextPureLogic.normalizedModelID("anthropic/claude-sonnet-4-20250514") == "claude-sonnet-4-20250514", "Provider prefix should be stripped")
        check(HermesNextPureLogic.normalizedModelID("openrouter/openai/gpt-5.4:free") == "gpt-5.4", "Nested provider prefix and tag should be stripped")
        check(HermesNextPureLogic.modelsMatch("claude-sonnet-4", "anthropic/claude-sonnet-4-20250514"), "Versioned alias should match base model")
        check(HermesNextPureLogic.modelsMatch("openai/gpt-5.4", "gpt-5.4"), "Provider-prefixed model should match bare model")
        check(!HermesNextPureLogic.modelsMatch("gpt-4", "gpt-40"), "Non-boundary prefix must not match")

        // MARK: - 4. Image ownership row binding (#97, #112)
        check(HermesNextImageOwnership.rowID(ofEvent: "m42") == 42, "Stored event ID should parse row 42")
        check(HermesNextImageOwnership.rowID(ofEvent: "m42-p") == 42, "Steered stored event ID should parse row 42")
        check(HermesNextImageOwnership.rowID(ofEvent: "local-123") == nil, "Local event ID must not parse as stored row")
        let claims = HermesNextImageOwnership.claims(
            rows: [
                .init(entryID: "m10", text: "", count: 1, row: 10),
                .init(entryID: "m11", text: "", count: 1, row: 11),
            ],
            groups: [
                .init(token: "img-a", text: "", count: 1, row: 11),
                .init(token: "img-b", text: "", count: 1, row: nil),
            ]
        )
        check(claims["m11"] == "img-a", "Bound row 11 should claim img-a")
        check(claims["m10"] == nil, "Unbound row 10 must not claim unbound img-b")

        // MARK: - 5. Magpie read-only quota parsing, RFC 3339 nanoseconds & pool matching (#134)
        let nanoDate = HermesNextPureLogic.parseRFC3339("2026-12-15T16:19:27.6442696+08:00")
        let wholeDate = HermesNextPureLogic.parseRFC3339("2026-12-15T10:48:16Z")
        check(nanoDate != nil, "7-digit RFC 3339 nanosecond timestamp must parse")
        check(wholeDate != nil, "Whole-second RFC 3339 timestamp must parse")
        check(HermesNextPureLogic.parseRFC3339("not-a-date") == nil, "Invalid timestamp must return nil")

        let u1 = URL(string: "http://10.0.0.2:3430/path")!
        let u2 = URL(string: "HTTP://10.0.0.2:3430")!
        let u3 = URL(string: "https://magpie.example.com")!
        check(HermesNextPureLogic.magpieOriginKey(for: u1) == "http://10.0.0.2:3430", "Origin key must normalize path/case")
        check(HermesNextPureLogic.magpieOriginKey(for: u1) == HermesNextPureLogic.magpieOriginKey(for: u2), "Same origin must match")
        check(HermesNextPureLogic.magpieOriginKey(for: u3) == "https://magpie.example.com:443", "Default HTTPS port must normalize to 443")

        let sampleJSON = """
        {
          "object": "list",
          "data": [
            {
              "provider": "agy-cli",
              "name": "Antigravity (local agy CLI)",
              "kind": "subscription",
              "plan": "Google AI Pro",
              "user": "user@example.com",
              "windows": [
                {"name": "Gemini · 7 days", "used": 49.48, "remaining": 50.52, "resetsAt": "2026-12-21T03:50:15Z", "pool": "Gemini", "aside": true},
                {"name": "Gemini · 5 hours", "used": 32.29, "remaining": 67.71, "resetsAt": "2026-12-15T10:48:16Z", "pool": "Gemini", "aside": true},
                {"name": "Claude & GPT · 7 days", "used": 68.50, "remaining": 31.50, "resetsAt": "2026-12-19T16:29:32Z", "pool": "Claude & GPT", "aside": true},
                {"name": "Claude & GPT · 5 hours", "used": 0, "remaining": 100, "pool": "Claude & GPT", "aside": true}
              ],
              "asOf": "2026-12-15T16:19:27.6442696+08:00",
              "readAt": "2026-12-15T16:19:27.6442696+08:00",
              "readDeferred": true,
              "readWhenAsked": true,
              "lastServedAt": "2026-12-15T08:28:00.1500602Z",
              "last": true
            },
            {
              "provider": "codex",
              "name": "Codex",
              "windows": [
                {"name": "Balance", "balance": "$12.50", "text": true}
              ]
            }
          ]
        }
        """
        let decoded = try! JSONDecoder().decode(HermesNextMagpieQuotaResponse.self, from: Data(sampleJSON.utf8))
        check(decoded.data.count == 2, "Decoded response must contain 2 cards")

        let geminiMatch = HermesNextPureLogic.matchMagpieQuota(cards: decoded.data, modelName: "agy-cli/gemini-4-neon")
        check(geminiMatch.primaryCard?.provider == "agy-cli", "agy-cli/gemini-* must match agy-cli card")
        check(geminiMatch.primaryPoolName == "Gemini", "agy-cli/gemini-* must select Gemini primary pool")
        check(geminiMatch.primaryWindows.count == 2 && geminiMatch.primaryWindows[0].name.contains("5 hours"), "5h window must sort before 7d window")
        check(geminiMatch.secondaryWindows.count == 2, "Claude & GPT pool must be in secondaryWindows")

        let claudeMatch = HermesNextPureLogic.matchMagpieQuota(cards: decoded.data, modelName: "agy-cli/claude-sonnet-4-6")
        check(claudeMatch.primaryPoolName == "Claude & GPT", "agy-cli/claude-* must select Claude & GPT pool")

        let aliasMatch = HermesNextPureLogic.matchMagpieQuota(cards: decoded.data, modelName: "auto/smart")
        check(aliasMatch.primaryCard == nil && aliasMatch.otherCards.count == 2 && aliasMatch.otherCards[0].last == true, "auto/* must fall back to all cards with last==true first")

        let codexCard = decoded.data[1]
        let balWindow = codexCard.windows![0]
        check(!balWindow.isPercentWindow && balWindow.remainingPercent == nil, "Text/balance window must never render as fake percent")
        check(balWindow.nonPercentSummaryText == "$12.50", "Balance window should surface raw balance string")

        let nowAfterReset = HermesNextPureLogic.parseRFC3339("2026-12-15T11:00:00Z")!
        check(HermesNextPureLogic.isResetTimeStale("2026-12-15T10:48:16Z", now: nowAfterReset), "Past resetsAt must be flagged as stale")
        let summary = HermesNextPureLogic.compactQuotaMenuSummary(match: geminiMatch, now: HermesNextPureLogic.parseRFC3339("2026-12-15T16:25:27+08:00")!, chinese: true)
        check(summary.titleSuffix == "Antigravity (Gemini)", "Menu title suffix should name Antigravity (Gemini)")
        check((summary.subtitle ?? "").contains("5h 68%") && (summary.subtitle ?? "").contains("7d 51%"), "Menu subtitle should summarize 5h and 7d remaining")
        check((summary.subtitle ?? "").contains("6分钟前") && !(summary.subtitle ?? "").contains("6m前"), "Chinese compact age should use natural 6分钟前 without mixed units (#136)")

        // Stale primary windows must surface stale tag in menu subtitle (#136)
        let farFuture = HermesNextPureLogic.parseRFC3339("2026-12-25T00:00:00Z")!
        let staleSummary = HermesNextPureLogic.compactQuotaMenuSummary(match: geminiMatch, now: farFuture, chinese: true)
        check((staleSummary.subtitle ?? "").contains("已过期"), "All-stale primary windows must append localized stale tag (#136)")

        // MARK: - 6. Numeric wallet balance + per-card fault tolerance (#136)
        let walletAndFaultyJSON = """
        {
          "object": "list",
          "data": [
            {
              "provider": "qwenwork",
              "name": "QwenWork",
              "windows": [
                {
                  "name": "Credits",
                  "used": 0,
                  "remaining": 100,
                  "display": "10.96 credits",
                  "unit": "credits",
                  "balance": 10.9585
                },
                {
                  "name": "Fallback Credits",
                  "used": 0,
                  "remaining": 100,
                  "unit": "credits",
                  "balance": 10.9585
                }
              ],
              "balance": "10.96 credits (long-term 10.96)"
            },
            {
              "unexpected_malformed_card_missing_provider": true,
              "windows": "not-an-array"
            },
            {
              "provider": "codex",
              "name": "Codex",
              "windows": [
                {"name": "5 hours", "used": 20, "remaining": 80}
              ]
            }
          ]
        }
        """
        let walletDecoded = try! JSONDecoder().decode(HermesNextMagpieQuotaResponse.self, from: Data(walletAndFaultyJSON.utf8))
        check(walletDecoded.data.count == 2, "Per-card fault tolerance must skip malformed card and keep 2 valid cards (#136)")
        let qwenCard = walletDecoded.data[0]
        check(qwenCard.provider == "qwenwork", "First valid card should be qwenwork")
        let creditsWin = qwenCard.windows![0]
        check(!creditsWin.isPercentWindow && creditsWin.remainingPercent == nil, "Wallet window with numeric balance + placeholder 0/100 must NOT be percent window (#136)")
        check(creditsWin.nonPercentSummaryText == "10.96 credits", "Wallet window should prefer display text (#136)")
        let fallbackCreditsWin = qwenCard.windows![1]
        check(!fallbackCreditsWin.isPercentWindow && fallbackCreditsWin.nonPercentSummaryText == "10.96 credits", "Wallet window without display should format numeric balance + unit (#136)")

        let invalidEnvelope = Data(#"{"object":"list"}"#.utf8)
        var missingDataThrew = false
        do {
            _ = try JSONDecoder().decode(HermesNextMagpieQuotaResponse.self, from: invalidEnvelope)
        } catch is DecodingError {
            missingDataThrew = true
        } catch {}
        check(missingDataThrew, "Missing top-level data array must still throw DecodingError (#136)")

        print("HermesNext Swift logic tests: ALL PASSED.")
    }
}
