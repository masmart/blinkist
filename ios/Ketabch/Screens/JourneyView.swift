import SwiftUI

/// What an account opens. Nothing is sold here: Apple allows that only
/// through its own purchases, so there is no price and no link to one.
struct JourneyView: View {
    /// Length of the free trial, or 0 when there is none.
    let days: Int
    let signUp: () -> Void
    let close: () -> Void
    @Environment(Session.self) private var session

    private let points = [
        "چکیدهٔ کتاب‌های غیرداستانی به فارسی", "خواندن یا شنیدن هر کتاب در چند دقیقه",
        "دانلود برای وقتی که اینترنت ندارید", "پیشنهاد کتاب از روی علاقه‌های شما",
    ]

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Spacer()
                Button(action: close) {
                    Image(systemName: "xmark").font(.headline).foregroundStyle(Color.ink)
                        .frame(width: 46, height: 46).background(Color.card, in: .circle)
                }
                .accessibilityLabel("بستن")
                .accessibilityIdentifier("close-journey")
            }
            .padding(.horizontal, 20)
            .padding(.top, 12)
            ScrollView {
                VStack(alignment: .leading, spacing: 26) {
                    VStack(alignment: .leading, spacing: 14) {
                        Text("مسیر رشد شما از اینجا شروع می‌شود").font(.title.bold()).foregroundStyle(Color.ink).accessibilityAddTraits(.isHeader)
                        Capsule().fill(Color.leaf).frame(width: 54, height: 4)
                    }
                    VStack(alignment: .leading, spacing: 18) {
                        ForEach(points, id: \.self) { point in
                            HStack(spacing: 14) {
                                Image(systemName: "checkmark").fontWeight(.semibold).foregroundStyle(Color.ink).accessibilityHidden(true)
                                Text(point)
                            }
                        }
                    }
                    if days > 0 {
                        VStack(alignment: .leading, spacing: 8) {
                            Text("\(days.fa) روز رایگان").font(.title3.bold()).foregroundStyle(Color.ink)
                            Text("همهٔ کتاب‌ها باز می‌شوند. کارت بانکی نمی‌خواهد و خودش تمام می‌شود.").font(.subheadline).foregroundStyle(.secondary)
                        }
                        .padding(18)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .overlay { RoundedRectangle(cornerRadius: 6).stroke(Color.accentColor, lineWidth: 2) }
                        .overlay(alignment: .topTrailing) {
                            Text("هدیهٔ شما").font(.caption.bold()).foregroundStyle(Color.page)
                                .padding(.horizontal, 10).padding(.vertical, 5)
                                .background(Color.accentColor, in: .rect(cornerRadius: 4))
                                .offset(x: 0, y: -14)
                                .padding(.trailing, 16)
                        }
                    }
                }
                .padding(24)
                .frame(maxWidth: 560)
                .frame(maxWidth: .infinity)
            }
            Divider()
            VStack(spacing: 12) {
                if let user = session.user {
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
                Text("[قوانین استفاده](\(session.server.site.absoluteString)/terms) و [حریم خصوصی](\(session.server.site.absoluteString)/privacy)")
                    .font(.footnote)
            }
            .padding(20)
            .frame(maxWidth: 560)
        }
        .background(Color.page)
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
            signUp: { router.sheet = .signUp }, close: { router.sheet = nil }
        )
        .task { if !session.isSignedIn { home = try? await session.server.get("home") } }
        // The trial has started: everything is open now.
        .onChange(of: session.user?.canReadAll) { _, open in if open == true { router.sheet = nil } }
    }
}
