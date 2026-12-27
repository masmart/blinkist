package app.ketabch.app

import android.content.Context
import android.content.Intent
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import app.ketabch.R
import app.ketabch.server.ServerError
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch

// Pages ------------------------------------------------------------------------

/** The page around the code that asks. */
val LocalPage = compositionLocalOf<Page> { error("Only inside a page") }

/** Something that stays while other pages cover this one. */
@Composable
@Suppress("UNCHECKED_CAST")
fun <T : Any> keep(name: String, make: () -> T): T {
    val page = LocalPage.current
    return remember(page) { page.kept.getOrPut(name, make) as T }
}

/** The bar on top of a page, and the page under it. */
@Composable
fun Screen(
    title: String,
    color: Color = colors.page,
    actions: @Composable RowScope.() -> Unit = {},
    content: @Composable () -> Unit,
) {
    val router = LocalApp.current.router
    val isFirst = LocalPage.current.route is Route.Root
    Column(Modifier.fillMaxSize().background(colors.page)) {
        TopAppBar(
            title = {
                Text(title, Modifier.semantics { heading() }, style = if (isFirst) Type.title else Type.strong, maxLines = 1, overflow = TextOverflow.Ellipsis, color = colors.ink)
            },
            navigationIcon = { if (!isFirst) IconAction(R.drawable.ic_arrow_back, "بازگشت", tag = "back") { router.back() } },
            actions = actions,
            colors = TopAppBarDefaults.topAppBarColors(containerColor = color, scrolledContainerColor = color),
            // The sides are kept free for the whole page.
            windowInsets = WindowInsets.safeDrawing.only(WindowInsetsSides.Top),
        )
        Box(Modifier.weight(1f).fillMaxWidth()) { content() }
    }
}

// Loading ----------------------------------------------------------------------

private class Loaded<T> {
    var value by mutableStateOf<T?>(null)
    var problem by mutableStateOf<ServerError?>(null)
}

/**
 * Loads something, shows it, and offers another try when that fails.
 * It loads again each time it appears or [key] changes, keeping what it has.
 */
@Composable
fun <T : Any> Loading(name: String, key: Any? = Unit, load: suspend () -> T, content: @Composable (T) -> Unit) {
    val state = keep(name) { Loaded<T>() }
    val scope = rememberCoroutineScope()
    var isPulled by remember { mutableStateOf(false) }
    suspend fun run() {
        try {
            state.value = load()
            state.problem = null
        } catch (error: ServerError) {
            state.problem = error
        }
    }
    LaunchedEffect(state, key) { run() }
    val value = state.value
    val problem = state.problem
    when {
        value != null -> PullToRefreshBox(
            isPulled,
            onRefresh = {
                scope.launch {
                    isPulled = true
                    try { run() } finally { isPulled = false }
                }
            },
            Modifier.fillMaxSize(),
        ) { content(value) }
        problem != null -> Problem(problem) { scope.launch { run() } }
        else -> Waiting()
    }
}

@Composable
fun Waiting(modifier: Modifier = Modifier.fillMaxSize()) {
    Box(modifier, Alignment.Center) { CircularProgressIndicator(color = colors.accent) }
}

@Composable
fun Problem(error: ServerError, retry: () -> Unit) {
    val app = LocalApp.current
    Empty(
        if (error.isOffline) "اتصال برقرار نیست" else "خطایی رخ داد",
        if (error.isOffline) R.drawable.ic_wifi_off else R.drawable.ic_warning,
        error.message,
    ) {
        Button(retry) { Text("تلاش دوباره") }
        if (error.isOffline && app.shelf.copies.isNotEmpty() && app.session.isSignedIn) {
            TextButton({
                app.router.reading = null
                app.router.go(Place.LIBRARY)
            }) { Text("کتاب‌های دانلودشده") }
        }
    }
}

/** What stands on a page that has nothing to show. */
@Composable
fun Empty(title: String, icon: Int, hint: String? = null, actions: @Composable () -> Unit = {}) {
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(32.dp),
        Arrangement.spacedBy(14.dp, Alignment.CenterVertically), Alignment.CenterHorizontally,
    ) {
        Symbol(icon, size = 52.dp, tint = colors.quiet)
        Text(title, style = Type.section, color = colors.ink, textAlign = TextAlign.Center)
        if (hint != null) Text(hint, style = Type.small, color = colors.quiet, textAlign = TextAlign.Center)
        actions()
    }
}

// Actions ----------------------------------------------------------------------

/** Runs work that goes on after its page closes, and shows what went wrong. */
class Work(private val app: KetabchApp) {
    var problem by mutableStateOf<String?>(null)
    var isBusy by mutableStateOf(false)
        private set

    fun run(action: suspend () -> Unit) {
        app.scope.launch {
            isBusy = true
            try {
                action()
            } catch (error: ServerError) {
                problem = error.message
            } catch (_: CancellationException) {
                // Someone changed their mind, as with a download that is stopped.
            } finally {
                isBusy = false
            }
        }
    }
}

/** Shows its problems in a dialog, unless the caller shows them another way. */
@Composable
fun rememberWork(isShown: Boolean = true): Work {
    val app = LocalApp.current
    val work = remember { Work(app) }
    val problem = work.problem
    if (isShown && problem != null) {
        AlertDialog(
            onDismissRequest = { work.problem = null },
            title = { Text("انجام نشد") },
            text = { Text(problem) },
            confirmButton = { TextButton({ work.problem = null }) { Text("باشه") } },
        )
    }
    return work
}

/** Asks once more before something that cannot be taken back. */
@Composable
fun Confirm(question: String, action: String, close: () -> Unit, run: () -> Unit) {
    AlertDialog(
        onDismissRequest = close,
        text = { Text(question, style = Type.body, color = colors.text) },
        confirmButton = { TextButton({ close(); run() }) { Text(action, color = colors.danger) } },
        dismissButton = { TextButton(close) { Text("انصراف") } },
    )
}

fun Context.share(text: String) {
    val send = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text)
    startActivity(Intent.createChooser(send, null))
}

// Small pieces -----------------------------------------------------------------

@Composable
fun Symbol(icon: Int, label: String? = null, modifier: Modifier = Modifier, size: Dp = 24.dp, tint: Color = LocalContentColor.current) {
    Icon(painterResource(icon), label, modifier.size(size), tint)
}

@Composable
fun IconAction(icon: Int, label: String, tag: String = "", enabled: Boolean = true, tint: Color = colors.ink, size: Dp = 24.dp, onClick: () -> Unit) {
    IconButton(onClick, Modifier.testTag(tag), enabled) { Symbol(icon, label, size = size, tint = if (enabled) tint else tint.copy(alpha = 0.35f)) }
}

/** A picture and its word on one line. */
@Composable
fun Labeled(
    text: String, icon: Int, modifier: Modifier = Modifier, style: TextStyle = Type.body, color: Color = colors.text,
    tint: Color = color, gap: Dp = 8.dp, size: Dp = 22.dp, maxLines: Int = Int.MAX_VALUE,
) {
    Row(modifier, Arrangement.spacedBy(gap), Alignment.CenterVertically) {
        Symbol(icon, size = size, tint = tint)
        Text(text, style = style, color = color, maxLines = maxLines, overflow = TextOverflow.Ellipsis)
    }
}

/** The one main action on a screen. */
@Composable
fun MainButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, isBusy: Boolean = false, icon: Int? = null, tag: String = "", onClick: () -> Unit) =
    WideButton(text, modifier, enabled && !isBusy, isBusy, icon, tag, Leaf, Navy, onClick)

@Composable
fun SecondButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, icon: Int? = null, tag: String = "", onClick: () -> Unit) =
    WideButton(text, modifier, enabled, false, icon, tag, colors.card, colors.ink, onClick)

@Composable
private fun WideButton(
    text: String, modifier: Modifier, enabled: Boolean, isBusy: Boolean, icon: Int?, tag: String, color: Color, ink: Color, onClick: () -> Unit,
) {
    Button(
        onClick, modifier.fillMaxWidth().heightIn(min = 52.dp).testTag(tag), enabled, RoundedCornerShape(6.dp),
        ButtonDefaults.buttonColors(color, ink, colors.resting, colors.ink.copy(alpha = 0.7f)),
        contentPadding = PaddingValues(horizontal = 20.dp, vertical = 10.dp),
    ) {
        if (isBusy) {
            CircularProgressIndicator(Modifier.size(22.dp), colors.ink, 2.5.dp)
        } else {
            if (icon != null) {
                Symbol(icon, size = 22.dp)
                Spacer(Modifier.width(8.dp))
            }
            Text(text, style = Type.strong, textAlign = TextAlign.Center)
        }
    }
}

@Composable
fun SectionTitle(title: String, hint: String? = null, modifier: Modifier = Modifier.padding(horizontal = 16.dp), more: (@Composable () -> Unit)? = null) {
    Column(modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(title, Modifier.weight(1f).semantics { heading() }, style = Type.section, color = colors.ink)
            more?.invoke()
        }
        if (hint != null) Text(hint, style = Type.small, color = colors.ink.copy(alpha = 0.8f))
    }
}

@Composable
fun Chip(text: String, isOn: Boolean = false, icon: Int? = null, modifier: Modifier = Modifier, onClick: (() -> Unit)? = null) {
    Row(
        modifier.clip(RoundedCornerShape(50)).background(if (isOn) Leaf else colors.card)
            .then(if (onClick != null) Modifier.clickable(role = Role.Button, onClick = onClick) else Modifier)
            .heightIn(min = 44.dp).padding(horizontal = 14.dp),
        Arrangement.spacedBy(6.dp), Alignment.CenterVertically,
    ) {
        if (icon != null) Symbol(icon, size = 20.dp, tint = colors.ink)
        Text(text, style = Type.small.medium, color = if (isOn) Navy else colors.ink, maxLines = 1)
    }
}

/** Keeps long lines and wide buttons at a comfortable width on a tablet. */
@Composable
fun Centered(most: Dp, modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Box(modifier.fillMaxWidth(), Alignment.TopCenter) { Box(Modifier.widthIn(max = most).fillMaxWidth()) { content() } }
}
