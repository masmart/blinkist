import SwiftUI

struct HomeView: View {
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router
    @Environment(\.horizontalSizeClass) private var width

    var body: some View {
        Loading(id: session.changes) {
            try await session.server.get("home") as Home
        } content: { home in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 30) {
                    if let daily = home.daily { DailyCard(book: daily).padding(.horizontal) }
                    if !home.reading.isEmpty { continueReading(home.reading) }
                    BookRow(title: "پیشنهاد برای شما", books: home.recommended)
                    if !home.categories.isEmpty { categories(home.categories) }
                    BookRow(title: "پرطرفدارها", books: home.popular, more: BookList(title: "پرطرفدارها"))
                    if !home.collections.isEmpty { collections(home.collections) }
                    BookRow(title: "تازه‌ها", books: home.latest, more: BookList(title: "تازه‌ها", sort: "newest"))
                    if !session.isSignedIn { invitation }
                }
                .padding(.vertical)
            }
        }
        .background(Color.page)
        .navigationTitle("خانه")
    }

    private func continueReading(_ items: [Reading]) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            SectionTitle(title: "ادامهٔ مطالعه")
            ScrollView(.horizontal) {
                LazyHStack(spacing: 14) {
                    ForEach(items) { item in
                        Button { router.read(item.book) } label: {
                            HStack(spacing: 12) {
                                Cover(item.book).frame(width: 72)
                                VStack(alignment: .leading, spacing: 6) {
                                    Text(item.book.title).font(.subheadline.weight(.semibold)).lineLimit(2).multilineTextAlignment(.leading)
                                    Text(partName(item.progress.order)).font(.caption).foregroundStyle(.secondary)
                                    ProgressView(value: Double(item.progress.percent), total: 100)
                                }
                            }
                            .padding(12)
                            .frame(width: 290, alignment: .leading)
                            .background(Color.card, in: .rect(cornerRadius: 16))
                        }
                        .buttonStyle(.plain)
                        .hoverEffect()
                    }
                }
                .padding(.horizontal)
            }
            .scrollIndicators(.hidden)
        }
    }

    private func categories(_ items: [Category]) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            SectionTitle(title: "دسته‌ها")
            ScrollView(.horizontal) {
                LazyHStack(spacing: 10) {
                    ForEach(items) { item in
                        NavigationLink(value: Route.books(.category(item))) {
                            Label(item.name, systemImage: item.symbol)
                                .font(.subheadline)
                                .padding(.horizontal, 14)
                                .frame(minHeight: 44)
                                .background(Color.card, in: .capsule)
                        }
                        .buttonStyle(.plain)
                    }
                }
                .padding(.horizontal)
            }
            .scrollIndicators(.hidden)
        }
    }

    private func collections(_ items: [BookSet]) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            SectionTitle(title: "مجموعه‌ها")
            ScrollView(.horizontal) {
                LazyHStack(alignment: .top, spacing: 14) {
                    ForEach(items) { item in
                        NavigationLink(value: Route.collection(item)) {
                            VStack(alignment: .leading, spacing: 6) {
                                Text(item.name).font(.headline).lineLimit(2).multilineTextAlignment(.leading)
                                Text(item.tagline).font(.subheadline).foregroundStyle(.secondary).lineLimit(2).multilineTextAlignment(.leading)
                                Spacer(minLength: 0)
                                Text("\(item.count.fa) کتاب").font(.caption).foregroundStyle(.secondary)
                            }
                            .padding()
                            .frame(width: 250, height: 140, alignment: .topLeading)
                            .background(Color.card, in: .rect(cornerRadius: 16))
                        }
                        .buttonStyle(.plain)
                    }
                }
                .padding(.horizontal)
            }
            .scrollIndicators(.hidden)
        }
    }

    private var invitation: some View {
        VStack(spacing: 12) {
            Text("کتابخانهٔ خودتان را بسازید").font(.headline)
            Text("با حساب کتابچ جای مطالعه، هایلایت‌ها و کتاب‌های ذخیره‌شده‌تان روی همهٔ دستگاه‌ها می‌ماند.")
                .font(.subheadline).foregroundStyle(.secondary).multilineTextAlignment(.center)
            Button("ورود یا ثبت‌نام") { router.sheet = .signIn }.buttonStyle(MainButtonStyle()).frame(maxWidth: 320)
        }
        .padding(24)
        .frame(maxWidth: .infinity)
        .background(Color.card, in: .rect(cornerRadius: 20))
        .padding(.horizontal)
    }
}

/// The book anyone can read today.
private struct DailyCard: View {
    let book: Book
    @Environment(\.horizontalSizeClass) private var width

    var body: some View {
        NavigationLink(value: Route.book(book)) {
            HStack(spacing: width == .regular ? 28 : 16) {
                Cover(book).frame(width: width == .regular ? 190 : 116)
                VStack(alignment: .leading, spacing: 8) {
                    Text("کتاب رایگان امروز").font(.caption.weight(.semibold)).foregroundStyle(Color.leaf)
                    Text(book.title).font(width == .regular ? .title.bold() : .title3.bold()).lineLimit(3)
                    Text(book.author).font(.subheadline).opacity(0.8).lineLimit(1)
                    if width == .regular { Text(book.tagline).lineLimit(2).opacity(0.9) }
                    Label("\(book.minutes.fa) دقیقه", systemImage: "clock").labelStyle(TightLabelStyle()).font(.caption).opacity(0.8)
                }
                .multilineTextAlignment(.leading)
                Spacer(minLength: 0)
            }
            .foregroundStyle(.white)
            .padding(width == .regular ? 28 : 16)
            .background(Color.navy, in: .rect(cornerRadius: 22))
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("daily")
    }
}
