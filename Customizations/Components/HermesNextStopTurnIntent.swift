#if os(iOS)
import AppIntents
import Foundation

/// Stops the running turn directly from the Lock Screen Live Activity or expanded Dynamic Island.
/// Compiled into both the main app and HermesWidgets; iOS executes `perform()` in the main app process.
struct StopTurnFromActivityIntent: LiveActivityIntent {
    static let title: LocalizedStringResource = "Stop Task"
    static let description = IntentDescription("Stops the running Hermes turn.")
    static let isDiscoverable = false

    @Parameter(title: "Gateway") var gatewayID: String
    @Parameter(title: "Chat") var sessionID: String

    init() {}

    init(gatewayID: UUID, sessionID: String) {
        self.gatewayID = gatewayID.uuidString
        self.sessionID = sessionID
    }

    func perform() async throws -> some IntentResult {
        #if !HERMES_WIDGET
        await MainActor.run {
            guard let gid = UUID(uuidString: gatewayID) else { return }
            (PushCenter.shared.activities as? TurnActivityController)?.stopTurn(gatewayID: gid, sessionID: sessionID)
        }
        #endif
        return .result()
    }
}
#endif
