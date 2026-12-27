package app.ketabch.server

import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

class ServerError(val code: String, override val message: String) : Exception(message) {
    val isOffline get() = code == "offline"

    companion object {
        fun offline() = ServerError("offline", "به اینترنت وصل نیستید یا سرور پاسخ نمی‌دهد.")
        fun unreadable() = ServerError("unreadable", "مشکلی از سمت ماست. کمی بعد دوباره تلاش کنید.")
    }
}

class Request(val method: String, val url: String, val token: String?, val body: String?, val seconds: Int)

class Answer(val status: Int, val body: String)

/** Sends one request, or throws an [IOException] when nothing answers. */
typealias Transport = suspend (Request) -> Answer

/** Talks to `/api/v1` of the website. Used on the main thread; the waiting happens elsewhere. */
class Server(val site: String, private val transport: Transport = ::overHttp) {
    var token: String? = null

    /** Called when the server no longer accepts the current token. */
    var onSignedOut: () -> Unit = {}

    /** The book's page on the website. */
    fun page(book: Book) = "$site/book/${encode(book.slug)}"

    suspend inline fun <reified T> get(path: String, query: Map<String, String> = emptyMap(), seconds: Int = 20): T =
        decode(request("GET", path, query, null, seconds))

    suspend inline fun <reified T> send(method: String, path: String, vararg body: Pair<String, Any>): T =
        decode(request(method, path, body = toJson(body.toMap())))

    suspend fun perform(method: String, path: String, vararg body: Pair<String, Any>) {
        request(method, path, body = toJson(body.toMap()))
    }

    @PublishedApi
    internal inline fun <reified T> decode(text: String): T = try {
        json.decodeFromString<T>(text)
    } catch (_: SerializationException) {
        throw ServerError.unreadable()
    } catch (_: IllegalArgumentException) {
        throw ServerError.unreadable()
    }

    @PublishedApi
    internal fun toJson(value: Any): JsonElement = when (value) {
        is Map<*, *> -> JsonObject(value.entries.associate { "${it.key}" to toJson(it.value!!) })
        is Collection<*> -> JsonArray(value.map { toJson(it!!) })
        is Number -> JsonPrimitive(value)
        is Boolean -> JsonPrimitive(value)
        else -> JsonPrimitive("$value")
    }

    @PublishedApi
    internal suspend fun request(
        method: String, path: String, query: Map<String, String> = emptyMap(), body: JsonElement? = null, seconds: Int = 20,
    ): String {
        val address = "$site/api/v1/" + path.split("/").joinToString("/", transform = ::encode) +
            query.entries.sortedBy { it.key }.joinToString("&") { "${encode(it.key)}=${encode(it.value)}" }.let { if (it.isEmpty()) "" else "?$it" }
        val used = token
        val request = Request(method, address, used, body?.takeIf { method != "DELETE" }?.toString(), seconds)
        val answer = try {
            answer(request)
        } catch (_: IOException) {
            throw ServerError.offline()
        }
        if (answer.status in 200..299) return answer.body
        // A proxy answers 502 to 504 while the site itself is down.
        if (answer.status in 502..504) throw ServerError.offline()
        val problem = try {
            json.decodeFromString<Refusal>(answer.body).let { ServerError(it.code, it.message) }
        } catch (_: IllegalArgumentException) {
            ServerError.unreadable()
        }
        if (problem.code == "signed_out" && used != null && used == token) onSignedOut()
        throw problem
    }

    /**
     * Phones lose a connection for a moment all the time. Reading again is
     * harmless, so try once more, unless a copy on the device is waiting.
     */
    private suspend fun answer(request: Request): Answer = try {
        transport(request)
    } catch (error: IOException) {
        if (request.method != "GET" || request.seconds <= 10) throw error
        transport(request)
    }

    @Serializable
    private class Refusal(val code: String, val message: String)
}

private fun encode(text: String) = URLEncoder.encode(text, "UTF-8").replace("+", "%20")

private suspend fun overHttp(request: Request): Answer = withContext(Dispatchers.IO) {
    val connection = URL(request.url).openConnection() as HttpURLConnection
    try {
        connection.requestMethod = request.method
        connection.connectTimeout = request.seconds * 1000
        connection.readTimeout = request.seconds * 1000
        connection.useCaches = false
        connection.setRequestProperty("Accept", "application/json")
        request.token?.let { connection.setRequestProperty("Authorization", "Bearer $it") }
        request.body?.let { body ->
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", "application/json")
            connection.outputStream.use { it.write(body.toByteArray()) }
        }
        val status = connection.responseCode
        val stream = if (status < 400) connection.inputStream else connection.errorStream
        Answer(status, stream?.use { it.readBytes().decodeToString() }.orEmpty())
    } finally {
        connection.disconnect()
    }
}

/** Saves a public or signed address to a file. */
suspend fun saveTo(file: File, url: String) = withContext(Dispatchers.IO) {
    val connection = try {
        URL(url).openConnection() as HttpURLConnection
    } catch (_: IOException) {
        throw ServerError.unreadable()
    }
    try {
        connection.connectTimeout = 20_000
        connection.readTimeout = 20_000
        if (connection.responseCode != 200) throw ServerError.unreadable()
        connection.inputStream.use { from ->
            file.outputStream().use { to ->
                val part = ByteArray(64 * 1024)
                while (true) {
                    ensureActive()
                    val size = from.read(part)
                    if (size < 0) break
                    to.write(part, 0, size)
                }
            }
        }
    } catch (_: IOException) {
        throw ServerError.offline()
    } finally {
        connection.disconnect()
    }
}
