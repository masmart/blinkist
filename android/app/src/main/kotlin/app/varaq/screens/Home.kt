package app.varaq.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import app.varaq.R
import app.varaq.app.BookList
import app.varaq.app.Chip
import app.varaq.app.Cover
import app.varaq.app.IconAction
import app.varaq.app.Labeled
import app.varaq.app.Leaf
import app.varaq.app.Loading
import app.varaq.app.LocalApp
import app.varaq.app.LocalWide
import app.varaq.app.Navy
import app.varaq.app.Place
import app.varaq.app.Reminder
import app.varaq.app.Route
import app.varaq.app.Screen
import app.varaq.app.SectionTitle
import app.varaq.app.Sheet
import app.varaq.app.Symbol
import app.varaq.app.TintedPanel
import app.varaq.app.Type
import app.varaq.app.arch
import app.varaq.app.bold
import app.varaq.app.clock
import app.varaq.app.colors
import app.varaq.app.icon
import app.varaq.app.isOn
import app.varaq.app.partName
import app.varaq.app.rememberWork
import app.varaq.app.share
import app.varaq.app.turn
import app.varaq.server.Book
import app.varaq.server.Category
import app.varaq.server.Home
import app.varaq.server.Reading
import java.time.Duration
import java.time.Instant
import kotlinx.coroutines.delay

@Composable
fun HomePage() {
    val app = LocalApp.current
    val isWide = LocalWide.current
    var hidesInvitation by remember { mutableStateOf(app.storage.isOn("hidesInvitation")) }
    Screen("خانه", actions = {
        if (!isWide) IconAction(R.drawable.ic_settings, "حساب و تنظیمات", tag = "settings") { app.router.open(Route.Account) }
    }) {
        Loading("home", app.session.changes, load = {
            val home: Home = app.server.get("home")
            // The server knows the tastes of members only.
            if (app.session.isSignedIn || app.tastes.categories.isEmpty()) home
            else home.copy(recommended = app.server.picks(app.tastes.categories.sorted().take(4)).map { it.first }.take(20))
        }) { home ->
            Box(Modifier.fillMaxSize()) {
                // Room for the gift button over the last row.
                LazyColumn(Modifier.fillMaxSize().testTag("home"), contentPadding = PaddingValues(top = 8.dp, bottom = 96.dp), verticalArrangement = Arrangement.spacedBy(36.dp)) {
                    if (!app.session.isSignedIn && !hidesInvitation) {
                        item {
                            Invitation {
                                hidesInvitation = true
                                app.storage.turn("hidesInvitation", true)
                            }
                        }
                    }
                    home.daily?.let { item { DailyBook(it, home.dailyUntil) } }
                    if (home.reading.isNotEmpty()) item { ContinueReading(home.reading) }
                    fun row(title: String, hint: String, books: List<Book>, more: BookList? = null) {
                        if (books.isNotEmpty()) item { BookRow(title, books, hint, more) }
                    }
                    row("برای شما", "با توجه به علاقه‌هایتان، فکر می‌کنیم این‌ها را بپسندید.", home.recommended)
                    row("پرطرفدارها", "کتاب‌هایی که دیگران بیشتر پسندیده‌اند", home.popular, BookList("پرطرفدارها"))
                    if (home.categories.isNotEmpty()) item { Categories(home.categories) }
                    if (home.collections.isNotEmpty()) item { CollectionRow(home.collections, "کتاب‌هایی که کنار هم معنا پیدا می‌کنند") }
                    row("تازه‌ها", "آخرین کتاب‌هایی که اضافه شده‌اند", home.latest, BookList("تازه‌ها", sort = "newest"))
                }
                GiftButton(Modifier.align(Alignment.BottomCenter), home.trialDays)
            }
        }
    }
}

@Composable
private fun ContinueReading(items: List<Reading>) {
    val router = LocalApp.current.router
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionTitle("ادامهٔ مطالعه")
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            items(items, { it.book.slug }) { item ->
                Row(
                    Modifier.width(290.dp).clip(RoundedCornerShape(16.dp)).background(colors.card).clickable { router.read(item.book) }.padding(12.dp),
                    Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
                ) {
                    Cover(item.book, Modifier.size(72.dp))
                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(item.book.title, style = Type.small.bold, color = colors.ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(partName(item.progress.order), style = Type.tiny, color = colors.quiet)
                        Bar(item.progress.percent)
                    }
                }
            }
        }
    }
}

@Composable
private fun Categories(items: List<Category>) {
    val router = LocalApp.current.router
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionTitle("دسته‌ها")
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(items, { it.id }) { Chip(it.name, icon = it.icon) { router.open(Route.Books(BookList.of(it))) } }
        }
    }
}

@Composable
private fun Invitation(hide: () -> Unit) {
    val router = LocalApp.current.router
    Column(Modifier.padding(horizontal = 16.dp).fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(colors.sky).padding(start = 20.dp, top = 12.dp, end = 8.dp, bottom = 10.dp)) {
        Row {
            Text("کتابخانهٔ خودتان را بسازید", Modifier.weight(1f).padding(top = 8.dp), style = Type.lead.bold, color = colors.ink)
            IconAction(R.drawable.ic_close, "بستن", onClick = hide)
        }
        Text("با حساب ورق جای مطالعه، هایلایت‌ها و کتاب‌های ذخیره‌شده‌تان روی همهٔ دستگاه‌ها می‌ماند.", Modifier.padding(end = 12.dp), style = Type.small)
        TextButton({ router.sheet = Sheet.SIGN_UP }, contentPadding = PaddingValues(0.dp)) {
            Text("ساختن حساب", style = Type.strong, color = colors.accent)
            Symbol(R.drawable.ic_chevron_right, tint = colors.accent)
        }
    }
}

/** Offers the free days, as long as there are any. */
@Composable
fun GiftButton(modifier: Modifier = Modifier, guestDays: Int = 0) {
    val app = LocalApp.current
    if ((app.session.user?.trialDays ?: guestDays) <= 0) return
    val shape = RoundedCornerShape(50)
    Surface(
        { app.router.sheet = Sheet.JOURNEY }, modifier.padding(bottom = 14.dp).shadow(6.dp, shape).testTag("gift"),
        shape = shape, color = Leaf, contentColor = Navy,
    ) {
        Labeled("هدیهٔ شما", R.drawable.ic_redeem, Modifier.height(54.dp).padding(horizontal = 24.dp), Type.strong, Navy)
    }
}

/** Turns the daily reminder of the free book on and off. */
@Composable
fun ReminderButton() {
    val app = LocalApp.current
    val work = rememberWork()
    val isOn = app.reminder.isOn
    IconAction(if (isOn) R.drawable.ic_notifications_fill else R.drawable.ic_notifications, if (isOn) "خاموش کردن یادآوری هر روز" else "یادآوری هر روز") {
        if (isOn) app.reminder.turnOff() else work.run { if (!app.reminder.turnOn()) work.problem = Reminder.REFUSED }
    }
}

/** The book anyone can read today. */
@Composable
private fun DailyBook(book: Book, until: Instant?) {
    val app = LocalApp.current
    val context = LocalContext.current
    Column(Modifier.padding(horizontal = 16.dp), Arrangement.spacedBy(14.dp)) {
        Row {
            Column(Modifier.weight(1f)) {
                Text("کتاب رایگان امروز", Modifier.semantics { heading() }, style = Type.section, color = colors.ink)
                Text("هر روز یک کتاب، باز برای همه", style = Type.small, color = colors.ink.copy(alpha = 0.8f))
                if (until != null) Countdown(until)
            }
            ReminderButton()
        }
        Column(Modifier.clip(RoundedCornerShape(10.dp)).clickable { app.router.open(Route.OfBook(book)) }.testTag("daily"), Arrangement.spacedBy(10.dp)) {
            TintedPanel(book, Modifier.fillMaxWidth()) {
                Box(Modifier.width(290.dp).arch(colors.page.copy(alpha = 0.35f)).padding(vertical = 20.dp), Alignment.Center) {
                    Cover(book, Modifier.width(190.dp).shadow(8.dp, RoundedCornerShape(8.dp)))
                }
            }
            Row(verticalAlignment = Alignment.Bottom) {
                Column(Modifier.weight(1f)) {
                    Text(book.title, style = Type.strong, color = colors.ink)
                    Text(book.author, style = Type.small, color = colors.quiet)
                    Text(book.tagline, style = Type.small, color = colors.ink)
                }
                IconAction(R.drawable.ic_share, "هم‌رسانی") { context.share("${book.title}\n${app.server.page(book)}") }
            }
        }
    }
}

@Composable
private fun Countdown(end: Instant) {
    fun left() = Duration.between(Instant.now(), end).seconds
    val seconds by produceState(left(), end) {
        while (value > 0) {
            delay(1000)
            value = left()
        }
    }
    if (seconds > 0) Labeled("رایگان، ${seconds.toDouble().clock} مانده", R.drawable.ic_schedule, Modifier.padding(top = 4.dp), Type.small.bold, colors.ink, gap = 5.dp, size = 18.dp)
}
