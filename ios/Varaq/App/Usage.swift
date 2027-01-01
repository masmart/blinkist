private import FirebaseAnalytics
private import FirebaseCore
import SwiftUI

/// Counts which pages are opened, with Firebase Analytics. As on the site, a reader can turn it off.
/// Info.plist keeps it silent until this asks for it, and keeps advertising out of it.
@MainActor enum Usage {
    private static let key = "usage-statistics"
    private static var hasStarted = false

    static var isOn: Bool {
        get { UserDefaults.standard.object(forKey: key) as? Bool ?? true }
        set {
            UserDefaults.standard.set(newValue, forKey: key)
            if newValue {
                start()
            } else if hasStarted {
                Analytics.setAnalyticsCollectionEnabled(false)
                Analytics.resetAnalyticsData()
            }
        }
    }

    /// Without the file from the Firebase console the app works as before and counts nothing.
    static func start() {
        guard isOn, Bundle.main.url(forResource: "GoogleService-Info", withExtension: "plist") != nil else { return }
        if !hasStarted { FirebaseApp.configure() }
        hasStarted = true
        // Tests and local servers are not readers.
        Analytics.setAnalyticsCollectionEnabled(!isTest)
    }

    static func opened(_ page: String) {
        guard hasStarted, isOn else { return }
        Analytics.logEvent(AnalyticsEventScreenView, parameters: [AnalyticsParameterScreenName: page])
    }

    private static var isTest: Bool {
        #if DEBUG
        ProcessInfo.processInfo.environment["VARAQ_SERVER"] != nil || NSClassFromString("XCTestCase") != nil
        #else
        false
        #endif
    }
}

extension View {
    /// Counts this page each time it is opened. Only its kind is told, not the book.
    func counted(as page: String) -> some View { onAppear { Usage.opened(page) } }
}

extension Place {
    var countedName: String {
        switch self {
        case .home: "home"
        case .shorts: "shorts"
        case .search: "search"
        case .library: "library"
        case .account: "account"
        case .category: "category"
        }
    }
}

extension Route {
    var countedName: String {
        switch self {
        case .book: "book"
        case .books: "books"
        case .collection: "collection"
        case .account: "account"
        case .library: "library"
        case .shelf: "shelf"
        case .highlights: "highlights"
        }
    }
}
