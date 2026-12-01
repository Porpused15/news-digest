package io.github.porpused15.newsdigest

import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.Composable
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.github.takahirom.roborazzi.captureRoboImage
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

// Renders the real screens with real data, so the layout can be checked without a phone.
// Output: app/build/outputs/roborazzi/*.png
@RunWith(AndroidJUnit4::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w411dp-h891dp-xxhdpi")
class ScreenshotTest {
    @get:Rule val compose = createComposeRule()

    private fun shot(name: String, dark: Boolean, content: @Composable () -> Unit) {
        compose.setContent { NewsDigestTheme(dark) { content() } }
        compose.onRoot().captureRoboImage("build/outputs/roborazzi/$name.png")
    }

    private val d = digestFixture("2026-11-30")
    private val ui = DigestUi(loading = false, dates = listOf("2026-11-30", "2026-11-29"), date = d.date, digest = d)

    @Composable private fun digest(ui: DigestUi) =
        DigestScreen(ui, SnackbarHostState(), {}, {}, { _, _ -> }, {}, {})

    @Test fun digestDark() = shot("digest_dark", true) { digest(ui) }

    @Test fun digestLight() = shot("digest_light", false) { digest(ui) }

    @Test fun digestFilteredByOutlet() = shot("digest_filtered", true) {
        digest(ui.copy(filters = mapOf("International" to StoryFilter.Outlet("Toronto Star"))))
    }

    @Test fun digestFormat2() = shot("digest_format2", true) {
        val old = digestFixture("2026-11-02")
        digest(ui.copy(date = old.date, digest = old))
    }

    private val settingsUi = settingsFrom(parseConfig(resource("config.json"))).let {
        SettingsUi(theme = "System", notifyOn = true, saved = it, edit = it,
            hasToken = true, tokenStatus = TokenStatus.Working)
    }

    @Composable private fun settings(ui: SettingsUi) =
        SettingsScreen(ui, SnackbarHostState(), {}, {}, {}, {}, {}, {}, {}, {}, {})

    @Test fun settingsDark() = shot("settings_dark", true) { settings(settingsUi) }

    @Test fun settingsDirtyLight() = shot("settings_dirty_light", false) {
        settings(settingsUi.copy(edit = settingsUi.edit!!.copy(sendHour = 7)))
    }
}
