import SwiftUI
import UIKit

extension NSAttributedString.Key {
    /// List marks are drawn as text but are not part of what the reader selects.
    static let listMark = NSAttributedString.Key("app.ketabch.listMark")
}

extension BookText {
    func attributed(size: CGFloat, color: UIColor) -> NSMutableAttributedString {
        let result = NSMutableAttributedString()
        for (index, block) in blocks.enumerated() {
            let paragraph = NSMutableParagraphStyle()
            paragraph.baseWritingDirection = .rightToLeft
            paragraph.alignment = .right
            paragraph.lineHeightMultiple = 1.45
            paragraph.paragraphSpacing = size * 0.8
            var blockSize = size, weight = UIFont.Weight.regular
            switch block.kind {
            case .paragraph:
                break
            case .heading:
                blockSize = size * 1.2
                weight = .bold
                paragraph.paragraphSpacingBefore = index == 0 ? 0 : size * 0.6
            case .quote:
                paragraph.firstLineHeadIndent = size
                paragraph.headIndent = size
                weight = .medium
            case .item(let marker):
                let indent = size * 1.7
                paragraph.headIndent = indent
                paragraph.tabStops = [NSTextTab(textAlignment: .natural, location: indent)]
                paragraph.paragraphSpacing = size * 0.45
                result.append(NSAttributedString(string: marker + "\t", attributes: [
                    .font: UIFont.systemFont(ofSize: blockSize), .foregroundColor: color,
                    .paragraphStyle: paragraph, .listMark: true,
                ]))
            }
            for run in block.runs {
                var style: [NSAttributedString.Key: Any] = [
                    .font: UIFont.systemFont(ofSize: blockSize, weight: run.bold ? .bold : weight),
                    .foregroundColor: color, .paragraphStyle: paragraph,
                ]
                // Persian type has no italic; a slight slant marks the words.
                if run.italic { style[.obliqueness] = 0.12 }
                // A line break inside a paragraph must not start a new one.
                result.append(NSAttributedString(string: run.text.replacingOccurrences(of: "\n", with: "\u{2028}"), attributes: style))
            }
            if index < blocks.count - 1 {
                result.append(NSAttributedString(string: "\n", attributes: [.paragraphStyle: paragraph, .font: UIFont.systemFont(ofSize: blockSize)]))
            }
        }
        return result
    }
}

extension NSAttributedString {
    private static func isSpace(_ unit: UInt16) -> Bool {
        Unicode.Scalar(unit).map(CharacterSet.whitespacesAndNewlines.contains) ?? false
    }

    /// Finds a saved highlight by comparing letters, whatever the spacing.
    func range(ofHighlight text: String) -> NSRange? {
        let wanted = text.utf16.filter { !Self.isSpace($0) }
        guard !wanted.isEmpty else { return nil }
        var letters: [UInt16] = [], places: [Int] = []
        let source = string as NSString
        enumerateAttribute(.listMark, in: NSRange(location: 0, length: length)) { mark, range, _ in
            guard mark == nil else { return }
            for index in range.location..<NSMaxRange(range) {
                let unit = source.character(at: index)
                if !Self.isSpace(unit) { letters.append(unit); places.append(index) }
            }
        }
        guard letters.count >= wanted.count else { return nil }
        for start in 0...(letters.count - wanted.count)
        where letters[start] == wanted[0] && letters[start..<(start + wanted.count)].elementsEqual(wanted) {
            let first = places[start], last = places[start + wanted.count - 1]
            return NSRange(location: first, length: last - first + 1)
        }
        return nil
    }

    /// The words in a selection, without list marks and extra spaces.
    func words(in range: NSRange) -> String {
        var text = ""
        enumerateAttribute(.listMark, in: range) { mark, part, _ in
            text += mark == nil ? (string as NSString).substring(with: part) : " "
        }
        return text.components(separatedBy: .whitespacesAndNewlines).filter { !$0.isEmpty }.joined(separator: " ")
    }
}

/// Selectable text that can be highlighted.
struct TextPage: UIViewRepresentable {
    var text: BookText
    var size: CGFloat
    var color: UIColor
    var mark: UIColor
    var highlights: [Highlight]
    var add: (String) -> Void
    var remove: (Highlight) -> Void

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeUIView(context: Context) -> UITextView {
        let view = UITextView()
        view.isEditable = false
        view.isScrollEnabled = false
        view.backgroundColor = .clear
        view.textContainerInset = .zero
        view.textContainer.lineFragmentPadding = 0
        view.semanticContentAttribute = .forceRightToLeft
        view.delegate = context.coordinator
        view.accessibilityIdentifier = "idea-text"
        view.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        return view
    }

    func updateUIView(_ view: UITextView, context: Context) {
        let coordinator = context.coordinator
        let old = coordinator.page
        coordinator.page = self
        // Setting the text again would drop the reader's selection.
        guard coordinator.isNew || old.text != text || old.size != size || old.color != color || old.highlights != highlights else { return }
        coordinator.isNew = false
        coordinator.measured = nil
        let drawn = text.attributed(size: size, color: color)
        coordinator.marked = highlights.compactMap { item in drawn.range(ofHighlight: item.text).map { (item, $0) } }
        for (_, range) in coordinator.marked { drawn.addAttribute(.backgroundColor, value: mark, range: range) }
        view.attributedText = drawn
        view.invalidateIntrinsicContentSize()
    }

    func sizeThatFits(_ proposal: ProposedViewSize, uiView: UITextView, context: Context) -> CGSize? {
        guard let width = proposal.width, width > 0, width.isFinite else { return nil }
        // Every idea of the book is on one page, so measure each text once.
        if let measured = context.coordinator.measured, measured.width == width { return measured }
        let size = CGSize(width: width, height: ceil(uiView.sizeThatFits(CGSize(width: width, height: .greatestFiniteMagnitude)).height))
        context.coordinator.measured = size
        return size
    }

    final class Coordinator: NSObject, UITextViewDelegate {
        var page: TextPage
        var isNew = true
        var measured: CGSize?
        var marked: [(Highlight, NSRange)] = []

        init(_ page: TextPage) { self.page = page }

        func textView(_ textView: UITextView, editMenuForTextIn range: NSRange, suggestedActions: [UIMenuElement]) -> UIMenu? {
            let chosen = marked.filter { NSIntersectionRange($0.1, range).length > 0 }.map(\.0)
            let action: UIAction
            if chosen.isEmpty {
                let words = textView.attributedText.words(in: range)
                guard !words.isEmpty else { return UIMenu(children: suggestedActions) }
                action = UIAction(title: "هایلایت", image: UIImage(systemName: "highlighter")) { [weak self] _ in
                    textView.selectedTextRange = nil
                    self?.page.add(words)
                }
            } else {
                action = UIAction(title: "حذف هایلایت", image: UIImage(systemName: "eraser")) { [weak self] _ in
                    textView.selectedTextRange = nil
                    chosen.forEach { self?.page.remove($0) }
                }
            }
            return UIMenu(children: [action] + suggestedActions)
        }
    }
}

/// Descriptions and biographies: the same text, in plain views.
struct RichText: View {
    let text: BookText

    init(_ html: String) { text = BookText(html: html) }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            ForEach(text.blocks) { block in
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    if case .item(let marker) = block.kind { Text(marker) }
                    block.runs.reduce(Text("")) { sum, run in
                        let part = Text(run.text)
                        return sum + (run.bold || block.kind == .heading ? part.bold() : part)
                    }
                }
                .padding(.leading, block.kind == .quote ? 14 : 0)
            }
        }
        .lineSpacing(5)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}
