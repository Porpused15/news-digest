package io.github.porpused15.editions

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.io.IOException
import java.time.LocalDate

data class EditionUi(
    val loading: Boolean = true,
    val error: String? = null,
    val dates: List<String> = emptyList(),
    val date: String? = null,
    val edition: Edition? = null,
    /** Filter per tab (level id). */
    val filters: Map<String, StoryFilter> = emptyMap(),
)

data class AppUi(
    /** null while the list hasn't loaded. */
    val regions: RegionList? = null,
    val regionsError: String? = null,
    /** null until the reader has picked an edition (first launch). */
    val choice: Choice? = null,
    val language: String = "en",
    val theme: String = "System",
    val notifyOn: Boolean = true,
) {
    /** The saved edition isn't in the published list any more: ask again. */
    val mustRepick: Boolean get() = choice != null && regions != null && regions.isStale(choice)
}

class AppViewModel(app: Application) : AndroidViewModel(app) {
    private val prefs = Prefs(app)

    private val _app = MutableStateFlow(
        AppUi(choice = prefs.choice, language = prefs.language, theme = prefs.theme, notifyOn = prefs.notifyOn))
    val app: StateFlow<AppUi> = _app

    private val _edition = MutableStateFlow(EditionUi())
    val edition: StateFlow<EditionUi> = _edition

    private var lastRefresh = 0L
    /** The edition load in flight; a newer one (other date or edition) cancels it. */
    private var loadJob: Job? = null

    init {
        Net.init(app)
        loadRegions()
    }

    fun loadRegions() {
        viewModelScope.launch {
            _app.update { it.copy(regionsError = null) }
            try {
                val r = Net.regions()
                _app.update { it.copy(regions = r) }
                refresh(force = true)
            } catch (e: Exception) {
                _app.update { it.copy(regionsError = describe(e)) }
                _edition.update { it.copy(loading = false, error = describe(e)) }
            }
        }
    }

    fun setChoice(c: Choice, language: String) {
        val changed = c != prefs.choice || language != prefs.language
        prefs.choice = c
        prefs.language = language
        _app.update { it.copy(choice = c, language = language) }
        if (changed) {
            _edition.update { it.copy(edition = null, filters = emptyMap()) }
            refresh(force = true)
        }
    }

    // ---------------------------------------------------------------- Edition

    /** On start, on resume and on pull-down. Jumps to the newest edition when a new one exists. */
    fun refresh(force: Boolean = false) {
        val now = System.currentTimeMillis()
        if (!force && now - lastRefresh < 5_000) return
        val regions = _app.value.regions ?: return loadRegions()
        val choice = _app.value.choice ?: return
        if (regions.isStale(choice)) return  // the picker takes over (AppUi.mustRepick)
        lastRefresh = now
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            _edition.update { it.copy(loading = true, error = null) }
            val dates = try {
                Net.index().first.dates
            } catch (e: Exception) {
                _edition.update { it.copy(loading = false, error = describe(e)) }
                return@launch
            }
            val cur = _edition.value
            val keep = cur.date != null && cur.date in dates && cur.dates.firstOrNull() == dates.firstOrNull()
            val date = if (keep && cur.edition != null) cur.date!! else dates.firstOrNull()
            _edition.update { it.copy(dates = dates) }
            if (date == null) _edition.update { it.copy(loading = false, edition = null, date = null) }
            else load(date, choice, _app.value.language, regions)
        }
    }

    fun selectDate(date: String) {
        val regions = _app.value.regions ?: return
        val choice = _app.value.choice ?: return
        if (date == _edition.value.date && _edition.value.edition != null) return
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            _edition.update { it.copy(loading = true, error = null) }
            load(date, choice, _app.value.language, regions)
        }
    }

    private suspend fun load(date: String, choice: Choice, lang: String, regions: RegionList) {
        try {
            val e = Net.edition(date, choice, lang, regions)
            // edition or language changed while this was loading
            if (choice != _app.value.choice || lang != _app.value.language) return
            _edition.update { it.copy(loading = false, date = date, edition = e, filters = emptyMap()) }
            // Looking at today's edition: the morning check won't notify about it.
            if (date == LocalDate.now().toString()) prefs.notified = date
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (e: Exception) {
            _edition.update { it.copy(loading = false, error = describe(e)) }
        }
    }

    fun setFilter(section: String, f: StoryFilter) =
        _edition.update { it.copy(filters = it.filters + (section to f)) }

    // ---------------------------------------------------------------- This phone

    fun setTheme(t: String) {
        prefs.theme = t
        _app.update { it.copy(theme = t) }
    }

    fun setNotify(on: Boolean) {
        prefs.notifyOn = on
        _app.update { it.copy(notifyOn = on) }
        MorningCheck.arm(getApplication())
    }

    private fun describe(e: Exception): String = when (e) {
        is HttpError -> e.message!!
        is IOException -> "No connection"
        else -> e.message ?: e.javaClass.simpleName
    }
}
