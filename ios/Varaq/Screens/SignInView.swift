import SwiftUI

struct SignInView: View {
    @Environment(Session.self) private var session
    @Environment(Tastes.self) private var tastes
    @Environment(\.dismiss) private var dismiss
    @State private var isNew: Bool
    @State private var email = ""
    @State private var password = ""
    @State private var showsPassword = false
    @State private var problem: String?
    @State private var isBusy = false
    @State private var asksInterests = false
    @State private var asksReset = false
    @State private var resetSent = false
    @FocusState private var focus: Field?

    private enum Field { case email, password }

    init(isNew: Bool = false) { _isNew = State(initialValue: isNew) }

    private var kind: UITextContentType? {
        #if DEBUG
        // The suggestion of a strong password hides the field from UI tests.
        if CommandLine.arguments.contains("-reset") { return nil }
        #endif
        return isNew ? .newPassword : .password
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    VStack(alignment: .leading, spacing: 10) {
                        Text(isNew ? "حساب خود را بسازید" : "ورود").font(.app(.title, bold: true)).foregroundStyle(Color.ink).accessibilityAddTraits(.isHeader)
                        if isNew { Text("با حساب ورق، جای خواندن و شنیدنتان هیچ‌وقت گم نمی‌شود.") }
                    }
                    field("ایمیل") {
                        TextField("", text: $email)
                            .keyboardType(.emailAddress)
                            .textContentType(.username)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .focused($focus, equals: .email)
                            .submitLabel(.next)
                            .onSubmit { focus = .password }
                            .environment(\.layoutDirection, .leftToRight)
                            .accessibilityLabel("ایمیل")
                            .accessibilityIdentifier("email")
                    }
                    field(isNew ? "رمز عبور، حداقل ۸ نویسه" : "رمز عبور") {
                        HStack {
                            Group {
                                if showsPassword { TextField("", text: $password) } else { SecureField("", text: $password) }
                            }
                            .textContentType(kind)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .focused($focus, equals: .password)
                            .submitLabel(.go)
                            .onSubmit(send)
                            .environment(\.layoutDirection, .leftToRight)
                            .accessibilityLabel("رمز عبور")
                            .accessibilityIdentifier("password")
                            Button(showsPassword ? "پنهان" : "نمایش") { showsPassword.toggle() }
                                .font(.app(.subheadline)).foregroundStyle(.secondary).buttonStyle(.plain)
                        }
                    }
                    if let problem {
                        Label(problem, systemImage: "exclamationmark.circle").font(.app(.subheadline)).foregroundStyle(.red)
                    }
                    Button(action: send) {
                        if isBusy { ProgressView() } else { Text(isNew ? "ساختن حساب" : "ورود با ایمیل") }
                    }
                    .buttonStyle(MainButtonStyle())
                    .disabled(isBusy || !email.contains("@") || password.count < (isNew ? 8 : 1))
                    .accessibilityIdentifier("send")
                    VStack(spacing: 18) {
                        if isNew {
                            Text("با ساختن حساب، [قوانین استفاده](\(session.server.site.absoluteString)/terms) و [حریم خصوصی](\(session.server.site.absoluteString)/privacy) را می‌پذیرید.")
                                .font(.app(.footnote)).foregroundStyle(.secondary).multilineTextAlignment(.center)
                        } else {
                            Button("رمز را فراموش کرده‌اید؟") { asksReset = true }.font(.app(.subheadline, bold: true)).foregroundStyle(Color.ink)
                        }
                        Button(isNew ? "حساب دارید؟ وارد شوید" : "حساب ندارید؟ ثبت‌نام کنید") { isNew.toggle() }
                            .font(.app(.subheadline))
                            .accessibilityIdentifier("switch")
                    }
                    .frame(maxWidth: .infinity)
                }
                .padding(24)
                .frame(maxWidth: 480)
                .frame(maxWidth: .infinity)
            }
            .background(Color.page)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }.accessibilityLabel("بستن")
                }
            }
            .navigationDestination(isPresented: $asksInterests) {
                InterestsView(isFirst: true) { dismiss() }.navigationBarBackButtonHidden()
            }
            .alert("بازیابی رمز", isPresented: $asksReset) {
                TextField("ایمیل", text: $email).keyboardType(.emailAddress).textInputAutocapitalization(.never)
                Button("فرستادن پیوند") { reset() }
                Button("انصراف", role: .cancel) {}
            } message: {
                Text("پیوند انتخاب رمز تازه را به ایمیل شما می‌فرستیم.")
            }
            .alert("ایمیلتان را ببینید", isPresented: $resetSent) {
                Button("باشه") {}
            } message: {
                Text("اگر این ایمیل ثبت شده باشد، پیوند بازیابی برایش فرستاده می‌شود.")
            }
            .onChange(of: isNew) { problem = nil }
        }
        .interactiveDismissDisabled(isBusy)
    }

    private func field(_ title: String, @ViewBuilder content: () -> some View) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title).font(.app(.subheadline, bold: true)).foregroundStyle(Color.ink).accessibilityHidden(true)
            content()
                .padding(.horizontal, 14)
                .frame(minHeight: 54)
                .overlay { RoundedRectangle(cornerRadius: 4).stroke(Color.resting, lineWidth: 1.5) }
        }
    }

    private func send() {
        guard !isBusy else { return }
        isBusy = true
        problem = nil
        Task {
            defer { isBusy = false }
            do {
                if isNew {
                    try await session.register(email: email, password: password)
                    focus = nil
                    // Whoever answered the welcome's questions is not asked twice.
                    if tastes.isEmpty { asksInterests = true } else { dismiss() }
                } else {
                    try await session.signIn(email: email, password: password)
                    dismiss()
                }
            } catch { problem = error.localizedDescription }
        }
    }

    private func reset() {
        Task {
            do {
                try await session.server.perform("POST", "forgot", ["email": email])
                resetSent = true
            } catch { problem = error.localizedDescription }
        }
    }
}

struct InterestsView: View {
    /// True right after signing up, when it can be skipped.
    let isFirst: Bool
    let close: () -> Void
    @Environment(Session.self) private var session
    @State private var categories: Set<Int>?
    @State private var topics: Set<Int>?
    @State private var problem: String?
    @State private var isBusy = false

    var body: some View {
        Loading {
            try await session.server.get("me/interests") as Interests
        } content: { all in
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    Text("پیشنهادهای خانه از روی همین‌ها ساخته می‌شود.").foregroundStyle(.secondary)
                    chips("دسته‌ها", all.categories.map { ($0.id, $0.name) }, $categories, Set(all.categories.filter { $0.chosen == true }.map(\.id)))
                    if !all.topics.isEmpty {
                        chips("موضوع‌ها", all.topics.map { ($0.id, $0.name) }, $topics, Set(all.topics.filter { $0.chosen == true }.map(\.id)))
                    }
                }
                .padding()
                .frame(maxWidth: 720)
                .frame(maxWidth: .infinity)
            }
            .safeAreaInset(edge: .bottom) {
                Button("ذخیره") { save(all) }
                    .buttonStyle(MainButtonStyle())
                    .disabled(isBusy)
                    .frame(maxWidth: 460)
                    .padding()
                    .frame(maxWidth: .infinity)
                    .background(.bar)
            }
        }
        .navigationTitle("به چه چیزهایی علاقه دارید؟")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar { ToolbarItem(placement: .cancellationAction) { Button(isFirst ? "بعداً" : "بستن") { close() } } }
        .alert($problem)
    }

    private func chips(_ title: String, _ items: [(Int, String)], _ chosen: Binding<Set<Int>?>, _ saved: Set<Int>) -> some View {
        let current = chosen.wrappedValue ?? saved
        return VStack(alignment: .leading, spacing: 12) {
            Text(title).font(.app(.headline))
            Flow(spacing: 10) {
                ForEach(items, id: \.0) { id, name in
                    Button { chosen.wrappedValue = current.symmetricDifference([id]) } label: { Chip(title: name, isOn: current.contains(id)) }
                        .buttonStyle(.plain)
                        .accessibilityAddTraits(current.contains(id) ? .isSelected : [])
                }
            }
        }
    }

    private func save(_ all: Interests) {
        isBusy = true
        Task {
            defer { isBusy = false }
            do {
                let _: Interests = try await session.server.send("PUT", "me/interests", [
                    "categories": Array(categories ?? Set(all.categories.filter { $0.chosen == true }.map(\.id))),
                    "topics": Array(topics ?? Set(all.topics.filter { $0.chosen == true }.map(\.id))),
                ])
                session.changed()
                close()
            } catch { problem = error.localizedDescription }
        }
    }
}
