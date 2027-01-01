import SwiftUI

struct AccountView: View {
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router
    @Environment(Shelf.self) private var shelf
    @Environment(Reminder.self) private var reminder
    @State private var name = ""
    @State private var problem: String?
    @State private var asksToSignOut = false
    @State private var asksToClear = false
    @State private var links: [SocialLink] = []
    @State private var countsUsage = Usage.isOn

    var body: some View {
        Form {
            if let user = session.user { member(user) } else { guest }
            Section {
                Toggle(isOn: Binding { reminder.isOn } set: { on in
                    if on {
                        Task { if !(await reminder.turnOn()) { problem = Reminder.refused } }
                    } else {
                        reminder.turnOff()
                    }
                }) { Label("یادآوری کتاب رایگان، هر روز ساعت ۹", systemImage: "bell") }
            }
            Section {
                Toggle(isOn: $countsUsage) { Label("آمار استفاده", systemImage: "chart.bar") }
                    .accessibilityIdentifier("usage")
                    .onChange(of: countsUsage) { _, on in Usage.isOn = on }
            } footer: {
                Text("با ابزارهای گوگل می‌بینیم کدام صفحه‌های اپ باز می‌شوند تا بهترشان کنیم.").font(.app(.footnote))
            }
            Section(named: "ورق") {
                Link(destination: session.server.site.appending(path: "terms")) { Label("قوانین استفاده", systemImage: "doc.text") }
                Link(destination: session.server.site.appending(path: "privacy")) { Label("حریم خصوصی", systemImage: "hand.raised") }
                Link(destination: session.server.site.appending(path: "contact")) { Label("تماس با ما", systemImage: "envelope") }
                ForEach(links) { item in Link(destination: item.url) { Label(item.name, systemImage: "link") } }
                LabeledContent("نسخه", value: Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "")
            }
        }
        .navigationTitle("حساب")
        .alert($problem)
        .task { await session.refresh() }
        .task { links = (try? await session.server.get("links")) ?? links }
    }

    private var guest: some View {
        Section {
            VStack(spacing: 14) {
                Image(systemName: "person.crop.circle").font(.system(size: 48)).foregroundStyle(.secondary)
                Text("جای مطالعه و هایلایت‌هایتان را روی همهٔ دستگاه‌ها داشته باشید.").multilineTextAlignment(.center).foregroundStyle(.secondary)
                Button("ورود یا ثبت‌نام") { router.sheet = .signIn }.buttonStyle(MainButtonStyle()).accessibilityIdentifier("open-sign-in")
            }
            .frame(maxWidth: .infinity)
            .padding(.vertical, 8)
        }
    }

    @ViewBuilder private func member(_ user: User) -> some View {
        if user.needsVerification { Section { VerifyCard(user: user) } }
        Section(named: "مشخصات") {
            LabeledContent("ایمیل") { Text(user.email).environment(\.layoutDirection, .leftToRight) }
            HStack {
                Text("نام")
                TextField("نام شما", text: $name)
                    .multilineTextAlignment(.trailing)
                    .textContentType(.name)
                    .submitLabel(.done)
                    .onSubmit { rename() }
            }
            .onAppear { name = user.name }
            Button { router.sheet = .interests } label: { Label("علاقه‌مندی‌ها", systemImage: "heart") }
            NavigationLink { PasswordView() } label: { Label("تغییر رمز عبور", systemImage: "key") }
        }
        if user.subscriptionRequired {
            Section(named: "اشتراک") {
                if let end = user.accessUntil {
                    LabeledContent("فعال تا", value: end.fa)
                } else {
                    Text(user.canReadAll ? "دسترسی کامل دارید." : "اشتراک فعالی ندارید. کتاب رایگان هر روز برایتان باز است.").foregroundStyle(.secondary)
                    if user.trialDays > 0, !user.needsVerification { TrialButton(days: user.trialDays) }
                }
            }
        }
        Section(named: "دانلودها") {
            LabeledContent("فضای استفاده‌شده", value: shelf.copies.isEmpty ? "هیچ" : shelf.size.formatted(.byteCount(style: .file).locale(persian)))
            if !shelf.copies.isEmpty {
                Button("حذف همهٔ دانلودها", role: .destructive) { asksToClear = true }
                    .confirmationDialog("همهٔ کتاب‌های دانلودشده از این دستگاه حذف شوند؟", isPresented: $asksToClear, titleVisibility: .visible) {
                        Button("حذف", role: .destructive) { shelf.copies.keys.forEach(shelf.remove) }
                        Button("انصراف", role: .cancel) {}
                    }
            }
        }
        Section {
            Button("خروج از حساب") { asksToSignOut = true }
                .confirmationDialog("از حساب خارج می‌شوید؟ کتاب‌های دانلودشده هم از این دستگاه پاک می‌شوند.", isPresented: $asksToSignOut, titleVisibility: .visible) {
                    Button("خروج", role: .destructive) { session.signOut() }
                    Button("انصراف", role: .cancel) {}
                }
            NavigationLink { CloseAccountView() } label: { Text("حذف حساب").foregroundStyle(.red) }
        }
    }

    private func rename() {
        Task {
            do { session.update(try await session.server.send("PUT", "me/name", ["name": name])) } catch { problem = error.localizedDescription }
        }
    }
}

/// Asks for the confirmation email again, to a corrected address if needed.
struct VerifyCard: View {
    let user: User
    @Environment(Session.self) private var session
    @State private var email = ""
    @State private var answer: String?
    @State private var isBusy = false

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Label("ایمیل خود را تأیید کنید", systemImage: "envelope.badge").font(.app(.headline))
            Text("پیوند تأیید را در صندوق ایمیلتان باز کنید و به اپ برگردید. اگر نرسیده، پوشهٔ هرزنامه را هم ببینید.").font(.app(.subheadline)).foregroundStyle(.secondary)
            TextField("ایمیل", text: $email)
                .textFieldStyle(.roundedBorder).keyboardType(.emailAddress).textInputAutocapitalization(.never).autocorrectionDisabled()
                .environment(\.layoutDirection, .leftToRight)
            if let answer { Text(answer).font(.app(.subheadline)) }
            Button("فرستادن دوباره") {
                isBusy = true
                Task {
                    defer { isBusy = false }
                    do {
                        session.update(try await session.server.send("POST", "verify", ["email": email]))
                        answer = "فرستاده شد."
                    } catch { answer = error.localizedDescription }
                }
            }
            .buttonStyle(.bordered)
            .disabled(isBusy)
        }
        .onAppear { email = user.email }
    }
}

private struct PasswordView: View {
    @Environment(Session.self) private var session
    @Environment(\.dismiss) private var dismiss
    @State private var old = ""
    @State private var new = ""
    @State private var problem: String?
    @State private var isBusy = false

    var body: some View {
        Form {
            Section {
                SecureField("رمز فعلی", text: $old).textContentType(.password)
                SecureField("رمز تازه", text: $new).textContentType(.newPassword)
            } footer: {
                Text("حداقل ۸ نویسه. با تغییر رمز، دستگاه‌های دیگر از حساب خارج می‌شوند.")
            }
            Button("تغییر رمز") {
                isBusy = true
                Task {
                    defer { isBusy = false }
                    do {
                        try await session.changePassword(from: old, to: new)
                        dismiss()
                    } catch { problem = error.localizedDescription }
                }
            }
            .disabled(isBusy || old.isEmpty || new.count < 8)
        }
        .navigationTitle("تغییر رمز عبور")
        .alert($problem)
    }
}

private struct CloseAccountView: View {
    @Environment(Session.self) private var session
    @Environment(\.dismiss) private var dismiss
    @State private var password = ""
    @State private var problem: String?
    @State private var isSure = false

    var body: some View {
        Form {
            Section {
                Text("با حذف حساب، نام، ایمیل، کتابخانه، هایلایت‌ها و سابقهٔ مطالعهٔ شما پاک می‌شود و برنمی‌گردد. اگر اشتراک فعالی دارید، آن هم تمام می‌شود.")
                SecureField("رمز عبور", text: $password).textContentType(.password)
            }
            Button("حذف همیشگی حساب", role: .destructive) { isSure = true }
                .disabled(password.isEmpty)
                .confirmationDialog("حساب برای همیشه حذف شود؟", isPresented: $isSure, titleVisibility: .visible) {
                    Button("حذف حساب", role: .destructive) {
                        Task {
                            do {
                                try await session.close(password: password)
                                dismiss()
                            } catch { problem = error.localizedDescription }
                        }
                    }
                    Button("انصراف", role: .cancel) {}
                }
        }
        .navigationTitle("حذف حساب")
        .alert($problem)
    }
}
