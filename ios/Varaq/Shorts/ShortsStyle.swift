import SwiftUI

/// The colours and the figure of one short. They take turns down the page.
struct ShortStyle {
    enum Figure { case flower, seal, star }

    let tint: Color
    let light: Color
    let figure: Figure

    private static let all = [
        ShortStyle(tint: .pair(0xF8DD90, 0x4A3C16), light: .pair(0xE0F8E9, 0x22503A), figure: .flower),
        ShortStyle(tint: .pair(0xF2AEB7, 0x55292F), light: .pair(0xFDF2DA, 0x6B4A2E), figure: .seal),
        ShortStyle(tint: .pair(0xBCAFF4, 0x372D63), light: .pair(0xE0F8E9, 0x22503A), figure: .star),
        ShortStyle(tint: .pair(0xA9E2D6, 0x1C473F), light: .pair(0xFDF2DA, 0x5A4B2C), figure: .flower),
    ]

    static func at(_ index: Int) -> ShortStyle { all[index % all.count] }
}

/// Petals around a middle.
private struct Flower: Shape {
    var petals = 7

    func path(in rect: CGRect) -> Path {
        let radius = min(rect.width, rect.height) / 2
        var path = Path()
        for number in 0..<petals {
            let petal = Path(ellipseIn: CGRect(x: 0, y: -radius * 0.3, width: radius, height: radius * 0.6))
            let angle: CGFloat = 2 * CGFloat.pi * CGFloat(number) / CGFloat(petals) - 0.25
            let turn = CGAffineTransform(translationX: rect.midX, y: rect.midY).rotated(by: angle)
            path.addPath(petal, transform: turn)
        }
        path.addEllipse(in: CGRect(x: rect.midX - radius * 0.5, y: rect.midY - radius * 0.5, width: radius, height: radius))
        return path
    }
}

/// A star whose tips and corners are round.
private struct RoundStar: Shape {
    let tips: Int
    /// How far in the corners between two tips are, from 0 to 1.
    let depth: CGFloat

    func path(in rect: CGRect) -> Path {
        let radius = min(rect.width, rect.height) / 2, count = tips * 2
        let points = (0..<count).map { (number: Int) -> CGPoint in
            let angle: CGFloat = 2 * CGFloat.pi * CGFloat(number) / CGFloat(count) + 0.1
            let reach: CGFloat = number.isMultiple(of: 2) ? radius : radius * depth
            return CGPoint(x: rect.midX + reach * cos(angle), y: rect.midY + reach * sin(angle))
        }
        var path = Path()
        path.move(to: CGPoint(x: (points[count - 1].x + points[0].x) / 2, y: (points[count - 1].y + points[0].y) / 2))
        for number in 0..<count {
            path.addArc(tangent1End: points[number], tangent2End: points[(number + 1) % count], radius: radius * 0.9 / CGFloat(tips))
        }
        path.closeSubpath()
        return path
    }
}

/// The large figure behind a title.
struct ShortFigure: View {
    let style: ShortStyle
    let insets: EdgeInsets

    var body: some View {
        GeometryReader { place in
            // As large as the whole page allows, though its middle is that of the free part.
            let height = place.size.height + insets.top + insets.bottom
            let side = max(460, min(place.size.width * 1.6, height * 0.74))
            Group {
                switch style.figure {
                case .flower: Flower().fill(style.light)
                case .seal: RoundStar(tips: 27, depth: 0.95).fill(style.light)
                case .star: RoundStar(tips: 13, depth: 0.9).fill(style.light)
                }
            }
            .frame(width: side, height: side)
            .position(x: place.size.width / 2, y: place.size.height / 2)
        }
        .padding(insets)
        .clipped()
        .accessibilityHidden(true)
    }
}

/// A full page of one colour. With a next colour, it ends early and the top of
/// the page below shows. That page begins with the same colour, so the two join.
struct ShortSheet<Content: View>: View {
    let tint: Color
    let next: Color?
    let insets: EdgeInsets
    /// Whose figure is behind the content, if any.
    var figure: ShortStyle?
    @ViewBuilder let content: () -> Content

    var body: some View {
        VStack(spacing: 0) {
            content()
                .padding(.top, insets.top)
                .padding(.leading, insets.leading)
                .padding(.trailing, insets.trailing)
                .padding(.bottom, next == nil ? insets.bottom : 0)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background {
                    let corner: CGFloat = next == nil ? 0 : 34
                    UnevenRoundedRectangle(bottomLeadingRadius: corner, bottomTrailingRadius: corner).fill(tint)
                        .overlay {
                            // In the middle of what an iPad's sidebar leaves free, like the title.
                            if let figure { ShortFigure(style: figure, insets: insets) }
                        }
                }
            if let next {
                UnevenRoundedRectangle(topLeadingRadius: 34, topTrailingRadius: 34).fill(next)
                    .frame(height: insets.bottom + 36)
                    .padding(.top, 14)
                    .accessibilityHidden(true)
            }
        }
        .background(Color.page)
    }
}

extension View {
    /// Without the pale edge that iOS 26 lays over what scrolls under its bars.
    @ViewBuilder
    func plainScrollEdges() -> some View {
        #if compiler(>=6.2)
        if #available(iOS 26, *) { scrollEdgeEffectHidden(true, for: .all) } else { self }
        #else
        self
        #endif
    }
}
