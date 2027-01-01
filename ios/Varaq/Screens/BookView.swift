import AVFoundation
import SwiftUI

struct BookView: View {
    let book: Book
    @Environment(Session.self) private var session

    var body: some View {
        Loading(id: session.changes) {
            try await session.server.get("books/\(book.slug)") as BookDetails
        } content: { details in
            BookPageView(book: book, details: details)
        }
        .background(Color.page)
        .navigationBarTitleDisplayMode(.inline)
    }
}

private struct BookPageView: View {
    private enum Part: String, CaseIterable { case about = "دربارهٔ کتاب", outline = "فهرست" }

    let book: Book
    let details: BookDetails
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router
    @Environment(Shelf.self) private var shelf
    @State private var part = Part.about
    @State private var tint: Color?
    @State private var showsWholeBio = false
    @State private var showsShelves = false
    @State private var problem: String?

    private var panel: Color { tint ?? Tint.start(book.title) }

    var body: some View {
        ScrollView {
            LazyVStack(spacing: 0, pinnedViews: [.sectionHeaders]) {
                Cover(book)
                    .frame(width: 230)
                    .shadow(color: .black.opacity(0.14), radius: 12, y: 6)
                    .padding(.top, 12)
                    .padding(.bottom, 24)
                    .frame(maxWidth: .infinity)
                    .background(alignment: .bottom) { Arch().fill(Color.page.opacity(0.35)).frame(width: 330, height: 165) }
                    .background(panel)
                Section {
                    VStack(spacing: 0) {
                        VStack(alignment: .leading, spacing: 30) {
                            heading
                            access
                            chips
                            VStack(alignment: .leading, spacing: 26) {
                                tabs
                                switch part {
                                case .about: about
                                case .outline: outline
                                }
                            }
                        }
                        .padding(.horizontal, 20)
                        .padding(.top, 8)
                        .frame(maxWidth: 760)
                        .frame(maxWidth: .infinity)
                        BookRow(title: "شاید این‌ها را هم بپسندید", books: details.similar).padding(.top, 36)
                        feedback
                    }
                    // Hides the panel, which stays behind the whole page.
                    .background(Color.page)
                } header: {
                    bar
                }
            }
        }
        // Pulling down shows the panel's colour, not a gap above it.
        .background(alignment: .top) { panel.frame(height: 300).ignoresSafeArea() }
        .coversTop(with: panel)
        .toolbar {
            if session.isSignedIn {
                Button { showsShelves = true } label: { Label("گذاشتن در قفسه", systemImage: "books.vertical") }
                    .accessibilityIdentifier("shelves")
                if details.canRead { downloadButton }
            }
        }
        .sheet(isPresented: $showsShelves) { ShelfPicker(book: book) }
        .task(id: book.cover) { tint = await Tint.of(book) }
        .alert($problem)
    }

    /// Stays under the navigation bar while the text scrolls.
    private var bar: some View {
        HStack(spacing: 10) {
            SaveButton(book: book).font(.app(.title3)).frame(width: 48, height: 48).background(Color.page, in: .circle)
            ShareLink(item: details.link ?? session.server.page(of: book), subject: Text(book.title)) {
                Image(systemName: "square.and.arrow.up").font(.app(.title3)).foregroundStyle(Color.ink)
                    .frame(width: 48, height: 48).background(Color.page, in: .circle)
            }
            .accessibilityLabel("هم‌رسانی")
            Spacer()
            if !details.outline.isEmpty { mainButton }
        }
        .shadow(color: .black.opacity(0.08), radius: 5, y: 2)
        .padding(.horizontal, 20)
        .padding(.vertical, 6)
        .frame(maxWidth: 800)
        .frame(maxWidth: .infinity)
        .background { VStack(spacing: 0) { panel; Color.page } }
    }

    @ViewBuilder private var mainButton: some View {
        if details.canRead {
            HStack(spacing: 0) {
                Button { router.read(book) } label: { Text(readTitle).padding(.horizontal, 24).frame(minHeight: 50).contentShape(.rect) }
                    .accessibilityIdentifier("read")
                if book.hasAudio, session.isSignedIn {
                    Rectangle().fill(.white.opacity(0.5)).frame(width: 1, height: 50)
                    Button { router.read(book, listen: true) } label: {
                        Image(systemName: "play.circle.fill").font(.app(.title2)).padding(.horizontal, 18).frame(minHeight: 50).contentShape(.rect)
                    }
                    .accessibilityLabel("گوش بده")
                }
            }
            .modifier(Pill())
        } else if !session.isSignedIn {
            Button { router.sheet = .signUp } label: { Text("ورود برای خواندن").padding(.horizontal, 24).frame(minHeight: 50) }.modifier(Pill())
        } else if session.user?.needsVerification == false {
            Button { router.sheet = .journey } label: {
                Label("باز کردن", systemImage: "lock").padding(.horizontal, 24).frame(minHeight: 50)
            }
            .modifier(Pill())
        }
    }

    private struct Pill: ViewModifier {
        func body(content: Content) -> some View {
            content.buttonStyle(.plain).font(.app(.headline)).foregroundStyle(.white).background(Color.navy, in: .capsule)
                .overlay { Capsule().stroke(.white.opacity(0.15)) }
        }
    }

    private var readTitle: String {
        guard let progress = details.progress, !progress.finished, progress.order > 0 else { return "بخوان" }
        return "ادامه از \(partName(progress.order))"
    }

    private var heading: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("\(book.minutes.fa) دقیقه • \(book.ideas.fa) ایده").font(.app(.subheadline))
            Text(book.title).font(.app(.largeTitle, bold: true)).foregroundStyle(Color.ink).accessibilityAddTraits(.isHeader)
            if !book.tagline.isEmpty { Text(book.tagline).font(.app(.title3)) }
            Text(details.originalTitle).font(.app(.subheadline)).foregroundStyle(.secondary)
            Group {
                if let writer = details.writer {
                    NavigationLink(book.author, value: Route.books(.writer(writer)))
                } else {
                    Text(book.author)
                }
            }
            .font(.app(.headline))
            .foregroundStyle(Color.ink)
            .padding(.top, 6)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    /// Why the book cannot be opened yet, when it cannot.
    @ViewBuilder private var access: some View {
        if details.outline.isEmpty {
            Label("متن این خلاصه هنوز آماده نیست.", systemImage: "hourglass").foregroundStyle(.secondary)
        } else if !details.canRead {
            if let user = session.user, user.needsVerification {
                VerifyCard(user: user)
            } else if session.isSignedIn {
                Label("این کتاب برای مشترک‌هاست.", systemImage: "lock").foregroundStyle(.secondary)
            }
        }
        if !details.canRead, let sample = details.sampleAudio { SampleButton(address: sample) }
    }

    private var chips: some View {
        ScrollView(.horizontal) {
            HStack(spacing: 8) {
                if let rating = details.rating, details.ratings > 0 {
                    HStack(spacing: 6) {
                        Image(systemName: "star.fill").foregroundStyle(Color.accentColor)
                        Text(verbatim: "\(rating.fa) (\(details.ratings.fa))")
                    }
                    .chipLook()
                    .accessibilityElement(children: .ignore)
                    .accessibilityLabel("امتیاز \(rating.fa) از \(details.ratings.fa) نفر")
                }
                ForEach(details.categories) { item in
                    NavigationLink(value: Route.books(.category(item))) { Label(item.name, systemImage: item.symbol).chipLook() }
                }
                ForEach(details.topics) { item in
                    NavigationLink(value: Route.books(.topic(item))) { Text(item.name).chipLook() }
                }
            }
            .buttonStyle(.plain)
        }
        .scrollIndicators(.hidden)
        .scrollClipDisabled()
    }

    private var tabs: some View {
        HStack(spacing: 28) {
            ForEach(Part.allCases, id: \.self) { item in
                Button { part = item } label: {
                    Text(item.rawValue)
                        .font(.app(.headline))
                        .foregroundStyle(part == item ? Color.ink : .secondary)
                        .padding(.vertical, 10)
                        .overlay(alignment: .bottom) { if part == item { Capsule().fill(Color.leaf).frame(height: 3) } }
                        .contentShape(.rect)
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(part == item ? .isSelected : [])
            }
        }
    }

    @ViewBuilder private var about: some View {
        if !details.canRead, let sample = details.sampleText {
            section("نمونه") { RichText(sample).padding().background(Color.card, in: .rect(cornerRadius: 10)) }
        }
        if !details.description.isEmpty { section("موضوع کتاب چیست؟") { RichText(details.description) } }
        if !details.forWhom.isEmpty {
            section("برای چه کسی است؟") {
                VStack(alignment: .leading, spacing: 10) {
                    ForEach(details.forWhom, id: \.self) { Label($0, systemImage: "checkmark") }
                }
            }
        }
        if let quote = details.quote {
            Text(verbatim: "«\(quote)»").font(.app(.title3)).padding(20)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Color.sky, in: .rect(cornerRadius: 10))
        }
        if session.isSignedIn, details.canRead {
            section("امتیاز شما") { Stars(slug: book.slug, score: details.myRating) }
        }
        if let writer = details.writer, !writer.bio.isEmpty { section("با نویسنده آشنا شوید") { bio(writer) } }
        if let buy = details.buyLink { Link(destination: buy) { Label("خرید نسخهٔ کامل کتاب", systemImage: "cart") } }
    }

    @ViewBuilder private func bio(_ writer: Writer) -> some View {
        let isLong = writer.bio.count > 220
        Text(writer.name).font(.app(.headline)).foregroundStyle(Color.ink)
        RichText(writer.bio)
            .frame(maxHeight: isLong && !showsWholeBio ? 84 : nil, alignment: .top)
            .clipped()
        if isLong {
            Button(showsWholeBio ? "کمتر" : "بیشتر بخوانید") { withAnimation { showsWholeBio.toggle() } }.underline().foregroundStyle(Color.ink)
        }
    }

    @ViewBuilder private var outline: some View {
        if details.outline.isEmpty { Text("فهرست این خلاصه هنوز آماده نیست.").foregroundStyle(.secondary) }
        VStack(spacing: 0) {
            ForEach(details.outline) { item in
                Button { router.read(book, order: item.order) } label: {
                    HStack(spacing: 14) {
                        Text(item.order == 0 ? "•" : item.order.fa).font(.app(.headline)).foregroundStyle(Color.accentColor).frame(minWidth: 24)
                        Text(item.title).multilineTextAlignment(.leading)
                        Spacer()
                        if !details.canRead { Image(systemName: "lock").foregroundStyle(.tertiary) }
                    }
                    .padding(.vertical, 14)
                    .contentShape(.rect)
                }
                .buttonStyle(.plain)
                .disabled(!details.canRead)
                if item.id != details.outline.last?.id { Divider() }
            }
        }
    }

    private var feedback: some View {
        Link(destination: session.server.site.appending(path: "contact")) {
            HStack(spacing: 16) {
                Image(systemName: "bubble.left.and.text.bubble.right").font(.app(.title2)).foregroundStyle(Color.accentColor)
                VStack(alignment: .leading, spacing: 4) {
                    Text("چند دقیقه برای کمک به ما وقت دارید؟").foregroundStyle(Color.ink)
                    Text("نظرتان را بگویید").font(.app(.headline)).foregroundStyle(Color.accentColor)
                }
                Spacer(minLength: 0)
            }
            .padding(20)
            .background(Color.sand, in: .rect(cornerRadius: 8))
        }
        .padding(20)
        .padding(.vertical, 16)
        .frame(maxWidth: 800)
    }

    private func section(_ title: String, @ViewBuilder content: () -> some View) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            Text(title).font(.app(.title2, bold: true)).foregroundStyle(Color.ink).accessibilityAddTraits(.isHeader)
            content()
        }
    }

    @ViewBuilder private var downloadButton: some View {
        if let done = shelf.downloads[book.slug] {
            Button { shelf.remove(book.slug) } label: {
                ZStack {
                    Circle().stroke(.quaternary, lineWidth: 2.5)
                    Circle().trim(from: 0, to: max(0.05, done)).stroke(Color.accentColor, lineWidth: 2.5).rotationEffect(.degrees(-90))
                    Image(systemName: "stop.fill").font(.system(size: 8))
                }
                .frame(width: 22, height: 22)
            }
            .accessibilityLabel("لغو دانلود")
        } else if shelf.copies[book.slug] != nil {
            Button { shelf.remove(book.slug) } label: { Label("حذف از دستگاه", systemImage: "checkmark.circle.fill") }
        } else {
            Button {
                run { try await shelf.download(book.slug) }
            } label: { Label("دانلود برای مطالعهٔ آفلاین", systemImage: "arrow.down.circle") }
        }
    }

    private func run(_ action: @escaping () async throws -> Void) {
        Task {
            do { try await action() } catch is CancellationError {} catch { problem = error.localizedDescription }
        }
    }
}

private extension View {
    func chipLook() -> some View {
        font(.app(.subheadline)).foregroundStyle(Color.ink).padding(.horizontal, 14).frame(minHeight: 44).background(Color.card, in: .capsule)
    }
}

struct Stars: View {
    let slug: String
    @State var score: Int?
    @State private var problem: String?
    @Environment(Session.self) private var session

    var body: some View {
        HStack(spacing: 4) {
            ForEach(1...5, id: \.self) { value in
                Button { rate(value) } label: {
                    Image(systemName: value <= (score ?? 0) ? "star.fill" : "star")
                        .font(.app(.title2))
                        .foregroundStyle(value <= (score ?? 0) ? Color.orange : .secondary)
                        .frame(width: 44, height: 44)
                }
                .accessibilityLabel("\(value.fa) ستاره")
                .accessibilityAddTraits(value == score ? .isSelected : [])
            }
        }
        .buttonStyle(.plain)
        .alert($problem)
    }

    private func rate(_ value: Int) {
        let old = score
        score = value
        Task {
            do {
                let _: Score = try await session.server.send("PUT", "books/\(slug)/rating", ["score": value])
            } catch {
                score = old
                problem = error.localizedDescription
            }
        }
    }
}

struct TrialButton: View {
    let days: Int
    @Environment(Session.self) private var session
    @State private var problem: String?
    @State private var isBusy = false

    var body: some View {
        Button("شروع \(days.fa) روز رایگان") {
            isBusy = true
            Task {
                defer { isBusy = false }
                do { session.update(try await session.server.send("POST", "me/trial")) } catch { problem = error.localizedDescription }
            }
        }
        .buttonStyle(MainButtonStyle())
        .disabled(isBusy)
        .accessibilityIdentifier("trial")
        .alert($problem)
    }
}

/// A short public recording for people who cannot open the book yet.
private struct SampleButton: View {
    let address: URL
    @Environment(Player.self) private var main
    @State private var player = AVPlayer()
    @State private var isPlaying = false

    var body: some View {
        Button {
            isPlaying.toggle()
            guard isPlaying else { player.pause(); return }
            main.pause()
            try? AVAudioSession.sharedInstance().setCategory(.playback)
            if player.currentItem == nil { player.replaceCurrentItem(with: AVPlayerItem(url: address)) }
            player.play()
        } label: {
            Label(isPlaying ? "توقف نمونه" : "شنیدن نمونه", systemImage: isPlaying ? "pause" : "play")
        }
        .buttonStyle(SecondButtonStyle())
        .onReceive(NotificationCenter.default.publisher(for: AVPlayerItem.didPlayToEndTimeNotification)) { note in
            guard note.object as AnyObject === player.currentItem else { return }
            isPlaying = false
            player.seek(to: .zero)
        }
        .onChange(of: main.isPlaying) { _, playing in
            if playing { isPlaying = false; player.pause() }
        }
        .onDisappear { isPlaying = false; player.pause() }
    }
}
