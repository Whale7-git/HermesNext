import Foundation
import SwiftUI
import WebKit

enum HermesNextMagpieTab: String, CaseIterable, Identifiable, Sendable {
    case routing
    case groups
    case usage

    var id: String { rawValue }

    var title: String {
        switch self {
        case .routing: return String(localized: "Routing")
        case .groups: return String(localized: "Groups")
        case .usage: return String(localized: "Usage")
        }
    }

    var systemImage: String {
        switch self {
        case .routing: return "waveform.path.ecg"
        case .groups: return "square.grid.2x2"
        case .usage: return "chart.bar"
        }
    }
}

@Observable @MainActor
final class HermesNextMagpieSettings {
    static let shared = HermesNextMagpieSettings()

    private enum Keys {
        static let enabled = "hermesnext.magpie.enabled"
        static let baseURL = "hermesnext.magpie.baseURL"
        static let defaultTab = "hermesnext.magpie.defaultTab"
        static let attachSessionID = "hermesnext.magpie.attachSessionID"
    }

    var isEnabled: Bool {
        didSet { UserDefaults.standard.set(isEnabled, forKey: Keys.enabled) }
    }

    var baseURLString: String {
        didSet { UserDefaults.standard.set(baseURLString, forKey: Keys.baseURL) }
    }

    var defaultTab: HermesNextMagpieTab {
        didSet { UserDefaults.standard.set(defaultTab.rawValue, forKey: Keys.defaultTab) }
    }

    var attachSessionID: Bool {
        didSet { UserDefaults.standard.set(attachSessionID, forKey: Keys.attachSessionID) }
    }

    private init() {
        let defaults = UserDefaults.standard
        if defaults.object(forKey: Keys.enabled) == nil {
            self.isEnabled = true
        } else {
            self.isEnabled = defaults.bool(forKey: Keys.enabled)
        }
        self.baseURLString = defaults.string(forKey: Keys.baseURL) ?? ""
        self.defaultTab = HermesNextMagpieTab(rawValue: defaults.string(forKey: Keys.defaultTab) ?? "") ?? .routing
        self.attachSessionID = defaults.bool(forKey: Keys.attachSessionID)
    }

    nonisolated static func normalizeBaseURL(_ raw: String) -> URL? {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return nil }
        let withScheme = trimmed.contains("://") ? trimmed : "http://\(trimmed)"
        guard var components = URLComponents(string: withScheme),
              let scheme = components.scheme?.lowercased(),
              (scheme == "http" || scheme == "https"),
              let host = components.host,
              !host.isEmpty else {
            return nil
        }
        components.scheme = scheme
        components.query = nil
        components.fragment = nil
        while components.path.hasSuffix("/") {
            components.path.removeLast()
        }
        return components.url
    }

    var normalizedBaseURL: URL? {
        Self.normalizeBaseURL(baseURLString)
    }

    var isConfigured: Bool {
        normalizedBaseURL != nil
    }

    var hostDisplayLabel: String {
        guard let url = normalizedBaseURL, let host = url.host else { return "" }
        if let port = url.port {
            return "\(host):\(port)"
        }
        return host
    }

    func url(for tab: HermesNextMagpieTab, sessionID: String? = nil) -> URL? {
        guard let base = normalizedBaseURL,
              var components = URLComponents(url: base, resolvingAgainstBaseURL: false) else {
            return nil
        }
        var items = [URLQueryItem(name: "view", value: tab.rawValue)]
        if attachSessionID,
           tab == .routing,
           let trimmedSession = sessionID?.trimmingCharacters(in: .whitespacesAndNewlines),
           !trimmedSession.isEmpty {
            items.append(URLQueryItem(name: "session", value: trimmedSession))
        }
        components.queryItems = items
        return components.url
    }
}

struct HermesNextMagpieConsoleSheet: View {
    let initialTab: HermesNextMagpieTab?
    let sessionID: String?

    @Environment(\.dismiss) private var dismiss
    @Environment(\.openURL) private var openURL
    @Bindable private var settings = HermesNextMagpieSettings.shared

    @State private var selectedTab: HermesNextMagpieTab
    @State private var selectedDetent: PresentationDetent = .large
    @State private var reloadNonce = 0
    @State private var estimatedProgress: Double = 0
    @State private var isLoading = false
    @State private var loadError: String?
    @State private var showingSettings = false

    init(initialTab: HermesNextMagpieTab? = nil, sessionID: String? = nil) {
        self.initialTab = initialTab
        self.sessionID = sessionID
        _selectedTab = State(initialValue: initialTab ?? HermesNextMagpieSettings.shared.defaultTab)
    }

    private var targetURL: URL? {
        settings.url(for: selectedTab, sessionID: sessionID)
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                if settings.isConfigured {
                    Picker(String(localized: "Magpie View"), selection: $selectedTab) {
                        ForEach(HermesNextMagpieTab.allCases) { tab in
                            Text(tab.title).tag(tab)
                        }
                    }
                    .pickerStyle(.segmented)
                    .padding(.horizontal, 16)
                    .padding(.vertical, 8)
                    .onChange(of: selectedTab) { _, _ in
                        loadError = nil
                    }

                    if isLoading {
                        ProgressView(value: max(0.08, min(estimatedProgress, 1.0)))
                            .progressViewStyle(.linear)
                            .tint(Theme.ink)
                            .frame(height: 2)
                    } else {
                        Divider()
                    }
                }

                contentBody
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
            .navigationTitle("Magpie")
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            #endif
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(String(localized: "Done")) {
                        dismiss()
                    }
                }
                ToolbarItem(placement: .principal) {
                    VStack(spacing: 1) {
                        Text("Magpie")
                            .font(.headline)
                        if !settings.hostDisplayLabel.isEmpty {
                            Text(settings.hostDisplayLabel)
                                .font(.caption2)
                                .foregroundStyle(Theme.secondaryText)
                                .lineLimit(1)
                        }
                    }
                }
                ToolbarItemGroup(placement: .primaryAction) {
                    if let url = targetURL {
                        Button {
                            loadError = nil
                            reloadNonce &+= 1
                        } label: {
                            Image(systemName: "arrow.clockwise")
                        }
                        .accessibilityLabel(String(localized: "Reload"))

                        Button {
                            openURL(url)
                        } label: {
                            Image(systemName: "safari")
                        }
                        .accessibilityLabel(String(localized: "Open in Browser"))
                    }

                    Button {
                        showingSettings = true
                    } label: {
                        Image(systemName: "gearshape")
                    }
                    .accessibilityLabel(String(localized: "Magpie Settings"))
                }
            }
            .sheet(isPresented: $showingSettings) {
                HermesNextMagpieSettingsSheet { _ in
                    loadError = nil
                    reloadNonce &+= 1
                }
            }
        }
        .presentationDetents([.medium, .large], selection: $selectedDetent)
        .presentationDragIndicator(.visible)
    }

    @ViewBuilder
    private var contentBody: some View {
        if let url = targetURL {
            if let loadError {
                errorFallbackView(url: url, errorMessage: loadError)
            } else {
                HermesNextMagpieWebView(
                    url: url,
                    reloadNonce: reloadNonce,
                    estimatedProgress: $estimatedProgress,
                    isLoading: $isLoading,
                    loadError: $loadError,
                    onOpenExternalURL: { external in openURL(external) }
                )
            }
        } else {
            VStack(spacing: 14) {
                Image(systemName: "waveform.path.ecg")
                    .font(.system(size: 36, weight: .medium))
                    .foregroundStyle(Theme.secondaryText)
                Text(String(localized: "Magpie Not Configured"))
                    .font(.headline)
                Text(String(localized: "Enter your Magpie Web UI address (default port 3430) to monitor routing, groups, and usage right inside HermesNext."))
                    .font(.subheadline)
                    .foregroundStyle(Theme.secondaryText)
                    .multilineTextAlignment(.center)
                    .padding(.horizontal, 28)
                Button(String(localized: "Configure Magpie URL")) {
                    showingSettings = true
                }
                .buttonStyle(.borderedProminent)
            }
            .padding()
        }
    }

    private func errorFallbackView(url: URL, errorMessage: String) -> some View {
        VStack(spacing: 14) {
            Image(systemName: "wifi.exclamationmark")
                .font(.system(size: 36, weight: .medium))
                .foregroundStyle(Theme.warning)
            Text(String(localized: "Unable to Reach Magpie"))
                .font(.headline)
            Text(url.absoluteString)
                .font(.caption.monospaced())
                .foregroundStyle(Theme.secondaryText)
                .multilineTextAlignment(.center)
                .textSelection(.enabled)
                .padding(.horizontal, 20)
            Text(errorMessage)
                .font(.caption)
                .foregroundStyle(Theme.secondaryText)
                .multilineTextAlignment(.center)
                .padding(.horizontal, 24)
            Text(String(localized: "Check that your device is on the same LAN or Tailscale network and that Magpie Web UI is listening on port 3430."))
                .font(.caption)
                .foregroundStyle(Theme.secondaryText)
                .multilineTextAlignment(.center)
                .padding(.horizontal, 28)

            HStack(spacing: 12) {
                Button(String(localized: "Retry")) {
                    loadError = nil
                    reloadNonce &+= 1
                }
                .buttonStyle(.borderedProminent)

                Button(String(localized: "Edit URL")) {
                    showingSettings = true
                }
                .buttonStyle(.bordered)

                Button("Safari") {
                    openURL(url)
                }
                .buttonStyle(.bordered)
            }
            .padding(.top, 4)
        }
        .padding()
    }
}

struct HermesNextMagpieSettingsSheet: View {
    var onSaved: ((Bool) -> Void)? = nil

    @Environment(\.dismiss) private var dismiss
    @Bindable private var settings = HermesNextMagpieSettings.shared
    @State private var draftURL: String = ""
    @State private var draftKey: String = ""
    @State private var keyEdited = false
    @State private var keyCleared = false
    @State private var validationError: String?

    var body: some View {
        NavigationStack {
            HermesNextMagpieSettingsForm(
                draftURL: $draftURL,
                draftKey: $draftKey,
                keyEdited: $keyEdited,
                keyCleared: $keyCleared,
                validationError: $validationError,
                showOpenConsoleButton: false
            )
            .navigationTitle(String(localized: "Magpie Settings"))
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            #endif
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(String(localized: "Cancel")) {
                        dismiss()
                    }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button(String(localized: "Save")) {
                        save()
                    }
                }
            }
            .onAppear {
                draftURL = settings.baseURLString
                draftKey = ""
                keyEdited = false
                keyCleared = false
            }
        }
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.visible)
    }

    private func save() {
        let trimmed = draftURL.trimmingCharacters(in: .whitespacesAndNewlines)
        let previousOrigin = settings.normalizedBaseURL.flatMap(HermesNextPureLogic.magpieOriginKey(for:))
        if trimmed.isEmpty {
            settings.baseURLString = ""
            HermesNextMagpieKeyStore.remove()
            HermesNextMagpieQuotaStore.shared.notifyKeyChanged()
            validationError = nil
            onSaved?(false)
            dismiss()
            return
        }
        guard let normalized = HermesNextMagpieSettings.normalizeBaseURL(trimmed) else {
            validationError = String(localized: "Enter a valid http:// or https:// Magpie address, such as http://10.126.126.40:3430.")
            return
        }
        let nextOrigin = HermesNextPureLogic.magpieOriginKey(for: normalized)
        settings.baseURLString = normalized.absoluteString
        if keyCleared {
            HermesNextMagpieKeyStore.remove()
            HermesNextMagpieQuotaStore.shared.notifyKeyChanged()
        } else if keyEdited {
            let trimmedKey = draftKey.trimmingCharacters(in: .whitespacesAndNewlines)
            if trimmedKey.isEmpty {
                HermesNextMagpieKeyStore.remove()
            } else {
                HermesNextMagpieKeyStore.save(trimmedKey, for: normalized)
            }
            HermesNextMagpieQuotaStore.shared.notifyKeyChanged()
        } else if previousOrigin != nextOrigin {
            HermesNextMagpieQuotaStore.shared.clearCache()
        }
        validationError = nil
        onSaved?(true)
        dismiss()
    }
}

struct HermesNextMagpieSettingsView: View {
    @Bindable private var settings = HermesNextMagpieSettings.shared
    @State private var draftURL: String = ""
    @State private var draftKey: String = ""
    @State private var keyEdited = false
    @State private var keyCleared = false
    @State private var validationError: String?
    @State private var savedNotice = false
    @State private var showingPreviewConsole = false

    var body: some View {
        HermesNextMagpieSettingsForm(
            draftURL: $draftURL,
            draftKey: $draftKey,
            keyEdited: $keyEdited,
            keyCleared: $keyCleared,
            validationError: $validationError,
            showOpenConsoleButton: settings.isConfigured,
            savedNotice: savedNotice,
            onDraftChanged: { savedNotice = false },
            onSaveURL: saveURL,
            onOpenConsole: { showingPreviewConsole = true }
        )
        .navigationTitle(String(localized: "Magpie Console"))
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
        .toolbar {
            ToolbarItem(placement: .confirmationAction) {
                Button(String(localized: "Save")) {
                    saveURL()
                }
            }
        }
        .onAppear {
            draftURL = settings.baseURLString
            draftKey = ""
            keyEdited = false
            keyCleared = false
        }
        .sheet(isPresented: $showingPreviewConsole) {
            HermesNextMagpieConsoleSheet(initialTab: nil, sessionID: nil)
        }
    }

    private func saveURL() {
        let trimmed = draftURL.trimmingCharacters(in: .whitespacesAndNewlines)
        let previousOrigin = settings.normalizedBaseURL.flatMap(HermesNextPureLogic.magpieOriginKey(for:))
        if trimmed.isEmpty {
            settings.baseURLString = ""
            HermesNextMagpieKeyStore.remove()
            HermesNextMagpieQuotaStore.shared.notifyKeyChanged()
            draftKey = ""
            keyEdited = false
            keyCleared = false
            validationError = nil
            savedNotice = true
            return
        }
        guard let normalized = HermesNextMagpieSettings.normalizeBaseURL(trimmed) else {
            validationError = String(localized: "Enter a valid http:// or https:// Magpie address, such as http://10.126.126.40:3430.")
            savedNotice = false
            return
        }
        let nextOrigin = HermesNextPureLogic.magpieOriginKey(for: normalized)
        settings.baseURLString = normalized.absoluteString
        draftURL = normalized.absoluteString
        if keyCleared {
            HermesNextMagpieKeyStore.remove()
            HermesNextMagpieQuotaStore.shared.notifyKeyChanged()
        } else if keyEdited {
            let trimmedKey = draftKey.trimmingCharacters(in: .whitespacesAndNewlines)
            if trimmedKey.isEmpty {
                HermesNextMagpieKeyStore.remove()
            } else {
                HermesNextMagpieKeyStore.save(trimmedKey, for: normalized)
            }
            HermesNextMagpieQuotaStore.shared.notifyKeyChanged()
        } else if previousOrigin != nextOrigin {
            HermesNextMagpieQuotaStore.shared.clearCache()
        }
        draftKey = ""
        keyEdited = false
        keyCleared = false
        validationError = nil
        savedNotice = true
    }
}

private struct HermesNextMagpieSettingsForm: View {
    @Bindable private var settings = HermesNextMagpieSettings.shared
    @Bindable private var quotaStore = HermesNextMagpieQuotaStore.shared
    @Binding var draftURL: String
    @Binding var draftKey: String
    @Binding var keyEdited: Bool
    @Binding var keyCleared: Bool
    @Binding var validationError: String?
    let showOpenConsoleButton: Bool
    var savedNotice: Bool = false
    var onDraftChanged: (() -> Void)? = nil
    var onSaveURL: (() -> Void)? = nil
    var onOpenConsole: (() -> Void)? = nil

    @State private var isTestingConnection = false
    @State private var testResultMessage: String?
    @State private var testResultSucceeded = false

    private var candidateURL: URL? {
        HermesNextMagpieSettings.normalizeBaseURL(draftURL)
    }

    private var hasSavedKeyForCandidate: Bool {
        guard !keyCleared, let url = candidateURL else { return false }
        return quotaStore.hasStoredKey(for: url)
    }

    var body: some View {
        Form {
            Section {
                Toggle(isOn: $settings.isEnabled) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(String(localized: "Show Magpie in Chat Tools"))
                        Text(String(localized: "Adds Magpie Quota, Routing & Groups shortcuts to the chat ··· menu"))
                            .font(.caption)
                            .foregroundStyle(Theme.secondaryText)
                    }
                }
            }

            Section {
                TextField("http://10.126.126.40:3430", text: $draftURL)
                    .font(.body.monospaced())
                    #if os(iOS)
                    .keyboardType(.URL)
                    .textInputAutocapitalization(.never)
                    #endif
                    .autocorrectionDisabled()
                    .onChange(of: draftURL) { _, _ in
                        validationError = nil
                        testResultMessage = nil
                        onDraftChanged?()
                    }

                if let validationError {
                    Text(validationError)
                        .font(.caption)
                        .foregroundStyle(Theme.danger)
                } else if let preview = candidateURL {
                    Text(String(localized: "Normalized URL: \(preview.absoluteString)"))
                        .font(.caption)
                        .foregroundStyle(Theme.secondaryText)
                }
            } header: {
                Text(String(localized: "Magpie Web UI Address"))
            } footer: {
                Text(String(localized: "Shared across all gateways on this device. Leave empty to clear. Stored locally in UserDefaults."))
            }

            Section {
                HStack(spacing: 8) {
                    SecureField(
                        hasSavedKeyForCandidate
                            ? String(localized: "Saved for this host (enter to replace)")
                            : String(localized: "Read-Only Gateway Key"),
                        text: $draftKey
                    )
                    .font(.body.monospaced())
                    #if os(iOS)
                    .textInputAutocapitalization(.never)
                    #endif
                    .autocorrectionDisabled()
                    .onChange(of: draftKey) { _, newValue in
                        if !newValue.isEmpty {
                            keyEdited = true
                            keyCleared = false
                        }
                        testResultMessage = nil
                        onDraftChanged?()
                    }

                    if hasSavedKeyForCandidate || !draftKey.isEmpty {
                        Button {
                            draftKey = ""
                            keyEdited = false
                            keyCleared = true
                            testResultMessage = nil
                            onDraftChanged?()
                        } label: {
                            Image(systemName: "xmark.circle.fill")
                                .foregroundStyle(Theme.secondaryText)
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel(String(localized: "Clear Read-Only Key"))
                    }
                }

                if hasSavedKeyForCandidate && draftKey.isEmpty {
                    Label(String(localized: "Bound to current host in Keychain"), systemImage: "checkmark.shield")
                        .font(.caption)
                        .foregroundStyle(Theme.success)
                }

                Button {
                    Task { await runConnectionTest() }
                } label: {
                    HStack {
                        Text(String(localized: "Test Read-Only Connection"))
                        if isTestingConnection {
                            Spacer()
                            ProgressView()
                                .controlSize(.small)
                        }
                    }
                }
                .disabled(isTestingConnection || candidateURL == nil || (draftKey.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !hasSavedKeyForCandidate))

                if let testResultMessage {
                    Label(testResultMessage, systemImage: testResultSucceeded ? "checkmark.circle.fill" : "exclamationmark.triangle.fill")
                        .font(.caption)
                        .foregroundStyle(testResultSucceeded ? Theme.success : Theme.danger)
                }
            } header: {
                Text(String(localized: "Native Quota (Read-Only Cache)"))
            } footer: {
                Text(String(localized: "Recommended: create a read-only key with `magpie gateway-key add <name> --read-only`. Only reads cached quotas; cannot run models or edit settings. Stored in local Keychain bound to this host."))
            }

            if let onSaveURL {
                Section {
                    Button(String(localized: "Save Magpie Settings")) {
                        onSaveURL()
                    }
                    if savedNotice {
                        Label(String(localized: "Saved"), systemImage: "checkmark.circle.fill")
                            .font(.caption)
                            .foregroundStyle(Theme.success)
                    }
                }
            }

            Section {
                Picker(String(localized: "Default View"), selection: $settings.defaultTab) {
                    ForEach(HermesNextMagpieTab.allCases) { tab in
                        Text(tab.title).tag(tab)
                    }
                }

                Toggle(isOn: $settings.attachSessionID) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(String(localized: "Attach Current Session ID"))
                        Text(String(localized: "Appends ?session=<id> when opening the Routing view"))
                            .font(.caption)
                            .foregroundStyle(Theme.secondaryText)
                    }
                }
            } header: {
                Text(String(localized: "Console Behavior"))
            }

            if showOpenConsoleButton, let onOpenConsole {
                Section {
                    Button {
                        onOpenConsole()
                    } label: {
                        Label(String(localized: "Open Magpie Console"), systemImage: "waveform.path.ecg")
                    }
                }
            }
        }
        .formStyle(.grouped)
    }

    private func runConnectionTest() async {
        guard let url = candidateURL else { return }
        let keyToTest: String
        let typed = draftKey.trimmingCharacters(in: .whitespacesAndNewlines)
        if !typed.isEmpty {
            keyToTest = typed
        } else if let saved = HermesNextMagpieKeyStore.load(for: url) {
            keyToTest = saved
        } else {
            testResultSucceeded = false
            testResultMessage = String(localized: "Enter a read-only Gateway Key first.")
            return
        }
        isTestingConnection = true
        let result = await quotaStore.testConnection(baseURL: url, rawKey: keyToTest)
        isTestingConnection = false
        switch result {
        case .success(let count):
            testResultSucceeded = true
            testResultMessage = String(localized: "Connected · \(count) cached cards")
        case .failure(let message):
            testResultSucceeded = false
            testResultMessage = message
        }
    }
}

private final class HermesNextMagpieWebViewCoordinator: NSObject, WKNavigationDelegate, WKUIDelegate {
    var url: URL
    var estimatedProgress: Binding<Double>
    var isLoading: Binding<Bool>
    var loadError: Binding<String?>
    var onOpenExternalURL: (URL) -> Void

    private var lastLoadedURL: URL?
    private var lastReloadNonce: Int = -1
    private var progressObservation: NSKeyValueObservation?
    private var loadingObservation: NSKeyValueObservation?

    init(
        url: URL,
        estimatedProgress: Binding<Double>,
        isLoading: Binding<Bool>,
        loadError: Binding<String?>,
        onOpenExternalURL: @escaping (URL) -> Void
    ) {
        self.url = url
        self.estimatedProgress = estimatedProgress
        self.isLoading = isLoading
        self.loadError = loadError
        self.onOpenExternalURL = onOpenExternalURL
    }

    func update(
        url: URL,
        estimatedProgress: Binding<Double>,
        isLoading: Binding<Bool>,
        loadError: Binding<String?>,
        onOpenExternalURL: @escaping (URL) -> Void
    ) {
        self.url = url
        self.estimatedProgress = estimatedProgress
        self.isLoading = isLoading
        self.loadError = loadError
        self.onOpenExternalURL = onOpenExternalURL
    }

    func observe(_ webView: WKWebView) {
        progressObservation = webView.observe(\.estimatedProgress, options: [.new]) { [weak self] _, change in
            guard let progress = change.newValue else { return }
            Task { @MainActor [weak self] in
                self?.estimatedProgress.wrappedValue = progress
            }
        }
        loadingObservation = webView.observe(\.isLoading, options: [.new]) { [weak self] _, change in
            guard let loading = change.newValue else { return }
            Task { @MainActor [weak self] in
                self?.isLoading.wrappedValue = loading
            }
        }
    }

    func teardown(_ webView: WKWebView) {
        progressObservation?.invalidate()
        loadingObservation?.invalidate()
        progressObservation = nil
        loadingObservation = nil
        webView.navigationDelegate = nil
        webView.uiDelegate = nil
        webView.stopLoading()
    }

    func loadIfNeeded(url: URL, reloadNonce: Int, in webView: WKWebView) {
        guard lastLoadedURL != url || lastReloadNonce != reloadNonce else { return }
        lastLoadedURL = url
        lastReloadNonce = reloadNonce
        let request = URLRequest(url: url, cachePolicy: .reloadRevalidatingCacheData, timeoutInterval: 10)
        webView.load(request)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        loadError.wrappedValue = nil
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: any Error) {
        handleError(error)
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: any Error) {
        handleError(error)
    }

    private func handleError(_ error: any Error) {
        let nsError = error as NSError
        if nsError.domain == NSURLErrorDomain && nsError.code == NSURLErrorCancelled {
            return
        }
        isLoading.wrappedValue = false
        loadError.wrappedValue = error.localizedDescription
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction) async -> WKNavigationActionPolicy {
        if let target = navigationAction.request.url,
           let scheme = target.scheme?.lowercased(),
           scheme != "http" && scheme != "https" && scheme != "about" {
            return .cancel
        }
        if navigationAction.navigationType == .linkActivated,
           let target = navigationAction.request.url,
           isExternalHTTPURL(target) {
            onOpenExternalURL(target)
            return .cancel
        }
        return .allow
    }

    func webView(
        _ webView: WKWebView,
        createWebViewWith configuration: WKWebViewConfiguration,
        for navigationAction: WKNavigationAction,
        windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        if let target = navigationAction.request.url {
            if isSameOrigin(target, as: url) {
                webView.load(URLRequest(url: target))
            } else if isExternalHTTPURL(target) {
                onOpenExternalURL(target)
            }
        }
        return nil
    }

    private func isExternalHTTPURL(_ candidate: URL) -> Bool {
        guard let scheme = candidate.scheme?.lowercased(), scheme == "http" || scheme == "https" else {
            return false
        }
        return !isSameOrigin(candidate, as: url)
    }

    private func isSameOrigin(_ lhs: URL, as rhs: URL) -> Bool {
        guard let leftOrigin = HermesNextPureLogic.magpieOriginKey(for: lhs),
              let rightOrigin = HermesNextPureLogic.magpieOriginKey(for: rhs) else {
            return false
        }
        return leftOrigin == rightOrigin
    }
}

#if os(iOS)
private struct HermesNextMagpieWebView: UIViewRepresentable {
    let url: URL
    let reloadNonce: Int
    @Binding var estimatedProgress: Double
    @Binding var isLoading: Bool
    @Binding var loadError: String?
    let onOpenExternalURL: (URL) -> Void

    func makeCoordinator() -> HermesNextMagpieWebViewCoordinator {
        HermesNextMagpieWebViewCoordinator(
            url: url,
            estimatedProgress: $estimatedProgress,
            isLoading: $isLoading,
            loadError: $loadError,
            onOpenExternalURL: onOpenExternalURL
        )
    }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        config.allowsInlineMediaPlayback = true
        let webView = WKWebView(frame: .zero, configuration: config)
        webView.navigationDelegate = context.coordinator
        webView.uiDelegate = context.coordinator
        webView.allowsBackForwardNavigationGestures = true
        context.coordinator.observe(webView)
        context.coordinator.loadIfNeeded(url: url, reloadNonce: reloadNonce, in: webView)
        return webView
    }

    func updateUIView(_ webView: WKWebView, context: Context) {
        context.coordinator.update(
            url: url,
            estimatedProgress: $estimatedProgress,
            isLoading: $isLoading,
            loadError: $loadError,
            onOpenExternalURL: onOpenExternalURL
        )
        context.coordinator.loadIfNeeded(url: url, reloadNonce: reloadNonce, in: webView)
    }

    static func dismantleUIView(_ webView: WKWebView, coordinator: HermesNextMagpieWebViewCoordinator) {
        coordinator.teardown(webView)
    }
}
#elseif os(macOS)
private struct HermesNextMagpieWebView: NSViewRepresentable {
    let url: URL
    let reloadNonce: Int
    @Binding var estimatedProgress: Double
    @Binding var isLoading: Bool
    @Binding var loadError: String?
    let onOpenExternalURL: (URL) -> Void

    func makeCoordinator() -> HermesNextMagpieWebViewCoordinator {
        HermesNextMagpieWebViewCoordinator(
            url: url,
            estimatedProgress: $estimatedProgress,
            isLoading: $isLoading,
            loadError: $loadError,
            onOpenExternalURL: onOpenExternalURL
        )
    }

    func makeNSView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        let webView = WKWebView(frame: .zero, configuration: config)
        webView.navigationDelegate = context.coordinator
        webView.uiDelegate = context.coordinator
        context.coordinator.observe(webView)
        context.coordinator.loadIfNeeded(url: url, reloadNonce: reloadNonce, in: webView)
        return webView
    }

    func updateNSView(_ webView: WKWebView, context: Context) {
        context.coordinator.update(
            url: url,
            estimatedProgress: $estimatedProgress,
            isLoading: $isLoading,
            loadError: $loadError,
            onOpenExternalURL: onOpenExternalURL
        )
        context.coordinator.loadIfNeeded(url: url, reloadNonce: reloadNonce, in: webView)
    }

    static func dismantleNSView(_ webView: WKWebView, coordinator: HermesNextMagpieWebViewCoordinator) {
        coordinator.teardown(webView)
    }
}
#endif
