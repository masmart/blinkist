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
    let book: Book
    let details: BookDetails
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router
    @Environment(Shelf.self) private var shelf
    /// The sidebar can leave an iPad page as narrow as a phone's.
    @State private var isWide = false
    @State private var saved: Bool?
    @State private var problem: String?
    @State private var isBusy = false

    private var isSaved: Bool { saved ?? details.saved }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 32) {
                if isWide {
                    HStack(alignment: .top, spacing: 36) {
                        Cover(book).frame(width: 260)
                        VStack(alignment: .leading, spacing: 20) { heading; actions.frame(maxWidth: 460) }
                    }
                } else {
                    VStack(spacing: 20) {
                        Cover(book).frame(width: 210).frame(maxWidth: .infinity)
                        heading
                        actions
                    }
                }
                text
                    .frame(maxWidth: 720, alignment: .leading)
            }
            .padding()
            .frame(maxWidth: 980)
            .frame(maxWidth: .infinity)
            BookRow(title: "کتاب‌های مشابه", books: details.similar).padding(.vertical)
        }
        .onGeometryChange(for: Bool.self) { $0.size.width > 640 } action: { isWide = $0 }
        .toolbar {
            if let link = details.link { ShareLink(item: link, subject: Text(book.title)) }
            if session.isSignedIn, details.canRead { downloadButton }
            Button { save() } label: {
                Label(isSaved ? "برداشتن از کتابخانه" : "ذخیره در کتابخانه", systemImage: isSaved ? "bookmark.fill" : "bookmark")
            }
        }
        .alert($problem)
    }

    private var heading: some View {
        VStack(alignment: isWide ? .leading : .center, spacing: 10) {
            Text(book.title).font(isWide ? .largeTitle.bold() : .title.bold()).accessibilityAddTraits(.isHeader)
            Text(details.originalTitle).font(.subheadline).foregroundStyle(.secondary)
            if let writer = details.writer {
                NavigationLink(book.author, value: Route.books(.writer(writer)))
            } else {
                Text(book.author)
            }
            if !book.tagline.isEmpty { Text(book.tagline).font(.title3).foregroundStyle(.secondary) }
            HStack(spacing: 16) {
                Label("\(book.minutes.fa) دقیقه", systemImage: "clock")
                Label("\(book.ideas.fa) ایده", systemImage: "lightbulb")
                if let rating = details.rating, details.ratings > 0 {
                    Label("\(rating.fa) (\(details.ratings.fa))", systemImage: "star.fill")
                }
            }
            .labelStyle(TightLabelStyle())
            .font(.subheadline)
            .foregroundStyle(.secondary)
        }
        .multilineTextAlignment(isWide ? .leading : .center)
        .frame(maxWidth: .infinity, alignment: isWide ? .leading : .center)
    }

    @ViewBuilder private var actions: some View {
        VStack(spacing: 12) {
            if details.outline.isEmpty {
                Label("متن این خلاصه هنوز آماده نیست.", systemImage: "hourglass").foregroundStyle(.secondary)
            } else if details.canRead {
                HStack(spacing: 12) {
                    Button { router.read(book) } label: { Label(readTitle, systemImage: "book") }
                        .buttonStyle(MainButtonStyle())
                        .accessibilityIdentifier("read")
                    if book.hasAudio, session.isSignedIn {
                        Button { router.read(book, listen: true) } label: { Label("گوش بده", systemImage: "headphones") }
                            .buttonStyle(SecondButtonStyle())
                    }
                }
            } else {
                locked
            }
            if !details.canRead, let sample = details.sampleAudio { SampleButton(address: sample) }
        }
    }

    private var readTitle: String {
        guard let progress = details.progress, !progress.finished, progress.order > 0 else { return "بخوان" }
        return "ادامه از \(partName(progress.order))"
    }

    @ViewBuilder private var locked: some View {
        if let user = session.user {
            if user.needsVerification {
                VerifyCard(user: user)
            } else {
                VStack(spacing: 12) {
                    Label("این کتاب برای مشترک‌هاست.", systemImage: "lock").foregroundStyle(.secondary)
                    if user.trialDays > 0 { TrialButton(days: user.trialDays) }
                }
            }
        } else {
            Button("ورود یا ثبت‌نام برای خواندن") { router.sheet = .signIn }.buttonStyle(MainButtonStyle())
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

    @ViewBuilder private var text: some View {
        VStack(alignment: .leading, spacing: 32) {
            if !details.canRead, let sample = details.sampleText {
                part("نمونه") { RichText(sample).padding().background(Color.card, in: .rect(cornerRadius: 16)) }
            }
            if !details.description.isEmpty { part("دربارهٔ کتاب") { RichText(details.description) } }
            if !details.forWhom.isEmpty {
                part("برای چه کسی است؟") {
                    VStack(alignment: .leading, spacing: 10) {
                        ForEach(details.forWhom, id: \.self) { Label($0, systemImage: "checkmark") }
                    }
                }
            }
            if let quote = details.quote {
                Text("«\(quote)»").font(.title3).lineSpacing(6).padding(20)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Color.card, in: .rect(cornerRadius: 16))
            }
            if !details.outline.isEmpty { part("در این خلاصه") { outline } }
            if !details.categories.isEmpty || !details.topics.isEmpty {
                Flow(spacing: 10) {
                    ForEach(details.categories) { item in NavigationLink(value: Route.books(.category(item))) { Chip(title: item.name) } }
                    ForEach(details.topics) { item in NavigationLink(value: Route.books(.topic(item))) { Chip(title: item.name) } }
                }
                .buttonStyle(.plain)
            }
            if session.isSignedIn, details.canRead {
                part("امتیاز شما") { Stars(slug: book.slug, score: details.myRating) }
            }
            if let writer = details.writer, !writer.bio.isEmpty { part("دربارهٔ \(writer.name)") { RichText(writer.bio) } }
            if let buy = details.buyLink { Link(destination: buy) { Label("خرید نسخهٔ کامل کتاب", systemImage: "cart") } }
        }
    }

    private var outline: some View {
        VStack(spacing: 0) {
            ForEach(details.outline) { item in
                Button { router.read(book, order: item.order) } label: {
                    HStack(spacing: 14) {
                        Text(item.order == 0 ? "•" : item.order.fa).font(.headline).foregroundStyle(Color.accentColor).frame(minWidth: 24)
                        Text(item.title).multilineTextAlignment(.leading)
                        Spacer()
                        if !details.canRead { Image(systemName: "lock").foregroundStyle(.tertiary) }
                    }
                    .padding(.vertical, 12)
                    .contentShape(.rect)
                }
                .buttonStyle(.plain)
                .disabled(!details.canRead)
                if item.id != details.outline.last?.id { Divider() }
            }
        }
    }

    private func part(_ title: String, @ViewBuilder content: () -> some View) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(title).font(.title3.bold()).accessibilityAddTraits(.isHeader)
            content()
        }
    }

    private func save() {
        guard session.isSignedIn else { router.sheet = .signIn; return }
        guard !isBusy else { return }
        let wanted = !isSaved
        saved = wanted
        isBusy = true
        Task {
            defer { isBusy = false }
            do {
                try await session.server.perform(wanted ? "PUT" : "DELETE", "books/\(book.slug)/saved")
            } catch {
                saved = !wanted
                problem = error.localizedDescription
            }
        }
    }

    private func run(_ action: @escaping () async throws -> Void) {
        Task {
            do { try await action() } catch is CancellationError {} catch { problem = error.localizedDescription }
        }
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
                        .font(.title2)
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
