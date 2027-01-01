package app.varaq.app

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.NavigationRailItemDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.testTagsAsResourceId
import androidx.compose.ui.unit.dp
import app.varaq.listening.MiniPlayer
import app.varaq.listening.PlayerPage
import app.varaq.reading.Reader
import app.varaq.screens.AccountPage
import app.varaq.screens.BookListPage
import app.varaq.screens.BookPageScreen
import app.varaq.screens.CloseAccountPage
import app.varaq.screens.CollectionPage
import app.varaq.screens.HighlightsPage
import app.varaq.screens.HomePage
import app.varaq.screens.InterestsPage
import app.varaq.screens.JourneySheet
import app.varaq.screens.LibraryPage
import app.varaq.screens.LibraryPartPage
import app.varaq.screens.PasswordPage
import app.varaq.screens.SearchPage
import app.varaq.screens.ShelfPage
import app.varaq.screens.ShortsPage
import app.varaq.screens.SignInPage
import app.varaq.screens.Welcome

/** True where there is room beside the page, as on a tablet or a turned phone. */
val LocalWide = compositionLocalOf { false }

@Composable
fun Root(app: VaraqApp) {
    CompositionLocalProvider(LocalApp provides app) {
        Themed {
            // Decided once, so that signing in half way does not end the welcome early.
            var isWelcoming by remember { mutableStateOf(!app.storage.isOn("welcomed") && !app.session.isSignedIn) }
            LaunchedEffect(app.session.isSignedIn) { app.tastes.send(app.session) }
            Surface(Modifier.fillMaxSize().semantics { testTagsAsResourceId = true }) {
                if (isWelcoming) {
                    Counted("welcome")
                    Welcome {
                        app.storage.turn("welcomed", true)
                        isWelcoming = false
                    }
                } else {
                    BoxWithConstraints(Modifier.fillMaxSize()) {
                        CompositionLocalProvider(LocalWide provides (maxWidth >= 600.dp)) { Layers(app.router) }
                    }
                }
            }
        }
    }
}

/** The places at the bottom, the open book over them, and a sheet over both. */
@Composable
private fun Layers(router: Router) {
    Box(Modifier.behind(router.reading != null || router.sheet != null)) { Places(router) }
    Layer(router.reading, Modifier.behind(router.sheet != null)) { request ->
        Counted("reader")
        BackHandler { router.reading = null }
        Reader(request) { router.reading = null }
    }
    Layer(router.sheet) { sheet ->
        Counted(if (sheet == Sheet.JOURNEY) "trial" else sheet.name.lowercase())
        BackHandler { router.sheet = null }
        val close = { router.sheet = null }
        when (sheet) {
            Sheet.SIGN_IN -> SignInPage(false, close)
            Sheet.SIGN_UP -> SignInPage(true, close)
            Sheet.JOURNEY -> JourneySheet()
            Sheet.PLAYER -> PlayerPage(close = close)
            Sheet.INTERESTS -> InterestsPage(false, close)
        }
    }
}

/** What is covered must be silent to a screen reader as well. */
fun Modifier.behind(isCovered: Boolean) = if (isCovered) clearAndSetSemantics {} else this

/** Shows [value] over everything while there is one. */
@Composable
fun <T : Any> Layer(value: T?, modifier: Modifier = Modifier, content: @Composable (T) -> Unit) {
    AnimatedContent(
        value, modifier.fillMaxSize(),
        transitionSpec = {
            (fadeIn(tween(200)) + slideInVertically(tween(250)) { it / 8 }) togetherWith (fadeOut(tween(180)) + slideOutVertically(tween(200)) { it / 8 })
        },
        label = "layer",
    ) { shown ->
        // Each sheet can keep things, as a page does.
        if (shown != null) {
            CompositionLocalProvider(LocalPage provides remember { Page(Route.Root(Place.HOME)) }) {
                Surface(Modifier.fillMaxSize()) { content(shown) }
            }
        }
    }
}

@Composable
private fun Places(router: Router) {
    val isWide = LocalWide.current
    // The keyboard takes the place of everything at the bottom.
    val isTyping = WindowInsets.isImeVisible
    BackHandler(router.canGoBack) { router.back() }
    Column(Modifier.fillMaxSize().background(colors.page)) {
        Row(Modifier.weight(1f).fillMaxWidth()) {
            if (isWide) Rail(router)
            val sides = WindowInsets.safeDrawing.only(if (isWide) WindowInsetsSides.End else WindowInsetsSides.Horizontal)
            Column(Modifier.weight(1f).fillMaxHeight().windowInsetsPadding(sides)) {
                Box(Modifier.weight(1f).imePadding()) { Pages(router) }
                if (!isTyping) MiniPlayer()
                if (isWide && !isTyping) Box(Modifier.windowInsetsPadding(WindowInsets.navigationBars.only(WindowInsetsSides.Bottom)))
            }
        }
        if (!isWide && !isTyping) Bar(router)
    }
}

@Composable
private fun Bar(router: Router) {
    NavigationBar(containerColor = colors.page, tonalElevation = 0.dp) {
        for (place in Place.entries - Place.ACCOUNT) {
            NavigationBarItem(
                router.place == place, { router.go(place) }, { Symbol(place.icon) }, Modifier.testTag("place-${place.name}"),
                label = { Text(place.title, style = Type.tiny.medium) },
                colors = NavigationBarItemDefaults.colors(colors.ink, colors.ink, colors.mint, colors.quiet, colors.quiet),
            )
        }
    }
}

@Composable
private fun Rail(router: Router) {
    NavigationRail(containerColor = colors.card) {
        for (place in Place.entries) {
            NavigationRailItem(
                router.place == place, { router.go(place) }, { Symbol(place.icon) }, Modifier.testTag("place-${place.name}"),
                label = { Text(place.title, style = Type.tiny.medium) },
                colors = NavigationRailItemDefaults.colors(colors.ink, colors.ink, colors.mint, colors.quiet, colors.quiet),
            )
        }
    }
}

/** The page in front. The ones behind it keep their place in their lists. */
@Composable
private fun Pages(router: Router) {
    val states = rememberSaveableStateHolder()
    AnimatedContent(
        router.page, Modifier.fillMaxSize(),
        transitionSpec = { fadeIn(tween(180)) togetherWith fadeOut(tween(120)) },
        label = "page",
    ) { page ->
        states.SaveableStateProvider(page.id) {
            CompositionLocalProvider(LocalPage provides page) { PageOf(page.route) }
        }
    }
}

@Composable
private fun PageOf(route: Route) {
    Counted(route.countedName)
    when (route) {
        is Route.Root -> when (route.place) {
            Place.HOME -> HomePage()
            Place.SHORTS -> ShortsPage()
            Place.SEARCH -> SearchPage()
            Place.LIBRARY -> LibraryPage()
            Place.ACCOUNT -> AccountPage()
        }
        is Route.OfBook -> BookPageScreen(route.book)
        is Route.Books -> BookListPage(route.list)
        is Route.Collection -> CollectionPage(route.item)
        Route.Account -> AccountPage()
        Route.Password -> PasswordPage()
        Route.CloseAccount -> CloseAccountPage()
        is Route.InLibrary -> LibraryPartPage(route.part)
        is Route.Shelf -> ShelfPage(route.shelf)
        is Route.Highlights -> HighlightsPage(route.group)
    }
}
