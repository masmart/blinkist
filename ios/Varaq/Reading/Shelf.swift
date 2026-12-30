import Foundation
import Observation

/// Books kept on the device, and progress waiting to reach the server.
@MainActor
@Observable
final class Shelf {
    /// Where someone was in a book.
    struct Report: Codable, Equatable {
        var order: Int
        var second: Int
        var finished: Bool
        var date: Date
    }

    private(set) var copies: [String: BookContent] = [:]
    /// The part of each running download that is done, from 0 to 1.
    private(set) var downloads: [String: Double] = [:]

    @ObservationIgnored private(set) var reports: [String: Report] = [:]
    @ObservationIgnored private let server: Server
    @ObservationIgnored private let folder: URL
    @ObservationIgnored private var tasks: [String: Task<Void, Error>] = [:]
    @ObservationIgnored private var sending = false

    init(server: Server, folder: URL = .applicationSupportDirectory.appending(path: "Shelf", directoryHint: .isDirectory)) {
        self.server = server
        self.folder = folder
        prepareFolder()
        reports = read("reports.json") ?? [:]
        for name in (try? FileManager.default.contentsOfDirectory(atPath: folder.path)) ?? [] {
            guard let content: BookContent = read("\(name)/content.json") else { continue }
            if Self.isValid(content) { copies[content.book.slug] = content } else { delete(content.book.slug) }
        }
    }

    // Reading -----------------------------------------------------------------

    /// The newest text the server has, or the copy on this device.
    func content(_ slug: String) async throws -> BookContent {
        let copy = copy(slug)
        do {
            var fresh: BookContent = try await server.get("books/\(slug)/content", timeout: copy == nil ? 20 : 5)
            if copies[slug] != nil, fresh.expires != nil {
                copies[slug] = fresh
                write(fresh, to: "\(slug)/content.json")
            }
            if let waiting = reports[slug] { fresh.progress = Self.progress(waiting) }
            return fresh
        } catch let error as ServerError {
            if error.isOffline, var copy {
                if let waiting = reports[slug] { copy.progress = Self.progress(waiting) }
                return copy
            }
            // The subscription behind this copy has ended.
            if error.code == "subscription" { remove(slug) }
            throw error
        }
    }

    func copy(_ slug: String) -> BookContent? {
        guard let content = copies[slug] else { return nil }
        guard Self.isValid(content) else { remove(slug); return nil }
        return content
    }

    func audioFile(_ slug: String, _ order: Int) -> URL? {
        guard copy(slug) != nil else { return nil }
        return savedAudio(slug, order)
    }

    /// The file on this device, or a link that works for a few hours.
    func audio(_ slug: String, _ order: Int) async throws -> URL {
        if let file = audioFile(slug, order) { return file }
        let link: AudioLink = try await server.get("books/\(slug)/audio/\(order)")
        return link.url
    }

    // Copies ------------------------------------------------------------------

    func download(_ slug: String) async throws {
        guard tasks[slug] == nil else { return }
        downloads[slug] = 0
        let task = Task { try await fetch(slug) }
        tasks[slug] = task
        defer { tasks[slug] = nil; downloads[slug] = nil }
        do {
            try await task.value
        } catch {
            if copies[slug] == nil { delete(slug) }
            throw error
        }
    }

    private func fetch(_ slug: String) async throws {
        let content: BookContent = try await server.get("books/\(slug)/content")
        guard content.expires != nil else { throw ServerError(code: "signed_out", message: "برای ذخیرهٔ کتاب وارد حساب خود شوید.") }
        try FileManager.default.createDirectory(at: folder.appending(path: slug), withIntermediateDirectories: true)
        if let cover = content.book.cover { _ = await ImageStore.shared.image(cover) }
        let parts = content.ideas.filter(\.hasAudio)
        for (done, part) in parts.enumerated() {
            let link: AudioLink = try await server.get("books/\(slug)/audio/\(part.order)")
            let temporary: URL, response: URLResponse
            do {
                (temporary, response) = try await URLSession.shared.download(from: link.url)
            } catch let error as URLError {
                throw error.code == .cancelled ? CancellationError() : ServerError.offline
            }
            guard (response as? HTTPURLResponse)?.statusCode == 200 else { throw ServerError.unreadable }
            try Task.checkCancellation()
            // AVPlayer needs the right ending to know what the file is.
            let ending = link.url.pathExtension.isEmpty ? "mp3" : link.url.pathExtension.lowercased()
            if let old = savedAudio(slug, part.order) { try? FileManager.default.removeItem(at: old) }
            try FileManager.default.moveItem(at: temporary, to: folder.appending(path: "\(slug)/\(part.order).\(ending)"))
            downloads[slug] = Double(done + 1) / Double(parts.count)
        }
        try Task.checkCancellation()
        // Written last: a folder without it is an unfinished download.
        write(content, to: "\(slug)/content.json")
        copies[slug] = content
    }

    func remove(_ slug: String) {
        tasks[slug]?.cancel()
        copies[slug] = nil
        delete(slug)
    }

    /// Forget everything, as when someone signs out.
    func clear() {
        tasks.values.forEach { $0.cancel() }
        copies = [:]
        reports = [:]
        try? FileManager.default.removeItem(at: folder)
        prepareFolder()
    }

    var size: Int64 {
        let files = FileManager.default.enumerator(at: folder, includingPropertiesForKeys: [.fileSizeKey])
        return (files?.allObjects as? [URL] ?? []).reduce(0) { sum, file in
            sum + Int64((try? file.resourceValues(forKeys: [.fileSizeKey]))?.fileSize ?? 0)
        }
    }

    func update(_ slug: String, highlights: [Highlight]) {
        guard var content = copies[slug] else { return }
        content.highlights = highlights
        copies[slug] = content
        write(content, to: "\(slug)/content.json")
    }

    // Progress ----------------------------------------------------------------

    func report(_ slug: String, order: Int, second: Double, finished: Bool = false) {
        guard server.token != nil else { return }
        let report = Report(order: order, second: Int(second.isFinite ? max(0, second) : 0), finished: finished, date: .now)
        reports[slug] = report
        write(reports, to: "reports.json")
        if var content = copies[slug] {
            content.progress = Self.progress(report)
            copies[slug] = content
        }
        Task { await sendReports() }
    }

    /// Send what is waiting. What cannot be sent now waits for the next try.
    func sendReports() async {
        guard !sending, server.token != nil else { return }
        sending = true
        defer { sending = false }
        while let (slug, report) = reports.first {
            var body: [String: Any] = ["order": report.order, "second": report.second]
            if report.finished { body["finished"] = true }
            let age = Int(Date.now.timeIntervalSince(report.date))
            if age > 5 { body["age"] = age }
            do {
                try await server.perform("PUT", "books/\(slug)/progress", body)
            } catch let error as ServerError where !error.isOffline {
                // The server will never take this one.
            } catch {
                return
            }
            // A newer report may have come while this one was on its way.
            if reports[slug] == report {
                reports[slug] = nil
                write(reports, to: "reports.json")
            }
        }
    }

    // Files -------------------------------------------------------------------

    static func isValid(_ content: BookContent) -> Bool {
        content.expires.map { $0 > .now } ?? false
    }

    private static func progress(_ report: Report) -> Progress {
        Progress(order: report.order, second: report.second, percent: 0, finished: report.finished)
    }

    private func savedAudio(_ slug: String, _ order: Int) -> URL? {
        let files = try? FileManager.default.contentsOfDirectory(at: folder.appending(path: slug), includingPropertiesForKeys: nil)
        return files?.first { $0.deletingPathExtension().lastPathComponent == "\(order)" }
    }

    private func prepareFolder() {
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        // Everything here can be downloaded again.
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        var place = folder
        try? place.setResourceValues(values)
    }

    private func delete(_ slug: String) {
        try? FileManager.default.removeItem(at: folder.appending(path: slug))
    }

    private func read<Value: Decodable>(_ name: String) -> Value? {
        (try? Data(contentsOf: folder.appending(path: name))).flatMap { try? JSONDecoder().decode(Value.self, from: $0) }
    }

    private func write(_ value: some Encodable, to name: String) {
        // Playback continues behind the lock screen, so the file must stay open to it.
        try? JSONEncoder().encode(value).write(
            to: folder.appending(path: name), options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication]
        )
    }
}
