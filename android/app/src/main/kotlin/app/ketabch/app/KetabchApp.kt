package app.ketabch.app

import android.app.Application
import android.content.Context
import android.content.res.Configuration
import androidx.compose.runtime.staticCompositionLocalOf
import app.ketabch.BuildConfig
import app.ketabch.listening.Player
import app.ketabch.reading.Shelf
import app.ketabch.server.Pictures
import app.ketabch.server.Server
import java.io.File
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.MainScope

/** The parts of the app that live as long as it does. */
class KetabchApp : Application() {
    /** Work that goes on when the page that began it is closed. */
    val scope: CoroutineScope = MainScope()
    val storage: Storage by lazy { Preferences(getSharedPreferences("ketabch", MODE_PRIVATE)) }
    val server by lazy { Server(BuildConfig.SERVER) }
    val pictures by lazy { Pictures(File(cacheDir, "covers"), scope) }
    val shelf by lazy { Shelf(server, scope, File(noBackupFilesDir, "shelf")) { pictures.picture(it) } }
    val player by lazy { Player(this, shelf, storage, scope) }
    val tastes by lazy { Tastes(storage) }
    val reminder by lazy { Reminder(this, storage) }
    val router = Router()
    val session by lazy {
        Session(server, storage, scope).apply {
            onSignOut = {
                player.stop()
                shelf.clear()
            }
        }
    }

    override fun attachBaseContext(base: Context) = super.attachBaseContext(base.createConfigurationContext(inPersian()))
}

/** The whole app is Persian, whatever the language of the phone; the size of letters stays the phone's. */
fun inPersian() = Configuration().apply {
    fontScale = 0f
    setLocale(persian)
}

val LocalApp = staticCompositionLocalOf<KetabchApp> { error("Only inside the app's window") }
