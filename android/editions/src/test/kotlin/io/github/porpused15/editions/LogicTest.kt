package io.github.porpused15.editions

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

fun resource(name: String): String =
    LogicTest::class.java.classLoader!!.getResource(name)!!.readText()

val regionsFixture: RegionList by lazy { json.decodeFromString(resource("editions/regions.json")) }
val usRegionsFixture: RegionList by lazy { json.decodeFromString(resource("editions-us/regions.json")) }

fun levelFixture(date: String, id: String): LevelFile? =
    LogicTest::class.java.classLoader!!.getResource("editions/$date/en/$id.json")?.readText()
        ?.let { json.decodeFromString(it) }

fun editionFixture(date: String, choice: Choice): Edition {
    val levels = levelsFor(choice, regionsFixture)
    return editionOf(date, levels, levels.associate { it.id to levelFixture(date, it.id) })
}

class LogicTest {

    @Test fun torontoEditionHasFourTabs() {
        val l = levelsFor(Choice("ON", "toronto"), regionsFixture)
        assertEquals(listOf("international", "canada", "on", "toronto"), l.map { it.id })
        assertEquals(listOf("International", "Canada", "Ontario", "GTA"), l.map { it.label })
    }

    @Test fun wholeProvinceRegionHasNoTabOfItsOwn() {
        val l = levelsFor(Choice("PE", "pei"), regionsFixture)
        assertEquals(listOf("international", "canada", "pe"), l.map { it.id })
    }

    @Test fun ottawaGatineauIsInBothProvinces() {
        assertTrue(regionsFixture.regionsIn("ON").any { it.id == "ottawa-gatineau" })
        assertTrue(regionsFixture.regionsIn("QC").any { it.id == "ottawa-gatineau" })
    }

    @Test fun everyRegionBelongsToAProvince() {
        val codes = regionsFixture.provinces.map { it.code }.toSet()
        assertEquals(13, codes.size)
        assertTrue(regionsFixture.regions.all { r -> r.provinces.isNotEmpty() && r.provinces.all { it in codes } })
    }

    @Test fun missingFileIsAnEmptyTab() {
        val e = editionFixture("2026-11-30", Choice("QC", "montreal"))
        assertEquals(4, e.sections.size)
        assertTrue(e.sections[0].stories.isNotEmpty())  // international
        assertTrue(e.sections[2].stories.isEmpty())      // qc: no file
        assertTrue(e.sections[3].stories.isEmpty())      // montreal: no file
    }

    @Test fun editionCarriesTestNote() {
        val e = editionFixture("2026-11-30", Choice("ON", "toronto"))
        assertEquals("Gemini digest, converted for testing", e.test)
        assertEquals(e.sections.sumOf { it.stories.size }, e.storyCount)
        assertEquals(e.sections.last().stories.first().headline, e.headlinesLocalFirst.first())
    }

    @Test fun filtersByOutletKeepOnlyItsArticles() {
        val s = editionFixture("2026-11-30", Choice("ON", "toronto")).sections[1]
        val (topics, outlets) = filterChoices(s)
        assertTrue(topics.isNotEmpty() && outlets.isNotEmpty())
        val o = outlets.first()
        val f = applyFilter(s.stories, StoryFilter.Outlet(o))
        assertTrue(f.isNotEmpty() && f.all { st -> st.articles.all { o in it.outlets } })
    }

    @Test fun unknownRegionStillGivesBroadTabs() {
        val l = levelsFor(Choice("ON", "nowhere"), regionsFixture)
        assertEquals(listOf("international", "canada", "on"), l.map { it.id })
        assertNull(regionsFixture.region("nowhere"))
    }
}

class EdgeCaseTest {

    @Test fun staleRegionMustBePickedAgain() {
        assertTrue(regionsFixture.isStale(Choice("ON", "nowhere")))
        assertTrue(regionsFixture.isStale(Choice("QC", "toronto")))     // region not in that province
        assertTrue(!regionsFixture.isStale(Choice("QC", "ottawa-gatineau")))
        assertTrue(AppUi(regions = mapOf(Country.CA to regionsFixture), choice = Choice("XX", "toronto")).mustRepick)
    }

    @Test fun missingAndFailedLevelsAreTold() {
        val levels = levelsFor(Choice("ON", "toronto"), regionsFixture)
        val files = mapOf("international" to levelFixture("2026-11-30", "international"), "canada" to null)
        val e = editionOf("2026-11-30", levels, files)  // on, toronto absent = failed
        assertEquals(
            listOf(SectionStatus.Loaded, SectionStatus.Missing, SectionStatus.Failed, SectionStatus.Failed),
            e.sections.map { it.status })
    }
}

class CountryTest {

    @Test fun usMetroEditionHasFourTabs() {
        val l = levelsFor(Choice("TX", "houston", Country.US), usRegionsFixture)
        assertEquals(listOf("international", "us", "tx", "houston"), l.map { it.id })
        assertEquals(listOf("International", "U.S.", "Texas", "Houston"), l.map { it.label })
    }

    @Test fun elsewhereInAStateIsTheStateEdition() {
        val l = levelsFor(Choice("TX", "tx-statewide", Country.US), usRegionsFixture)
        assertEquals(listOf("international", "us", "tx"), l.map { it.id })
    }

    @Test fun multiStateMetroIsOfferedInEachState() {
        for (st in listOf("NY", "NJ")) assertTrue(usRegionsFixture.regionsIn(st).any { it.id == "new-york" })
        assertTrue(!usRegionsFixture.isStale(Choice("NJ", "new-york", Country.US)))
    }

    @Test fun everyStateHasAStatewideChoice() {
        assertEquals(51, usRegionsFixture.provinces.size)
        assertTrue(usRegionsFixture.provinces.all { p -> usRegionsFixture.regionsIn(p.code).any { it.wholeProvince } })
    }

    @Test fun canadaStaysTheDefaultForOldSaves() {
        assertEquals(Country.CA, Choice("ON", "toronto").country)
        assertEquals("canada", levelsFor(Choice("ON", "toronto"), regionsFixture)[1].id)
    }
}
