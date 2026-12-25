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
    var reading: [Reading]
    var recommended: [Book]
    var popular: [Book]
    var latest: [Book]
    var categories: [Category]
    var topics: [Topic]
    var collections: [BookSet]
    /// Days a new reader can try everything; missing on older servers.
    var trialDays: Int?
}

struct BookPage: Codable {
    var items: [Book]
    var total: Int
    var next: Int?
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

struct BookHighlights: Codable, Identifiable {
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
