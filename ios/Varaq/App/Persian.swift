import Foundation

let persian = Locale(identifier: "fa_IR")

extension Int {
    /// Persian digits: 1234 → ۱٬۲۳۴
    var fa: String { formatted(.number.locale(persian)) }
}

extension Double {
    /// One decimal at most: 4.5 → ۴٫۵
    var fa: String { formatted(.number.precision(.fractionLength(0...1)).locale(persian)) }

    /// A length of audio: 75 → ۱:۱۵
    var clock: String {
        let total = isFinite ? Int(Swift.max(0, self)) : 0
        let pad = { (value: Int) in value.formatted(.number.precision(.integerLength(2...)).grouping(.never).locale(persian)) }
        let hours = total / 3600, minutes = total / 60 % 60, seconds = pad(total % 60)
        return hours > 0 ? "\(hours.fa):\(pad(minutes)):\(seconds)" : "\(minutes.fa):\(seconds)"
    }
}

extension Date {
    /// In the Persian calendar: ۴ دی ۱۴۰۵
    var fa: String {
        var calendar = Calendar(identifier: .persian)
        calendar.locale = persian
        let style = DateFormatter()
        style.calendar = calendar
        style.locale = persian
        style.dateFormat = "d MMMM yyyy"
        return style.string(from: self)
    }
}

/// Shown for each part of a book; the first part is its introduction.
func partName(_ order: Int) -> String {
    order == 0 ? "مقدمه" : "ایدهٔ \(order.fa)"
}
