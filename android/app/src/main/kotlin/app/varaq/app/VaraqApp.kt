package app.varaq.app

import android.app.Application
import android.content.Context
import android.content.res.Configuration
import androidx.compose.runtime.staticCompositionLocalOf
import app.varaq.BuildConfig
import app.varaq.listening.Player
import app.varaq.reading.Shelf
import app.varaq.server.Pictures
import app.varaq.server.Server
import java.io.File
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.MainScope

/** The parts of the app that live as long as it does. */
class VaraqApp : Application() {
    /** Work that goes on when the page that began it is closed. */
    val scope: CoroutineScope = MainScope()
    val storage: Storage by lazy { Preferences(getSharedPreferences("varaq", MODE_PRIVATE)) }
    val server by lazy { Server(BuildConfig.SERVER) }
    val pictures by lazy { Pictures(File(cacheDir, "covers"), scope) }
    val shelf by lazy { Shelf(server, scope, File(noBackupFilesDir, "shelf")) { pictures.picture(it) } }
    val player by lazy { Player(this, shelf, storage, scope) }
    val tastes by lazy { Tastes(storage) }
    val reminder by lazy { Reminder(this, storage) }
    val usage by lazy { Usage(this, storage) }
    val router = Router()
    val session by lazy {
        Session(server, storage, scope).apply {
            onSignOut = {
                player.stop()
                shelf.clear()
            }
        }
    }

    override fun onCreate() {
        super.onCreate()
        usage.start()
    }

    override fun attachBaseContext(base: Context) = super.attachBaseContext(base.createConfigurationContext(inPersian()))
}

/** The whole app is Persian, whatever the language of the phone; the size of letters stays the phone's. */
fun inPersian() = Configuration().apply {
    fontScale = 0f
    setLocale(persian)
}

val LocalApp = staticCompositionLocalOf<VaraqApp> { error("Only inside the app's window") }
