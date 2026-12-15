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

        print("HermesNext Swift logic tests: ALL PASSED.")
    }
}
