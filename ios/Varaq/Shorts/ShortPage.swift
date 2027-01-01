import SwiftUI

/// One short, at whatever stage it is.
struct ShortPage: View {
    let short: Short
    let free: Int
    let log: ShortsLog
    let style: ShortStyle
    /// The colour of the page below.
    let next: Color?
    let insets: EdgeInsets
    let leave: () -> Void
    @Environment(ShortsPlayer.self) private var player

    var body: some View {
        let stage = player.stage(of: short)
        ShortSheet(tint: style.tint, next: stage == .takeaways ? next : nil, insets: insets, figure: stage == .cover ? style : nil) {
            ZStack {
                edges
                switch stage {
                case .cover: cover
                case .about: text(short.about, title: "موضوع چیست؟")
                case .speech: SpeechText(words: SpokenWords(short.speech?.text ?? ""), part: player.length > 0 ? player.elapsed / player.length : 0)
                case .question, .answer: question(isOver: stage == .answer)
                case .takeaways: ShortEnd(short: short, free: free, log: log)
                }
            }
            .foregroundStyle(Color.ink)
            .safeAreaInset(edge: .bottom, spacing: 0) { if stage != .cover, stage != .takeaways { foot(stage) } }
        }
        .animation(.easeInOut(duration: 0.25), value: stage)
    }

    /// The sides of the page. They lie under the text and the buttons.
    private var edges: some View {
        HStack(spacing: 0) {
            edge("برگشتن", "short-back") { player.back() }
            Spacer(minLength: 0)
            edge("جلو رفتن", "short-forward") { if !player.next() { leave() } }
        }
    }

    private func edge(_ title: String, _ id: String, action: @escaping () -> Void) -> some View {
        Button(action: action) { Color.clear.frame(width: 84).frame(maxHeight: .infinity).contentShape(.rect) }
            .buttonStyle(.plain)
            .accessibilityLabel(title)
            .accessibilityIdentifier(id)
    }

    // Stages --------------------------------------------------------------------

    private var cover: some View {
        VStack(spacing: 14) {
            HStack(spacing: 10) {
                Image(systemName: short.kind.symbol).font(.app(.footnote)).frame(width: 32, height: 32).overlay { Circle().stroke(lineWidth: 1) }
                    .accessibilityHidden(true)
                Text(short.kind.title).font(.app(.subheadline))
            }
            Text(short.headline).font(.app(.largeTitle, bold: true)).minimumScaleFactor(0.5)
                .accessibilityAddTraits(.isHeader)
                .accessibilityIdentifier("short-headline")
        }
        .multilineTextAlignment(.center)
        .padding(.horizontal, 44)
        .frame(maxWidth: 560, maxHeight: .infinity)
        .allowsHitTesting(false)
    }

    private func text(_ words: String, title: String) -> some View {
        VStack(alignment: .leading, spacing: 22) {
            Text(title).font(.app(.title, bold: true)).accessibilityAddTraits(.isHeader)
            Text(words).font(.app(.title3)).lineSpacing(2).minimumScaleFactor(0.5)
            Spacer(minLength: 0)
        }
        .shortColumn()
        .allowsHitTesting(false)
    }

    private func question(isOver: Bool) -> some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(short.question?.text ?? "").font(.app(.title, bold: true)).padding(.bottom, 14).allowsHitTesting(false)
                .accessibilityAddTraits(.isHeader)
            ForEach(Array((short.question?.options ?? []).enumerated()), id: \.offset) { place, option in
                let isRight = isOver && place == short.question?.answer
                let isWrong = isOver && !isRight && place == player.choice(in: short)
                Button { player.answer(place) } label: {
                    Text(option)
                        .fontWeight(isRight ? .bold : .regular)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, 34).padding(.vertical, 12)
                        .frame(maxWidth: .infinity, minHeight: 56)
                        .overlay(alignment: .leading) {
                            if isRight || isWrong { Image(systemName: isRight ? "checkmark" : "xmark").padding(.leading, 14) }
                        }
                        .background(Self.color(isRight: isRight, isWrong: isWrong), in: .rect(cornerRadius: 8))
                        .contentShape(.rect)
                }
                .buttonStyle(.plain)
                .allowsHitTesting(!isOver)
                .accessibilityValue(isRight ? "پاسخ درست" : isWrong ? "پاسخ نادرست" : "")
                .accessibilityIdentifier("short-option-\(place)")
            }
            Spacer(minLength: 0)
        }
        .shortColumn()
        .sensoryFeedback(.selection, trigger: isOver)
    }

    private static func color(isRight: Bool, isWrong: Bool) -> Color {
        if isRight { return .pair(0xB5EFC9, 0x2C7A4B) }
        return isWrong ? .pair(0xF9C9C4, 0x7A3430) : .page
    }

    // The foot ------------------------------------------------------------------

    private func foot(_ stage: Short.Stage) -> some View {
        ZStack {
            if stage == .about || stage == .speech {
                HStack(spacing: 6) {
                    control("۱۵ ثانیه عقب", "gobackward.15") { player.move(by: -Player.skip) }
                    Button { player.isPaused.toggle() } label: {
                        Image(systemName: player.isPaused ? "play.circle.fill" : "pause.circle.fill").font(.app(.title)).frame(width: 44, height: 44).contentShape(.rect)
                    }
                    .accessibilityLabel(player.isPaused ? "پخش" : "مکث")
                    .accessibilityIdentifier("short-pause")
                    control("۱۵ ثانیه جلو", "goforward.15") { player.move(by: Player.skip) }
                }
                .buttonStyle(.plain)
                .padding(.horizontal, 10).padding(.vertical, 3)
                .background(Color.page.opacity(0.65), in: .capsule)
                .environment(\.layoutDirection, .leftToRight)
            }
            dots.frame(maxWidth: .infinity, alignment: .trailing).padding(.trailing, 20).allowsHitTesting(false)
        }
        .frame(height: 50)
        .padding(.bottom, 14)
    }

    private func control(_ title: String, _ symbol: String, action: @escaping () -> Void) -> some View {
        Button(action: action) { Image(systemName: symbol).font(.app(.title3)).frame(width: 44, height: 44).contentShape(.rect) }
            .accessibilityLabel(title)
    }

    private var dots: some View {
        let stages = short.stages, now = stages.firstIndex(of: player.stage(of: short)) ?? 0
        let part = player.length > 0 ? min(1, max(0, player.elapsed / player.length)) : 0
        return HStack(spacing: 4) {
            ForEach(stages.indices, id: \.self) { place in
                if place == now {
                    Capsule().fill(Color.page.opacity(0.7)).frame(width: 26, height: 7)
                        .overlay(alignment: .leading) { Capsule().fill(Color.ink).frame(width: 7 + 19 * part, height: 7) }
                } else {
                    Circle().fill(place < now ? Color.ink : Color.page.opacity(0.7)).frame(width: 7, height: 7)
                }
            }
        }
        .accessibilityElement()
        .accessibilityLabel("بخش \((now + 1).fa) از \(stages.count.fa)")
    }
}

/// The words of a recording, a few at a time, with the one being said marked.
private struct SpeechText: View {
    let words: SpokenWords
    let part: Double

    private var line: AttributedString {
        let now = words.index(at: part)
        var line = AttributedString()
        for place in words.page(of: now) {
            var word = AttributedString(place == now ? "\u{00A0}\(words.list[place])\u{00A0}" : words.list[place])
            if place == now {
                word.swiftUI.foregroundColor = Color.white
                word.swiftUI.backgroundColor = Color(red: 0x5E / 255, green: 0x15 / 255, blue: 0x1D / 255)
            } else {
                word.swiftUI.foregroundColor = place < now ? Color.ink : Color.ink.opacity(0.42)
            }
            line += word + AttributedString(" ")
        }
        return line
    }

    var body: some View {
        Text(line)
            .font(.app(.largeTitle, bold: true)).lineSpacing(1).minimumScaleFactor(0.5)
            .multilineTextAlignment(.center)
            .padding(.horizontal, 32)
            .frame(maxWidth: 560, maxHeight: .infinity)
            .allowsHitTesting(false)
            .accessibilityLabel(words.list.joined(separator: " "))
            .accessibilityIdentifier("short-speech")
    }
}

/// What to take along, the book itself, and what the reader thinks of it.
private struct ShortEnd: View {
    let short: Short
    let free: Int
    let log: ShortsLog
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            VStack(alignment: .leading, spacing: 18) {
                Text(short.takeaways.title).font(.app(.title, bold: true)).accessibilityAddTraits(.isHeader)
                ForEach(short.takeaways.points, id: \.self) { point in
                    HStack(alignment: .firstTextBaseline, spacing: 10) {
                        Text(verbatim: "•").accessibilityHidden(true)
                        Text(point)
                    }
                    .font(.app(.title3))
                }
            }
            .minimumScaleFactor(0.6)
            .allowsHitTesting(false)
            Spacer(minLength: 0)
            HStack(alignment: .bottom, spacing: 14) {
                VStack(alignment: .leading, spacing: 14) {
                    NavigationLink(value: Route.book(short.book)) {
                        HStack(spacing: 14) {
                            ArchedCover(book: short.book).frame(width: 64)
                            VStack(alignment: .leading, spacing: 4) {
                                Text(short.book.title).font(.app(.headline)).lineLimit(2)
                                Text(short.book.author).font(.app(.subheadline)).lineLimit(1).opacity(0.75)
                            }
                            .multilineTextAlignment(.leading)
                            Spacer(minLength: 0)
                        }
                        .contentShape(.rect)
                    }
                    .accessibilityIdentifier("short")
                    if free > 0 { count }
                }
                VStack(spacing: 6) {
                    SaveButton(book: short.book)
                    ShareLink(item: "\(short.headline)\n\(short.book.title)، \(short.book.author)\n\(session.server.page(of: short.book).absoluteString)") {
                        Image(systemName: "square.and.arrow.up").frame(minWidth: 36, minHeight: 40).contentShape(.rect)
                    }
                    .accessibilityLabel("هم‌رسانی")
                    opinion(true, "hand.thumbsup", "دوست داشتم")
                    opinion(false, "hand.thumbsdown", "دوست نداشتم")
                }
                .font(.app(.title2))
            }
            .buttonStyle(.plain)
        }
        .shortColumn()
    }

    private var count: some View {
        Button { router.sheet = .journey } label: {
            HStack(spacing: 14) {
                Image(systemName: "movieclapper").font(.app(.title)).accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 5) {
                    Text("\(min(log.watched.count, free).fa) از \(free.fa) کوتاه رایگان امروز").font(.app(.subheadline))
                    Text("دسترسی نامحدود").font(.app(.headline)).foregroundStyle(Color.accentColor)
                }
                Spacer(minLength: 0)
            }
            .padding(14)
            .background(Color.sand, in: .rect(cornerRadius: 8))
            .contentShape(.rect)
        }
        .accessibilityIdentifier("short-count")
    }

    private func opinion(_ isGood: Bool, _ symbol: String, _ title: String) -> some View {
        let isChosen = log.opinions[short.id] == isGood
        return Button { log.judge(short, isGood) } label: {
            Image(systemName: isChosen ? "\(symbol).fill" : symbol).frame(minWidth: 36, minHeight: 40).contentShape(.rect)
        }
        .accessibilityLabel(title)
        .accessibilityAddTraits(isChosen ? .isSelected : [])
        .accessibilityIdentifier(isGood ? "short-like" : "short-dislike")
        .sensoryFeedback(.selection, trigger: isChosen)
    }
}

private extension View {
    /// The place of text on a page: from its top, not too wide on an iPad.
    func shortColumn() -> some View {
        padding(.horizontal, 28).padding(.top, 26).padding(.bottom, 18)
            .frame(maxWidth: 620, maxHeight: .infinity, alignment: .topLeading)
    }
}

extension Short.Kind {
    var title: String {
        switch self {
        case .today: "کتاب رایگان امروز"
        case .you: "پیشنهاد برای شما"
        case .demand: "پرطرفدار"
        case .new: "تازه رسیده"
        case .popular: "محبوب خواننده‌ها"
        }
    }

    var symbol: String {
        switch self {
        case .today: "gift"
        case .you: "sparkles"
        case .demand: "chart.line.uptrend.xyaxis"
        case .new: "lightbulb"
        case .popular: "book"
        }
    }
}
