import Observation
import SwiftUI

/// A place in the tab bar of an iPhone or the sidebar of an iPad.
enum Place: Hashable {
    case home, shorts, search, library, account
    case category(Category)

    /// The account has no tab on a phone; home leads to it.
    static let main: [Place] = [.home, .shorts, .search, .library]

    var title: String {
        switch self {
        case .home: "خانه"
        case .shorts: "کوتاه"
        case .search: "جستجو"
        case .library: "کتابخانه"
        case .account: "حساب"
        case .category(let category): category.name
        }
    }

    var symbol: String {
        switch self {
        case .home: "house"
        case .shorts: "bolt"
        case .search: "magnifyingglass"
        case .library: "bookmark"
        case .account: "person.crop.circle"
        case .category(let category): category.symbol
        }
    }
}

enum Route: Hashable {
    case book(Book)
    case books(BookList)
    case collection(BookSet)
    case account
    case library(LibraryPart)
    case shelf(BookShelf)
    case highlights(BookHighlights)
}

/// The pages that the library leads to.
enum LibraryPart: Hashable {
    case saved, copies, highlights, history
}

/// Which books a list shows.
struct BookList: Hashable {
    var title: String
    var filter: [String: String] = [:]
    var sort = "relevant"

    static func category(_ item: Category) -> BookList { BookList(title: item.name, filter: ["category": "\(item.id)"]) }
    static func topic(_ item: Topic) -> BookList { BookList(title: item.name, filter: ["topic": "\(item.id)"]) }
    static func writer(_ item: Writer) -> BookList { BookList(title: item.name, filter: ["author": "\(item.id)"]) }
}

struct ReadingRequest: Identifiable {
    let id = UUID()
    var book: Book
    var order: Int?
    var listen = false
}

enum Sheet: String, Identifiable {
    case signIn, signUp, journey, player, interests

    var id: String { rawValue }
}

/// What is open. It outlives a change of layout, as when an iPad window narrows.
@MainActor
@Observable
final class Router {
    var place: Place = .home
    var paths: [Place: [Route]] = [:]
    var sheet: Sheet?
    var reading: ReadingRequest?
    /// Opened once the current sheet is gone; two cannot change places at once.
    @ObservationIgnored private var waiting: ReadingRequest?

    func path(_ place: Place) -> Binding<[Route]> {
        Binding { self.paths[place] ?? [] } set: { self.paths[place] = $0 }
    }

    func read(_ book: Book, order: Int? = nil, listen: Bool = false) {
        let request = ReadingRequest(book: book, order: order, listen: listen)
        if sheet == nil {
            reading = request
        } else {
            waiting = request
            sheet = nil
        }
    }

    func sheetClosed() {
        guard let waiting else { return }
        reading = waiting
        self.waiting = nil
    }
}

extension Category {
    var symbol: String {
        let name = key.lowercased()
        let symbols: [(String, String)] = [
            ("psycholog", "brain.head.profile"), ("mind", "leaf"), ("happi", "sun.max"), ("productiv", "checklist"),
            ("money", "banknote"), ("invest", "chart.line.uptrend.xyaxis"), ("econom", "chart.bar"),
            ("entrepre", "lightbulb"), ("manage", "person.3"), ("leader", "flag"), ("market", "megaphone"),
            ("sales", "cart"), ("career", "briefcase"), ("communicat", "bubble.left.and.bubble.right"),
            ("relation", "heart"), ("sex", "heart"), ("parent", "figure.and.child.holdinghands"),
            ("health", "figure.run"), ("nutrition", "carrot"), ("science", "atom"), ("tech", "cpu"),
            ("nature", "tree"), ("histor", "building.columns"), ("politic", "building.columns"),
            ("society", "globe"), ("philosoph", "questionmark.bubble"), ("religion", "moon.stars"),
            ("spiritual", "moon.stars"), ("biograph", "person.text.rectangle"), ("educat", "graduationcap"),
            ("creativ", "paintpalette"), ("personal", "figure.mind.and.body"), ("motivat", "flame"),
        ]
        return symbols.first { name.contains($0.0) }?.1 ?? "book"
    }
}
