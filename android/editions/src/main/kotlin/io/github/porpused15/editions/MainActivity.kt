package io.github.porpused15.editions

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.browser.customtabs.CustomTabColorSchemeParams
import androidx.browser.customtabs.CustomTabsIntent
import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController

/** The privacy policy (docs/privacy.md), as GitHub shows it. */
const val PRIVACY_URL = "https://github.com/Porpused15/news-digest/blob/main/docs/privacy.md"

class MainActivity : ComponentActivity() {
    private val vm: AppViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        recordCrashes(applicationContext)
        Net.init(this)
        MorningCheck.arm(this)

        setContent {
            val app by vm.app.collectAsStateWithLifecycle()
            val edition by vm.edition.collectAsStateWithLifecycle()
            val triage by vm.triage.collectAsStateWithLifecycle()
            val reading = Reading(triage, vm::triage, vm::restore)
            val dark = isDark(app.theme)
            val snackbar = remember { SnackbarHostState() }
            val nav = rememberNavController()
            // Fixed when the screen is created: a start destination must not change afterwards.
            val start = remember { if (vm.app.value.followed == null) "welcome" else "edition" }

            LaunchedEffect(dark) {
                val bars = if (dark) SystemBarStyle.dark(Color.TRANSPARENT)
                           else SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT)
                enableEdgeToEdge(bars, bars)
            }
            // Coming back to the app (e.g. from the notification): show the latest edition.
            LifecycleResumeEffect(Unit) { vm.refresh(); onPauseOrDispose {} }

            // Android 13+: ask for notification permission once an edition is chosen.
            val askNotify = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}
            fun requestNotifyPermission() {
                if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(
                        this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
                    askNotify.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
            // A followed edition was renamed or removed from the list: choose again.
            LaunchedEffect(app.mustRepick) {
                if (app.mustRepick) nav.navigate("picker") { launchSingleTop = true }
            }
            LaunchedEffect(app.followed != null) { if (app.followed != null && app.notifyOn) requestNotifyPermission() }

            EditionsTheme(dark) {
                // First launch: the edition picker is the start screen.
                NavHost(nav, startDestination = start) {
                    composable("welcome") {
                        PickerScreen(app.regions, app.regionsError, null, app.language, vm::loadRegions,
                            onBack = null) { f, lang ->
                            vm.setFollowed(f, lang)
                            nav.navigate("edition") { popUpTo("welcome") { inclusive = true } }
                        }
                    }
                    composable("edition") {
                        EditionScreen(
                            ui = edition,
                            snackbar = snackbar,
                            onRefresh = { vm.refresh(force = true) },
                            onSelectDate = vm::selectDate,
                            onFilter = vm::setFilter,
                            onOpen = { openLink(it, dark) },
                            onSettings = { nav.navigate("settings") { launchSingleTop = true } },
                            onSaved = { nav.navigate("saved") { launchSingleTop = true } },
                            onSearch = { vm.loadSearch(); nav.navigate("search") { launchSingleTop = true } },
                            onEditions = { nav.navigate("picker") { launchSingleTop = true } },
                            onMove = vm::move,
                            onUnfollow = vm::unfollow,
                            reading = reading,
                        )
                    }
                    composable("search") {
                        val days by vm.searchDays.collectAsStateWithLifecycle()
                        SearchScreen(days, reading, onOpen = { openLink(it, dark) }, onBack = { nav.popBackStack() })
                    }
                    composable("saved") {
                        SavedScreen(reading, onOpen = { openLink(it, dark) }, onBack = { nav.popBackStack() })
                    }
                    composable("settings") {
                        SettingsScreen(
                            ui = app,
                            onBack = { nav.popBackStack() },
                            onEdition = { nav.navigate("picker") { launchSingleTop = true } },
                            onTheme = vm::setTheme,
                            onNotify = { on -> vm.setNotify(on); if (on) requestNotifyPermission() },
                            onPrivacy = { openLink(PRIVACY_URL, dark) },
                        )
                    }
                    composable("picker") {
                        PickerScreen(app.regions, app.regionsError, app.followed, app.language, vm::loadRegions,
                            onBack = { nav.popBackStack() }) { f, lang ->
                            vm.setFollowed(f, lang)
                            nav.popBackStack("edition", inclusive = false)
                        }
                    }
                }
            }
        }
    }

    /** Articles open in a Custom Tab (the phone's browser, inside the app). */
    private fun openLink(url: String, dark: Boolean) {
        val uri = Uri.parse(url)
        if (uri.scheme != "https" && uri.scheme != "http") return
        val bar = if (dark) 0xFF121212.toInt() else 0xFFFFFFFF.toInt()
        CustomTabsIntent.Builder()
            .setShowTitle(true)
            .setColorScheme(if (dark) CustomTabsIntent.COLOR_SCHEME_DARK else CustomTabsIntent.COLOR_SCHEME_LIGHT)
            .setDefaultColorSchemeParams(CustomTabColorSchemeParams.Builder().setToolbarColor(bar).build())
            .build()
            .launchUrl(this, uri)
    }
}
