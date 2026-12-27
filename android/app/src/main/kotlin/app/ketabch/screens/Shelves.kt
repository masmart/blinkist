package app.ketabch.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import app.ketabch.R
import app.ketabch.app.Confirm
import app.ketabch.app.IconAction
import app.ketabch.app.Labeled
import app.ketabch.app.LocalApp
import app.ketabch.app.LocalPage
import app.ketabch.app.MainButton
import app.ketabch.app.Route
import app.ketabch.app.Screen
import app.ketabch.app.SecondButton
import app.ketabch.app.Symbol
import app.ketabch.app.Type
import app.ketabch.app.Work
import app.ketabch.app.colors
import app.ketabch.app.fa
import app.ketabch.app.keep
import app.ketabch.app.rememberWork
import app.ketabch.app.share
import app.ketabch.app.toggled
import app.ketabch.server.Book
import app.ketabch.server.BookShelf
import app.ketabch.server.ServerError

/** Asks for a name. */
@Composable
private fun NameDialog(title: String, action: String, first: String, close: () -> Unit, use: (String) -> Unit) {
    var name by remember { mutableStateOf(first) }
    AlertDialog(
        onDismissRequest = close,
        title = { Text(title) },
        text = {
            OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth().testTag("shelf-name"), placeholder = { Text("مثلاً «برای شروع کار تازه»") }, singleLine = true)
        },
        confirmButton = { TextButton({ close(); use(name.trim()) }, Modifier.testTag("use-name"), enabled = name.isNotBlank()) { Text(action) } },
        dismissButton = { TextButton(close) { Text("انصراف") } },
    )
}

/** Asks for a name and makes a shelf with it. [work] belongs to the page, which stays to show what went wrong. */
@Composable
fun ShelfNaming(work: Work, close: () -> Unit, made: (BookShelf) -> Unit) {
    val app = LocalApp.current
    NameDialog("قفسهٔ تازه", "ساختن", "", close) { name ->
        work.run {
            val shelf: BookShelf = app.server.send("POST", "shelves", "name" to name)
            app.session.changed()
            made(shelf)
        }
    }
}

/** A member's own shelf. */
@Composable
fun ShelfPage(first: BookShelf) {
    val app = LocalApp.current
    val page = LocalPage.current
    val context = LocalContext.current
    val work = rememberWork()
    val kept = keep("shelf") { mutableStateOf(first) }
    var shelf by kept
    var isLoaded by remember { mutableStateOf(false) }
    var isOpen by remember { mutableStateOf(false) }
    var asksName by remember { mutableStateOf(false) }
    var asksToDelete by remember { mutableStateOf(false) }
    LaunchedEffect(page) {
        work.run {
            shelf = app.server.get("shelves/${first.id}")
            isLoaded = true
        }
    }
    fun change(value: Pair<String, Any>) = work.run {
        shelf = app.server.send("PUT", "shelves/${shelf.id}", value)
        app.session.changed()
    }
    Screen(shelf.name, actions = {
        Box {
            IconAction(R.drawable.ic_more_vert, "تنظیمات قفسه", tag = "shelf-menu") { isOpen = true }
            DropdownMenu(isOpen, { isOpen = false }, containerColor = colors.page) {
                @Composable
                fun item(text: String, icon: Int, action: () -> Unit) = DropdownMenuItem({ Text(text, style = Type.body) }, {
                    isOpen = false
                    action()
                }, leadingIcon = { Symbol(icon) })
                item("تغییر نام", R.drawable.ic_edit) { asksName = true }
                if (shelf.link != null) item("بستن لینک", R.drawable.ic_close) { change("shared" to false) }
                item("حذف قفسه", R.drawable.ic_delete) { asksToDelete = true }
            }
        }
    }) {
        LazyColumn(Modifier.fillMaxSize()) {
            item {
                Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp), Arrangement.spacedBy(10.dp)) {
                    Text("${shelf.count.fa} کتاب", color = colors.quiet)
                    val link = shelf.link
                    if (link != null) {
                        MainButton("فرستادن لینک قفسه", icon = R.drawable.ic_share, tag = "send-shelf") { context.share("${shelf.name}\n$link") }
                        Text("هر کس لینک را داشته باشد این قفسه را می‌بیند. نام و ایمیل شما نشان داده نمی‌شود.", style = Type.tiny, color = colors.quiet)
                    } else {
                        SecondButton("گرفتن لینک برای فرستادن", icon = R.drawable.ic_link, tag = "share-shelf") { change("shared" to true) }
                    }
                }
            }
            if (shelf.books.isEmpty() && isLoaded) {
                item { Labeled("این قفسه خالی است. در صفحهٔ هر کتاب، دکمهٔ قفسه را بزنید تا اینجا بیاید.", R.drawable.ic_shelves, Modifier.padding(24.dp), color = colors.quiet) }
            }
            items(shelf.books, { it.slug }) { book ->
                BookLine(book, note = "${book.minutes.fa} دقیقه", action = {
                    Remove("برداشتن") {
                        work.run {
                            app.server.perform("DELETE", "shelves/${shelf.id}/books/${book.slug}")
                            val left = shelf.books.filter { it.slug != book.slug }
                            shelf = shelf.copy(books = left, count = left.size)
                            app.session.changed()
                        }
                    }
                }) { app.router.open(Route.OfBook(book)) }
            }
        }
    }
    if (asksName) NameDialog("نام قفسه", "ذخیره", shelf.name, { asksName = false }) { change("name" to it) }
    if (asksToDelete) {
        Confirm("این قفسه حذف شود؟ کتاب‌ها در کتابخانه می‌مانند.", "حذف قفسه", { asksToDelete = false }) {
            work.run {
                app.server.perform("DELETE", "shelves/${shelf.id}")
                app.session.changed()
                app.router.close(page)
            }
        }
    }
}

/** Puts one book on shelves and takes it off them. */
@Composable
fun ShelfPicker(book: Book, close: () -> Unit) {
    val app = LocalApp.current
    val work = rememberWork()
    var shelves by remember { mutableStateOf<List<BookShelf>?>(null) }
    var holding by remember { mutableStateOf(emptySet<Int>()) }
    var problem by remember { mutableStateOf<String?>(null) }
    var namesShelf by remember { mutableStateOf(false) }
    LaunchedEffect(book.slug) {
        try {
            holding = app.server.get("books/${book.slug}/shelves")
            shelves = app.server.get("shelves")
        } catch (error: ServerError) {
            problem = error.message
        }
    }
    fun toggle(shelf: BookShelf) {
        val wanted = shelf.id !in holding
        holding = holding.toggled(shelf.id)
        work.run {
            try {
                app.server.perform(if (wanted) "PUT" else "DELETE", "shelves/${shelf.id}/books/${book.slug}")
                app.session.changed()
            } catch (error: ServerError) {
                holding = if (wanted) holding - shelf.id else holding + shelf.id
                throw error
            }
        }
    }
    // Takes the place of the sheet: the keyboard under a dialog can push a sheet away.
    if (namesShelf) {
        ShelfNaming(work, { namesShelf = false }) { made ->
            shelves = listOf(made) + shelves.orEmpty()
            toggle(made)
        }
        return
    }
    ModalBottomSheet(close, containerColor = colors.page) {
        // One height from the start: a sheet that grows while it opens hides its last row.
        Column(Modifier.height(400.dp)) {
            Text("گذاشتن در قفسه", Modifier.padding(horizontal = 20.dp, vertical = 4.dp), style = Type.section, color = colors.ink)
            val items = shelves
            when {
                problem != null -> Text(problem.orEmpty(), Modifier.padding(24.dp), color = colors.quiet)
                items == null -> Box(Modifier.fillMaxWidth().padding(32.dp), Alignment.Center) { CircularProgressIndicator() }
                else -> LazyColumn(Modifier.padding(bottom = 24.dp)) {
                    item {
                        Labeled(
                            "قفسهٔ تازه", R.drawable.ic_add,
                            Modifier.fillMaxWidth().clickable { namesShelf = true }.testTag("add-shelf").padding(horizontal = 20.dp, vertical = 14.dp), Type.strong, colors.accent,
                        )
                    }
                    items(items, { it.id }) { shelf ->
                        val isOn = shelf.id in holding
                        Row(
                            Modifier.fillMaxWidth().clickable(role = Role.Checkbox) { toggle(shelf) }.semantics { selected = isOn }.testTag("choice")
                                .heightIn(min = 52.dp).padding(horizontal = 20.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(shelf.name, Modifier.weight(1f), color = colors.ink)
                            Symbol(if (isOn) R.drawable.ic_check_circle_fill else R.drawable.ic_circle, tint = if (isOn) colors.accent else colors.resting)
                        }
                    }
                }
            }
        }
    }
}
