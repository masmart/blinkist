import UIKit
import XCTest
@testable import Varaq

/// Answers requests without a network.
final class FakeSite: URLProtocol {
    static var answer: (URLRequest) throws -> (Int, String) = { _ in (200, "{}") }
    static var requests: [String] = []

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}

    override func startLoading() {
        Self.requests.append("\(request.httpMethod!) \(request.url!.path())")
        do {
            let (status, body) = try Self.answer(request)
            client?.urlProtocol(self, didReceive: HTTPURLResponse(url: request.url!, statusCode: status, httpVersion: nil, headerFields: nil)!, cacheStoragePolicy: .notAllowed)
            client?.urlProtocol(self, didLoad: Data(body.utf8))
            client?.urlProtocolDidFinishLoading(self)
        } catch {
            client?.urlProtocol(self, didFailWithError: error)
        }
    }

    @MainActor static func server() -> Server {
        let settings = URLSessionConfiguration.ephemeral
        settings.protocolClasses = [FakeSite.self]
        requests = []
        return Server(site: URL(string: "https://site.test")!, connection: URLSession(configuration: settings))
    }
}

final class TextTests: XCTestCase {
    func testFontsAreInTheApp() {
        for name in [Typeface.name(bold: false), Typeface.name(bold: true)] { XCTAssertNotNil(UIFont(name: name, size: 17), name) }
    }

    func testReadsBlocks() {
        let text = BookText(html: "<h2>عنوان</h2><p>یک <strong>مهم</strong>\n و&zwnj;ها &amp; &#1587;</p><ul><li>الف</li><li><p>ب</p></li></ul><ol><li>ج</li></ol><blockquote><p>نقل</p></blockquote>")
        XCTAssertEqual(text.blocks.map(\.kind), [.heading, .paragraph, .item(marker: "•"), .item(marker: "•"), .item(marker: "۱."), .quote])
        XCTAssertEqual(text.blocks[1].text, "یک مهم و\u{200C}ها & س")
        XCTAssertEqual(text.blocks[1].runs.map(\.bold), [false, true, false])
    }

    func testSurvivesBrokenMarkup() {
        XCTAssertEqual(BookText(html: "۲ < ۳ و <b>باز").plain, "۲ < ۳ و باز")
        XCTAssertEqual(BookText(html: "<script>alert(1)</script><style>p{}</style><!-- x --><p>متن</p>").plain, "متن")
        XCTAssertEqual(BookText(html: "<p></p><p> &nbsp</p><").plain, "&nbsp\n<")
        XCTAssertTrue(BookText(html: "").blocks.isEmpty)
    }

    func testFindsHighlightsAcrossListItems() {
        let drawn = BookText(html: "<p>آغاز سخن</p><ul><li>نخست</li><li>دوم</li></ul>").attributed(size: 18, color: .black)
        let whole = drawn.words(in: NSRange(location: 0, length: drawn.length))
        XCTAssertEqual(whole, "آغاز سخن نخست دوم")
        XCTAssertEqual(drawn.range(ofHighlight: "سخن  نخست").map(drawn.words), "سخن نخست")
        XCTAssertNil(drawn.range(ofHighlight: "نیست"))
        XCTAssertNil(drawn.range(ofHighlight: "  "))
    }

    func testBookTimeline() {
        let guess = Timeline(known: [nil, nil], sizes: [140, 280])
        XCTAssertEqual(guess.lengths, [10, 20])
        // What is measured sets the pace for the rest.
        let line = Timeline(known: [30, nil, 12], sizes: [100, 50, 20])
        XCTAssertEqual(line.lengths, [30, 17.5, 12])
        XCTAssertEqual(line.start(of: 2), 47.5)
        XCTAssertEqual(line.place(at: 31).index, 1)
        XCTAssertEqual(line.place(at: 31).second, 1)
        XCTAssertEqual(line.place(at: 999).index, 2)
        XCTAssertEqual(line.place(at: -5).second, 0)
        XCTAssertEqual(Timeline(known: [], sizes: []).place(at: 3).index, 0)
    }

    func testPersianNumbers() {
        XCTAssertEqual(75.0.clock, "۱:۱۵")
        XCTAssertEqual(3725.0.clock, "۱:۰۲:۰۵")
        XCTAssertEqual(Double.nan.clock, "۰:۰۰")
        XCTAssertEqual(Date(timeIntervalSince1970: 1_798_156_800).fa, "۴ دی ۱۴۰۵")
    }
}

@MainActor
final class ShelfTests: XCTestCase {
    private var folder: URL!
    private let book = #"{"slug":"a","title":"ت","author":"ن","tagline":"","cover":null,"minutes":5,"ideas":1,"rating":4.5,"ratings":2,"has_audio":false}"#

    override func setUp() async throws {
        folder = .temporaryDirectory.appending(path: UUID().uuidString)
    }

    private func content(expires: String) -> String {
        #"{"book":\#(book),"expires":"\#(expires)","ideas":[{"id":1,"order":0,"title":"م","html":"<p>x</p>","has_audio":false}],"highlights":[],"progress":null}"#
    }

    private func makeShelf(_ server: Server) -> Shelf {
        server.token = "t"
        return Shelf(server: server, folder: folder)
    }

    func testCopyOpensOfflineAndAfterRestart() async throws {
        let server = FakeSite.server()
        FakeSite.answer = { _ in (200, self.content(expires: "2999-01-01T00:00:00Z")) }
        try await makeShelf(server).download("a")
        FakeSite.answer = { _ in throw URLError(.notConnectedToInternet) }
        let shelf = makeShelf(server)
        let opened = try await shelf.content("a")
        XCTAssertEqual(opened.ideas.count, 1)
        XCTAssertGreaterThan(shelf.size, 0)
        do {
            _ = try await shelf.content("b")
            XCTFail("There is no copy of b")
        } catch let error as ServerError { XCTAssertTrue(error.isOffline) }
        shelf.clear()
        XCTAssertTrue(makeShelf(server).copies.isEmpty)
    }

    func testCopyEndsWithTheSubscription() async throws {
        let server = FakeSite.server()
        FakeSite.answer = { _ in (200, self.content(expires: "2020-01-01T00:00:00Z")) }
        let shelf = makeShelf(server)
        try await shelf.download("a")
        XCTAssertNil(shelf.copy("a"), "An expired copy must not open")
        FakeSite.answer = { _ in (200, self.content(expires: "2999-01-01T00:00:00Z")) }
        try await shelf.download("a")
        FakeSite.answer = { _ in (403, #"{"code":"subscription","message":"x"}"#) }
        do { _ = try await shelf.content("a"); XCTFail("The server refused") } catch {}
        XCTAssertNil(shelf.copy("a"))
    }

    func testProgressWaitsForAConnection() async throws {
        let server = FakeSite.server()
        FakeSite.answer = { _ in throw URLError(.timedOut) }
        let shelf = makeShelf(server)
        shelf.report("a", order: 2, second: 31.7)
        await shelf.sendReports()
        XCTAssertEqual(makeShelf(server).reports["a"]?.second, 31)
        FakeSite.answer = { _ in (200, "{}") }
        try await Task.sleep(for: .milliseconds(200))
        await shelf.sendReports()
        XCTAssertTrue(shelf.reports.isEmpty)
        XCTAssertTrue(makeShelf(server).reports.isEmpty)
        XCTAssertEqual(FakeSite.requests.last, "PUT /api/v1/books/a/progress")
    }

    func testRefusedProgressIsDropped() async throws {
        let server = FakeSite.server()
        FakeSite.answer = { _ in (400, #"{"code":"invalid","message":"x"}"#) }
        let shelf = makeShelf(server)
        shelf.report("a", order: 2, second: 0)
        try await Task.sleep(for: .milliseconds(300))
        await shelf.sendReports()
        XCTAssertTrue(shelf.reports.isEmpty)
    }

    func testReadingIsTriedAgainButWritingIsNot() async throws {
        let server = FakeSite.server()
        FakeSite.answer = { _ in
            if FakeSite.requests.count == 1 { throw URLError(.networkConnectionLost) }
            return (200, #"{"items":[],"total":0,"next":null}"#)
        }
        let page: BookPage = try await server.get("books")
        XCTAssertEqual(page.total, 0)
        FakeSite.requests = []
        do { try await server.perform("PUT", "books/a/saved"); XCTFail("Must fail") } catch {}
        XCTAssertEqual(FakeSite.requests.count, 1)
    }

    func testAnEndedTokenSignsOut() async throws {
        let server = FakeSite.server()
        server.token = "old"
        var ended = false
        server.onSignedOut = { ended = true }
        FakeSite.answer = { _ in (401, #"{"code":"signed_out","message":"x"}"#) }
        do { let _: User = try await server.get("me"); XCTFail("Must fail") } catch {}
        XCTAssertTrue(ended)
    }
}

@MainActor
final class TastesTests: XCTestCase {
    private func category(_ id: Int, _ key: String) -> Varaq.Category {
        Varaq.Category(id: id, name: key, slug: key, key: key)
    }

    private func storage() -> UserDefaults { UserDefaults(suiteName: UUID().uuidString)! }

    func testEveryCategoryOfTheSiteHasAnArea() {
        let names = [
            "Economics", "Nature & the Environment", "Creativity", "Management & Leadership", "Marketing & Sales", "Productivity",
            "Motivation & Inspiration", "Personal Development", "Biography & Memoir", "Sex & Relationships", "Corporate Culture",
            "Education", "Health & Nutrition", "Science", "Career & Success", "Religion & Spirituality", "Communication Skills",
            "Mindfulness & Happiness", "Entrepreneurship", "Money & Investments", "Parenting", "Philosophy",
        ]
        for name in names {
            XCTAssertTrue(Area.allCases.contains { $0.holds(category(1, name)) }, name)
        }
    }

    func testAnswersSurviveARestartAndNarrowTheCategories() {
        let storage = storage(), all = [category(1, "Science"), category(2, "Money & Investments")]
        let tastes = Tastes(storage: storage)
        XCTAssertEqual(tastes.suited(all).count, 2)
        tastes.goals = [.world]
        tastes.suggestAreas()
        XCTAssertEqual(tastes.suited(all).map(\.id), [1])
        tastes.categories = [1]
        tastes.liked = ["a"]
        let again = Tastes(storage: storage)
        XCTAssertEqual(again.areas, [.science, .culture])
        XCTAssertEqual(again.categories, [1])
        XCTAssertEqual(again.liked, ["a"])
    }

    func testAnswersMoveToTheAccount() async throws {
        let storage = storage(), server = FakeSite.server()
        storage.set(true, forKey: "installed")
        let session = Session(server: server, storage: storage), tastes = Tastes(storage: storage)
        tastes.categories = [1]
        tastes.liked = ["a", "gone"]
        await tastes.send(to: session)
        XCTAssertTrue(FakeSite.requests.isEmpty, "A guest has nowhere to send them")

        FakeSite.answer = { request in
            switch request.url!.lastPathComponent {
            case "login":
                (200, #"{"token":"t","user":{"email":"a@b.c","name":"","needs_verification":false,"subscription_required":false,"access_until":null,"trial_days":0,"can_read_all":true}}"#)
            case "interests": (200, #"{"categories":[],"topics":[]}"#)
            case "library": (200, #"{"reading":[],"saved":[],"finished":[]}"#)
            default: request.url!.path().contains("gone") ? (404, #"{"code":"not_found","message":"x"}"#) : (204, "")
            }
        }
        try await session.signIn(email: "a@b.c", password: "x")
        await tastes.send(to: session)
        XCTAssertTrue(tastes.isEmpty)
        XCTAssertTrue(FakeSite.requests.contains("PUT /api/v1/me/interests"))
        XCTAssertTrue(FakeSite.requests.contains("PUT /api/v1/books/a/saved"))
        session.signOut()
    }
}

@MainActor
final class ShortsTests: XCTestCase {
    private func storage() -> UserDefaults { UserDefaults(suiteName: UUID().uuidString)! }

    private func short(_ id: String, asks: Bool = true, categories: [Int] = [], kind: Short.Kind = .new) -> Short {
        Short(
            book: Book(slug: id, title: id, author: "", tagline: "", minutes: 1, ideas: 1, ratings: 0, hasAudio: false),
            kind: kind, headline: "h", about: "a b c", speech: nil,
            question: asks ? .init(text: "q", options: ["x", "y", "z"], answer: 1) : nil,
            takeaways: .init(title: "t", points: []), categories: categories
        )
    }

    func testAShortMovesOnByItselfAndEnds() {
        let log = ShortsLog(storage: storage()), player = ShortsPlayer(log: log), first = short("a")
        player.open(first)
        player.tick(60)
        XCTAssertEqual(player.stage(of: first), .cover, "Nothing moves while another page is in front")
        player.isActive = true
        player.isPaused = true
        player.tick(60)
        XCTAssertEqual(player.stage(of: first), .cover)
        player.isPaused = false
        for stage in [Short.Stage.about, .question, .answer, .takeaways, .takeaways] {
            player.tick(60)
            XCTAssertEqual(player.stage(of: first), stage)
        }
        XCTAssertEqual(log.watched, ["a"])
        XCTAssertFalse(player.next())
        player.back()
        XCTAssertEqual(player.stage(of: first), .question)
        player.answer(2)
        XCTAssertEqual(player.choice(in: first), 2)
        XCTAssertEqual(player.stage(of: first), .answer)
        player.open(short("b", asks: false))
        XCTAssertEqual(player.stage(of: first), .answer, "One scrolled away stays as it was")
    }

    func testMovingFifteenSeconds() {
        let player = ShortsPlayer(log: ShortsLog(storage: storage())), item = short("a", asks: false)
        player.isActive = true
        player.open(item)
        player.next()
        player.tick(3)
        player.move(by: -15)
        XCTAssertEqual(player.elapsed, 0)
        XCTAssertEqual(player.stage(of: item), .about)
        player.move(by: 15)
        XCTAssertEqual(player.stage(of: item), .takeaways)
    }

    func testFreeShortsAreCountedByDay() {
        let storage = storage(), today = Date.now
        let log = ShortsLog(storage: storage, now: today)
        for id in ["a", "b", "a"] { log.watch(id, now: today) }
        XCTAssertTrue(log.isLocked("c", free: 2))
        XCTAssertFalse(log.isLocked("a", free: 2), "A finished one opens again")
        XCTAssertFalse(log.isLocked("c", free: 0))
        XCTAssertEqual(ShortsLog(storage: storage, now: today).watched, ["a", "b"])
        let tomorrow = today.addingTimeInterval(86400)
        XCTAssertEqual(ShortsLog(storage: storage, now: tomorrow).watched, [])
        log.startDay(tomorrow)
        XCTAssertFalse(log.isLocked("c", free: 2))
    }

    func testOpinionsChangeTheOrder() {
        let storage = storage(), log = ShortsLog(storage: storage)
        let all = [short("day", kind: .today), short("a", categories: [1]), short("b", categories: [2]), short("c", categories: [2]), short("d", categories: [3])]
        XCTAssertEqual(log.sorted(all).map(\.id), ["day", "a", "b", "c", "d"])
        log.judge(all[2], true)
        log.judge(all[1], false)
        XCTAssertEqual(ShortsLog(storage: storage).sorted(all).map(\.id), ["day", "b", "c", "d"])
        log.judge(all[1], false)
        log.judge(all[2], true)
        XCTAssertEqual(log.sorted(all).map(\.id), ["day", "a", "b", "c", "d"], "The second tap takes it back")
        log.watch("day")
        XCTAssertEqual(log.sorted(all).last?.id, "day")
    }

    func testSpokenWordsFollowTheRecording() {
        let words = SpokenWords("یک دو سه. " + Array(repeating: "کلمه", count: 9).joined(separator: " "))
        XCTAssertEqual(words.list.count, 12)
        XCTAssertEqual(words.index(at: 0), 0)
        XCTAssertEqual(words.index(at: 1), 11)
        XCTAssertEqual(words.page(of: 8), 0..<9)
        XCTAssertEqual(words.page(of: 9), 9..<12)
        XCTAssertEqual(SpokenWords("").page(of: SpokenWords("").index(at: 0.5)), 0..<0)
    }
}
