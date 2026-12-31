import Foundation

struct Book: Codable, Hashable, Identifiable {
    var slug: String
    var title: String
    var author: String
    var tagline: String
    var cover: URL?
    var minutes: Int
    var ideas: Int
    var rating: Double?
    var ratings: Int
    var hasAudio: Bool

    var id: String { slug }
}

struct Category: Codable, Hashable, Identifiable {
    var id: Int
    var name: String
    var slug: String
    /// The English name, used only to choose a symbol.
    var key: String
    var chosen: Bool?
}

/// Categories that belong together. One category can be in several groups.
struct CategoryGroup: Codable, Hashable, Identifiable {
    var name: String
    var categories: [Category]

    var id: String { name }
}

struct Topic: Codable, Hashable, Identifiable {
    var id: Int
    var name: String
    var chosen: Bool?
}

struct BookSet: Codable, Hashable, Identifiable {
    var slug: String
    var name: String
    var tagline: String
    var cover: URL?
    var count: Int

    var id: String { slug }
}

struct BookSetDetails: Codable {
    var name: String
    var tagline: String
    var description: String
    var curator: String
    var books: [Book]
}

/// A list of books that a member put together and may share by link.
struct BookShelf: Codable, Hashable, Identifiable {
    var id: Int
    var name: String
    var count: Int
    /// All of them for one shelf, and only a few in a list of shelves.
    var books: [Book]
    var link: URL?
}

struct SocialLink: Codable, Hashable, Identifiable {
    var key: String
    var name: String
    var url: URL

    var id: String { key }
}

struct Progress: Codable, Hashable {
    var order: Int
    var second: Int
    var percent: Int
    var finished: Bool
}

struct Reading: Codable, Hashable, Identifiable {
    var book: Book
    var progress: Progress

    var id: String { book.slug }
}

struct Home: Codable {
    var daily: Book?
    /// When the next free book takes its place; missing on older servers.
    var dailyUntil: Date?
    var reading: [Reading]
    var recommended: [Book]
    var popular: [Book]
    var latest: [Book]
    var categories: [Category]
    var groups: [CategoryGroup]?
    var topics: [Topic]
    var collections: [BookSet]
    /// Days a new reader can try everything; missing on older servers.
    var trialDays: Int?
    /// The day of the trial on which a letter goes out, if one does.
    var trialReminder: Int?
}

/// One book in a few screens.
struct Short: Codable, Hashable, Identifiable {
    enum Kind: String, Codable {
        case today, you, demand, new, popular
    }

    struct Speech: Codable, Hashable {
        var audio: URL
        var text: String
    }

    struct Question: Codable, Hashable {
        var text: String
        var options: [String]
        /// The place of the right option.
        var answer: Int
    }

    struct Takeaways: Codable, Hashable {
        var title: String
        var points: [String]
    }

    var book: Book
    var kind: Kind
    var headline: String
    var about: String
    var speech: Speech?
    var question: Question?
    var takeaways: Takeaways
    /// Ids of the book's categories.
    var categories: [Int]

    var id: String { book.slug }
}

struct Shorts: Codable {
    /// How many can be finished in a day; 0 for no limit.
    var free: Int
    var items: [Short]
}

struct BookPage: Codable {
    var items: [Book]
    var total: Int
    var next: Int?
    /// Collections that match a search; only on its first page.
    var collections: [BookSet]?
}

struct Writer: Codable, Hashable {
    var id: Int
    var name: String
    var bio: String
}

struct OutlineItem: Codable, Hashable, Identifiable {
    var id: Int
    var order: Int
    var title: String
}

struct BookDetails: Codable {
    var originalTitle: String
    var description: String
    var forWhom: [String]
    var quote: String?
    var buyLink: URL?
    var link: URL?
    var writer: Writer?
    var categories: [Category]
    var topics: [Topic]
    var outline: [OutlineItem]
    var sampleText: String?
    var sampleAudio: URL?
    var canRead: Bool
    var saved: Bool
    var myRating: Int?
    var progress: Progress?
    var similar: [Book]
    var rating: Double?
    var ratings: Int
}

struct Idea: Codable, Hashable, Identifiable {
    var id: Int
    var order: Int
    var title: String
    var html: String
    var hasAudio: Bool
}

struct Highlight: Codable, Hashable, Identifiable {
    var id: Int
    var ideaId: Int
    var text: String
    var order: Int?
    var idea: String?
}

struct BookHighlights: Codable, Hashable, Identifiable {
    var book: Book
    var items: [Highlight]

    var id: String { book.slug }
}

/// The full text of a book, as the server sends it and as it is kept offline.
struct BookContent: Codable {
    var book: Book
    var expires: Date?
    var ideas: [Idea]
    var highlights: [Highlight]
    var progress: Progress?
}

struct Library: Codable {
    var reading: [Reading]
    var saved: [Book]
    var finished: [Book]
    /// How many there are; missing on older servers, like the shelves.
    var highlights: Int?
    var shelves: [BookShelf]?
}

struct Interests: Codable {
    var categories: [Category]
    var topics: [Topic]
}

struct User: Codable, Equatable {
    var email: String
    var name: String
    var needsVerification: Bool
    var subscriptionRequired: Bool
    var accessUntil: Date?
    var trialDays: Int
    var trialReminder: Int?
    var canReadAll: Bool
}

struct SignedIn: Codable {
    var token: String
    var user: User
}

struct Score: Codable {
    var rating: Double
    var ratings: Int
}

struct AudioLink: Codable {
    var url: URL
}
