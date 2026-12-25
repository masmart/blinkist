import Foundation
import OSLog

private let log = Logger(subsystem: "app.ketabch.ios", category: "server")

struct ServerError: LocalizedError, Decodable {
    var code: String
    var message: String

    var errorDescription: String? { message }
    var isOffline: Bool { code == "offline" }

    static let offline = ServerError(code: "offline", message: "به اینترنت وصل نیستید یا سرور پاسخ نمی‌دهد.")
    static let unreadable = ServerError(code: "unreadable", message: "مشکلی از سمت ماست. کمی بعد دوباره تلاش کنید.")
}

/// Talks to `/api/v1` of the website.
@MainActor
final class Server {
    let site: URL
    var token: String?
    /// Called when the server no longer accepts the current token.
    var onSignedOut: () -> Void = {}

    private let connection: URLSession

    init(site: URL, connection: URLSession? = nil) {
        self.site = site
        self.connection = connection ?? {
            let settings = URLSessionConfiguration.default
            settings.httpShouldSetCookies = false
            settings.httpCookieAcceptPolicy = .never
            settings.requestCachePolicy = .reloadIgnoringLocalCacheData
            settings.urlCache = nil
            return URLSession(configuration: settings)
        }()
    }

    /// The book's page on the website.
    func page(of book: Book) -> URL { site.appending(path: "book").appending(path: book.slug) }

    static let decoder: JSONDecoder = {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        decoder.dateDecodingStrategy = .iso8601
        return decoder
    }()

    func get<Answer: Decodable>(_ path: String, _ query: [String: String] = [:], timeout: TimeInterval = 20) async throws -> Answer {
        try decode(await request("GET", path, query: query, timeout: timeout))
    }

    func send<Answer: Decodable>(_ method: String, _ path: String, _ body: [String: Any] = [:]) async throws -> Answer {
        try decode(await request(method, path, body: body))
    }

    func perform(_ method: String, _ path: String, _ body: [String: Any] = [:]) async throws {
        _ = try await request(method, path, body: body)
    }

    private func decode<Answer: Decodable>(_ data: Data) throws -> Answer {
        do {
            return try Self.decoder.decode(Answer.self, from: data)
        } catch {
            assertionFailure("\(error)")
            throw ServerError.unreadable
        }
    }

    /// Phones lose a connection for a moment all the time. Reading again is
    /// harmless, so try once more, unless a copy on the device is waiting.
    private func answer(to request: URLRequest) async throws -> (Data, URLResponse) {
        do {
            return try await connection.data(for: request)
        } catch let error as URLError where request.httpMethod == "GET" && request.timeoutInterval > 10
            && [.timedOut, .networkConnectionLost].contains(error.code) {
            return try await connection.data(for: request)
        }
    }

    private func request(
        _ method: String, _ path: String, query: [String: String] = [:], body: [String: Any]? = nil, timeout: TimeInterval = 20
    ) async throws -> Data {
        var address = site.appending(path: "api/v1").appending(path: path)
        if !query.isEmpty {
            address.append(queryItems: query.sorted { $0.key < $1.key }.map { URLQueryItem(name: $0.key, value: $0.value) })
        }
        var request = URLRequest(url: address, timeoutInterval: timeout)
        request.httpMethod = method
        if let body, method != "DELETE" {
            request.httpBody = try JSONSerialization.data(withJSONObject: body)
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let used = token
        if let used { request.setValue("Bearer \(used)", forHTTPHeaderField: "Authorization") }

        let data: Data, response: URLResponse
        do {
            (data, response) = try await answer(to: request)
        } catch let error as URLError where error.code == .cancelled {
            throw CancellationError()
        } catch let error as URLError {
            log.error("\(method) \(path): \(error.localizedDescription)")
            throw ServerError.offline
        }
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        guard !(200..<300).contains(status) else { return data }
        // A proxy answers 502 to 504 while the site itself is down.
        if (502...504).contains(status) { throw ServerError.offline }
        let error = (try? Self.decoder.decode(ServerError.self, from: data)) ?? .unreadable
        if error.code == "signed_out", let used, used == token { onSignedOut() }
        throw error
    }
}
