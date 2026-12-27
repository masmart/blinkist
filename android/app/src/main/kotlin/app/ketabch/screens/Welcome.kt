package app.ketabch.screens

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.VectorConverter
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.ketabch.R
import app.ketabch.app.Area
import app.ketabch.app.Cover
import app.ketabch.app.Goal
import app.ketabch.app.Labeled
import app.ketabch.app.Layer
import app.ketabch.app.Leaf
import app.ketabch.app.LocalApp
import app.ketabch.app.MainButton
import app.ketabch.app.Navy
import app.ketabch.app.Problem
import app.ketabch.app.SecondButton
import app.ketabch.app.Symbol
import app.ketabch.app.TintedPanel
import app.ketabch.app.Type
import app.ketabch.app.Waiting
import app.ketabch.app.behind
import app.ketabch.app.bold
import app.ketabch.app.colors
import app.ketabch.app.fa
import app.ketabch.app.icon
import app.ketabch.app.medium
import app.ketabch.app.toggled
import app.ketabch.server.Book
import app.ketabch.server.BookPage
import app.ketabch.server.Category
import app.ketabch.server.Home
import app.ketabch.server.Server
import app.ketabch.server.ServerError
import kotlin.math.abs
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private enum class Stage { START, MOMENTS, GOALS, PROMISE, AREAS, CATEGORIES, BOOKS, JOURNEY }

/** The first launch: what the app is, a few questions, and an offer to sign up. */
@Composable
fun Welcome(finish: () -> Unit) {
    val app = LocalApp.current
    val scope = rememberCoroutineScope()
    var stage by remember { mutableStateOf(Stage.START) }
    /** True for a new account and false for an old one, while the form is open. */
    var form by remember { mutableStateOf<Boolean?>(null) }
    var home by remember { mutableStateOf<Home?>(null) }
    var problem by remember { mutableStateOf<ServerError?>(null) }
    suspend fun load() {
        try {
            home = app.server.get("home")
            problem = null
        } catch (error: ServerError) {
            problem = error
        }
    }
    LaunchedEffect(Unit) { load() }
    BackHandler(stage != Stage.START) { stage = Stage.entries[stage.ordinal - 1] }
    val next = { stage = Stage.entries[stage.ordinal + 1] }
    val signIn = { form = false }
    AnimatedContent(
        stage, Modifier.fillMaxSize().behind(form != null), { fadeIn(tween(250)) togetherWith fadeOut(tween(150)) }, label = "stage",
    ) { shown ->
        val popular = home?.popular.orEmpty()
        when (shown) {
            Stage.START -> Start(popular, next, signIn)
            Stage.MOMENTS -> Moments(next, signIn)
            Stage.GOALS -> Goals(next)
            Stage.PROMISE -> Promise(next)
            Stage.AREAS -> Areas(next)
            Stage.CATEGORIES -> {
                val all = home?.categories
                val error = problem
                when {
                    all != null -> Categories(all, next)
                    error != null -> Column(Modifier.safeDrawingPadding(), horizontalAlignment = Alignment.CenterHorizontally) {
                        Box(Modifier.weight(1f)) { Problem(error) { scope.launch { load() } } }
                        TextButton({ stage = Stage.JOURNEY }) { Text("رد شدن از این بخش") }
                    }
                    else -> Waiting()
                }
            }
            Stage.BOOKS -> Books(popular, home?.categories.orEmpty(), next)
            Stage.JOURNEY -> Journey(home?.trialDays ?: 0, { form = true }, finish)
        }
    }
    Layer(form) { isNew ->
        val close = {
            form = null
            if (app.session.isSignedIn) finish()
        }
        BackHandler(onBack = close)
        SignInPage(isNew, close)
    }
}

// Before the questions ---------------------------------------------------------

@Composable
private fun Start(books: List<Book>, next: () -> Unit, signIn: () -> Unit) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        CoverWall(books, Modifier.weight(1f))
        Column(
            Modifier.windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Bottom + WindowInsetsSides.Horizontal)).widthIn(max = 560.dp).fillMaxWidth().padding(24.dp),
            Arrangement.spacedBy(10.dp),
        ) {
            Box(Modifier.size(42.dp).background(Leaf, CircleShape), Alignment.Center) { Symbol(R.drawable.ic_menu_book_fill, size = 22.dp, tint = Navy) }
            Text(marked("ایده‌های بزرگ را در ", "۱۵ دقیقه", " یاد بگیرید"), style = Type.large, color = colors.ink)
            Text("چکیدهٔ کتاب‌های غیرداستانی، به فارسی و به انتخاب شما.", color = colors.quiet)
            Spacer(Modifier.height(4.dp))
            MainButton("شروع", tag = "start", onClick = next)
            SecondButton("ورود", tag = "welcome-sign-in", onClick = signIn)
        }
    }
}

@Composable
private fun marked(before: String, strong: String, after: String = "") = buildAnnotatedString {
    append(before)
    withStyle(SpanStyle(color = colors.accent)) { append(strong) }
    append(after)
}

/** Covers in columns of uneven height that run off the edges of the screen. */
@Composable
private fun CoverWall(books: List<Book>, modifier: Modifier) {
    val page = colors.page
    BoxWithConstraints(
        modifier.fillMaxWidth().clipToBounds().clearAndSetSemantics {}.drawWithContent {
            drawContent()
            drawRect(Brush.verticalGradient(0.7f to page.copy(alpha = 0f), 1f to page))
        },
    ) {
        val count = if (maxWidth > 600.dp) 7 else 4
        val gap = 14.dp
        val side = (maxWidth + gap) / count - gap
        for (column in 0 until count) {
            val lift = side * listOf(0.25f, 0.75f, 0.1f, 0.5f)[column % 4]
            for (row in 0 until 6) {
                val place = Modifier.offset((side + gap) * column, (side + gap) * row - lift).size(side)
                if (books.isEmpty()) Box(place.background(colors.card, RoundedCornerShape(8.dp))) else Cover(books[(row * count + column) % books.size], place)
            }
        }
    }
}

/** Times of the day that suit a short book, with our own drawings. */
private enum class Moment(val title: String, val picture: Int) {
    RUNNING("وقت دویدن", R.drawable.moment_running),
    RESTING("وقت استراحت", R.drawable.moment_resting),
    DRIVING("وقت رانندگی", R.drawable.moment_driving),
    WAITING("وقت انتظار", R.drawable.moment_waiting),
}

@Composable
private fun Moments(next: () -> Unit, signIn: () -> Unit) {
    val pager = rememberPagerState { Moment.entries.size }
    LaunchedEffect(pager.settledPage) {
        delay(4000)
        pager.animateScrollToPage((pager.settledPage + 1) % Moment.entries.size)
    }
    Column(Modifier.safeDrawingPadding(), horizontalAlignment = Alignment.CenterHorizontally) {
        HorizontalPager(pager, Modifier.weight(1f)) { index ->
            val moment = Moment.entries[index]
            Box(Modifier.fillMaxSize(), Alignment.TopCenter) {
                Column(Modifier.widthIn(max = 560.dp).padding(horizontal = 24.dp), Arrangement.spacedBy(10.dp)) {
                    Image(painterResource(moment.picture), null, Modifier.weight(1f).fillMaxWidth())
                    Text(marked("برای رشد خودتان وقت بگذارید، ", moment.title), style = Type.large, color = colors.ink)
                    Text("هر وقت و هر جا، چیزی تازه یاد بگیرید.", color = colors.quiet)
                }
            }
        }
        Row(Modifier.padding(vertical = 20.dp), Arrangement.spacedBy(8.dp)) {
            for (index in Moment.entries.indices) {
                val isHere = index == pager.currentPage
                Box(Modifier.size(if (isHere) 26.dp else 8.dp, 8.dp).background(if (isHere) colors.ink else colors.resting, CircleShape))
            }
        }
        Column(Modifier.widthIn(max = 560.dp).padding(start = 24.dp, end = 24.dp, bottom = 24.dp), Arrangement.spacedBy(10.dp)) {
            MainButton("علاقه‌هایتان را بگویید", tag = "tell", onClick = next)
            SecondButton("ورود", onClick = signIn)
        }
    }
}

// Questions --------------------------------------------------------------------

/** One of the four questions: progress on top, one button at the foot. */
@Composable
private fun Question(
    step: Int, title: String, hint: String? = null, button: String = "بعدی", isReady: Boolean = true, skip: (() -> Unit)? = null, next: (() -> Unit)? = null,
    content: @Composable ColumnScope.() -> Unit,
) {
    Box(Modifier.fillMaxSize().safeDrawingPadding(), Alignment.TopCenter) {
        Column(Modifier.widthIn(max = 560.dp).fillMaxHeight().padding(horizontal = 24.dp)) {
            LinearProgressIndicator(
                { step / 4f }, Modifier.fillMaxWidth().padding(vertical = 12.dp).clearAndSetSemantics {}, Leaf, colors.card, gapSize = 0.dp, drawStopIndicator = {},
            )
            Row(Modifier.heightIn(min = 40.dp), verticalAlignment = Alignment.CenterVertically) {
                Text("مرحلهٔ ${step.fa} از ۴", Modifier.weight(1f), style = Type.small, color = colors.quiet)
                if (skip != null) TextButton(skip, Modifier.testTag("skip")) { Text("رد شدن", color = colors.ink) }
            }
            Text(title, Modifier.semantics { heading() }, style = Type.title, color = colors.ink)
            if (hint != null) Text(hint, Modifier.padding(top = 4.dp), color = colors.quiet)
            Spacer(Modifier.height(16.dp))
            Column(Modifier.weight(1f), content = content)
            if (next != null) MainButton(button, Modifier.padding(vertical = 16.dp), isReady, tag = "continue", onClick = next)
        }
    }
}

@Composable
private fun Choice(title: String, isOn: Boolean, icon: Int? = null, toggle: () -> Unit) {
    val shape = RoundedCornerShape(5.dp)
    Row(
        Modifier.fillMaxWidth().clip(shape).background(colors.card).border(2.dp, if (isOn) colors.accent else Color.Transparent, shape)
            .clickable(onClick = toggle).semantics { selected = isOn }.heightIn(min = 54.dp).padding(horizontal = 16.dp),
        Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
    ) {
        if (icon != null) Symbol(icon, tint = colors.ink)
        Text(title, style = Type.strong, color = colors.ink)
    }
}

@Composable
private fun Goals(next: () -> Unit) {
    val tastes = LocalApp.current.tastes
    Question(
        1, "به کتابچ خوش آمدید! این روزها هدفتان چیست؟", "بعداً می‌توانید پاسخ‌ها را عوض کنید.", isReady = tastes.goals.isNotEmpty(),
        next = {
            tastes.suggestAreas()
            next()
        },
    ) {
        LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            items(Goal.entries) { Choice(it.title, it in tastes.goals) { tastes.toggle(it) } }
        }
    }
}

@Composable
private fun Promise(next: () -> Unit) {
    Column(
        Modifier.fillMaxSize().safeDrawingPadding().padding(24.dp), Arrangement.spacedBy(24.dp), Alignment.CenterHorizontally,
    ) {
        Column(Modifier.weight(1f).widthIn(max = 560.dp), Arrangement.spacedBy(24.dp, Alignment.CenterVertically), Alignment.CenterHorizontally) {
            Text("قدم‌های کوچک جمع می‌شوند", style = Type.title, color = colors.accent, textAlign = TextAlign.Center)
            Column(
                Modifier.fillMaxWidth().background(colors.sky, RoundedCornerShape(22.dp)).padding(32.dp),
                Arrangement.spacedBy(10.dp), Alignment.CenterHorizontally,
            ) {
                Text("۱۵ دقیقه در روز", style = Type.lead.bold, color = colors.ink)
                Symbol(R.drawable.ic_arrow_downward, tint = colors.ink)
                Text("بیش از ۹۰ ساعت", style = Type.large.copy(fontSize = 34.sp), color = colors.ink, textAlign = TextAlign.Center)
                Text("یادگیری در یک سال", style = Type.lead.bold, color = colors.ink)
            }
            Text("لازم نیست وقت زیادی پیدا کنید. همین که هر روز سر بزنید کافی است.", color = colors.quiet, textAlign = TextAlign.Center)
        }
        MainButton("ادامه", Modifier.widthIn(max = 560.dp), tag = "continue", onClick = next)
    }
}

@Composable
private fun Areas(next: () -> Unit) {
    val tastes = LocalApp.current.tastes
    Question(2, "دوست دارید دربارهٔ چه چیزی بیشتر بدانید؟", isReady = tastes.areas.isNotEmpty(), next = next) {
        LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            items(Area.entries) { Choice(it.title, it in tastes.areas) { tastes.toggle(it) } }
        }
    }
}

@Composable
private fun Categories(all: List<Category>, next: () -> Unit) {
    val app = LocalApp.current
    val tastes = app.tastes
    val scope = rememberCoroutineScope()
    val shown = remember { tastes.suited(all) }
    var isAsking by remember { mutableStateOf(false) }
    // Choices of an area that was taken back must not stay behind unseen.
    LaunchedEffect(Unit) { tastes.choose(tastes.categories.intersect(shown.map { it.id }.toSet())) }
    Question(
        3, "دسته‌هایی را که دوست دارید دنبال کنید تا کتاب پیشنهاد بدهیم", "برای کتاب رایگان هر روز هم یادآوری می‌فرستیم، اگر اجازه بدهید.",
        "ادامه", !isAsking && tastes.categories.isNotEmpty(),
        next = {
            isAsking = true
            scope.launch {
                app.reminder.turnOn()
                next()
            }
        },
    ) {
        LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            items(shown, { it.id }) { Choice(it.name, it.id in tastes.categories, it.icon) { tastes.choose(tastes.categories.toggled(it.id)) } }
        }
    }
}

/** Books to swipe through: right keeps one, left passes. */
@Composable
private fun Books(popular: List<Book>, categories: List<Category>, next: () -> Unit) {
    val app = LocalApp.current
    val scope = rememberCoroutineScope()
    /** Each book with the category it was found in. */
    var books by remember { mutableStateOf<List<Pair<Book, Category?>>?>(null) }
    var at by remember { mutableIntStateOf(0) }
    val drag = remember { Animatable(Offset.Zero, Offset.VectorConverter) }
    var isLeaving by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        val found = app.server.picks(app.tastes.categories.sorted().take(4)).map { (book, id) -> book to categories.firstOrNull { it.id == id } }
        books = found.ifEmpty { popular.map { it to null } }.take(8)
    }
    val all = books
    LaunchedEffect(all, at) { if (all != null && at >= all.size) next() }

    fun answer(likes: Boolean) {
        val book = all?.getOrNull(at)?.first ?: return
        if (isLeaving) return
        isLeaving = true
        if (likes) app.tastes.like(book.slug)
        scope.launch {
            drag.animateTo(Offset(if (likes) 2400f else -2400f, drag.value.y), tween(260))
            at++
            drag.snapTo(Offset.Zero)
            isLeaving = false
        }
    }

    Question(4, "این کتاب به نظرتان جالب است؟", "کتاب‌هایی که بپسندید در کتابخانه‌تان می‌مانند.", skip = next) {
        if (all == null) {
            Waiting()
            return@Question
        }
        // Left and right mean no and yes here, whatever the language.
        CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
            Box(
                Modifier.weight(1f).fillMaxWidth().padding(top = 36.dp).pointerInput(Unit) {
                    detectDragGestures(
                        onDragEnd = {
                            val moved = drag.value.x
                            if (abs(moved) > 90.dp.toPx()) answer(moved > 0) else scope.launch { drag.animateTo(Offset.Zero) }
                        },
                        onDragCancel = { scope.launch { drag.animateTo(Offset.Zero) } },
                    ) { change, move ->
                        change.consume()
                        if (!isLeaving) scope.launch { drag.snapTo(drag.value + move) }
                    }
                },
                Alignment.Center,
            ) {
                for (depth in minOf(2, all.lastIndex - at) downTo 0) {
                    val (book, category) = all[at + depth]
                    val place = Modifier.graphicsLayer {
                        scaleX = 1 - depth * 0.07f
                        scaleY = scaleX
                        translationY = -22.dp.toPx() * depth
                        if (depth == 0) {
                            translationX = drag.value.x
                            translationY = drag.value.y
                            rotationZ = drag.value.x / density / 22
                        }
                    }
                    Offer(book, category, if (depth == 0) place else place.clearAndSetSemantics {})
                }
            }
            Row(Modifier.align(Alignment.CenterHorizontally).padding(vertical = 20.dp), Arrangement.spacedBy(28.dp)) {
                Thumb(R.drawable.ic_thumb_down_fill, "نه", colors.resting, "pass") { answer(false) }
                Thumb(R.drawable.ic_thumb_up_fill, "بله", Leaf, "like") { answer(true) }
            }
        }
    }
}

@Composable
private fun Thumb(icon: Int, name: String, color: Color, tag: String, press: () -> Unit) {
    IconButton(press, Modifier.size(76.dp).background(color, CircleShape).testTag(tag)) { Symbol(icon, name, size = 32.dp, tint = Navy) }
}

@Composable
private fun Offer(book: Book, category: Category?, modifier: Modifier) {
    CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
        TintedPanel(book, modifier.width(290.dp).shadow(3.dp, RoundedCornerShape(10.dp))) {
            Column(Modifier.padding(20.dp), Arrangement.spacedBy(5.dp), Alignment.CenterHorizontally) {
                Cover(book, Modifier.width(160.dp).shadow(6.dp, RoundedCornerShape(8.dp)))
                Text(book.title, Modifier.padding(top = 8.dp), style = Type.strong, color = colors.ink, textAlign = TextAlign.Center, maxLines = 2)
                Text(book.author, style = Type.small, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(book.tagline, style = Type.small, color = colors.ink, textAlign = TextAlign.Center, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Labeled("${book.minutes.fa} دقیقه", R.drawable.ic_schedule, style = Type.tiny.bold, color = colors.ink, gap = 3.dp, size = 15.dp)
                if (category != null) {
                    HorizontalDivider(Modifier.padding(vertical = 4.dp), color = colors.ink.copy(alpha = 0.2f))
                    Labeled(category.name, category.icon, style = Type.small.medium, color = colors.ink, maxLines = 1)
                }
            }
        }
    }
}

/** The favourites of a few categories, one from each in turn, with the category each was found in. */
suspend fun Server.picks(categories: List<Int>): List<Pair<Book, Int>> {
    val lists = categories.map { id ->
        try {
            get<BookPage>("books", mapOf("category" to "$id")).items.map { it to id }
        } catch (_: ServerError) {
            emptyList()
        }
    }
    val most = lists.maxOfOrNull { it.size } ?: 0
    return (0 until most).flatMap { place -> lists.mapNotNull { it.getOrNull(place) } }.distinctBy { it.first.slug }
}
