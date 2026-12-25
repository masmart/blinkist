import SwiftUI

struct LibraryView: View {
    enum Part: String, CaseIterable {
        case reading = "نیمه‌تمام", saved = "ذخیره‌شده", finished = "تمام‌شده", copies = "دانلودها", highlights = "هایلایت‌ها"
    }

    @Environment(Session.self) private var session
    @Environment(Router.self) private var router
    @Environment(Shelf.self) private var shelf
    @State private var part = Part.reading

    var body: some View {
        Group {
            if session.isSignedIn {
                VStack(spacing: 0) {
                    ScrollView(.horizontal) {
                        HStack(spacing: 8) {
                            ForEach(Part.allCases, id: \.self) { item in
                                Button { part = item } label: { Chip(title: item.rawValue, isOn: part == item) }
                                    .buttonStyle(.plain)
                                    .accessibilityAddTraits(part == item ? .isSelected : [])
                            }
                        }
                        .padding(.horizontal)
                        .padding(.vertical, 8)
                    }
                    .scrollIndicators(.hidden)
                    content.frame(maxWidth: .infinity, maxHeight: .infinity)
                }
            } else {
                ContentUnavailableView {
                    Label("کتابخانهٔ شما", systemImage: "books.vertical")
                } description: {
                    Text("برای دیدن کتاب‌های ذخیره‌شده، هایلایت‌ها و جای مطالعه وارد شوید.")
                } actions: {
                    Button("ورود یا ثبت‌نام") { router.sheet = .signUp }.buttonStyle(MainButtonStyle()).frame(maxWidth: 280)
                }
            }
        }
        .background(Color.page)
        .navigationTitle("کتابخانه")
    }

    @ViewBuilder private var content: some View {
        switch part {
        case .copies:
            copies
        case .highlights:
            Loading { try await session.server.get("highlights") as [BookHighlights] } content: { HighlightList(groups: $0) }
        case .reading, .saved, .finished:
            // One request answers all three, so changing between them is instant.
            Loading(id: session.changes) { try await session.server.get("library") as Library } content: { library in
                switch part {
                case .saved: grid(library.saved, empty: "کتابی ذخیره نکرده‌اید", hint: "نشان کنار هر کتاب، آن را اینجا نگه می‌دارد.")
                case .finished: grid(library.finished, empty: "هنوز کتابی تمام نکرده‌اید", hint: "کتاب‌هایی که تا آخر بخوانید اینجا می‌آیند.")
                default: reading(library.reading)
                }
            }
        }
    }

    @ViewBuilder private func grid(_ books: [Book], empty: String, hint: String) -> some View {
        if books.isEmpty {
            ContentUnavailableView(empty, systemImage: "books.vertical", description: Text(hint))
        } else {
            ScrollView { BookGrid(books: books).padding(.vertical) }
        }
    }

    @ViewBuilder private func reading(_ items: [Reading]) -> some View {
        if items.isEmpty {
            ContentUnavailableView("کتاب نیمه‌تمامی ندارید", systemImage: "book", description: Text("از خانه یا جستجو یک کتاب باز کنید."))
        } else {
            List(items) { item in
                Button { router.read(item.book) } label: {
                    HStack(spacing: 14) {
                        Cover(item.book).frame(width: 64)
                        VStack(alignment: .leading, spacing: 6) {
                            Text(item.book.title).font(.headline).lineLimit(2)
                            Text(verbatim: "\(item.book.author)، \(partName(item.progress.order))").font(.caption).foregroundStyle(.secondary)
                            ProgressView(value: Double(item.progress.percent), total: 100)
                        }
                    }
                }
                .buttonStyle(.plain)
                .listRowBackground(Color.page)
                .contextMenu { NavigationLink("صفحهٔ کتاب", value: Route.book(item.book)) }
                .swipeActions {
                    Button("حذف از فهرست", role: .destructive) {
                        Task {
                            try? await session.server.perform("DELETE", "books/\(item.book.slug)/progress")
                            session.changed()
                        }
                    }
                }
            }
            .listStyle(.plain)
        }
    }

    @ViewBuilder private var copies: some View {
        let books = shelf.copies.values.map(\.book).sorted { $0.title.localizedCompare($1.title) == .orderedAscending }
        if books.isEmpty {
            ContentUnavailableView("کتابی روی دستگاه نیست", systemImage: "arrow.down.circle", description: Text("با دکمهٔ دانلود در صفحهٔ هر کتاب، متن و صوتش بدون اینترنت هم باز می‌شود."))
        } else {
            List(books) { book in
                Button { router.read(book) } label: {
                    HStack(spacing: 14) {
                        Cover(book).frame(width: 64)
                        VStack(alignment: .leading, spacing: 6) {
                            Text(book.title).font(.headline).lineLimit(2)
                            Text(book.author).font(.caption).foregroundStyle(.secondary)
                            if let end = shelf.copies[book.slug]?.expires {
                                Text("تا \(end.fa) بدون اینترنت").font(.caption).foregroundStyle(.secondary)
                            }
                        }
                    }
                }
                .buttonStyle(.plain)
                .listRowBackground(Color.page)
                .swipeActions { Button("حذف", role: .destructive) { shelf.remove(book.slug) } }
            }
            .listStyle(.plain)
        }
    }
}

private struct HighlightList: View {
    @State var groups: [BookHighlights]
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router
    @State private var problem: String?

    var body: some View {
        if groups.isEmpty {
            ContentUnavailableView("هایلایتی ندارید", systemImage: "highlighter", description: Text("هنگام مطالعه، بخشی از متن را انتخاب کنید و «هایلایت» را بزنید."))
        } else {
            List {
                ForEach(groups) { group in
                    Section(group.book.title) {
                        ForEach(group.items) { item in
                            Button { router.read(group.book, order: item.order) } label: {
                                VStack(alignment: .leading, spacing: 6) {
                                    Text(item.text).lineSpacing(5)
                                    if let idea = item.idea { Text(idea).font(.caption).foregroundStyle(.secondary) }
                                }
                                .padding(.vertical, 4)
                            }
                            .buttonStyle(.plain)
                            .listRowBackground(Color.page)
                            .contextMenu {
                                Button("کپی", systemImage: "doc.on.doc") { UIPasteboard.general.string = item.text }
                                ShareLink("هم‌رسانی", item: "«\(item.text)»\n\(group.book.title)، \(group.book.author)")
                            }
                            .swipeActions { Button("حذف", role: .destructive) { remove(item) } }
                        }
                    }
                }
            }
            .listStyle(.plain)
            .alert($problem)
        }
    }

    private func remove(_ item: Highlight) {
        Task {
            do {
                try await session.server.perform("DELETE", "highlights/\(item.id)")
                for index in groups.indices { groups[index].items.removeAll { $0.id == item.id } }
                groups.removeAll { $0.items.isEmpty }
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}
