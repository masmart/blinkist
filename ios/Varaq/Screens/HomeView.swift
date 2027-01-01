import SwiftUI

struct HomeView: View {
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router
    @Environment(Tastes.self) private var tastes
    @Environment(\.horizontalSizeClass) private var width
    @AppStorage("hidesInvitation") private var hidesInvitation = false

    var body: some View {
        Loading(id: session.changes) {
            var home: Home = try await session.server.get("home")
            // The server knows the tastes of members only.
            if !session.isSignedIn, !tastes.categories.isEmpty {
                home.recommended = Array(await session.server.books(in: Array(tastes.categories.sorted().prefix(4))).prefix(20))
            }
            return home
        } content: { home in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 40) {
                    if !session.isSignedIn, !hidesInvitation { invitation }
                    if let daily = home.daily { DailyBook(book: daily, until: home.dailyUntil) }
                    if !home.reading.isEmpty { continueReading(home.reading) }
                    BookRow(title: "برای شما", hint: "با توجه به علاقه‌هایتان، فکر می‌کنیم این‌ها را بپسندید.", books: home.recommended)
                    BookRow(title: "پرطرفدارها", hint: "کتاب‌هایی که دیگران بیشتر پسندیده‌اند", books: home.popular, more: BookList(title: "پرطرفدارها"))
                    if !home.categories.isEmpty { categories(home.categories) }
                    if !home.collections.isEmpty { collections(home.collections) }
                    BookRow(title: "تازه‌ها", hint: "آخرین کتاب‌هایی که اضافه شده‌اند", books: home.latest, more: BookList(title: "تازه‌ها", sort: "newest"))
                }
                .padding(.top)
                // Room for the gift button over the last row.
                .padding(.bottom, 90)
            }
            .overlay(alignment: .bottom) { GiftButton(guestDays: home.trialDays ?? 0) }
        }
        .background(Color.page)
        .navigationTitle("خانه")
        .toolbar {
            Button {
                if width == .regular { router.place = .account } else { router.paths[.home, default: []].append(.account) }
            } label: { Label("حساب و تنظیمات", systemImage: "gearshape") }
                .accessibilityIdentifier("settings")
        }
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
                                    Text(item.book.title).font(.app(.subheadline, bold: true)).lineLimit(2).multilineTextAlignment(.leading)
                                    Text(partName(item.progress.order)).font(.app(.caption)).foregroundStyle(.secondary)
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
                                .font(.app(.subheadline))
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
            SectionTitle(title: "مجموعه‌ها", hint: "کتاب‌هایی که کنار هم معنا پیدا می‌کنند")
            CollectionRow(items: items, width: width == .regular ? 200 : 176)
        }
    }

    private var invitation: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 6) {
                    Text("کتابخانهٔ خودتان را بسازید").font(.app(.title3, bold: true)).foregroundStyle(Color.ink)
                    Text("با حساب ورق جای مطالعه، هایلایت‌ها و کتاب‌های ذخیره‌شده‌تان روی همهٔ دستگاه‌ها می‌ماند.").font(.app(.subheadline))
                }
                Spacer(minLength: 0)
                Button { withAnimation { hidesInvitation = true } } label: { Image(systemName: "xmark").frame(width: 44, height: 44) }
                    .foregroundStyle(Color.ink)
                    .accessibilityLabel("بستن")
            }
            Button { router.sheet = .signUp } label: {
                HStack { Text("ساختن حساب"); Image(systemName: "chevron.forward") }.font(.app(.headline))
            }
        }
        .padding(20)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.sky, in: .rect(cornerRadius: 10))
        .padding(.horizontal)
    }
}

/// Offers the free days, as long as there are any.
struct GiftButton: View {
    var guestDays = 0
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router

    var body: some View {
        if (session.user?.trialDays ?? guestDays) > 0 {
            Button { router.sheet = .journey } label: {
                Label("هدیهٔ شما", systemImage: "gift")
                    .font(.app(.headline)).foregroundStyle(Color.navy)
                    .padding(.horizontal, 24).frame(minHeight: 54)
                    .background(Color.leaf, in: .capsule)
                    .shadow(color: .black.opacity(0.2), radius: 8, y: 3)
            }
            .buttonStyle(.plain)
            .padding(.bottom, 14)
            .accessibilityIdentifier("gift")
        }
    }
}

/// Turns the daily reminder of the free book on and off.
struct ReminderButton: View {
    @Environment(Reminder.self) private var reminder
    @State private var problem: String?

    var body: some View {
        Button {
            if reminder.isOn { reminder.turnOff() } else { Task { if !(await reminder.turnOn()) { problem = Reminder.refused } } }
        } label: {
            Label(reminder.isOn ? "خاموش کردن یادآوری هر روز" : "یادآوری هر روز", systemImage: reminder.isOn ? "bell.fill" : "bell")
        }
        .labelStyle(.iconOnly)
        .alert($problem)
    }
}

/// The book anyone can read today.
private struct DailyBook: View {
    let book: Book
    let until: Date?
    @Environment(Session.self) private var session

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 4) {
                    Text("کتاب رایگان امروز").font(.app(.title2, bold: true)).foregroundStyle(Color.ink).accessibilityAddTraits(.isHeader)
                    Text("هر روز یک کتاب، باز برای همه").font(.app(.subheadline)).foregroundStyle(Color.ink.opacity(0.8))
                    if let until { countdown(until) }
                }
                Spacer()
                ReminderButton().font(.app(.title3)).frame(width: 44, height: 44)
            }
            NavigationLink(value: Route.book(book)) {
                VStack(alignment: .leading, spacing: 14) {
                    TintedPanel(book: book) {
                        Cover(book).frame(width: 190).shadow(color: .black.opacity(0.12), radius: 8, y: 4)
                            .padding(.vertical, 20)
                            .frame(maxWidth: .infinity)
                            .background(alignment: .bottom) { Arch().fill(Color.page.opacity(0.35)).frame(width: 290, height: 145) }
                    }
                    VStack(alignment: .leading, spacing: 5) {
                        Text(book.title).font(.app(.headline)).foregroundStyle(Color.ink)
                        Text(book.author).font(.app(.subheadline)).foregroundStyle(.secondary)
                        Text(book.tagline).font(.app(.subheadline)).foregroundStyle(Color.ink)
                    }
                    .multilineTextAlignment(.leading)
                    .padding(.trailing, 48)
                }
                .contentShape(.rect)
            }
            .buttonStyle(.plain)
            .accessibilityIdentifier("daily")
            .overlay(alignment: .bottomTrailing) {
                ShareLink(item: session.server.page(of: book), subject: Text(book.title)) {
                    Image(systemName: "square.and.arrow.up").font(.app(.title3)).foregroundStyle(Color.ink).frame(width: 44, height: 44)
                }
                .accessibilityLabel("هم‌رسانی")
            }
        }
        .padding(.horizontal)
    }

    private func countdown(_ end: Date) -> some View {
        TimelineView(.periodic(from: .now, by: 1)) { now in
            let left = end.timeIntervalSince(now.date)
            if left > 0 {
                Label { Text(verbatim: "رایگان، \(left.clock) مانده").monospacedDigit() } icon: { Image(systemName: "clock") }
                    .font(.app(.subheadline, bold: true))
                    .foregroundStyle(Color.ink)
                    .padding(.top, 2)
            }
        }
    }
}

/// A pile of books under one name. Its picture has a frame of its own.
struct CollectionCard: View {
    let item: BookSet

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            // Always a whole square, however long the words are.
            Cover(address: item.cover, title: item.name).fixedSize(horizontal: false, vertical: true)
            CollectionWords(item: item)
        }
        .frame(maxHeight: .infinity, alignment: .top)
        .contentShape(.rect)
        .accessibilityElement(children: .combine)
    }
}

struct CollectionRow: View {
    let items: [BookSet]
    let width: CGFloat

    var body: some View {
        CardRow(items: items, width: width) { item in
            NavigationLink(value: Route.collection(item)) { CollectionCard(item: item) }.buttonStyle(.plain)
        } words: { CollectionWords(item: $0) }
    }
}

private struct CollectionWords: View {
    let item: BookSet

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(item.name).font(.app(.subheadline, bold: true)).foregroundStyle(Color.ink).lineLimit(2).padding(.top, 4)
            Text(item.tagline).font(.app(.caption)).foregroundStyle(.secondary).lineLimit(3)
            HStack {
                Badge(title: "مجموعه", symbol: "square.stack", color: .sky)
                Text("\(item.count.fa) کتاب").font(.app(.caption)).foregroundStyle(.secondary)
            }
        }
        .multilineTextAlignment(.leading)
        .fixedSize(horizontal: false, vertical: true)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}
