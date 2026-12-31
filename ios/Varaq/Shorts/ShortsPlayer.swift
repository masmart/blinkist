import AVFoundation
import Observation
import UIKit

extension Short {
    /// The screens of a short, in this order.
    enum Stage: Hashable {
        case cover, about, speech, question, answer, takeaways
    }

    var stages: [Stage] {
        var stages: [Stage] = [.cover]
        if !about.isEmpty { stages.append(.about) }
        if speech != nil { stages.append(.speech) }
        if question != nil { stages += [.question, .answer] }
        return stages + [.takeaways]
    }
}

/// Which word is being said. Nobody stored the times of the words, so each
/// takes a part of the recording that suits its length.
struct SpokenWords {
    static let shown = 9

    let list: [String]
    private let ends: [Double]

    init(_ text: String) {
        list = text.split(whereSeparator: \.isWhitespace).map(String.init)
        // The space after a word counts too, and a sentence ends with a breath.
        let sizes = list.map { word -> Double in
            let isEnd = word.last.map { ".!؟?:؛".contains($0) } ?? false
            return Double(word.count) + (isEnd ? 5 : 1)
        }
        let total = max(1, sizes.reduce(0, +))
        var sum = 0.0
        ends = sizes.map { size -> Double in
            sum += size
            return sum / total
        }
    }

    func index(at part: Double) -> Int {
        ends.firstIndex { part < $0 } ?? max(0, list.count - 1)
    }

    /// The few words on screen together with this one.
    func page(of index: Int) -> Range<Int> {
        let start = index / Self.shown * Self.shown
        return min(start, list.count)..<min(start + Self.shown, list.count)
    }
}

/// Moves through the stages of the short on screen, by itself or by hand.
@MainActor
@Observable
final class ShortsPlayer {
    private(set) var short: Short?
    /// Seconds into the stage on screen.
    private(set) var elapsed = 0.0
    private(set) var length = 0.0
    var isPaused = false { didSet { playVoice() } }
    /// False while another place or page of the app is in front.
    var isActive = false { didSet { if isActive != oldValue { playVoice() } } }

    /// Kept for each short, so that one scrolled away stays as it was left.
    private var places: [String: Int] = [:]
    private var choices: [String: Int] = [:]

    @ObservationIgnored let log: ShortsLog
    /// Called before a voice starts, to quiet the main player.
    @ObservationIgnored var onVoice: () -> Void = {}
    @ObservationIgnored private let voice = AVPlayer()
    @ObservationIgnored private let isStill: Bool

    init(log: ShortsLog, isStill: Bool = false) {
        self.log = log
        self.isStill = isStill
    }

    func stage(of short: Short) -> Short.Stage {
        short.stages[min(places[short.id] ?? 0, short.stages.count - 1)]
    }

    func choice(in short: Short) -> Int? { choices[short.id] }

    func open(_ short: Short?) {
        guard short?.id != self.short?.id else { return }
        self.short = short
        isPaused = false
        begin()
    }

    /// False when there is no further stage.
    @discardableResult
    func next() -> Bool { go(1) }

    func back() {
        guard let short else { return }
        // The answer is known by now, so asking again makes no sense.
        let stage = self.stage(of: short)
        go(stage == .takeaways && short.question != nil ? -2 : -1)
        if self.stage(of: short) == .question { choices[short.id] = nil }
    }

    func answer(_ option: Int) {
        guard let short, stage(of: short) == .question else { return }
        choices[short.id] = option
        next()
    }

    func move(by seconds: Double) {
        guard let short else { return }
        let target = elapsed + seconds
        if target >= length, length > 0 { next(); return }
        elapsed = max(0, target)
        if stage(of: short) == .speech {
            voice.seek(to: CMTime(seconds: elapsed, preferredTimescale: 600), toleranceBefore: .zero, toleranceAfter: .zero)
        }
    }

    /// Called several times a second while the page is on screen.
    func tick(_ seconds: Double) {
        guard isActive, !isPaused, let short else { return }
        let stage = self.stage(of: short)
        guard stage != .takeaways else { return }
        if stage == .speech, let item = voice.currentItem, item.status != .failed {
            guard item.status == .readyToPlay else { return }
            if item.duration.seconds.isFinite { length = item.duration.seconds }
            let now = voice.currentTime().seconds
            if now.isFinite { elapsed = now }
        } else {
            elapsed = min(length, elapsed + seconds)
        }
        // With VoiceOver, the page must not change under the finger.
        if length > 0, elapsed >= length - 0.05, !isStill, !UIAccessibility.isVoiceOverRunning { next() }
    }

    func stop() {
        isActive = false
        voice.pause()
    }

    // Stages --------------------------------------------------------------------

    @discardableResult
    private func go(_ steps: Int) -> Bool {
        guard let short else { return false }
        let place = (places[short.id] ?? 0) + steps
        guard place < short.stages.count else { return false }
        places[short.id] = max(0, place)
        begin()
        return true
    }

    private func begin() {
        elapsed = 0
        length = 0
        voice.replaceCurrentItem(with: nil)
        guard let short else { return }
        switch stage(of: short) {
        case .cover: length = 4
        case .about: length = Self.reading(short.about)
        case .question: length = 15
        case .answer: length = 4
        case .speech:
            // Used when the recording cannot be opened.
            length = Self.reading(short.speech?.text ?? "")
            if let address = short.speech?.audio { voice.replaceCurrentItem(with: AVPlayerItem(url: address)) }
        case .takeaways: log.watch(short.id)
        }
        playVoice()
    }

    private func playVoice() {
        guard isActive, !isPaused, voice.currentItem != nil else { return voice.pause() }
        onVoice()
        try? AVAudioSession.sharedInstance().setCategory(.playback, mode: .spokenAudio)
        voice.play()
    }

    /// Time to read this without haste.
    static func reading(_ text: String) -> Double {
        max(6, Double(text.split(whereSeparator: \.isWhitespace).count) / 3 + 2)
    }
}
