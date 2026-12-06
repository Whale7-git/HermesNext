import Foundation
import Observation
#if os(iOS)
import ActivityKit
import CoreLocation
#endif

/// Persists opt-in settings for local Live Activity fallback and on-demand low-accuracy location keep-alive.
@MainActor
@Observable
final class HermesNextLocalLiveActivitySettings {
    static let shared = HermesNextLocalLiveActivitySettings()
    private static let enabledKey = "hermesnext.localLiveActivityEnabled"
    private static let keepAliveKey = "hermesnext.locationKeepAliveEnabled"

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

    private init() {
        self.isEnabled = UserDefaults.standard.bool(forKey: Self.enabledKey)
        if UserDefaults.standard.object(forKey: Self.keepAliveKey) == nil {
            self.locationKeepAliveEnabled = true
        } else {
            self.locationKeepAliveEnabled = UserDefaults.standard.bool(forKey: Self.keepAliveKey)
        }
    }
}

#if os(iOS)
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
/// stopped immediately when the turn finishes, when returning to foreground, or after a safety timeout.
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

    func beginKeepAlive(maxMinutes: Int = 15) {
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
        safetyStopTask = Task { [weak self] in
            try? await Task.sleep(for: .seconds(maxMinutes * 60))
            guard !Task.isCancelled else { return }
            self?.endKeepAlive()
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
