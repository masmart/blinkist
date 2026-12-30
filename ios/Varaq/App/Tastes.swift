import Foundation
import Observation

/// What a new reader wants from the app; it suggests areas to choose from.
enum Goal: String, CaseIterable, Codable, Identifiable {
    case career, lead, habits, world, growth, ideas

    var id: String { rawValue }

    var title: String {
        switch self {
        case .career: "پیشرفت در کار"
        case .lead: "رهبری و مدیریت بهتر"
        case .habits: "ساختن عادت‌های بهتر"
        case .world: "شناختن دنیا"
        case .growth: "رشد شخصی"
        case .ideas: "الهام گرفتن از ایده‌های تازه"
        }
    }

    var areas: [Area] {
        switch self {
        case .career, .lead: [.business]
        case .habits: [.growth, .health]
        case .world: [.science, .culture]
        case .growth: [.growth]
        case .ideas: [.culture, .growth]
        }
    }
}

/// A wide subject that holds several of the site's categories.
enum Area: String, CaseIterable, Codable, Identifiable {
    case science, business, culture, money, health, growth, family

    var id: String { rawValue }

    var title: String {
        switch self {
        case .science: "علم و طبیعت"
        case .business: "کار و کسب‌وکار"
        case .culture: "فرهنگ و انسان"
        case .money: "پول و اقتصاد"
        case .health: "سلامت و آرامش"
        case .growth: "الهام و رشد شخصی"
        case .family: "رابطه و خانواده"
        }
    }

    /// Parts of the English names of the categories that belong here.
    private var words: [String] {
        switch self {
        case .science: ["science", "nature", "tech"]
        case .business: ["manage", "market", "career", "corporate", "entrepre", "productiv", "communicat"]
        case .culture: ["biograph", "religion", "philosoph", "education", "creativ", "histor", "societ", "politic"]
        case .money: ["money", "econom"]
        case .health: ["health", "mindful", "psycholog"]
        case .growth: ["motivat", "personal", "productiv", "creativ"]
        case .family: ["relation", "parent", "communicat"]
        }
    }

    func holds(_ category: Category) -> Bool {
        let name = category.key.lowercased()
        return words.contains { name.contains($0) }
    }
}

/// Answers given before there is an account. They wait here until one exists.
@MainActor
@Observable
final class Tastes {
    private struct Saved: Codable {
        var goals: [Goal] = []
        var areas: [Area] = []
        var categories: [Int] = []
        var liked: [String] = []
    }

    var goals: Set<Goal> { didSet { save() } }
    var areas: Set<Area> { didSet { save() } }
    var categories: Set<Int> { didSet { save() } }
    /// Slugs of books to keep in the library.
    var liked: [String] { didSet { save() } }

    @ObservationIgnored private let storage: UserDefaults
    @ObservationIgnored private var isSending = false

    init(storage: UserDefaults = .standard) {
        self.storage = storage
        let saved = storage.data(forKey: "tastes").flatMap { try? JSONDecoder().decode(Saved.self, from: $0) } ?? Saved()
        goals = Set(saved.goals)
        areas = Set(saved.areas)
        categories = Set(saved.categories)
        liked = saved.liked
    }

    var isEmpty: Bool { categories.isEmpty && liked.isEmpty }

    /// Areas that fit the goals are chosen in advance; the reader can change them.
    func suggestAreas() {
        areas = Set(goals.flatMap(\.areas))
    }

    /// The site's categories in the chosen areas, or all when none fits.
    func suited(_ all: [Category]) -> [Category] {
        let some = all.filter { item in areas.contains { $0.holds(item) } }
        return some.isEmpty ? all : some
    }

    /// Move the answers to the account, keeping what it already has.
    func send(to session: Session) async {
        guard session.isSignedIn, !isEmpty, !isSending else { return }
        isSending = true
        defer { isSending = false }
        let server = session.server
        do {
            if !categories.isEmpty {
                let old: Interests = try await server.get("me/interests")
                let chosen = Set(old.categories.filter { $0.chosen == true }.map(\.id))
                let _: Interests = try await server.send("PUT", "me/interests", [
                    "categories": Array(chosen.union(categories)),
                    "topics": old.topics.filter { $0.chosen == true }.map(\.id),
                ])
                categories = []
            }
            while let slug = liked.first {
                do {
                    try await server.perform("PUT", "books/\(slug)/saved")
                } catch let error as ServerError where error.code == "not_found" {
                    // The book has left the site meanwhile.
                }
                liked.removeAll { $0 == slug }
            }
        } catch {
            // What is left goes the next time the app opens.
        }
        await session.loadSaved()
        session.changed()
    }

    private func save() {
        let saved = Saved(goals: Array(goals), areas: Array(areas), categories: Array(categories), liked: liked)
        storage.set(try? JSONEncoder().encode(saved), forKey: "tastes")
    }
}
