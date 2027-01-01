package app.varaq.app

import android.content.Context
import android.os.Bundle
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.varaq.BuildConfig
import com.google.firebase.FirebaseApp
import com.google.firebase.analytics.FirebaseAnalytics

/** Counts which pages are opened, with Firebase Analytics. As on the site, a reader can turn it off. */
class Usage(private val context: Context, private val storage: Storage) {
    // There is none without the file from the Firebase console.
    private val analytics by lazy { if (FirebaseApp.getApps(context).isEmpty()) null else FirebaseAnalytics.getInstance(context) }

    var isOn by mutableStateOf(!storage.isOn(KEY))
        private set

    fun turn(on: Boolean) {
        isOn = on
        storage.turn(KEY, !on)
        start()
        if (!on) analytics?.resetAnalyticsData()
    }

    /** Tests use a local server, and they are not readers. */
    fun start() {
        analytics?.setAnalyticsCollectionEnabled(isOn && BuildConfig.SERVER.startsWith("https://"))
    }

    fun opened(page: String) {
        if (isOn) analytics?.logEvent(FirebaseAnalytics.Event.SCREEN_VIEW, Bundle().apply { putString(FirebaseAnalytics.Param.SCREEN_NAME, page) })
    }

    private companion object { const val KEY = "usage-off" }
}

/** Counts this page each time it is opened. Only its kind is told, not the book. */
@Composable
fun Counted(page: String) {
    val usage = LocalApp.current.usage
    LaunchedEffect(page) { usage.opened(page) }
}

val Route.countedName: String
    get() = when (this) {
        is Route.Root -> place.name.lowercase()
        is Route.OfBook -> "book"
        is Route.Books -> "books"
        is Route.Collection -> "collection"
        Route.Account -> "account"
        Route.Password -> "password"
        Route.CloseAccount -> "close_account"
        is Route.InLibrary -> "library"
        is Route.Shelf -> "shelf"
        is Route.Highlights -> "highlights"
    }
