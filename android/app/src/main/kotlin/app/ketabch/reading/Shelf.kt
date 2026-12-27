package app.ketabch.reading

import androidx.compose.runtime.mutableStateMapOf
import app.ketabch.server.AudioLink
import app.ketabch.server.BookContent
import app.ketabch.server.Highlight
import app.ketabch.server.MomentSerializer
import app.ketabch.server.Progress
import app.ketabch.server.Server
import app.ketabch.server.ServerError
import app.ketabch.server.json
import app.ketabch.server.saveTo
import java.io.File
import java.io.IOException
import java.time.Duration
import java.time.Instant
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.async
import kotlinx.coroutines.launch
import kotlinx.serialization.Serializable

/** Books kept on the device, and progress waiting to reach the server. */
class Shelf(
    private val server: Server,
    private val scope: CoroutineScope,
    private val folder: File,
    /** Brings a cover to the device. */
    private val keepCover: suspend (String) -> Unit = {},
) {
    /** Where someone was in a book. */
    @Serializable
    data class Report(
        val order: Int,
        val second: Int,
        val finished: Boolean,
        @Serializable(MomentSerializer::class) val date: Instant,
    )

    private val books = mutableStateMapOf<String, BookContent>()
    private val running = mutableStateMapOf<String, Float>()
    private val waiting = linkedMapOf<String, Report>()
    private val tasks = mutableMapOf<String, Deferred<Unit>>()
    private var isSending = false

    val copies: Map<String, BookContent> get() = books

    /** The part of each running download that is done, from 0 to 1. */
    val downloads: Map<String, Float> get() = running
    val reports: Map<String, Report> get() = waiting

    init {
        folder.mkdirs()
        read<Map<String, Report>>("reports.json")?.let(waiting::putAll)
        for (place in folder.listFiles { file -> file.isDirectory }.orEmpty()) {
            val content = read<BookContent>("${place.name}/content.json") ?: continue
            if (content.isValid) books[content.book.slug] = content else place.deleteRecursively()
        }
    }

    // Reading -----------------------------------------------------------------

    /** The newest text the server has, or the copy on this device. */
    suspend fun content(slug: String): BookContent {
        val copy = copy(slug)
        try {
            val fresh: BookContent = server.get("books/$slug/content", seconds = if (copy == null) 20 else 5)
            if (slug in books && fresh.expires != null) {
                books[slug] = fresh
                write("$slug/content.json", fresh)
            }
            return fresh.withWaiting()
        } catch (error: ServerError) {
            if (error.isOffline && copy != null) return copy.withWaiting()
            // The subscription behind this copy has ended.
            if (error.code == "subscription") remove(slug)
            throw error
        }
    }

    fun copy(slug: String): BookContent? {
        val content = books[slug] ?: return null
        if (content.isValid) return content
        remove(slug)
        return null
    }

    /** The address of a recording: a file on this device, or a link that works for a few hours. */
    suspend fun audio(slug: String, order: Int): String {
        if (copy(slug) != null) savedAudio(slug, order)?.let { return it.toURI().toString() }
        return server.get<AudioLink>("books/$slug/audio/$order").url
    }

    // Copies ------------------------------------------------------------------

    suspend fun download(slug: String) {
        if (slug in tasks) return
        running[slug] = 0f
        val task = scope.async { fetch(slug) }
        tasks[slug] = task
        try {
            task.await()
        } finally {
            tasks.remove(slug)
            running.remove(slug)
            if (slug !in books) delete(slug)
        }
    }

    private suspend fun fetch(slug: String) {
        val content: BookContent = server.get("books/$slug/content")
        if (content.expires == null) throw ServerError("signed_out", "برای ذخیرهٔ کتاب وارد حساب خود شوید.")
        val place = File(folder, slug).apply { mkdirs() }
        content.book.cover?.let { keepCover(it) }
        val parts = content.ideas.filter { it.hasAudio }
        parts.forEachIndexed { done, part ->
            val link: AudioLink = server.get("books/$slug/audio/${part.order}")
            val temporary = File(place, "${part.order}.part")
            saveTo(temporary, link.url)
            temporary.renameTo(File(place, "${part.order}.audio"))
            running[slug] = (done + 1f) / parts.size
        }
        // Written last: a folder without it is an unfinished download.
        write("$slug/content.json", content)
        books[slug] = content
    }

    fun remove(slug: String) {
        tasks[slug]?.cancel()
        books.remove(slug)
        delete(slug)
    }

    /** Forget everything, as when someone signs out. */
    fun clear() {
        tasks.values.toList().forEach { it.cancel() }
        books.clear()
        waiting.clear()
        folder.deleteRecursively()
        folder.mkdirs()
    }

    val size: Long get() = folder.walk().filter { it.isFile }.sumOf { it.length() }

    fun update(slug: String, highlights: List<Highlight>) {
        val content = books[slug]?.copy(highlights = highlights) ?: return
        books[slug] = content
        write("$slug/content.json", content)
    }

    // Progress ----------------------------------------------------------------

    fun report(slug: String, order: Int, second: Double, finished: Boolean = false) {
        if (server.token == null) return
        val report = Report(order, if (second.isFinite()) maxOf(0, second.toInt()) else 0, finished, Instant.now())
        waiting[slug] = report
        write("reports.json", waiting.toMap())
        books[slug]?.let { books[slug] = it.copy(progress = report.progress) }
        scope.launch { sendReports() }
    }

    /** Send what is waiting. What cannot be sent now waits for the next try. */
    suspend fun sendReports() {
        if (isSending) return
        isSending = true
        try {
            while (server.token != null) {
                val (slug, report) = waiting.entries.firstOrNull()?.toPair() ?: break
                val body = mutableListOf<Pair<String, Any>>("order" to report.order, "second" to report.second)
                if (report.finished) body += "finished" to true
                val age = Duration.between(report.date, Instant.now()).seconds
                if (age > 5) body += "age" to age
                try {
                    server.perform("PUT", "books/$slug/progress", *body.toTypedArray())
                } catch (error: ServerError) {
                    if (error.isOffline) break
                    // The server will never take this one.
                }
                // A newer report may have come while this one was on its way.
                if (waiting[slug] == report) {
                    waiting.remove(slug)
                    write("reports.json", waiting.toMap())
                }
            }
        } finally {
            isSending = false
        }
    }

    // Files -------------------------------------------------------------------

    private val BookContent.isValid get() = expires?.isAfter(Instant.now()) ?: false

    private val Report.progress get() = Progress(order, second, 0, finished)

    private fun BookContent.withWaiting() = waiting[book.slug]?.let { copy(progress = it.progress) } ?: this

    private fun savedAudio(slug: String, order: Int) = File(folder, "$slug/$order.audio").takeIf { it.exists() }

    private fun delete(slug: String) { File(folder, slug).deleteRecursively() }

    private inline fun <reified T> read(name: String): T? = try {
        json.decodeFromString<T>(File(folder, name).readText())
    } catch (_: IOException) {
        null
    } catch (_: IllegalArgumentException) {
        null
    }

    /** Written beside the old file first, so that a sudden end leaves one of them whole. */
    private inline fun <reified T> write(name: String, value: T) {
        try {
            val fresh = File(folder, "$name.new")
            fresh.writeText(json.encodeToString(value))
            fresh.renameTo(File(folder, name))
        } catch (_: IOException) {
            // A full disk must not stop the reading.
        }
    }
}
