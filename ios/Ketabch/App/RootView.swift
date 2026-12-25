import SwiftUI

struct RootView: View {
    @Environment(\.horizontalSizeClass) private var width
    @Environment(Router.self) private var router

    var body: some View {
        @Bindable var router = router
        Group {
            if width == .regular { SidebarLayout() } else { TabLayout() }
        }
        .sheet(item: $router.sheet, onDismiss: router.sheetClosed) { sheet in
            switch sheet {
            case .signIn: SignInView()
            case .player: PlayerView()
            case .interests: NavigationStack { InterestsView(isFirst: false) }
            }
        }
        .fullScreenCover(item: $router.reading) { ReaderView(request: $0) }
    }
}

/// iPhone, and an iPad window that is narrow.
private struct TabLayout: View {
    @Environment(Router.self) private var router

    var body: some View {
        let place = Binding<Place> {
            if case .category = router.place { return .search }
            return router.place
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
                ForEach(Place.main, id: \.self) { item in
                    Label(item.title, systemImage: item.symbol).tag(item)
                }
                if !categories.isEmpty {
                    Section("دسته‌ها") {
                        ForEach(categories) { item in
                            Label(item.name, systemImage: item.symbol).tag(Place.category(item))
                        }
                    }
                }
            }
            .navigationTitle("کتابچ")
            .navigationSplitViewColumnWidth(min: 220, ideal: 260)
            .task(id: categories.isEmpty) {
                guard categories.isEmpty, let home: Home = try? await session.server.get("home") else { return }
                categories = home.categories
            }
        } detail: {
            PlaceView(place: router.place).id(router.place)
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
                case .search: SearchView()
                case .library: LibraryView()
                case .account: AccountView()
                case .category(let category): BookListView(list: .category(category))
                }
            }
            .withMiniPlayer()
            .navigationDestination(for: Route.self) { route in
                Group {
                    switch route {
                    case .book(let book): BookView(book: book)
                    case .books(let list): BookListView(list: list)
                    case .collection(let item): CollectionView(item: item)
                    }
                }
                .withMiniPlayer()
            }
        }
    }
}
