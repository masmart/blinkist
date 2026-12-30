import Foundation

/// The small part of HTML that book texts use, read without a web view.
struct BookText: Equatable {
    enum Kind: Equatable {
        case paragraph, heading, quote
        case item(marker: String)
    }

    struct Run: Equatable {
        var text: String
        var bold = false
        var italic = false
    }

    struct Block: Equatable, Identifiable {
        var id: Int
        var kind: Kind
        var runs: [Run]

        var text: String { runs.map(\.text).joined() }
    }

    private(set) var blocks: [Block] = []

    var plain: String { blocks.map(\.text).joined(separator: "\n") }

    init(html: String) {
        var reader = Reader()
        reader.read(html)
        blocks = reader.blocks
    }

    private struct Reader {
        var blocks: [Block] = []
        private var runs: [Run] = []
        private var kind = Kind.paragraph
        private var bold = 0, italic = 0, quote = 0
        /// One entry for each open list; nil counts nothing and shows a dot.
        private var lists: [Int?] = []
        /// Inside `<script>` or `<style>`, whose text is not for reading.
        private var hidden: String?

        init() {}

        mutating func read(_ html: String) {
            var rest = Substring(html)
            while !rest.isEmpty {
                guard rest.first == "<" else {
                    let end = rest.firstIndex(of: "<") ?? rest.endIndex
                    add(String(rest[..<end]))
                    rest = rest[end...]
                    continue
                }
                if rest.hasPrefix("<!--") {
                    rest = rest.range(of: "-->").map { rest[$0.upperBound...] } ?? ""
                    continue
                }
                let next = rest.dropFirst().first
                guard let next, next.isASCII, next.isLetter || next == "/" || next == "!",
                      let end = rest.firstIndex(of: ">") else {
                    add("<")
                    rest = rest.dropFirst()
                    continue
                }
                let inside = rest[rest.index(after: rest.startIndex)..<end]
                let closes = inside.hasPrefix("/")
                let name = inside.drop { $0 == "/" }.prefix { $0.isLetter || $0.isNumber }.lowercased()
                tag(name, closes: closes)
                rest = rest[rest.index(after: end)...]
            }
            finish()
        }

        private mutating func tag(_ name: String, closes: Bool) {
            if let hidden {
                if closes, name == hidden { self.hidden = nil }
                return
            }
            let step = closes ? -1 : 1
            switch name {
            case "script", "style":
                if !closes { hidden = name }
            case "b", "strong":
                bold = max(0, bold + step)
            case "i", "em":
                italic = max(0, italic + step)
            case "br":
                runs.append(Run(text: "\n"))
            case "h1", "h2", "h3", "h4", "h5", "h6":
                finish()
                kind = closes ? ordinary : .heading
            case "blockquote":
                finish()
                quote = max(0, quote + step)
                kind = ordinary
            case "ul", "ol":
                finish()
                if closes { _ = lists.popLast() } else { lists.append(name == "ol" ? 0 : nil) }
                kind = ordinary
            case "li":
                finish()
                kind = ordinary
                guard !closes else { return }
                if let count = lists.last, let count {
                    lists[lists.count - 1] = count + 1
                    kind = .item(marker: (count + 1).fa + ".")
                } else {
                    kind = .item(marker: "•")
                }
            case "p", "div", "section", "article", "tr", "hr":
                // Some editors write <li><p>…</p></li>; the item keeps its mark.
                if case .item = kind, runs.allSatisfy({ $0.text.allSatisfy(\.isWhitespace) }) { return }
                finish()
                kind = ordinary
            default:
                break
            }
        }

        private var ordinary: Kind { quote > 0 ? .quote : .paragraph }

        private mutating func add(_ raw: String) {
            guard hidden == nil else { return }
            var text = ""
            var spaced = runs.last?.text.last.map { $0 == " " || $0 == "\n" } ?? true
            for character in decode(raw) {
                // Half-spaces and no-break spaces matter in Persian; keep them.
                if " \n\t\r\r\n".contains(character) {
                    if !spaced { text.append(" ") }
                    spaced = true
                } else {
                    text.append(character)
                    spaced = false
                }
            }
            guard !text.isEmpty else { return }
            if let last = runs.last, last.bold == (bold > 0), last.italic == (italic > 0) {
                runs[runs.count - 1].text += text
            } else {
                runs.append(Run(text: text, bold: bold > 0, italic: italic > 0))
            }
        }

        private mutating func finish() {
            defer { runs = [] }
            while let last = runs.last {
                let kept = last.text.reversed().drop { $0 == " " || $0 == "\n" }.reversed()
                if kept.isEmpty { runs.removeLast(); continue }
                runs[runs.count - 1].text = String(kept)
                break
            }
            while let first = runs.first {
                let kept = first.text.drop { $0 == " " || $0 == "\n" }
                if kept.isEmpty { runs.removeFirst(); continue }
                runs[0].text = String(kept)
                break
            }
            if !runs.isEmpty { blocks.append(Block(id: blocks.count, kind: kind, runs: runs)) }
        }

        private func decode(_ text: String) -> String {
            guard text.contains("&") else { return text }
            let named = [
                "amp": "&", "lt": "<", "gt": ">", "quot": "\"", "apos": "'", "nbsp": "\u{A0}", "zwnj": "\u{200C}",
                "zwj": "\u{200D}", "rlm": "\u{200F}", "lrm": "\u{200E}", "laquo": "«", "raquo": "»", "hellip": "…",
                "mdash": "—", "ndash": "–", "lsquo": "‘", "rsquo": "’", "ldquo": "“", "rdquo": "”", "shy": "",
            ]
            var result = "", rest = Substring(text)
            while let start = rest.firstIndex(of: "&") {
                result += rest[..<start]
                rest = rest[rest.index(after: start)...]
                guard let end = rest.prefix(10).firstIndex(of: ";") else { result += "&"; continue }
                let name = rest[..<end]
                var value = named[String(name)]
                if value == nil, name.hasPrefix("#") {
                    let digits = name.dropFirst()
                    let code = digits.lowercased().hasPrefix("x") ? UInt32(digits.dropFirst(), radix: 16) : UInt32(digits)
                    value = code.flatMap(Unicode.Scalar.init).map { String(Character($0)) }
                }
                guard let value else { result += "&"; continue }
                result += value
                rest = rest[rest.index(after: end)...]
            }
            return result + rest
        }
    }
}
