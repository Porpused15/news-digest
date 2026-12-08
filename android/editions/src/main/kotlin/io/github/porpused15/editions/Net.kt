package io.github.porpused15.editions

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException
import java.util.concurrent.TimeUnit
import okhttp3.OkHttpClient
import okhttp3.Request

// Read-only: the app only downloads published edition files. No accounts, no tokens.
// TEST HOSTING: the repo's raw files, while editions are test runs. The production host
// replaces BASE before release (GitHub's terms don't cover serving a product).
private const val BASE = "https://raw.githubusercontent.com/Porpused15/news-digest/main/"
private const val KEEP_DAYS = 7

class HttpError(val code: Int) : IOException("HTTP $code")

/** A file's text, and whether it came from the phone's saved copy (no connection). */
private data class Body(val code: Int, val text: String, val saved: Boolean)

/** Folders and file names of the published editions: letters, digits, dot, dash, underscore. */
fun safePath(path: String): Boolean =
    path.split('/').all { it.isNotEmpty() && it != "." && it != ".." && it.all { c -> c.isLetterOrDigit() || c in "._-" } }

object Net {
    /** Saved copies of everything downloaded, for reading offline. Set by [init]. */
    private var store: File? = null

    fun init(context: Context) {
        if (store == null) store = File(context.applicationContext.filesDir, "saved").apply { mkdirs() }
    }

    /** One OkHttp client for the app (connection reuse, HTTP/2: a day's files load together). */
    private val http = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build()

    /**
     * Download, saving each file as it arrives; with no connection, the saved copy if there is
     * one. raw.githubusercontent.com's CDN caches for minutes; the query string skips that.
     */
    private suspend fun get(path: String): Body = withContext(Dispatchers.IO) {
        // Parts of the path (dates, region ids) come from downloaded lists: only plain names,
        // so a bad list can't make the saved copy land outside the store.
        if (!safePath(path)) throw IOException("unexpected path $path")
        val saved = store?.let { File(it, path) }
        try {
            val req = Request.Builder().url("$BASE$path?t=${System.currentTimeMillis()}").build()
            http.newCall(req).execute().use { r ->
                val text = r.body?.string().orEmpty()
                if (r.code == 200 && saved != null) {
                    saved.parentFile?.mkdirs()
                    saved.writeText(text)
                }
                Body(r.code, text, saved = false)
            }
        } catch (e: IOException) {
            if (saved != null && saved.isFile) Body(200, saved.readText(), saved = true) else throw e
        }
    }

    private suspend fun required(path: String): Body {
        val b = get(path)
        if (b.code != 200) throw HttpError(b.code)
        return b
    }

    /** A country's dates, newest first, and whether this is the saved list (offline). */
    suspend fun index(country: Country): Pair<EditionIndex, Boolean> {
        val b = required("${country.folder}index.json")
        prune(country)
        return json.decodeFromString<EditionIndex>(b.text) to b.saved
    }

    suspend fun regions(country: Country): RegionList =
        json.decodeFromString(required("${country.regionsFolder}regions.json").text)

    /** null when that level has no file for the day (not published). */
    private suspend fun level(country: Country, date: String, lang: String, id: String): Pair<LevelFile?, Boolean> {
        val b = get("${country.folder}$date/$lang/$id.json")
        return when (b.code) {
            200 -> json.decodeFromString<LevelFile>(b.text) to b.saved
            404 -> null to false
            else -> throw HttpError(b.code)
        }
    }

    /** The reader's edition for a day: its level files fetched together, each from its country's
     *  folder. A level that fails shows as a failed tab; only if every level fails does the
     *  whole edition fail. */
    suspend fun edition(date: String, levels: List<Level>, lang: String): Edition = coroutineScope {
        val results = levels.map { l ->
            async { l.key to runCatching { level(l.country, date, l.country.lang(lang), l.id) } }
        }.awaitAll()
        results.firstOrNull()?.second?.exceptionOrNull()
            ?.takeIf { results.all { it.second.isFailure } }?.let { throw it }
        val ok = results.filter { it.second.isSuccess }.map { it.first to it.second.getOrThrow() }
        editionOf(date, levels, ok.associate { it.first to it.second.first })
            .copy(saved = ok.any { it.second.second })
    }

    /**
     * The reader's edition for every day saved on the phone (for search): only what's there, no
     * downloads. A day without any of the reader's files is left out.
     */
    suspend fun savedEditions(levels: List<Level>, lang: String): List<Edition> =
        withContext(Dispatchers.IO) {
            val root = store ?: return@withContext emptyList()
            val day = Regex("\\d{4}-\\d{2}-\\d{2}")
            val dates = levels.map { it.country }.distinct().flatMap { c ->
                File(root, c.folder).listFiles { f -> f.isDirectory && f.name.matches(day) }.orEmpty().map { it.name }
            }.distinct()
            dates.mapNotNull { date ->
                val files = levels.mapNotNull { l ->
                    val f = File(root, "${l.country.folder}$date/${l.country.lang(lang)}/${l.id}.json")
                    if (!f.isFile) null
                    else runCatching { l.key to json.decodeFromString<LevelFile>(f.readText()) }.getOrNull()
                }.toMap()
                if (files.isEmpty()) null else editionOf(date, levels.filter { it.key in files }, files)
            }
        }

    /** A country's saved days older than its newest KEEP_DAYS go. */
    private fun prune(country: Country) {
        val dir = store?.let { File(it, country.folder) } ?: return
        val days = dir.listFiles { f -> f.isDirectory && f.name.matches(Regex("\\d{4}-\\d{2}-\\d{2}")) }
            ?.sortedByDescending { it.name }.orEmpty()
        days.drop(KEEP_DAYS).forEach { it.deleteRecursively() }
    }
}
