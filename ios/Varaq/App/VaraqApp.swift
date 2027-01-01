import SwiftUI

/// UIKit's styles are set once the app is up: set any earlier, they make it forget its own accent colour.
final class AppDelegate: NSObject, UIApplicationDelegate {
    func application(_ application: UIApplication, didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]? = nil) -> Bool {
        UIWindow.appearance().tintColor = UIColor(named: "AccentColor")
        Typeface.dress()
        Usage.start()
        return true
    }
}

@main
struct VaraqApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @State private var session: Session
    @State private var shelf: Shelf
    @State private var player: Player
    @State private var router = Router()
    @State private var tastes: Tastes
    @State private var reminder = Reminder()
    @Environment(\.scenePhase) private var phase

    init() {
        #if DEBUG
        // UI tests start from an empty app.
        if CommandLine.arguments.contains("-reset") {
            Keychain.token = nil
            UserDefaults.standard.removePersistentDomain(forName: Bundle.main.bundleIdentifier ?? "")
            try? FileManager.default.removeItem(at: .applicationSupportDirectory.appending(path: "Shelf"))
        }
        #endif
        let server = Server(site: Self.site)
        let session = Session(server: server), shelf = Shelf(server: server)
        let player = Player(shelf: shelf)
        session.onSignOut = {
            player.stop()
            shelf.clear()
        }
        _session = State(initialValue: session)
        _shelf = State(initialValue: shelf)
        _player = State(initialValue: player)
        _tastes = State(initialValue: Tastes())
    }

    static var site: URL {
        #if DEBUG
        // Set in Xcode's scheme, or by the UI tests, to use a local server.
        if let local = ProcessInfo.processInfo.environment["VARAQ_SERVER"].flatMap(URL.init(string:)) { return local }
        #endif
        let setting = Bundle.main.object(forInfoDictionaryKey: "VaraqServer") as? String ?? ""
        guard let site = URL(string: setting), site.host() != nil else {
            fatalError("Config/Server.xcconfig has no valid address")
        }
        return site
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(session)
                .environment(shelf)
                .environment(player)
                .environment(router)
                .environment(tastes)
                .environment(reminder)
                .font(.app(.body))
                .environment(\.locale, persian)
                .environment(\.layoutDirection, .rightToLeft)
                #if DEBUG
                .preferredColorScheme(CommandLine.arguments.contains("-dark") ? .dark : nil)
                #endif
                .task(id: phase) {
                    guard phase == .active else { return }
                    await shelf.sendReports()
                    await session.refresh()
                    await tastes.send(to: session)
                }
        }
    }
}
