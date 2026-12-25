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
                                Text(player.idea?.title ?? book.title).font(.subheadline.weight(.semibold)).lineLimit(1)
                                Text(book.title).font(.caption).foregroundStyle(.secondary).lineLimit(1)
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
    @State private var dragged: Double?

    var body: some View {
        NavigationStack {
            GeometryReader { place in
                if place.size.width > 640 {
                    HStack(spacing: 0) {
                        ScrollView { main(cover: 230).frame(minHeight: place.size.height) }
                        Divider()
                        IdeaList(ideas: player.ideas, current: player.order, choose: player.go).frame(width: 270)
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
        .onChange(of: player.book == nil) { _, isGone in if isGone { dismiss() } }
    }

    private func main(cover: CGFloat) -> some View {
        VStack(spacing: 22) {
            if let book = player.book {
                Cover(book).frame(width: cover)
                VStack(spacing: 6) {
                    Text(player.idea?.title ?? "").font(.title3.bold()).multilineTextAlignment(.center)
                    Text(verbatim: "\(book.title)، \(partName(player.order))").font(.subheadline).foregroundStyle(.secondary).multilineTextAlignment(.center)
                        .accessibilityIdentifier("part")
                }
                if let problem = player.problem {
                    Label(problem, systemImage: "exclamationmark.circle").font(.subheadline).foregroundStyle(.red)
                }
                timeline
                buttons
                options(book)
            }
        }
        .padding(24)
        .frame(maxWidth: 480)
        .frame(maxWidth: .infinity)
    }

    // Time runs from left to right in every media player, in Persian too.
    private var timeline: some View {
        let length = max(player.duration, 1), time = min(dragged ?? player.time, length)
        return VStack(spacing: 4) {
            Slider(value: Binding { time } set: { dragged = $0 }, in: 0...length) { isEditing in
                if !isEditing, let dragged { player.seek(dragged); self.dragged = nil }
            }
            .accessibilityLabel("زمان").accessibilityValue("\(time.clock) از \(length.clock)")
            .disabled(player.duration == 0)
            HStack {
                Text(time.clock).accessibilityIdentifier("time")
                Spacer()
                Text("-" + (length - time).clock)
            }
            .font(.caption).monospacedDigit().foregroundStyle(.secondary)
        }
        .environment(\.layoutDirection, .leftToRight)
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
        Button(action: action) { Image(systemName: symbol).font(.title2).frame(width: 48, height: 48).contentShape(.rect) }
            .accessibilityLabel(title)
            .hoverEffect()
    }

    private func options(_ book: Book) -> some View {
        HStack {
            Menu {
                Picker("سرعت", selection: Bindable(player).speed) {
                    ForEach(Player.speeds, id: \.self) { Text(Self.name($0)).tag($0) }
                }
            } label: { option(Self.name(player.speed), "speedometer") }
                .accessibilityLabel("سرعت، \(Self.name(player.speed))")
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
            Image(systemName: symbol).font(.title3)
            Text(title).font(.caption).monospacedDigit().lineLimit(1)
        }
        .foregroundStyle(Color.accentColor)
        .frame(maxWidth: .infinity, minHeight: 52)
        .contentShape(.rect)
    }

    private static func name(_ speed: Double) -> String {
        speed.formatted(.number.precision(.fractionLength(0...2)).locale(persian)) + "×"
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
