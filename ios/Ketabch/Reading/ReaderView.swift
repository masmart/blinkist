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
    var ink: UIColor { self == .sepia ? UIColor(red: 0.24, green: 0.18, blue: 0.11, alpha: 1) : .label }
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
            .navigationTitle(request.book.title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Label("بستن", systemImage: "xmark") }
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
    @AppStorage("readerSize") private var size = 19
    @ScaledMetric(relativeTo: .body) private var scale = 1.0

    @State private var order: Int?
    @State private var highlights: [Highlight]?
    @State private var isFinished = false
    @State private var showsIdeas = false
    @State private var showsSidebar = true
    @State private var showsSettings = false
    @State private var showsPlayer = false
    @State private var problem: String?

    private static let sizes = 15...30

    private var index: Int { content.ideas.firstIndex { $0.order == order } ?? 0 }
    private var idea: Idea { content.ideas[index] }
    private var isLast: Bool { index == content.ideas.count - 1 }
    private var marks: [Highlight] { highlights ?? content.highlights }
    private var hasRoom: Bool { width == .regular }

    var body: some View {
        GeometryReader { place in
            // Beside the text only when a comfortable line still fits.
            let sidebar = hasRoom && place.size.width > 900
            HStack(spacing: 0) {
                if sidebar, showsSidebar {
                    IdeaList(ideas: content.ideas, current: idea.order, choose: go)
                        .frame(width: 290)
                        .background(Color.primary.opacity(0.04))
                }
                page
            }
            .toolbar {
                Button { showsSettings = true } label: { Label("اندازه و رنگ متن", systemImage: "textformat.size") }
                    .popover(isPresented: $showsSettings) { settings.presentationCompactAdaptation(.popover) }
                Button {
                    if sidebar { withAnimation { showsSidebar.toggle() } } else { showsIdeas = true }
                } label: { Label("فهرست ایده‌ها", systemImage: "list.bullet") }
                    .accessibilityIdentifier("ideas")
            }
        }
        .sheet(isPresented: $showsIdeas) {
            NavigationStack {
                IdeaList(ideas: content.ideas, current: idea.order) { go($0); showsIdeas = false }
                    .navigationTitle("فهرست").navigationBarTitleDisplayMode(.inline)
                    .toolbar { Button("بستن") { showsIdeas = false } }
            }
            .presentationDetents([.medium, .large])
        }
        .sheet(isPresented: $showsPlayer) { PlayerView(isInReader: true) }
        .alert($problem)
        .onAppear(perform: start)
        .onDisappear { session.changed() }
        .onChange(of: player.order) { old, new in
            // Follow the voice, unless the reader has gone elsewhere.
            if player.book?.slug == content.book.slug, order == old { order = new }
        }
    }

    private var page: some View {
        VStack(spacing: 0) {
            ProgressView(value: Double(isFinished ? content.ideas.count : index), total: Double(content.ideas.count))
                .tint(.leaf)
                .accessibilityLabel("پیشرفت")
            if isFinished {
                finish
            } else {
                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                        Text(partName(idea.order)).font(.subheadline.weight(.semibold)).foregroundStyle(.secondary)
                        Text(idea.title).font(.system(size: CGFloat(size) * scale * 1.45, weight: .bold)).accessibilityAddTraits(.isHeader)
                        TextPage(
                            text: BookText(html: idea.html), size: CGFloat(size) * scale, color: theme.ink, mark: theme.mark,
                            highlights: marks.filter { $0.ideaId == idea.id }, add: add, remove: remove
                        )
                    }
                    .foregroundStyle(Color(theme.ink))
                    .padding(.horizontal, 22)
                    .padding(.vertical, 28)
                    .frame(maxWidth: 720)
                    .frame(maxWidth: .infinity)
                }
                .id(idea.id)
                .simultaneousGesture(DragGesture(minimumDistance: 50).onEnded { move in
                    let across = move.translation.width
                    guard abs(across) > 90, abs(across) > abs(move.translation.height) * 2.5 else { return }
                    // Persian books turn the other way: forward is to the right.
                    across > 0 ? forward() : back()
                })
                controls
            }
        }
        .frame(maxWidth: .infinity)
    }

    private var controls: some View {
        HStack {
            Button(action: back) { Label("قبلی", systemImage: "chevron.backward").frame(minWidth: 44, minHeight: 44) }
                .labelStyle(.iconOnly)
                .disabled(index == 0)
                .keyboardShortcut(.rightArrow, modifiers: [])
            Spacer()
            if idea.hasAudio { listen }
            Text("\((index + 1).fa) از \(content.ideas.count.fa)").font(.subheadline).foregroundStyle(.secondary).monospacedDigit()
            Spacer()
            Button(action: forward) {
                Label(isLast ? "پایان" : "بعدی", systemImage: isLast ? "checkmark" : "chevron.forward").frame(minWidth: 44, minHeight: 44)
            }
            .labelStyle(.iconOnly)
            .keyboardShortcut(.leftArrow, modifiers: [])
            .accessibilityIdentifier("next")
        }
        .font(.title3)
        .padding(.horizontal, 14)
        .padding(.vertical, 6)
        .frame(maxWidth: 760)
        .frame(maxWidth: .infinity)
        .background(.bar)
    }

    private var listen: some View {
        let isHere = player.isOn(content.book.slug, idea.order)
        let isPlaying = isHere && player.isPlaying
        return HStack(spacing: 4) {
            Button {
                isHere ? player.toggle() : player.play(content, order: idea.order, from: heard(idea.order))
            } label: {
                Label(isPlaying ? "مکث" : "گوش بده", systemImage: isPlaying ? "pause.circle.fill" : "play.circle.fill")
                    .font(.system(size: 38)).labelStyle(.iconOnly).foregroundStyle(Color.accentColor).frame(minWidth: 44, minHeight: 44)
            }
            .keyboardShortcut(.space, modifiers: [])
            .accessibilityIdentifier("listen")
            if isHere {
                Button { showsPlayer = true } label: {
                    Label("پلیر", systemImage: "slider.horizontal.3").labelStyle(.iconOnly).frame(minWidth: 44, minHeight: 44)
                }
                .accessibilityIdentifier("open-player")
            }
        }
        .padding(.trailing, 8)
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
        }
        .padding(20)
        .frame(minWidth: 300)
    }

    private var finish: some View {
        ScrollView {
            VStack(spacing: 20) {
                Image(systemName: "checkmark.seal.fill").font(.system(size: 64)).foregroundStyle(Color.leaf)
                Text("این کتاب را تمام کردید").font(.title.bold())
                Text(content.book.title).foregroundStyle(.secondary)
                if session.isSignedIn {
                    Text("چه امتیازی می‌دهید؟").padding(.top)
                    Stars(slug: content.book.slug, score: nil)
                }
                VStack(spacing: 12) {
                    Button("بستن کتاب") { dismiss() }.buttonStyle(MainButtonStyle())
                    Button("خواندن از اول") { if let first = content.ideas.first { go(first.order) } }.buttonStyle(SecondButtonStyle())
                }
                .frame(maxWidth: 320)
                .padding(.top)
            }
            .padding(32)
            .frame(maxWidth: .infinity)
        }
    }

    // Turning pages -----------------------------------------------------------

    private func start() {
        guard order == nil else { return }
        let orders = content.ideas.map(\.order)
        var wanted = request.order
        if wanted == nil, player.isPlaying, player.book?.slug == content.book.slug { wanted = player.order }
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
        order = first
        report()
    }

    /// Where listening stopped in this idea.
    private func heard(_ order: Int) -> Double {
        guard let progress = content.progress, !progress.finished, progress.order == order else { return 0 }
        return Double(progress.second)
    }

    private func go(_ order: Int) {
        isFinished = false
        self.order = order
        // While listening, the voice goes along to the new page.
        if player.isPlaying, player.book?.slug == content.book.slug, player.order != order, idea.hasAudio { player.go(order) }
        report()
    }

    private func forward() {
        guard isLast else { return go(content.ideas[index + 1].order) }
        if player.book?.slug == content.book.slug { player.pause() }
        shelf.report(content.book.slug, order: idea.order, second: 0, finished: true)
        withAnimation { isFinished = true }
    }

    private func back() {
        if index > 0 { go(content.ideas[index - 1].order) }
    }

    private func report() {
        let here = player.isOn(content.book.slug, idea.order)
        shelf.report(content.book.slug, order: idea.order, second: here ? player.time : heard(idea.order))
    }

    // Highlights --------------------------------------------------------------

    private func add(_ text: String) {
        guard session.isSignedIn else { problem = "برای نگه داشتن هایلایت‌ها وارد حساب خود شوید."; return }
        let idea = idea
        change {
            let made: Highlight = try await session.server.send("POST", "books/\(content.book.slug)/highlights", ["idea_id": idea.id, "text": text])
            if !marks.contains(where: { $0.id == made.id }) { highlights = marks + [made] }
        }
    }

    private func remove(_ item: Highlight) {
        change {
            try await session.server.perform("DELETE", "highlights/\(item.id)")
            highlights = marks.filter { $0.id != item.id }
        }
    }

    private func change(_ action: @escaping () async throws -> Void) {
        Task {
            do {
                try await action()
                shelf.update(content.book.slug, highlights: marks)
            } catch { problem = error.localizedDescription }
        }
    }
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
                            Text(partName(idea.order)).font(.caption).foregroundStyle(.secondary)
                            Text(idea.title).fontWeight(idea.order == current ? .bold : .regular)
                        }
                        Spacer()
                        if idea.hasAudio { Image(systemName: "headphones").font(.caption).foregroundStyle(.secondary) }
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
