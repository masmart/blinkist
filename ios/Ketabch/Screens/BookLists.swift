import SwiftUI

struct BookCard: View {
    let book: Book
    var progress: Progress?

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Cover(book)
                .overlay(alignment: .bottom) {
                    if let progress {
                        ProgressView(value: Double(progress.percent), total: 100)
                            .tint(.leaf)
                            .background(.black.opacity(0.35), in: .capsule)
                            .padding(10)
                    }
                }
            Text(book.title).font(.subheadline.weight(.semibold)).lineLimit(2).multilineTextAlignment(.leading)
            Text(book.author).font(.caption).foregroundStyle(.secondary).lineLimit(1)
            BookFacts(book: book)
        }
        .frame(maxHeight: .infinity, alignment: .top)
        .contentShape(.rect)
        .accessibilityElement(children: .combine)
    }
}

struct BookFacts: View {
    let book: Book

    var body: some View {
        HStack(spacing: 10) {
            Label("\(book.minutes.fa) دقیقه", systemImage: "clock")
            if book.hasAudio { Image(systemName: "headphones").accessibilityLabel("صوت دارد") }
            if let rating = book.rating, book.ratings > 0 {
                Label(rating.fa, systemImage: "star.fill").accessibilityLabel("امتیاز \(rating.fa)")
            }
        }
        .labelStyle(TightLabelStyle())
        .font(.caption)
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
    var more: Route?

    var body: some View {
        HStack {
            Text(title).font(.title3.bold()).accessibilityAddTraits(.isHeader)
            Spacer()
            if let more { NavigationLink("همه", value: more).font(.subheadline) }
        }
        .padding(.horizontal)
    }
}

/// A row of books that scrolls sideways.
struct BookRow: View {
    let title: String
    let books: [Book]
    var more: BookList?
    @Environment(\.horizontalSizeClass) private var width

    var body: some View {
        if !books.isEmpty {
            VStack(alignment: .leading, spacing: 12) {
                SectionTitle(title: title, more: more.map(Route.books))
                ScrollView(.horizontal) {
                    LazyHStack(alignment: .top, spacing: 14) {
                        ForEach(books) { book in
                            NavigationLink(value: Route.book(book)) {
                                BookCard(book: book).frame(width: width == .regular ? 176 : 146)
                            }
                            .buttonStyle(.plain)
                        }
                    }
                    .padding(.horizontal)
                }
                .scrollIndicators(.hidden)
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
                NavigationLink(value: Route.book(book)) { BookCard(book: book) }.buttonStyle(.plain)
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
    @State private var next: Int? = 1
    @State private var problem: Error?
    @State private var loaded: BookList?

    private var key: BookList { BookList(title: list.title, filter: list.filter, sort: sort) }

    var body: some View {
        Group {
            if let problem, books.isEmpty {
                Problem(error: problem) { await load(from: 1) }
            } else if books.isEmpty, next == nil {
                ContentUnavailableView("کتابی پیدا نشد", systemImage: "book.closed")
            } else if books.isEmpty {
                ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                ScrollView {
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
                        Text(details.name).font(.title.bold())
                        Text(details.tagline).foregroundStyle(.secondary)
                        Text("به انتخاب \(details.curator)").font(.subheadline).foregroundStyle(.secondary)
                        if !details.description.isEmpty { Text(details.description).lineSpacing(5).padding(.top, 6) }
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
