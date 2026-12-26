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

/// Our own drawings, kept as vectors so they are sharp at any size.
struct MomentPicture: View {
    let moment: Moment

    private var name: String {
        switch moment {
        case .running: "moment-running"
        case .resting: "moment-resting"
        case .driving: "moment-driving"
        case .waiting: "moment-waiting"
        }
    }

    var body: some View {
        Image(name).resizable().scaledToFit().frame(maxWidth: 460).accessibilityHidden(true)
    }
}
