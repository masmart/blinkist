package app.ketabch.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.pager.VerticalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.ketabch.R
import app.ketabch.app.Cover
import app.ketabch.app.Empty
import app.ketabch.app.IconAction
import app.ketabch.app.Loading
import app.ketabch.app.LocalApp
import app.ketabch.app.Route
import app.ketabch.app.Screen
import app.ketabch.app.TintedPanel
import app.ketabch.app.Type
import app.ketabch.app.colors
import app.ketabch.app.fa
import app.ketabch.app.keep
import app.ketabch.app.share
import app.ketabch.server.Book
import app.ketabch.server.Home

/** One book in one sentence, a screen at a time. */
@Composable
fun ShortsPage() {
    val server = LocalApp.current.server
    // Chosen once, so that coming back does not shuffle the cards.
    val chosen = keep("chosen") { mutableListOf<Book>() }
    Screen("کوتاه") {
        Loading("shorts", load = {
            if (chosen.isEmpty()) {
                val home: Home = server.get("home")
                chosen += (home.recommended + home.popular + home.latest).filter { it.tagline.isNotEmpty() }.distinctBy { it.slug }.shuffled()
            }
            chosen.toList()
        }) { books ->
            if (books.isEmpty()) {
                Empty("هنوز چیزی اینجا نیست", R.drawable.ic_bolt)
            } else {
                VerticalPager(
                    rememberPagerState { books.size }, Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 24.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) { ShortCard(books[it]) }
            }
        }
    }
}

@Composable
private fun ShortCard(book: Book) {
    val app = LocalApp.current
    val context = LocalContext.current
    TintedPanel(book, Modifier.fillMaxSize().padding(horizontal = 16.dp, vertical = 8.dp).widthIn(max = 720.dp)) {
        Column(Modifier.fillMaxSize().padding(start = 24.dp, end = 12.dp, top = 24.dp, bottom = 20.dp)) {
            Box(Modifier.weight(1f).fillMaxWidth().padding(end = 12.dp), Alignment.CenterStart) {
                BasicText(
                    book.tagline, style = Type.large.copy(color = colors.ink), overflow = TextOverflow.Ellipsis,
                    autoSize = TextAutoSize.StepBased(16.sp, 34.sp, 1.sp),
                )
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Row(
                    Modifier.weight(1f).clickable { app.router.open(Route.OfBook(book)) }.testTag("short"),
                    Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
                ) {
                    Cover(book, Modifier.size(72.dp))
                    Column {
                        Text(book.title, style = Type.strong, color = colors.ink, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Text(book.author, style = Type.small, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text("${book.minutes.fa} دقیقه", style = Type.tiny)
                    }
                }
                SaveButton(book, 26.dp)
                IconAction(R.drawable.ic_share, "هم‌رسانی", size = 26.dp) {
                    context.share("${book.tagline}\n${book.title}، ${book.author}\n${app.server.page(book)}")
                }
            }
        }
    }
}
