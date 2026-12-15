import Foundation
import HermesKit
import OSLog
import SwiftUI

/// Stores the optional Magpie read-only Gateway Key in the device-only Keychain,
/// strictly bound to the normalized Magpie origin (`scheme://host:port`) so changing
/// the Magpie address never sends an old key to a different host (#134).
enum HermesNextMagpieKeyStore {
    private struct Record: Codable, Equatable, Sendable {
        var origin: String
        var key: String
    }

    private static var keychain: KeychainStore {
        KeychainStore(service: "\(Bundle.main.bundleIdentifier ?? "co.caffeinatedcode.hermes").magpie-quota-key")
    }

    private static let account = "readonly-gateway-key"

    static func load(for baseURL: URL) -> String? {
        guard let origin = HermesNextPureLogic.magpieOriginKey(for: baseURL),
              let text = try? keychain.string(for: account),
              let data = text.data(using: .utf8),
              let record = try? JSONDecoder().decode(Record.self, from: data),
              record.origin == origin,
              !record.key.isEmpty else {
            return nil
        }
        return record.key
    }

    static func hasStoredKey(for baseURL: URL) -> Bool {
        load(for: baseURL) != nil
    }

    static func save(_ key: String, for baseURL: URL) {
        let trimmed = key.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty,
              let origin = HermesNextPureLogic.magpieOriginKey(for: baseURL) else {
            remove()
            return
        }
        let record = Record(origin: origin, key: trimmed)
        guard let data = try? JSONEncoder().encode(record),
              let text = String(data: data, encoding: .utf8) else {
            return
        }
        try? keychain.setString(text, for: account)
    }

    static func remove() {
        try? keychain.removeValue(for: account)
    }
}

/// Read-only cache client & in-memory store for `GET <baseURL>/v1/magpie/quotas?kept=1`.
/// Hard rules (#134):
/// - NEVER calls `/v1/magpie/quotas` without `?kept=1` or `POST /v1/magpie/quotas/refresh`.
/// - NEVER schedules background timers or polling loops.
/// - Uses `SameOriginRedirects.shared` so Bearer keys never follow cross-origin redirects.
@Observable @MainActor
final class HermesNextMagpieQuotaStore {
    static let shared = HermesNextMagpieQuotaStore()

    private static let logger = Logger(subsystem: Bundle.main.bundleIdentifier ?? "com.whale7.hermesnext", category: "MagpieQuota")
    private static let cacheTTL: TimeInterval = 60

    private(set) var cards: [HermesNextMagpieQuotaCard] = []
    private(set) var fetchedAt: Date?
    private(set) var fetchedOrigin: String?
    private(set) var isLoading = false
    private(set) var errorMessage: String?
    private(set) var keyVersion = 0

    private var generation = 0
    private var inFlightTask: Task<Void, Never>?
    private var cachedKeyOrigin: String?
    private var cachedHasStoredKey = false

    private let session: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 10
        config.timeoutIntervalForResource = 15
        config.httpShouldSetCookies = false
        config.httpCookieAcceptPolicy = .never
        return URLSession(configuration: config, delegate: SameOriginRedirects.shared, delegateQueue: nil)
    }()

    private init() {}

    func clearCache() {
        inFlightTask?.cancel()
        inFlightTask = nil
        generation &+= 1
        cards = []
        fetchedAt = nil
        fetchedOrigin = nil
        isLoading = false
        errorMessage = nil
    }

    func notifyKeyChanged() {
        keyVersion &+= 1
        cachedKeyOrigin = nil
        cachedHasStoredKey = false
        clearCache()
    }

    /// Cached per-origin Keychain presence check so SwiftUI menu redraws never trigger synchronous Keychain IPC (#136).
    func hasStoredKey(for baseURL: URL?) -> Bool {
        _ = keyVersion
        guard let baseURL,
              let origin = HermesNextPureLogic.magpieOriginKey(for: baseURL) else {
            return false
        }
        if cachedKeyOrigin == origin {
            return cachedHasStoredKey
        }
        let exists = HermesNextMagpieKeyStore.hasStoredKey(for: baseURL)
        cachedKeyOrigin = origin
        cachedHasStoredKey = exists
        return exists
    }

    func cards(for baseURL: URL?) -> [HermesNextMagpieQuotaCard] {
        guard let baseURL,
              let origin = HermesNextPureLogic.magpieOriginKey(for: baseURL),
              fetchedOrigin == origin else {
            return []
        }
        return cards
    }

    func refreshIfNeeded(baseURL: URL, force: Bool = false) async {
        guard let origin = HermesNextPureLogic.magpieOriginKey(for: baseURL) else {
            clearCache()
            return
        }
        if fetchedOrigin != nil && fetchedOrigin != origin {
            clearCache()
        }
        guard let key = HermesNextMagpieKeyStore.load(for: baseURL) else {
            clearCache()
            return
        }
        if !force,
           fetchedOrigin == origin,
           let fetchedAt,
           Date().timeIntervalSince(fetchedAt) < Self.cacheTTL,
           !cards.isEmpty {
            return
        }

        inFlightTask?.cancel()
        generation &+= 1
        let myGen = generation
        isLoading = true
        if force {
            errorMessage = nil
        }

        let task = Task { [weak self] in
            guard let self else { return }
            let result = await self.fetchKeptQuotas(baseURL: baseURL, key: key)
            guard !Task.isCancelled, self.generation == myGen else { return }
            self.isLoading = false
            switch result {
            case .success(let fetchedCards):
                self.cards = fetchedCards
                self.fetchedAt = Date()
                self.fetchedOrigin = origin
                self.errorMessage = nil
            case .failure(let err):
                self.errorMessage = err.message
            }
        }
        inFlightTask = task
        await task.value
    }

    enum ConnectionTestResult: Sendable {
        case success(Int)
        case failure(String)
    }

    func testConnection(baseURL: URL, rawKey: String) async -> ConnectionTestResult {
        let trimmed = rawKey.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            return .failure(String(localized: "Enter a read-only Gateway Key first."))
        }
        let result = await fetchKeptQuotas(baseURL: baseURL, key: trimmed)
        switch result {
        case .success(let fetchedCards):
            return .success(fetchedCards.count)
        case .failure(let err):
            return .failure(err.message)
        }
    }

    private struct FetchError: Error {
        let message: String
    }

    private static func keptQuotasURL(from baseURL: URL) -> URL? {
        guard var components = URLComponents(url: baseURL, resolvingAgainstBaseURL: false) else {
            return nil
        }
        let basePath = components.path.hasSuffix("/") ? String(components.path.dropLast()) : components.path
        components.path = "\(basePath)/v1/magpie/quotas"
        components.queryItems = [URLQueryItem(name: "kept", value: "1")]
        components.fragment = nil
        return components.url
    }

    private func fetchKeptQuotas(baseURL: URL, key: String) async -> Result<[HermesNextMagpieQuotaCard], FetchError> {
        guard let url = Self.keptQuotasURL(from: baseURL) else {
            return .failure(FetchError(message: String(localized: "Invalid Magpie address.")))
        }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 10)
        request.httpMethod = "GET"
        request.setValue("Bearer \(key)", forHTTPHeaderField: "Authorization")
        request.setValue("application/json", forHTTPHeaderField: "Accept")

        do {
            let (data, response) = try await session.data(for: request)
            guard let http = response as? HTTPURLResponse else {
                return .failure(FetchError(message: String(localized: "Unexpected response from Magpie.")))
            }
            if http.statusCode == 401 {
                return .failure(FetchError(message: String(localized: "Gateway Key is invalid or revoked (401). Check your Magpie read-only key.")))
            }
            if http.statusCode == 403 {
                let envelope = try? JSONDecoder().decode(HermesNextMagpieErrorEnvelope.self, from: data)
                if envelope?.error?.code == "gateway_key_held" {
                    return .failure(FetchError(message: String(localized: "This Gateway Key lacks quota permission (403 gateway_key_held). Use a --read-only key or run: magpie gateway-key quotas <id> on.")))
                }
                return .failure(FetchError(message: String(localized: "Magpie denied quota access (403). Use a --read-only Gateway Key.")))
            }
            guard (200...299).contains(http.statusCode) else {
                return .failure(FetchError(message: String(localized: "Magpie returned HTTP \(http.statusCode).")))
            }
            let decoded = try JSONDecoder().decode(HermesNextMagpieQuotaResponse.self, from: data)
            return .success(decoded.data)
        } catch is CancellationError {
            return .failure(FetchError(message: ""))
        } catch let decodingError as DecodingError {
            let kind: String
            switch decodingError {
            case .typeMismatch: kind = "typeMismatch"
            case .valueNotFound: kind = "valueNotFound"
            case .keyNotFound: kind = "keyNotFound"
            case .dataCorrupted: kind = "dataCorrupted"
            @unknown default: kind = "unknown"
            }
            Self.logger.error("Magpie quota decode failed: kind=\(kind, privacy: .public)")
            return .failure(FetchError(message: String(localized: "Magpie quota response format is incompatible. Check Magpie version or update HermesNext.")))
        } catch {
            let ns = error as NSError
            if ns.domain == NSURLErrorDomain && ns.code == NSURLErrorCancelled {
                return .failure(FetchError(message: ""))
            }
            Self.logger.error("Magpie quota fetch failed: domain=\(ns.domain, privacy: .public) code=\(ns.code)")
            return .failure(FetchError(message: String(localized: "Couldn't reach Magpie (\(ns.localizedDescription)).")))
        }
    }
}

struct HermesNextMagpieQuotaSheet: View {
    let effectiveModel: String?
    let onOpenWebUsage: () -> Void
    let onOpenSettings: () -> Void

    @Environment(\.dismiss) private var dismiss
    @Bindable private var settings = HermesNextMagpieSettings.shared
    @Bindable private var store = HermesNextMagpieQuotaStore.shared

    @State private var selectedDetent: PresentationDetent = .large
    @State private var showDelayedSpinner = false
    @State private var expandedSecondary = false
    @State private var expandedOtherCardIDs: Set<String> = []
    @State private var expandedPeerCardIDs: Set<String> = []

    private var hasKey: Bool {
        store.hasStoredKey(for: settings.normalizedBaseURL)
    }

    private var activeCards: [HermesNextMagpieQuotaCard] {
        store.cards(for: settings.normalizedBaseURL)
    }

    private var match: HermesNextMagpieQuotaMatch {
        HermesNextPureLogic.matchMagpieQuota(cards: activeCards, modelName: effectiveModel)
    }

    var body: some View {
        NavigationStack {
            Group {
                if !settings.isConfigured || !hasKey {
                    missingKeyState
                } else {
                    quotaScrollBody
                }
            }
            .background(Theme.canvas)
            .navigationTitle(String(localized: "Magpie Quota"))
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            #endif
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(String(localized: "Done")) {
                        dismiss()
                    }
                }
                ToolbarItemGroup(placement: .primaryAction) {
                    if hasKey, let base = settings.normalizedBaseURL {
                        Button {
                            Task { await store.refreshIfNeeded(baseURL: base, force: true) }
                        } label: {
                            if showDelayedSpinner {
                                ProgressView()
                                    .controlSize(.small)
                            } else {
                                Image(systemName: "arrow.clockwise")
                            }
                        }
                        .disabled(store.isLoading)
                        .accessibilityLabel(String(localized: "Sync Cache"))
                    }

                    Button {
                        dismiss()
                        onOpenWebUsage()
                    } label: {
                        Image(systemName: "globe")
                    }
                    .accessibilityLabel(String(localized: "Open Magpie Web Usage"))

                    Button {
                        dismiss()
                        onOpenSettings()
                    } label: {
                        Image(systemName: "gearshape")
                    }
                    .accessibilityLabel(String(localized: "Magpie Settings"))
                }
            }
            .task(id: "\(settings.normalizedBaseURL?.absoluteString ?? "")|\(store.keyVersion)") {
                guard let base = settings.normalizedBaseURL, hasKey else { return }
                await store.refreshIfNeeded(baseURL: base, force: false)
            }
            .task(id: store.isLoading) {
                if store.isLoading {
                    try? await Task.sleep(for: .milliseconds(500))
                    if !Task.isCancelled && store.isLoading {
                        showDelayedSpinner = true
                    }
                } else {
                    showDelayedSpinner = false
                }
            }
        }
        .presentationDetents([.medium, .large], selection: $selectedDetent)
        .presentationDragIndicator(.visible)
    }

    private var missingKeyState: some View {
        VStack(spacing: 14) {
            Image(systemName: "gauge.with.dots.needle.67percent")
                .font(.system(size: 36))
                .foregroundStyle(Theme.secondaryText)

            Text(String(localized: "Configure Read-Only Gateway Key"))
                .font(.headline)
                .foregroundStyle(Theme.ink)

            Text(String(localized: "Add a Magpie --read-only Gateway Key to view cached subscription quotas natively without opening the web panel. Read-only mode never triggers upstream refreshes."))
                .font(.subheadline)
                .foregroundStyle(Theme.secondaryText)
                .multilineTextAlignment(.center)
                .frame(maxWidth: 360)

            HStack(spacing: 12) {
                Button(String(localized: "Magpie Settings")) {
                    dismiss()
                    onOpenSettings()
                }
                .buttonStyle(.borderedProminent)

                if settings.isConfigured {
                    Button(String(localized: "Magpie Web Usage")) {
                        dismiss()
                        onOpenWebUsage()
                    }
                    .buttonStyle(.bordered)
                }
            }
            .padding(.top, 4)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .padding(24)
    }

    private var quotaScrollBody: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                if let err = store.errorMessage, !err.isEmpty {
                    errorBanner(err)
                }

                if activeCards.isEmpty && !store.isLoading && store.errorMessage == nil {
                    emptyCardsBanner
                } else {
                    currentModelSection

                    if !match.peerCards.isEmpty {
                        peerCardsSection
                    }

                    if !match.otherCards.isEmpty {
                        allOtherCardsSection
                    }
                }
            }
            .padding(16)
        }
    }

    private func errorBanner(_ message: String) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Label(message, systemImage: "exclamationmark.triangle")
                .font(.subheadline)
                .foregroundStyle(Theme.danger)
            HStack(spacing: 12) {
                if let base = settings.normalizedBaseURL {
                    Button(String(localized: "Retry")) {
                        Task { await store.refreshIfNeeded(baseURL: base, force: true) }
                    }
                    .buttonStyle(.bordered)
                    .controlSize(.small)
                }
                Button(String(localized: "Magpie Settings")) {
                    dismiss()
                    onOpenSettings()
                }
                .buttonStyle(.bordered)
                .controlSize(.small)
                Button(String(localized: "Open Web Usage")) {
                    dismiss()
                    onOpenWebUsage()
                }
                .buttonStyle(.bordered)
                .controlSize(.small)
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.surfaceRaised, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 12, style: .continuous)
                .stroke(Theme.hairline, lineWidth: 1)
        )
    }

    private var emptyCardsBanner: some View {
        VStack(spacing: 8) {
            Text(String(localized: "No cached quota cards returned by Magpie yet."))
                .font(.subheadline)
                .foregroundStyle(Theme.secondaryText)
            Button(String(localized: "Open Magpie Web Usage")) {
                dismiss()
                onOpenWebUsage()
            }
            .buttonStyle(.bordered)
        }
        .frame(maxWidth: .infinity)
        .padding(24)
        .background(Theme.surfaceRaised, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
    }

    @ViewBuilder
    private var currentModelSection: some View {
        if let card = match.primaryCard {
            VStack(alignment: .leading, spacing: 12) {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text(String(localized: "Current Chat Match"))
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(Theme.ink)
                    Spacer()
                    if let model = effectiveModel, !model.isEmpty {
                        Text(model)
                            .font(.caption.monospaced())
                            .foregroundStyle(Theme.secondaryText)
                            .lineLimit(1)
                            .padding(.horizontal, 8)
                            .padding(.vertical, 3)
                            .background(Theme.surface, in: Capsule())
                    }
                }

                cardHeader(card)

                if let cardErr = card.effectiveError {
                    Label(cardErr, systemImage: "exclamationmark.circle")
                        .font(.caption)
                        .foregroundStyle(Theme.danger)
                } else {
                    if let poolName = match.primaryPoolName {
                        Text(String(localized: "\(poolName) (Primary Pool)"))
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(Theme.ink)
                    }

                    if !match.primaryWindows.isEmpty {
                        VStack(spacing: 12) {
                            ForEach(match.primaryWindows) { window in
                                windowRow(window)
                            }
                        }
                    } else {
                        cardFallbackSummary(card)
                    }
                }

                cacheFootnote(for: card)

                if !match.secondaryWindows.isEmpty {
                    Divider()
                    DisclosureGroup(isExpanded: $expandedSecondary) {
                        VStack(spacing: 10) {
                            ForEach(match.secondaryWindows) { window in
                                windowRow(window)
                            }
                        }
                        .padding(.top, 8)
                    } label: {
                        HStack {
                            Text(secondaryPoolTitle)
                                .font(.subheadline.weight(.medium))
                                .foregroundStyle(Theme.ink)
                            Spacer()
                            Text(compactWindowListSummary(match.secondaryWindows))
                                .font(.caption)
                                .foregroundStyle(Theme.secondaryText)
                                .lineLimit(1)
                        }
                    }
                }
            }
            .padding(14)
            .background(Theme.surfaceRaised, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 14, style: .continuous)
                    .stroke(Theme.hairline, lineWidth: 1)
            )
        } else {
            VStack(alignment: .leading, spacing: 6) {
                HStack(spacing: 8) {
                    Image(systemName: "arrow.triangle.branch")
                        .foregroundStyle(Theme.secondaryText)
                    Text(fallbackNoticeTitle)
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(Theme.ink)
                }
                Text(fallbackNoticeBody)
                    .font(.caption)
                    .foregroundStyle(Theme.secondaryText)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Theme.surfaceRaised, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .stroke(Theme.hairline, lineWidth: 1)
            )
        }
    }

    private var fallbackNoticeTitle: String {
        switch match.mode {
        case .fallbackAliasOrGroup:
            return String(localized: "Alias or Dynamic Routing Group")
        case .unmatchedProvider(let provider):
            return String(localized: "No Quota Card for \(provider)")
        case .direct:
            return String(localized: "Current Chat Match")
        }
    }

    private var fallbackNoticeBody: String {
        switch match.mode {
        case .fallbackAliasOrGroup(let raw):
            if let raw, !raw.isEmpty {
                return String(localized: "Current model \"\(raw)\" is an alias or dynamic routing group, so the exact backend provider cannot be determined statically. Showing all cached subscription cards below.")
            }
            return String(localized: "No active model is selected yet. Showing all cached subscription cards below.")
        case .unmatchedProvider(let provider):
            return String(localized: "Magpie returned no cached quota card for provider \"\(provider)\". Showing all available cards below.")
        case .direct:
            return ""
        }
    }

    private var secondaryPoolTitle: String {
        let names = Array(Set(match.secondaryWindows.compactMap(\.pool))).sorted()
        if names.count == 1, let only = names.first {
            return String(localized: "\(only) (Other Pool)")
        }
        return String(localized: "Other Pools")
    }

    private var peerCardsSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(String(localized: "Other Accounts (Same Provider)"))
                .font(.caption.weight(.semibold))
                .foregroundStyle(Theme.secondaryText)
                .padding(.horizontal, 4)

            ForEach(match.peerCards) { card in
                collapsibleCardRow(card, expandedIDs: $expandedPeerCardIDs)
            }
        }
    }

    private var allOtherCardsSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(String(localized: "All Subscription Cards"))
                .font(.caption.weight(.semibold))
                .foregroundStyle(Theme.secondaryText)
                .padding(.horizontal, 4)

            ForEach(match.otherCards) { card in
                collapsibleCardRow(card, expandedIDs: $expandedOtherCardIDs)
            }
        }
    }

    private func collapsibleCardRow(_ card: HermesNextMagpieQuotaCard, expandedIDs: Binding<Set<String>>) -> some View {
        let isExpanded = Binding<Bool>(
            get: { expandedIDs.wrappedValue.contains(card.id) },
            set: { expanded in
                if expanded {
                    expandedIDs.wrappedValue.insert(card.id)
                } else {
                    expandedIDs.wrappedValue.remove(card.id)
                }
            }
        )
        let sortedWindows = HermesNextPureLogic.sortMagpieWindows(card.windows ?? [])

        return DisclosureGroup(isExpanded: isExpanded) {
            VStack(alignment: .leading, spacing: 10) {
                cardHeader(card)
                if let err = card.effectiveError {
                    Label(err, systemImage: "exclamationmark.circle")
                        .font(.caption)
                        .foregroundStyle(Theme.danger)
                } else if !sortedWindows.isEmpty {
                    ForEach(sortedWindows) { win in
                        windowRow(win)
                    }
                } else {
                    cardFallbackSummary(card)
                }
                cacheFootnote(for: card)
            }
            .padding(.top, 8)
        } label: {
            HStack(spacing: 8) {
                VStack(alignment: .leading, spacing: 2) {
                    HStack(spacing: 6) {
                        Text(card.shortProviderTitle)
                            .font(.subheadline.weight(.medium))
                            .foregroundStyle(Theme.ink)
                        if card.last == true {
                            Text(String(localized: "Recent"))
                                .font(.caption2.weight(.medium))
                                .foregroundStyle(Theme.link)
                                .padding(.horizontal, 6)
                                .padding(.vertical, 1)
                                .background(Theme.link.opacity(0.12), in: Capsule())
                        }
                    }
                    if let user = card.user, !user.isEmpty {
                        Text(user)
                            .font(.caption2)
                            .foregroundStyle(Theme.secondaryText)
                            .lineLimit(1)
                    }
                }
                Spacer()
                Text(compactCardRightSummary(card, windows: sortedWindows))
                    .font(.caption)
                    .foregroundStyle(card.effectiveError != nil ? Theme.danger : Theme.secondaryText)
                    .lineLimit(1)
            }
        }
        .padding(12)
        .background(Theme.surfaceRaised, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 12, style: .continuous)
                .stroke(Theme.hairline, lineWidth: 1)
        )
    }

    private func cardHeader(_ card: HermesNextMagpieQuotaCard) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(card.displayTitle)
                .font(.headline)
                .foregroundStyle(Theme.ink)

            HStack(spacing: 6) {
                if let plan = card.plan, !plan.isEmpty {
                    Text(plan)
                        .font(.caption2.weight(.medium))
                        .foregroundStyle(Theme.link)
                        .padding(.horizontal, 8)
                        .padding(.vertical, 3)
                        .background(Theme.link.opacity(0.12), in: Capsule())
                }
                if let user = card.user, !user.isEmpty {
                    Text(user)
                        .font(.caption2)
                        .foregroundStyle(Theme.secondaryText)
                        .lineLimit(1)
                        .padding(.horizontal, 8)
                        .padding(.vertical, 3)
                        .background(Theme.surface, in: Capsule())
                }
            }
        }
    }

    @ViewBuilder
    private func cardFallbackSummary(_ card: HermesNextMagpieQuotaCard) -> some View {
        if let text = card.display ?? card.balance {
            Text(text)
                .font(.subheadline)
                .foregroundStyle(Theme.ink)
        } else if card.unlimited == true {
            Text(String(localized: "Unlimited"))
                .font(.subheadline)
                .foregroundStyle(Theme.success)
        } else {
            Text(String(localized: "No window details available."))
                .font(.caption)
                .foregroundStyle(Theme.secondaryText)
        }
    }

    private func windowRow(_ window: HermesNextMagpieQuotaWindow) -> some View {
        let now = Date()
        let isStale = HermesNextPureLogic.isResetTimeStale(window.resetsAt, now: now)

        return VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .firstTextBaseline) {
                Text(window.name)
                    .font(.subheadline.weight(.medium))
                    .foregroundStyle(Theme.ink)
                Spacer()
                if let rem = window.remainingPercent {
                    Text(String(localized: "\(HermesNextPureLogic.formatPercent(rem)) left"))
                        .font(.subheadline.weight(.semibold).monospacedDigit())
                        .foregroundStyle(remainingTint(for: rem))
                } else if let text = window.nonPercentSummaryText {
                    Text(text)
                        .font(.caption.weight(.medium))
                        .foregroundStyle(window.error != nil ? Theme.danger : Theme.secondaryText)
                }
            }

            if let rem = window.remainingPercent {
                GeometryReader { proxy in
                    ZStack(alignment: .leading) {
                        Capsule()
                            .fill(Theme.surface)
                        Capsule()
                            .fill(remainingTint(for: rem))
                            .frame(width: max(4, proxy.size.width * CGFloat(rem / 100.0)))
                    }
                }
                .frame(height: 8)
                .accessibilityHidden(true)
            }

            HStack(spacing: 6) {
                if let used = window.usedPercent {
                    Text(String(localized: "Used \(HermesNextPureLogic.formatPercent(used))"))
                        .font(.caption)
                        .foregroundStyle(Theme.secondaryText)
                }
                if let resetDate = HermesNextPureLogic.parseRFC3339(window.resetsAt) {
                    if window.usedPercent != nil {
                        Text("·")
                            .font(.caption)
                            .foregroundStyle(Theme.secondaryText)
                    }
                    if isStale {
                        Text(String(localized: "Reading predates reset time (awaiting Magpie update)"))
                            .font(.caption)
                            .foregroundStyle(Theme.warning)
                    } else {
                        Text(String(localized: "Resets \(Self.formatResetDate(resetDate))"))
                            .font(.caption)
                            .foregroundStyle(Theme.secondaryText)
                    }
                }
            }
        }
        .accessibilityElement(children: .combine)
    }

    private func cacheFootnote(for card: HermesNextMagpieQuotaCard) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .top, spacing: 6) {
                Image(systemName: "clock")
                    .font(.caption)
                    .foregroundStyle(Theme.secondaryText)
                    .padding(.top, 1)
                VStack(alignment: .leading, spacing: 4) {
                    if let readDate = HermesNextPureLogic.parseRFC3339(card.effectiveReadAt) {
                        let relative = Self.relativeDateFormatter.localizedString(for: readDate, relativeTo: Date())
                        if card.isDeferredCacheOnly {
                            Text(String(localized: "Cached \(relative) · Reads Magpie cache only to avoid upstream rate limits."))
                                .font(.caption)
                                .foregroundStyle(Theme.secondaryText)
                        } else {
                            Text(String(localized: "Cached \(relative) · Read-only snapshot from Magpie."))
                                .font(.caption)
                                .foregroundStyle(Theme.secondaryText)
                        }
                    } else if card.isDeferredCacheOnly {
                        Text(String(localized: "Reads Magpie cache only to avoid upstream rate limits."))
                            .font(.caption)
                            .foregroundStyle(Theme.secondaryText)
                    }

                    Button {
                        dismiss()
                        onOpenWebUsage()
                    } label: {
                        Text(String(localized: "Manual refresh in Magpie Web Usage ›"))
                            .font(.caption.weight(.medium))
                            .foregroundStyle(Theme.link)
                    }
                    .buttonStyle(.plain)
                }
            }
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.surface, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
    }

    private func remainingTint(for remaining: Double) -> Color {
        if remaining <= 15 { return Theme.danger }
        if remaining <= 35 { return Theme.warning }
        if remaining >= 60 { return Theme.success }
        return Theme.link
    }

    private func compactWindowListSummary(_ windows: [HermesNextMagpieQuotaWindow]) -> String {
        windows.prefix(2).compactMap { win -> String? in
            let tag = HermesNextPureLogic.shortWindowLabel(win.name)
            if let rem = win.remainingPercent {
                return "\(tag) \(HermesNextPureLogic.formatPercent(rem))"
            }
            if let text = win.nonPercentSummaryText {
                return "\(tag) \(text)"
            }
            return nil
        }.joined(separator: " · ")
    }

    private func compactCardRightSummary(_ card: HermesNextMagpieQuotaCard, windows: [HermesNextMagpieQuotaWindow]) -> String {
        if let err = card.effectiveError {
            return String(err.prefix(24))
        }
        let summary = compactWindowListSummary(windows)
        if !summary.isEmpty { return summary }
        if let d = card.display, !d.isEmpty { return d }
        if let b = card.balance, !b.isEmpty { return b }
        return card.unlimited == true ? String(localized: "Unlimited") : ""
    }

    private static let relativeDateFormatter: RelativeDateTimeFormatter = {
        let f = RelativeDateTimeFormatter()
        f.unitsStyle = .short
        return f
    }()

    private static func formatResetDate(_ date: Date) -> String {
        let cal = Calendar.current
        let f = DateFormatter()
        f.locale = Locale.current
        f.timeZone = TimeZone.current
        if cal.isDateInToday(date) {
            f.dateFormat = "HH:mm"
            return String(localized: "today \(f.string(from: date))")
        }
        if cal.isDateInTomorrow(date) {
            f.dateFormat = "HH:mm"
            return String(localized: "tomorrow \(f.string(from: date))")
        }
        f.dateStyle = .short
        f.timeStyle = .short
        return f.string(from: date)
    }
}
