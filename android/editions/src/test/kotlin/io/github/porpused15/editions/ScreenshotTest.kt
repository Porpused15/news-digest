package io.github.porpused15.editions

import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.platform.LocalInspectionMode
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeUp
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

    @Test fun editionOffline() = shot("edition_offline", false) { edition(ui.copy(edition = e.copy(saved = true))) }

    @Test fun firstLaunchPicker() = shot("picker_first", false) {
        PickerScreen(mapOf(Country.CA to regionsFixture), null, null, "en", {}, null) { _, _ -> }
    }

    @Test fun pickerOntario() = shot("picker_ontario", true) {
        PickerScreen(mapOf(Country.CA to regionsFixture), null, Choice("ON", "toronto"), "fr", {}, {}) { _, _ -> }
    }

    @Test fun pickerTexas() = shot("picker_us_texas", false) {
        PickerScreen(mapOf(Country.US to usRegionsFixture), null, Choice("TX", "houston", Country.US), "en", {}, {}) { _, _ -> }
    }

    @Test fun settingsUs() = shot("settings_us", false) {
        SettingsScreen(AppUi(regions = mapOf(Country.US to usRegionsFixture), choice = Choice("TX", "houston", Country.US)),
            {}, {}, {}, {})
    }

    @Test fun settings() = shot("settings_dark", true) {
        SettingsScreen(AppUi(regions = mapOf(Country.CA to regionsFixture), choice = Choice("ON", "toronto")), {}, {}, {}, {})
    }
}
