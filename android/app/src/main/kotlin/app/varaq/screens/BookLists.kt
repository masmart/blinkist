package app.varaq.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyGridScope
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import app.varaq.R
import app.varaq.app.ArchedCover
import app.varaq.app.BookList
import app.varaq.app.Cover
import app.varaq.app.Empty
import app.varaq.app.IconAction
import app.varaq.app.Labeled
import app.varaq.app.Leaf
import app.varaq.app.Loading
import app.varaq.app.LocalApp
import app.varaq.app.LocalWide
import app.varaq.app.Problem
import app.varaq.app.Route
import app.varaq.app.Screen
import app.varaq.app.SectionTitle
import app.varaq.app.Sheet
import app.varaq.app.Symbol
import app.varaq.app.Type
import app.varaq.app.Waiting
import app.varaq.app.bold
import app.varaq.app.colors
import app.varaq.app.fa
import app.varaq.app.keep
import app.varaq.app.rememberWork
import app.varaq.server.Book
import app.varaq.server.BookPage
import app.varaq.server.BookSet
import app.varaq.server.BookSetDetails
import app.varaq.server.Server
import app.varaq.server.ServerError
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** A card that opens its book, with a bookmark or a lock beside the title. */
@Composable
fun BookCard(book: Book, modifier: Modifier = Modifier) {
    val app = LocalApp.current
    Box(modifier.clip(RoundedCornerShape(8.dp)).clickable { app.router.open(Route.OfBook(book)) }.testTag("book")) {
        Column(Modifier.padding(bottom = 6.dp), Arrangement.spacedBy(3.dp)) {
            ArchedCover(book)
            BookWords(book)
        }
        // As high as the cover, so the mark lands on the title's line.
        Box(Modifier.fillMaxWidth().aspectRatio(1f), Alignment.BottomEnd) {
            Box(Modifier.offset(x = 10.dp, y = 44.dp)) {
                if (app.session.user?.canReadAll == false) {
                    Box(Modifier.size(48.dp), Alignment.Center) { Symbol(R.drawable.ic_lock, "برای مشترک‌ها", size = 20.dp, tint = colors.ink) }
                } else {
                    SaveButton(book)
                }
            }
        }
    }
}

/** What a card says under its cover. */
@Composable
private fun BookWords(book: Book) = Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
    Text(
        // Room for the bookmark beside it.
        book.title, Modifier.padding(top = 6.dp, end = 36.dp), style = Type.small.bold, color = colors.ink, maxLines = 2, overflow = TextOverflow.Ellipsis,
    )
    Text(book.author, style = Type.tiny, color = colors.quiet, maxLines = 1, overflow = TextOverflow.Ellipsis)
    if (book.tagline.isNotEmpty()) Text(book.tagline, style = Type.tiny, color = colors.ink, maxLines = 3, overflow = TextOverflow.Ellipsis)
    BookFacts(book)
}

/**
 * Cards side by side, a square picture with words below it. A lazy row is only as high as the
 * cards on screen, so the words of all of them, unseen, hold it open for the longest.
 */
@Composable
private fun <T> CardRow(
    items: List<T>, key: (T) -> Any, width: Dp, padding: PaddingValues = PaddingValues(horizontal = 16.dp),
    words: @Composable (T) -> Unit, card: @Composable (T) -> Unit,
) = Box {
    Box(Modifier.width(width).padding(top = width, bottom = 10.dp).drawWithContent { }.clearAndSetSemantics { }) { for (item in items) words(item) }
    LazyRow(contentPadding = padding, horizontalArrangement = Arrangement.spacedBy(18.dp)) { items(items, key) { card(it) } }
}

/** Keeps a book in the library, or asks a guest to make an account first. */
@Composable
fun SaveButton(book: Book, size: Dp = 22.dp) {
    val app = LocalApp.current
    val work = rememberWork()
    val isSaved = book.slug in app.session.saved
    IconAction(
        if (isSaved) R.drawable.ic_bookmark_fill else R.drawable.ic_bookmark,
        (if (isSaved) "برداشتن از کتابخانه" else "ذخیره در کتابخانه") + "، ${book.title}",
        tag = if (isSaved) "saved" else "save", size = size,
    ) {
        if (!app.session.isSignedIn) app.router.sheet = Sheet.SIGN_UP else if (!work.isBusy) work.run { app.session.save(book, !isSaved) }
    }
}

@Composable
fun Badge(title: String, icon: Int, color: Color = colors.mint) {
    Labeled(
        title, icon, Modifier.clip(RoundedCornerShape(4.dp)).background(color).padding(horizontal = 7.dp, vertical = 3.dp),
        Type.tiny.bold, colors.ink, gap = 3.dp, size = 14.dp, maxLines = 1,
    )
}

@Composable
private fun BookFacts(book: Book) {
    val rating = book.rating?.takeIf { book.ratings > 0 }
    val words = buildString {
        append(if (book.hasAudio) "صوت دارد، " else "", "${book.minutes.fa} دقیقه")
        if (rating != null) append("، امتیاز ${rating.fa}")
    }
    Row(Modifier.padding(top = 4.dp).clearAndSetSemantics { contentDescription = words }, Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
        Badge("خلاصه", if (book.hasAudio) R.drawable.ic_headphones else R.drawable.ic_notes)
        Text("${book.minutes.fa} دقیقه", style = Type.tiny, color = colors.quiet, maxLines = 1)
        // The first to go where a card is narrow.
        if (rating != null) Labeled(rating.fa, R.drawable.ic_star_fill, style = Type.tiny, color = colors.quiet, gap = 2.dp, size = 12.dp, maxLines = 1)
    }
}

/** A row of books that scrolls sideways. */
@Composable
fun BookRow(title: String, books: List<Book>, hint: String? = null, more: BookList? = null) {
    if (books.isEmpty()) return
    val router = LocalApp.current.router
    val width = if (LocalWide.current) 190.dp else 166.dp
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionTitle(title, hint, more = more?.let { { TextButton({ router.open(Route.Books(it)) }) { Text("بیشتر") } } })
        CardRow(books, { it.slug }, width, words = { BookWords(it) }) { BookCard(it, Modifier.width(width)) }
    }
}

/** A pile of books under one name. Its picture has a frame of its own. */
@Composable
fun CollectionCard(item: BookSet, modifier: Modifier = Modifier) {
    val router = LocalApp.current.router
    Column(modifier.clip(RoundedCornerShape(8.dp)).clickable { router.open(Route.Collection(item)) }.padding(bottom = 6.dp), Arrangement.spacedBy(4.dp)) {
        Cover(item.cover, item.name, Modifier.fillMaxWidth())
        CollectionWords(item)
    }
}

@Composable
private fun CollectionWords(item: BookSet) {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(item.name, style = Type.small.bold, color = colors.ink, maxLines = 2, overflow = TextOverflow.Ellipsis)
        Text(item.tagline, style = Type.tiny, color = colors.quiet, maxLines = 3, overflow = TextOverflow.Ellipsis)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Badge("مجموعه", R.drawable.ic_layers, colors.sky)
            Text("${item.count.fa} کتاب", style = Type.tiny, color = colors.quiet)
        }
    }
}

@Composable
fun CollectionRow(items: List<BookSet>, hint: String? = null) {
    if (items.isEmpty()) return
    val width = if (LocalWide.current) 200.dp else 176.dp
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionTitle("مجموعه‌ها", hint)
        CardRow(items, { it.slug }, width, words = { CollectionWords(it) }) { CollectionCard(it, Modifier.width(width)) }
    }
}

/** Books side by side, as many as fit. */
@Composable
fun BookGrid(books: List<Book>, header: LazyGridScope.() -> Unit = {}, footer: LazyGridScope.() -> Unit = {}) {
    LazyVerticalGrid(
        GridCells.Adaptive(if (LocalWide.current) 168.dp else 145.dp), Modifier.fillMaxSize().testTag("books"),
        contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(20.dp), horizontalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        header()
        items(books, { it.slug }) { BookCard(it) }
        footer()
    }
}

fun LazyGridScope.wide(content: @Composable () -> Unit) = item(span = { GridItemSpan(maxLineSpan) }) { content() }

/** The books of a list that have come so far. */
private class Found {
    var sort by mutableStateOf("relevant")
    var books by mutableStateOf(emptyList<Book>())
    var collections by mutableStateOf(emptyList<BookSet>())
    var next by mutableStateOf<Int?>(1)
    var problem by mutableStateOf<ServerError?>(null)
    var loaded: Pair<Map<String, String>, String>? = null

    suspend fun load(server: Server, filter: Map<String, String>, page: Int) {
        val order = sort
        try {
            val answer: BookPage = server.get("books", filter + mapOf("sort" to order, "page" to "$page"))
            // The same book can come twice if the list moved between pages.
            val known = if (page == 1) emptyList() else books
            books = (known + answer.items).distinctBy { it.slug }
            if (page == 1) collections = answer.collections
            next = answer.next
            loaded = filter to order
            problem = null
        } catch (error: ServerError) {
            problem = error
        }
    }
}

/** Every book of a category, topic or writer. */
@Composable
fun BookListPage(list: BookList) {
    val found = keep("found") { Found().apply { sort = list.sort } }
    Screen(list.title, actions = { SortMenu(found) }) { Books(list.filter, found) }
}

/** The answer to a search, below the field where it is typed. */
@Composable
fun SearchResults(query: String) {
    val found = keep("found") { Found() }
    Column {
        Books(mapOf("q" to query), found, isTyped = true)
    }
}

@Composable
private fun RowScope.SortMenu(found: Found) {
    var isOpen by remember { mutableStateOf(false) }
    Box {
        IconAction(R.drawable.ic_sort, "ترتیب") { isOpen = true }
        DropdownMenu(isOpen, { isOpen = false }, containerColor = colors.page) {
            for ((key, title) in listOf("relevant" to "مرتبط‌ترین", "newest" to "تازه‌ترین", "alphabet" to "الفبا")) {
                DropdownMenuItem(
                    { Text(title, style = Type.body) },
                    {
                        found.sort = key
                        isOpen = false
                    },
                    trailingIcon = if (found.sort == key) { { Symbol(R.drawable.ic_check, size = 20.dp) } } else null,
                )
            }
        }
    }
}

@Composable
private fun Books(filter: Map<String, String>, found: Found, isTyped: Boolean = false) {
    val server = LocalApp.current.server
    val scope = rememberCoroutineScope()
    LaunchedEffect(filter, found.sort) {
        // Coming back from a book must not lose the place in the list.
        if (found.loaded == filter to found.sort) return@LaunchedEffect
        // Typing changes the search many times a second.
        if (isTyped) delay(300)
        found.load(server, filter, 1)
    }
    val problem = found.problem
    val next = found.next
    val isEmpty = found.books.isEmpty() && found.collections.isEmpty()
    when {
        problem != null && isEmpty -> Problem(problem) { scope.launch { found.load(server, filter, 1) } }
        isEmpty && next == null -> Empty("کتابی پیدا نشد", R.drawable.ic_menu_book)
        isEmpty -> Waiting()
        else -> BookGrid(
            found.books,
            header = {
                if (found.collections.isNotEmpty()) {
                    wide {
                        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            SectionTitle("مجموعه‌ها", modifier = Modifier)
                            CardRow(found.collections, { it.slug }, 160.dp, PaddingValues(0.dp), { CollectionWords(it) }) {
                                CollectionCard(it, Modifier.width(160.dp))
                            }
                            if (found.books.isNotEmpty()) SectionTitle("کتاب‌ها", modifier = Modifier.padding(top = 12.dp))
                        }
                    }
                }
            },
            footer = {
                if (next != null) {
                    wide {
                        if (problem != null) {
                            TextButton({ scope.launch { found.load(server, filter, next) } }) { Text("تلاش دوباره") }
                        } else {
                            Waiting(Modifier.fillMaxWidth().height(72.dp))
                            LaunchedEffect(next, found.sort) { if (found.loaded == filter to found.sort) found.load(server, filter, next) }
                        }
                    }
                }
            },
        )
    }
}

@Composable
fun CollectionPage(item: BookSet) {
    val server = LocalApp.current.server
    Screen("") {
        Loading("collection", load = { server.get<BookSetDetails>("collections/${item.slug}") }) { details ->
            BookGrid(details.books, header = {
                wide {
                    Column(Modifier.widthIn(max = 680.dp), Arrangement.spacedBy(4.dp)) {
                        Text(details.name, style = Type.title, color = colors.ink)
                        Text(details.tagline, color = colors.quiet)
                        Text("به انتخاب ${details.curator}", style = Type.small, color = colors.quiet)
                        if (details.description.isNotEmpty()) Text(details.description, Modifier.padding(top = 6.dp))
                    }
                }
            })
        }
    }
}

/** A book in a list. */
@Composable
fun BookLine(book: Book, modifier: Modifier = Modifier, note: String? = null, percent: Int? = null, action: (@Composable () -> Unit)? = null, open: () -> Unit) {
    Row(
        modifier.fillMaxWidth().clickable(onClick = open).padding(start = 16.dp, end = if (action == null) 16.dp else 4.dp, top = 10.dp, bottom = 10.dp),
        Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
    ) {
        Cover(book, Modifier.size(64.dp))
        Column(Modifier.weight(1f), Arrangement.spacedBy(2.dp)) {
            Text(book.title, style = Type.strong, color = colors.ink, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Text(book.author, style = Type.small, color = colors.quiet, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (note != null) Text(note, style = Type.tiny, color = colors.quiet)
            if (percent != null) Bar(percent, Modifier.padding(top = 4.dp))
        }
        action?.invoke()
    }
}

/** How much of a book is read. */
@Composable
fun Bar(percent: Int, modifier: Modifier = Modifier) {
    LinearProgressIndicator(
        { percent / 100f }, modifier.fillMaxWidth().height(4.dp).semantics { contentDescription = "${percent.fa} درصد" },
        Leaf, colors.resting.copy(alpha = 0.6f), gapSize = 0.dp, drawStopIndicator = {},
    )
}
