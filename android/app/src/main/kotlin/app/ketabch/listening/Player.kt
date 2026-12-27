package app.ketabch.listening

import android.content.ComponentName
import android.content.Context
import android.media.MediaMetadataRetriever
import android.net.Uri
import androidx.annotation.OptIn
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableDoubleStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player as Machine
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DataSpec
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.ResolvingDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import app.ketabch.app.Storage
import app.ketabch.app.decimal
import app.ketabch.reading.Shelf
import app.ketabch.server.Book
import app.ketabch.server.BookContent
import app.ketabch.server.Idea
import app.ketabch.server.ServerError
import com.google.common.util.concurrent.ListenableFuture
import java.io.IOException
import java.io.InterruptedIOException
import java.time.Duration
import java.time.Instant
import java.util.concurrent.ConcurrentHashMap
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext

/** Plays the ideas of one book after another, also behind the lock screen. */
@OptIn(UnstableApi::class)
class Player(private val context: Context, private val shelf: Shelf, private val storage: Storage, private val scope: CoroutineScope) {
    sealed interface Sleep {
        data object EndOfIdea : Sleep
        data class At(val moment: Instant) : Sleep
    }

    var book by mutableStateOf<Book?>(null)
        private set

    /** Only the parts of the book that have audio. */
    var ideas by mutableStateOf(emptyList<Idea>())
        private set
    var order by mutableIntStateOf(0)
        private set

    /** What the listener asked for; the sound may still be loading. */
    var isPlaying by mutableStateOf(false)
        private set
    var isWaiting by mutableStateOf(false)
        private set
    var time by mutableDoubleStateOf(0.0)
        private set
    var duration by mutableDoubleStateOf(0.0)
        private set
    var problem by mutableStateOf<String?>(null)
        private set
    var sleep by mutableStateOf<Sleep?>(null)
        private set
    var speed by mutableStateOf(storage["speed"]?.toFloatOrNull()?.takeIf { it in SPEEDS } ?: 1f)
        private set

    /** Seconds of each recording measured so far. */
    private val lengths = mutableStateMapOf<String, Double>()

    /** Links that were asked for, with the time they came. */
    private val links = ConcurrentHashMap<String, Pair<String, Instant>>()
    private var lastReport = Instant.MIN
    private var retried = false
    private var service: ListenableFuture<MediaController>? = null

    val idea get() = ideas.firstOrNull { it.order == order }
    val hasNext get() = ideas.any { it.order > order }

    val exo: ExoPlayer by lazy(LazyThreadSafetyMode.NONE) {
        val source = ResolvingDataSource.Factory(DefaultDataSource.Factory(context), ::resolve)
        val voice = AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_SPEECH).build()
        ExoPlayer.Builder(context)
            .setMediaSourceFactory(DefaultMediaSourceFactory(source))
            .setAudioAttributes(voice, true)
            // Pulling out the headphones must not start the loudspeaker.
            .setHandleAudioBecomingNoisy(true)
            .setWakeMode(C.WAKE_MODE_NETWORK)
            .setSeekBackIncrementMs(SKIP * 1000L)
            .setSeekForwardIncrementMs(SKIP * 1000L)
            .build()
            .also {
                it.setPlaybackSpeed(speed)
                it.addListener(listener)
                scope.launch { watch(it) }
            }
    }

    fun isOn(slug: String, order: Int) = book?.slug == slug && this.order == order

    // The whole book ----------------------------------------------------------

    /**
     * The recordings of a book on one line. Nobody stored their lengths, so
     * until a recording is measured the size of its text gives a fair guess.
     */
    fun timeline(slug: String, ideas: List<Idea>) = Timeline(ideas.map { lengths["$slug/${it.order}"] }, ideas.map { it.html.length })

    /** Asks every recording for its length, one after another. */
    suspend fun measure(slug: String, ideas: List<Idea>) {
        for (idea in ideas) {
            val key = "$slug/${idea.order}"
            if (key in lengths) continue
            val address = try {
                link(slug, idea.order)
            } catch (_: ServerError) {
                continue
            }
            val length = withContext(Dispatchers.IO) { measured(address) } ?: continue
            lengths[key] = length
        }
    }

    private fun measured(address: String): Double? {
        val file = MediaMetadataRetriever()
        return try {
            if (address.startsWith("http")) file.setDataSource(address, emptyMap()) else file.setDataSource(context, Uri.parse(address))
            file.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull()?.takeIf { it > 0 }?.div(1000.0)
        } catch (_: RuntimeException) {
            // The system throws all sorts of these for a file that it cannot read.
            null
        } finally {
            file.release()
        }
    }

    // Controls ----------------------------------------------------------------

    /** Takes a book in, ready to play from this place. */
    fun load(content: BookContent, order: Int, second: Double, playing: Boolean = false) {
        val parts = content.ideas.filter { it.hasAudio }
        val index = parts.indexOfFirst { it.order == order }
        if (index < 0) return
        if (isPlaying) report()
        if (book?.slug != content.book.slug) sleepAt(null)
        book = content.book
        ideas = parts
        this.order = order
        time = second
        duration = lengths["${content.book.slug}/$order"] ?: 0.0
        problem = null
        retried = false
        connect()
        exo.setMediaItems(parts.map { item(content.book, it) }, index, (second * 1000).toLong())
        exo.prepare()
        exo.playWhenReady = playing
    }

    fun play(content: BookContent, order: Int, second: Double = 0.0) = load(content, order, second, playing = true)

    fun toggle() = if (isPlaying) pause() else resume()

    fun resume() {
        if (book == null) return
        if ((sleep as? Sleep.At)?.moment?.isBefore(Instant.now()) == true) sleep = null
        problem = null
        retried = false
        connect()
        if (exo.playbackState == Machine.STATE_IDLE) exo.prepare()
        // After the end, begin this recording again.
        if (exo.playbackState == Machine.STATE_ENDED) exo.seekTo(0)
        exo.play()
    }

    fun pause() {
        if (book != null) exo.pause()
    }

    fun seek(second: Double) {
        val target = second.coerceIn(0.0, if (duration > 0) duration else maxOf(0.0, second))
        time = target
        exo.seekTo((target * 1000).toLong())
    }

    /** Goes on into the idea before or after when this one is too short. */
    fun move(seconds: Int) {
        val book = book ?: return
        val target = time + seconds
        val before = ideas.lastOrNull { it.order < order }
        val length = before?.let { lengths["${book.slug}/${it.order}"] }
        val after = ideas.firstOrNull { it.order > order }
        when {
            target < 0 && before != null && length != null -> go(before.order, maxOf(0.0, length + target), isPlaying)
            duration > 0 && target >= duration && after != null -> go(after.order, target - duration, isPlaying)
            else -> seek(target)
        }
    }

    fun next() {
        ideas.firstOrNull { it.order > order }?.let { go(it.order) }
    }

    /** Like other players: first back to the start, then to the idea before. */
    fun previous() {
        val before = ideas.lastOrNull { it.order < order }
        if (time >= 4 || before == null) seek(0.0) else go(before.order)
    }

    fun go(order: Int, second: Double = 0.0, playing: Boolean = true) {
        val index = ideas.indexOfFirst { it.order == order }
        if (index < 0) return
        this.order = order
        time = second
        duration = lengths["${book?.slug}/$order"] ?: 0.0
        exo.seekTo(index, (second * 1000).toLong())
        if (playing) resume() else report()
    }

    /** Moves to a place on the book's line, whether it plays or not. */
    fun seek(place: Pair<Int, Double>) {
        val wanted = ideas.getOrNull(place.first)?.order ?: return
        if (wanted == order) seek(place.second) else go(wanted, place.second, isPlaying)
    }

    fun sleepAt(wanted: Sleep?) {
        sleep = wanted
        exo.pauseAtEndOfMediaItems = wanted == Sleep.EndOfIdea
    }

    fun changeSpeed(wanted: Float) {
        speed = wanted
        storage["speed"] = "$wanted"
        exo.setPlaybackSpeed(wanted)
    }

    fun stop() {
        if (book == null) return
        if (isPlaying) report()
        sleepAt(null)
        exo.stop()
        exo.clearMediaItems()
        book = null
        ideas = emptyList()
        order = 0
        time = 0.0
        duration = 0.0
        problem = null
        isPlaying = false
        isWaiting = false
        links.clear()
        service?.let(MediaController::releaseFuture)
        service = null
    }

    // Loading -----------------------------------------------------------------

    private fun item(book: Book, idea: Idea): MediaItem {
        val words = MediaMetadata.Builder()
            .setTitle(idea.title).setArtist(book.author).setAlbumTitle(book.title).setArtworkUri(book.cover?.let(Uri::parse))
            .build()
        val address = Uri.Builder().scheme("ketabch").authority("audio").appendPath(book.slug).appendPath("${idea.order}").build()
        return MediaItem.Builder().setMediaId("${book.slug}/${idea.order}").setUri(address).setMediaMetadata(words).build()
    }

    /** Runs on the player's loading thread, just before a recording is opened. */
    private fun resolve(wanted: DataSpec): DataSpec {
        val (slug, order) = wanted.uri.pathSegments
        try {
            return wanted.withUri(Uri.parse(runBlocking(Dispatchers.Main) { link(slug, order.toInt()) }))
        } catch (_: InterruptedException) {
            throw InterruptedIOException()
        } catch (error: ServerError) {
            throw IOException(error)
        }
    }

    /** A link lives a few hours, so one that was asked for lately still works. */
    private suspend fun link(slug: String, order: Int): String {
        val key = "$slug/$order"
        links[key]?.let { (address, since) -> if (Duration.between(since, Instant.now()).toMinutes() < 30) return address }
        return shelf.audio(slug, order).also { links[key] = it to Instant.now() }
    }

    private val listener = object : Machine.Listener {
        override fun onPlayWhenReadyChanged(playWhenReady: Boolean, reason: Int) {
            if (reason == Machine.PLAY_WHEN_READY_CHANGE_REASON_END_OF_MEDIA_ITEM) endedForSleep()
        }

        override fun onEvents(player: Machine, events: Machine.Events) = show()

        override fun onMediaItemTransition(item: MediaItem?, reason: Int) {
            val next = ideas.getOrNull(exo.currentMediaItemIndex) ?: return
            if (next.order == order) return
            order = next.order
            time = 0.0
            duration = lengths["${book?.slug}/$order"] ?: 0.0
            if (isPlaying) report()
        }

        override fun onPlaybackStateChanged(state: Int) {
            if (state == Machine.STATE_ENDED) ended()
        }

        override fun onPlayerError(error: PlaybackException) {
            links.clear()
            // The link may have grown old; a fresh one often helps.
            if (!retried) {
                retried = true
                exo.prepare()
                return
            }
            val known = generateSequence<Throwable>(error) { it.cause }.filterIsInstance<ServerError>().firstOrNull()
            exo.pause()
            problem = known?.message ?: "پخش قطع شد. اتصال اینترنت را بررسی کنید."
        }
    }

    /** Copies the state of the machine into what the screens watch. */
    private fun show() {
        if (book == null) return
        val was = isPlaying
        isPlaying = exo.playWhenReady && exo.playbackSuppressionReason == Machine.PLAYBACK_SUPPRESSION_REASON_NONE &&
            exo.playbackState != Machine.STATE_ENDED
        isWaiting = isPlaying && exo.playbackState != Machine.STATE_READY
        time = exo.currentPosition / 1000.0
        if (exo.duration != C.TIME_UNSET && exo.duration > 0) {
            duration = exo.duration / 1000.0
            lengths["${book?.slug}/$order"] = duration
        }
        if (was && !isPlaying && exo.playbackState != Machine.STATE_ENDED) report()
    }

    private suspend fun watch(exo: ExoPlayer) {
        while (scope.isActive) {
            delay(400)
            if (!exo.isPlaying) continue
            time = exo.currentPosition / 1000.0
            if (time > 1) retried = false
            val end = (sleep as? Sleep.At)?.moment
            if (end != null && !end.isAfter(Instant.now())) {
                sleep = null
                pause()
            } else if (lastReport.isBefore(Instant.now().minusSeconds(15))) {
                report()
            }
        }
    }

    private fun endedForSleep() {
        sleepAt(null)
        if (exo.hasNextMediaItem()) exo.seekToNextMediaItem()
    }

    private fun ended() {
        val book = book ?: return
        sleepAt(null)
        exo.pause()
        lastReport = Instant.now()
        shelf.report(book.slug, order, 0.0, finished = true)
    }

    private fun report() {
        val book = book ?: return
        lastReport = Instant.now()
        shelf.report(book.slug, order, time)
    }

    /** Binds the service that keeps the sound alive when the app is out of sight. */
    private fun connect() {
        if (service != null) return
        service = MediaController.Builder(context, SessionToken(context, ComponentName(context, PlaybackService::class.java))).buildAsync()
    }

    companion object {
        val SPEEDS = listOf(0.75f, 1f, 1.25f, 1.5f, 1.75f, 2f)
        const val SKIP = 15

        /** Marked as left to right, so the sign stays after the number everywhere. */
        fun name(speed: Float) = "\u2066${speed.toDouble().decimal(2, least = 1)}×\u2069"
    }
}
