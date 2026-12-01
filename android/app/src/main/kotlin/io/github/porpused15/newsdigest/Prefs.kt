package io.github.porpused15.newsdigest

import android.content.Context
import androidx.core.content.edit

/** Per-phone settings. App-private, excluded from backup (see data_extraction_rules.xml). */
class Prefs(context: Context) {
    private val p = context.applicationContext.getSharedPreferences("newsdigest", Context.MODE_PRIVATE)

    var token: String
        get() = p.getString("token", "")!!.trim()
        set(v) = p.edit { putString("token", v.trim()) }

    /** "System", "Light" or "Dark". */
    var theme: String
        get() = p.getString("theme", "System")!!.takeIf { it in THEMES } ?: "System"
        set(v) = p.edit { putString("theme", v) }

    var notifyOn: Boolean
        get() = p.getBoolean("notify_on", true)
        set(v) = p.edit { putBoolean("notify_on", v) }

    /** Date (ISO) of the last digest the user was told about or has already seen. */
    var notified: String
        get() = p.getString("notified", "")!!
        set(v) = p.edit { putString("notified", v) }

    companion object {
        val THEMES = listOf("System", "Light", "Dark")
    }
}
