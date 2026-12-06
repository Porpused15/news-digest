package io.github.porpused15.editions

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate

class TriageTest {
    private val e = editionFixture("2026-11-30", Choice("ON", "toronto"))
    private val on = e.sections.first { it.key == "ca/on" }
    private val date = e.date

    @Test fun notInterestedTakesTheStoryOffTheList() {
        val all = Triage().shown(date, on, StoryFilter.All)
        val t = Triage().notInterested(all[0].key)
        val left = t.shown(date, on, StoryFilter.All)
        assertEquals(all.size - 1, left.size)
        assertFalse(left.any { it.key == all[0].key })
        assertTrue(t.saved.isEmpty())
    }

    @Test fun readLaterSavesAndTakesOffTheList() {
        val first = Triage().shown(date, on, StoryFilter.All)[0]
        val t = Triage().readLater(first.key, date, "Ontario", first.story)
        assertEquals(listOf(first.key), t.saved.map { it.key })
        assertFalse(t.shown(date, on, StoryFilter.All).any { it.key == first.key })
    }

    @Test fun hidingAnArticleKeepsTheStorysKey() {
        val st = Triage().shown(date, on, StoryFilter.All).first { it.story.articles.size > 1 }
        val a = st.story.articles[0]
        val t = Triage().hideArticle(articleKey(st.key, a))
        val after = t.shown(date, on, StoryFilter.All).first { it.key == st.key }
        assertEquals(st.story.articles.size - 1, after.story.articles.size)
        assertFalse(after.story.articles.contains(a))
        // a second swipe on the same story still finds it
        assertFalse(t.notInterested(st.key).shown(date, on, StoryFilter.All).any { it.key == st.key })
    }

    @Test fun savingOneArticleKeepsItsHeadline() {
        val st = Triage().shown(date, on, StoryFilter.All).first { it.story.articles.size > 1 }
        val a = st.story.articles[1]
        val t = Triage().readArticleLater(articleKey(st.key, a), date, "Ontario", st.story, a)
        val saved = t.saved.single()
        assertTrue(saved.oneArticle)
        assertEquals(st.story.headline, saved.story.headline)
        assertEquals(listOf(a), saved.story.articles)
    }

    @Test fun oldDismissalsArePrunedSavedItemsStay() {
        val first = Triage().shown(date, on, StoryFilter.All)[0]
        val t = Triage().readLater(first.key, date, "Ontario", first.story)
            .notInterested("2026-11-01|on|x").hideArticle("2026-11-01|on|x|y")
        val p = t.pruned(LocalDate.parse("2026-12-04"))
        assertEquals(setOf(first.key), p.dismissed)
        assertTrue(p.hidden.isEmpty())
        assertEquals(1, p.saved.size)
    }

    @Test fun groupsFollowTheFilesTopicOrder() {
        val shown = Triage().shown(date, on, StoryFilter.All)
        val groups = groupByTopic(shown, on.topicOrder)
        assertEquals(shown.size, groups.sumOf { it.second.size })
        val order = groups.map { it.first }.filter { it in on.topicOrder }
        assertEquals(on.topicOrder.filter { it in order }, order)
    }

    @Test fun triageSurvivesJson() {
        val first = Triage().shown(date, on, StoryFilter.All)[0]
        val t = Triage().readLater(first.key, date, "Ontario", first.story).hideArticle("k")
        assertEquals(t, json.decodeFromString<Triage>(json.encodeToString(Triage.serializer(), t)))
    }

    @Test fun shareTextHasSummaryAiNoteAndEveryLink() {
        val st = Triage().shown(date, on, StoryFilter.All).first { it.story.articles.size > 1 }.story
        val text = st.shareText()
        assertTrue(text.startsWith(st.headline))
        assertTrue(text.contains(st.summary))
        assertTrue(text.contains("written by a local LLM"))
        st.articles.forEach { assertTrue(text.contains(it.link)) }
    }
}

class SafePathTest {
    @Test fun editionPathsAreSafe() {
        assertTrue(safePath("editions/2026-12-04/en/ottawa-gatineau.json"))
        assertTrue(safePath("editions-us/index.json"))
    }

    @Test fun traversalAndOddNamesAreNot() {
        assertFalse(safePath("editions/../shared_prefs/editions.xml"))
        assertFalse(safePath("editions//x.json"))
        assertFalse(safePath("/etc/passwd"))
        assertFalse(safePath("editions/2026-12-04/en/a b.json"))
    }
}
