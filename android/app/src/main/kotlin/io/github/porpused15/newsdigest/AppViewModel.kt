package io.github.porpused15.newsdigest

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import java.io.IOException
import java.time.LocalDate

data class DigestUi(
    val loading: Boolean = true,
    val error: String? = null,
    val dates: List<String> = emptyList(),
    val date: String? = null,
    val digest: Digest? = null,
    /** Filter per tab (section key). */
    val filters: Map<String, StoryFilter> = emptyMap(),
)

enum class TokenStatus { None, Checking, Working, Invalid, NoAccess, Offline }

data class SettingsUi(
    val theme: String = "System",
    val notifyOn: Boolean = true,
    val loading: Boolean = false,
    val error: String? = null,
    val saved: Settings? = null,
    val edit: Settings? = null,
    val saving: Boolean = false,
    val hasToken: Boolean = false,
    val tokenStatus: TokenStatus = TokenStatus.None,
) {
    val dirty: Boolean get() = edit != null && edit != saved
}

class AppViewModel(app: Application) : AndroidViewModel(app) {
    private val prefs = Prefs(app)

    private val _digest = MutableStateFlow(DigestUi())
    val digest: StateFlow<DigestUi> = _digest

    private val _settings = MutableStateFlow(
        SettingsUi(theme = prefs.theme, notifyOn = prefs.notifyOn, hasToken = prefs.token.isNotEmpty()))
    val settings: StateFlow<SettingsUi> = _settings

    private val _messages = Channel<String>(Channel.BUFFERED)
    val messages = _messages.receiveAsFlow()

    private var originalConfig: JsonObject? = null
    private var lastRefresh = 0L
    private var lastRun = 0L

    init {
        refresh(force = true)
        checkToken()
    }

    private fun say(msg: String) { _messages.trySend(msg) }

    // ------------------------------------------------------------------ Digest

    /** On start, on resume and on pull-down. Jumps to the newest digest when a new one exists. */
    fun refresh(force: Boolean = false) {
        val now = System.currentTimeMillis()
        if (!force && now - lastRefresh < 5_000) return
        lastRefresh = now
        viewModelScope.launch {
            _digest.update { it.copy(loading = true, error = null) }
            val dates = try {
                Net.index().dates
            } catch (e: Exception) {
                _digest.update { it.copy(loading = false, error = describe(e)) }
                return@launch
            }
            val cur = _digest.value
            val keep = cur.date != null && cur.date in dates && cur.dates.firstOrNull() == dates.firstOrNull()
            val date = if (keep) cur.date!! else dates.firstOrNull()
            _digest.update { it.copy(dates = dates) }
            if (date == null) _digest.update { it.copy(loading = false, digest = null, date = null) }
            else load(date)
        }
    }

    fun selectDate(date: String) {
        if (date == _digest.value.date && _digest.value.digest != null) return
        viewModelScope.launch {
            _digest.update { it.copy(loading = true, error = null) }
            load(date)
        }
    }

    private suspend fun load(date: String) {
        try {
            val d = Net.digest(date)
            _digest.update { it.copy(loading = false, date = date, digest = d, filters = emptyMap()) }
            // Looking at today's digest: the morning check won't notify about it.
            if (date == LocalDate.now().toString()) prefs.notified = date
        } catch (e: Exception) {
            _digest.update { it.copy(loading = false, error = describe(e)) }
        }
    }

    fun setFilter(section: String, f: StoryFilter) =
        _digest.update { it.copy(filters = it.filters + (section to f)) }

    // ---------------------------------------------------------------- This phone

    fun setTheme(t: String) {
        prefs.theme = t
        _settings.update { it.copy(theme = t) }
    }

    fun setNotify(on: Boolean) {
        prefs.notifyOn = on
        _settings.update { it.copy(notifyOn = on) }
        MorningCheck.arm(getApplication())
    }

    // ------------------------------------------------------------- Server config

    fun loadConfig() {
        if (_settings.value.loading) return
        viewModelScope.launch {
            _settings.update { it.copy(loading = true, error = null) }
            try {
                val cfg = Net.loadConfig(prefs.token.ifEmpty { null })
                originalConfig = cfg
                val s = settingsFrom(cfg)
                _settings.update { it.copy(loading = false, saved = s, edit = s) }
            } catch (e: Exception) {
                _settings.update { it.copy(loading = false, error = describe(e)) }
            }
        }
    }

    fun edit(change: (Settings) -> Settings) =
        _settings.update { s -> s.edit?.let { s.copy(edit = change(it)) } ?: s }

    fun discardEdits() = _settings.update { it.copy(edit = it.saved) }

    fun save() {
        val s = _settings.value
        val edit = s.edit ?: return
        val original = originalConfig ?: return
        if (s.saving) return
        if (prefs.token.isEmpty()) return say("Add a GitHub token first")
        viewModelScope.launch {
            _settings.update { it.copy(saving = true) }
            try {
                val merged = mergeSettings(original, edit)
                Net.saveConfig(prefs.token, merged)
                originalConfig = merged
                _settings.update { it.copy(saving = false, saved = edit) }
                say("Settings saved")
            } catch (e: Exception) {
                _settings.update { it.copy(saving = false) }
                say("Save failed: ${describe(e)}")
            }
        }
    }

    /** Starts the digest run now (and its email). Repeats within 30 s are ignored. */
    fun runNow() {
        if (System.currentTimeMillis() - lastRun < 30_000) return say("Already started")
        if (prefs.token.isEmpty()) return say("Add a GitHub token first")
        lastRun = System.currentTimeMillis()
        viewModelScope.launch {
            try {
                Net.runNow(prefs.token)
                say("Started. The new digest appears in a few minutes.")
            } catch (e: Exception) {
                lastRun = 0
                say("Couldn't start: ${describe(e)}")
            }
        }
    }

    // ------------------------------------------------------------------- Token

    fun setToken(t: String) {
        val token = t.trim()
        if (token == prefs.token) return checkToken()
        prefs.token = token
        _settings.update { it.copy(hasToken = token.isNotEmpty()) }
        checkToken(reloadConfig = true)
    }

    private fun checkToken(reloadConfig: Boolean = false) {
        val token = prefs.token
        if (token.isEmpty()) return _settings.update { it.copy(tokenStatus = TokenStatus.None) }
        viewModelScope.launch {
            _settings.update { it.copy(tokenStatus = TokenStatus.Checking) }
            val status = try {
                Net.checkToken(token)
                TokenStatus.Working
            } catch (e: TokenInvalid) {
                TokenStatus.Invalid
            } catch (e: TokenNoAccess) {
                TokenStatus.NoAccess
            } catch (e: Exception) {
                TokenStatus.Offline
            }
            _settings.update { it.copy(tokenStatus = status) }
            if (status == TokenStatus.Working && reloadConfig) loadConfig()
        }
    }

    private fun describe(e: Exception): String = when (e) {
        is TokenInvalid, is TokenNoAccess -> e.message!!
        is HttpError -> e.message!!
        is IOException -> "No connection"
        else -> e.message ?: e.javaClass.simpleName
    }
}
