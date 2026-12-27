package app.ketabch.listening

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.gestures.horizontalDrag
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.VerticalDivider
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.setProgress
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import app.ketabch.R
import app.ketabch.app.Cover
import app.ketabch.app.IconAction
import app.ketabch.app.Labeled
import app.ketabch.app.Leaf
import app.ketabch.app.LocalApp
import app.ketabch.app.Sheet
import app.ketabch.app.Symbol
import app.ketabch.app.Type
import app.ketabch.app.bold
import app.ketabch.app.clock
import app.ketabch.app.colors
import app.ketabch.app.fa
import app.ketabch.app.partName
import app.ketabch.reading.IdeaList
import app.ketabch.server.Book
import app.ketabch.server.BookContent
import java.time.Duration
import java.time.Instant
import kotlinx.coroutines.delay

/** Keeps the player in reach at the foot of the pages. */
@Composable
fun MiniPlayer() {
    val app = LocalApp.current
    val player = app.player
    val book = player.book ?: return
    Box(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp), Alignment.Center) {
        Surface(Modifier.widthIn(max = 620.dp), RoundedCornerShape(14.dp), colors.card, shadowElevation = 3.dp) {
            Column {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Row(
                        Modifier.weight(1f).clickable(onClickLabel = "پلیر") { app.router.sheet = Sheet.PLAYER }.testTag("mini-player").padding(8.dp),
                        Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
                    ) {
                        Cover(book, Modifier.size(44.dp))
                        Column {
                            Text(player.idea?.title ?: book.title, style = Type.small.bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Text(book.title, style = Type.tiny, color = colors.quiet, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                    }
                    PlayButton(player.isPlaying, player.isWaiting, 30.dp) { player.toggle() }
                    IconAction(R.drawable.ic_close, "بستن پلیر", tint = colors.quiet, size = 20.dp) { player.stop() }
                }
                LinearProgressIndicator(
                    { (player.time / maxOf(player.duration, 1.0)).toFloat().coerceIn(0f, 1f) },
                    Modifier.fillMaxWidth().height(3.dp), Leaf, colors.resting.copy(alpha = 0.4f), gapSize = 0.dp, drawStopIndicator = {},
                )
            }
        }
    }
}

/** The picture of what a touch does, or a circle while the sound loads. */
@Composable
private fun PlaySign(isPlaying: Boolean, isWaiting: Boolean, size: Dp) {
    if (isWaiting) {
        CircularProgressIndicator(Modifier.size(size * 0.8f), LocalContentColor.current, 3.dp)
    } else {
        Symbol(if (isPlaying) R.drawable.ic_pause_fill else R.drawable.ic_play_arrow_fill, size = size)
    }
}

@Composable
private fun PlayButton(isPlaying: Boolean, isWaiting: Boolean, size: Dp, toggle: () -> Unit) {
    IconButton(toggle, Modifier.size(maxOf(48.dp, size * 1.4f)).testTag("play").semantics { contentDescription = if (isPlaying) "مکث" else "پخش" }) {
        PlaySign(isPlaying, isWaiting, size)
    }
}

/** The whole player. */
@Composable
fun PlayerPage(isInReader: Boolean = false, close: () -> Unit) {
    val player = LocalApp.current.player
    val book = player.book
    LaunchedEffect(book?.slug) { if (book == null) close() else player.measure(book.slug, player.ideas) }
    BoxWithConstraints(Modifier.fillMaxSize().safeDrawingPadding()) {
        val isWide = maxWidth >= 700.dp
        val cover = if (isWide) minOf(230.dp, maxHeight * 0.4f) else minOf(290.dp, maxHeight * 0.36f)
        Row {
            Column(Modifier.weight(1f)) {
                IconAction(R.drawable.ic_expand_more, "بستن", tag = "close-player", size = 28.dp, onClick = close)
                Column(
                    Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 24.dp),
                    Arrangement.Center, Alignment.CenterHorizontally,
                ) {
                    if (book != null) Column(Modifier.widthIn(max = 460.dp), Arrangement.spacedBy(20.dp), Alignment.CenterHorizontally) { Main(book, cover, isInReader, close) }
                }
            }
            if (isWide) {
                VerticalDivider()
                IdeaList(player.ideas, player.order, Modifier.width(280.dp)) { player.go(it) }
            }
        }
    }
}

@Composable
private fun Main(book: Book, cover: Dp, isInReader: Boolean, close: () -> Unit) {
    val app = LocalApp.current
    val player = app.player
    Cover(book, Modifier.size(cover))
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Text(player.idea?.title.orEmpty(), style = Type.section, color = colors.ink, textAlign = TextAlign.Center)
        Text("${book.title}، ${partName(player.order)}", Modifier.testTag("part"), style = Type.small, color = colors.quiet, textAlign = TextAlign.Center)
    }
    player.problem?.let { Labeled(it, R.drawable.ic_error, style = Type.small, color = colors.danger) }
    val line = player.timeline(book.slug, player.ideas)
    val index = maxOf(0, player.ideas.indexOfFirst { it.order == player.order })
    TimelineBar(line, line.start(index) + player.time) { player.seek(line.place(it)) }
    LeftToRight {
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
            IconAction(R.drawable.ic_skip_previous_fill, "ایدهٔ قبلی", size = 32.dp) { player.previous() }
            SkipButton(-Player.SKIP) { player.move(-Player.SKIP) }
            Box(Modifier.size(72.dp).clip(CircleShape).background(colors.ink), Alignment.Center) {
                CompositionLocalProvider(LocalContentColor provides colors.page) {
                    PlayButton(player.isPlaying, player.isWaiting, 42.dp) { player.toggle() }
                }
            }
            SkipButton(Player.SKIP) { player.move(Player.SKIP) }
            IconAction(R.drawable.ic_skip_next_fill, "ایدهٔ بعدی", enabled = player.hasNext, size = 32.dp) { player.next() }
        }
    }
    Row(Modifier.fillMaxWidth()) {
        SpeedMenu(Modifier.weight(1f)) { Option(Player.name(player.speed), R.drawable.ic_speed) }
        SleepMenu(Modifier.weight(1f))
        Box(
            Modifier.weight(1f).clip(RoundedCornerShape(8.dp)).clickable {
                close()
                if (!isInReader) app.router.read(book, player.order)
            },
            Alignment.Center,
        ) { Option("متن", R.drawable.ic_notes) }
    }
}

@Composable
private fun Option(title: String, icon: Int) {
    Column(Modifier.heightIn(min = 56.dp).padding(4.dp), Arrangement.spacedBy(4.dp, Alignment.CenterVertically), Alignment.CenterHorizontally) {
        Symbol(icon, tint = colors.accent)
        Text(title, style = Type.tiny, color = colors.accent, maxLines = 1)
    }
}

@Composable
private fun SpeedMenu(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    val player = LocalApp.current.player
    var isOpen by remember { mutableStateOf(false) }
    Box(modifier, Alignment.Center) {
        Box(Modifier.clip(RoundedCornerShape(8.dp)).clickable(onClickLabel = "سرعت") { isOpen = true }) { content() }
        DropdownMenu(isOpen, { isOpen = false }, containerColor = colors.page) {
            for (speed in Player.SPEEDS) {
                Choice(Player.name(speed), speed == player.speed) {
                    isOpen = false
                    player.changeSpeed(speed)
                }
            }
        }
    }
}

@Composable
private fun SleepMenu(modifier: Modifier = Modifier) {
    val player = LocalApp.current.player
    var isOpen by remember { mutableStateOf(false) }
    val sleep = player.sleep
    val left by produceState("", sleep) {
        while (sleep is Player.Sleep.At) {
            value = Duration.between(Instant.now(), sleep.moment).seconds.toDouble().clock
            delay(1000)
        }
    }
    Box(modifier, Alignment.Center) {
        Box(Modifier.clip(RoundedCornerShape(8.dp)).clickable { isOpen = true }.testTag("sleep")) {
            when (sleep) {
                null -> Option("تایمر خواب", R.drawable.ic_bedtime)
                Player.Sleep.EndOfIdea -> Option("پایان ایده", R.drawable.ic_bedtime_fill)
                is Player.Sleep.At -> Option(left, R.drawable.ic_bedtime_fill)
            }
        }
        DropdownMenu(isOpen, { isOpen = false }, containerColor = colors.page) {
            fun choose(wanted: Player.Sleep?) {
                isOpen = false
                player.sleepAt(wanted)
            }
            Choice("پایان همین ایده", sleep == Player.Sleep.EndOfIdea) { choose(Player.Sleep.EndOfIdea) }
            for (minutes in listOf(5, 10, 15, 30, 45, 60)) {
                Choice("${minutes.fa} دقیقهٔ دیگر", false) { choose(Player.Sleep.At(Instant.now().plusSeconds(minutes * 60L))) }
            }
            if (sleep != null) Choice("خاموش کردن تایمر", false) { choose(null) }
        }
    }
}

@Composable
private fun Choice(title: String, isOn: Boolean, choose: () -> Unit) = DropdownMenuItem(
    { Text(title, style = if (isOn) Type.body.bold else Type.body) }, choose,
    trailingIcon = if (isOn) { { Symbol(R.drawable.ic_check, size = 20.dp) } } else null,
)

@Composable
private fun SkipButton(seconds: Int, enabled: Boolean = true, skip: () -> Unit) {
    IconAction(
        if (seconds < 0) androidx.media3.session.R.drawable.media3_icon_skip_back_15 else androidx.media3.session.R.drawable.media3_icon_skip_forward_15,
        if (seconds < 0) "۱۵ ثانیه عقب" else "۱۵ ثانیه جلو", enabled = enabled, size = 32.dp, onClick = skip,
    )
}

/** Time runs from left to right in every player, in Persian too. */
@Composable
private fun LeftToRight(content: @Composable () -> Unit) =
    CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr, content = content)

/**
 * The controls at the foot of the reader. They belong to the open book, also
 * before it plays: then they start where the reader is.
 */
@Composable
fun PlayerPanel(content: BookContent, start: Pair<Int, Double>, next: () -> Unit, open: () -> Unit) {
    val player = LocalApp.current.player
    val slug = content.book.slug
    val ideas = remember(content) { content.ideas.filter { it.hasAudio } }
    val isHere = player.book?.slug == slug
    val line = player.timeline(slug, ideas)
    val order = if (isHere) player.order else start.first
    val index = maxOf(0, ideas.indexOfFirst { it.order == order })
    val openNow by rememberUpdatedState(open)
    LaunchedEffect(slug) { player.measure(slug, ideas) }
    Surface(
        Modifier.padding(horizontal = 10.dp, vertical = 6.dp).pointerInput(isHere) {
            // Pulling the panel up opens the whole player.
            var pulled = 0f
            detectVerticalDragGestures({ pulled = 0f }, { if (isHere && pulled < -40.dp.toPx()) openNow() }) { _, move -> pulled += move }
        },
        RoundedCornerShape(28.dp), colors.card, shadowElevation = 4.dp,
    ) {
        Column(Modifier.padding(start = 18.dp, end = 18.dp, bottom = 10.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Box(
                Modifier.size(120.dp, 28.dp).clickable(onClickLabel = "پلیر کامل") {
                    if (!isHere) player.load(content, start.first, start.second)
                    open()
                }.testTag("open-player").semantics { contentDescription = "پلیر کامل" },
                Alignment.Center,
            ) { Box(Modifier.size(36.dp, 5.dp).clip(CircleShape).background(colors.ink.copy(alpha = 0.5f))) }
            if (isHere) player.problem?.let { Labeled(it, R.drawable.ic_error, style = Type.tiny, color = colors.danger) }
            TimelineBar(line, line.start(index) + if (isHere) player.time else start.second) { moment ->
                val place = line.place(moment)
                if (isHere) player.seek(place) else player.load(content, ideas[place.first].order, place.second)
            }
            LeftToRight {
                Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
                    SpeedMenu { Box(Modifier.size(52.dp, 48.dp), Alignment.Center) { Text(Player.name(player.speed), style = Type.strong, color = colors.ink) } }
                    SkipButton(-Player.SKIP, isHere) { player.move(-Player.SKIP) }
                    val isPlaying = isHere && player.isPlaying
                    Box(
                        Modifier.size(60.dp).clip(CircleShape).background(colors.ink)
                            .clickable { if (isHere) player.toggle() else player.play(content, start.first, start.second) }
                            .testTag("listen").semantics { contentDescription = if (isPlaying) "مکث" else "گوش بده" },
                        Alignment.Center,
                    ) {
                        CompositionLocalProvider(LocalContentColor provides colors.page) { PlaySign(isPlaying, isHere && player.isWaiting, 36.dp) }
                    }
                    SkipButton(Player.SKIP, isHere) { player.move(Player.SKIP) }
                    IconAction(R.drawable.ic_skip_next_fill, "ایدهٔ بعدی", tag = "next", size = 32.dp, onClick = next)
                }
            }
        }
    }
}

/** The time of a whole book, with a part of the line for each idea. */
@Composable
fun TimelineBar(line: Timeline, elapsed: Double, seek: (Double) -> Unit) {
    var dragged by remember { mutableStateOf<Double?>(null) }
    val total = maxOf(line.total, 1.0)
    val now = minOf(dragged ?: elapsed, total)
    val totalNow by rememberUpdatedState(total)
    val seekNow by rememberUpdatedState(seek)
    val quiet = colors.resting
    val strong = colors.accent
    LeftToRight {
        Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
            Text(now.clock, Modifier.testTag("time"), style = Type.tiny, color = colors.ink.copy(alpha = 0.75f))
            Canvas(
                Modifier.weight(1f).height(36.dp)
                    .semantics {
                        contentDescription = "جای پخش در کتاب"
                        stateDescription = "${now.clock} از ${total.clock}"
                        progressBarRangeInfo = ProgressBarRangeInfo(now.toFloat(), 0f..total.toFloat())
                        setProgress { seek(it.toDouble()); true }
                    }
                    .pointerInput(Unit) {
                        awaitEachGesture {
                            fun moment(x: Float) = (x / size.width).coerceIn(0f, 1f) * totalNow
                            val down = awaitFirstDown()
                            down.consume()
                            dragged = moment(down.position.x)
                            horizontalDrag(down.id) {
                                it.consume()
                                dragged = moment(it.position.x)
                            }
                            dragged?.let(seekNow)
                            dragged = null
                        }
                    },
            ) {
                val tall = 4.dp.toPx()
                val gap = 3.dp.toPx()
                val here = (size.width * now / total).toFloat()
                fun parts(color: Color) = line.lengths.forEachIndexed { index, length ->
                    val left = (size.width * line.start(index) / total).toFloat()
                    val wide = maxOf(2f, (size.width * length / total).toFloat() - gap)
                    drawRoundRect(color, Offset(left, center.y - tall / 2), Size(wide, tall), CornerRadius(tall / 2))
                }
                parts(quiet)
                clipRect(right = here) { parts(strong) }
                drawCircle(strong, 8.dp.toPx(), Offset(here, center.y))
            }
            Text("-" + (total - now).clock, style = Type.tiny, color = colors.ink.copy(alpha = 0.75f))
        }
    }
}
