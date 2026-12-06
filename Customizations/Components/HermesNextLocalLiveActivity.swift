import Foundation
import Observation
#if os(iOS)
import ActivityKit
import CoreLocation
import UserNotifications
#endif

/// User-selectable maximum background location keep-alive window per turn.
enum HermesNextKeepAliveDuration: Int, CaseIterable, Identifiable, Sendable {
    case fifteenMinutes = 15
    case thirtyMinutes = 30
    case oneHour = 60
    case twoHours = 120
    case untilFinished = 0

    var id: Int { rawValue }

    var label: String {
        switch self {
        case .fifteenMinutes: return "15 分钟"
        case .thirtyMinutes: return "30 分钟"
        case .oneHour: return "60 分钟"
        case .twoHours: return "2 小时"
        case .untilFinished: return "持续到任务结束"
        }
    }
}

/// How long a finished Live Activity stays visible before auto-dismissal.
enum HermesNextDoneDismissDuration: Int, CaseIterable, Identifiable, Sendable {
    case thirtySeconds = 30
    case twoMinutes = 120
    case fourMinutes = 240

    var id: Int { rawValue }

    var label: String {
        switch self {
        case .thirtySeconds: return "30 秒"
        case .twoMinutes: return "2 分钟"
        case .fourMinutes: return "4 分钟"
        }
    }
}

/// Persists opt-in settings for local Live Activity fallback, on-demand low-accuracy location keep-alive,
/// and optional local completion notifications.
@MainActor
@Observable
final class HermesNextLocalLiveActivitySettings {
    static let shared = HermesNextLocalLiveActivitySettings()
    private static let enabledKey = "hermesnext.localLiveActivityEnabled"
    private static let keepAliveKey = "hermesnext.locationKeepAliveEnabled"
    private static let durationKey = "hermesnext.locationKeepAliveMinutes"
    private static let doneDismissKey = "hermesnext.liveActivityDoneDismissSeconds"
    private static let localNotifyKey = "hermesnext.localCompletionNotificationEnabled"

    var isEnabled: Bool {
        didSet {
            UserDefaults.standard.set(isEnabled, forKey: Self.enabledKey)
            #if os(iOS)
            if !isEnabled {
                HermesNextLocationKeepAlive.shared.endKeepAlive()
            }
            #endif
        }
    }

    var locationKeepAliveEnabled: Bool {
        didSet {
            UserDefaults.standard.set(locationKeepAliveEnabled, forKey: Self.keepAliveKey)
            #if os(iOS)
            if !locationKeepAliveEnabled {
                HermesNextLocationKeepAlive.shared.endKeepAlive()
            }
            #endif
        }
    }

    var keepAliveDuration: HermesNextKeepAliveDuration {
        didSet {
            UserDefaults.standard.set(keepAliveDuration.rawValue, forKey: Self.durationKey)
            #if os(iOS)
            if HermesNextLocationKeepAlive.shared.isKeepingAlive {
                HermesNextLocationKeepAlive.shared.beginKeepAlive()
            }
            #endif
        }
    }

    var doneDismissDuration: HermesNextDoneDismissDuration {
        didSet {
            UserDefaults.standard.set(doneDismissDuration.rawValue, forKey: Self.doneDismissKey)
        }
    }

    /// Optional local completion banner when a turn finishes in background (off by default to avoid duplicating Bark).
    var localCompletionNotificationEnabled: Bool {
        didSet {
            UserDefaults.standard.set(localCompletionNotificationEnabled, forKey: Self.localNotifyKey)
            #if os(iOS)
            if localCompletionNotificationEnabled {
                Task {
                    _ = try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound])
                }
            }
            #endif
        }
    }

    private init() {
        self.isEnabled = UserDefaults.standard.bool(forKey: Self.enabledKey)
        if UserDefaults.standard.object(forKey: Self.keepAliveKey) == nil {
            self.locationKeepAliveEnabled = true
        } else {
            self.locationKeepAliveEnabled = UserDefaults.standard.bool(forKey: Self.keepAliveKey)
        }
        if UserDefaults.standard.object(forKey: Self.durationKey) == nil {
            self.keepAliveDuration = .fifteenMinutes
        } else {
            let stored = UserDefaults.standard.integer(forKey: Self.durationKey)
            self.keepAliveDuration = HermesNextKeepAliveDuration(rawValue: stored) ?? .fifteenMinutes
        }
        if UserDefaults.standard.object(forKey: Self.doneDismissKey) == nil {
            self.doneDismissDuration = .twoMinutes
        } else {
            let stored = UserDefaults.standard.integer(forKey: Self.doneDismissKey)
            self.doneDismissDuration = HermesNextDoneDismissDuration(rawValue: stored) ?? .twoMinutes
        }
        self.localCompletionNotificationEnabled = UserDefaults.standard.bool(forKey: Self.localNotifyKey)
    }
}

#if os(iOS)
/// Posts an optional local completion notification when a background turn finishes (LAN/Tailscale friendly).
enum HermesNextLocalNotification {
    @MainActor
    static func postTurnFinished(title: String, body: String?, ok: Bool, sessionID: String) {
        guard HermesNextLocalLiveActivitySettings.shared.localCompletionNotificationEnabled else { return }
        let content = UNMutableNotificationContent()
        content.title = ok ? "\(title) · 已完成" : "\(title) · 未完成"
        let trimmed = body?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        content.body = trimmed.isEmpty ? (ok ? "任务已结束，点此查看回复。" : "任务已停止或未完成。") : trimmed
        content.sound = .default
        content.threadIdentifier = sessionID
        let identifier = "hermesnext.local.done.\(sessionID).\(Int(Date.now.timeIntervalSince1970))"
        let request = UNNotificationRequest(identifier: identifier, content: content, trigger: nil)
        UNUserNotificationCenter.current().add(request)
    }
}

private nonisolated final class HermesNextLocationDelegateProxy: NSObject, CLLocationManagerDelegate, @unchecked Sendable {
    private let onAuthChange: @Sendable (CLAuthorizationStatus) -> Void

    init(onAuthChange: @escaping @Sendable (CLAuthorizationStatus) -> Void) {
        self.onAuthChange = onAuthChange
        super.init()
    }

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        onAuthChange(manager.authorizationStatus)
    }

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {}

    func locationManager(_ manager: CLLocationManager, didFailWithError error: any Error) {}
}

/// On-demand 3 km coarse location keep-alive: active only while a Hermes turn runs in the background,
/// stopped immediately when the turn finishes, when returning to foreground, when disconnected > 3 min,
/// or after the user-selected safety timeout.
@MainActor
@Observable
final class HermesNextLocationKeepAlive {
    static let shared = HermesNextLocationKeepAlive()

    private let manager = CLLocationManager()
    private var delegateProxy: HermesNextLocationDelegateProxy?
    private var safetyStopTask: Task<Void, Never>?

    private(set) var authorizationStatus: CLAuthorizationStatus
    private(set) var isKeepingAlive = false

    private init() {
        self.authorizationStatus = manager.authorizationStatus
        manager.desiredAccuracy = kCLLocationAccuracyThreeKilometers
        manager.distanceFilter = kCLDistanceFilterNone
        manager.pausesLocationUpdatesAutomatically = false
        let proxy = HermesNextLocationDelegateProxy { status in
            Task { @MainActor in
                HermesNextLocationKeepAlive.shared.authorizationStatus = status
            }
        }
        self.delegateProxy = proxy
        manager.delegate = proxy
    }

    var areActivitiesEnabled: Bool {
        ActivityAuthorizationInfo().areActivitiesEnabled
    }

    var authorizationLabel: String {
        switch authorizationStatus {
        case .authorizedAlways:
            return "始终允许（推荐，无蓝标）"
        case .authorizedWhenInUse:
            return "使用期间（后台会显示定位蓝标）"
        case .denied:
            return "已拒绝（请前往系统设置开启）"
        case .restricted:
            return "受系统限制"
        case .notDetermined:
            return "未授权"
        @unknown default:
            return "未知状态"
        }
    }

    func requestPermission() {
        switch authorizationStatus {
        case .notDetermined:
            manager.requestAlwaysAuthorization()
        case .authorizedWhenInUse:
            manager.requestAlwaysAuthorization()
        default:
            break
        }
    }

    func beginKeepAlive() {
        let settings = HermesNextLocalLiveActivitySettings.shared
        guard settings.isEnabled, settings.locationKeepAliveEnabled else { return }
        let status = manager.authorizationStatus
        authorizationStatus = status
        guard status == .authorizedAlways || status == .authorizedWhenInUse else { return }

        manager.allowsBackgroundLocationUpdates = true
        manager.showsBackgroundLocationIndicator = (status != .authorizedAlways)
        if !isKeepingAlive {
            manager.startUpdatingLocation()
            isKeepingAlive = true
        }
        safetyStopTask?.cancel()
        safetyStopTask = nil
        let limitMinutes = settings.keepAliveDuration.rawValue
        if limitMinutes > 0 {
            safetyStopTask = Task { [weak self] in
                try? await Task.sleep(for: .seconds(limitMinutes * 60))
                guard !Task.isCancelled else { return }
                self?.endKeepAlive()
            }
        }
    }

    func endKeepAlive() {
        safetyStopTask?.cancel()
        safetyStopTask = nil
        if isKeepingAlive {
            manager.stopUpdatingLocation()
            manager.allowsBackgroundLocationUpdates = false
            isKeepingAlive = false
        }
    }
}
#endif
