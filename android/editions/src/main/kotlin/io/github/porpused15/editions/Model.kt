package io.github.porpused15.editions

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

// Edition files (editions_run.py), one folder per country (docs/editions.md):
//   <folder>index.json                 dates, newest first
//   <folder>regions.json               provinces/states and regions to choose from
//   <folder><date>/<lang>/<id>.json    one level's stories; id = international | canada or us |
//                                      province/state code in lower case | region id
// A reader's edition is four of those files (three where the region is the whole province).
// A file that isn't there means that level wasn't published that day.

/** A country's editions: where its files are and what its levels are called. */
enum class Country(
    val code: String,
    val title: String,
    /** The national tab. */
    val tab: String,
    /** The national level's file id. */
    val nationalId: String,
    val folder: String,
    val languages: List<Pair<String, String>>,
    val stateWord: String,
    val regionWord: String,
    val blurb: String,
) {
    CA("ca", "Canada", "Canada", "canada", "editions/", listOf("en" to "English", "fr" to "Français"),
        "Province or territory", "Region", "International and Canada news, plus your province and your region."),
    US("us", "United States", "U.S.", "us", "editions-us/", listOf("en" to "English"),
        "State", "Metro area", "International and U.S. news, plus your state and your metro area.");

    companion object {
        fun of(code: String?): Country? = entries.firstOrNull { it.code == code }

        /** Before the reader chooses: the phone's region. */
        val default: Country get() = if (Locale.getDefault().country == "US") US else CA
    }
}

@Serializable
data class EditionIndex(val dates: List<String> = emptyList())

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

    /** "Outlet · Author (also in X, Y)". */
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
    val articles: List<Article> = emptyList(),
)

/** A story's picture: the first of its articles whose feed supplied one. */
val Story.picture: Article? get() = articles.firstOrNull { !it.image.isNullOrBlank() }

/** One level's file. */
@Serializable
data class LevelFile(
    val format: Int = 4,
    val date: String,
    val edition: String,
    val name: String = "",
    val scanned: Int = 0,
    @SerialName("topic_order") val topicOrder: List<String> = emptyList(),
    /** Set on test data: shown as a banner so nobody mistakes it for a real edition. */
    val test: String? = null,
    val stories: List<Story> = emptyList(),
)

@Serializable
data class Province(val code: String, val name: String)

@Serializable
data class Region(
    val id: String,
    val name: String,
    val short: String = name,
    val provinces: List<String> = emptyList(),
    /** The province's only region (PEI, the territories): no tab of its own. */
    @SerialName("whole_province") val wholeProvince: Boolean = false,
)

@Serializable
data class RegionList(val provinces: List<Province> = emptyList(), val regions: List<Region> = emptyList()) {
    fun province(code: String): Province? = provinces.firstOrNull { it.code == code }
    fun region(id: String): Region? = regions.firstOrNull { it.id == id }
    /** Regions to offer under a province (Ottawa–Gatineau is under both Ontario and Quebec). */
    fun regionsIn(code: String): List<Region> = regions.filter { code in it.provinces }
}

/** Every summary language (a country offers some of them: Country.languages). */
val LANGUAGES = listOf("en" to "English", "fr" to "Français")

/** What the reader picked. */
data class Choice(val province: String, val region: String, val country: Country = Country.CA)

/** The choice no longer matches the published list (a region renamed, split or removed):
 *  the reader has to pick again rather than silently lose the region tab. */
fun RegionList.isStale(c: Choice): Boolean {
    val r = region(c.region) ?: return true
    return province(c.province) == null || c.province !in r.provinces
}

val json = Json { ignoreUnknownKeys = true; coerceInputValues = true; explicitNulls = false }

// ------------------------------------------------------------------ Sections

/** One tab of the edition: a level file's id and the label shown on the tab. */
data class Level(val id: String, val label: String)

/** The tabs for a reader's choice, broadest first. Unknown codes still get a tab. */
fun levelsFor(choice: Choice, regions: RegionList): List<Level> {
    val province = regions.province(choice.province)
    val region = regions.region(choice.region)
    return buildList {
        add(Level("international", "International"))
        add(Level(choice.country.nationalId, choice.country.tab))
        add(Level(choice.province.lowercase(), province?.name ?: choice.province))
        if (region != null && !region.wholeProvince) add(Level(region.id, region.short))
    }
}

/** Loaded: the file is there (stories may be empty: nothing at that level that day).
 *  Missing: no file for the day (not published). Failed: couldn't be downloaded. */
enum class SectionStatus { Loaded, Missing, Failed }

/** A tab's content. */
data class Section(
    val key: String,
    val label: String,
    val stories: List<Story>,
    val topicOrder: List<String>,
    val status: SectionStatus = SectionStatus.Loaded,
)

/** saved: shown from the phone's copy because there was no connection. */
data class Edition(
    val date: String,
    val sections: List<Section>,
    val scanned: Int,
    val test: String?,
    val saved: Boolean = false,
) {
    val storyCount: Int get() = sections.sumOf { it.stories.size }

    /** Local first: what a notification should lead with. */
    val headlinesLocalFirst: List<String> get() = sections.reversed().flatMap { s -> s.stories.map { it.headline } }
}

/** files: level id -> its file (null = no file that day); a level absent from files failed to load. */
fun editionOf(date: String, levels: List<Level>, files: Map<String, LevelFile?>): Edition {
    val sections = levels.map { l ->
        val f = files[l.id]
        val status = when {
            l.id !in files -> SectionStatus.Failed
            f == null -> SectionStatus.Missing
            else -> SectionStatus.Loaded
        }
        Section(l.id, l.label, f?.stories.orEmpty(), f?.topicOrder.orEmpty(), status)
    }
    val present = files.values.filterNotNull()
    return Edition(date, sections, present.maxOfOrNull { it.scanned } ?: 0, present.firstNotNullOfOrNull { it.test })
}

// ------------------------------------------------------------------ Filters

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

/** Topics (in the file's order) and outlets (in order of appearance) present in a tab. */
fun filterChoices(s: Section): Pair<List<String>, List<String>> {
    val topics = s.stories.map { it.topic }.filter { it.isNotBlank() }.toSet()
    val ordered = s.topicOrder.filter { it in topics } + (topics - s.topicOrder.toSet()).sorted()
    val outlets = s.stories.flatMap { st -> st.articles.flatMap { it.outlets } }.distinct()
    return ordered to outlets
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

/** Outlets in the whole edition with how many articles of theirs it links to, most first. */
fun outletCounts(e: Edition): List<Pair<String, Int>> {
    val n = mutableMapOf<String, Int>()
    for (s in e.sections) for (st in s.stories) for (a in st.articles) for (o in a.outlets) n[o] = (n[o] ?: 0) + 1
    return n.entries.sortedWith(compareByDescending<Map.Entry<String, Int>> { it.value }.thenBy { it.key })
        .map { it.key to it.value }
}

// ---------------------------------------------------------------------------- Dates

private val SHORT_DATE = DateTimeFormatter.ofPattern("EEE, MMM d", Locale.CANADA)
private val LONG_DATE = DateTimeFormatter.ofPattern("EEEE, MMMM d", Locale.CANADA)

fun shortDate(iso: String): String = runCatching { LocalDate.parse(iso).format(SHORT_DATE) }.getOrDefault(iso)
fun longDate(iso: String): String = runCatching { LocalDate.parse(iso).format(LONG_DATE) }.getOrDefault(iso)

// ------------------------------------------------------------------ Reading: read later, not interested

/** A story in one day's tab. The first link tells apart stories that share a headline. */
fun storyKey(date: String, section: String, s: Story): String =
    "$date|$section|${s.articles.firstOrNull()?.link ?: s.headline}"

/** One article under a story (keyed by the story's key, so hiding articles doesn't change it). */
fun articleKey(storyKey: String, a: Article): String = "$storyKey|${a.link}"

/** Something put aside to read later: a whole story, or one article with its story's headline. */
@Serializable
data class SavedItem(
    val key: String,
    val date: String,
    /** The tab it came from, as labelled then ("Ontario"). */
    val section: String,
    val story: Story,
    @SerialName("one_article") val oneArticle: Boolean = false,
)

/**
 * What the reader has done with the stories, kept on the phone. dismissed: stories swiped away
 * (not interested, or moved to read later); hidden: articles swiped off their story; saved:
 * read later, newest first. Dismissals are per day's story, so they're dropped after KEEP_DAYS.
 */
@Serializable
data class Triage(
    val dismissed: Set<String> = emptySet(),
    val hidden: Set<String> = emptySet(),
    val saved: List<SavedItem> = emptyList(),
) {
    fun notInterested(key: String) = copy(dismissed = dismissed + key)

    fun readLater(key: String, date: String, section: String, story: Story) = copy(
        dismissed = dismissed + key,
        saved = listOf(SavedItem(key, date, section, story)) + saved.filter { it.key != key },
    )

    fun hideArticle(key: String) = copy(hidden = hidden + key)

    fun readArticleLater(key: String, date: String, section: String, story: Story, a: Article) = copy(
        hidden = hidden + key,
        saved = listOf(SavedItem(key, date, section, story.copy(articles = listOf(a)), oneArticle = true)) +
            saved.filter { it.key != key },
    )

    fun unsave(key: String) = copy(saved = saved.filter { it.key != key })

    /** Dismissals for days more than [days] before [today] go (saved items stay until removed). */
    fun pruned(today: java.time.LocalDate, days: Long = KEEP_DAYS): Triage {
        val oldest = today.minusDays(days).toString()
        fun recent(k: String) = k.substringBefore('|') >= oldest
        return copy(dismissed = dismissed.filter(::recent).toSet(), hidden = hidden.filter(::recent).toSet())
    }

    companion object {
        const val KEEP_DAYS = 14L
    }
}

/** A story as the list shows it, with the key its swipes are recorded under. */
data class Shown(val key: String, val story: Story)

/** A tab's stories the reader hasn't swiped away, without hidden articles, narrowed by [f]. */
fun Triage.shown(date: String, s: Section, f: StoryFilter): List<Shown> = s.stories.mapNotNull { st ->
    val k = storyKey(date, s.key, st)
    if (k in dismissed) return@mapNotNull null
    val left = st.copy(articles = st.articles.filter { articleKey(k, it) !in hidden })
    applyFilter(listOf(left), f).firstOrNull()?.let { Shown(k, it) }
}

/** Stories under their topic, topics in the file's order (others after, then stories without one). */
fun groupByTopic(shown: List<Shown>, topicOrder: List<String>): List<Pair<String, List<Shown>>> {
    val by = shown.groupBy { it.story.topic }
    val topics = topicOrder.filter { it in by } + (by.keys - topicOrder.toSet() - "").sorted() +
        listOfNotNull("".takeIf { it in by })
    return topics.map { it to by.getValue(it) }
}

/** What Share sends: the headline, the summary (noted as LLM-written) and every article's link. */
fun Story.shareText(): String = buildString {
    append(headline)
    if (summary.isNotBlank()) append("\n\n").append(summary)
    append("\n\n(Summary written by a local LLM in Digest Editions; it can contain mistakes.)")
    if (articles.isNotEmpty()) {
        append("\n")
        articles.forEach { append("\n").append(it.outlet).append(": ").append(it.link) }
    }
}

// ------------------------------------------------------------------ Search

/** A story found by search: the day and tab it's in (or Read later). */
data class Hit(val date: String, val sectionKey: String, val section: String, val story: Story, val saved: Boolean = false)

/** Lower case, accents off: "Québec" and "quebec" match. */
fun searchable(s: String): String =
    java.text.Normalizer.normalize(s.lowercase(), java.text.Normalizer.Form.NFD).replace(Regex("\\p{M}+"), "")

private fun Story.searchText(): String =
    searchable(listOf(headline, summary).plus(articles.flatMap { listOf(it.outlet, it.title) }).joinToString(" "))

/**
 * Stories containing every word of [query] in their headline, summary, outlets or article titles:
 * the editions newest day first (each story once), then Read later.
 */
fun search(query: String, editions: List<Edition>, saved: List<SavedItem>): List<Hit> {
    val words = searchable(query).split(Regex("\\s+")).filter { it.isNotEmpty() }
    if (words.isEmpty()) return emptyList()
    fun matches(s: Story) = s.searchText().let { t -> words.all { it in t } }
    val seen = mutableSetOf<String>()
    val inEditions = editions.sortedByDescending { it.date }.flatMap { e ->
        e.sections.flatMap { sec ->
            sec.stories.filter(::matches).filter { seen.add(storyKey(e.date, sec.key, it)) }
                .map { Hit(e.date, sec.key, sec.label, it) }
        }
    }
    val inSaved = saved.filter { matches(it.story) }.map { Hit(it.date, "", it.section, it.story, saved = true) }
    return inEditions + inSaved
}
