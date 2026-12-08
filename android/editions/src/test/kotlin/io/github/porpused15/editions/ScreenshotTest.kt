package io.github.porpused15.editions

import androidx.compose.material3.SnackbarHostState
import androidx.compose.foundation.layout.padding
import androidx.compose.ui.unit.dp
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.platform.LocalInspectionMode
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeUp
import androidx.compose.ui.test.swipeDown
import androidx.compose.ui.test.swipeLeft
import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.hasScrollToIndexAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.performScrollToNode
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import org.junit.Assert.assertEquals
import androidx.test.ext.junit.runners.AndroidJUnit4
import coil3.ColorImage
import coil3.annotation.ExperimentalCoilApi
import coil3.compose.AsyncImagePreviewHandler
import coil3.compose.LocalAsyncImagePreviewHandler
import com.github.takahirom.roborazzi.captureRoboImage
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

// Renders the real screens with real data. Output: editions/build/outputs/roborazzi/*.png
@RunWith(AndroidJUnit4::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w411dp-h891dp-xxhdpi")
class ScreenshotTest {
    @get:Rule val compose = createComposeRule()

    @OptIn(ExperimentalCoilApi::class)
    private val fakeImages = AsyncImagePreviewHandler { ColorImage(0xFF8A8A8A.toInt()) }

    @OptIn(ExperimentalCoilApi::class)
    private fun shot(name: String, dark: Boolean, content: @Composable () -> Unit) {
        compose.setContent {
            CompositionLocalProvider(LocalInspectionMode provides true, LocalAsyncImagePreviewHandler provides fakeImages) {
                EditionsTheme(dark) { content() }
            }
        }
        compose.onRoot().captureRoboImage("build/outputs/roborazzi/$name.png")
    }

    // The fixture predates pictures: give two of every three stories one.
    private val e = editionFixture("2026-11-30", Choice("ON", "toronto")).let { e ->
        e.copy(sections = e.sections.map { s ->
            s.copy(stories = s.stories.mapIndexed { i, st ->
                if (i % 3 == 2) st else st.copy(articles = st.articles.map {
                    it.copy(image = "https://example.com/$i.jpg", imageCredit = "Photographer Name/The Canadian Press")
                })
            })
        })
    }
    private val ui = EditionUi(loading = false, dates = listOf("2026-11-30"), date = e.date, edition = e)

    @Composable private fun edition(ui: EditionUi) =
        EditionScreen(ui, SnackbarHostState(), {}, {}, { _, _ -> }, {}, {})

    @Test fun editionDark() = shot("edition_dark", true) { edition(ui) }

    @Test fun editionLight() = shot("edition_light", false) { edition(ui) }

    /** Reading down: the masthead has slid away, the tabs stay. */
    @Test fun editionScrolled() {
        compose.setContent {
            CompositionLocalProvider(LocalInspectionMode provides true, LocalAsyncImagePreviewHandler provides fakeImages) {
                EditionsTheme(false) { edition(ui) }
            }
        }
        compose.onRoot().performTouchInput { swipeUp(startY = bottom * 0.8f, endY = bottom * 0.3f) }
        compose.waitForIdle()
        compose.onRoot().captureRoboImage("build/outputs/roborazzi/edition_scrolled.png")
    }

    /** A story tapped: its articles drop down under the summary. */
    @Test fun editionStoryOpen() {
        compose.setContent {
            CompositionLocalProvider(LocalInspectionMode provides true, LocalAsyncImagePreviewHandler provides fakeImages) {
                EditionsTheme(false) { edition(ui) }
            }
        }
        val first = Triage().shown(e.date, e.sections[0], StoryFilter.All)[1]
        compose.onNode(hasScrollToIndexAction()).performScrollToNode(hasText(first.story.headline))
        compose.onNodeWithText(first.story.headline).performClick()
        compose.waitForIdle()
        compose.onRoot().captureRoboImage("build/outputs/roborazzi/edition_story_open.png")
    }

    /** Swipe left: the story goes to Read later and off the list; Undo is offered. */
    /** A quick flick up then down in the middle of the list must not crash (it closed 0.17-0.18). */
    @Test fun quickUpThenDownDoesNotCrash() {
        compose.setContent { EditionsTheme(false) { edition(ui) } }
        val bottom = compose.onRoot().fetchSemanticsNode().size.height.toFloat()
        repeat(3) {
            compose.onRoot().performTouchInput { swipeUp(startY = bottom * 0.6f, endY = bottom * 0.4f, durationMillis = 60) }
            compose.onRoot().performTouchInput { swipeDown(startY = bottom * 0.4f, endY = bottom * 0.6f, durationMillis = 60) }
        }
        compose.mainClock.advanceTimeBy(2_000)
        compose.waitForIdle()
    }

    @Test fun swipeLeftSavesForLater() {
        var t by mutableStateOf(Triage())
        compose.setContent {
            CompositionLocalProvider(LocalInspectionMode provides true, LocalAsyncImagePreviewHandler provides fakeImages) {
                EditionsTheme(false) {
                    EditionScreen(ui, SnackbarHostState(), {}, {}, { _, _ -> }, {}, {},
                        reading = Reading(t, { change -> val before = t; t = change(t); before }, { t = it }))
                }
            }
        }
        val first = Triage().shown(e.date, e.sections[0], StoryFilter.All)[0]
        compose.onNodeWithText(first.story.headline).performTouchInput { swipeLeft() }
        compose.waitForIdle()
        assertEquals(listOf(first.key), t.saved.map { it.key })
        compose.onAllNodesWithText(first.story.headline).assertCountEquals(0)
        compose.onRoot().captureRoboImage("build/outputs/roborazzi/edition_after_swipe.png")
        // Undo: the story comes back and stays (it used to come back still swiped, and go again)
        t = Triage()
        compose.waitForIdle()
        compose.mainClock.advanceTimeBy(2_000)
        compose.waitForIdle()
        compose.onNodeWithText(first.story.headline).assertIsDisplayed()
        assertEquals(emptyList<String>(), t.saved.map { it.key })
    }

    /** Long press on a headline: Read later, Share, Not interested. */
    @Test fun storyMenu() {
        compose.setContent {
            CompositionLocalProvider(LocalInspectionMode provides true, LocalAsyncImagePreviewHandler provides fakeImages) {
                EditionsTheme(false) { edition(ui) }
            }
        }
        val first = Triage().shown(e.date, e.sections[0], StoryFilter.All)[0]
        compose.onNodeWithText(first.story.headline).performTouchInput { longClick() }
        compose.waitForIdle()
        compose.onNodeWithText("Share").assertExists()
        compose.onRoot().captureRoboImage("build/outputs/roborazzi/edition_story_menu.png")
    }

    @Test fun searchScreen() {
        compose.setContent {
            CompositionLocalProvider(LocalInspectionMode provides true, LocalAsyncImagePreviewHandler provides fakeImages) {
                EditionsTheme(false) { SearchScreen(listOf(e), Reading(Triage(), { Triage() }, {}), {}, {}) }
            }
        }
        val words = e.sections[2].stories[0].headline.split(" ").take(5).joinToString(" ")
        compose.onNode(hasSetTextAction()).performTextInput(words)
        compose.waitForIdle()
        compose.onNodeWithText(e.sections[2].stories[0].headline).assertExists()
        compose.onRoot().captureRoboImage("build/outputs/roborazzi/search.png")
    }

    @Test fun readLaterScreen() = shot("read_later", true) {
        val s = e.sections[2]
        val stories = Triage().shown(e.date, s, StoryFilter.All)
        val t = stories.take(3).fold(Triage()) { acc, sh -> acc.readLater(sh.key, e.date, s.label, sh.story) }
        SavedScreen(Reading(t, { Triage() }, {}), {}, {})
    }

    @Test fun editionTwoTabs() = shot("edition_two_tabs", false) {
        edition(ui.copy(edition = e.reshaped(levelsFor(listOf(Followed(Country.CA, "canada"), Followed(Country.CA, "toronto")),
            mapOf(Country.CA to regionsFixture)))))
    }

    @Test fun editionOffline() = shot("edition_offline", false) { edition(ui.copy(edition = e.copy(saved = true))) }

    @Test fun firstLaunchPicker() = shot("picker_first", false) {
        PickerScreen(mapOf(Country.CA to regionsFixture), null, null, "en", {}, null) { _, _ -> }
    }

    @Test fun pickerOntario() = shot("picker_ontario", true) {
        PickerScreen(mapOf(Country.CA to regionsFixture), null, Choice("ON", "toronto").toFollowed(), "fr", {}, {}) { _, _ -> }
    }

    @Test fun pickerBothCountries() = shot("picker_both", false) {
        PickerScreen(mapOf(Country.CA to regionsFixture, Country.US to usRegionsFixture), null,
            Choice("ON", "ottawa-gatineau").toFollowed() + listOf(Followed(Country.US, "us"), Followed(Country.US, "co")),
            "en", {}, {}) { _, _ -> }
    }

    private val tabsFixture = listOf(Followed(Country.CA, "international"), Followed(Country.CA, "canada"),
        Followed(Country.CA, "on"))

    private fun pickerForOrder(done: (List<Followed>) -> Unit) = compose.setContent {
        EditionsTheme(false) {
            PickerScreen(mapOf(Country.CA to regionsFixture), null, tabsFixture, "en", {}, {}) { f, _ -> done(f) }
        }
    }

    /** Dragging a tab's handle down past the next one moves it. */
    @Test fun pickerDragReorders() {
        var result: List<Followed>? = null
        pickerForOrder { result = it }
        compose.onNodeWithContentDescription("Drag to reorder International").performTouchInput {
            down(center)
            repeat(20) { moveBy(androidx.compose.ui.geometry.Offset(0f, 8f)); advanceEventTime(16) }
            up()
        }
        compose.waitForIdle()
        compose.onNodeWithText("Done").performClick()
        assertEquals(listOf("ca/canada", "ca/international", "ca/on"), result!!.map { it.key })
    }

    /** Without dragging (TalkBack): the row's "Move down" action does the same. */
    @Test fun pickerMoveDownAction() {
        var result: List<Followed>? = null
        pickerForOrder { result = it }
        val action = compose.onAllNodes(SemanticsMatcher("has Move down") { n ->
            n.config.getOrElseNullable(SemanticsActions.CustomActions) { null }?.any { it.label == "Move down" } == true
        })[0].fetchSemanticsNode().config[SemanticsActions.CustomActions].first { it.label == "Move down" }
        compose.runOnIdle { action.action() }
        compose.onNodeWithText("Done").performClick()
        assertEquals(listOf("ca/canada", "ca/international", "ca/on"), result!!.map { it.key })
    }

    /** Lab editions: an opened story with how each outlet covered it, and our own summary. */
    @Test fun labCoverage() = shot("lab_coverage", false) {
        val story = Story(
            headline = "Ottawa unveils plan to build 50,000 homes",
            summary = "The federal housing minister said the plan will build 50,000 homes over five years.",
            articles = listOf(
                Article("CBC News", "Ottawa unveils housing plan", "https://example.com/1", angle = "The minister's figures",
                    coverage = ArticleCoverage(leadWith = "Plan to build 50,000 homes over five years", leadAgree = 1, leadOf = 2,
                        sources = listOf(CoverageSource("Housing minister", true),
                        CoverageSource("Finance Canada", true)), read = "body")),
                Article("Global News", "Liberals' housing scheme draws fire", "https://example.com/2", angle = "Critics' response",
                    coverage = ArticleCoverage(leadWith = "Critics say the plan comes too late", leadAgree = 0, leadOf = 2,
                        leftOut = listOf("The plan builds 50,000 homes over five years"),
                        sidesQuoted = 1, sidesOf = 2, sidesNamed = listOf("Opposition critics"),
                        headline = "overstated", reliesOn = listOf("National Post"),
                        tiltRel = mapOf("Opposition critics" to 1.5, "Government of Canada" to -1.5),
                        claims = listOf("The plan comes too late to ease rents"),
                        loaded = listOf("scheme", "slammed"), sources = listOf(CoverageSource("unnamed critics")), read = "body")),
                Article("National Post", "Housing plan: what it costs", "https://example.com/3",
                    coverage = ArticleCoverage(kind = "analysis", read = "lead")),
            ),
            coverage = StoryCoverage(
                digest = DigestCoverage(leadWith = "Plan to build 50,000 homes over five years", leadAgree = 2, leadOf = 3),
                only = listOf(OnlyFact("The plan costs $12 billion over five years", listOf("National Post")),
                    OnlyFact("Two builders have already signed on", listOf("CBC News"))),
                same = emptyList(),
                sides = listOf("Federal government", "Opposition critics"),
                decoder = DecoderNote("2026-12-08", 0.5),
            ),
        )
        androidx.compose.foundation.layout.Column(androidx.compose.ui.Modifier.padding(horizontal = 20.dp)) {
            StoryCard(story, lead = false, onToggle = {})
            StoryArticles(story) { a -> ArticleLink(a) {} }
        }
    }

    @Test fun pickerTexas() = shot("picker_us_texas", false) {
        PickerScreen(mapOf(Country.US to usRegionsFixture), null, Choice("TX", "houston", Country.US).toFollowed(), "en", {}, {}) { _, _ -> }
    }

    @Test fun settingsUs() = shot("settings_us", false) {
        SettingsScreen(AppUi(regions = mapOf(Country.US to usRegionsFixture), followed = Choice("TX", "houston", Country.US).toFollowed()),
            {}, {}, {}, {})
    }

    @Test fun settings() = shot("settings_dark", true) {
        SettingsScreen(AppUi(regions = mapOf(Country.CA to regionsFixture), followed = Choice("ON", "toronto").toFollowed()), {}, {}, {}, {})
    }
}
