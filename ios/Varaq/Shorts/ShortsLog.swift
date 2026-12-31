import Foundation
import Observation

/// What this device remembers about shorts: today's count and what was liked.
@MainActor
@Observable
final class ShortsLog {
    /// Finished today. It empties at midnight.
    private(set) var watched: [String]
    private(set) var opinions: [String: Bool]
    var knowsGuide: Bool { didSet { storage.set(knowsGuide, forKey: "shorts-guide") } }

    /// Likes less dislikes, by the id of a category.
    @ObservationIgnored private var taste: [String: Int]
    @ObservationIgnored private var day: String
    @ObservationIgnored private let storage: UserDefaults

    init(storage: UserDefaults = .standard, now: Date = .now) {
        self.storage = storage
        let today = Self.day(now)
        let isToday = storage.string(forKey: "shorts-day") == today
        day = today
        watched = isToday ? storage.stringArray(forKey: "shorts-watched") ?? [] : []
        opinions = storage.dictionary(forKey: "shorts-opinions") as? [String: Bool] ?? [:]
        taste = storage.dictionary(forKey: "shorts-taste") as? [String: Int] ?? [:]
        knowsGuide = storage.bool(forKey: "shorts-guide")
    }

    private static func day(_ date: Date) -> String {
        let parts = Calendar(identifier: .gregorian).dateComponents([.year, .month, .day], from: date)
        return "\(parts.year ?? 0)-\(parts.month ?? 0)-\(parts.day ?? 0)"
    }

    func startDay(_ now: Date = .now) {
        let today = Self.day(now)
        guard today != day else { return }
        (day, watched) = (today, [])
    }

    func watch(_ id: String, now: Date = .now) {
        startDay(now)
        guard !watched.contains(id) else { return }
        watched.append(id)
        storage.set(day, forKey: "shorts-day")
        storage.set(watched, forKey: "shorts-watched")
    }

    /// One already finished today can be opened again.
    func isLocked(_ id: String, free: Int) -> Bool {
        free > 0 && watched.count >= free && !watched.contains(id)
    }

    /// Saying the same thing twice takes it back.
    func judge(_ short: Short, _ isGood: Bool) {
        let old = opinions[short.id], new: Bool? = old == isGood ? nil : isGood
        let weight = { (opinion: Bool?) in opinion.map { $0 ? 1 : -1 } ?? 0 }
        for category in short.categories {
            taste["\(category)", default: 0] += weight(new) - weight(old)
        }
        opinions[short.id] = new
        storage.set(opinions, forKey: "shorts-opinions")
        storage.set(taste, forKey: "shorts-taste")
    }

    /// Unseen ones first, nearest to what was liked, without the disliked.
    func sorted(_ shorts: [Short]) -> [Short] {
        func score(_ short: Short) -> Int {
            // The free book of the day keeps its place at the top.
            if watched.contains(short.id) { return -1000 }
            if short.kind == .today { return 1000 }
            var sum = 0
            for category in short.categories { sum += taste["\(category)"] ?? 0 }
            return sum
        }
        let kept: [Short] = shorts.filter { opinions[$0.id] != false }
        let scores: [Int] = kept.map(score)
        let order: [Int] = kept.indices.sorted { (one: Int, other: Int) -> Bool in
            scores[one] == scores[other] ? one < other : scores[one] > scores[other]
        }
        return order.map { kept[$0] }
    }
}
