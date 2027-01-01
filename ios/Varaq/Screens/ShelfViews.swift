import SwiftUI

/// Asks for a name and makes a shelf with it.
struct ShelfNaming: ViewModifier {
    @Binding var isShown: Bool
    let made: (BookShelf) -> Void
    @Environment(Session.self) private var session
    @State private var name = ""
    @State private var problem: String?

    func body(content: Content) -> some View {
        content
            .alert("قفسهٔ تازه", isPresented: $isShown) {
                TextField("نام قفسه", text: $name)
                Button("ساختن") { make() }
                Button("انصراف", role: .cancel) { name = "" }
            } message: {
                Text("مثلاً «برای شروع کار تازه»")
            }
            .background { Color.clear.alert($problem) }
    }

    private func make() {
        let wanted = name
        name = ""
        Task {
            do {
                let shelf: BookShelf = try await session.server.send("POST", "shelves", ["name": wanted])
                session.changed()
                made(shelf)
            } catch { problem = error.localizedDescription }
        }
    }
}

/// A member's own shelf.
struct ShelfView: View {
    @State var shelf: BookShelf
    @Environment(Session.self) private var session
    @Environment(\.dismiss) private var dismiss
    @State private var isLoaded = false
    @State private var name = ""
    @State private var asksName = false
    @State private var asksToDelete = false
    @State private var problem: String?

    var body: some View {
        List {
            sharing.listRowBackground(Color.page).listRowSeparator(.hidden)
            if shelf.books.isEmpty, isLoaded {
                NothingHere("این قفسه خالی است", systemImage: "books.vertical", description: Text("در صفحهٔ هر کتاب، دکمهٔ قفسه را بزنید تا اینجا بیاید."))
                    .listRowBackground(Color.page).listRowSeparator(.hidden)
            }
            ForEach(shelf.books) { book in
                NavigationLink(value: Route.book(book)) { BookLine(book: book, note: "\(book.minutes.fa) دقیقه") }
                    .listRowBackground(Color.page)
                    .swipeActions { Button("برداشتن", role: .destructive) { remove(book) } }
            }
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
        .background(Color.page)
        .navigationTitle(shelf.name)
        .toolbar {
            Menu {
                Button("تغییر نام", systemImage: "pencil") { name = shelf.name; asksName = true }
                if shelf.link != nil {
                    Button("بستن لینک", systemImage: "link.badge.minus") { change(["shared": false]) }
                }
                Button("حذف قفسه", systemImage: "trash", role: .destructive) { asksToDelete = true }
            } label: { Label("تنظیمات قفسه", systemImage: "ellipsis") }
                .accessibilityIdentifier("shelf-menu")
        }
        .alert("نام قفسه", isPresented: $asksName) {
            TextField("نام قفسه", text: $name)
            Button("ذخیره") { change(["name": name]) }
            Button("انصراف", role: .cancel) {}
        }
        .confirmationDialog("این قفسه حذف شود؟ کتاب‌ها در کتابخانه می‌مانند.", isPresented: $asksToDelete, titleVisibility: .visible) {
            Button("حذف قفسه", role: .destructive) { delete() }
            Button("انصراف", role: .cancel) {}
        }
        .background { Color.clear.alert($problem) }
        .refreshable { await load() }
        .task { await load() }
    }

    @ViewBuilder private var sharing: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("\(shelf.count.fa) کتاب").foregroundStyle(.secondary)
            if let link = shelf.link {
                ShareLink(item: link, subject: Text(shelf.name)) { Label("فرستادن لینک قفسه", systemImage: "square.and.arrow.up") }
                    .buttonStyle(MainButtonStyle())
                    .accessibilityIdentifier("send-shelf")
                Text("هر کس لینک را داشته باشد این قفسه را می‌بیند. نام و ایمیل شما نشان داده نمی‌شود.").font(.app(.caption)).foregroundStyle(.secondary)
            } else {
                Button { change(["shared": true]) } label: { Label("گرفتن لینک برای فرستادن", systemImage: "link") }
                    .buttonStyle(SecondButtonStyle())
                    .accessibilityIdentifier("share-shelf")
            }
        }
        .padding(.vertical, 6)
    }

    private func load() async {
        do {
            shelf = try await session.server.get("shelves/\(shelf.id)")
            isLoaded = true
        } catch is CancellationError {
        } catch { problem = error.localizedDescription }
    }

    private func change(_ values: [String: Any]) {
        run {
            shelf = try await session.server.send("PUT", "shelves/\(shelf.id)", values)
            session.changed()
        }
    }

    private func remove(_ book: Book) {
        run {
            try await session.server.perform("DELETE", "shelves/\(shelf.id)/books/\(book.slug)")
            shelf.books.removeAll { $0.slug == book.slug }
            shelf.count = shelf.books.count
            session.changed()
        }
    }

    private func delete() {
        run {
            try await session.server.perform("DELETE", "shelves/\(shelf.id)")
            session.changed()
            dismiss()
        }
    }

    private func run(_ action: @escaping () async throws -> Void) {
        Task {
            do { try await action() } catch { problem = error.localizedDescription }
        }
    }
}

/// Puts one book on shelves and takes it off them.
struct ShelfPicker: View {
    let book: Book
    @Environment(Session.self) private var session
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Loading {
                let shelves: [BookShelf] = try await session.server.get("shelves")
                let holding: [Int] = try await session.server.get("books/\(book.slug)/shelves")
                return Choice(shelves: shelves, holding: Set(holding))
            } content: { choice in
                ShelfChoices(book: book, shelves: choice.shelves, holding: choice.holding)
            }
            .background(Color.page)
            .navigationTitle("گذاشتن در قفسه")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("بستن") { dismiss() }.accessibilityIdentifier("close-shelves") }
            }
        }
        .presentationDetents([.medium, .large])
    }

    private struct Choice {
        var shelves: [BookShelf]
        var holding: Set<Int>
    }
}

private struct ShelfChoices: View {
    let book: Book
    @State var shelves: [BookShelf]
    @State var holding: Set<Int>
    @Environment(Session.self) private var session
    @State private var namesShelf = false
    @State private var problem: String?

    var body: some View {
        List {
            Button { namesShelf = true } label: { Label("قفسهٔ تازه", systemImage: "plus").font(.app(.headline)) }
                .accessibilityIdentifier("add-shelf")
                .listRowBackground(Color.page)
            ForEach(shelves) { shelf in
                let isOn = holding.contains(shelf.id)
                Button { set(shelf, !isOn) } label: {
                    HStack {
                        Text(shelf.name).foregroundStyle(Color.ink)
                        Spacer()
                        Image(systemName: isOn ? "checkmark.circle.fill" : "circle").font(.app(.title3))
                            .foregroundStyle(isOn ? Color.accentColor : Color.resting)
                    }
                    .frame(minHeight: 40)
                    .contentShape(.rect)
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(isOn ? .isSelected : [])
                .listRowBackground(Color.page)
            }
        }
        .listStyle(.plain)
        .modifier(ShelfNaming(isShown: $namesShelf) { made in
            shelves.insert(made, at: 0)
            set(made, true)
        })
        .alert($problem)
    }

    private func set(_ shelf: BookShelf, _ wanted: Bool) {
        change(shelf, wanted)
        Task {
            do {
                try await session.server.perform(wanted ? "PUT" : "DELETE", "shelves/\(shelf.id)/books/\(book.slug)")
                session.changed()
            } catch {
                change(shelf, !wanted)
                problem = error.localizedDescription
            }
        }
    }

    private func change(_ shelf: BookShelf, _ isOn: Bool) {
        if isOn { holding.insert(shelf.id) } else { holding.remove(shelf.id) }
    }
}
