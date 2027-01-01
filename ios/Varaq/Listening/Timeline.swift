import SwiftUI

/// The recordings of a book laid end to end.
struct Timeline: Equatable {
    let lengths: [Double]

    init(known: [Double?], sizes: [Int]) {
        let measured = zip(known, sizes).filter { $0.0 != nil }
        let letters: Int = measured.reduce(0) { $0 + $1.1 }
        let seconds: Double = measured.reduce(0) { $0 + ($1.0 ?? 0) }
        // Without any measure: a voice reads about fourteen letters a second.
        let rate = letters > 0 ? seconds / Double(letters) : 1.0 / 14
        lengths = zip(known, sizes).map { $0.0 ?? max(1, Double($0.1) * rate) }
    }

    var total: Double { lengths.reduce(0, +) }

    func start(of index: Int) -> Double { lengths.prefix(index).reduce(0, +) }

    /// Which recording a moment of the book falls in, and where.
    func place(at moment: Double) -> (index: Int, second: Double) {
        var rest = max(0, moment)
        for (index, length) in lengths.enumerated() {
            if rest < length { return (index, rest) }
            rest -= length
        }
        return (max(0, lengths.count - 1), max(0, (lengths.last ?? 0) - 1))
    }
}

/// The time of a whole book, with a part of the line for each idea.
/// Time runs from left to right in every player, in Persian too.
struct TimelineBar: View {
    let timeline: Timeline
    let elapsed: Double
    let seek: (Double) -> Void
    @State private var dragged: Double?

    var body: some View {
        let total = max(timeline.total, 1), now = min(dragged ?? elapsed, total)
        HStack(spacing: 10) {
            Text(now.clock).accessibilityIdentifier("time")
            line(now: now, total: total)
            Text(verbatim: "-" + (total - now).clock)
        }
        .font(.app(.caption))
        .monospacedDigit()
        .foregroundStyle(Color.ink.opacity(0.75))
        .environment(\.layoutDirection, .leftToRight)
    }

    private func line(now: Double, total: Double) -> some View {
        GeometryReader { place in
            let width = place.size.width
            ZStack(alignment: .leading) {
                parts(width: width, total: total).foregroundStyle(Color.resting)
                parts(width: width, total: total).foregroundStyle(Color.accentColor)
                    .mask(alignment: .leading) { Rectangle().frame(width: width * now / total) }
                Circle().fill(Color.accentColor).frame(width: 18, height: 18).offset(x: width * now / total - 9)
            }
            .frame(maxHeight: .infinity)
            .contentShape(.rect)
            .gesture(
                DragGesture(minimumDistance: 0)
                    .onChanged { dragged = min(max(0, $0.location.x / max(width, 1)), 1) * total }
                    .onEnded { _ in
                        if let dragged { seek(dragged) }
                        dragged = nil
                    }
            )
        }
        .frame(height: 32)
        .accessibilityElement()
        .accessibilityLabel("جای پخش در کتاب")
        .accessibilityValue("\(now.clock) از \(total.clock)")
        .accessibilityAdjustableAction { seek(now + ($0 == .increment ? Player.skip : -Player.skip)) }
    }

    private func parts(width: Double, total: Double) -> some View {
        ZStack(alignment: .leading) {
            ForEach(timeline.lengths.indices, id: \.self) { index in
                Capsule()
                    .frame(width: max(2, width * timeline.lengths[index] / total - 3), height: 4)
                    .offset(x: width * timeline.start(of: index) / total)
            }
        }
    }
}
