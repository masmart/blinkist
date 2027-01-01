import SwiftUI

struct LibraryView: View {
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router
    @Environment(Shelf.self) private var shelf
    @State private var library: Library?
    @State private var problem: Error?
    @State private var namesShelf = false

    var body: some View {
        Group {
            if session.isSignedIn {
                page
            } else {
                ContentUnavailableView {
                    Label("کتابخانهٔ شما", systemImage: "books.vertical").font(.app(.title2, bold: true))
                } description: {
                    Text("برای دیدن کتاب‌های ذخیره‌شده، هایلایت‌ها و جای مطالعه وارد شوید.").font(.app(.subheadline))
                } actions: {
                    Button("ورود یا ثبت‌نام") { router.sheet = .signUp }.buttonStyle(MainButtonStyle()).frame(maxWidth: 280)
                }
            }
        }
        .background(Color.page)
        .navigationTitle("کتابخانه")
    }

    private var page: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 36) {
                progress
                VStack(spacing: 18) {
                    row("ذخیره‌شده", "bookmark", library?.saved.count, .saved)
                    row("دانلودها", "arrow.down.to.line", shelf.copies.count, .copies)
                    row("هایلایت‌ها", "highlighter", library?.highlights, .highlights)
                }
                .padding(.horizontal)
                if let shelves = library?.shelves { self.shelves(shelves) }
            }
            .padding(.top, 12)
            // Room for the gift button.
            .padding(.bottom, 90)
            .frame(maxWidth: 900)
            .frame(maxWidth: .infinity)
        }
        .overlay(alignment: .bottom) { GiftButton() }
        .refreshable { await load() }
        .task(id: session.changes) { await load() }
        .toolbar {
            ToolbarItemGroup(placement: .primaryAction) {
                ReminderButton()
                Button { open(.library(.highlights)) } label: { Label("هایلایت‌ها", systemImage: "highlighter") }
            }
            if library?.shelves != nil {
                ToolbarItem(placement: .primaryAction) {
                    Button { namesShelf = true } label: { Label("قفسهٔ تازه", systemImage: "plus") }
                        .buttonStyle(.borderedProminent)
                        .buttonBorderShape(.circle)
                        .accessibilityIdentifier("new-shelf")
                }
            }
        }
        .modifier(ShelfNaming(isShown: $namesShelf) { made in open(.shelf(made)) })
    }

    private func load() async {
        do {
            library = try await session.server.get("library")
            problem = nil
        } catch is CancellationError {
        } catch {
            problem = error
        }
    }

    private func open(_ route: Route) { router.paths[.library, default: []].append(route) }

    // In progress -------------------------------------------------------------

    private var progress: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .firstTextBaseline) {
                Text("نیمه‌تمام").font(.app(.title2, bold: true)).foregroundStyle(Color.ink).accessibilityAddTraits(.isHeader)
                Spacer()
                NavigationLink("تاریخچه", value: Route.library(.history)).accessibilityIdentifier("history")
            }
            .padding(.horizontal)
            if let items = library?.reading, !items.isEmpty {
                ScrollView(.horizontal) {
                    LazyHStack(spacing: 14) {
                        ForEach(items) { ReadingCard(item: $0).frame(width: 316) }
                    }
                    .padding(.horizontal)
                }
                .scrollIndicators(.hidden)
            } else if library != nil {
                Text("کتابی نیمه‌کاره نیست. از خانه یا جستجو یکی باز کنید.").foregroundStyle(.secondary).padding(.horizontal)
            } else if let problem {
                // Downloads open without a connection, so the rest of the page stays.
                VStack(alignment: .leading, spacing: 10) {
                    Label(problem.localizedDescription, systemImage: "wifi.slash").foregroundStyle(.secondary)
                    Button("تلاش دوباره") { Task { await load() } }
                }
                .padding(.horizontal)
            } else {
                ProgressView().frame(maxWidth: .infinity, minHeight: 96)
            }
        }
    }

    private func row(_ title: String, _ symbol: String, _ count: Int?, _ part: LibraryPart) -> some View {
        NavigationLink(value: Route.library(part)) {
            HStack(spacing: 16) {
                Image(systemName: symbol).font(.app(.title3)).foregroundStyle(Color.ink)
                    .frame(width: 60, height: 60).background(Color.card, in: .rect(cornerRadius: 10))
                VStack(alignment: .leading, spacing: 4) {
                    Text(title).font(.app(.headline)).foregroundStyle(Color.ink)
                    if let count { Text("\(count.fa) مورد").font(.app(.subheadline)).foregroundStyle(.secondary) }
                }
                Spacer()
                Image(systemName: "chevron.forward").font(.app(.title3, bold: true)).foregroundStyle(Color.resting)
            }
            .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("library-\(part)")
    }

    // Shelves -----------------------------------------------------------------

    private func shelves(_ items: [BookShelf]) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .firstTextBaseline) {
                Text("قفسه‌ها").font(.app(.title2, bold: true)).foregroundStyle(Color.ink).accessibilityAddTraits(.isHeader)
                Spacer()
                Button("قفسهٔ تازه") { namesShelf = true }
            }
            if items.isEmpty {
                Button { namesShelf = true } label: {
                    HStack(spacing: 16) {
                        Text("کتاب‌ها را در یک قفسه بچینید و با یک لینک برای دوستانتان بفرستید.")
                            .foregroundStyle(Color.ink).multilineTextAlignment(.leading)
                        Spacer(minLength: 0)
                        CoverPile(books: library?.saved ?? [])
                    }
                    .padding(20)
                    .background(Color.card, in: .rect(cornerRadius: 10))
                }
                .buttonStyle(.plain)
            } else {
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 260), spacing: 14)], spacing: 14) {
                    ForEach(items) { item in
                        NavigationLink(value: Route.shelf(item)) {
                            HStack(spacing: 14) {
                                VStack(alignment: .leading, spacing: 6) {
                                    Text(item.name).font(.app(.headline)).foregroundStyle(Color.ink).lineLimit(2)
                                    Text(item.link == nil ? "\(item.count.fa) کتاب" : "\(item.count.fa) کتاب، با لینک باز است")
                                        .font(.app(.subheadline)).foregroundStyle(.secondary)
                                }
                                .multilineTextAlignment(.leading)
                                Spacer(minLength: 0)
                                CoverPile(books: item.books)
                            }
                            .padding(16)
                            .frame(minHeight: 104)
                            .background(Color.card, in: .rect(cornerRadius: 10))
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
        }
        .padding(.horizontal)
    }
}

/// A book that was begun, with its cover standing on the card's edge.
private struct ReadingCard: View {
    let item: Reading
    @Environment(Router.self) private var router

    var body: some View {
        HStack(spacing: 0) {
            Button { router.read(item.book) } label: {
                HStack(spacing: 16) {
                    ArchedCover(book: item.book).frame(width: 96)
                    VStack(alignment: .leading, spacing: 5) {
                        Text(item.book.title).font(.app(.headline)).foregroundStyle(Color.ink).lineLimit(1)
                        Text(item.book.author).font(.app(.subheadline)).foregroundStyle(.secondary).lineLimit(1)
                        ProgressView(value: Double(item.progress.percent), total: 100).tint(.leaf).padding(.top, 12)
                            .accessibilityLabel("\(item.progress.percent.fa) درصد")
                    }
                }
                .contentShape(.rect)
            }
            .accessibilityIdentifier("continue")
            Button { router.read(item.book, listen: item.book.hasAudio) } label: {
                Image(systemName: item.book.hasAudio ? "play.fill" : "book.fill")
                    .foregroundStyle(Color.page).frame(width: 38, height: 38).background(Color.ink, in: .circle)
                    .frame(width: 62, height: 56).contentShape(.rect)
            }
            .accessibilityLabel(item.book.hasAudio ? "گوش بده" : "بخوان")
            .frame(maxHeight: .infinity, alignment: .bottom)
        }
        .buttonStyle(.plain)
        .frame(height: 100)
        .background(Color.card, in: .rect(cornerRadius: 8))
        .contextMenu { NavigationLink("صفحهٔ کتاب", value: Route.book(item.book)) }
    }
}

/// A few covers, one behind the other.
private struct CoverPile: View {
    let books: [Book]

    var body: some View {
        ZStack {
            if books.isEmpty {
                Image(systemName: "books.vertical").font(.app(.largeTitle)).foregroundStyle(Color.ink.opacity(0.5))
            }
            ForEach(Array((0..<min(3, books.count)).reversed()), id: \.self) { place in
                Cover(books[place]).frame(width: 60)
                    .shadow(color: .black.opacity(0.15), radius: 3, y: 1)
                    .rotationEffect(.degrees(Double(place) * 9))
                    .offset(x: CGFloat(place) * 10)
            }
        }
        .frame(width: 92, height: 72)
        .accessibilityHidden(true)
    }
}

// The pages behind the rows ---------------------------------------------------

struct LibraryPartView: View {
    let part: LibraryPart
    @Environment(Session.self) private var session

    var body: some View {
        Group {
            switch part {
            case .saved:
                Loading(id: session.changes) { try await session.server.get("library") as Library } content: { library in
                    if library.saved.isEmpty {
                        NothingHere("کتابی ذخیره نکرده‌اید", systemImage: "bookmark", description: Text("نشان کنار هر کتاب، آن را اینجا نگه می‌دارد."))
                    } else {
                        ScrollView { BookGrid(books: library.saved).padding(.vertical) }
                    }
                }
            case .history:
                Loading(id: session.changes) { try await session.server.get("library") as Library } content: { HistoryList(library: $0) }
            case .highlights:
                Loading { try await session.server.get("highlights") as [BookHighlights] } content: { HighlightedBooks(groups: $0) }
            case .copies:
                CopyList()
            }
        }
        .background(Color.page)
        .navigationTitle(title)
        .navigationBarTitleDisplayMode(.inline)
    }

    private var title: String {
        switch part {
        case .saved: "ذخیره‌شده"
        case .copies: "دانلودها"
        case .highlights: "هایلایت‌ها"
        case .history: "تاریخچه"
        }
    }
}

private struct HistoryList: View {
    let library: Library
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router
    @State private var problem: String?

    var body: some View {
        if library.reading.isEmpty, library.finished.isEmpty {
            NothingHere("هنوز کتابی نخوانده‌اید", systemImage: "book", description: Text("کتاب‌هایی که باز می‌کنید اینجا می‌مانند."))
        } else {
            List {
                if !library.reading.isEmpty {
                    Section(named: "نیمه‌تمام") {
                        ForEach(library.reading) { item in
                            Button { router.read(item.book) } label: {
                                BookLine(book: item.book, note: partName(item.progress.order), percent: item.progress.percent)
                            }
                            .swipeActions { removal(item.book) }
                            .listRowBackground(Color.page)
                        }
                    }
                }
                if !library.finished.isEmpty {
                    Section(named: "تمام‌شده") {
                        ForEach(library.finished) { book in
                            NavigationLink(value: Route.book(book)) { BookLine(book: book) }
                                .swipeActions { removal(book) }
                                .listRowBackground(Color.page)
                        }
                    }
                }
            }
            .buttonStyle(.plain)
            .listStyle(.plain)
            .scrollContentBackground(.hidden)
            .alert($problem)
        }
    }

    private func removal(_ book: Book) -> some View {
        Button("حذف از فهرست", role: .destructive) {
            Task {
                do {
                    try await session.server.perform("DELETE", "books/\(book.slug)/progress")
                    session.changed()
                } catch { problem = error.localizedDescription }
            }
        }
    }
}

private struct CopyList: View {
    @Environment(Shelf.self) private var shelf
    @Environment(Router.self) private var router

    var body: some View {
        let books = shelf.copies.values.map(\.book).sorted { $0.title.localizedCompare($1.title) == .orderedAscending }
        if books.isEmpty {
            NothingHere("کتابی روی دستگاه نیست", systemImage: "arrow.down.circle", description: Text("با دکمهٔ دانلود در صفحهٔ هر کتاب، متن و صوتش بدون اینترنت هم باز می‌شود."))
        } else {
            List(books) { book in
                Button { router.read(book) } label: {
                    BookLine(book: book, note: shelf.copies[book.slug]?.expires.map { "تا \($0.fa) بدون اینترنت" })
                }
                .buttonStyle(.plain)
                .listRowBackground(Color.page)
                .swipeActions { Button("حذف", role: .destructive) { shelf.remove(book.slug) } }
            }
            .listStyle(.plain)
        }
    }
}

/// A book in a list.
struct BookLine: View {
    let book: Book
    var note: String?
    var percent: Int?

    var body: some View {
        HStack(spacing: 14) {
            Cover(book).frame(width: 64)
            VStack(alignment: .leading, spacing: 6) {
                Text(book.title).font(.app(.headline)).foregroundStyle(Color.ink).lineLimit(2)
                Text(book.author).font(.app(.subheadline)).foregroundStyle(.secondary).lineLimit(1)
                if let note { Text(note).font(.app(.caption)).foregroundStyle(.secondary) }
                if let percent { ProgressView(value: Double(percent), total: 100).tint(.leaf) }
            }
            Spacer(minLength: 0)
        }
        .contentShape(.rect)
    }
}

// Highlights ------------------------------------------------------------------

private struct HighlightedBooks: View {
    let groups: [BookHighlights]

    var body: some View {
        if groups.isEmpty {
            NothingHere("هایلایتی ندارید", systemImage: "highlighter", description: Text("هنگام مطالعه، بخشی از متن را انتخاب کنید و «هایلایت» را بزنید."))
        } else {
            List(groups) { group in
                NavigationLink(value: Route.highlights(group)) {
                    BookLine(book: group.book, note: "\(group.items.count.fa) هایلایت")
                }
                .listRowBackground(Color.page)
                .accessibilityIdentifier("highlighted")
            }
            .listStyle(.plain)
        }
    }
}

/// Everything marked in one book.
struct BookHighlightsView: View {
    @State var group: BookHighlights
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router
    @Environment(\.dismiss) private var dismiss
    @State private var problem: String?

    var body: some View {
        List {
            NavigationLink(value: Route.book(group.book)) { BookLine(book: group.book) }.listRowBackground(Color.page).listRowSeparator(.hidden)
            ForEach(group.items) { item in
                Button { router.read(group.book, order: item.order) } label: {
                    VStack(alignment: .leading, spacing: 10) {
                        Text(item.text).lineSpacing(2).foregroundStyle(Color.ink)
                        if let idea = item.idea { Text(idea).font(.app(.caption)).foregroundStyle(Color.accentColor) }
                    }
                    .padding(16)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Color.sand, in: .rect(cornerRadius: 12))
                }
                .buttonStyle(.plain)
                .listRowBackground(Color.page)
                .listRowSeparator(.hidden)
                .contextMenu {
                    Button("کپی", systemImage: "doc.on.doc") { UIPasteboard.general.string = item.text }
                    ShareLink("هم‌رسانی", item: "«\(item.text)»\n\(group.book.title)، \(group.book.author)")
                }
                .swipeActions { Button("حذف", role: .destructive) { remove(item) } }
            }
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
        .background(Color.page)
        .navigationTitle("هایلایت‌ها")
        .navigationBarTitleDisplayMode(.inline)
        .alert($problem)
    }

    private func remove(_ item: Highlight) {
        Task {
            do {
                try await session.server.perform("DELETE", "highlights/\(item.id)")
                group.items.removeAll { $0.id == item.id }
                if group.items.isEmpty { dismiss() }
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}
