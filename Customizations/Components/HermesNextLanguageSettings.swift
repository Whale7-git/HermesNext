import SwiftUI
#if os(iOS)
import UIKit
#endif

// Native language settings only. No conversation or app-owned language state.
struct HermesNextLanguageSection: View {
    var body: some View {
        Section {
            #if os(iOS)
            HermesNextLanguageButton()
            #else
            Text("Change the app language in System Settings → General → Language & Region → Applications.")
                .font(.subheadline)
                .foregroundStyle(.secondary)
            #endif
        } header: {
            Text("Interface language")
        } footer: {
            #if os(iOS)
            Text("Change the app language in Settings. iOS may restart the app.")
            #endif
        }
    }
}

#if os(iOS)
struct HermesNextLanguageButton: View {
    @Environment(\.openURL) private var openURL
    var iconOnly = false

    var body: some View {
        Button {
            if let url = URL(string: UIApplication.openSettingsURLString) {
                openURL(url)
            }
        } label: {
            if iconOnly {
                Image(systemName: "globe")
                    .frame(minWidth: 44, minHeight: 44)
            } else {
                Label("Interface language", systemImage: "globe")
            }
        }
        .accessibilityLabel("Interface language")
        .accessibilityIdentifier("HermesNextLanguage")
    }
}
#endif
