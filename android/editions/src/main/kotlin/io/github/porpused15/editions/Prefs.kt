package io.github.porpused15.editions

import android.content.Context
import androidx.core.content.edit

/** Per-phone settings: the followed editions and display preferences. Nothing secret. */
class Prefs(context: Context) {
    private val p = context.applicationContext.getSharedPreferences("editions", Context.MODE_PRIVATE)

    /** The followed editions in tab order; null until the reader has picked (first launch).
     *  An older app's single choice (province, region, country) reads as its four editions. */
    var followed: List<Followed>?
        get() {
            p.getString("followed", null)?.let { keys ->
                return keys.split(',').mapNotNull { Followed.parse(it) }.takeIf { it.isNotEmpty() }
            }
            val prov = p.getString("province", "")!!
            val region = p.getString("region", "")!!
            val country = Country.of(p.getString("country", "ca")) ?: Country.CA
            return if (prov.isEmpty() || region.isEmpty()) null else Choice(prov, region, country).toFollowed()
        }
        set(v) = p.edit { putString("followed", v?.joinToString(",") { it.key }) }

    /** Summary language: "en" or "fr". Until chosen, the phone's language if it's French. */
    var language: String
        get() = p.getString("language", null)?.takeIf { l -> LANGUAGES.any { it.first == l } }
            ?: if (java.util.Locale.getDefault().language == "fr") "fr" else "en"
        set(v) = p.edit { putString("language", v) }

    /** "System", "Light" or "Dark". */
    var theme: String
        get() = p.getString("theme", "System")!!.takeIf { it in THEMES } ?: "System"
        set(v) = p.edit { putString("theme", v) }

    var notifyOn: Boolean
        get() = p.getBoolean("notify_on", true)
        set(v) = p.edit { putBoolean("notify_on", v) }

    /** Date (ISO) of the last edition the reader was told about or has already seen. */
    var notified: String
        get() = p.getString("notified", "")!!
        set(v) = p.edit { putString("notified", v) }

    companion object {
        val THEMES = listOf("System", "Light", "Dark")
    }
}
