import SwiftUI

/// What an account opens. Nothing is sold here: Apple allows that only
/// through its own purchases, so there is no price and no link to one.
struct JourneyView: View {
    /// Length of the free trial, or 0 when there is none.
    let days: Int
    /// The day of the trial on which a letter goes out, if one does.
    let reminder: Int?
    let signUp: () -> Void
    let close: () -> Void
    @Environment(Session.self) private var session
    /// Everything for a while, or only the free book of each day.
    @State private var wantsAll = true
    @State private var isExplaining = false

    private let points = [
        "چکیدهٔ کتاب‌های غیرداستانی به فارسی", "خواندن یا شنیدن هر کتاب در چند دقیقه",
        "دانلود برای وقتی که اینترنت ندارید", "پیشنهاد کتاب از روی علاقه‌های شما",
    ]

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                if isExplaining {
                    Button { withAnimation { isExplaining = false } } label: {
                        Image(systemName: "chevron.backward").font(.app(.headline)).foregroundStyle(Color.ink)
                            .frame(width: 46, height: 46).background(Color.card, in: .circle)
                    }
                    .accessibilityLabel("بازگشت")
                }
                Spacer()
                Button(action: close) {
                    Image(systemName: "xmark").font(.app(.headline)).foregroundStyle(Color.ink)
                        .frame(width: 46, height: 46).background(Color.card, in: .circle)
                }
                .accessibilityLabel("بستن")
                .accessibilityIdentifier("close-journey")
            }
            .padding(.horizontal, 20)
            .padding(.top, 12)
            ScrollView {
                Group { if isExplaining { explanation } else { offer } }
                    .padding(24)
                    .frame(maxWidth: 560)
                    .frame(maxWidth: .infinity)
            }
            .id(isExplaining)
            Divider()
            VStack(spacing: 12) {
                if days > 0, !isExplaining {
                    Button("ادامه") {
                        if wantsAll { withAnimation { isExplaining = true } } else { close() }
                    }
                    .buttonStyle(MainButtonStyle())
                    .accessibilityIdentifier("journey-continue")
                } else if let user = session.user {
                    if user.needsVerification {
                        VerifyCard(user: user)
                    } else if user.trialDays > 0 {
                        TrialButton(days: user.trialDays)
                    } else {
                        Text(user.canReadAll ? "دسترسی کامل دارید." : "این حساب اشتراک فعالی ندارد. کتاب رایگان هر روز برایتان باز است.")
                            .multilineTextAlignment(.center)
                        Button("باشه", action: close).buttonStyle(MainButtonStyle())
                    }
                } else {
                    Button("ساختن حساب رایگان", action: signUp).buttonStyle(MainButtonStyle()).accessibilityIdentifier("journey-sign-up")
                }
                if days > 0 {
                    Label("کارت بانکی نمی‌خواهد و خودش تمام می‌شود.", systemImage: "checkmark.shield").font(.app(.subheadline)).foregroundStyle(Color.ink)
                }
                Text("[قوانین استفاده](\(session.server.site.absoluteString)/terms) و [حریم خصوصی](\(session.server.site.absoluteString)/privacy)")
                    .font(.app(.footnote))
            }
            .padding(20)
            .frame(maxWidth: 560)
        }
        .background(Color.page)
    }

    private func heading(_ title: Text) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            title.font(.app(.title, bold: true)).foregroundStyle(Color.ink).accessibilityAddTraits(.isHeader)
            Capsule().fill(Color.leaf).frame(width: 54, height: 4)
        }
    }

    // What there is to choose --------------------------------------------------

    private var offer: some View {
        VStack(alignment: .leading, spacing: 30) {
            heading(Text("مسیر رشد شما از اینجا شروع می‌شود"))
            VStack(alignment: .leading, spacing: 18) {
                ForEach(points, id: \.self) { point in
                    HStack(spacing: 14) {
                        Image(systemName: "checkmark").fontWeight(.semibold).foregroundStyle(Color.ink).accessibilityHidden(true)
                        Text(point)
                    }
                }
            }
            if days > 0 {
                VStack(spacing: 18) {
                    choice("دسترسی کامل", "همهٔ کتاب‌ها، متن و صدا", "\(days.fa) روز رایگان", all: true)
                        .overlay(alignment: .topTrailing) {
                            Text("هدیهٔ شما").font(.app(.caption, bold: true)).foregroundStyle(Color.page)
                                .padding(.horizontal, 10).padding(.vertical, 5)
                                .background(Color.accentColor, in: .rect(cornerRadius: 4))
                                .offset(y: -14)
                                .padding(.trailing, 16)
                                .accessibilityHidden(true)
                        }
                    choice("کتاب روز", "هر روز یک کتاب", "همیشه رایگان", all: false)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func choice(_ title: String, _ detail: String, _ price: String, all: Bool) -> some View {
        Button { wantsAll = all } label: {
            HStack(alignment: .bottom) {
                VStack(alignment: .leading, spacing: 8) {
                    Text(title).font(.app(.headline)).foregroundStyle(Color.ink)
                    Text(detail).font(.app(.subheadline)).foregroundStyle(.secondary)
                }
                Spacer(minLength: 8)
                Text(price).font(.app(.headline)).foregroundStyle(Color.accentColor)
            }
            .multilineTextAlignment(.leading)
            .padding(18)
            .background(Color.page, in: .rect(cornerRadius: 6))
            .overlay {
                RoundedRectangle(cornerRadius: 6)
                    .stroke(wantsAll == all ? Color.accentColor : Color.resting, lineWidth: wantsAll == all ? 2 : 1)
            }
            .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(wantsAll == all ? .isSelected : [])
        .accessibilityIdentifier(all ? "choose-all" : "choose-daily")
    }

    // How the trial goes -------------------------------------------------------

    private var explanation: some View {
        VStack(alignment: .leading, spacing: 26) {
            heading(Text("ورق را \(Text("\(days.fa) روز رایگان").foregroundStyle(Color.accentColor)) امتحان کنید."))
            Text("دورهٔ رایگان چطور پیش می‌رود:").font(.app(.headline)).foregroundStyle(Color.ink)
            VStack(alignment: .leading, spacing: 10) {
                step("✅", "امروز، شروع دورهٔ رایگان", "\(days.fa) روز به همهٔ کتاب‌ها دسترسی دارید.", filled: 0.5)
                if let reminder, reminder < days {
                    step("✉️", "\(day(reminder))، یادآوری با ایمیل", "خبرتان می‌کنیم که دوره رو به پایان است.", filled: 0)
                }
                step("❤️", "\(day(days))، پایان دوره", "خودش تمام می‌شود و چیزی نمی‌پردازید. کتاب رایگان هر روز همچنان باز است.", filled: nil)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func day(_ number: Int) -> String {
        (Calendar.current.date(byAdding: .day, value: number, to: .now) ?? .now).fa
    }

    /// `filled` is the part of the line below that is behind us; the last step has no line.
    private func step(_ sign: String, _ title: String, _ detail: String, filled: Double?) -> some View {
        HStack(alignment: .top, spacing: 14) {
            VStack(spacing: 8) {
                Text(verbatim: sign).font(.app(.title2))
                if let filled {
                    Capsule().fill(Color.resting.opacity(0.5)).frame(width: 4, height: 40)
                        .overlay(alignment: .top) { Capsule().fill(Color.leaf).frame(width: 4, height: 40 * filled) }
                }
            }
            .frame(width: 34)
            .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 8) {
                Text(title).font(.app(.title3, bold: true)).foregroundStyle(Color.ink)
                Text(detail).foregroundStyle(.secondary)
            }
            .fixedSize(horizontal: false, vertical: true)
            .padding(.top, 3)
        }
        .accessibilityElement(children: .combine)
    }
}

/// The same page over the app, for a guest or a member without access.
struct JourneySheet: View {
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router
    @State private var home: Home?

    var body: some View {
        JourneyView(
            days: session.user?.trialDays ?? home?.trialDays ?? 0,
            reminder: session.user?.trialReminder ?? home?.trialReminder,
            signUp: { router.sheet = .signUp }, close: { router.sheet = nil }
        )
        .task { if !session.isSignedIn { home = try? await session.server.get("home") } }
        // The trial has started: everything is open now.
        .onChange(of: session.user?.canReadAll) { _, open in if open == true { router.sheet = nil } }
    }
}
