import Foundation
import SwiftUI

/// Local presentation preference, independent of every gateway and conversation.
nonisolated enum AppLanguage: String, CaseIterable, Hashable, Sendable {
    case system, chinese, english

    static let preferenceKey = "hermesnext.interfaceLanguage"

    static var selected: Self {
        UserDefaults.standard.string(forKey: preferenceKey).flatMap { Self(rawValue: $0) } ?? .system
    }

    var usesSimplifiedChinese: Bool {
        switch self {
        case .chinese: true
        case .english: false
        case .system:
            Locale.preferredLanguages.first.map { language in
                let id = language.lowercased()
                return id.hasPrefix("zh-hans") || id == "zh" || id == "zh-cn" || id == "zh-sg"
            } ?? false
        }
    }

    var locale: Locale {
        switch self {
        case .chinese: Locale(identifier: "zh-Hans")
        case .english: Locale(identifier: "en")
        case .system: .autoupdatingCurrent
        }
    }

    /// Resolved presentation strings for existing views that require String instead of
    /// LocalizedStringKey. The English key is the fallback for missing translations.
    static func text(_ key: String) -> String {
        guard selected.usesSimplifiedChinese,
              let url = Bundle.main.url(forResource: "zh-Hans", withExtension: "lproj"),
              let bundle = Bundle(url: url) else { return key }
        return bundle.localizedString(forKey: key, value: key, table: "Localizable")
    }
    static func format(_ key: String, _ arguments: CVarArg...) -> String {
        String(format: text(key), locale: selected.locale, arguments: arguments)
    }
}

struct LanguageSettingsSection: View {
    @AppStorage(AppLanguage.preferenceKey) private var language = AppLanguage.system

    var body: some View {
        Section {
            Picker("Interface language", selection: $language) {
                Text("System default").tag(AppLanguage.system)
                Text(verbatim: "简体中文").tag(AppLanguage.chinese)
                Text(verbatim: "English").tag(AppLanguage.english)
            }
            .accessibilityIdentifier("HermesNextLanguage")
        } header: {
            Text(verbatim: "Language / 语言")
        } footer: {
            Text("Choose the language used by this app. Your chats and gateway settings are unchanged.")
        }
    }
}

struct LanguageSettingsMenu: View {
    @AppStorage(AppLanguage.preferenceKey) private var language = AppLanguage.system

    var body: some View {
        Menu {
            Picker("Interface language", selection: $language) {
                Text("System default").tag(AppLanguage.system)
                Text(verbatim: "简体中文").tag(AppLanguage.chinese)
                Text(verbatim: "English").tag(AppLanguage.english)
            }
        } label: {
            Label("Language / 语言", systemImage: "globe")
                .font(.subheadline)
        }
        .accessibilityIdentifier("HermesNextWelcomeLanguage")
    }
}
