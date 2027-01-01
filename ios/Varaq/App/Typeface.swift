import SwiftUI
import UIKit

/// IRANSansX, the site's own font. It has two weights.
enum Typeface {
    static func name(bold: Bool) -> String { bold ? "IRANSansX-Bold" : "IRANSansX-Regular" }

    /// The size of a text style before the reader's own text size changes it.
    static func size(_ style: Font.TextStyle) -> CGFloat {
        switch style {
        case .largeTitle: 34
        case .title: 28
        case .title2: 22
        case .title3: 20
        case .callout: 16
        case .subheadline: 15
        case .footnote: 13
        case .caption: 12
        case .caption2: 11
        default: 17
        }
    }

    /// The bars, tabs and fields that UIKit draws take their font from here.
    @MainActor static func dress() {
        func font(_ size: CGFloat, _ style: UIFont.TextStyle, bold: Bool = false, most: CGFloat) -> [NSAttributedString.Key: Any] {
            [.font: UIFontMetrics(forTextStyle: style).scaledFont(for: .app(size, bold: bold), maximumPointSize: most)]
        }
        let bar = UINavigationBar.appearance()
        bar.titleTextAttributes = font(17, .headline, bold: true, most: 22)
        bar.largeTitleTextAttributes = font(32, .largeTitle, bold: true, most: 44)
        for state in [UIControl.State.normal, .highlighted, .disabled] {
            UIBarButtonItem.appearance().setTitleTextAttributes(font(17, .body, most: 22), for: state)
        }
        for state in [UIControl.State.normal, .selected] {
            UITabBarItem.appearance().setTitleTextAttributes(font(10, .caption2, bold: state == .selected, most: 12), for: state)
            UISegmentedControl.appearance().setTitleTextAttributes(font(13, .footnote, bold: state == .selected, most: 20), for: state)
        }
        UITextField.appearance(whenContainedInInstancesOf: [UISearchBar.self]).font =
            UIFontMetrics(forTextStyle: .body).scaledFont(for: .app(17), maximumPointSize: 28)
    }
}

extension Font {
    /// A text style in the app's font. It grows with the reader's text size.
    static func app(_ style: TextStyle, bold: Bool = false) -> Font {
        .custom(Typeface.name(bold: bold || style == .headline), size: Typeface.size(style), relativeTo: style)
    }

    static func app(size: CGFloat, bold: Bool = false) -> Font { .custom(Typeface.name(bold: bold), fixedSize: size) }
}

extension UIFont {
    static func app(_ size: CGFloat, bold: Bool = false) -> UIFont {
        UIFont(name: Typeface.name(bold: bold), size: size) ?? .systemFont(ofSize: size, weight: bold ? .bold : .regular)
    }
}

extension Section where Parent == Text, Content: View, Footer == EmptyView {
    /// A section whose name is in the app's font; the system sets its own otherwise.
    init(named name: String, @ViewBuilder content: () -> Content) {
        self.init(content: content, header: { Text(name).font(.app(.subheadline, bold: true)) })
    }
}

/// Said in place of an empty list.
struct NothingHere: View {
    let title: String
    let systemImage: String
    var description: Text?

    init(_ title: String, systemImage: String, description: Text? = nil) {
        (self.title, self.systemImage, self.description) = (title, systemImage, description)
    }

    var body: some View {
        ContentUnavailableView {
            Label { Text(title).font(.app(.title2, bold: true)) } icon: { Image(systemName: systemImage) }
        } description: {
            description?.font(.app(.subheadline))
        }
    }
}
