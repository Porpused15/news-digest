package io.github.porpused15.editions

import android.content.Context
import androidx.core.content.edit

/** Per-phone settings: the chosen edition and display preferences. Nothing secret. */
class Prefs(context: Context) {
    private val p = context.applicationContext.getSharedPreferences("editions", Context.MODE_PRIVATE)

    /** null until the reader has picked a province and region. (Before countries, Canada.) */
    var choice: Choice?
        get() {
            val prov = p.getString("province", "")!!
            val region = p.getString("region", "")!!
            val country = Country.of(p.getString("country", "ca")) ?: Country.CA
            return if (prov.isEmpty() || region.isEmpty()) null else Choice(prov, region, country)
        }
        set(v) = p.edit {
            putString("province", v?.province.orEmpty()); putString("region", v?.region.orEmpty())
            putString("country", v?.country?.code ?: "ca")
        }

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
