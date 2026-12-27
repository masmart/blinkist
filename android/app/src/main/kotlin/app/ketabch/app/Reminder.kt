package app.ketabch.app

import android.Manifest
import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.app.NotificationCompat
import app.ketabch.R
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZonedDateTime

/** A notification each morning about the free book, planned on the device. */
class Reminder(private val context: Context, private val storage: Storage) {
    var isOn by mutableStateOf(storage.isOn(KEY))
        private set

    /** Asks the reader to allow notifications; set by the window that is open. */
    var ask: suspend () -> Boolean = { false }

    private val alarms = context.getSystemService(AlarmManager::class.java)
    private val notes = context.getSystemService(NotificationManager::class.java)

    /** Answers false when the reader has not allowed notifications. */
    suspend fun turnOn(): Boolean {
        val isAllowed = Build.VERSION.SDK_INT < 33 ||
            context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED || ask()
        set(isAllowed && notes.areNotificationsEnabled())
        plan()
        return isOn
    }

    fun turnOff() {
        set(false)
        alarms.cancel(alarm())
    }

    /** Sets the next alarm. Each one plans the one after, so clock changes do no harm. */
    fun plan() {
        if (!isOn) return
        val now = ZonedDateTime.now()
        var next = LocalDate.now().atTime(LocalTime.of(9, 0)).atZone(now.zone)
        if (!next.isAfter(now)) next = next.plusDays(1)
        alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, next.toInstant().toEpochMilli(), alarm())
    }

    fun show() {
        if (!isOn || !notes.areNotificationsEnabled()) return
        notes.createNotificationChannel(NotificationChannel(KEY, "کتاب رایگان هر روز", NotificationManager.IMPORTANCE_DEFAULT))
        val open = PendingIntent.getActivity(context, 0, Intent(context, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val note = NotificationCompat.Builder(context, KEY)
            .setSmallIcon(R.drawable.media3_notification_small_icon)
            .setColor(context.getColor(R.color.navy))
            .setContentTitle("کتاب رایگان امروز")
            .setContentText("کتاب تازه‌ای برای امروز آماده است. چند دقیقه وقت دارید؟")
            .setContentIntent(open)
            .setAutoCancel(true)
            .build()
        notes.notify(1, note)
    }

    private fun alarm() = PendingIntent.getBroadcast(
        context, 0, Intent(context, ReminderReceiver::class.java).setAction(ACTION), PendingIntent.FLAG_IMMUTABLE,
    )

    private fun set(on: Boolean) {
        isOn = on
        storage.turn(KEY, on)
    }

    companion object {
        private const val KEY = "reminder"
        const val ACTION = "app.ketabch.REMIND"
        const val REFUSED = "اجازهٔ اعلان داده نشده است. می‌توانید آن را در تنظیمات گوشی، بخش کتابچ، روشن کنید."
    }
}

/** Wakes at nine, and after a restart of the phone, which forgets every alarm. */
class ReminderReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val reminder = (context.applicationContext as KetabchApp).reminder
        if (intent.action == Reminder.ACTION) reminder.show()
        reminder.plan()
    }
}
