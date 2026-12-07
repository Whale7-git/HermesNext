import Foundation
import HermesKit

/// Stores optional Bot Mode password credentials in the device-only Keychain,
/// strictly bound to the backend URL and username so a changed address never receives an old password.
enum HermesNextBotPasswordStore {
    private struct Record: Codable, Equatable, Sendable {
        var url: String
        var username: String
        var password: String
    }

    private static var keychain: KeychainStore {
        KeychainStore(service: "\(Bundle.main.bundleIdentifier ?? "co.caffeinatedcode.hermes").backend-password")
    }

    private static func account(for botID: UUID) -> String {
        "\(botID.uuidString).password"
    }

    static func load(for botID: UUID, url: URL, username: String) -> String? {
        guard let text = try? keychain.string(for: account(for: botID)),
              let data = text.data(using: .utf8),
              let record = try? JSONDecoder().decode(Record.self, from: data),
              record.url == url.absoluteString,
              record.username == username,
              !record.password.isEmpty
        else { return nil }
        return record.password
    }

    static func save(_ password: String, for botID: UUID, url: URL, username: String) {
        guard !password.isEmpty else {
            remove(for: botID)
            return
        }
        let record = Record(url: url.absoluteString, username: username, password: password)
        guard let data = try? JSONEncoder().encode(record),
              let text = String(data: data, encoding: .utf8)
        else { return }
        try? keychain.setString(text, for: account(for: botID))
    }

    static func remove(for botID: UUID) {
        try? keychain.removeValue(for: account(for: botID))
    }
}
