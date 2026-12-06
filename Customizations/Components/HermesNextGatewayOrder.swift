import HermesKit
import Observation
import SwiftUI

/// Persists the user's custom gateway display order in UserDefaults without modifying upstream AppModel storage.
@MainActor
@Observable
final class HermesNextGatewayOrder {
    static let shared = HermesNextGatewayOrder()
    private static let storageKey = "hermesnext.gatewayOrder"

    private(set) var orderedIDs: [UUID]

    private init() {
        let raw = UserDefaults.standard.stringArray(forKey: Self.storageKey) ?? []
        self.orderedIDs = raw.compactMap(UUID.init(uuidString:))
    }

    func ordered(_ bots: [BotConfiguration]) -> [BotConfiguration] {
        guard !orderedIDs.isEmpty else { return bots }
        let rank = Dictionary(uniqueKeysWithValues: orderedIDs.enumerated().map { ($1, $0) })
        return bots.enumerated().sorted { lhs, rhs in
            let lRank = rank[lhs.element.id]
            let rRank = rank[rhs.element.id]
            switch (lRank, rRank) {
            case let (l?, r?): return l < r
            case (_?, nil): return true
            case (nil, _?): return false
            case (nil, nil): return lhs.offset < rhs.offset
            }
        }.map(\.element)
    }

    func move(in bots: [BotConfiguration], from source: IndexSet, to destination: Int) {
        var current = ordered(bots).map(\.id)
        current.move(fromOffsets: source, toOffset: destination)
        orderedIDs = current
        UserDefaults.standard.set(current.map(\.uuidString), forKey: Self.storageKey)
    }
}
