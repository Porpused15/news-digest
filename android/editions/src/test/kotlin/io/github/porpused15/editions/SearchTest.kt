package io.github.porpused15.editions

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SearchTest {
    private val e = editionFixture("2026-11-30", Choice("ON", "toronto"))
    private val any = e.sections.flatMap { it.stories }.first { it.summary.split(" ").size > 6 }

    @Test fun findsByHeadlineWordsIgnoringCase() {
        val words = any.headline.split(" ").filter { it.length > 4 }.take(2).joinToString(" ").uppercase()
        assertTrue(search(words, listOf(e), emptyList()).any { it.story == any })
    }

    @Test fun accentsDontMatter() {
        assertEquals("quebec ete", searchable("Québec été"))
        val s = any.copy(headline = "Hydro-Québec raises rates")
        val ed = e.copy(sections = listOf(e.sections[0].copy(stories = listOf(s))))
        assertEquals(1, search("hydro quebec", listOf(ed), emptyList()).size)
    }

    @Test fun everyWordMustMatch() {
        assertTrue(search(any.headline.split(" ")[0] + " zzzznotaword", listOf(e), emptyList()).isEmpty())
        assertTrue(search("   ", listOf(e), emptyList()).isEmpty())
    }

    @Test fun findsOutletsAndNewestDayFirst() {
        val outlet = any.articles[0].outlet
        val older = e.copy(date = "2026-11-29")
        val hits = search(outlet, listOf(older, e), emptyList())
        assertTrue(hits.isNotEmpty())
        assertEquals("2026-11-30", hits.first().date)
    }

    @Test fun readLaterIsSearchedToo() {
        val saved = Triage().readLater("k", "2026-11-01", "Ontario", any).saved
        val hits = search(any.headline, emptyList(), saved)
        assertEquals(1, hits.size)
        assertTrue(hits[0].saved)
    }
}
