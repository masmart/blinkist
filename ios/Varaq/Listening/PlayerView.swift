import AVKit
import SwiftUI

extension View {
    /// Keeps the player in reach at the foot of a screen.
    func withMiniPlayer() -> some View { modifier(MiniPlayer()) }
}

private struct MiniPlayer: ViewModifier {
    @Environment(Player.self) private var player
    @Environment(Router.self) private var router

    func body(content: Content) -> some View {
        content.safeAreaInset(edge: .bottom, spacing: 0) {
            if let book = player.book {
                HStack(spacing: 12) {
                    Button { router.sheet = .player } label: {
                        HStack(spacing: 12) {
                            Cover(book).frame(width: 44)
                            VStack(alignment: .leading, spacing: 2) {
                                Text(player.idea?.title ?? book.title).font(.app(.subheadline, bold: true)).lineLimit(1)
                                Text(book.title).font(.app(.caption)).foregroundStyle(.secondary).lineLimit(1)
                            }
                            Spacer(minLength: 0)
                        }
                        .contentShape(.rect)
                    }
                    .accessibilityLabel("پلیر، \(player.idea?.title ?? book.title)")
                    .accessibilityIdentifier("mini-player")
                    PlayButton(size: 30)
                    Button { player.stop() } label: { Image(systemName: "xmark").frame(width: 36, height: 44) }
                        .foregroundStyle(.secondary)
                        .accessibilityLabel("بستن پلیر")
                }
                .buttonStyle(.plain)
                .padding(8)
                .background(.regularMaterial, in: .rect(cornerRadius: 16))
                .overlay(alignment: .bottom) {
                    ProgressView(value: min(player.time, max(player.duration, 1)), total: max(player.duration, 1))
                        .tint(.leaf).padding(.horizontal, 14).accessibilityHidden(true)
                }
                .shadow(color: .black.opacity(0.12), radius: 10, y: 3)
                .frame(maxWidth: 620)
                .padding(.horizontal, 12)
                .padding(.bottom, 8)
            }
        }
    }
}

struct PlayButton: View {
    let size: CGFloat
    @Environment(Player.self) private var player

    var body: some View {
        Button { player.toggle() } label: {
            Image(systemName: player.isPlaying ? "pause.fill" : "play.fill")
                .font(.system(size: size * 0.75))
                .opacity(player.isWaiting ? 0.25 : 1)
                .overlay { if player.isWaiting { ProgressView() } }
                .frame(width: max(44, size * 1.4), height: max(44, size * 1.4))
                .contentShape(.rect)
        }
        .accessibilityLabel(player.isPlaying ? "مکث" : "پخش")
        .accessibilityIdentifier("play")
    }
}

struct PlayerView: View {
    var isInReader = false
    @Environment(Player.self) private var player
    @Environment(Router.self) private var router
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            GeometryReader { place in
                if place.size.width > 640 {
                    HStack(spacing: 0) {
                        ScrollView { main(cover: 230).frame(minHeight: place.size.height) }
                        Divider()
                        IdeaList(ideas: player.ideas, current: player.order) { player.go($0) }.frame(width: 270)
                    }
                } else {
                    ScrollView { main(cover: min(290, place.size.height * 0.36)).frame(minHeight: place.size.height) }
                }
            }
            .background(Color.page)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Label("بستن", systemImage: "chevron.down") }.accessibilityIdentifier("close-player")
                }
                ToolbarItem(placement: .primaryAction) {
                    AirPlayButton().frame(width: 36, height: 36).accessibilityLabel("انتخاب بلندگو")
                }
            }
        }
        .modifier(WideSheet())
        .task(id: player.book?.slug) { if let book = player.book { await player.measure(book.slug, player.ideas) } }
        .onChange(of: player.book == nil) { _, isGone in if isGone { dismiss() } }
    }

    private func main(cover: CGFloat) -> some View {
        VStack(spacing: 22) {
            if let book = player.book {
                Cover(book).frame(width: cover)
                VStack(spacing: 6) {
                    Text(player.idea?.title ?? "").font(.app(.title3, bold: true)).multilineTextAlignment(.center)
                    Text(verbatim: "\(book.title)، \(partName(player.order))").font(.app(.subheadline)).foregroundStyle(.secondary).multilineTextAlignment(.center)
                        .accessibilityIdentifier("part")
                }
                if let problem = player.problem {
                    Label(problem, systemImage: "exclamationmark.circle").font(.app(.subheadline)).foregroundStyle(.red)
                }
                BookTimeline(slug: book.slug, ideas: player.ideas)
                buttons
                options(book)
            }
        }
        .padding(24)
        .frame(maxWidth: 480)
        .frame(maxWidth: .infinity)
    }

    private var buttons: some View {
        HStack(spacing: 14) {
            button("ایدهٔ قبلی", "backward.end.fill") { player.previous() }
            button("۱۵ ثانیه عقب", "gobackward.15") { player.move(by: -Player.skip) }
            PlayButton(size: 48).foregroundStyle(Color.accentColor).keyboardShortcut(.space, modifiers: [])
            button("۱۵ ثانیه جلو", "goforward.15") { player.move(by: Player.skip) }
            button("ایدهٔ بعدی", "forward.end.fill") { player.next() }.disabled(!player.hasNext)
        }
        .buttonStyle(.plain)
        .environment(\.layoutDirection, .leftToRight)
    }

    private func button(_ title: String, _ symbol: String, action: @escaping () -> Void) -> some View {
        Button(action: action) { Image(systemName: symbol).font(.app(.title2)).frame(width: 48, height: 48).contentShape(.rect) }
            .accessibilityLabel(title)
            .hoverEffect()
    }

    private func options(_ book: Book) -> some View {
        HStack {
            Menu {
                Picker("سرعت", selection: Bindable(player).speed) {
                    ForEach(Player.speeds, id: \.self) { Text(Player.name($0)).tag($0) }
                }
            } label: { option(Player.name(player.speed), "speedometer") }
                .accessibilityLabel("سرعت، \(Player.name(player.speed))")
            Menu {
                Button("پایان همین ایده") { player.sleep = .endOfIdea }
                ForEach([5, 10, 15, 30, 45, 60], id: \.self) { minutes in
                    Button("\(minutes.fa) دقیقهٔ دیگر") { player.sleep = .at(.now + Double(minutes) * 60) }
                }
                if player.sleep != nil { Button("خاموش کردن تایمر", role: .destructive) { player.sleep = nil } }
            } label: {
                switch player.sleep {
                case nil: option("تایمر خواب", "moon.zzz")
                case .endOfIdea: option("پایان ایده", "moon.zzz.fill")
                case .at(let date):
                    TimelineView(.periodic(from: .now, by: 1)) { now in option(date.timeIntervalSince(now.date).clock, "moon.zzz.fill") }
                }
            }
            .accessibilityIdentifier("sleep")
            Button {
                dismiss()
                if !isInReader { router.read(book, order: player.order) }
            } label: { option("متن", "text.alignright") }
        }
        .buttonStyle(.plain)
    }

    private func option(_ title: String, _ symbol: String) -> some View {
        VStack(spacing: 6) {
            Image(systemName: symbol).font(.app(.title3))
            Text(title).font(.app(.caption)).monospacedDigit().lineLimit(1)
        }
        .foregroundStyle(Color.accentColor)
        .frame(maxWidth: .infinity, minHeight: 52)
        .contentShape(.rect)
    }
}

/// The line of the book that is loaded in the player.
private struct BookTimeline: View {
    let slug: String
    let ideas: [Idea]
    @Environment(Player.self) private var player

    var body: some View {
        let line = player.timeline(slug, ideas)
        TimelineBar(timeline: line, elapsed: line.start(of: ideas.firstIndex { $0.order == player.order } ?? 0) + player.time) { moment in
            player.seek(to: line.place(at: moment))
        }
    }
}

/// The controls at the foot of the reader. They belong to the open book, also
/// before it plays: then they start where the reader is.
struct PlayerPanel: View {
    let content: BookContent
    /// Where the voice would begin if it is not on this book yet.
    let start: (order: Int, second: Double)
    let next: () -> Void
    let open: () -> Void
    @Environment(Player.self) private var player

    private var ideas: [Idea] { content.ideas.filter(\.hasAudio) }
    private var isHere: Bool { player.book?.slug == content.book.slug }

    var body: some View {
        let line = player.timeline(content.book.slug, ideas)
        let order = isHere ? player.order : start.order
        let index = ideas.firstIndex { $0.order == order } ?? 0
        let second = isHere ? player.time : start.second
        VStack(spacing: 6) {
            Button {
                if !isHere { player.load(content, order: start.order, at: start.second) }
                open()
            } label: {
                Capsule().fill(Color.ink.opacity(0.5)).frame(width: 36, height: 5).frame(width: 120, height: 24).contentShape(.rect)
            }
            .accessibilityLabel("پلیر کامل")
            .accessibilityIdentifier("open-player")
            if isHere, let problem = player.problem {
                Label(problem, systemImage: "exclamationmark.circle").font(.app(.caption)).foregroundStyle(.red)
            }
            TimelineBar(timeline: line, elapsed: line.start(of: index) + second) { moment in
                let place = line.place(at: moment)
                if isHere { player.seek(to: place) } else { player.load(content, order: ideas[place.index].order, at: place.second) }
            }
            HStack {
                Menu {
                    Picker("سرعت", selection: Bindable(player).speed) {
                        ForEach(Player.speeds, id: \.self) { Text(Player.name($0)).tag($0) }
                    }
                } label: { Text(Player.name(player.speed)).font(.app(.headline)).monospacedDigit().frame(minWidth: 52, minHeight: 48) }
                    .accessibilityLabel("سرعت، \(Player.name(player.speed))")
                Spacer()
                button("۱۵ ثانیه عقب", "gobackward.15") { player.move(by: -Player.skip) }.disabled(!isHere)
                Spacer()
                play
                Spacer()
                button("۱۵ ثانیه جلو", "goforward.15") { player.move(by: Player.skip) }.disabled(!isHere)
                Spacer()
                button("ایدهٔ بعدی", "forward.end.fill", action: next).accessibilityIdentifier("next")
            }
            .environment(\.layoutDirection, .leftToRight)
        }
        .buttonStyle(.plain)
        .foregroundStyle(Color.ink)
        .padding(.horizontal, 18)
        .padding(.bottom, 12)
        .modifier(GlassPanel())
        .frame(maxWidth: 560)
        .padding(.horizontal, 10)
        .padding(.bottom, 6)
        .contentShape(.rect)
        .simultaneousGesture(DragGesture(minimumDistance: 30).onEnded { move in
            // Pulling the panel up opens the whole player.
            if isHere, move.translation.height < -40, abs(move.translation.width) < 40 { open() }
        })
        .task { await player.measure(content.book.slug, ideas) }
    }

    private var play: some View {
        let isPlaying = isHere && player.isPlaying, isWaiting = isHere && player.isWaiting
        return Button {
            isHere ? player.toggle() : player.play(content, order: start.order, from: start.second)
        } label: {
            Image(systemName: isPlaying ? "pause.fill" : "play.fill")
                .font(.app(.title2))
                .foregroundStyle(Color.page)
                .opacity(isWaiting ? 0.3 : 1)
                .overlay { if isWaiting { ProgressView().tint(Color.page) } }
                .frame(width: 62, height: 62)
                .background(Color.ink, in: .circle)
        }
        .keyboardShortcut(.space, modifiers: [])
        .accessibilityLabel(isPlaying ? "مکث" : "گوش بده")
        .accessibilityIdentifier("listen")
    }

    private func button(_ title: String, _ symbol: String, action: @escaping () -> Void) -> some View {
        Button(action: action) { Image(systemName: symbol).font(.app(.title2)).frame(width: 48, height: 48).contentShape(.rect) }
            .accessibilityLabel(title)
            .hoverEffect()
    }
}

private struct GlassPanel: ViewModifier {
    func body(content: Content) -> some View {
        #if compiler(>=6.2)
        if #available(iOS 26, *) {
            content.glassEffect(.regular, in: .rect(cornerRadius: 34))
        } else {
            plain(content)
        }
        #else
        plain(content)
        #endif
    }

    private func plain(_ content: Content) -> some View {
        content.background(.regularMaterial, in: .rect(cornerRadius: 34)).shadow(color: .black.opacity(0.14), radius: 14, y: 4)
    }
}

/// Room for the list of ideas beside the player on an iPad.
private struct WideSheet: ViewModifier {
    func body(content: Content) -> some View {
        if #available(iOS 18, *) { content.presentationSizing(.page) } else { content }
    }
}

private struct AirPlayButton: UIViewRepresentable {
    func makeUIView(context: Context) -> AVRoutePickerView {
        let view = AVRoutePickerView()
        view.prioritizesVideoDevices = false
        view.activeTintColor = UIColor(Color.accentColor)
        return view
    }

    func updateUIView(_ view: AVRoutePickerView, context: Context) {}
}
