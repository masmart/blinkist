package app.ketabch.app

import android.content.SharedPreferences
import androidx.core.content.edit

/** Small answers that outlive the app. */
interface Storage {
    operator fun get(key: String): String?

    /** Keeps a value, or forgets it when it is null. */
    operator fun set(key: String, value: String?)
}

fun Storage.isOn(key: String) = this[key] == "yes"

fun Storage.turn(key: String, on: Boolean) = set(key, if (on) "yes" else null)

/** Kept in the app's own folder, which other apps cannot read and no backup takes. */
class Preferences(private val file: SharedPreferences) : Storage {
    override fun get(key: String): String? = file.getString(key, null)
    override fun set(key: String, value: String?) = file.edit { if (value == null) remove(key) else putString(key, value) }
}
