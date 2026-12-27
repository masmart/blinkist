package app.ketabch.app

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.ketabch.R
import app.ketabch.server.Book
import app.ketabch.server.BookHighlights
import app.ketabch.server.BookSet
import app.ketabch.server.BookShelf
import app.ketabch.server.Category
import app.ketabch.server.Topic
import app.ketabch.server.Writer
import java.util.concurrent.atomic.AtomicInteger

/** A place in the bar of a phone or the rail of a tablet. */
enum class Place(val title: String, val icon: Int) {
    HOME("خانه", R.drawable.ic_home),
    SHORTS("کوتاه", R.drawable.ic_bolt),
    SEARCH("جستجو", R.drawable.ic_search),
    LIBRARY("کتابخانه", R.drawable.ic_bookmark),

    /** Has no tab on a phone; home leads to it. */
    ACCOUNT("حساب", R.drawable.ic_account),
}

/** The pages that the library leads to. */
enum class LibraryPart(val title: String) {
    SAVED("ذخیره‌شده"), COPIES("دانلودها"), HIGHLIGHTS("هایلایت‌ها"), HISTORY("تاریخچه")
}

/** Which books a list shows. */
data class BookList(val title: String, val filter: Map<String, String> = emptyMap(), val sort: String = "relevant") {
    companion object {
        fun of(item: Category) = BookList(item.name, mapOf("category" to "${item.id}"))
        fun of(item: Topic) = BookList(item.name, mapOf("topic" to "${item.id}"))
        fun of(item: Writer) = BookList(item.name, mapOf("author" to "${item.id}"))
    }
}

sealed interface Route {
    /** The first page of a place. */
    data class Root(val place: Place) : Route
    data class OfBook(val book: Book) : Route
    data class Books(val list: BookList) : Route
    data class Collection(val item: BookSet) : Route
    data object Account : Route
    data object Password : Route
    data object CloseAccount : Route
    data class InLibrary(val part: LibraryPart) : Route
    data class Shelf(val shelf: BookShelf) : Route
    data class Highlights(val group: BookHighlights) : Route
}

/** One opened page. What it loaded stays with it while other pages cover it. */
class Page(val route: Route) {
    val id = count.incrementAndGet()
    val kept = mutableMapOf<String, Any>()

    private companion object {
        val count = AtomicInteger()
    }
}

class ReadingRequest(val book: Book, val order: Int? = null, val listen: Boolean = false)

enum class Sheet { SIGN_IN, SIGN_UP, JOURNEY, PLAYER, INTERESTS }

/** What is open. It belongs to the app, so it outlives the window. */
class Router {
    var place by mutableStateOf(Place.HOME)
        private set
    var sheet by mutableStateOf<Sheet?>(null)
    var reading by mutableStateOf<ReadingRequest?>(null)
    private val pages = mutableStateMapOf<Place, List<Page>>().apply {
        for (place in Place.entries) put(place, listOf(Page(Route.Root(place))))
    }

    val page get() = pages.getValue(place).last()
    val canGoBack get() = pages.getValue(place).size > 1 || place != Place.HOME

    /** Choosing the place one is already in leads back to its first page. */
    fun go(wanted: Place) {
        if (place == wanted) pages[wanted] = pages.getValue(wanted).take(1)
        place = wanted
    }

    fun open(route: Route) { pages[place] = pages.getValue(place) + Page(route) }

    fun back() {
        val open = pages.getValue(place)
        if (open.size > 1) pages[place] = open.dropLast(1) else place = Place.HOME
    }

    /** Closes a page if it is still the one in front. */
    fun close(page: Page) { if (page === this.page) back() }

    fun read(book: Book, order: Int? = null, listen: Boolean = false) {
        sheet = null
        reading = ReadingRequest(book, order, listen)
    }
}

val Category.icon: Int
    get() = symbols.firstOrNull { key.contains(it.first, ignoreCase = true) }?.second ?: R.drawable.ic_auto_stories

private val symbols = listOf(
    "psycholog" to R.drawable.ic_psychology, "mind" to R.drawable.ic_spa, "happi" to R.drawable.ic_sunny,
    "productiv" to R.drawable.ic_checklist, "money" to R.drawable.ic_payments, "invest" to R.drawable.ic_trending_up,
    "econom" to R.drawable.ic_bar_chart, "entrepre" to R.drawable.ic_lightbulb, "manage" to R.drawable.ic_groups,
    "leader" to R.drawable.ic_flag, "market" to R.drawable.ic_campaign, "sales" to R.drawable.ic_shopping_bag,
    "career" to R.drawable.ic_work, "communicat" to R.drawable.ic_forum, "relation" to R.drawable.ic_favorite,
    "sex" to R.drawable.ic_favorite, "parent" to R.drawable.ic_family_restroom, "health" to R.drawable.ic_directions_run,
    "nutrition" to R.drawable.ic_nutrition, "science" to R.drawable.ic_experiment, "tech" to R.drawable.ic_memory,
    "nature" to R.drawable.ic_park, "histor" to R.drawable.ic_account_balance, "politic" to R.drawable.ic_account_balance,
    "society" to R.drawable.ic_public, "philosoph" to R.drawable.ic_contact_support, "religion" to R.drawable.ic_nights_stay,
    "spiritual" to R.drawable.ic_nights_stay, "biograph" to R.drawable.ic_badge, "educat" to R.drawable.ic_school,
    "creativ" to R.drawable.ic_palette, "personal" to R.drawable.ic_self_improvement, "motivat" to R.drawable.ic_local_fire_department,
)
