package app.ketabch.app

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.ketabch.server.Category
import app.ketabch.server.Interests
import app.ketabch.server.ServerError
import app.ketabch.server.json
import kotlinx.serialization.Serializable

/** What a new reader wants from the app; it suggests areas to choose from. */
enum class Goal(val title: String, vararg val areas: Area) {
    CAREER("پیشرفت در کار", Area.BUSINESS),
    LEAD("رهبری و مدیریت بهتر", Area.BUSINESS),
    HABITS("ساختن عادت‌های بهتر", Area.GROWTH, Area.HEALTH),
    WORLD("شناختن دنیا", Area.SCIENCE, Area.CULTURE),
    GROWTH("رشد شخصی", Area.GROWTH),
    IDEAS("الهام گرفتن از ایده‌های تازه", Area.CULTURE, Area.GROWTH),
}

/** A wide subject that holds several of the site's categories, by parts of their English names. */
enum class Area(val title: String, private vararg val words: String) {
    SCIENCE("علم و طبیعت", "science", "nature", "tech"),
    BUSINESS("کار و کسب‌وکار", "manage", "market", "career", "corporate", "entrepre", "productiv", "communicat"),
    CULTURE("فرهنگ و انسان", "biograph", "religion", "philosoph", "education", "creativ", "histor", "societ", "politic"),
    MONEY("پول و اقتصاد", "money", "econom"),
    HEALTH("سلامت و آرامش", "health", "mindful", "psycholog"),
    GROWTH("الهام و رشد شخصی", "motivat", "personal", "productiv", "creativ"),
    FAMILY("رابطه و خانواده", "relation", "parent", "communicat");

    fun holds(category: Category) = words.any { category.key.contains(it, ignoreCase = true) }
}

/** Answers given before there is an account. They wait here until one exists. */
class Tastes(private val storage: Storage) {
    @Serializable
    private data class Answers(
        val goals: Set<Goal> = emptySet(),
        val areas: Set<Area> = emptySet(),
        val categories: Set<Int> = emptySet(),
        val liked: List<String> = emptyList(),
    )

    private var answers by mutableStateOf(
        storage["tastes"]?.let { runCatching { json.decodeFromString<Answers>(it) }.getOrNull() } ?: Answers(),
    )
    private var isSending = false

    val goals get() = answers.goals
    val areas get() = answers.areas
    val categories get() = answers.categories

    /** Slugs of books to keep in the library. */
    val liked get() = answers.liked

    val isEmpty get() = categories.isEmpty() && liked.isEmpty()

    fun toggle(goal: Goal) = keep(answers.copy(goals = goals.toggled(goal)))
    fun toggle(area: Area) = keep(answers.copy(areas = areas.toggled(area)))
    fun choose(categories: Set<Int>) = keep(answers.copy(categories = categories))
    fun like(slug: String) = keep(answers.copy(liked = (liked + slug).distinct()))

    /** Areas that fit the goals are chosen in advance; the reader can change them. */
    fun suggestAreas() = keep(answers.copy(areas = goals.flatMap { it.areas.toList() }.toSet()))

    /** The site's categories in the chosen areas, or all when none fits. */
    fun suited(all: List<Category>) = all.filter { item -> areas.any { it.holds(item) } }.ifEmpty { all }

    /** Move the answers to the account, keeping what it already has. */
    suspend fun send(session: Session) {
        if (!session.isSignedIn || isEmpty || isSending) return
        isSending = true
        val server = session.server
        try {
            if (categories.isNotEmpty()) {
                val old: Interests = server.get("me/interests")
                server.perform(
                    "PUT", "me/interests",
                    "categories" to old.categories.filter { it.chosen }.map { it.id }.union(categories),
                    "topics" to old.topics.filter { it.chosen }.map { it.id },
                )
                choose(emptySet())
            }
            while (liked.isNotEmpty()) {
                val slug = liked.first()
                try {
                    server.perform("PUT", "books/$slug/saved")
                } catch (error: ServerError) {
                    // The book may have left the site meanwhile.
                    if (error.code != "not_found") throw error
                }
                keep(answers.copy(liked = liked - slug))
            }
        } catch (_: ServerError) {
            // What is left goes the next time the app opens.
        } finally {
            isSending = false
        }
        session.loadSaved()
        session.changed()
    }

    private fun keep(new: Answers) {
        answers = new
        storage["tastes"] = json.encodeToString(new)
    }
}

fun <T> Set<T>.toggled(item: T) = if (item in this) this - item else this + item
