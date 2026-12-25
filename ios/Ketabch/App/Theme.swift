import SwiftUI

extension Color {
    static let navy = Color(red: 0x11 / 255, green: 0x31 / 255, blue: 0x49 / 255)
    static let leaf = Color(red: 0x6D / 255, green: 0xDC / 255, blue: 0x89 / 255)
    static let page = Color(UIColor { $0.userInterfaceStyle == .dark ? UIColor(red: 0.05, green: 0.08, blue: 0.11, alpha: 1) : .white })
    static let card = Color(UIColor {
        $0.userInterfaceStyle == .dark ? UIColor(red: 0.10, green: 0.15, blue: 0.19, alpha: 1)
            : UIColor(red: 0xF2 / 255, green: 0xF6 / 255, blue: 0xF4 / 255, alpha: 1)
    })
}

/// The one main action on a screen.
struct MainButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.headline)
            .foregroundStyle(Color.navy)
            .padding(.horizontal, 20)
            .frame(maxWidth: .infinity, minHeight: 50)
            .background(Color.leaf, in: .rect(cornerRadius: 14))
            .opacity(isEnabled ? (configuration.isPressed ? 0.7 : 1) : 0.45)
            .hoverEffect()
    }
}

struct SecondButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.headline)
            .foregroundStyle(Color.accentColor)
            .padding(.horizontal, 20)
            .frame(maxWidth: .infinity, minHeight: 50)
            .background(Color.card, in: .rect(cornerRadius: 14))
            .opacity(isEnabled ? (configuration.isPressed ? 0.7 : 1) : 0.45)
            .hoverEffect()
    }
}

/// A square cover, or a drawn one when the book has no picture.
struct Cover: View {
    let address: URL?
    let title: String
    @State private var image: UIImage?

    init(_ book: Book) { (address, title) = (book.cover, book.title) }
    init(address: URL?, title: String) { (self.address, self.title) = (address, title) }

    private var colors: [Color] {
        let sum = title.unicodeScalars.reduce(0) { ($0 &* 31 &+ Int($1.value)) & 0xFFFF }
        let hue = Double(sum % 360) / 360
        return [Color(hue: hue, saturation: 0.45, brightness: 0.55), Color(hue: hue, saturation: 0.6, brightness: 0.32)]
    }

    var body: some View {
        Color.clear
            .aspectRatio(1, contentMode: .fit)
            .overlay {
                if let image {
                    Image(uiImage: image).resizable().scaledToFill()
                } else {
                    GeometryReader { place in
                        LinearGradient(colors: colors, startPoint: .topLeading, endPoint: .bottomTrailing)
                            .overlay {
                                Text(title)
                                    .font(.system(size: place.size.width * 0.12, weight: .bold))
                                    .multilineTextAlignment(.center)
                                    .lineLimit(4)
                                    .minimumScaleFactor(0.6)
                                    .foregroundStyle(.white)
                                    .padding(place.size.width * 0.1)
                            }
                    }
                }
            }
            .clipShape(.rect(cornerRadius: 12))
            .accessibilityHidden(true)
            .task(id: address) {
                image = nil
                if let address { image = await ImageStore.shared.image(address) }
            }
    }
}

/// Loads something, shows it, and offers another try when that fails.
/// It loads again each time it appears or `id` changes, keeping what it has.
struct Loading<Value, Content: View>: View {
    var id: AnyHashable = 0
    let load: () async throws -> Value
    @ViewBuilder let content: (Value) -> Content
    @State private var value: Value?
    @State private var problem: Error?

    var body: some View {
        Group {
            if let value {
                content(value).refreshable { await run() }
            } else if let problem {
                Problem(error: problem) { await run() }
            } else {
                ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .task(id: id) { await run() }
    }

    private func run() async {
        do {
            value = try await load()
            problem = nil
        } catch is CancellationError {
        } catch {
            problem = error
        }
    }
}

struct Problem: View {
    let error: Error
    let retry: () async -> Void
    @Environment(Router.self) private var router
    @Environment(Shelf.self) private var shelf

    private var isOffline: Bool { (error as? ServerError)?.isOffline ?? false }

    var body: some View {
        ContentUnavailableView {
            Label(isOffline ? "اتصال برقرار نیست" : "خطایی رخ داد", systemImage: isOffline ? "wifi.slash" : "exclamationmark.triangle")
        } description: {
            Text(error.localizedDescription)
        } actions: {
            Button("تلاش دوباره") { Task { await retry() } }.buttonStyle(.borderedProminent).foregroundStyle(Color.page)
            if isOffline, !shelf.copies.isEmpty, router.place != .library {
                Button("کتاب‌های دانلودشده") { router.place = .library }
            }
        }
    }
}

extension View {
    /// Shows an error in an alert and clears it when the alert closes.
    func alert(_ problem: Binding<String?>) -> some View {
        alert("انجام نشد", isPresented: Binding { problem.wrappedValue != nil } set: { if !$0 { problem.wrappedValue = nil } }) {
            Button("باشه") {}
        } message: {
            Text(problem.wrappedValue ?? "")
        }
    }
}
