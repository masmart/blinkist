import SwiftUI

struct BookCard: View {
    let book: Book
    var progress: Progress?

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            ArchedCover(book: book)
                .overlay(alignment: .bottom) {
                    if let progress {
                        ProgressView(value: Double(progress.percent), total: 100)
                            .tint(.leaf)
                            .background(.black.opacity(0.35), in: .capsule)
                            .padding(.horizontal, 28)
                            .padding(.bottom, 18)
                    }
                }
            BookWords(book: book)
        }
        .frame(maxHeight: .infinity, alignment: .top)
        .contentShape(.rect)
        .accessibilityElement(children: .combine)
    }
}

/// What a card says under its cover.
struct BookWords: View {
    let book: Book

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(book.title).font(.app(.subheadline, bold: true)).foregroundStyle(Color.ink).lineLimit(2).multilineTextAlignment(.leading)
                .frame(maxWidth: .infinity, alignment: .leading)
                // Room for the bookmark, which BookLink puts here.
                .padding(.trailing, 34)
                .padding(.top, 4)
            Text(book.author).font(.app(.caption)).foregroundStyle(.secondary).lineLimit(1)
            if !book.tagline.isEmpty {
                Text(book.tagline).font(.app(.caption)).foregroundStyle(Color.ink).lineLimit(3).multilineTextAlignment(.leading)
            }
            BookFacts(book: book)
        }
        .fixedSize(horizontal: false, vertical: true)
    }
}

/// Cards side by side, a square picture with words below it. A lazy row is only
/// as high as its first cards, so the words of all of them, unseen, hold it open
/// for the longest. The pictures still load only when they come into view.
struct CardRow<Item: Identifiable, Card: View, Words: View>: View {
    let items: [Item]
    let width: CGFloat
    @ViewBuilder let card: (Item) -> Card
    @ViewBuilder let words: (Item) -> Words

    var body: some View {
        ScrollView(.horizontal) {
            ZStack(alignment: .topLeading) {
                VStack(spacing: 6) {
                    Color.clear.frame(width: width, height: width)
                    ZStack(alignment: .top) {
                        ForEach(items) { words($0).frame(width: width) }
                    }
                }
                .hidden()
                LazyHStack(alignment: .top, spacing: 18) {
                    ForEach(items) { card($0).frame(width: width) }
                }
            }
            .padding(.horizontal)
        }
        .scrollIndicators(.hidden)
    }
}

/// A card that opens its book, with a bookmark or a lock beside the title.
struct BookLink: View {
    let book: Book
    var isFree = false
    @Environment(Session.self) private var session

    private var isLocked: Bool { !isFree && session.user?.canReadAll == false }

    var body: some View {
        NavigationLink(value: Route.book(book)) { BookCard(book: book) }
            .buttonStyle(.plain)
            .overlay(alignment: .top) {
                // As high as the cover, so the mark lands on the title's line.
                Color.clear
                    .aspectRatio(1, contentMode: .fit)
                    .overlay(alignment: .bottomTrailing) {
                        Group {
                            if isLocked {
                                Image(systemName: "lock").foregroundStyle(Color.ink).frame(width: 36, height: 40)
                                    .accessibilityLabel("برای مشترک‌ها")
                                    .allowsHitTesting(false)
                            } else {
                                SaveButton(book: book).frame(width: 36, height: 40)
                            }
                        }
                        .offset(y: 42)
                    }
            }
    }
}

/// Keeps a book in the library, or asks a guest to make an account first.
struct SaveButton: View {
    let book: Book
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router
    @State private var problem: String?
    @State private var isBusy = false

    private var isSaved: Bool { session.saved.contains(book.slug) }

    var body: some View {
        Button {
            guard session.isSignedIn else { router.sheet = .signUp; return }
            guard !isBusy else { return }
            isBusy = true
            Task {
                defer { isBusy = false }
                do { try await session.save(book, !isSaved) } catch { problem = error.localizedDescription }
            }
        } label: {
            Image(systemName: isSaved ? "bookmark.fill" : "bookmark")
                .foregroundStyle(Color.ink)
                .frame(minWidth: 36, minHeight: 40)
                .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .sensoryFeedback(.selection, trigger: isSaved)
        .accessibilityLabel(isSaved ? "برداشتن از کتابخانه" : "ذخیره در کتابخانه")
        .accessibilityValue(book.title)
        .alert($problem)
    }
}

struct Badge: View {
    let title: String
    let symbol: String
    var color = Color.mint

    var body: some View {
        Label(title, systemImage: symbol)
            .labelStyle(TightLabelStyle())
            .font(.app(.caption, bold: true))
            .foregroundStyle(Color.ink)
            .padding(.horizontal, 7)
            .padding(.vertical, 5)
            .background(color, in: .rect(cornerRadius: 4))
            .fixedSize()
    }
}

struct BookFacts: View {
    let book: Book

    var body: some View {
        // The rating is the first to go where a card is narrow.
        ViewThatFits(in: .horizontal) {
            facts(withRating: true)
            facts(withRating: false)
        }
    }

    private func facts(withRating: Bool) -> some View {
        HStack(spacing: 10) {
            Badge(title: "خلاصه", symbol: book.hasAudio ? "headphones" : "text.alignright")
                .accessibilityLabel(book.hasAudio ? "خلاصه، صوت دارد" : "خلاصه")
            Text("\(book.minutes.fa) دقیقه")
            if withRating, let rating = book.rating, book.ratings > 0 {
                Label(rating.fa, systemImage: "star.fill").accessibilityLabel("امتیاز \(rating.fa)")
            }
        }
        .labelStyle(TightLabelStyle())
        .font(.app(.caption))
        .foregroundStyle(.secondary)
        .lineLimit(1)
    }
}

struct TightLabelStyle: LabelStyle {
    func makeBody(configuration: Configuration) -> some View {
        HStack(spacing: 3) { configuration.icon; configuration.title }
    }
}

struct SectionTitle: View {
    let title: String
    var hint: String?
    var more: Route?

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .firstTextBaseline) {
                Text(title).font(.app(.title2, bold: true)).foregroundStyle(Color.ink).accessibilityAddTraits(.isHeader)
                Spacer()
                if let more { NavigationLink("بیشتر", value: more).font(.app(.subheadline)) }
            }
            if let hint { Text(hint).font(.app(.subheadline)).foregroundStyle(Color.ink.opacity(0.8)) }
        }
        .padding(.horizontal)
    }
}

/// A row of books that scrolls sideways.
struct BookRow: View {
    let title: String
    var hint: String?
    let books: [Book]
    var more: BookList?
    @Environment(\.horizontalSizeClass) private var width

    var body: some View {
        if !books.isEmpty {
            VStack(alignment: .leading, spacing: 12) {
                SectionTitle(title: title, hint: hint, more: more.map(Route.books))
                CardRow(items: books, width: width == .regular ? 190 : 168) { BookLink(book: $0) } words: { BookWords(book: $0) }
            }
        }
    }
}

struct BookGrid<Footer: View>: View {
    let books: [Book]
    @ViewBuilder var footer: Footer
    @Environment(\.horizontalSizeClass) private var width

    var body: some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: width == .regular ? 168 : 145), spacing: 16, alignment: .top)], spacing: 22) {
            ForEach(books) { book in
                BookLink(book: book)
            }
            footer
        }
        .padding(.horizontal)
    }
}

extension BookGrid where Footer == EmptyView {
    init(books: [Book]) { self.init(books: books) { EmptyView() } }
}

/// Every book of a category, topic or writer, or the answer to a search.
struct BookListView: View {
    let list: BookList
    var showsTitle = true
    @Environment(Session.self) private var session
    @State private var sort = "relevant"
    @State private var books: [Book] = []
    @State private var collections: [BookSet] = []
    @State private var next: Int? = 1
    @State private var problem: Error?
    @State private var loaded: BookList?

    private var key: BookList { BookList(title: list.title, filter: list.filter, sort: sort) }

    var body: some View {
        Group {
            if let problem, books.isEmpty {
                Problem(error: problem) { await load(from: 1) }
            } else if books.isEmpty, collections.isEmpty, next == nil {
                NothingHere("کتابی پیدا نشد", systemImage: "book.closed")
            } else if books.isEmpty, collections.isEmpty {
                ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                ScrollView {
                    FoundCollections(items: collections).padding(.top)
                    if !collections.isEmpty, !books.isEmpty { SectionTitle(title: "کتاب‌ها").padding(.top, 20) }
                    BookGrid(books: books) {
                        if problem != nil, let next {
                            Button("تلاش دوباره") { Task { await load(from: next) } }.padding()
                        } else if let next {
                            ProgressView().padding().task(id: next) { await load(from: next) }
                        }
                    }
                    .padding(.vertical)
                }
            }
        }
        .background(Color.page)
        .navigationTitle(showsTitle ? list.title : "جستجو")
        .toolbar {
            Menu {
                Picker("ترتیب", selection: $sort) {
                    Text("مرتبط‌ترین").tag("relevant")
                    Text("تازه‌ترین").tag("newest")
                    Text("الفبا").tag("alphabet")
                }
            } label: {
                Label("ترتیب", systemImage: "arrow.up.arrow.down")
            }
        }
        .onAppear { if books.isEmpty { sort = list.sort } }
        .task(id: key) {
            // Coming back from a book must not lose the place in the list.
            if loaded != key { await load(from: 1) }
        }
    }

    private func load(from page: Int) async {
        let key = key
        do {
            // Typing changes the search many times a second.
            if page == 1, !showsTitle { try await Task.sleep(for: .milliseconds(300)) }
            let filter = list.filter.merging(["sort": sort, "page": "\(page)"]) { $1 }
            let answer: BookPage = try await session.server.get("books", filter)
            // The same book can come twice if the list moved between pages.
            let known = page == 1 ? [] : Set(books.map(\.slug))
            books = (page == 1 ? [] : books) + answer.items.filter { !known.contains($0.slug) }
            if page == 1 { collections = answer.collections ?? [] }
            next = answer.next
            loaded = key
            problem = nil
        } catch is CancellationError {
        } catch {
            problem = error
        }
    }
}

struct CollectionView: View {
    let item: BookSet
    @Environment(Session.self) private var session

    var body: some View {
        Loading(id: item) {
            try await session.server.get("collections/\(item.slug)") as BookSetDetails
        } content: { details in
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    VStack(alignment: .leading, spacing: 8) {
                        Text(details.name).font(.app(.title, bold: true))
                        Text(details.tagline).foregroundStyle(.secondary)
                        Text("به انتخاب \(details.curator)").font(.app(.subheadline)).foregroundStyle(.secondary)
                        if !details.description.isEmpty { Text(details.description).lineSpacing(1).padding(.top, 6) }
                    }
                    .frame(maxWidth: 680, alignment: .leading)
                    .padding(.horizontal)
                    BookGrid(books: details.books)
                }
                .padding(.vertical)
            }
        }
        .background(Color.page)
        .navigationBarTitleDisplayMode(.inline)
    }
}
