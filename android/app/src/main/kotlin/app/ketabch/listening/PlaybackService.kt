package app.ketabch.listening

import android.app.PendingIntent
import android.content.Intent
import androidx.annotation.OptIn
import androidx.media3.common.Player.COMMAND_SEEK_BACK
import androidx.media3.common.Player.COMMAND_SEEK_FORWARD
import androidx.media3.common.util.UnstableApi
import androidx.media3.session.CommandButton
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSessionService
import app.ketabch.app.KetabchApp
import app.ketabch.app.MainActivity

/** Shows the player to the system: notification, lock screen, headphones and watches. */
class PlaybackService : MediaSessionService() {
    private var session: MediaSession? = null

    @OptIn(UnstableApi::class)
    override fun onCreate() {
        super.onCreate()
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        session = MediaSession.Builder(this, (application as KetabchApp).player.exo)
            .setSessionActivity(open)
            .setMediaButtonPreferences(
                listOf(
                    CommandButton.Builder(CommandButton.ICON_SKIP_BACK_15).setPlayerCommand(COMMAND_SEEK_BACK).setDisplayName("۱۵ ثانیه عقب").build(),
                    CommandButton.Builder(CommandButton.ICON_SKIP_FORWARD_15).setPlayerCommand(COMMAND_SEEK_FORWARD).setDisplayName("۱۵ ثانیه جلو").build(),
                ),
            )
            .build()
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo) = session

    /** The player belongs to the app and stays; only its session ends here. */
    override fun onDestroy() {
        session?.release()
        session = null
        super.onDestroy()
    }
}
