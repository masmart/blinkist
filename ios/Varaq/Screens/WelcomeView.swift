import SwiftUI

/// The first launch: what the app is, a few questions, and an offer to sign up.
struct WelcomeView: View {
    let finish: () -> Void

    private enum Stage { case start, moments, goals, promise, areas, categories, books, journey }
    private enum Form: String, Identifiable {
        case signIn, signUp
        var id: String { rawValue }
    }

    @Environment(Session.self) private var session
    @State private var stage = Stage.start
    @State private var form: Form?
    @State private var home: Home?
    @State private var problem: Error?

    var body: some View {
        Group {
            switch stage {
            case .start: StartPage(books: home?.popular ?? [], next: { go(.moments) }, signIn: signIn)
            case .moments: MomentsPage(next: { go(.goals) }, signIn: signIn)
            case .goals: GoalsPage { go(.promise) }
            case .promise: PromisePage { go(.areas) }
            case .areas: AreasPage { go(.categories) }
            case .categories:
                if let home {
                    CategoriesPage(all: home.categories) { go(.books) }
                } else if let problem {
                    VStack {
                        Problem(error: problem) { await load() }
                        Button("رد شدن از این بخش") { go(.journey) }.padding()
                    }
                } else {
                    ProgressView()
                }
            case .books: BooksPage(popular: home?.popular ?? [], categories: home?.categories ?? []) { go(.journey) }
            case .journey: JourneyView(days: home?.trialDays ?? 0, reminder: home?.trialReminder, signUp: { form = .signUp }, close: finish)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.page)
        .transition(.opacity)
        .task { await load() }
        .sheet(item: $form, onDismiss: { if session.isSignedIn { finish() } }) { SignInView(isNew: $0 == .signUp) }
    }

    private func go(_ next: Stage) { withAnimation(.easeInOut(duration: 0.25)) { stage = next } }

    private func signIn() { form = .signIn }

    private func load() async {
        do {
            home = try await session.server.get("home")
            problem = nil
        } catch is CancellationError {
        } catch { problem = error }
    }
}

// Before the questions -------------------------------------------------------

private struct StartPage: View {
    let books: [Book]
    let next: () -> Void
    let signIn: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            CoverWall(books: books)
            VStack(alignment: .leading, spacing: 14) {
                Image("logo").resizable()
                    .frame(width: 40, height: 40).clipShape(.rect(cornerRadius: 10))
                    .accessibilityHidden(true)
                Text("ایده‌های بزرگ را در \(Text("۱۵ دقیقه").foregroundStyle(Color.accentColor)) یاد بگیرید")
                    .font(.app(.largeTitle, bold: true)).foregroundStyle(Color.ink)
                    .fixedSize(horizontal: false, vertical: true)
                Text("چکیدهٔ کتاب‌های غیرداستانی، به فارسی و به انتخاب شما.")
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                VStack(spacing: 10) {
                    Button("شروع", action: next).buttonStyle(MainButtonStyle()).accessibilityIdentifier("start")
                    Button("ورود", action: signIn).buttonStyle(SecondButtonStyle()).accessibilityIdentifier("welcome-sign-in")
                }
                .padding(.top, 10)
            }
            .padding(24)
            .frame(maxWidth: 560)
            .frame(maxWidth: .infinity)
        }
    }
}

/// Covers in columns of uneven height that run off the edges of the screen.
private struct CoverWall: View {
    let books: [Book]

    var body: some View {
        GeometryReader { place in
            let count = place.size.width > 600 ? 7 : 4
            let gap: CGFloat = 14
            let side = (place.size.width + gap) / CGFloat(count) - gap
            HStack(alignment: .top, spacing: gap) {
                ForEach(0..<count, id: \.self) { column in
                    VStack(spacing: gap) {
                        ForEach(0..<6, id: \.self) { row in
                            Group {
                                if books.isEmpty {
                                    RoundedRectangle(cornerRadius: 8).fill(Color.card)
                                } else {
                                    Cover(books[(row * count + column) % books.count])
                                }
                            }
                            .frame(width: side, height: side)
                        }
                    }
                    .offset(y: [-0.25, -0.75, -0.1, -0.5][column % 4] * side)
                }
            }
            .frame(width: place.size.width, height: place.size.height, alignment: .top)
        }
        .clipped()
        .mask { LinearGradient(stops: [.init(color: .black, location: 0.75), .init(color: .clear, location: 1)], startPoint: .top, endPoint: .bottom) }
        .ignoresSafeArea(edges: .top)
        .accessibilityHidden(true)
    }
}

private struct MomentsPage: View {
    let next: () -> Void
    let signIn: () -> Void
    @State private var moment = Moment.running
    @Environment(\.accessibilityReduceMotion) private var isStill

    var body: some View {
        VStack(spacing: 0) {
            TabView(selection: $moment) {
                ForEach(Moment.allCases, id: \.self) { item in
                    VStack(alignment: .leading, spacing: 12) {
                        MomentPicture(moment: item).frame(maxWidth: .infinity, maxHeight: .infinity)
                        Text("برای رشد خودتان وقت بگذارید، \(Text(item.title).foregroundStyle(Color.accentColor))")
                            .font(.app(.largeTitle, bold: true)).foregroundStyle(Color.ink)
                            .fixedSize(horizontal: false, vertical: true)
                        Text("هر وقت و هر جا، چیزی تازه یاد بگیرید.").foregroundStyle(.secondary)
                    }
                    .padding(.horizontal, 24)
                    .frame(maxWidth: 560)
                    .tag(item)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: .never))
            HStack(spacing: 8) {
                ForEach(Moment.allCases, id: \.self) { item in
                    Capsule().fill(item == moment ? Color.ink : Color.resting).frame(width: item == moment ? 26 : 8, height: 8)
                }
            }
            .padding(.vertical, 20)
            .accessibilityHidden(true)
            VStack(spacing: 10) {
                Button("علاقه‌هایتان را بگویید", action: next).buttonStyle(MainButtonStyle()).accessibilityIdentifier("tell")
                Button("ورود", action: signIn).buttonStyle(SecondButtonStyle())
            }
            .padding([.horizontal, .bottom], 24)
            .frame(maxWidth: 560)
        }
        .task(id: moment) {
            guard !isStill, (try? await Task.sleep(for: .seconds(4))) != nil else { return }
            let all = Moment.allCases
            withAnimation { moment = all[(all.firstIndex(of: moment)! + 1) % all.count] }
        }
    }
}

// Questions ------------------------------------------------------------------

/// One of the four questions: progress on top, one button at the foot.
private struct QuestionPage<Content: View>: View {
    let step: Int
    let title: String
    var hint: String?
    var button = "بعدی"
    var isReady = true
    var skip: (() -> Void)?
    var next: (() -> Void)?
    @ViewBuilder let content: () -> Content

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ProgressView(value: Double(step), total: 4).tint(.leaf).accessibilityHidden(true).padding(.vertical, 12)
            HStack {
                Text("مرحلهٔ \(step.fa) از ۴").font(.app(.subheadline)).foregroundStyle(.secondary)
                Spacer()
                if let skip { Button("رد شدن", action: skip).font(.app(.subheadline, bold: true)).foregroundStyle(Color.ink).accessibilityIdentifier("skip") }
            }
            .frame(minHeight: 36)
            Text(title).font(.app(.title, bold: true)).foregroundStyle(Color.ink).padding(.top, 8).accessibilityAddTraits(.isHeader)
                .fixedSize(horizontal: false, vertical: true)
            if let hint { Text(hint).foregroundStyle(.secondary).padding(.top, 8).fixedSize(horizontal: false, vertical: true) }
            content().padding(.top, 20)
            if let next {
                Button(button, action: next).buttonStyle(MainButtonStyle()).disabled(!isReady).padding(.vertical, 16)
                    .accessibilityIdentifier("continue")
            }
        }
        .padding(.horizontal, 24)
        .frame(maxWidth: 560)
    }
}

private struct ChoiceRow: View {
    let title: String
    var symbol: String?
    let isOn: Bool
    let toggle: () -> Void

    var body: some View {
        Button(action: toggle) {
            HStack(spacing: 12) {
                if let symbol { Image(systemName: symbol).frame(width: 28) }
                Text(title).font(.app(.headline)).multilineTextAlignment(.leading)
                Spacer(minLength: 0)
            }
            .foregroundStyle(Color.ink)
            .padding(.horizontal, 16)
            .frame(maxWidth: .infinity, minHeight: 54)
            .background(Color.card, in: .rect(cornerRadius: 5))
            .overlay { RoundedRectangle(cornerRadius: 5).stroke(isOn ? Color.accentColor : .clear, lineWidth: 2) }
            .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .padding(.horizontal, 1)
        .accessibilityAddTraits(isOn ? .isSelected : [])
    }
}

private struct GoalsPage: View {
    let next: () -> Void
    @Environment(Tastes.self) private var tastes

    var body: some View {
        QuestionPage(
            step: 1, title: "به ورق خوش آمدید! این روزها هدفتان چیست؟", hint: "بعداً می‌توانید پاسخ‌ها را عوض کنید.",
            isReady: !tastes.goals.isEmpty, next: { tastes.suggestAreas(); next() }
        ) {
            ScrollView {
                VStack(spacing: 10) {
                    ForEach(Goal.allCases) { item in
                        ChoiceRow(title: item.title, isOn: tastes.goals.contains(item)) { tastes.goals.formSymmetricDifference([item]) }
                    }
                }
                .padding(.vertical, 2)
            }
        }
    }
}

private struct PromisePage: View {
    let next: () -> Void

    var body: some View {
        VStack(spacing: 24) {
            Spacer()
            Text("قدم‌های کوچک جمع می‌شوند").font(.app(.title, bold: true)).foregroundStyle(Color.accentColor).multilineTextAlignment(.center)
            VStack(spacing: 14) {
                Text("۱۵ دقیقه در روز").font(.app(.title3, bold: true))
                Image(systemName: "arrow.down").font(.app(.title2)).accessibilityHidden(true)
                Text("بیش از ۹۰ ساعت").font(.app(size: 40, bold: true)).minimumScaleFactor(0.6).lineLimit(1)
                Text("یادگیری در یک سال").font(.app(.title3, bold: true))
            }
            .foregroundStyle(Color.ink)
            .padding(32)
            .frame(maxWidth: .infinity)
            .background(Color.sky, in: .rect(cornerRadius: 22))
            Text("لازم نیست وقت زیادی پیدا کنید. همین که هر روز سر بزنید کافی است.").foregroundStyle(.secondary).multilineTextAlignment(.center)
            Spacer()
            Button("ادامه", action: next).buttonStyle(MainButtonStyle()).accessibilityIdentifier("continue")
        }
        .padding(24)
        .frame(maxWidth: 560)
    }
}

private struct AreasPage: View {
    let next: () -> Void
    @Environment(Tastes.self) private var tastes

    var body: some View {
        QuestionPage(step: 2, title: "دوست دارید دربارهٔ چه چیزی بیشتر بدانید؟", isReady: !tastes.areas.isEmpty, next: next) {
            ScrollView {
                VStack(spacing: 10) {
                    ForEach(Area.allCases) { item in
                        ChoiceRow(title: item.title, isOn: tastes.areas.contains(item)) { tastes.areas.formSymmetricDifference([item]) }
                    }
                }
                .padding(.vertical, 2)
            }
        }
    }
}

private struct CategoriesPage: View {
    let all: [Category]
    let next: () -> Void
    @Environment(Tastes.self) private var tastes
    @Environment(Reminder.self) private var reminder
    @State private var isAsking = false

    var body: some View {
        let shown = tastes.suited(all)
        QuestionPage(
            step: 3, title: "دسته‌هایی را که دوست دارید دنبال کنید تا کتاب پیشنهاد بدهیم", hint: "برای کتاب رایگان هر روز هم یادآوری می‌فرستیم، اگر اجازه بدهید.",
            button: "ادامه", isReady: !isAsking && !tastes.categories.isEmpty,
            next: {
                isAsking = true
                Task {
                    await reminder.turnOn()
                    isAsking = false
                    next()
                }
            }
        ) {
            ScrollView {
                VStack(spacing: 10) {
                    ForEach(shown) { item in
                        ChoiceRow(title: item.name, symbol: item.symbol, isOn: tastes.categories.contains(item.id)) {
                            tastes.categories.formSymmetricDifference([item.id])
                        }
                    }
                }
                .padding(.vertical, 2)
            }
        }
        // Choices of an area that was taken back must not stay behind unseen.
        .onAppear { tastes.categories.formIntersection(shown.map(\.id)) }
    }
}

/// Books to swipe through: right keeps one, left passes.
private struct BooksPage: View {
    let popular: [Book]
    let categories: [Category]
    let next: () -> Void
    @Environment(Session.self) private var session
    @Environment(Tastes.self) private var tastes
    @State private var books: [Book]?
    /// The category each book was found in, by its slug.
    @State private var origins: [String: Category] = [:]
    @State private var drag: CGSize = .zero
    @State private var isLeaving = false

    var body: some View {
        QuestionPage(step: 4, title: "این کتاب به نظرتان جالب است؟", hint: "کتاب‌هایی که بپسندید در کتابخانه‌تان می‌مانند.", skip: next) {
            VStack(spacing: 24) {
                if let books {
                    deck(books).frame(maxHeight: .infinity)
                    HStack(spacing: 28) {
                        thumb("hand.thumbsdown.fill", "نه", Color.resting, likes: false)
                        thumb("hand.thumbsup.fill", "بله", Color.leaf, likes: true)
                    }
                    .padding(.bottom, 24)
                } else {
                    ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
                }
            }
            .frame(maxWidth: .infinity)
            // Left and right mean no and yes here, whatever the language.
            .environment(\.layoutDirection, .leftToRight)
        }
        .task { if books == nil { await load() } }
        .onChange(of: books?.isEmpty) { _, isEmpty in if isEmpty == true { next() } }
    }

    private func deck(_ books: [Book]) -> some View {
        ZStack {
            ForEach(Array(books.prefix(3).enumerated()).reversed(), id: \.element.id) { index, book in
                TintedPanel(book: book) { BookOffer(book: book, category: origins[book.slug]).environment(\.layoutDirection, .rightToLeft) }
                    .scaleEffect(1 - CGFloat(index) * 0.07)
                    .offset(y: CGFloat(index) * -22)
                    .offset(index == 0 ? drag : .zero)
                    .rotationEffect(.degrees(index == 0 ? drag.width / 22 : 0))
                    .allowsHitTesting(index == 0)
                    .accessibilityHidden(index > 0)
            }
        }
        .padding(.top, 44)
        .gesture(
            DragGesture()
                .onChanged { if !isLeaving { drag = $0.translation } }
                .onEnded { end in
                    guard !isLeaving else { return }
                    if abs(end.translation.width) > 90 { answer(end.translation.width > 0) } else { withAnimation(.spring) { drag = .zero } }
                }
        )
    }

    private func thumb(_ symbol: String, _ name: String, _ color: Color, likes: Bool) -> some View {
        Button { answer(likes) } label: {
            Image(systemName: symbol).font(.app(.title)).foregroundStyle(Color.navy).frame(width: 76, height: 76).background(color, in: .circle)
        }
        .buttonStyle(.plain)
        .accessibilityLabel(name)
        .accessibilityIdentifier(likes ? "like" : "pass")
    }

    private func answer(_ likes: Bool) {
        guard !isLeaving, let book = books?.first else { return }
        isLeaving = true
        if likes, !tastes.liked.contains(book.slug) { tastes.liked.append(book.slug) }
        withAnimation(.easeIn(duration: 0.25)) {
            drag = CGSize(width: likes ? 700 : -700, height: drag.height)
        } completion: {
            books?.removeFirst()
            drag = .zero
            isLeaving = false
        }
    }

    private func load() async {
        let picks = await session.server.picks(in: Array(tastes.categories.sorted().prefix(4)))
        let found = picks.map { $0.book }
        for pick in picks { origins[pick.book.slug] = categories.first { $0.id == pick.category } }
        books = Array((found.isEmpty ? popular : found).prefix(8))
    }
}

private struct BookOffer: View {
    let book: Book
    let category: Category?

    var body: some View {
        VStack(spacing: 8) {
            Cover(book).frame(maxWidth: 170).shadow(color: .black.opacity(0.12), radius: 8, y: 4)
            Text(book.title).font(.app(.headline)).foregroundStyle(Color.ink).padding(.top, 10)
            Text(book.author).font(.app(.subheadline)).lineLimit(1)
            Text(book.tagline).font(.app(.subheadline)).foregroundStyle(.secondary).lineLimit(2)
            Label("\(book.minutes.fa) دقیقه", systemImage: "clock").labelStyle(TightLabelStyle()).font(.app(.caption, bold: true)).foregroundStyle(Color.ink)
            if let category {
                Divider().padding(.top, 6)
                Label(category.name, systemImage: category.symbol).font(.app(.subheadline)).foregroundStyle(Color.ink).lineLimit(1)
            }
        }
        .multilineTextAlignment(.center)
        .padding(22)
        .frame(width: 290)
        .accessibilityElement(children: .combine)
    }
}

extension Server {
    /// The favourites of a few categories, one from each in turn.
    func books(in categories: [Int]) async -> [Book] {
        await picks(in: categories).map { $0.book }
    }

    /// The same books, each with the category it was found in.
    func picks(in categories: [Int]) async -> [(book: Book, category: Int)] {
        var lists: [(category: Int, books: [Book])] = []
        for id in categories {
            if let page: BookPage = try? await get("books", ["category": "\(id)"]) { lists.append((id, page.items)) }
        }
        var picks: [(book: Book, category: Int)] = [], known: Set<String> = []
        for place in 0..<(lists.map { $0.books.count }.max() ?? 0) {
            for list in lists where place < list.books.count && known.insert(list.books[place].slug).inserted {
                picks.append((list.books[place], list.category))
            }
        }
        return picks
    }
}
