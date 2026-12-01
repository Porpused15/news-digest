package io.github.porpused15.newsdigest

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.Base64

// Digests: read-only from the public main repo, no token.
// Settings and "Run now": the separate settings repo, the only one the app's token can reach
// (it deliberately has no access to news-digest, whose code runs with the digest's secrets).
private const val OWNER = "Porpused15"
private const val BRANCH = "main"
private const val RAW = "https://raw.githubusercontent.com/$OWNER/news-digest/$BRANCH/"
private const val CFG_RAW = "https://raw.githubusercontent.com/$OWNER/news-digest-config/$BRANCH/"
private const val API = "https://api.github.com/repos/$OWNER/news-digest-config"
private const val WORKFLOW = "send-now.yml"  // relay that starts the digest run in news-digest

class HttpError(val code: Int, message: String) : IOException(message)

/** The token was refused (401): expired, revoked or mistyped. */
class TokenInvalid : IOException("token expired or invalid")

/** The token works but can't reach news-digest-config (403/404). */
class TokenNoAccess(code: Int) : IOException("token lacks access to news-digest-config (HTTP $code)")

object Net {

    private suspend fun request(
        url: String, method: String = "GET", token: String? = null, body: String? = null,
    ): Pair<Int, String> = withContext(Dispatchers.IO) {
        val c = URL(url).openConnection() as HttpURLConnection
        try {
            c.requestMethod = method
            c.connectTimeout = 15_000
            c.readTimeout = 30_000
            c.useCaches = false
            if (token != null) {
                c.setRequestProperty("Accept", "application/vnd.github+json")
                c.setRequestProperty("Authorization", "Bearer $token")
                c.setRequestProperty("X-GitHub-Api-Version", "2022-11-28")
            }
            if (body != null) {
                c.doOutput = true
                c.setRequestProperty("Content-Type", "application/json")
                c.outputStream.use { it.write(body.toByteArray()) }
            }
            val code = c.responseCode
            val stream = if (code in 200..299) c.inputStream else c.errorStream
            code to (stream?.bufferedReader()?.use { it.readText() } ?: "")
        } finally {
            c.disconnect()
        }
    }

    /** raw.githubusercontent.com caches for minutes; the query string skips that. */
    private suspend fun raw(base: String, path: String): String {
        val (code, text) = request("$base$path?t=${System.currentTimeMillis()}")
        if (code != 200) throw HttpError(code, "HTTP $code")
        return text
    }

    suspend fun index(): DigestIndex = json.decodeFromString(raw(RAW, "digests/index.json"))

    suspend fun digest(date: String): Digest = json.decodeFromString(raw(RAW, "digests/$date.json"))

    // --------------------------------------------------------------- GitHub API

    private suspend fun gh(method: String, path: String, token: String, body: JsonObject? = null): String {
        val (code, text) = request(if (path.isEmpty()) API else "$API/$path", method, token, body?.toString())
        return when {
            code == 401 -> throw TokenInvalid()
            code == 403 || code == 404 -> throw TokenNoAccess(code)
            code !in 200..299 -> throw HttpError(code, "HTTP $code ${text.take(120)}")
            else -> text
        }
    }

    /** Succeeds if the token can see news-digest-config. */
    suspend fun checkToken(token: String) { gh("GET", "", token) }

    /** With a token, read through the API (always current); otherwise the public file. */
    suspend fun loadConfig(token: String?): JsonObject =
        if (token.isNullOrBlank()) parseConfig(raw(CFG_RAW, "config.json"))
        else contents(token).second

    private suspend fun contents(token: String): Pair<String, JsonObject> {
        val j = json.parseToJsonElement(gh("GET", "contents/config.json?ref=$BRANCH", token)).jsonObject
        val sha = j["sha"]!!.jsonPrimitive.content
        val b64 = j["content"]!!.jsonPrimitive.content.replace(Regex("\\s"), "")
        return sha to parseConfig(String(Base64.getDecoder().decode(b64), Charsets.UTF_8))
    }

    suspend fun saveConfig(token: String, cfg: JsonObject) {
        val (sha, _) = contents(token)
        val body = buildJsonObject {
            put("message", "Update settings from app")
            put("content", Base64.getEncoder().encodeToString(configText(cfg).toByteArray(Charsets.UTF_8)))
            put("sha", sha)
            put("branch", BRANCH)
        }
        gh("PUT", "contents/config.json", token, body)
    }

    suspend fun runNow(token: String) {
        gh("POST", "actions/workflows/$WORKFLOW/dispatches", token,
            JsonObject(mapOf("ref" to JsonPrimitive(BRANCH))))
    }
}
