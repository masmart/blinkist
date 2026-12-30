import SwiftUI

/// One book in one sentence, a screen at a time.
struct ShortsView: View {
    @Environment(Session.self) private var session
    /// Chosen once, so that coming back does not shuffle the cards.
    @State private var books: [Book] = []

    var body: some View {
        Loading {
            if books.isEmpty {
                let home: Home = try await session.server.get("home")
                var known: Set<String> = []
                books = (home.recommended + home.popular + home.latest)
                    .filter { !$0.tagline.isEmpty && known.insert($0.slug).inserted }
                    .shuffled()
            }
            return books
        } content: { books in
            if books.isEmpty {
                ContentUnavailableView("هنوز چیزی اینجا نیست", systemImage: "bolt")
            } else {
                ScrollView {
                    LazyVStack(spacing: 0) {
                        ForEach(books) { book in
                            ShortCard(book: book).containerRelativeFrame([.horizontal, .vertical])
                        }
                    }
                    .scrollTargetLayout()
                }
                .scrollTargetBehavior(.viewAligned)
                .scrollIndicators(.hidden)
                // Off the top edge, the cards end below the bar. Under it, a dark cover
                // makes iOS turn the clock and the title white on a white page.
                .padding(.top, 1)
            }
        }
        .background(Color.page)
        .navigationTitle("کوتاه")
        .navigationBarTitleDisplayMode(.inline)
    }
}

private struct ShortCard: View {
    let book: Book
    @Environment(Session.self) private var session

    var body: some View {
        TintedPanel(book: book) {
            VStack(alignment: .leading, spacing: 20) {
                Spacer(minLength: 0)
                Text(book.tagline)
                    .font(.largeTitle.bold()).foregroundStyle(Color.ink)
                    .minimumScaleFactor(0.5)
                    .lineSpacing(6)
                Spacer(minLength: 0)
                HStack(spacing: 14) {
                    NavigationLink(value: Route.book(book)) {
                        HStack(spacing: 14) {
                            Cover(book).frame(width: 72)
                            VStack(alignment: .leading, spacing: 4) {
                                Text(book.title).font(.headline).foregroundStyle(Color.ink).lineLimit(2)
                                Text(book.author).font(.subheadline).lineLimit(1)
                                Text("\(book.minutes.fa) دقیقه").font(.caption)
                            }
                            .multilineTextAlignment(.leading)
                            Spacer(minLength: 0)
                        }
                        .contentShape(.rect)
                    }
                    .buttonStyle(.plain)
                    .accessibilityIdentifier("short")
                    SaveButton(book: book).font(.title2)
                    ShareLink(item: "\(book.tagline)\n\(book.title)، \(book.author)\n\(session.server.page(of: book).absoluteString)") {
                        Image(systemName: "square.and.arrow.up").font(.title2).foregroundStyle(Color.ink).frame(minWidth: 36, minHeight: 40)
                    }
                    .accessibilityLabel("هم‌رسانی")
                }
            }
            .padding(24)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 10)
        .frame(maxWidth: 720)
    }
}
