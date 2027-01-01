import SwiftUI

extension Color {
    static let brand = Color("AccentColor")
    static let navy = Color(red: 0x11 / 255, green: 0x31 / 255, blue: 0x49 / 255)
    static let leaf = Color(red: 0x6D / 255, green: 0xDC / 255, blue: 0x89 / 255)
    static let page = Color(UIColor { $0.userInterfaceStyle == .dark ? UIColor(red: 0.05, green: 0.08, blue: 0.11, alpha: 1) : .white })
    static let card = Color(UIColor {
        $0.userInterfaceStyle == .dark ? UIColor(red: 0.10, green: 0.15, blue: 0.19, alpha: 1)
            : UIColor(red: 0xF2 / 255, green: 0xF6 / 255, blue: 0xF4 / 255, alpha: 1)
    })
}

extension Color {
    static func pair(_ light: UInt32, _ dark: UInt32) -> Color {
        Color(UIColor {
            let value = $0.userInterfaceStyle == .dark ? dark : light
            return UIColor(red: CGFloat(value >> 16 & 0xFF) / 255, green: CGFloat(value >> 8 & 0xFF) / 255, blue: CGFloat(value & 0xFF) / 255, alpha: 1)
        })
    }

    /// Titles and the text of quiet buttons.
    static let ink = pair(0x113149, 0xEAF1F5)
    /// A button that cannot be pressed yet.
    static let resting = pair(0xBAC8CE, 0x33424D)
    static let mint = pair(0xDFF7E7, 0x1D3B2C)
    static let sky = pair(0xD8E8FD, 0x1B3350)
    static let sand = pair(0xFCF1DA, 0x3A3222)
}

/// The one main action on a screen.
struct MainButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.app(.headline))
            .foregroundStyle(isEnabled ? Color.navy : Color.ink.opacity(0.7))
            .padding(.horizontal, 20)
            .frame(maxWidth: .infinity, minHeight: 52)
            .background(isEnabled ? Color.leaf : Color.resting, in: .rect(cornerRadius: 6))
            .opacity(configuration.isPressed ? 0.7 : 1)
            .hoverEffect()
    }
}

struct SecondButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.app(.headline))
            .foregroundStyle(Color.ink)
            .padding(.horizontal, 20)
            .frame(maxWidth: .infinity, minHeight: 52)
            .background(Color.card, in: .rect(cornerRadius: 6))
            .opacity(isEnabled ? (configuration.isPressed ? 0.7 : 1) : 0.45)
            .hoverEffect()
    }
}

/// A soft colour that goes with a cover.
@MainActor
enum Tint {
    /// Before the picture is here, or when there is none: from the title.
    static func start(_ title: String) -> Color {
        soft(UIColor(hue: Cover.hue(title), saturation: 0.55, brightness: 0.75, alpha: 1))
    }

    static func of(_ book: Book) async -> Color {
        guard let address = book.cover, let average = await ImageStore.shared.average(address) else { return start(book.title) }
        return soft(average)
    }

    private static func soft(_ color: UIColor) -> Color {
        Color(UIColor {
            var (red, green, blue, alpha): (CGFloat, CGFloat, CGFloat, CGFloat) = (0, 0, 0, 0)
            color.getRed(&red, green: &green, blue: &blue, alpha: &alpha)
            // Towards white by day and towards black by night, so that text stays readable.
            let isDark = $0.userInterfaceStyle == .dark
            let mix = { (value: CGFloat) in isDark ? value * 0.38 : value * 0.35 + 0.65 }
            return UIColor(red: mix(red), green: mix(green), blue: mix(blue), alpha: 1)
        })
    }
}

/// A cover on a panel of its own colour.
struct TintedPanel<Content: View>: View {
    let book: Book
    @ViewBuilder let content: () -> Content
    @State private var tint: Color?

    var body: some View {
        content()
            .background(tint ?? Tint.start(book.title), in: .rect(cornerRadius: 10))
            .task(id: book.cover) { tint = await Tint.of(book) }
    }
}

/// The upper half of a circle that stands on the bottom edge.
struct Arch: Shape {
    func path(in rect: CGRect) -> Path {
        var path = Path()
        path.addArc(
            center: CGPoint(x: rect.midX, y: rect.maxY), radius: min(rect.width / 2, rect.height),
            startAngle: .degrees(180), endAngle: .degrees(360), clockwise: false
        )
        path.closeSubpath()
        return path
    }
}

/// A cover in front of an arch of its own colour, on a square.
struct ArchedCover: View {
    let book: Book
    @State private var tint: Color?

    var body: some View {
        Color.clear
            .aspectRatio(1, contentMode: .fit)
            .overlay {
                GeometryReader { place in
                    let side = place.size.width
                    ZStack(alignment: .bottom) {
                        Arch().fill(tint ?? Tint.start(book.title)).frame(width: side, height: side / 2)
                        Cover(book).frame(width: side * 0.82, height: side * 0.82).padding(.bottom, side * 0.05)
                    }
                    .frame(width: side, height: side, alignment: .bottom)
                }
            }
            // Always a whole square, however long the words below it are.
            .fixedSize(horizontal: false, vertical: true)
            .task(id: book.cover) { tint = await Tint.of(book) }
    }
}

/// A square cover, or a drawn one when the book has no picture.
struct Cover: View {
    let address: URL?
    let title: String
    @State private var image: UIImage?

    init(_ book: Book) { (address, title) = (book.cover, book.title) }
    init(address: URL?, title: String) { (self.address, self.title) = (address, title) }

    nonisolated static func hue(_ title: String) -> Double {
        Double(title.unicodeScalars.reduce(0) { ($0 &* 31 &+ Int($1.value)) & 0xFFFF } % 360) / 360
    }

    private var colors: [Color] {
        let hue = Self.hue(title)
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
                                    .font(.app(size: place.size.width * 0.12, bold: true))
                                    .multilineTextAlignment(.center)
                                    .lineLimit(4)
                                    .minimumScaleFactor(0.6)
                                    .foregroundStyle(.white)
                                    .padding(place.size.width * 0.1)
                            }
                    }
                }
            }
            .clipShape(.rect(cornerRadius: 8))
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
            Label(isOffline ? "اتصال برقرار نیست" : "خطایی رخ داد", systemImage: isOffline ? "wifi.slash" : "exclamationmark.triangle").font(.app(.title2, bold: true))
        } description: {
            Text(error.localizedDescription).font(.app(.subheadline))
        } actions: {
            Button("تلاش دوباره") { Task { await retry() } }.buttonStyle(.borderedProminent).foregroundStyle(Color.page)
            if isOffline, !shelf.copies.isEmpty, router.place != .library {
                Button("کتاب‌های دانلودشده") { router.place = .library }
            }
        }
    }
}

extension View {
    /// Keeps what scrolls away from showing under the navigation bar's buttons.
    func coversTop(with color: Color) -> some View {
        overlay(alignment: .top) {
            Color.clear.frame(height: 0).background(color, ignoresSafeAreaEdges: .top).allowsHitTesting(false).accessibilityHidden(true)
        }
    }

    /// Shows an error in an alert and clears it when the alert closes.
    func alert(_ problem: Binding<String?>) -> some View {
        alert("انجام نشد", isPresented: Binding { problem.wrappedValue != nil } set: { if !$0 { problem.wrappedValue = nil } }) {
            Button("باشه") {}
        } message: {
            Text(problem.wrappedValue ?? "")
        }
    }
}
