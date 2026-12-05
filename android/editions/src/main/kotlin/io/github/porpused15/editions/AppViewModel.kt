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
    /** Each country's list of provinces/states and regions, once loaded. */
    val regions: Map<Country, RegionList> = emptyMap(),
    val regionsError: String? = null,
    /** null until the reader has picked an edition (first launch). */
    val choice: Choice? = null,
    val language: String = "en",
    val theme: String = "System",
    val notifyOn: Boolean = true,
) {
    /** The chosen country's list (null while it loads). */
    val chosenRegions: RegionList? get() = choice?.let { regions[it.country] }

    /** The saved edition isn't in the published list any more: ask again. */
    val mustRepick: Boolean get() = choice != null && chosenRegions?.isStale(choice) == true
}

class AppViewModel(app: Application) : AndroidViewModel(app) {
    private val prefs = Prefs(app)

    private val _app = MutableStateFlow(
        AppUi(choice = prefs.choice, language = prefs.language, theme = prefs.theme, notifyOn = prefs.notifyOn))
    val app: StateFlow<AppUi> = _app

    private val _edition = MutableStateFlow(EditionUi())
    val edition: StateFlow<EditionUi> = _edition

    private val triageStore = TriageStore(app)
    private val _triage = MutableStateFlow(triageStore.load().pruned(LocalDate.now()))
    private val writer = kotlinx.coroutines.Dispatchers.IO.limitedParallelism(1)
    /** Read later and not interested (swipes), kept on the phone. */
    val triage: StateFlow<Triage> = _triage

    private var lastRefresh = 0L
    /** The edition load in flight; a newer one (other date or edition) cancels it. */
    private var loadJob: Job? = null

    init {
        Net.init(app)
        loadRegions(prefs.choice?.country ?: Country.default)
    }

    /** A country's list; once it's the chosen country's, the edition loads. */
    fun loadRegions(country: Country) {
        viewModelScope.launch {
            _app.update { it.copy(regionsError = null) }
            try {
                val r = Net.regions(country)
                _app.update { it.copy(regions = it.regions + (country to r)) }
                if (country == _app.value.choice?.country) refresh(force = true)
            } catch (e: Exception) {
                _app.update { it.copy(regionsError = describe(e)) }
                if (country == _app.value.choice?.country) _edition.update { it.copy(loading = false, error = describe(e)) }
            }
        }
    }

    fun setChoice(c: Choice, language: String) {
        // a language the country doesn't publish in falls back to English
        val lang = language.takeIf { l -> c.country.languages.any { it.first == l } } ?: "en"
        val changed = c != prefs.choice || lang != prefs.language
        prefs.choice = c
        prefs.language = lang
        _app.update { it.copy(choice = c, language = lang) }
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
        val choice = _app.value.choice ?: return
        val regions = _app.value.regions[choice.country] ?: return loadRegions(choice.country)
        if (regions.isStale(choice)) return  // the picker takes over (AppUi.mustRepick)
        lastRefresh = now
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            _edition.update { it.copy(loading = true, error = null) }
            val dates = try {
                Net.index(choice.country).first.dates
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
        val choice = _app.value.choice ?: return
        val regions = _app.value.regions[choice.country] ?: return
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

    // ---------------------------------------------------------------- Search

    private val _searchDays = MutableStateFlow<List<Edition>?>(null)
    /** The reader's editions saved on the phone (null while they load). */
    val searchDays: StateFlow<List<Edition>?> = _searchDays

    /** When search opens: read the saved days again (today's may have arrived since). */
    fun loadSearch() {
        val c = _app.value.choice ?: return
        val r = _app.value.regions[c.country] ?: return
        val lang = _app.value.language
        viewModelScope.launch { _searchDays.value = runCatching { Net.savedEditions(c, lang, r) }.getOrDefault(emptyList()) }
    }

    // ---------------------------------------------------------------- Swipes

    /** Applies [change] and returns the state before it, for Undo. */
    fun triage(change: (Triage) -> Triage): Triage {
        val before = _triage.value
        setTriage(change(before))
        return before
    }

    fun restore(t: Triage) = setTriage(t)

    private fun setTriage(t: Triage) {
        _triage.value = t
        viewModelScope.launch(writer) { triageStore.save(t) }  // one at a time, in order
    }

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
