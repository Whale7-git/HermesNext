import HermesKit
import SwiftUI

private struct HermesNextStartMultiSelectKey: EnvironmentKey {
    static let defaultValue: ((String) -> Void)? = nil
}

extension EnvironmentValues {
    var hermesNextStartMultiSelect: ((String) -> Void)? {
        get { self[HermesNextStartMultiSelectKey.self] }
        set { self[HermesNextStartMultiSelectKey.self] = newValue }
    }
}

nonisolated struct HermesNextChatToolsAvailability: Sendable {
    let contextUsage: Bool
    let questionsOutline: Bool
    let messageExport: Bool

    var hasAny: Bool { contextUsage || questionsOutline || messageExport }
}

enum HermesNextChatSheet: Identifiable {
    case contextUsage
    case questionsOutline
    case messageExport(preselectID: String?)
    case magpieQuota
    case magpie(tab: HermesNextMagpieTab?)
    case magpieSettings

    var id: String {
        switch self {
        case .contextUsage: return "contextUsage"
        case .questionsOutline: return "questionsOutline"
        case .messageExport(let preselectID): return "messageExport-\(preselectID ?? "none")"
        case .magpieQuota: return "magpieQuota"
        case .magpie(let tab): return "magpie-\(tab?.rawValue ?? "default")"
        case .magpieSettings: return "magpieSettings"
        }
    }
}

struct HermesNextChatToolsMenuItems: View {
    let availability: HermesNextChatToolsAvailability
    let onOpenContextUsage: () -> Void
    let onOpenQuestionsOutline: () -> Void
    let onOpenMessageExport: () -> Void
    var effectiveModel: String? = nil
    var onOpenMagpieQuota: (() -> Void)? = nil
    var onOpenMagpie: ((HermesNextMagpieTab?) -> Void)? = nil
    var onOpenMagpieSettings: (() -> Void)? = nil

    @Bindable private var magpie = HermesNextMagpieSettings.shared
    @Bindable private var quotaStore = HermesNextMagpieQuotaStore.shared

    private var quotaSummary: (titleSuffix: String?, subtitle: String?) {
        guard let base = magpie.normalizedBaseURL,
              quotaStore.hasStoredKey(for: base) else { return (nil, nil) }
        let cards = quotaStore.cards(for: base)
        guard !cards.isEmpty else { return (nil, nil) }
        let match = HermesNextPureLogic.matchMagpieQuota(cards: cards, modelName: effectiveModel)
        let labels = HermesNextMagpieMenuLabels(
            justNow: String(localized: "just now"),
            minutesAgoFormat: String(localized: "%dm ago"),
            hoursAgoFormat: String(localized: "%dh ago"),
            daysAgoFormat: String(localized: "%dd ago"),
            staleTag: String(localized: "Stale quota")
        )
        return HermesNextPureLogic.compactQuotaMenuSummary(match: match, now: Date(), labels: labels)
    }

    var body: some View {
        if availability.contextUsage {
            Button(String(localized: "Context Usage"), systemImage: "gauge.with.dots.needle.33percent", action: onOpenContextUsage)
        }
        if availability.questionsOutline {
            Button(String(localized: "My Questions"), systemImage: "list.bullet.indent", action: onOpenQuestionsOutline)
        }
        if availability.messageExport {
            Button(String(localized: "Export Messages"), systemImage: "checklist", action: onOpenMessageExport)
        }
        if magpie.isEnabled, onOpenMagpieQuota != nil || onOpenMagpie != nil || onOpenMagpieSettings != nil {
            Divider()
            if magpie.isConfigured {
                if let onOpenMagpieQuota {
                    let summary = quotaSummary
                    let baseTitle = String(localized: "Magpie Quota")
                    #if os(iOS)
                    Button(action: onOpenMagpieQuota) {
                        if let suffix = summary.titleSuffix {
                            Text("\(baseTitle) · \(suffix)")
                        } else {
                            Text(baseTitle)
                        }
                        if let subtitle = summary.subtitle {
                            Text(subtitle)
                        }
                        Image(systemName: "gauge.with.dots.needle.67percent")
                    }
                    #else
                    let macTitle: String = {
                        if let suffix = summary.titleSuffix, let sub = summary.subtitle {
                            return "\(baseTitle) · \(suffix) (\(sub))"
                        }
                        if let suffix = summary.titleSuffix {
                            return "\(baseTitle) · \(suffix)"
                        }
                        return baseTitle
                    }()
                    Button(macTitle, systemImage: "gauge.with.dots.needle.67percent", action: onOpenMagpieQuota)
                    #endif
                }
                Button(String(localized: "Magpie Routing"), systemImage: "waveform.path.ecg") {
                    onOpenMagpie?(.routing)
                }
                Button(String(localized: "Magpie Groups"), systemImage: "square.grid.2x2") {
                    onOpenMagpie?(.groups)
                }
                Button(String(localized: "Magpie Settings…"), systemImage: "slider.horizontal.3") {
                    onOpenMagpieSettings?()
                }
            } else {
                Button(String(localized: "Connect Magpie…"), systemImage: "waveform.path.ecg") {
                    onOpenMagpieSettings?()
                }
            }
        }
    }
}

struct HermesNextNormalChatToolsMenu: View {
    let availability: HermesNextChatToolsAvailability
    let onOpenContextUsage: () -> Void
    let onOpenQuestionsOutline: () -> Void
    let onOpenMessageExport: () -> Void
    var effectiveModel: String? = nil
    var onOpenMagpieQuota: (() -> Void)? = nil
    var onOpenMagpie: ((HermesNextMagpieTab?) -> Void)? = nil
    var onOpenMagpieSettings: (() -> Void)? = nil

    @Bindable private var magpie = HermesNextMagpieSettings.shared

    var body: some View {
        if availability.hasAny || magpie.isEnabled {
            Menu {
                HermesNextChatToolsMenuItems(
                    availability: availability,
                    onOpenContextUsage: onOpenContextUsage,
                    onOpenQuestionsOutline: onOpenQuestionsOutline,
                    onOpenMessageExport: onOpenMessageExport,
                    effectiveModel: effectiveModel,
                    onOpenMagpieQuota: onOpenMagpieQuota,
                    onOpenMagpie: onOpenMagpie,
                    onOpenMagpieSettings: onOpenMagpieSettings
                )
            } label: {
                #if os(macOS)
                Image(systemName: "ellipsis.circle")
                #else
                Label(String(localized: "Chat Tools"), systemImage: "ellipsis.circle")
                #endif
            }
            .accessibilityLabel(String(localized: "Chat Tools"))
            .accessibilityIdentifier("hermesnext.chatToolsMenu")
            .help(String(localized: "Chat Tools"))
        }
    }
}

struct HermesNextChatToolsPresenter: ViewModifier {
    @Bindable var conversation: ConversationModel
    @Binding var activeSheet: HermesNextChatSheet?
    let availability: HermesNextChatToolsAvailability
    let canCompact: Bool
    let compactUnavailableReason: String?
    let onCompact: (() -> Void)?
    let onJumpToRow: ((String, String, Bool) -> Void)?
    var jumpNotice: Binding<String?> = .constant(nil)
    var jumpNoticeIsReply: Bool = false

    @Bindable private var magpie = HermesNextMagpieSettings.shared
    @Bindable private var quotaStore = HermesNextMagpieQuotaStore.shared

    @State private var pendingJump: (rowID: String, displayID: String, isReply: Bool)?
    @State private var pendingOpenMagpieAfterSettings: HermesNextChatSheet?
    @State private var pendingSheetAfterDismiss: HermesNextChatSheet?

    private var currentEffectiveModel: String? {
        HermesNextContextFormatters.effectiveModelName(for: conversation)
    }

    private var quotaPrefetchTaskID: String {
        "\(magpie.isEnabled)|\(magpie.normalizedBaseURL?.absoluteString ?? "")|\(currentEffectiveModel ?? "")|\(quotaStore.keyVersion)"
    }

    func body(content: Content) -> some View {
        content
            .environment(
                \.hermesNextStartMultiSelect,
                availability.messageExport ? { rowID in
                    activeSheet = .messageExport(preselectID: rowID)
                } : nil
            )
            .task(id: quotaPrefetchTaskID) {
                guard magpie.isEnabled,
                      let base = magpie.normalizedBaseURL,
                      HermesNextMagpieKeyStore.hasStoredKey(for: base) else {
                    return
                }
                await quotaStore.refreshIfNeeded(baseURL: base, force: false)
            }
            .alert(
                jumpNoticeIsReply ? String(localized: "Reply Outline") : String(localized: "My Questions"),
                isPresented: Binding(
                    get: { jumpNotice.wrappedValue != nil },
                    set: { if !$0 { jumpNotice.wrappedValue = nil } }
                )
            ) {
                Button(String(localized: "OK"), role: .cancel) {}
            } message: {
                Text(jumpNotice.wrappedValue ?? "")
            }
            .sheet(item: $activeSheet, onDismiss: {
                if let target = pendingJump {
                    pendingJump = nil
                    onJumpToRow?(target.rowID, target.displayID, target.isReply)
                } else if let next = pendingSheetAfterDismiss {
                    pendingSheetAfterDismiss = nil
                    activeSheet = next
                } else if let afterSettings = pendingOpenMagpieAfterSettings {
                    pendingOpenMagpieAfterSettings = nil
                    activeSheet = afterSettings
                }
            }) { sheet in
                switch sheet {
                case .contextUsage:
                    HermesNextContextUsageSheet(
                        conversation: conversation,
                        canCompact: canCompact,
                        compactUnavailableReason: compactUnavailableReason,
                        onCompact: onCompact
                    )
                case .questionsOutline:
                    HermesNextQuestionsOutlineSheet(conversation: conversation) { rowID, displayID, isReply in
                        pendingJump = (rowID, displayID, isReply)
                    }
                case .messageExport(let preselectID):
                    HermesNextMessageExportSheet(
                        conversation: conversation,
                        preselectedRowID: preselectID
                    )
                case .magpieQuota:
                    HermesNextMagpieQuotaSheet(
                        effectiveModel: currentEffectiveModel,
                        onOpenWebUsage: {
                            pendingSheetAfterDismiss = .magpie(tab: .usage)
                        },
                        onOpenSettings: {
                            pendingOpenMagpieAfterSettings = .magpieQuota
                            pendingSheetAfterDismiss = .magpieSettings
                        }
                    )
                case .magpie(let tab):
                    HermesNextMagpieConsoleSheet(
                        initialTab: tab,
                        sessionID: conversation.runtimeSessionID ?? conversation.sessionID
                    )
                case .magpieSettings:
                    HermesNextMagpieSettingsSheet { openAfterSave in
                        if openAfterSave {
                            if pendingOpenMagpieAfterSettings == nil {
                                pendingOpenMagpieAfterSettings = .magpie(tab: nil)
                            }
                        } else {
                            pendingOpenMagpieAfterSettings = nil
                        }
                    }
                }
            }
    }
}
