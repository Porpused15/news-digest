package io.github.porpused15.editions

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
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
    /** The followed editions in tab order; null until the reader has picked (first launch). */
    val followed: List<Followed>? = null,
    val language: String = "en",
    val theme: String = "System",
    val notifyOn: Boolean = true,
) {
    /** Countries the reader follows something in. */
    val countries: List<Country> get() = followed.orEmpty().map { it.country }.distinct()

    /** The tabs, once every followed country's list is loaded. */
    val levels: List<Level>? get() = followed?.takeIf { countries.all { it in regions } }?.let { levelsFor(it, regions) }

    /** A followed edition isn't in its country's published list any more: ask again. */
    val mustRepick: Boolean
        get() = followed.orEmpty().any { f -> regions[f.country]?.has(f) == false }
}

class AppViewModel(app: Application) : AndroidViewModel(app) {
    private val prefs = Prefs(app)

    private val _app = MutableStateFlow(
        AppUi(followed = prefs.followed, language = prefs.language, theme = prefs.theme, notifyOn = prefs.notifyOn))
    val app: StateFlow<AppUi> = _app

    private val _edition = MutableStateFlow(EditionUi())
    val edition: StateFlow<EditionUi> = _edition

    private val store = app.triageStore
    private val _triage = MutableStateFlow(Triage())
    /** Read later and not interested (swipes), kept on the phone. */
    val triage: StateFlow<Triage> = _triage

    private var lastRefresh = 0L
    /** The edition load in flight; a newer one (other date or edition) cancels it. */
    private var loadJob: Job? = null

    init {
        Net.init(app)
        viewModelScope.launch {
            val saved = store.data.first().pruned(LocalDate.now())
            _triage.update { now -> if (now == Triage()) saved else now }  // a swipe in the first moment wins
        }
        val countries = _app.value.countries.ifEmpty { listOf(Country.default) }
        countries.forEach(::loadRegions)
    }

    /** A country's list; once every followed country's list is in, the edition loads. */
    fun loadRegions(country: Country) {
        viewModelScope.launch {
            _app.update { it.copy(regionsError = null) }
            try {
                val r = Net.regions(country)
                _app.update { it.copy(regions = it.regions + (country to r)) }
                if (country in _app.value.countries) {
                    dropFileless()
                    refresh(force = true)
                }
            } catch (e: Exception) {
                _app.update { it.copy(regionsError = describe(e)) }
                if (country in _app.value.countries) _edition.update { it.copy(loading = false, error = describe(e)) }
            }
        }
    }

    /** A region that is its whole province (from an older app's choice) has no tab: drop it. */
    private fun dropFileless() {
        val a = _app.value
        val f = a.followed ?: return
        val kept = f.filter { a.regions[it.country]?.noFile(it) != true }
        if (kept.size != f.size) { prefs.followed = kept; _app.update { it.copy(followed = kept) } }
    }

    /** From the picker: the editions to follow, in tab order, and the summary language. */
    fun setFollowed(f: List<Followed>, language: String) {
        val changed = f != prefs.followed || language != prefs.language
        prefs.followed = f
        prefs.language = language
        _app.update { it.copy(followed = f, language = language) }
        f.map { it.country }.distinct().filter { it !in _app.value.regions }.forEach(::loadRegions)
        if (changed) {
            _edition.update { it.copy(edition = null, filters = emptyMap()) }
            refresh(force = true)
        }
    }

    /** A tab moved one place left (-1) or right (+1). */
    fun move(key: String, by: Int) = reorder { f ->
        val i = f.indexOfFirst { it.key == key }
        val j = i + by
        if (i < 0 || j !in f.indices) f else f.toMutableList().apply { add(j, removeAt(i)) }
    }

    /** A tab removed (the last one stays: there's always something to read). */
    fun unfollow(key: String) = reorder { f -> f.filter { it.key != key }.ifEmpty { f } }

    /** Tabs moved or removed: the loaded day is rearranged, nothing is downloaded again. */
    private fun reorder(change: (List<Followed>) -> List<Followed>) {
        val f = _app.value.followed ?: return
        val g = change(f)
        if (g == f) return
        prefs.followed = g
        _app.update { it.copy(followed = g) }
        val levels = _app.value.levels ?: return
        _edition.update { ui -> ui.copy(edition = ui.edition?.reshaped(levels)) }
    }

    // ---------------------------------------------------------------- Edition

    /** On start, on resume and on pull-down. Jumps to the newest edition when a new one exists. */
    fun refresh(force: Boolean = false) {
        val now = System.currentTimeMillis()
        if (!force && now - lastRefresh < 5_000) return
        val a = _app.value
        if (a.followed == null || a.mustRepick) return  // first launch, or the picker takes over
        val levels = a.levels ?: return a.countries.filter { it !in a.regions }.forEach(::loadRegions)
        lastRefresh = now
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            _edition.update { it.copy(loading = true, error = null) }
            // every date any followed country has (one country may not have published that day)
            val indexes = a.countries.map { c -> runCatching { Net.index(c).first.dates } }
            if (indexes.all { it.isFailure }) {
                val err = indexes.firstNotNullOf { it.exceptionOrNull() }
                _edition.update { it.copy(loading = false, error = describe(err as? Exception ?: IOException(err))) }
                return@launch
            }
            val dates = indexes.flatMap { it.getOrDefault(emptyList()) }.distinct().sortedDescending()
            val cur = _edition.value
            val keep = cur.date != null && cur.date in dates && cur.dates.firstOrNull() == dates.firstOrNull()
            val date = if (keep && cur.edition != null) cur.date!! else dates.firstOrNull()
            _edition.update { it.copy(dates = dates) }
            if (date == null) _edition.update { it.copy(loading = false, edition = null, date = null) }
            else load(date, levels, a.language)
        }
    }

    fun selectDate(date: String) {
        val levels = _app.value.levels ?: return
        if (date == _edition.value.date && _edition.value.edition != null) return
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            _edition.update { it.copy(loading = true, error = null) }
            load(date, levels, _app.value.language)
        }
    }

    private suspend fun load(date: String, levels: List<Level>, lang: String) {
        try {
            val e = Net.edition(date, levels, lang)
            // editions or language changed while this was loading
            if (levels.map { it.key } != _app.value.levels?.map { it.key } || lang != _app.value.language) return
            _edition.update { it.copy(loading = false, date = date, edition = e.reshaped(_app.value.levels!!), filters = emptyMap()) }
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
        val levels = _app.value.levels ?: return
        val lang = _app.value.language
        viewModelScope.launch { _searchDays.value = runCatching { Net.savedEditions(levels, lang) }.getOrDefault(emptyList()) }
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
        viewModelScope.launch { store.updateData { t } }  // DataStore applies writes in order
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
