import AVFoundation
import MediaPlayer
import Observation
import UIKit

/// Plays the ideas of one book after another, also behind the lock screen.
@MainActor
@Observable
final class Player {
    enum Sleep: Equatable {
        case endOfIdea
        case at(Date)
    }

    static let speeds: [Double] = [0.75, 1, 1.25, 1.5, 1.75, 2]
    static let skip = 15.0

    private(set) var book: Book?
    /// Only the parts of the book that have audio.
    private(set) var ideas: [Idea] = []
    private(set) var order = 0
    /// What the listener asked for; the sound may still be loading.
    private(set) var isPlaying = false
    private(set) var isWaiting = false
    private(set) var time = 0.0
    private(set) var duration = 0.0
    private(set) var problem: String?
    /// Seconds of each recording measured so far.
    private var lengths: [String: Double] = [:]
    var sleep: Sleep?
    var speed: Double {
        didSet {
            UserDefaults.standard.set(speed, forKey: "speed")
            player.defaultRate = Float(speed)
            if player.rate != 0 { player.rate = Float(speed) }
            showNowPlaying()
        }
    }

    @ObservationIgnored private let shelf: Shelf
    @ObservationIgnored private let player = AVPlayer()
    @ObservationIgnored private var opening: Task<Void, Never>?
    @ObservationIgnored private var watchers: [NSKeyValueObservation] = []
    @ObservationIgnored private var itemWatcher: NSKeyValueObservation?
    @ObservationIgnored private var artwork: MPMediaItemArtwork?
    @ObservationIgnored private var lastReport = Date.distantPast
    @ObservationIgnored private var retried = false
    @ObservationIgnored private var seeking = false
    @ObservationIgnored private var stoppedByCall = false

    init(shelf: Shelf) {
        self.shelf = shelf
        let saved = UserDefaults.standard.double(forKey: "speed")
        speed = Self.speeds.contains(saved) ? saved : 1
        player.defaultRate = Float(speed)
        player.addPeriodicTimeObserver(forInterval: CMTime(value: 1, timescale: 2), queue: .main) { [weak self] time in
            MainActor.assumeIsolated { self?.tick(time.seconds) }
        }
        watchers = [player.observe(\.timeControlStatus) { [weak self] _, _ in
            Task { @MainActor in self?.checkWaiting() }
        }]
        listenToSystem()
        listenToRemote()
    }

    var idea: Idea? { ideas.first { $0.order == order } }
    var hasNext: Bool { ideas.last.map { $0.order > order } ?? false }
    var hasPrevious: Bool { ideas.first.map { $0.order < order } ?? false }

    func isOn(_ slug: String, _ order: Int) -> Bool { book?.slug == slug && self.order == order }

    // The whole book ----------------------------------------------------------

    private static func key(_ slug: String, _ order: Int) -> String { "\(slug)/\(order)" }

    /// The recordings of a book on one line. Nobody stored their lengths, so
    /// until a recording is measured the size of its text gives a fair guess.
    func timeline(_ slug: String, _ ideas: [Idea]) -> Timeline {
        Timeline(known: ideas.map { lengths[Self.key(slug, $0.order)] }, sizes: ideas.map(\.html.count))
    }

    /// Asks every recording for its length, one after another.
    func measure(_ slug: String, _ ideas: [Idea]) async {
        for idea in ideas where lengths[Self.key(slug, idea.order)] == nil {
            guard let address = try? await shelf.audio(slug, idea.order),
                  let length = try? await AVURLAsset(url: address).load(.duration).seconds,
                  length.isFinite, length > 0 else { if Task.isCancelled { return } else { continue } }
            lengths[Self.key(slug, idea.order)] = length
        }
    }

    // Controls ----------------------------------------------------------------

    func play(_ content: BookContent, order: Int, from second: Double = 0) {
        load(content, order: order, at: second, playing: true)
    }

    /// Takes a book in, ready to play from this place.
    func load(_ content: BookContent, order: Int, at second: Double, playing: Bool = false) {
        if isPlaying { report() }
        if book?.slug != content.book.slug {
            artwork = nil
            sleep = nil
            loadArtwork(content.book)
        }
        book = content.book
        ideas = content.ideas.filter(\.hasAudio)
        guard ideas.contains(where: { $0.order == order }) else { return }
        isPlaying = playing
        retried = false
        open(order, at: second)
    }

    func toggle() { isPlaying ? pause() : resume() }

    func resume() {
        guard book != nil else { return }
        if case .at(let date) = sleep, date <= .now { sleep = nil }
        isPlaying = true
        problem = nil
        activate()
        if player.currentItem == nil || player.currentItem?.status == .failed {
            retried = false
            open(order, at: time)
        } else {
            if duration > 0, time >= duration - 0.5 { seek(0) }
            player.play()
        }
        showNowPlaying()
    }

    func pause() {
        guard isPlaying else { return }
        isPlaying = false
        player.pause()
        report()
        showNowPlaying()
    }

    func seek(_ second: Double) {
        let target = min(max(0, second), duration > 0 ? duration : second)
        time = target
        seeking = true
        player.seek(to: CMTime(seconds: target, preferredTimescale: 600), toleranceBefore: .zero, toleranceAfter: .zero) { [weak self] done in
            guard done else { return }
            Task { @MainActor in
                self?.seeking = false
                self?.showNowPlaying()
            }
        }
        showNowPlaying()
    }

    /// Goes on into the idea before or after when this one is too short.
    func move(by seconds: Double) {
        let target = time + seconds
        if target < 0, let book, let previous = ideas.last(where: { $0.order < order }),
           let length = lengths[Self.key(book.slug, previous.order)] {
            go(previous.order, at: max(0, length + target), playing: isPlaying)
        } else if duration > 0, target >= duration, let next = ideas.first(where: { $0.order > order }) {
            go(next.order, at: target - duration, playing: isPlaying)
        } else {
            seek(target)
        }
    }

    func next() {
        guard let next = ideas.first(where: { $0.order > order }) else { return }
        go(next.order)
    }

    /// Like other players: first back to the start, then to the idea before.
    func previous() {
        guard time < 4, let previous = ideas.last(where: { $0.order < order }) else { return seek(0) }
        go(previous.order)
    }

    func go(_ order: Int, at second: Double = 0, playing: Bool = true) {
        guard ideas.contains(where: { $0.order == order }) else { return }
        isPlaying = playing
        retried = false
        open(order, at: second)
        if !playing { report() }
    }

    func stop() {
        if isPlaying { report() }
        opening?.cancel()
        itemWatcher = nil
        player.pause()
        player.replaceCurrentItem(with: nil)
        (book, ideas, order, isPlaying, isWaiting, time, duration, problem, sleep, artwork) = (nil, [], 0, false, false, 0, 0, nil, nil, nil)
        MPNowPlayingInfoCenter.default().nowPlayingInfo = nil
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }

    /// Moves to a place on the book's line, whether it plays or not.
    func seek(to place: (index: Int, second: Double)) {
        guard ideas.indices.contains(place.index) else { return }
        let wanted = ideas[place.index].order
        if wanted == order, player.currentItem != nil { seek(place.second) } else { go(wanted, at: place.second, playing: isPlaying) }
    }

    static func name(_ speed: Double) -> String {
        speed.formatted(.number.precision(.fractionLength(1...2)).locale(persian)) + "×"
    }

    // Loading -----------------------------------------------------------------

    private func open(_ order: Int, at second: Double) {
        guard let book else { return }
        opening?.cancel()
        itemWatcher = nil
        player.pause()
        player.replaceCurrentItem(with: nil)
        (self.order, time, duration, isWaiting, problem) = (order, second, 0, true, nil)
        activate()
        showNowPlaying()
        // Between two ideas nothing plays, and iOS might stop the app there.
        let background = UIApplication.shared.beginBackgroundTask()
        opening = Task {
            defer { UIApplication.shared.endBackgroundTask(background) }
            do {
                let address = try await shelf.audio(book.slug, order)
                try Task.checkCancellation()
                let item = AVPlayerItem(url: address)
                item.audioTimePitchAlgorithm = .timeDomain
                itemWatcher = item.observe(\.status) { [weak self] item, _ in
                    Task { @MainActor in self?.statusChanged(item) }
                }
                player.replaceCurrentItem(with: item)
                if second > 1 { await player.seek(to: CMTime(seconds: second, preferredTimescale: 600)) }
                try Task.checkCancellation()
                if isPlaying { player.play() }
            } catch is CancellationError {
                return
            } catch {
                fail(error.localizedDescription)
            }
        }
    }

    private func statusChanged(_ item: AVPlayerItem) {
        guard item === player.currentItem else { return }
        switch item.status {
        case .readyToPlay:
            let length = item.duration.seconds
            duration = length.isFinite ? length : 0
            if duration > 0, let book { lengths[Self.key(book.slug, order)] = duration }
            checkWaiting()
            showNowPlaying()
        case .failed:
            retry()
        default:
            break
        }
    }

    /// A link lives a few hours; after a long pause a fresh one is needed.
    private func retry() {
        if retried { return fail("پخش قطع شد. اتصال اینترنت را بررسی کنید.") }
        retried = true
        open(order, at: time)
    }

    private func fail(_ message: String) {
        problem = message
        isPlaying = false
        isWaiting = false
        player.pause()
        showNowPlaying()
    }

    private func checkWaiting() {
        isWaiting = isPlaying && player.timeControlStatus != .playing
    }

    private func tick(_ second: Double) {
        guard player.currentItem?.status == .readyToPlay, !seeking, second.isFinite else { return }
        time = second
        guard player.timeControlStatus == .playing else { return }
        retried = false
        if case .at(let date) = sleep, date <= .now {
            sleep = nil
            pause()
        } else if Date.now.timeIntervalSince(lastReport) > 15 {
            report()
        }
    }

    private func ended() {
        time = duration
        guard isPlaying else { return }
        if hasNext {
            let sleeps = sleep == .endOfIdea
            if sleeps {
                sleep = nil
                isPlaying = false
            }
            guard let next = ideas.first(where: { $0.order > order }) else { return }
            open(next.order, at: 0)
            report()
        } else {
            sleep = nil
            isPlaying = false
            lastReport = .now
            if let book { shelf.report(book.slug, order: order, second: 0, finished: true) }
            showNowPlaying()
        }
    }

    private func report() {
        guard let book else { return }
        lastReport = .now
        shelf.report(book.slug, order: order, second: time)
    }

    // The system --------------------------------------------------------------

    private func activate() {
        guard isPlaying else { return }
        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.playback, mode: .spokenAudio)
        try? session.setActive(true)
    }

    private func listenToSystem() {
        let center = NotificationCenter.default
        center.addObserver(forName: AVPlayerItem.didPlayToEndTimeNotification, object: nil, queue: .main) { [weak self] note in
            let item = note.object as AnyObject
            MainActor.assumeIsolated {
                guard let self, item === self.player.currentItem else { return }
                self.ended()
            }
        }
        center.addObserver(forName: AVPlayerItem.failedToPlayToEndTimeNotification, object: nil, queue: .main) { [weak self] note in
            let item = note.object as AnyObject
            MainActor.assumeIsolated {
                guard let self, item === self.player.currentItem else { return }
                self.retry()
            }
        }
        center.addObserver(forName: AVAudioSession.interruptionNotification, object: nil, queue: .main) { [weak self] note in
            let kind = (note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt).flatMap(AVAudioSession.InterruptionType.init)
            let options = AVAudioSession.InterruptionOptions(rawValue: note.userInfo?[AVAudioSessionInterruptionOptionKey] as? UInt ?? 0)
            MainActor.assumeIsolated {
                guard let self else { return }
                if kind == .began {
                    self.stoppedByCall = self.isPlaying
                    self.pause()
                } else if self.stoppedByCall {
                    self.stoppedByCall = false
                    if options.contains(.shouldResume) { self.resume() }
                }
            }
        }
        center.addObserver(forName: AVAudioSession.routeChangeNotification, object: nil, queue: .main) { [weak self] note in
            let reason = (note.userInfo?[AVAudioSessionRouteChangeReasonKey] as? UInt).flatMap(AVAudioSession.RouteChangeReason.init)
            // Pulling out the headphones must not start the loudspeaker.
            guard reason == .oldDeviceUnavailable else { return }
            MainActor.assumeIsolated { self?.pause() }
        }
    }

    private func listenToRemote() {
        let remote = MPRemoteCommandCenter.shared()
        func on(_ command: MPRemoteCommand, _ action: @escaping @MainActor (Player, MPRemoteCommandEvent) -> Void) {
            command.addTarget { [weak self] event in
                MainActor.assumeIsolated {
                    guard let self, self.book != nil else { return .noActionableNowPlayingItem }
                    action(self, event)
                    return .success
                }
            }
        }
        on(remote.playCommand) { player, _ in player.resume() }
        on(remote.pauseCommand) { player, _ in player.pause() }
        on(remote.togglePlayPauseCommand) { player, _ in player.toggle() }
        on(remote.nextTrackCommand) { player, _ in player.next() }
        on(remote.previousTrackCommand) { player, _ in player.previous() }
        remote.skipForwardCommand.preferredIntervals = [NSNumber(value: Self.skip)]
        remote.skipBackwardCommand.preferredIntervals = [NSNumber(value: Self.skip)]
        on(remote.skipForwardCommand) { player, _ in player.move(by: Self.skip) }
        on(remote.skipBackwardCommand) { player, _ in player.move(by: -Self.skip) }
        on(remote.changePlaybackPositionCommand) { player, event in
            if let event = event as? MPChangePlaybackPositionCommandEvent { player.seek(event.positionTime) }
        }
        remote.changePlaybackRateCommand.supportedPlaybackRates = Self.speeds.map { NSNumber(value: $0) }
        on(remote.changePlaybackRateCommand) { player, event in
            if let event = event as? MPChangePlaybackRateCommandEvent { player.speed = Double(event.playbackRate) }
        }
    }

    private func showNowPlaying() {
        guard let book, let idea else { return }
        var info: [String: Any] = [
            MPMediaItemPropertyTitle: idea.title,
            MPMediaItemPropertyArtist: book.author,
            MPMediaItemPropertyAlbumTitle: book.title,
            MPNowPlayingInfoPropertyElapsedPlaybackTime: time,
            MPNowPlayingInfoPropertyPlaybackRate: isPlaying ? speed : 0,
            MPNowPlayingInfoPropertyDefaultPlaybackRate: speed,
        ]
        if duration > 0 { info[MPMediaItemPropertyPlaybackDuration] = duration }
        if let artwork { info[MPMediaItemPropertyArtwork] = artwork }
        MPNowPlayingInfoCenter.default().nowPlayingInfo = info
    }

    private func loadArtwork(_ book: Book) {
        guard let cover = book.cover else { return }
        Task {
            guard let image = await ImageStore.shared.image(cover), self.book?.slug == book.slug else { return }
            artwork = Self.artwork(image)
            showNowPlaying()
        }
    }

    /// The system calls the closure on a queue of its own.
    nonisolated private static func artwork(_ image: UIImage) -> MPMediaItemArtwork {
        MPMediaItemArtwork(boundsSize: image.size) { _ in image }
    }
}
