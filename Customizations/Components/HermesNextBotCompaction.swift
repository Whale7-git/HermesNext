import Foundation
import HermesKit

/// A compaction asked for while one runs (#98): it isn't sent to Hermes.
nonisolated struct HermesNextCompactBusy: Error, Sendable {}

/// Pure policy and message helpers for safe context compaction (#70) and Bot single-flight (#98).
@MainActor
enum HermesNextCompactionPolicy {
    static func canCompactSafely(
        isCompacting: Bool,
        isWorking: Bool,
        isBotTurnOpen: Bool,
        queuePaused: Bool,
        hasFollowUps: Bool,
        isRecovering: Bool,
        hasPendingUser: Bool,
        hasSession: Bool,
        isGatewayOnline: Bool
    ) -> Bool {
        !isCompacting
            && !isWorking
            && !isBotTurnOpen
            && !queuePaused
            && !hasFollowUps
            && !isRecovering
            && !hasPendingUser
            && hasSession
            && isGatewayOnline
    }

    static func unavailableReason(
        isCompacting: Bool,
        isWorking: Bool,
        isBotTurnOpen: Bool,
        queuePaused: Bool,
        hasFollowUps: Bool,
        isRecovering: Bool,
        hasPendingUser: Bool,
        hasSession: Bool,
        isGatewayOnline: Bool
    ) -> String? {
        if isCompacting {
            return String(localized: "Compacting context…")
        }
        if isWorking || isBotTurnOpen || hasPendingUser {
            return String(localized: "Wait for the current turn to finish before compacting.")
        }
        if queuePaused || hasFollowUps {
            return String(localized: "Clear or finish queued messages before compacting.")
        }
        if isRecovering {
            return String(localized: "Wait for session recovery to finish before compacting.")
        }
        if !hasSession {
            return String(localized: "No active session to compact yet.")
        }
        if !isGatewayOnline {
            return String(localized: "Gateway connection is not ready.")
        }
        return nil
    }

    static func isUncertain(_ failure: GatewaySocket.Failure) -> Bool {
        switch failure {
        case .timedOut, .closed, .notConnected: return true
        default: return false
        }
    }

    static func refusal4009Message() -> String {
        String(localized: "This Bot is busy with a reply or a compaction. Wait for it to finish, then check Context Usage — nothing was sent again.")
    }

    static func panelUncertainWarning() -> String {
        String(localized: "Compaction could not be confirmed. Check Context Usage before retrying.")
    }

    static func gatewayTimeoutWarning() -> String {
        String(localized: "Compaction confirmation timed out. Hermes may still be processing in the background — check Context Usage shortly.")
    }

    /// Classifies a Bot compaction failure into a user-facing receipt message and whether
    /// the conversation should settle its in-flight state and refresh read-only (#98).
    static func failureReceipt(for error: any Error) -> (message: String, shouldSettle: Bool) {
        if error is HermesNextCompactBusy {
            return (String(localized: "Compacting context…"), false)
        }
        if (error as? GatewayRPCError)?.code == 4009 {
            return (refusal4009Message(), true)
        }
        if error is GatewayRPCError {
            return (String(localized: "Hermes could not compact this conversation."), true)
        }
        if let socket = error as? GatewaySocket.Failure, isUncertain(socket) {
            return (String(localized: "Compaction could not be confirmed yet. Check Context Usage before trying again."), true)
        }
        return (String(localized: "Compaction could not be confirmed yet. Check Context Usage before trying again."), true)
    }
}
