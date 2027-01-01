import SwiftUI

enum ReaderTheme: String, CaseIterable {
    case system, light, sepia, dark

    var title: String {
        switch self {
        case .system: "خودکار"
        case .light: "روشن"
        case .sepia: "کاغذی"
        case .dark: "تیره"
        }
    }

    var scheme: ColorScheme? {
        switch self {
        case .system: nil
        case .light, .sepia: .light
        case .dark: .dark
        }
    }

    var paper: Color { self == .sepia ? Color(red: 0.97, green: 0.94, blue: 0.87) : .page }
    var ink: UIColor { self == .sepia ? Self.brown : Self.navy }
    private static let brown = UIColor(red: 0.24, green: 0.18, blue: 0.11, alpha: 1)
    private static let navy = UIColor(Color.ink)
    var mark: UIColor { UIColor(red: 0x6D / 255, green: 0xDC / 255, blue: 0x89 / 255, alpha: 0.4) }
}

struct ReaderView: View {
    let request: ReadingRequest
    @Environment(Shelf.self) private var shelf
    @Environment(\.dismiss) private var dismiss
    @AppStorage("readerTheme") private var theme = ReaderTheme.system

    var body: some View {
        NavigationStack {
            Loading {
                try await shelf.content(request.book.slug)
            } content: { content in
                ReaderPages(content: content, request: request)
            }
            .background(theme.paper.ignoresSafeArea())
            .navigationTitle("")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Label("بستن", systemImage: "chevron.down") }
                        .keyboardShortcut(.cancelAction)
                        .accessibilityIdentifier("close-reader")
                }
            }
        }
        .preferredColorScheme(theme.scheme)
    }
}

private struct ReaderPages: View {
    let content: BookContent
    let request: ReadingRequest

    @Environment(Session.self) private var session
    @Environment(Shelf.self) private var shelf
    @Environment(Player.self) private var player
    @Environment(\.dismiss) private var dismiss
    @Environment(\.horizontalSizeClass) private var width
    @AppStorage("readerTheme") private var theme = ReaderTheme.system
    @AppStorage("readerSize") private var size = ReaderPages.usualSize
    @ScaledMetric(relativeTo: .body) private var scale = 1.0

    /// The idea in front of the reader.
    @State private var order: Int?
    @State private var place = ReadingPlace()
    @State private var texts: [Int: BookText] = [:]
    @State private var highlights: [Highlight]?
    @State private var isFinished = false
    @State private var showsIdeas = false
    @State private var showsSidebar = true
    @State private var showsSettings = false
    @State private var showsRating = false
    @State private var showsShelves = false
    @State private var showsPlayer = false
    @State private var problem: String?

    private static let usualSize = 19
    private static let sizes = 15...30
    private static let end = "end"
    /// Not the bare number: that could be the database id of another idea.
    private static func anchor(_ order: Int) -> String { "idea-\(order)" }

    private var index: Int { content.ideas.firstIndex { $0.order == order } ?? 0 }
    private var idea: Idea { content.ideas[index] }
    private var marks: [Highlight] { highlights ?? content.highlights }
    private var hasSound: Bool { content.ideas.contains(where: \.hasAudio) }
    private var isHeard: Bool { player.book?.slug == content.book.slug }

    var body: some View {
        GeometryReader { screen in
            // Beside the text only when a comfortable line still fits.
            let sidebar = width == .regular && screen.size.width > 900
            ScrollViewReader { pages in
                HStack(spacing: 0) {
                    if sidebar, showsSidebar {
                        IdeaList(ideas: content.ideas, current: idea.order) { go($0, pages) }
                            .frame(width: 290)
                            .background(Color.primary.opacity(0.04))
                    }
                    text(pages)
                }
                .toolbar { tools(sidebar: sidebar) }
                .sheet(isPresented: $showsIdeas) {
                    NavigationStack {
                        IdeaList(ideas: content.ideas, current: idea.order) { go($0, pages); showsIdeas = false }
                            .navigationTitle("فهرست").navigationBarTitleDisplayMode(.inline)
                            .toolbar { Button("بستن") { showsIdeas = false } }
                    }
                    .presentationDetents([.medium, .large])
                }
                .onChange(of: player.order) { old, new in
                    // Follow the voice, unless the reader has gone elsewhere.
                    if isHeard, order == old { scroll(to: new, pages) }
                }
                .task { await start(pages) }
            }
        }
        .sheet(isPresented: $showsPlayer) { PlayerView(isInReader: true) }
        .sheet(isPresented: $showsShelves) { ShelfPicker(book: content.book) }
        .alert($problem)
        .onDisappear { session.changed() }
    }

    // The page ----------------------------------------------------------------

    private func text(_ pages: ScrollViewProxy) -> some View {
        GeometryReader { screen in
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    heading
                    ForEach(content.ideas) { idea in
                        section(idea)
                            .background {
                                GeometryReader { part in
                                    Color.clear.preference(key: IdeaFrames.self, value: [idea.order: part.frame(in: .named("reader"))])
                                }
                            }
                            .id(Self.anchor(idea.order))
                    }
                    ending(pages).id(Self.end)
                }
                .foregroundStyle(Color(theme.ink))
                .padding(.horizontal, 22)
                .frame(maxWidth: 720)
                .frame(maxWidth: .infinity)
            }
            .coordinateSpace(.named("reader"))
            .onPreferenceChange(IdeaFrames.self) { frames in
                MainActor.assumeIsolated { moved(frames, screen: screen.size, pages) }
            }
        }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            if hasSound {
                PlayerPanel(content: content, start: beginning, next: { forward(pages) }, open: { showsPlayer = true })
            }
        }
        .background { keys(pages) }
    }

    private var heading: some View {
        VStack(spacing: 22) {
            HStack(spacing: 16) {
                VStack(alignment: .leading, spacing: 6) {
                    Text(content.book.author).font(.app(.subheadline))
                    Text(content.book.title).font(.app(.title3, bold: true)).accessibilityAddTraits(.isHeader)
                    Text(verbatim: "\(content.book.minutes.fa) دقیقه • \(content.book.ideas.fa) ایده").font(.app(.subheadline)).opacity(0.75)
                }
                Spacer(minLength: 0)
                ArchedCover(book: content.book).frame(width: 104)
            }
            Divider()
        }
        .padding(.top, 8)
    }

    private func section(_ idea: Idea) -> some View {
        VStack(alignment: .leading, spacing: 18) {
            Text(partName(idea.order)).font(.app(.subheadline)).opacity(0.65)
            Text(idea.title).font(.app(size: CGFloat(size) * scale * 1.5, bold: true)).accessibilityAddTraits(.isHeader)
            TextPage(
                text: texts[idea.id] ?? BookText(html: idea.html), size: CGFloat(size) * scale, color: theme.ink, mark: theme.mark,
                highlights: marks.filter { $0.ideaId == idea.id }, add: { add($0, to: idea) }, remove: remove
            )
        }
        .padding(.top, 36)
        .padding(.bottom, 12)
    }

    @ViewBuilder private func ending(_ pages: ScrollViewProxy) -> some View {
        VStack(spacing: 18) {
            if isFinished {
                Image(systemName: "checkmark.seal.fill").font(.system(size: 56)).foregroundStyle(Color.leaf)
                Text("این کتاب را تمام کردید").font(.app(.title2, bold: true))
                if session.isSignedIn {
                    Text("چه امتیازی می‌دهید؟")
                    Stars(slug: content.book.slug, score: nil)
                }
                Button("بستن کتاب") { dismiss() }.buttonStyle(MainButtonStyle())
                Button("خواندن از اول") { if let first = content.ideas.first { isFinished = false; go(first.order, pages) } }.buttonStyle(SecondButtonStyle())
            } else {
                Button("کتاب را تمام کردم", action: finish).buttonStyle(MainButtonStyle()).accessibilityIdentifier("finish")
            }
        }
        .frame(maxWidth: 340)
        .frame(maxWidth: .infinity)
        .padding(.vertical, 44)
    }

    /// For a keyboard. Persian books turn the other way: left goes forward.
    private func keys(_ pages: ScrollViewProxy) -> some View {
        Group {
            Button("بعدی") { forward(pages) }.keyboardShortcut(.leftArrow, modifiers: [])
            Button("قبلی") { if index > 0 { go(content.ideas[index - 1].order, pages) } }.keyboardShortcut(.rightArrow, modifiers: [])
        }
        .opacity(0)
        .accessibilityHidden(true)
    }

    @ToolbarContentBuilder private func tools(sidebar: Bool) -> some ToolbarContent {
        ToolbarItemGroup(placement: .primaryAction) {
            if session.isSignedIn {
                Button { showsRating = true } label: { Label("امتیاز دادن", systemImage: "star") }
                    .popover(isPresented: $showsRating) {
                        VStack(spacing: 10) {
                            Text("چه امتیازی می‌دهید؟").font(.app(.headline))
                            Stars(slug: content.book.slug, score: nil)
                        }
                        .padding(20)
                        .presentationCompactAdaptation(.popover)
                    }
            }
            Button {
                if sidebar { withAnimation { showsSidebar.toggle() } } else { showsIdeas = true }
            } label: { Label("فهرست ایده‌ها", systemImage: "list.bullet") }
                .accessibilityIdentifier("ideas")
            Button { showsSettings = true } label: { Label("اندازه و رنگ متن", systemImage: "textformat.size") }
                .popover(isPresented: $showsSettings) { settings.presentationCompactAdaptation(.popover) }
                .accessibilityIdentifier("text-settings")
            Menu {
                if session.isSignedIn {
                    let isSaved = session.saved.contains(content.book.slug)
                    Button(isSaved ? "برداشتن از کتابخانه" : "ذخیره در کتابخانه", systemImage: isSaved ? "bookmark.fill" : "bookmark") {
                        change { try await session.save(content.book, !isSaved) }
                    }
                    Button("گذاشتن در قفسه", systemImage: "books.vertical") { showsShelves = true }
                    if shelf.copies[content.book.slug] == nil, shelf.downloads[content.book.slug] == nil {
                        Button("دانلود برای مطالعهٔ آفلاین", systemImage: "arrow.down.circle") {
                            change { try await shelf.download(content.book.slug) }
                        }
                    }
                }
                ShareLink(item: session.server.page(of: content.book), subject: Text(content.book.title)) {
                    Label("هم‌رسانی", systemImage: "square.and.arrow.up")
                }
            } label: { Label("بیشتر", systemImage: "ellipsis") }
                .accessibilityIdentifier("more")
        }
    }

    private var settings: some View {
        VStack(spacing: 18) {
            HStack(spacing: 24) {
                Button { size -= 1 } label: { Image(systemName: "textformat.size.smaller").frame(width: 60, height: 44) }
                    .disabled(size <= Self.sizes.lowerBound).accessibilityLabel("کوچک‌تر")
                Text(size.fa).monospacedDigit()
                Button { size += 1 } label: { Image(systemName: "textformat.size.larger").frame(width: 60, height: 44) }
                    .disabled(size >= Self.sizes.upperBound).accessibilityLabel("بزرگ‌تر")
            }
            .buttonStyle(.bordered)
            Picker("رنگ", selection: $theme) {
                ForEach(ReaderTheme.allCases, id: \.self) { Text($0.title).tag($0) }
            }
            .pickerStyle(.segmented)
            Button("برگشت به حالت اول") { size = Self.usualSize; theme = .system }
                .font(.app(.subheadline))
                .disabled(size == Self.usualSize && theme == .system)
        }
        .padding(20)
        .frame(minWidth: 300)
    }

    // Moving through the page -------------------------------------------------

    private func start(_ pages: ScrollViewProxy) async {
        guard order == nil else { return }
        for idea in content.ideas { texts[idea.id] = BookText(html: idea.html) }
        let orders = content.ideas.map(\.order)
        var wanted = request.order
        if wanted == nil, player.isPlaying, isHeard { wanted = player.order }
        if wanted == nil, let progress = content.progress, !progress.finished { wanted = progress.order }
        var first = wanted.flatMap { orders.contains($0) ? $0 : nil } ?? orders[0]
        if request.listen {
            // The introduction may have no recording.
            let parts = content.ideas.filter(\.hasAudio).map(\.order)
            first = parts.first { $0 >= first } ?? parts.first ?? first
            if player.isOn(content.book.slug, first) {
                player.resume()
            } else if parts.contains(first) {
                player.play(content, order: first, from: heard(first))
            }
        }
        place.quiet(for: 1)
        order = first
        report()
        if first != orders[0] {
            // The page must be laid out before it can scroll that far.
            try? await Task.sleep(for: .milliseconds(80))
            pages.scrollTo(Self.anchor(first), anchor: .top)
        }
    }

    /// Where listening stopped in this idea.
    private func heard(_ order: Int) -> Double {
        guard let progress = content.progress, !progress.finished, progress.order == order else { return 0 }
        return Double(progress.second)
    }

    /// Where the voice begins when it is asked for on this page.
    private var beginning: (order: Int, second: Double) {
        let parts = content.ideas.filter(\.hasAudio).map(\.order)
        let first = parts.first { $0 >= idea.order } ?? parts.last ?? 0
        return (first, heard(first))
    }

    private func scroll(to order: Int, _ pages: ScrollViewProxy) {
        self.order = order
        place.quiet(for: 0.9)
        withAnimation { pages.scrollTo(Self.anchor(order), anchor: .top) }
    }

    private func go(_ order: Int, _ pages: ScrollViewProxy) {
        scroll(to: order, pages)
        // The voice of this book goes along to the new idea.
        if isHeard, player.order != order { player.go(order, playing: player.isPlaying) }
        report()
    }

    private func forward(_ pages: ScrollViewProxy) {
        // The page can be at another idea than the voice.
        let now = isHeard && player.isPlaying ? player.order : idea.order
        if let next = content.ideas.first(where: { $0.order > now }) {
            go(next.order, pages)
        } else {
            withAnimation { pages.scrollTo(Self.end, anchor: .bottom) }
        }
    }

    /// Called while the page scrolls and whenever its texts change shape.
    private func moved(_ frames: [Int: CGRect], screen: CGSize, _ pages: ScrollViewProxy) {
        let shape = "\(screen.width) \(CGFloat(size) * scale)"
        if place.shape != shape {
            // A turned device or another letter size moves every line, so
            // return to the same part of the same idea.
            let isFirst = place.shape == nil
            place.shape = shape
            guard !isFirst, let order else { return }
            place.quiet(for: 0.6)
            Task {
                try? await Task.sleep(for: .milliseconds(120))
                guard let height = place.frames[order]?.height, height > screen.height else { return pages.scrollTo(Self.anchor(order), anchor: .top) }
                pages.scrollTo(Self.anchor(order), anchor: UnitPoint(x: 0.5, y: place.part * height / (height - screen.height)))
            }
        }
        place.frames = frames
        guard !place.isQuiet else { return }
        let line = screen.height * 0.4
        let above = frames.filter { $0.value.minY <= line }.keys.max() ?? content.ideas[0].order
        if let frame = frames[above], frame.height > 0 { place.part = min(max(0, -frame.minY / frame.height), 1) }
        guard above != order else { return }
        order = above
        report()
    }

    private func report() {
        // While this book plays, the player says where the reader is.
        if isFinished || (isHeard && player.isPlaying) { return }
        let here = player.isOn(content.book.slug, idea.order)
        shelf.report(content.book.slug, order: idea.order, second: here ? player.time : heard(idea.order))
    }

    private func finish() {
        if isHeard { player.pause() }
        shelf.report(content.book.slug, order: content.ideas.last?.order ?? 0, second: 0, finished: true)
        withAnimation { isFinished = true }
    }

    // Highlights --------------------------------------------------------------

    private func add(_ text: String, to idea: Idea) {
        guard session.isSignedIn else { problem = "برای نگه داشتن هایلایت‌ها وارد حساب خود شوید."; return }
        change {
            let made: Highlight = try await session.server.send("POST", "books/\(content.book.slug)/highlights", ["idea_id": idea.id, "text": text])
            if !marks.contains(where: { $0.id == made.id }) { highlights = marks + [made] }
            shelf.update(content.book.slug, highlights: marks)
        }
    }

    private func remove(_ item: Highlight) {
        change {
            try await session.server.perform("DELETE", "highlights/\(item.id)")
            highlights = marks.filter { $0.id != item.id }
            shelf.update(content.book.slug, highlights: marks)
        }
    }

    private func change(_ action: @escaping () async throws -> Void) {
        Task {
            do { try await action() } catch is CancellationError {} catch { problem = error.localizedDescription }
        }
    }
}

/// What the page remembers between two moves of a finger, without drawing itself again.
@MainActor
private final class ReadingPlace {
    var frames: [Int: CGRect] = [:]
    /// The width and letter size the frames were measured with.
    var shape: String?
    /// How much of the current idea is above the screen.
    var part = 0.0
    private var quietUntil = Date.distantPast

    var isQuiet: Bool { quietUntil > .now }

    /// The page scrolls by itself for a while.
    func quiet(for seconds: Double) { quietUntil = .now + seconds }
}

private struct IdeaFrames: PreferenceKey {
    static let defaultValue: [Int: CGRect] = [:]
    static func reduce(value: inout [Int: CGRect], nextValue: () -> [Int: CGRect]) { value.merge(nextValue()) { $1 } }
}

struct IdeaList: View {
    let ideas: [Idea]
    let current: Int
    let choose: (Int) -> Void

    var body: some View {
        ScrollViewReader { list in
            List(ideas) { idea in
                Button { choose(idea.order) } label: {
                    HStack(spacing: 12) {
                        VStack(alignment: .leading, spacing: 3) {
                            Text(partName(idea.order)).font(.app(.caption)).foregroundStyle(.secondary)
                            Text(idea.title).fontWeight(idea.order == current ? .bold : .regular)
                        }
                        Spacer()
                        if idea.hasAudio { Image(systemName: "headphones").font(.app(.caption)).foregroundStyle(.secondary) }
                    }
                    .contentShape(.rect)
                }
                .buttonStyle(.plain)
                .listRowBackground(idea.order == current ? Color.accentColor.opacity(0.14) : Color.clear)
                .accessibilityAddTraits(idea.order == current ? .isSelected : [])
            }
            .listStyle(.plain)
            .scrollContentBackground(.hidden)
            .onAppear { if let idea = ideas.first(where: { $0.order == current }) { list.scrollTo(idea.id, anchor: .center) } }
        }
    }
}
