package io.github.porpused15.editions

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withContext
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

// Read-only: the app only downloads published edition files. No accounts, no tokens.
// TEST HOSTING: the repo's raw files, while editions are test runs. The production host
// replaces BASE before release (GitHub's terms don't cover serving a product).
private const val BASE = "https://raw.githubusercontent.com/Porpused15/news-digest/main/editions/"

class HttpError(val code: Int) : IOException("HTTP $code")

object Net {

    /** (status, body). raw.githubusercontent.com caches for minutes; the query string skips that. */
    private suspend fun get(path: String): Pair<Int, String> = withContext(Dispatchers.IO) {
        val c = URL("$BASE$path?t=${System.currentTimeMillis()}").openConnection() as HttpURLConnection
        try {
            c.connectTimeout = 15_000
            c.readTimeout = 30_000
            c.useCaches = false
            val code = c.responseCode
            val stream = if (code in 200..299) c.inputStream else c.errorStream
            code to (stream?.bufferedReader()?.use { it.readText() } ?: "")
        } finally {
            c.disconnect()
        }
    }

    private suspend fun required(path: String): String {
        val (code, text) = get(path)
        if (code != 200) throw HttpError(code)
        return text
    }

    suspend fun index(): EditionIndex = json.decodeFromString(required("index.json"))

    suspend fun regions(): RegionList = json.decodeFromString(required("regions.json"))

    /** null when that level has no file for the day (nothing there). */
    suspend fun level(date: String, id: String): LevelFile? {
        val (code, text) = get("$date/$id.json")
        return when (code) {
            200 -> json.decodeFromString(text)
            404 -> null
            else -> throw HttpError(code)
        }
    }

    /** The reader's edition for a day: its level files fetched together. A level that fails
     *  shows as a failed tab; only if every level fails does the whole edition fail. */
    suspend fun edition(date: String, choice: Choice, regions: RegionList): Edition = coroutineScope {
        val levels = levelsFor(choice, regions)
        val results = levels.map { l -> async { l.id to runCatching { level(date, l.id) } } }.awaitAll()
        results.firstOrNull()?.second?.exceptionOrNull()
            ?.takeIf { results.all { it.second.isFailure } }?.let { throw it }
        val files = results.filter { it.second.isSuccess }.associate { it.first to it.second.getOrNull() }
        editionOf(date, levels, files)
    }
}
