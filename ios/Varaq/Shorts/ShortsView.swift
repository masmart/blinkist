import SwiftUI

/// A book in a few screens. Up and down go to another book, the edges move
/// inside this one.
struct ShortsView: View {
    @Environment(Session.self) private var session
    @Environment(\.horizontalSizeClass) private var width
    @State private var log = ShortsLog()
    /// Kept, so that coming back does not change the order.
    @State private var shorts: Shorts?
    @State private var owner: String?

    /// Who is reading and what is open to them.
    private var reader: String { "\(session.user?.email ?? "") \(session.user?.canReadAll ?? false)" }

    var body: some View {
        Loading(id: reader) {
            if let shorts, owner == reader { return shorts }
            var fresh = try await load()
            fresh.items = log.sorted(fresh.items)
            (shorts, owner) = (fresh, reader)
            return fresh
        } content: { shorts in
            if shorts.items.isEmpty {
                NothingHere("هنوز چیزی اینجا نیست", systemImage: "bolt")
            } else {
                ShortsFeed(shorts: shorts, log: log).id(shorts.items.map(\.id))
            }
        }
        .background(Color.page)
        .navigationTitle("کوتاه")
        .navigationBarTitleDisplayMode(.inline)
        // An iPad needs the bar for the button that shows the sidebar.
        .toolbar(width == .regular ? .automatic : .hidden, for: .navigationBar)
        .toolbarBackground(.hidden, for: .navigationBar)
    }

    private func load() async throws -> Shorts {
        do {
            return try await session.server.get("shorts")
        } catch let error as ServerError where error.code == "not_found" {
            // An older server: the sentence of each book is all there is.
            let home: Home = try await session.server.get("home")
            var known: Set<String> = []
            let books = (home.recommended + home.popular + home.latest).filter { !$0.tagline.isEmpty && known.insert($0.slug).inserted }
            return Shorts(free: 0, items: books.shuffled().map {
                Short(
                    book: $0, kind: .popular, headline: $0.tagline, about: "", speech: nil, question: nil,
                    takeaways: .init(title: $0.tagline, points: []), categories: []
                )
            })
        }
    }
}

private struct ShortsFeed: View {
    let shorts: Shorts
    let log: ShortsLog
    @Environment(Router.self) private var router
    @Environment(Player.self) private var main
    @Environment(\.scenePhase) private var phase
    @State private var player: ShortsPlayer
    @State private var current: String?
    /// Decided once: a page that goes away would move the ones below it.
    @State private var showsGuide: Bool

    private static let guide = "guide"

    init(shorts: Shorts, log: ShortsLog) {
        (self.shorts, self.log) = (shorts, log)
        #if DEBUG
        let isStill = CommandLine.arguments.contains("-still")
        #else
        let isStill = false
        #endif
        _player = State(initialValue: ShortsPlayer(log: log, isStill: isStill))
        _showsGuide = State(initialValue: !log.knowsGuide)
        _current = State(initialValue: log.knowsGuide ? shorts.items.first?.id : Self.guide)
    }

    private var isInFront: Bool {
        phase == .active && router.place == .shorts && (router.paths[.shorts] ?? []).isEmpty && router.sheet == nil && router.reading == nil
    }

    var body: some View {
        GeometryReader { place in
            let insets = place.safeAreaInsets
            let height = place.size.height + insets.top + insets.bottom
            ScrollView {
                LazyVStack(spacing: 0) {
                    if showsGuide {
                        ShortsGuide(insets: insets, next: ShortStyle.at(0).tint).frame(height: height).id(Self.guide)
                    }
                    ForEach(shorts.items) { short in
                        page(short, insets).frame(height: height)
                    }
                }
                .scrollTargetLayout()
            }
            .scrollTargetBehavior(.paging)
            .scrollPosition(id: $current)
            .scrollIndicators(.hidden)
            .plainScrollEdges()
            .ignoresSafeArea()
        }
        .environment(player)
        .onAppear {
            log.startDay()
            player.onVoice = { [main] in main.pause() }
            player.isActive = isInFront
            show(current)
        }
        .onDisappear { player.stop() }
        .onChange(of: current) { _, id in show(id) }
        .onChange(of: isInFront) { _, isInFront in player.isActive = isInFront }
        .onChange(of: main.isPlaying) { _, isPlaying in if isPlaying { player.isPaused = true } }
        .task(id: isInFront) {
            let clock = ContinuousClock()
            var last = clock.now
            while isInFront, !Task.isCancelled {
                try? await Task.sleep(for: .milliseconds(100))
                let now = clock.now
                player.tick((now - last) / .seconds(1))
                last = now
            }
        }
    }

    @ViewBuilder
    private func page(_ short: Short, _ insets: EdgeInsets) -> some View {
        let index = shorts.items.firstIndex(of: short) ?? 0
        let style = ShortStyle.at(index)
        if log.isLocked(short.id, free: shorts.free) {
            ShortLock(free: shorts.free, style: style, insets: insets)
        } else {
            let below = index + 1 < shorts.items.count ? shorts.items[index + 1].id : nil
            ShortPage(
                short: short, free: shorts.free, log: log, style: style,
                next: below == nil ? nil : ShortStyle.at(index + 1).tint, insets: insets
            ) {
                if let below { withAnimation { current = below } }
            }
        }
    }

    private func show(_ id: String?) {
        guard let id else { return }
        let short = shorts.items.first { $0.id == id }
        if short != nil { log.knowsGuide = true }
        player.open(short.flatMap { log.isLocked($0.id, free: shorts.free) ? nil : $0 })
    }
}

/// How to move around, shown until the first short is reached.
private struct ShortsGuide: View {
    let insets: EdgeInsets
    let next: Color

    var body: some View {
        ShortSheet(tint: .page, next: next, insets: insets) {
            VStack(spacing: 0) {
                VStack(spacing: 10) {
                    Text("راهنمای کوتاه‌ها").font(.app(.title2, bold: true)).accessibilityAddTraits(.isHeader)
                    Text("با این حرکت‌ها پخش را در دست بگیرید").multilineTextAlignment(.center)
                }
                .padding(.top, 28)
                VStack(alignment: .leading, spacing: 34) {
                    row("speaker.wave.2", "صدا", "با دکمه‌های صدای دستگاه")
                    row("hand.point.left", "جلو رفتن در یک کوتاه", "لبهٔ چپ صفحه را لمس کنید")
                    row("hand.point.right", "برگشتن", "لبهٔ راست صفحه را لمس کنید")
                    row("arrow.up.arrow.down", "کوتاه بعدی یا قبلی", "صفحه را بالا یا پایین بکشید")
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.top, 40)
                Spacer(minLength: 16)
                VStack(spacing: 14) {
                    HStack(spacing: 6) {
                        Image(systemName: "hand.point.up.left")
                        Image(systemName: "arrow.up")
                    }
                    .font(.app(.title)).accessibilityHidden(true)
                    Text("برای دیدن اولین کوتاه، صفحه را بالا بکشید").font(.app(.headline)).multilineTextAlignment(.center)
                }
                .padding(.bottom, 24)
            }
            .minimumScaleFactor(0.6)
            .foregroundStyle(Color.ink)
            .padding(.horizontal, 28)
            .frame(maxWidth: 520)
        }
        .accessibilityIdentifier("shorts-guide")
    }

    private func row(_ symbol: String, _ title: String, _ detail: String) -> some View {
        HStack(spacing: 18) {
            Image(systemName: symbol).font(.app(.title)).frame(width: 46).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 4) {
                Text(title).font(.app(.headline))
                Text(detail)
            }
        }
        .accessibilityElement(children: .combine)
    }
}

/// In place of a short when today's free ones are used up.
private struct ShortLock: View {
    let free: Int
    let style: ShortStyle
    let insets: EdgeInsets
    @Environment(Router.self) private var router

    var body: some View {
        ShortSheet(tint: style.tint, next: nil, insets: insets, figure: style) {
            VStack(spacing: 16) {
                Image(systemName: "lock").font(.app(.title2)).padding(14).overlay { Circle().stroke(lineWidth: 1) }.accessibilityHidden(true)
                Text("کوتاه‌های رایگان امروز را دیدید").font(.app(.title, bold: true)).multilineTextAlignment(.center)
                Text("فردا \(free.fa) کوتاه دیگر باز می‌شود.").multilineTextAlignment(.center)
                Button("دسترسی نامحدود") { router.sheet = .journey }
                    .buttonStyle(MainButtonStyle()).frame(maxWidth: 280)
                    .accessibilityIdentifier("shorts-unlock")
            }
            .foregroundStyle(Color.ink)
            .padding(.horizontal, 48)
            .frame(maxWidth: 520, maxHeight: .infinity)
        }
    }
}
