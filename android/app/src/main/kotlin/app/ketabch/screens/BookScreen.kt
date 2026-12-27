package app.ketabch.screens

import android.media.AudioAttributes
import android.media.MediaPlayer
import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import app.ketabch.R
import app.ketabch.app.BookList
import app.ketabch.app.Centered
import app.ketabch.app.Chip
import app.ketabch.app.Cover
import app.ketabch.app.IconAction
import app.ketabch.app.KetabchApp
import app.ketabch.app.Labeled
import app.ketabch.app.Leaf
import app.ketabch.app.Loading
import app.ketabch.app.LocalApp
import app.ketabch.app.MainButton
import app.ketabch.app.Route
import app.ketabch.app.Screen
import app.ketabch.app.SecondButton
import app.ketabch.app.Sheet
import app.ketabch.app.Symbol
import app.ketabch.app.Type
import app.ketabch.app.arch
import app.ketabch.app.colors
import app.ketabch.app.fa
import app.ketabch.app.icon
import app.ketabch.app.medium
import app.ketabch.app.partName
import app.ketabch.app.rememberWork
import app.ketabch.app.share
import app.ketabch.app.tint
import app.ketabch.reading.RichText
import app.ketabch.server.Book
import app.ketabch.server.BookDetails
import app.ketabch.server.Score
import app.ketabch.server.ServerError
import app.ketabch.server.Writer
import java.io.IOException

@Composable
fun BookPageScreen(book: Book) {
    val app = LocalApp.current
    val panel = tint(book)
    var canRead by remember { mutableStateOf(false) }
    var showsShelves by remember { mutableStateOf(false) }
    Screen("", panel, actions = {
        if (app.session.isSignedIn) {
            if (canRead) DownloadButton(book)
            IconAction(R.drawable.ic_shelves, "گذاشتن در قفسه", tag = "shelves") { showsShelves = true }
        }
    }) {
        Loading("book", app.session.changes, load = { app.server.get<BookDetails>("books/${book.slug}") }) { details ->
            LaunchedEffect(details.canRead) { canRead = details.canRead }
            Details(app, book, details, panel)
        }
    }
    if (showsShelves) ShelfPicker(book) { showsShelves = false }
}

@Composable
private fun Details(app: KetabchApp, book: Book, details: BookDetails, panel: Color) {
    var showsOutline by rememberSaveable { mutableStateOf(false) }
    LazyColumn(Modifier.fillMaxSize().testTag("book-page")) {
        item {
            Box(Modifier.fillMaxWidth().background(panel), Alignment.BottomCenter) {
                Box(Modifier.width(330.dp).arch(colors.page.copy(alpha = 0.35f)).padding(top = 8.dp, bottom = 24.dp), Alignment.Center) {
                    Cover(book, Modifier.width(220.dp).shadow(10.dp, RoundedCornerShape(8.dp)))
                }
            }
        }
        // Stays under the top bar while the text scrolls.
        stickyHeader { ActionBar(app, book, details, panel) }
        item {
            Centered(760.dp) {
                Column(Modifier.padding(horizontal = 20.dp, vertical = 12.dp), Arrangement.spacedBy(26.dp)) {
                    Heading(app, book, details)
                    Access(app, details)
                }
            }
        }
        item { Centered(760.dp) { Chips(app, details) } }
        item {
            Centered(760.dp) {
                Column(Modifier.padding(horizontal = 20.dp, vertical = 20.dp), Arrangement.spacedBy(26.dp)) {
                    Row(horizontalArrangement = Arrangement.spacedBy(20.dp)) {
                        Tab("دربارهٔ کتاب", !showsOutline) { showsOutline = false }
                        Tab("فهرست", showsOutline) { showsOutline = true }
                    }
                    if (showsOutline) Outline(app, book, details) else About(app, book, details)
                }
            }
        }
        item { BookRow("شاید این‌ها را هم بپسندید", details.similar) }
        item { Centered(800.dp) { Feedback(app) } }
    }
}

@Composable
private fun ActionBar(app: KetabchApp, book: Book, details: BookDetails, panel: Color) {
    val context = LocalContext.current
    val page = colors.page
    Centered(800.dp, Modifier.drawBehind {
        drawRect(page)
        drawRect(panel, size = size.copy(height = size.height / 2))
    }) {
        Row(Modifier.padding(horizontal = 20.dp, vertical = 6.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
            val round = Modifier.shadow(3.dp, CircleShape).background(page, CircleShape).size(48.dp)
            Box(round, Alignment.Center) { SaveButton(book) }
            Box(round, Alignment.Center) {
                IconAction(R.drawable.ic_share, "هم‌رسانی", size = 22.dp) { context.share("${book.title}\n${details.link ?: app.server.page(book)}") }
            }
            Spacer(Modifier.weight(1f))
            if (details.outline.isNotEmpty()) Action(app, book, details)
        }
    }
}

@Composable
private fun Action(app: KetabchApp, book: Book, details: BookDetails) {
    val isSignedIn = app.session.isSignedIn
    // Navy is lost on a dark page, so the pill turns light at night.
    val color = colors.ink
    val ink = colors.page
    Row(Modifier.shadow(4.dp, CircleShape).clip(CircleShape).background(color).height(50.dp), verticalAlignment = Alignment.CenterVertically) {
        @Composable
        fun part(text: String, tag: String, icon: Int? = null, action: () -> Unit) = Row(
            Modifier.clickable(role = Role.Button, onClick = action).testTag(tag).height(50.dp).padding(horizontal = 24.dp),
            Arrangement.spacedBy(8.dp), Alignment.CenterVertically,
        ) {
            if (icon != null) Symbol(icon, size = 20.dp, tint = ink)
            Text(text, style = Type.strong, color = ink)
        }
        when {
            details.canRead -> {
                val progress = details.progress?.takeIf { !it.finished && it.order > 0 }
                part(if (progress == null) "بخوان" else "ادامه از ${partName(progress.order)}", "read") { app.router.read(book) }
                if (book.hasAudio && isSignedIn) {
                    Box(Modifier.width(1.dp).height(50.dp).background(ink.copy(alpha = 0.4f)))
                    Box(Modifier.clickable { app.router.read(book, listen = true) }.height(50.dp).padding(horizontal = 18.dp), Alignment.Center) {
                        Symbol(R.drawable.ic_headphones, "گوش بده", tint = ink)
                    }
                }
            }
            !isSignedIn -> part("ورود برای خواندن", "sign-up-to-read") { app.router.sheet = Sheet.SIGN_UP }
            app.session.user?.needsVerification == false -> part("باز کردن", "unlock", R.drawable.ic_lock) { app.router.sheet = Sheet.JOURNEY }
        }
    }
}

@Composable
private fun Heading(app: KetabchApp, book: Book, details: BookDetails) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text("${book.minutes.fa} دقیقه • ${book.ideas.fa} ایده", style = Type.small)
        Text(book.title, Modifier.semantics { heading() }, style = Type.large, color = colors.ink)
        if (book.tagline.isNotEmpty()) Text(book.tagline, style = Type.lead)
        Text(details.originalTitle, style = Type.small, color = colors.quiet)
        val writer = details.writer
        Text(
            book.author,
            Modifier.then(if (writer == null) Modifier else Modifier.clickable { app.router.open(Route.Books(BookList.of(writer))) }).padding(vertical = 6.dp),
            style = Type.strong, color = colors.ink,
        )
    }
}

/** Why the book cannot be opened yet, when it cannot. */
@Composable
private fun Access(app: KetabchApp, details: BookDetails) {
    val user = app.session.user
    when {
        details.outline.isEmpty() -> Labeled("متن این خلاصه هنوز آماده نیست.", R.drawable.ic_hourglass_empty, color = colors.quiet)
        details.canRead || user == null -> Unit
        user.needsVerification -> VerifyCard(user)
        else -> Labeled("این کتاب برای مشترک‌هاست.", R.drawable.ic_lock, color = colors.quiet)
    }
    if (!details.canRead) details.sampleAudio?.let { SampleButton(it) }
}

@Composable
private fun Chips(app: KetabchApp, details: BookDetails) {
    Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 20.dp), Arrangement.spacedBy(8.dp)) {
        val rating = details.rating
        if (rating != null && details.ratings > 0) {
            Labeled(
                "${rating.fa} (${details.ratings.fa})", R.drawable.ic_star_fill,
                Modifier.clip(CircleShape).background(colors.card).heightIn(min = 44.dp).padding(horizontal = 14.dp)
                    .clearAndSetSemantics { contentDescription = "امتیاز ${rating.fa} از ${details.ratings.fa} نفر" },
                Type.small.medium, colors.ink, colors.accent, 6.dp, 20.dp,
            )
        }
        for (item in details.categories) Chip(item.name, icon = item.icon) { app.router.open(Route.Books(BookList.of(item))) }
        for (item in details.topics) Chip(item.name) { app.router.open(Route.Books(BookList.of(item))) }
    }
}

@Composable
private fun Tab(title: String, isOn: Boolean, choose: () -> Unit) {
    val line = if (isOn) Leaf else Color.Transparent
    Text(
        title,
        Modifier.clickable(role = Role.Tab, onClick = choose).semantics { selected = isOn }
            .drawBehind { drawRect(line, topLeft = Offset(0f, size.height - 3.dp.toPx())) }
            .padding(horizontal = 4.dp, vertical = 10.dp),
        style = Type.strong, color = if (isOn) colors.ink else colors.quiet,
    )
}

@Composable
private fun Part(title: String, content: @Composable () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text(title, Modifier.semantics { heading() }, style = Type.section, color = colors.ink)
        content()
    }
}

@Composable
private fun About(app: KetabchApp, book: Book, details: BookDetails) {
    val links = LocalUriHandler.current
    val sample = details.sampleText
    if (!details.canRead && sample != null) {
        Part("نمونه") { RichText(sample, Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(colors.card).padding(16.dp)) }
    }
    if (details.description.isNotEmpty()) Part("موضوع کتاب چیست؟") { RichText(details.description) }
    if (details.forWhom.isNotEmpty()) {
        Part("برای چه کسی است؟") { for (item in details.forWhom) Labeled(item, R.drawable.ic_check, tint = colors.ink) }
    }
    details.quote?.let {
        Text("«$it»", Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(colors.sky).padding(20.dp), style = Type.lead, color = colors.ink)
    }
    if (app.session.isSignedIn && details.canRead) Part("امتیاز شما") { Stars(book.slug, details.myRating) }
    details.writer?.takeIf { it.bio.isNotEmpty() }?.let { writer -> Part("با نویسنده آشنا شوید") { Bio(writer) } }
    details.buyLink?.let { address ->
        Labeled("خرید نسخهٔ کامل کتاب", R.drawable.ic_shopping_cart, Modifier.clickable { links.openUri(address) }.padding(vertical = 10.dp), color = colors.accent)
    }
}

@Composable
private fun Bio(writer: Writer) {
    val isLong = writer.bio.length > 220
    var isWhole by rememberSaveable { mutableStateOf(!isLong) }
    Text(writer.name, style = Type.strong, color = colors.ink)
    RichText(writer.bio, Modifier.animateContentSize().then(if (isWhole) Modifier else Modifier.height(84.dp).clipToBounds()))
    if (isLong) TextButton({ isWhole = !isWhole }) { Text(if (isWhole) "کمتر" else "بیشتر بخوانید") }
}

@Composable
private fun Outline(app: KetabchApp, book: Book, details: BookDetails) {
    if (details.outline.isEmpty()) Text("فهرست این خلاصه هنوز آماده نیست.", color = colors.quiet)
    Column {
        details.outline.forEachIndexed { index, item ->
            if (index > 0) HorizontalDivider()
            Row(
                Modifier.fillMaxWidth().clickable(details.canRead) { app.router.read(book, item.order) }.padding(vertical = 14.dp),
                Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
            ) {
                Text(if (item.order == 0) "•" else item.order.fa, Modifier.width(24.dp), style = Type.strong, color = colors.accent)
                Text(item.title, Modifier.weight(1f))
                if (!details.canRead) Symbol(R.drawable.ic_lock, size = 18.dp, tint = colors.quiet)
            }
        }
    }
}

@Composable
private fun Feedback(app: KetabchApp) {
    val links = LocalUriHandler.current
    Row(
        Modifier.padding(horizontal = 20.dp, vertical = 32.dp).fillMaxWidth().clip(RoundedCornerShape(8.dp)).background(colors.sand)
            .clickable { links.openUri("${app.server.site}/contact") }.padding(20.dp),
        Arrangement.spacedBy(16.dp), Alignment.CenterVertically,
    ) {
        Symbol(R.drawable.ic_rate_review, size = 28.dp, tint = colors.accent)
        Column {
            Text("چند دقیقه برای کمک به ما وقت دارید؟", style = Type.small, color = colors.ink)
            Text("نظرتان را بگویید", style = Type.strong, color = colors.accent)
        }
    }
}

@Composable
private fun DownloadButton(book: Book) {
    val app = LocalApp.current
    val work = rememberWork()
    val done = app.shelf.downloads[book.slug]
    when {
        done != null -> IconButton({ app.shelf.remove(book.slug) }) {
            CircularProgressIndicator({ maxOf(0.05f, done) }, Modifier.size(26.dp), colors.accent, 2.5.dp, colors.resting)
            Symbol(R.drawable.ic_stop_fill, "لغو دانلود", size = 14.dp, tint = colors.ink)
        }
        book.slug in app.shelf.copies -> IconAction(R.drawable.ic_download_done, "حذف از دستگاه", tag = "downloaded", tint = colors.accent) { app.shelf.remove(book.slug) }
        else -> IconAction(R.drawable.ic_download, "دانلود برای مطالعهٔ آفلاین", tag = "download") { work.run { app.shelf.download(book.slug) } }
    }
}

@Composable
fun Stars(slug: String, given: Int?) {
    val app = LocalApp.current
    val work = rememberWork()
    var score by remember(slug, given) { mutableStateOf(given) }
    Row {
        for (value in 1..5) {
            val isOn = value <= (score ?: 0)
            IconAction(
                if (isOn) R.drawable.ic_star_fill else R.drawable.ic_star, "${value.fa} ستاره",
                tint = if (isOn) Color(0xFFF2A900) else colors.quiet, size = 28.dp,
            ) {
                val old = score
                score = value
                work.run {
                    try {
                        app.server.send<Score>("PUT", "books/$slug/rating", "score" to value)
                    } catch (error: ServerError) {
                        score = old
                        throw error
                    }
                }
            }
        }
    }
}

@Composable
fun TrialButton(days: Int) {
    val app = LocalApp.current
    val work = rememberWork()
    MainButton("شروع ${days.fa} روز رایگان", isBusy = work.isBusy, tag = "trial") { work.run { app.session.update(app.server.send("POST", "me/trial")) } }
}

/** A short public recording for people who cannot open the book yet. */
@Composable
private fun SampleButton(address: String) {
    val main = LocalApp.current.player
    var isPlaying by remember { mutableStateOf(false) }
    val sound = remember(address) {
        MediaPlayer().apply {
            setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            setOnCompletionListener { isPlaying = false }
            setOnErrorListener { _, _, _ -> isPlaying = false; true }
        }
    }
    DisposableEffect(sound) { onDispose { sound.release() } }
    fun stop() {
        isPlaying = false
        sound.reset()
    }
    LaunchedEffect(main.isPlaying) { if (main.isPlaying && isPlaying) stop() }
    SecondButton(if (isPlaying) "توقف نمونه" else "شنیدن نمونه", icon = if (isPlaying) R.drawable.ic_pause_fill else R.drawable.ic_play_arrow_fill) {
        if (isPlaying) {
            stop()
        } else {
            main.pause()
            isPlaying = true
            try {
                sound.reset()
                sound.setDataSource(address)
                sound.setOnPreparedListener { if (isPlaying) it.start() }
                sound.prepareAsync()
            } catch (_: IOException) {
                isPlaying = false
            }
        }
    }
}
