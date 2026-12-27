package app.ketabch.reading

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.onPlaced
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.layout.positionInParent
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.ketabch.R
import app.ketabch.app.ArchedCover
import app.ketabch.app.Centered
import app.ketabch.app.Day
import app.ketabch.app.IconAction
import app.ketabch.app.KetabchApp
import app.ketabch.app.Layer
import app.ketabch.app.Leaf
import app.ketabch.app.Loading
import app.ketabch.app.LocalApp
import app.ketabch.app.MainButton
import app.ketabch.app.Night
import app.ketabch.app.Palette
import app.ketabch.app.ReadingRequest
import app.ketabch.app.SecondButton
import app.ketabch.app.Symbol
import app.ketabch.app.Themed
import app.ketabch.app.Type
import app.ketabch.app.Work
import app.ketabch.app.behind
import app.ketabch.app.bold
import app.ketabch.app.colors
import app.ketabch.app.fa
import app.ketabch.app.partName
import app.ketabch.app.rememberWork
import app.ketabch.app.share
import app.ketabch.listening.PlayerPage
import app.ketabch.listening.PlayerPanel
import app.ketabch.screens.ShelfPicker
import app.ketabch.screens.Stars
import app.ketabch.server.BookContent
import app.ketabch.server.Highlight
import app.ketabch.server.Idea
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

enum class Paper(val title: String) {
    SYSTEM("خودکار"), LIGHT("روشن"), SEPIA("کاغذی"), DARK("تیره");

    fun palette(isNight: Boolean): Palette = when (this) {
        SYSTEM -> if (isNight) Night else Day
        LIGHT -> Day
        SEPIA -> Day.copy(page = Color(0xFFF7F0DE), card = Color(0xFFEFE5CD), ink = Color(0xFF3D2E1C), text = Color(0xFF3D2E1C), resting = Color(0xFFCDBF9F))
        DARK -> Night
    }
}

private const val USUAL_SIZE = 18
private val SIZES = 14..30
private val MARK = Color(0x666DDC89)

@Composable
fun Reader(request: ReadingRequest, close: () -> Unit) {
    val app = LocalApp.current
    var paper by remember { mutableStateOf(Paper.entries.firstOrNull { it.name == app.storage["paper"] } ?: Paper.SYSTEM) }
    Themed(paper.palette(isSystemInDarkTheme())) {
        Surface(Modifier.fillMaxSize()) {
            Column(Modifier.windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Horizontal))) {
                // Until the text is here, only the way out.
                var tools by remember { mutableStateOf<(@Composable RowScope.() -> Unit)?>(null) }
                TopAppBar(
                    title = {},
                    navigationIcon = { IconAction(R.drawable.ic_expand_more, "بستن", tag = "close-reader", size = 28.dp, onClick = close) },
                    actions = { tools?.invoke(this) },
                    colors = TopAppBarDefaults.topAppBarColors(colors.page),
                    windowInsets = WindowInsets.safeDrawing.only(WindowInsetsSides.Top),
                )
                Loading("content", load = { app.shelf.content(request.book.slug) }) { content ->
                    Pages(
                        content, request, close, { tools = it }, paper,
                        {
                            paper = it
                            app.storage["paper"] = it.name
                        },
                    )
                }
            }
        }
    }
}

/** Where the reader is, and how the page moves. */
private class Place(
    private val app: KetabchApp, val content: BookContent, val scroll: ScrollState, private val scope: CoroutineScope, first: Int,
) {
    /** The idea in front of the reader. */
    var order by mutableIntStateOf(first)
    var isFinished by mutableStateOf(false)

    /** Where each idea begins, and how tall it is. */
    val parts = mutableMapOf<Int, IntRange>()
    var screen = 0

    /** How much of the current idea is above the screen. */
    private var part = 0f

    /** The page is scrolling by itself. */
    private var isLed = false
    private val slug get() = content.book.slug
    val ideas get() = content.ideas
    val sounds = content.ideas.filter { it.hasAudio }
    val isHeard get() = app.player.book?.slug == slug

    /** Where listening stopped in this idea. */
    fun heard(order: Int): Double =
        content.progress?.takeIf { !it.finished && it.order == order }?.second?.toDouble() ?: 0.0

    /** Where the voice begins when it is asked for on this page. */
    val beginning: Pair<Int, Double>
        get() = ((sounds.firstOrNull { it.order >= order } ?: sounds.last()).order).let { it to heard(it) }

    fun report() {
        // While this book plays, the player says where the reader is.
        if (isFinished || (isHeard && app.player.isPlaying)) return
        app.shelf.report(slug, order, if (app.player.isOn(slug, order)) app.player.time else heard(order))
    }

    /** Called while a finger moves the page. */
    fun moved(offset: Int) {
        if (isLed || parts.isEmpty()) return
        val line = offset + screen * 0.4
        val above = parts.filterValues { it.first <= line }.keys.maxOrNull() ?: ideas.first().order
        parts[above]?.let { part = ((offset - it.first).toFloat() / maxOf(1, it.last - it.first)).coerceIn(0f, 1f) }
        if (above == order) return
        order = above
        report()
    }

    fun scrollTo(order: Int) {
        this.order = order
        part = 0f
        lead { scroll.animateScrollTo(parts[order]?.first ?: 0) }
    }

    fun go(order: Int) {
        scrollTo(order)
        // The voice of this book goes along to the new idea.
        if (isHeard && app.player.order != order) app.player.go(order, playing = app.player.isPlaying)
        report()
    }

    fun forward() {
        // The page can be at another idea than the voice.
        val now = if (isHeard && app.player.isPlaying) app.player.order else order
        val next = ideas.firstOrNull { it.order > now }
        if (next != null) go(next.order) else lead { scroll.animateScrollTo(scroll.maxValue) }
    }

    /** After the lines have moved, returns to the same part of the same idea. */
    suspend fun settle() {
        isLed = true
        try {
            // The page must be laid out before it can scroll that far.
            repeat(3) { withFrameNanos {} }
            val here = parts[order] ?: return
            if (order != ideas.first().order || part > 0) scroll.scrollTo(here.first + ((here.last - here.first) * part).toInt())
        } finally {
            isLed = false
        }
    }

    private fun lead(move: suspend () -> Unit) {
        scope.launch {
            isLed = true
            try { move() } finally { isLed = false }
        }
    }

    fun finish() {
        if (isHeard) app.player.pause()
        app.shelf.report(slug, ideas.last().order, 0.0, finished = true)
        isFinished = true
    }
}

@Composable
private fun Pages(
    content: BookContent, request: ReadingRequest, close: () -> Unit,
    show: ((@Composable RowScope.() -> Unit)?) -> Unit, paper: Paper, choose: (Paper) -> Unit,
) {
    val app = LocalApp.current
    val player = app.player
    val scroll = rememberScrollState()
    val scope = rememberCoroutineScope()
    val work = rememberWork()
    val place = remember(content.book.slug) { Place(app, content, scroll, scope, begin(app, content, request)) }
    var highlights by remember(content) { mutableStateOf(content.highlights) }
    var size by remember { mutableIntStateOf(app.storage["size"]?.toIntOrNull()?.takeIf { it in SIZES } ?: USUAL_SIZE) }
    var showsIdeas by remember { mutableStateOf(false) }
    var showsShelves by remember { mutableStateOf(false) }
    var showsPlayer by remember { mutableStateOf(false) }

    LaunchedEffect(place) {
        place.report()
        snapshotFlow { scroll.value }.collect { if (scroll.isScrollInProgress) place.moved(it) }
    }
    // Follow the voice, unless the reader has gone elsewhere.
    LaunchedEffect(place) {
        var before = player.order
        snapshotFlow { player.order }.collect { now ->
            if (place.isHeard && now != before && place.order == before) place.scrollTo(now)
            before = now
        }
    }
    DisposableEffect(Unit) { onDispose { app.session.changed() } }

    fun mark(text: String, idea: Idea) {
        if (!app.session.isSignedIn) {
            work.problem = "برای نگه داشتن هایلایت‌ها وارد حساب خود شوید."
            return
        }
        work.run {
            val made: Highlight = app.server.send("POST", "books/${content.book.slug}/highlights", "idea_id" to idea.id, "text" to text)
            if (highlights.none { it.id == made.id }) highlights = highlights + made
            app.shelf.update(content.book.slug, highlights)
        }
    }

    fun unmark(item: Highlight) = work.run {
        app.server.perform("DELETE", "highlights/${item.id}")
        highlights = highlights.filter { it.id != item.id }
        app.shelf.update(content.book.slug, highlights)
    }

    DisposableEffect(content, size, paper) {
        show {
            Tools(
                content, work, { showsIdeas = true }, { showsShelves = true }, paper, choose, size,
                {
                    size = it
                    app.storage["size"] = "$it"
                },
            )
        }
        onDispose { show(null) }
    }

    Box(Modifier.fillMaxSize()) {
        BoxWithConstraints(Modifier.fillMaxSize().behind(showsPlayer)) {
            // Beside the text only when a comfortable line still fits.
            val hasSidebar = maxWidth >= 840.dp
            LaunchedEffect(size, maxWidth) { place.settle() }
            Row {
                if (hasSidebar) {
                    IdeaList(content.ideas, place.order, Modifier.width(290.dp).fillMaxHeight().background(colors.card)) { place.go(it) }
                }
                Column(Modifier.weight(1f).fillMaxHeight()) {
                    Column(
                        Modifier.weight(1f).fillMaxWidth().onSizeChanged { place.screen = it.height }.verticalScroll(scroll).testTag("reader"),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Centered(720.dp) { Heading(content) }
                        for (idea in content.ideas) {
                            Centered(
                                720.dp,
                                Modifier.onPlaced {
                                    val top = it.positionInParent().y.toInt()
                                    place.parts[idea.order] = top..top + it.size.height
                                },
                            ) {
                                Section(idea, size, highlights.filter { it.ideaId == idea.id }, { mark(it, idea) }, ::unmark)
                            }
                        }
                        Ending(content, place, close)
                    }
                    if (place.sounds.isNotEmpty() && app.session.isSignedIn) {
                        Centered(560.dp) { PlayerPanel(content, place.beginning, place::forward) { showsPlayer = true } }
                    }
                    Spacer(Modifier.windowInsetsPadding(WindowInsets.navigationBars.only(WindowInsetsSides.Bottom)))
                }
            }
        }
        Layer(if (showsPlayer) true else null) {
            BackHandler { showsPlayer = false }
            PlayerPage(isInReader = true) { showsPlayer = false }
        }
    }
    if (showsIdeas) {
        ModalBottomSheet({ showsIdeas = false }, containerColor = colors.page) {
            IdeaList(content.ideas, place.order) {
                place.go(it)
                showsIdeas = false
            }
        }
    }
    if (showsShelves) ShelfPicker(content.book) { showsShelves = false }
}

/** Chooses the idea to open, and starts the voice when it was asked for. */
private fun begin(app: KetabchApp, content: BookContent, request: ReadingRequest): Int {
    val slug = content.book.slug
    val player = app.player
    val orders = content.ideas.map { it.order }
    val progress = content.progress?.takeIf { !it.finished }
    val wanted = request.order ?: player.order.takeIf { player.isPlaying && player.book?.slug == slug } ?: progress?.order
    var first = wanted?.takeIf { it in orders } ?: orders.first()
    if (request.listen) {
        // The introduction may have no recording.
        val sounds = content.ideas.filter { it.hasAudio }.map { it.order }
        first = sounds.firstOrNull { it >= first } ?: sounds.firstOrNull() ?: first
        if (player.isOn(slug, first)) player.resume() else player.play(content, first, if (progress?.order == first) progress.second.toDouble() else 0.0)
    }
    return first
}

@Composable
private fun Heading(content: BookContent) {
    Column(Modifier.padding(horizontal = 22.dp, vertical = 8.dp), Arrangement.spacedBy(20.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(16.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), Arrangement.spacedBy(4.dp)) {
                Text(content.book.author, style = Type.small)
                Text(content.book.title, Modifier.semantics { heading() }, style = Type.section, color = colors.ink)
                Text("${content.book.minutes.fa} دقیقه • ${content.book.ideas.fa} ایده", style = Type.small, color = colors.text.copy(alpha = 0.75f))
            }
            ArchedCover(content.book, Modifier.width(104.dp))
        }
        HorizontalDivider()
    }
}

@Composable
private fun Section(idea: Idea, size: Int, highlights: List<Highlight>, add: (String) -> Unit, remove: (Highlight) -> Unit) {
    val text = remember(idea.html) { BookText.of(idea.html) }
    Column(Modifier.fillMaxWidth().padding(start = 22.dp, end = 22.dp, top = 32.dp, bottom = 12.dp), Arrangement.spacedBy(12.dp)) {
        Text(partName(idea.order), style = Type.small, color = colors.text.copy(alpha = 0.65f))
        Text(idea.title, Modifier.semantics { heading() }, style = Type.title.copy(fontSize = (size * 1.4f).sp), color = colors.ink)
        TextPage(text, size, colors.text, MARK, highlights, add, remove, Modifier.testTag("idea-text"))
    }
}

@Composable
private fun Ending(content: BookContent, place: Place, close: () -> Unit) {
    val app = LocalApp.current
    Centered(384.dp) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 22.dp, vertical = 44.dp), Arrangement.spacedBy(16.dp), Alignment.CenterHorizontally) {
            if (place.isFinished) {
                Symbol(R.drawable.ic_verified_fill, size = 60.dp, tint = Leaf)
                Text("این کتاب را تمام کردید", style = Type.section, color = colors.ink)
                if (app.session.isSignedIn) {
                    Text("چه امتیازی می‌دهید؟")
                    Stars(content.book.slug, null)
                }
                MainButton("بستن کتاب", onClick = close)
                SecondButton("خواندن از اول") {
                    place.isFinished = false
                    place.go(content.ideas.first().order)
                }
            } else {
                MainButton("کتاب را تمام کردم", tag = "finish") { place.finish() }
            }
        }
    }
}

@Composable
private fun Tools(
    content: BookContent, work: Work, showIdeas: () -> Unit, showShelves: () -> Unit,
    paper: Paper, choose: (Paper) -> Unit, size: Int, resize: (Int) -> Unit,
) {
    val app = LocalApp.current
    val context = LocalContext.current
    val book = content.book
    var rates by remember { mutableStateOf(false) }
    var sets by remember { mutableStateOf(false) }
    var more by remember { mutableStateOf(false) }
    if (app.session.isSignedIn) {
        Box {
            IconAction(R.drawable.ic_star, "امتیاز دادن") { rates = true }
            DropdownMenu(rates, { rates = false }, containerColor = colors.page) {
                Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("چه امتیازی می‌دهید؟", style = Type.strong)
                    Stars(book.slug, null)
                }
            }
        }
    }
    IconAction(R.drawable.ic_format_list_bulleted, "فهرست ایده‌ها", tag = "ideas", onClick = showIdeas)
    Box {
        IconAction(R.drawable.ic_format_size, "اندازه و رنگ متن", tag = "text-settings") { sets = true }
        DropdownMenu(sets, { sets = false }, containerColor = colors.page) { Settings(paper, choose, size, resize) }
    }
    Box {
        IconAction(R.drawable.ic_more_vert, "بیشتر", tag = "more") { more = true }
        DropdownMenu(more, { more = false }, containerColor = colors.page) {
            @Composable
            fun item(text: String, icon: Int, action: () -> Unit) = DropdownMenuItem(
                { Text(text, style = Type.body) },
                {
                    more = false
                    action()
                },
                leadingIcon = { Symbol(icon) },
            )
            if (app.session.isSignedIn) {
                val isSaved = book.slug in app.session.saved
                item(if (isSaved) "برداشتن از کتابخانه" else "ذخیره در کتابخانه", if (isSaved) R.drawable.ic_bookmark_fill else R.drawable.ic_bookmark) {
                    work.run { app.session.save(book, !isSaved) }
                }
                item("گذاشتن در قفسه", R.drawable.ic_shelves, showShelves)
                if (book.slug !in app.shelf.copies && book.slug !in app.shelf.downloads) {
                    item("دانلود برای مطالعهٔ آفلاین", R.drawable.ic_download) { work.run { app.shelf.download(book.slug) } }
                }
            }
            item("هم‌رسانی", R.drawable.ic_share) { context.share("${book.title}\n${app.server.page(book)}") }
        }
    }
}

@Composable
private fun Settings(paper: Paper, choose: (Paper) -> Unit, size: Int, resize: (Int) -> Unit) {
    Column(Modifier.width(310.dp).padding(horizontal = 16.dp, vertical = 8.dp), Arrangement.spacedBy(12.dp), Alignment.CenterHorizontally) {
        Row(horizontalArrangement = Arrangement.spacedBy(24.dp), verticalAlignment = Alignment.CenterVertically) {
            IconAction(R.drawable.ic_text_decrease, "کوچک‌تر", enabled = size > SIZES.first) { resize(size - 1) }
            Text(size.fa, style = Type.strong)
            IconAction(R.drawable.ic_text_increase, "بزرگ‌تر", enabled = size < SIZES.last) { resize(size + 1) }
        }
        SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
            Paper.entries.forEachIndexed { index, item ->
                SegmentedButton(paper == item, { choose(item) }, SegmentedButtonDefaults.itemShape(index, Paper.entries.size), icon = {}) {
                    Text(item.title, style = Type.tiny, maxLines = 1)
                }
            }
        }
        TextButton(
            {
                resize(USUAL_SIZE)
                choose(Paper.SYSTEM)
            },
            enabled = size != USUAL_SIZE || paper != Paper.SYSTEM,
        ) { Text("برگشت به حالت اول") }
    }
}

@Composable
fun IdeaList(ideas: List<Idea>, current: Int, modifier: Modifier = Modifier, choose: (Int) -> Unit) {
    val state = rememberLazyListState(maxOf(0, ideas.indexOfFirst { it.order == current } - 2))
    LazyColumn(modifier, state) {
        items(ideas, { it.id }) { idea ->
            val isHere = idea.order == current
            Row(
                Modifier.fillMaxWidth().background(if (isHere) colors.accent.copy(alpha = 0.14f) else Color.Transparent)
                    .clickable { choose(idea.order) }.semantics { selected = isHere }.padding(horizontal = 20.dp, vertical = 12.dp),
                Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text(partName(idea.order), style = Type.tiny, color = colors.quiet)
                    Text(idea.title, style = if (isHere) Type.body.bold else Type.body)
                }
                if (idea.hasAudio) Symbol(R.drawable.ic_headphones, size = 18.dp, tint = colors.quiet)
            }
        }
        item { Spacer(Modifier.height(24.dp)) }
    }
}
