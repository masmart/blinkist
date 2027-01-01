import SwiftUI

struct RootView: View {
    @Environment(\.horizontalSizeClass) private var width
    @Environment(Router.self) private var router
    @Environment(Session.self) private var session
    @Environment(Tastes.self) private var tastes
    /// Decided once, so that signing in half way does not end the welcome early.
    @State private var isWelcoming = !UserDefaults.standard.bool(forKey: "welcomed")
        && UserDefaults.standard.data(forKey: "user") == nil

    var body: some View {
        @Bindable var router = router
        Group {
            if isWelcoming {
                WelcomeView {
                    UserDefaults.standard.set(true, forKey: "welcomed")
                    withAnimation { isWelcoming = false }
                }
                .counted(as: "welcome")
            } else if width == .regular {
                SidebarLayout()
            } else {
                TabLayout()
            }
        }
        .task(id: session.isSignedIn) { await tastes.send(to: session) }
        .sheet(item: $router.sheet, onDismiss: router.sheetClosed) { sheet in
            switch sheet {
            case .signIn: SignInView().counted(as: "sign_in")
            case .signUp: SignInView(isNew: true).counted(as: "sign_up")
            case .journey: JourneySheet().counted(as: "trial")
            case .player: PlayerView().counted(as: "player")
            case .interests: NavigationStack { InterestsView(isFirst: false) { router.sheet = nil } }
            }
        }
        .fullScreenCover(item: $router.reading) { ReaderView(request: $0).counted(as: "reader") }
    }
}

/// iPhone, and an iPad window that is narrow.
private struct TabLayout: View {
    @Environment(Router.self) private var router

    var body: some View {
        let place = Binding<Place> {
            switch router.place {
            case .category: .search
            case .account: .home
            default: router.place
            }
        } set: { router.place = $0 }
        TabView(selection: place) {
            ForEach(Place.main, id: \.self) { place in
                PlaceView(place: place)
                    .tabItem { Label(place.title, systemImage: place.symbol) }
                    .tag(place)
            }
        }
    }
}

private struct SidebarLayout: View {
    @Environment(Router.self) private var router
    @Environment(Session.self) private var session
    @State private var categories: [Category] = []

    var body: some View {
        let place = Binding<Place?> { router.place } set: { if let new = $0 { router.place = new } }
        NavigationSplitView {
            List(selection: place) {
                ForEach(Place.main + [.account], id: \.self) { item in
                    Label(item.title, systemImage: item.symbol).tag(item)
                }
                if !categories.isEmpty {
                    Section(named: "دسته‌ها") {
                        ForEach(categories) { item in
                            Label(item.name, systemImage: item.symbol).tag(Place.category(item))
                        }
                    }
                }
            }
            .navigationTitle("ورق")
            .navigationSplitViewColumnWidth(min: 220, ideal: 260)
            .task(id: categories.isEmpty) {
                guard categories.isEmpty, let home: Home = try? await session.server.get("home") else { return }
                categories = home.categories
            }
        } detail: {
            // One stack for every place: replacing a stack that has pages open
            // makes the next one drop the first page it is given.
            PlaceView(place: router.place)
        }
    }
}

private struct PlaceView: View {
    let place: Place
    @Environment(Router.self) private var router

    var body: some View {
        NavigationStack(path: router.path(place)) {
            Group {
                switch place {
                case .home: HomeView()
                case .shorts: ShortsView()
                case .search: SearchView()
                case .library: LibraryView()
                case .account: AccountView()
                case .category(let category): BookListView(list: .category(category))
                }
            }
            .id(place)
            .counted(as: place.countedName)
            .withMiniPlayer()
            .navigationDestination(for: Route.self) { route in
                Group {
                    switch route {
                    case .book(let book): BookView(book: book)
                    case .books(let list): BookListView(list: list)
                    case .collection(let item): CollectionView(item: item)
                    case .account: AccountView()
                    case .library(let part): LibraryPartView(part: part)
                    case .shelf(let shelf): ShelfView(shelf: shelf)
                    case .highlights(let group): BookHighlightsView(group: group)
                    }
                }
                .counted(as: route.countedName)
                .withMiniPlayer()
            }
        }
    }
}
