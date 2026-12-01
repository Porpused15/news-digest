package io.github.porpused15.newsdigest

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

// Digest files written by news_digest.py (digests/<date>.json, digests/index.json).
// Format 3 has levels, authors, angles and merged wire copies; format 2 (Nov 2-5) has none.

@Serializable
data class DigestIndex(val dates: List<String> = emptyList())

@Serializable
data class Article(
    val outlet: String,
    val title: String,
    val link: String,
    val author: String? = null,
    val angle: String? = null,
    @SerialName("also_in") val alsoIn: List<String> = emptyList(),
    /** The picture the outlet's feed supplies for this article (loaded from the outlet). */
    val image: String? = null,
    @SerialName("image_credit") val imageCredit: String? = null,
) {
    /** A merged wire copy counts for every outlet that ran it. */
    val outlets: List<String> get() = listOf(outlet) + alsoIn

    /** "Outlet · Author (also in X, Y)", as in the email. */
    val byline: String
        get() = buildString {
            append(outlet)
            if (!author.isNullOrBlank()) append(" · ").append(author)
            if (alsoIn.isNotEmpty()) append(" (also in ").append(alsoIn.joinToString(", ")).append(")")
        }
}

@Serializable
data class Story(
    val headline: String,
    val summary: String,
    val topic: String = "",
    val level: String? = null,
    val articles: List<Article> = emptyList(),
)

/** A story's picture: the first of its articles whose feed supplied one. */
val Story.picture: Article? get() = articles.firstOrNull { !it.image.isNullOrBlank() }

@Serializable
data class Digest(
    val format: Int = 1,
    val date: String,
    val scanned: Int = 0,
    @SerialName("level_order") val levelOrder: List<String> = emptyList(),
    @SerialName("topic_order") val topicOrder: List<String> = emptyList(),
    @SerialName("outlet_order") val outletOrder: List<String> = emptyList(),
    @SerialName("scanned_by_outlet") val scannedByOutlet: Map<String, Int> = emptyMap(),
    val errors: List<String> = emptyList(),
    val stories: List<Story> = emptyList(),
)

val json = Json { ignoreUnknownKeys = true; coerceInputValues = true; explicitNulls = false }

// ------------------------------------------------------------------ Sections and filters

/** One tab: a level of coverage (or "All" for digests from before levels existed). */
data class Section(val key: String, val label: String, val stories: List<Story>)

private val SHORT_LABELS = mapOf("National" to "Canada", "Greater Toronto Area" to "GTA")

fun sectionsOf(d: Digest): List<Section> {
    if (d.levelOrder.isEmpty()) return listOf(Section("All", "All", d.stories))
    // Every level keeps its tab even when empty, so tab positions never move.
    val known = d.levelOrder.toSet()
    return d.levelOrder.mapIndexed { i, level ->
        val stories = d.stories.filter { s ->
            s.level == level || (i == 0 && s.level !in known)  // unknown level: show, don't drop
        }
        Section(level, SHORT_LABELS[level] ?: level, stories)
    }
}

/** What a tab's list is narrowed to. */
sealed interface StoryFilter {
    data object All : StoryFilter
    data class Topic(val name: String) : StoryFilter
    data class Outlet(val name: String) : StoryFilter
}

val StoryFilter.label: String
    get() = when (this) {
        StoryFilter.All -> "All stories"
        is StoryFilter.Topic -> name
        is StoryFilter.Outlet -> name
    }

/** Topics and outlets present in a section, in the digest's own order. */
fun filterChoices(d: Digest, s: Section): Pair<List<String>, List<String>> {
    val topics = s.stories.map { it.topic }.toSet()
    val outlets = s.stories.flatMap { st -> st.articles.flatMap { it.outlets } }.toSet()
    val topicOrder = d.topicOrder.filter { it in topics } + (topics - d.topicOrder.toSet()).sorted()
    val outletOrder = d.outletOrder.filter { it in outlets } + (outlets - d.outletOrder.toSet()).sorted()
    return topicOrder.filter { it.isNotBlank() } to outletOrder
}

fun applyFilter(stories: List<Story>, f: StoryFilter): List<Story> = when (f) {
    StoryFilter.All -> stories
    is StoryFilter.Topic -> stories.filter { it.topic == f.name }
    // Outlet: only that outlet's articles under each story it covered.
    is StoryFilter.Outlet -> stories.mapNotNull { s ->
        val arts = s.articles.filter { f.name in it.outlets }
        if (arts.isEmpty()) null else s.copy(articles = arts)
    }
}

/** Per-outlet "scanned / picked" for the digest info sheet. */
fun outletStats(d: Digest): List<Triple<String, Int, Int>> {
    val picked = mutableMapOf<String, Int>()
    for (s in d.stories) for (a in s.articles) for (o in a.outlets) picked[o] = (picked[o] ?: 0) + 1
    return d.scannedByOutlet.map { (o, n) -> Triple(o, n, picked[o] ?: 0) }
}

// ---------------------------------------------------------------------------- Dates

private val SHORT_DATE = DateTimeFormatter.ofPattern("EEE, MMM d", Locale.CANADA)
private val LONG_DATE = DateTimeFormatter.ofPattern("EEEE, MMMM d", Locale.CANADA)

fun shortDate(iso: String): String = runCatching { LocalDate.parse(iso).format(SHORT_DATE) }.getOrDefault(iso)
fun longDate(iso: String): String = runCatching { LocalDate.parse(iso).format(LONG_DATE) }.getOrDefault(iso)

fun hourLabel(h: Int): String = "${if (h % 12 == 0) 12 else h % 12}:00 ${if (h < 12) "AM" else "PM"}"
