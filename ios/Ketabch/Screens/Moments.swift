import SwiftUI

/// Times of the day that suit a short book.
enum Moment: CaseIterable {
    case running, resting, driving, waiting

    var title: String {
        switch self {
        case .running: "وقت دویدن"
        case .resting: "وقت استراحت"
        case .driving: "وقت رانندگی"
        case .waiting: "وقت انتظار"
        }
    }
}

/// Drawn from simple shapes and system symbols, so it is sharp at any size.
struct MomentPicture: View {
    let moment: Moment

    private let sun = Color(red: 1, green: 0.72, blue: 0.07)
    private let blue = Color(red: 0.04, green: 0.40, blue: 0.95)

    var body: some View {
        GeometryReader { place in
            let side = min(place.size.width, place.size.height)
            ZStack {
                switch moment {
                case .running: running(side)
                case .resting: resting(side)
                case .driving: driving(side)
                case .waiting: waiting(side)
                }
            }
            .frame(width: side, height: side)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        // A picture is not text: it does not turn round with the language.
        .environment(\.layoutDirection, .leftToRight)
        .accessibilityHidden(true)
    }

    private func symbol(_ name: String, _ size: CGFloat, _ color: Color) -> some View {
        Image(systemName: name).resizable().scaledToFit().frame(width: size, height: size).foregroundStyle(color)
    }

    private func ground(_ side: CGFloat) -> some View {
        Capsule().fill(Color.ink).frame(width: side * 0.86, height: side * 0.014).offset(y: side * 0.31)
    }

    private func running(_ side: CGFloat) -> some View {
        ZStack {
            Circle().fill(Color.sky).frame(width: side * 0.74)
            Circle().fill(sun).frame(width: side * 0.16).offset(x: side * 0.24, y: -side * 0.26)
            symbol("figure.run", side * 0.5, blue).offset(x: -side * 0.1, y: side * 0.05)
            symbol("headphones", side * 0.15, Color.ink).offset(x: -side * 0.057, y: -side * 0.17)
            symbol("dog.fill", side * 0.24, sun).offset(x: side * 0.29, y: side * 0.19)
            ground(side)
        }
    }

    private func resting(_ side: CGFloat) -> some View {
        ZStack {
            Circle().fill(Color.sand).frame(width: side * 0.74)
            symbol("lamp.floor.fill", side * 0.5, Color.ink).offset(x: -side * 0.29, y: side * 0.05)
            symbol("sofa.fill", side * 0.56, sun).offset(x: side * 0.06, y: side * 0.11)
            symbol("cat.fill", side * 0.17, Color.ink).offset(x: side * 0.18, y: -side * 0.02)
            symbol("book.fill", side * 0.19, blue).offset(x: -side * 0.03, y: -side * 0.0)
            ground(side)
        }
    }

    private func driving(_ side: CGFloat) -> some View {
        ZStack {
            Circle().fill(Color.sky).frame(width: side * 0.74)
            symbol("cloud.fill", side * 0.18, Color.page).offset(x: -side * 0.18, y: -side * 0.2)
            symbol("cloud.fill", side * 0.12, Color.page).offset(x: side * 0.16, y: -side * 0.27)
            symbol("car.side.fill", side * 0.64, sun).offset(y: side * 0.145)
            symbol("waveform", side * 0.2, blue).offset(x: 0, y: -side * 0.13)
            ground(side)
        }
    }

    private func waiting(_ side: CGFloat) -> some View {
        ZStack {
            Circle().fill(Color.sand).frame(width: side * 0.74)
            symbol("airplane", side * 0.22, blue).rotationEffect(.degrees(-20)).offset(x: side * 0.2, y: -side * 0.26)
            Capsule().fill(blue.opacity(0.5)).frame(width: side * 0.26, height: side * 0.012).rotationEffect(.degrees(-20)).offset(x: -side * 0.06, y: -side * 0.165)
            symbol("figure.seated.side", side * 0.4, Color.ink).offset(x: side * 0.08, y: side * 0.105)
            symbol("suitcase.rolling.fill", side * 0.27, sun).offset(x: -side * 0.23, y: side * 0.17)
            ground(side)
        }
    }
}
