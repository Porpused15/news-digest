package io.github.porpused15.newsdigest

import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

// config.json in news-digest-config. The app edits the fields below and writes everything
// else back untouched (unknown keys and the order of the feeds survive a save).

val LANGUAGES = listOf("English", "French")
val LOOKBACKS = listOf(24, 48, 72)
val EMAIL_GROUPINGS = listOf("level", "newspaper", "topic")

data class Source(val name: String, val urls: List<String>)

data class Settings(
    val sendHour: Int = 6,
    val language: String = "English",
    val lookbackHours: Int = 24,
    val emailEnabled: Boolean = true,
    val emailGroupBy: String = "level",
    val sources: List<Source> = emptyList(),
)

/** Read with the same guards as the server (bad values fall back to defaults). */
fun settingsFrom(cfg: JsonObject): Settings {
    fun int(k: String) = (cfg[k] as? JsonPrimitive)?.intOrNull
    fun str(k: String) = (cfg[k] as? JsonPrimitive)?.takeIf { it.isString }?.content
    val feeds = (cfg["feeds"] as? JsonObject).orEmpty().mapNotNull { (name, v) ->
        val urls = runCatching { v.jsonArray.map { it.jsonPrimitive.content } }.getOrNull()
        urls?.let { Source(name, it) }
    }
    return Settings(
        sendHour = int("send_hour")?.takeIf { it in 0..23 } ?: 6,
        language = str("summary_language")?.takeIf { it in LANGUAGES } ?: "English",
        lookbackHours = int("lookback_hours")?.takeIf { it in LOOKBACKS } ?: 24,
        emailEnabled = (cfg["email_enabled"] as? JsonPrimitive)?.booleanOrNull ?: true,
        emailGroupBy = str("email_group_by")?.takeIf { it in EMAIL_GROUPINGS } ?: "level",
        sources = feeds,
    )
}

/** The original config with the edited fields replaced, in their original positions. */
fun mergeSettings(original: JsonObject, s: Settings): JsonObject {
    val edited: Map<String, JsonElement> = mapOf(
        "send_hour" to JsonPrimitive(s.sendHour),
        "summary_language" to JsonPrimitive(s.language),
        "lookback_hours" to JsonPrimitive(s.lookbackHours),
        "email_enabled" to JsonPrimitive(s.emailEnabled),
        "email_group_by" to JsonPrimitive(s.emailGroupBy),
        "feeds" to JsonObject(s.sources.associate { src ->
            src.name to JsonArray(src.urls.map { JsonPrimitive(it) })
        }),
    )
    val out = LinkedHashMap<String, JsonElement>()
    for ((k, v) in original) out[k] = edited[k] ?: v
    for ((k, v) in edited) if (k !in out) out[k] = v
    return JsonObject(out)
}

@OptIn(ExperimentalSerializationApi::class)
private val pretty = Json { prettyPrint = true; prettyPrintIndent = "  " }

fun configText(cfg: JsonObject): String = pretty.encodeToString(JsonObject.serializer(), cfg) + "\n"

fun parseConfig(text: String): JsonObject = Json.parseToJsonElement(text).jsonObject

/** Feed URLs from the editor: one per line (or space-separated), http(s) only. */
fun parseUrls(text: String): List<String> =
    text.split(Regex("\\s+")).filter { it.startsWith("https://") || it.startsWith("http://") }

/** Add or replace a source, keeping its position when renamed. */
fun upsertSource(list: List<Source>, editing: String?, src: Source): List<Source> {
    val out = mutableListOf<Source>()
    var placed = false
    for (s in list) {
        when {
            s.name == editing -> { out += src; placed = true }
            s.name != src.name -> out += s
        }
    }
    if (!placed) out += src
    return out
}
