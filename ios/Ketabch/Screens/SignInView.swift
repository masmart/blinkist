import SwiftUI

struct SignInView: View {
    @Environment(Session.self) private var session
    @Environment(\.dismiss) private var dismiss
    @State private var isNew = false
    @State private var email = ""
    @State private var password = ""
    @State private var problem: String?
    @State private var isBusy = false
    @State private var asksInterests = false
    @State private var asksReset = false
    @State private var resetSent = false
    @FocusState private var focus: Field?

    private enum Field { case email, password }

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
                VStack(spacing: 18) {
                    Picker("", selection: $isNew) {
                        Text("ورود").tag(false)
                        Text("ثبت‌نام").tag(true)
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                    TextField("ایمیل", text: $email)
                        .keyboardType(.emailAddress)
                        .textContentType(.username)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .focused($focus, equals: .email)
                        .submitLabel(.next)
                        .onSubmit { focus = .password }
                        .modifier(FieldLook())
                        .accessibilityIdentifier("email")
                    SecureField(isNew ? "رمز عبور، حداقل ۸ نویسه" : "رمز عبور", text: $password)
                        .textContentType(kind)
                        .focused($focus, equals: .password)
                        .submitLabel(.go)
                        .onSubmit(send)
                        .modifier(FieldLook())
                        .accessibilityIdentifier("password")
                    if let problem {
                        Label(problem, systemImage: "exclamationmark.circle").font(.subheadline).foregroundStyle(.red)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    Button(action: send) {
                        if isBusy { ProgressView() } else { Text(isNew ? "ساختن حساب" : "ورود به حساب") }
                    }
                    .buttonStyle(MainButtonStyle())
                    .disabled(isBusy || !email.contains("@") || password.count < (isNew ? 8 : 1))
                    .accessibilityIdentifier("send")
                    if isNew {
                        Text("با ساختن حساب، [قوانین استفاده](\(session.server.site.absoluteString)/terms) و [حریم خصوصی](\(session.server.site.absoluteString)/privacy) را می‌پذیرید.")
                            .font(.footnote).foregroundStyle(.secondary).multilineTextAlignment(.center)
                    } else {
                        Button("رمز را فراموش کرده‌ام") { asksReset = true }.font(.subheadline)
                    }
                }
                .padding(24)
                .frame(maxWidth: 460)
                .frame(maxWidth: .infinity)
            }
            .navigationTitle(isNew ? "ثبت‌نام" : "ورود")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("بستن") { dismiss() } } }
            .navigationDestination(isPresented: $asksInterests) { InterestsView(isFirst: true).navigationBarBackButtonHidden() }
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
                    asksInterests = true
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

private struct FieldLook: ViewModifier {
    func body(content: Content) -> some View {
        content
            .padding(.horizontal, 14)
            .frame(minHeight: 50)
            .background(Color.card, in: .rect(cornerRadius: 12))
    }
}

struct InterestsView: View {
    /// True right after signing up, when it can be skipped.
    let isFirst: Bool
    @Environment(Session.self) private var session
    @Environment(Router.self) private var router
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
        .toolbar { ToolbarItem(placement: .cancellationAction) { Button(isFirst ? "بعداً" : "بستن") { router.sheet = nil } } }
        .alert($problem)
    }

    private func chips(_ title: String, _ items: [(Int, String)], _ chosen: Binding<Set<Int>?>, _ saved: Set<Int>) -> some View {
        let current = chosen.wrappedValue ?? saved
        return VStack(alignment: .leading, spacing: 12) {
            Text(title).font(.headline)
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
                router.sheet = nil
            } catch { problem = error.localizedDescription }
        }
    }
}
