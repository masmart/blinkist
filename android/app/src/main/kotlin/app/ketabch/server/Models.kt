package app.ketabch.server

import java.time.Instant
import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.KSerializer
import kotlinx.serialization.Serializable
import kotlinx.serialization.descriptors.PrimitiveKind
import kotlinx.serialization.descriptors.PrimitiveSerialDescriptor
import kotlinx.serialization.encoding.Decoder
import kotlinx.serialization.encoding.Encoder
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNamingStrategy

/** The shapes that `controllers/AppController.py` sends. */
@OptIn(ExperimentalSerializationApi::class)
val json = Json {
    ignoreUnknownKeys = true
    explicitNulls = false
    coerceInputValues = true
    namingStrategy = JsonNamingStrategy.SnakeCase
}

object MomentSerializer : KSerializer<Instant> {
    override val descriptor = PrimitiveSerialDescriptor("Moment", PrimitiveKind.STRING)
    override fun deserialize(decoder: Decoder): Instant = Instant.parse(decoder.decodeString())
    override fun serialize(encoder: Encoder, value: Instant) = encoder.encodeString(value.toString())
}

typealias Moment = @Serializable(MomentSerializer::class) Instant

@Serializable
data class Book(
    val slug: String,
    val title: String,
    val author: String,
    val tagline: String = "",
    val cover: String? = null,
    val minutes: Int = 0,
    val ideas: Int = 0,
    val rating: Double? = null,
    val ratings: Int = 0,
    val hasAudio: Boolean = false,
)

@Serializable
data class Category(
    val id: Int,
    val name: String,
    val slug: String = "",
    /** The English name, used only to choose a symbol and an area. */
    val key: String = "",
    val chosen: Boolean = false,
)

/** Categories that belong together. One category can be in several groups. */
@Serializable
data class CategoryGroup(val name: String, val categories: List<Category>)

@Serializable
data class Topic(val id: Int, val name: String, val chosen: Boolean = false)

@Serializable
data class BookSet(val slug: String, val name: String, val tagline: String = "", val cover: String? = null, val count: Int = 0)

@Serializable
data class BookSetDetails(
    val name: String,
    val tagline: String = "",
    val description: String = "",
    val curator: String = "",
    val books: List<Book>,
)

/** A list of books that a member put together and may share by link. */
@Serializable
data class BookShelf(
    val id: Int,
    val name: String,
    val count: Int,
    /** All of them for one shelf, and only a few in a list of shelves. */
    val books: List<Book>,
    val link: String? = null,
)

@Serializable
data class SocialLink(val key: String, val name: String, val url: String)

@Serializable
data class Progress(val order: Int, val second: Int = 0, val percent: Int = 0, val finished: Boolean = false)

@Serializable
data class Reading(val book: Book, val progress: Progress)

@Serializable
data class Home(
    val daily: Book? = null,
    /** When the next free book takes its place. */
    val dailyUntil: Moment? = null,
    val reading: List<Reading> = emptyList(),
    val recommended: List<Book> = emptyList(),
    val popular: List<Book> = emptyList(),
    val latest: List<Book> = emptyList(),
    val categories: List<Category> = emptyList(),
    val groups: List<CategoryGroup> = emptyList(),
    val topics: List<Topic> = emptyList(),
    val collections: List<BookSet> = emptyList(),
    /** Days a new reader can try everything. */
    val trialDays: Int = 0,
)

@Serializable
data class BookPage(
    val items: List<Book>,
    val total: Int = 0,
    val next: Int? = null,
    /** Collections that match a search; only on its first page. */
    val collections: List<BookSet> = emptyList(),
)

@Serializable
data class Writer(val id: Int, val name: String, val bio: String = "")

@Serializable
data class OutlineItem(val id: Int, val order: Int, val title: String)

@Serializable
data class BookDetails(
    val originalTitle: String = "",
    val description: String = "",
    val forWhom: List<String> = emptyList(),
    val quote: String? = null,
    val buyLink: String? = null,
    val link: String? = null,
    val writer: Writer? = null,
    val categories: List<Category> = emptyList(),
    val topics: List<Topic> = emptyList(),
    val outline: List<OutlineItem> = emptyList(),
    val sampleText: String? = null,
    val sampleAudio: String? = null,
    val canRead: Boolean = false,
    val myRating: Int? = null,
    val progress: Progress? = null,
    val similar: List<Book> = emptyList(),
    val rating: Double? = null,
    val ratings: Int = 0,
)

@Serializable
data class Idea(val id: Int, val order: Int, val title: String, val html: String = "", val hasAudio: Boolean = false)

@Serializable
data class Highlight(val id: Int, val ideaId: Int, val text: String, val order: Int? = null, val idea: String? = null)

@Serializable
data class BookHighlights(val book: Book, val items: List<Highlight>)

/** The full text of a book, as the server sends it and as it is kept offline. */
@Serializable
data class BookContent(
    val book: Book,
    val expires: Moment? = null,
    val ideas: List<Idea>,
    val highlights: List<Highlight> = emptyList(),
    val progress: Progress? = null,
)

@Serializable
data class Library(
    val reading: List<Reading> = emptyList(),
    val saved: List<Book> = emptyList(),
    val finished: List<Book> = emptyList(),
    /** How many there are. */
    val highlights: Int = 0,
    val shelves: List<BookShelf> = emptyList(),
)

@Serializable
data class Interests(val categories: List<Category> = emptyList(), val topics: List<Topic> = emptyList())

@Serializable
data class User(
    val email: String,
    val name: String = "",
    val needsVerification: Boolean = false,
    val subscriptionRequired: Boolean = false,
    val accessUntil: Moment? = null,
    val trialDays: Int = 0,
    val canReadAll: Boolean = false,
)

@Serializable
data class SignedIn(val token: String, val user: User)

@Serializable
data class Score(val rating: Double, val ratings: Int)

@Serializable
data class AudioLink(val url: String)
