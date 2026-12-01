package io.github.porpused15.newsdigest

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

class MainActivity : ComponentActivity() {
    private val vm: AppViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        MorningCheck.arm(this)

        setContent {
            val digest by vm.digest.collectAsStateWithLifecycle()
            val settings by vm.settings.collectAsStateWithLifecycle()
            val dark = isDark(settings.theme)
            val snackbar = remember { SnackbarHostState() }
            val nav = rememberNavController()

            LaunchedEffect(dark) {
                val bars = if (dark) SystemBarStyle.dark(Color.TRANSPARENT)
                           else SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT)
                enableEdgeToEdge(bars, bars)
            }
            LaunchedEffect(Unit) { vm.messages.collect { snackbar.showSnackbar(it) } }
            // Coming back to the app (e.g. from the notification): show the latest digest.
            LifecycleResumeEffect(Unit) { vm.refresh(); onPauseOrDispose {} }

            // Android 13+: ask once for notification permission while the morning check is on.
            val askNotify = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}
            fun requestNotifyPermission() {
                if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(
                        this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
                    askNotify.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
            LaunchedEffect(Unit) { if (settings.notifyOn) requestNotifyPermission() }

            NewsDigestTheme(dark) {
                NavHost(nav, startDestination = "digest") {
                    composable("digest") {
                        DigestScreen(
                            ui = digest,
                            snackbar = snackbar,
                            onRefresh = { vm.refresh(force = true) },
                            onSelectDate = vm::selectDate,
                            onFilter = vm::setFilter,
                            onOpen = { openLink(it, dark) },
                            onSettings = {
                                if (settings.edit == null) vm.loadConfig()
                                nav.navigate("settings") { launchSingleTop = true }
                            },
                        )
                    }
                    composable("settings") {
                        SettingsScreen(
                            ui = settings,
                            snackbar = snackbar,
                            onBack = { nav.popBackStack() },
                            onTheme = vm::setTheme,
                            onNotify = { on -> vm.setNotify(on); if (on) requestNotifyPermission() },
                            onReload = vm::loadConfig,
                            onEdit = vm::edit,
                            onSave = vm::save,
                            onDiscard = vm::discardEdits,
                            onRunNow = vm::runNow,
                            onToken = vm::setToken,
                        )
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
