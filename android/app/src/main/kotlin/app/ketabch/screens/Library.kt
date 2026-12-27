package app.ketabch.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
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
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import app.ketabch.R
import app.ketabch.app.ArchedCover
import app.ketabch.app.Centered
import app.ketabch.app.Cover
import app.ketabch.app.Empty
import app.ketabch.app.IconAction
import app.ketabch.app.Labeled
import app.ketabch.app.LibraryPart
import app.ketabch.app.Loading
import app.ketabch.app.LocalApp
import app.ketabch.app.LocalPage
import app.ketabch.app.MainButton
import app.ketabch.app.Route
import app.ketabch.app.Screen
import app.ketabch.app.SectionTitle
import app.ketabch.app.Sheet
import app.ketabch.app.Symbol
import app.ketabch.app.Type
import app.ketabch.app.Waiting
import app.ketabch.app.colors
import app.ketabch.app.fa
import app.ketabch.app.keep
import app.ketabch.app.partName
import app.ketabch.app.persian
import app.ketabch.app.rememberWork
import app.ketabch.app.share
import app.ketabch.server.Book
import app.ketabch.server.BookHighlights
import app.ketabch.server.Highlight
import app.ketabch.server.Library
import app.ketabch.server.Reading
import app.ketabch.server.ServerError
import java.text.Collator
import kotlinx.coroutines.launch

/** What the library page knows; downloads open without a connection, so the rest of the page stays. */
private class Kept {
    var library by mutableStateOf<Library?>(null)
    var problem by mutableStateOf<ServerError?>(null)
}

@Composable
fun LibraryPage() {
    val app = LocalApp.current
    if (!app.session.isSignedIn) {
        Screen("کتابخانه") {
            Empty("کتابخانهٔ شما", R.drawable.ic_shelves, "برای دیدن کتاب‌های ذخیره‌شده، هایلایت‌ها و جای مطالعه وارد شوید.") {
                MainButton("ورود یا ثبت‌نام", Modifier.width(280.dp)) { app.router.sheet = Sheet.SIGN_UP }
            }
        }
        return
    }
    val kept = keep("library") { Kept() }
    val scope = rememberCoroutineScope()
    val work = rememberWork()
    var isPulled by remember { mutableStateOf(false) }
    var namesShelf by remember { mutableStateOf(false) }
    suspend fun load() {
        try {
            kept.library = app.server.get("library")
            kept.problem = null
        } catch (error: ServerError) {
            kept.problem = error
        }
    }
    LaunchedEffect(app.session.changes) { load() }
    val library = kept.library
    Screen("کتابخانه", actions = {
        ReminderButton()
        IconAction(R.drawable.ic_add, "قفسهٔ تازه", tag = "new-shelf") { namesShelf = true }
    }) {
        PullToRefreshBox(isPulled, {
            scope.launch {
                isPulled = true
                try { load() } finally { isPulled = false }
            }
        }, Modifier.fillMaxSize()) {
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).testTag("library")) {
                // Room for the gift button at the foot.
                Centered(900.dp, Modifier.padding(top = 8.dp, bottom = 96.dp)) {
                    Column(verticalArrangement = Arrangement.spacedBy(32.dp)) {
                        InProgress(library, kept.problem) { scope.launch { load() } }
                        Column {
                            PartRow(LibraryPart.SAVED, R.drawable.ic_bookmark, library?.saved?.size)
                            PartRow(LibraryPart.COPIES, R.drawable.ic_download, app.shelf.copies.size)
                            PartRow(LibraryPart.HIGHLIGHTS, R.drawable.ic_ink_highlighter, library?.highlights)
                        }
                        if (library != null) Shelves(library) { namesShelf = true }
                    }
                }
            }
            GiftButton(Modifier.align(Alignment.BottomCenter))
        }
    }
    if (namesShelf) ShelfNaming(work, { namesShelf = false }) { app.router.open(Route.Shelf(it)) }
}

@Composable
private fun InProgress(library: Library?, problem: ServerError?, retry: () -> Unit) {
    val router = LocalApp.current.router
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionTitle("نیمه‌تمام") { TextButton({ router.open(Route.InLibrary(LibraryPart.HISTORY)) }, Modifier.testTag("history")) { Text("تاریخچه") } }
        when {
            library != null && library.reading.isNotEmpty() -> LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                items(library.reading, { it.book.slug }) { ReadingCard(it) }
            }
            library != null -> Text("کتابی نیمه‌کاره نیست. از خانه یا جستجو یکی باز کنید.", Modifier.padding(horizontal = 16.dp), color = colors.quiet)
            problem != null -> Column(Modifier.padding(horizontal = 16.dp)) {
                Labeled(problem.message, R.drawable.ic_wifi_off, color = colors.quiet)
                TextButton(retry) { Text("تلاش دوباره") }
            }
            else -> Waiting(Modifier.fillMaxWidth().height(100.dp))
        }
    }
}

/** A book that was begun, with its cover standing on the card's edge. */
@Composable
private fun ReadingCard(item: Reading) {
    val router = LocalApp.current.router
    val book = item.book
    var isOpen by remember { mutableStateOf(false) }
    Row(Modifier.size(316.dp, 104.dp).clip(RoundedCornerShape(8.dp)).background(colors.card)) {
        Row(
            Modifier.weight(1f).fillMaxHeight().combinedClickable(onLongClickLabel = "صفحهٔ کتاب", onLongClick = { isOpen = true }) { router.read(book) }.testTag("continue"),
            Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
        ) {
            ArchedCover(book, Modifier.width(100.dp).align(Alignment.Bottom))
            Column {
                Text(book.title, style = Type.strong, color = colors.ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(book.author, style = Type.small, color = colors.quiet, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Bar(item.progress.percent, Modifier.padding(top = 10.dp))
            }
            DropdownMenu(isOpen, { isOpen = false }, containerColor = colors.page) {
                DropdownMenuItem({ Text("صفحهٔ کتاب", style = Type.body) }, {
                    isOpen = false
                    router.open(Route.OfBook(book))
                })
            }
        }
        Box(Modifier.align(Alignment.Bottom).clickable { router.read(book, listen = book.hasAudio) }.size(62.dp, 58.dp), Alignment.Center) {
            Box(Modifier.size(38.dp).background(colors.ink, CircleShape), Alignment.Center) {
                Symbol(
                    if (book.hasAudio) R.drawable.ic_play_arrow_fill else R.drawable.ic_menu_book_fill,
                    if (book.hasAudio) "گوش بده" else "بخوان", size = 22.dp, tint = colors.page,
                )
            }
        }
    }
}

@Composable
private fun PartRow(part: LibraryPart, icon: Int, count: Int?) {
    val router = LocalApp.current.router
    Row(
        Modifier.fillMaxWidth().clickable { router.open(Route.InLibrary(part)) }.testTag("library-${part.name}").padding(horizontal = 16.dp, vertical = 9.dp),
        Arrangement.spacedBy(16.dp), Alignment.CenterVertically,
    ) {
        Box(Modifier.size(60.dp).background(colors.card, RoundedCornerShape(10.dp)), Alignment.Center) { Symbol(icon, tint = colors.ink) }
        Column(Modifier.weight(1f)) {
            Text(part.title, style = Type.strong, color = colors.ink)
            if (count != null) Text("${count.fa} مورد", style = Type.small, color = colors.quiet)
        }
        Symbol(R.drawable.ic_chevron_right, tint = colors.resting)
    }
}

// Shelves ----------------------------------------------------------------------

@Composable
private fun Shelves(library: Library, make: () -> Unit) {
    val router = LocalApp.current.router
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionTitle("قفسه‌ها") { TextButton(make) { Text("قفسهٔ تازه") } }
        if (library.shelves.isEmpty()) {
            ShelfCard(library.saved, make) { Text("کتاب‌ها را در یک قفسه بچینید و با یک لینک برای دوستانتان بفرستید.", color = colors.ink) }
        }
        for (shelf in library.shelves) {
            ShelfCard(shelf.books, { router.open(Route.Shelf(shelf)) }) {
                Text(shelf.name, style = Type.strong, color = colors.ink, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text("${shelf.count.fa} کتاب" + if (shelf.link == null) "" else "، با لینک باز است", style = Type.small, color = colors.quiet)
            }
        }
    }
}

@Composable
private fun ShelfCard(books: List<Book>, open: () -> Unit, words: @Composable () -> Unit) {
    Row(
        Modifier.padding(horizontal = 16.dp).fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(colors.card).clickable(onClick = open)
            .testTag("shelf").heightIn(min = 104.dp).padding(16.dp),
        Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f), Arrangement.spacedBy(4.dp)) { words() }
        CoverPile(books)
    }
}

/** A few covers, one behind the other. */
@Composable
private fun CoverPile(books: List<Book>) {
    Box(Modifier.size(96.dp, 76.dp).clearAndSetSemantics {}, Alignment.Center) {
        if (books.isEmpty()) Symbol(R.drawable.ic_shelves, size = 44.dp, tint = colors.ink.copy(alpha = 0.5f))
        for (place in minOf(3, books.size) - 1 downTo 0) {
            Cover(books[place], Modifier.offset(x = 10.dp * place - 8.dp).rotate(place * -9f).width(58.dp).shadow(2.dp, RoundedCornerShape(8.dp)))
        }
    }
}

// The pages behind the rows ----------------------------------------------------

@Composable
fun LibraryPartPage(part: LibraryPart) {
    val app = LocalApp.current
    Screen(part.title) {
        when (part) {
            LibraryPart.SAVED -> Loading("saved", app.session.changes, load = { app.server.get<Library>("library") }) { library ->
                if (library.saved.isEmpty()) Empty("کتابی ذخیره نکرده‌اید", R.drawable.ic_bookmark, "نشان کنار هر کتاب، آن را اینجا نگه می‌دارد.")
                else BookGrid(library.saved)
            }
            LibraryPart.HISTORY -> Loading("history", app.session.changes, load = { app.server.get<Library>("library") }) { History(it) }
            LibraryPart.HIGHLIGHTS -> Loading("highlights", app.session.changes, load = { app.server.get<List<BookHighlights>>("highlights") }) { HighlightedBooks(it) }
            LibraryPart.COPIES -> Copies()
        }
    }
}

@Composable
private fun History(library: Library) {
    val app = LocalApp.current
    val work = rememberWork()
    if (library.reading.isEmpty() && library.finished.isEmpty()) {
        Empty("هنوز کتابی نخوانده‌اید", R.drawable.ic_menu_book, "کتاب‌هایی که باز می‌کنید اینجا می‌مانند.")
        return
    }
    fun forget(book: Book) = work.run {
        app.server.perform("DELETE", "books/${book.slug}/progress")
        app.session.changed()
    }
    @Composable
    fun title(text: String) = Text(text, Modifier.padding(horizontal = 16.dp, vertical = 10.dp).semantics { heading() }, style = Type.strong, color = colors.quiet)
    LazyColumn(Modifier.fillMaxSize()) {
        if (library.reading.isNotEmpty()) item { title("نیمه‌تمام") }
        items(library.reading, { it.book.slug }) { item ->
            BookLine(item.book, Modifier, partName(item.progress.order), item.progress.percent, { Remove("حذف از فهرست") { forget(item.book) } }) { app.router.read(item.book) }
        }
        if (library.finished.isNotEmpty()) item { title("تمام‌شده") }
        items(library.finished, { "finished ${it.slug}" }) { book ->
            BookLine(book, action = { Remove("حذف از فهرست") { forget(book) } }) { app.router.open(Route.OfBook(book)) }
        }
    }
}

@Composable
fun Remove(label: String, remove: () -> Unit) = IconAction(R.drawable.ic_close, label, tint = colors.quiet, size = 20.dp, onClick = remove)

@Composable
private fun Copies() {
    val app = LocalApp.current
    val order = remember { Collator.getInstance(persian) }
    val copies = app.shelf.copies.values.sortedWith { one, two -> order.compare(one.book.title, two.book.title) }
    if (copies.isEmpty()) {
        Empty("کتابی روی دستگاه نیست", R.drawable.ic_download, "با دکمهٔ دانلود در صفحهٔ هر کتاب، متن و صوتش بدون اینترنت هم باز می‌شود.")
        return
    }
    LazyColumn(Modifier.fillMaxSize()) {
        items(copies, { it.book.slug }) { copy ->
            BookLine(copy.book, note = copy.expires?.let { "تا ${it.fa} بدون اینترنت" }, action = { Remove("حذف از دستگاه") { app.shelf.remove(copy.book.slug) } }) {
                app.router.read(copy.book)
            }
        }
    }
}

// Highlights -------------------------------------------------------------------

@Composable
private fun HighlightedBooks(groups: List<BookHighlights>) {
    val router = LocalApp.current.router
    if (groups.isEmpty()) {
        Empty("هایلایتی ندارید", R.drawable.ic_ink_highlighter, "هنگام مطالعه، بخشی از متن را انتخاب کنید و «هایلایت» را بزنید.")
        return
    }
    LazyColumn(Modifier.fillMaxSize()) {
        items(groups, { it.book.slug }) { group ->
            BookLine(group.book, Modifier.testTag("highlighted"), "${group.items.size.fa} هایلایت") { router.open(Route.Highlights(group)) }
        }
    }
}

/** Everything marked in one book. */
@Composable
fun HighlightsPage(group: BookHighlights) {
    val app = LocalApp.current
    val page = LocalPage.current
    val work = rememberWork()
    val kept = keep("items") { mutableStateOf(group.items) }
    fun remove(item: Highlight) = work.run {
        app.server.perform("DELETE", "highlights/${item.id}")
        kept.value = kept.value.filter { it.id != item.id }
        app.session.changed()
        if (kept.value.isEmpty()) app.router.close(page)
    }
    Screen("هایلایت‌ها") {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 16.dp)) {
            item { BookLine(group.book) { app.router.open(Route.OfBook(group.book)) } }
            items(kept.value, { it.id }) { item -> HighlightCard(group.book, item) { remove(item) } }
        }
    }
}

@Composable
private fun HighlightCard(book: Book, item: Highlight, remove: () -> Unit) {
    val app = LocalApp.current
    val context = LocalContext.current
    Column(
        Modifier.padding(horizontal = 16.dp, vertical = 6.dp).fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(colors.sand)
            .clickable { app.router.read(book, item.order) }.padding(start = 16.dp, top = 14.dp, end = 6.dp, bottom = 4.dp),
    ) {
        Text(item.text, Modifier.padding(end = 10.dp), color = colors.ink)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(item.idea.orEmpty(), Modifier.weight(1f), style = Type.tiny, color = colors.accent)
            // The system's sheet offers copying as well.
            IconAction(R.drawable.ic_share, "هم‌رسانی", size = 20.dp) { context.share("«${item.text}»\n${book.title}، ${book.author}") }
            IconAction(R.drawable.ic_delete, "حذف", size = 20.dp, onClick = remove)
        }
    }
}
