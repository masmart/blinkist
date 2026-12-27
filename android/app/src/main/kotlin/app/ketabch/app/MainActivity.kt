package app.ketabch.app

import android.Manifest
import android.content.Context
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts.RequestPermission
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val app get() = application as KetabchApp
    private var answer: CompletableDeferred<Boolean>? = null
    private val permission = registerForActivityResult(RequestPermission()) { answer?.complete(it) }

    override fun attachBaseContext(base: Context) {
        super.attachBaseContext(base)
        applyOverrideConfiguration(inPersian())
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        app.reminder.ask = {
            val asked = CompletableDeferred<Boolean>().also { answer = it }
            permission.launch(Manifest.permission.POST_NOTIFICATIONS)
            asked.await()
        }
        app.reminder.plan()
        setContent { Root(app) }
    }

    override fun onStart() {
        super.onStart()
        lifecycleScope.launch {
            app.shelf.sendReports()
            app.session.refresh()
            app.tastes.send(app.session)
        }
    }

    override fun onDestroy() {
        // Nobody can answer a question that went away with its window.
        answer?.complete(false)
        super.onDestroy()
    }
}
