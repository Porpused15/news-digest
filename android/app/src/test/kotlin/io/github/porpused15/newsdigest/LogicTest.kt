package io.github.porpused15.newsdigest

import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDateTime

fun resource(name: String): String =
    LogicTest::class.java.classLoader!!.getResource(name)!!.readText()

fun digestFixture(date: String): Digest = json.decodeFromString(resource("$date.json"))

class LogicTest {

    // ------------------------------------------------------------- digests

    @Test fun format3_hasFourFixedTabs() {
        val d = digestFixture("2026-11-30")
        val s = sectionsOf(d)
        assertEquals(listOf("International", "Canada", "Ontario", "GTA"), s.map { it.label })
        assertEquals(listOf(3, 17, 10, 8), s.map { it.stories.size })
        assertEquals(d.stories.size, s.sumOf { it.stories.size })
    }

    @Test fun format2_fallsBackToOneTab() {
        val d = digestFixture("2026-11-02")
        val s = sectionsOf(d)
        assertEquals(listOf("All"), s.map { it.label })
        assertEquals(d.stories.size, s[0].stories.size)
        assertTrue(d.stories[0].articles[0].author == null)
    }

    @Test fun filters_topicAndOutletIncludingWireCopies() {
        val d = digestFixture("2026-11-30")
        val national = sectionsOf(d)[1]
        val (topics, outlets) = filterChoices(d, national)
        assertTrue(topics.isNotEmpty() && outlets.isNotEmpty())
        // Topics come in the digest's own order.
        assertEquals(d.topicOrder.filter { it in topics }, topics)
        for (t in topics) assertTrue(applyFilter(national.stories, StoryFilter.Topic(t)).all { it.topic == t })
        // An outlet that only appears via also_in still finds its stories.
        val wire = d.stories.flatMap { it.articles }.first { it.alsoIn.isNotEmpty() }
        val other = wire.alsoIn.first()
        val all = sectionsOf(d).flatMap { applyFilter(it.stories, StoryFilter.Outlet(other)) }
        assertTrue(all.isNotEmpty())
        assertTrue(all.all { st -> st.articles.all { other in it.outlets } })
    }

    @Test fun byline_matchesEmailFormat() {
        val a = Article("CBC News", "T", "https://x", author = "Jane Doe", alsoIn = listOf("CTV News"))
        assertEquals("CBC News · Jane Doe (also in CTV News)", a.byline)
        assertEquals("CBC News", Article("CBC News", "T", "https://x").byline)
    }

    @Test fun outletStats_countWireCopiesForEveryOutlet() {
        val d = digestFixture("2026-11-30")
        val stats = outletStats(d).associate { it.first to it.third }
        val picked = d.stories.sumOf { s -> s.articles.sumOf { it.outlets.size } }
        assertEquals(picked, stats.values.sum() + d.stories.sumOf { s ->
            s.articles.sumOf { a -> a.outlets.count { it !in d.scannedByOutlet } } })
    }

    // -------------------------------------------------------------- config

    @Test fun config_roundTripIsByteIdentical() {
        val text = resource("config.json")
        val cfg = parseConfig(text)
        assertEquals(text, configText(mergeSettings(cfg, settingsFrom(cfg))))
    }

    @Test fun config_editKeepsUnknownKeysAndFeedOrder() {
        val cfg = parseConfig(resource("config.json")).let {
            kotlinx.serialization.json.JsonObject(it + ("future_key" to JsonPrimitive("keep me")))
        }
        val s = settingsFrom(cfg)
        val renamed = upsertSource(s.sources, "CBC News", Source("CBC", listOf("https://cbc.ca/rss")))
        val out = mergeSettings(cfg, s.copy(sendHour = 7, sources = renamed))
        assertEquals("keep me", (out["future_key"] as JsonPrimitive).content)
        assertEquals(7, (out["send_hour"] as JsonPrimitive).content.toInt())
        val names = out["feeds"]!!.jsonObject.keys.toList()
        assertEquals(s.sources.indexOfFirst { it.name == "CBC News" }, names.indexOf("CBC"))
        assertFalse("CBC News" in names)
        assertEquals(s.sources.size, names.size)
    }

    @Test fun config_badValuesFallBackLikeTheServer() {
        val s = settingsFrom(parseConfig("""{"send_hour": -1, "summary_language": ["English"], "lookback_hours": 5}"""))
        assertEquals(6, s.sendHour)
        assertEquals("English", s.language)
        assertEquals(24, s.lookbackHours)
    }

    @Test fun parseUrls_keepsOnlyHttp() {
        assertEquals(listOf("https://a", "http://b"), parseUrls(" https://a\nftp://c  http://b \n"))
    }

    // ------------------------------------------------------- morning check

    private fun t(h: Int, m: Int, day: Int = 1) = LocalDateTime.of(2026, 12, day, h, m)

    @Test fun schedule_normalMorning() {
        assertEquals(t(6, 40), MorningCheck.nextMorning(t(3, 0)))
        assertEquals(t(6, 40, 2), MorningCheck.nextMorning(t(6, 40)))
    }

    @Test fun schedule_openedInWindow_checksIn2MinUnlessSeen() {
        assertEquals(t(8, 2), MorningCheck.firstRun(t(8, 0), doneToday = false))
        assertEquals(t(6, 40, 2), MorningCheck.firstRun(t(8, 0), doneToday = true))
        assertEquals(t(6, 40, 2), MorningCheck.firstRun(t(13, 0), doneToday = false))
        assertEquals(t(6, 40), MorningCheck.firstRun(t(5, 0), doneToday = false))
    }

    @Test fun schedule_lateDigest_retriesUntilNoonThenTomorrow() {
        assertEquals(t(7, 10), MorningCheck.afterMiss(t(6, 40)))
        assertEquals(t(11, 59), MorningCheck.afterMiss(t(11, 29)))
        assertEquals(t(6, 40, 2), MorningCheck.afterMiss(t(11, 40)))
    }
}
