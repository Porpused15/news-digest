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
    return editionOf(date, levels, levels.associate { it.key to levelFixture(date, it.id) })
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

    @Test fun unknownEditionStillGetsATabButMustBePickedAgain() {
        val l = levelsFor(Choice("ON", "nowhere"), regionsFixture)
        assertEquals(listOf("international", "canada", "on", "nowhere"), l.map { it.id })
        assertNull(regionsFixture.region("nowhere"))
        assertTrue(AppUi(regions = mapOf(Country.CA to regionsFixture), followed = Choice("ON", "nowhere").toFollowed()).mustRepick)
    }
}

class EdgeCaseTest {

    @Test fun staleRegionMustBePickedAgain() {
        assertTrue(regionsFixture.isStale(Choice("ON", "nowhere")))
        assertTrue(regionsFixture.isStale(Choice("QC", "toronto")))     // region not in that province
        assertTrue(!regionsFixture.isStale(Choice("QC", "ottawa-gatineau")))
        assertTrue(AppUi(regions = mapOf(Country.CA to regionsFixture), followed = Choice("XX", "toronto").toFollowed()).mustRepick)
        assertTrue(!AppUi(regions = mapOf(Country.CA to regionsFixture), followed = Choice("QC", "ottawa-gatineau").toFollowed()).mustRepick)
    }

    @Test fun missingAndFailedLevelsAreTold() {
        val levels = levelsFor(Choice("ON", "toronto"), regionsFixture)
        val files = mapOf("ca/international" to levelFixture("2026-11-30", "international"), "ca/canada" to null)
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

class FollowedTest {
    private val both = mapOf(Country.CA to regionsFixture, Country.US to usRegionsFixture)

    @Test fun keysRoundTrip() {
        val f = Followed(Country.US, "houston")
        assertEquals("us/houston", f.key)
        assertEquals(f, Followed.parse(f.key))
        assertNull(Followed.parse("xx/on"))
        assertNull(Followed.parse("ca"))
    }

    @Test fun anOldChoiceBecomesItsFourEditions() {
        assertEquals(listOf("ca/international", "ca/canada", "ca/on", "ca/toronto"),
            Choice("ON", "toronto").toFollowed().map { it.key })
    }

    @Test fun twoCountriesInternationalTabsAreTold() {
        val f = Choice("ON", "ottawa-gatineau").toFollowed() + Choice("TX", "houston", Country.US).toFollowed()
        assertEquals(
            listOf("International · CA", "Canada", "Ontario", "Ottawa–Gatineau", "International · U.S.", "U.S.", "Texas", "Houston"),
            levelsFor(f, both).map { it.label })
    }

    @Test fun oneCountryInternationalIsPlain() {
        val f = listOf(Followed(Country.CA, "international"), Followed(Country.US, "us"), Followed(Country.US, "tx"))
        assertEquals(listOf("International", "U.S.", "Texas"), levelsFor(f, both).map { it.label })
    }

    @Test fun pickerKeepsTheOrderAndAddsNewOnesBroadestFirst() {
        val current = listOf(Followed(Country.CA, "on"), Followed(Country.CA, "canada"))
        val picked = listOf("ca/canada", "us/tx", "ca/on", "us/houston", "us/international")
        assertEquals(listOf("ca/on", "ca/canada", "us/international", "us/tx", "us/houston"),
            ordered(current, picked, both).map { it.key })
    }

    @Test fun movingTabsKeepsTheLoadedDay() {
        val e = editionFixture("2026-11-30", Choice("ON", "toronto"))
        val moved = levelsFor(listOf(Followed(Country.CA, "toronto"), Followed(Country.CA, "canada")), both)
        val r = e.reshaped(moved)
        assertEquals(listOf("ca/toronto", "ca/canada"), r.sections.map { it.key })
        assertEquals(e.sections.first { it.key == "ca/toronto" }.stories, r.sections[0].stories)
    }
}
