import UIKit
import XCTest
@testable import Ketabch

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
