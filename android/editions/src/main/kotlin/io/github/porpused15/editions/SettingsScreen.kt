package io.github.porpused15.editions

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.pm.PackageInfoCompat
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

private val GUTTER = 20.dp

/** Settings: its own screen (back arrow). Only what's on this phone: edition and display. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    ui: AppUi,
    onBack: () -> Unit,
    onEdition: () -> Unit,
    onTheme: (String) -> Unit,
    onNotify: (Boolean) -> Unit,
    onPrivacy: () -> Unit = {},
) {
    Scaffold(
        topBar = {
            TopAppBar(
                title = {},
                navigationIcon = {
                    IconButton(onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back") }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            )
        },
        containerColor = MaterialTheme.colorScheme.background,
    ) { pad ->
        LazyColumn(
            Modifier.padding(pad).fillMaxSize(),
            contentPadding = PaddingValues(start = GUTTER, end = GUTTER, bottom = 32.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item { Text("Settings", style = Type.pageTitle, modifier = Modifier.padding(bottom = 8.dp)) }

            item {
                Section("Edition") {
                    val c = ui.choice
                    val r = ui.chosenRegions
                    val province = c?.let { r?.province(it.province)?.name ?: it.province } ?: "Not chosen"
                    val region = c?.let { ch -> r?.region(ch.region)?.let { if (it.wholeProvince) null else it.short } }
                    // the language only where the country publishes in more than one
                    val lang = c?.country?.languages?.takeIf { it.size > 1 }
                        ?.firstOrNull { it.first == ui.language }?.second
                    val detail = listOfNotNull(c?.country?.title, region, lang?.let { "Summaries in $it" })
                        .joinToString(" · ")
                    Row(
                        Modifier.fillMaxWidth().clickable(onClick = onEdition).padding(vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(province, style = MaterialTheme.typography.bodyLarge)
                            Text(detail, style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = "Change edition",
                            tint = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }

            item {
                Section("This phone") {
                    Text("Theme", style = MaterialTheme.typography.labelLarge, modifier = Modifier.padding(bottom = 8.dp))
                    SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                        Prefs.THEMES.forEachIndexed { i, t ->
                            SegmentedButton(
                                selected = ui.theme == t,
                                onClick = { onTheme(t) },
                                shape = SegmentedButtonDefaults.itemShape(i, Prefs.THEMES.size),
                                colors = SegmentedButtonDefaults.colors(
                                    activeContainerColor = MaterialTheme.colorScheme.primary,
                                    activeContentColor = MaterialTheme.colorScheme.onPrimary,
                                    inactiveContainerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
                                ),
                                icon = {},
                            ) { Text(t) }
                        }
                    }
                    Spacer(Modifier.height(8.dp))
                    Row(
                        Modifier.fillMaxWidth().clickable { onNotify(!ui.notifyOn) }.padding(vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text("Morning notification", style = MaterialTheme.typography.bodyLarge)
                            Text("When today's edition is out", style = Type.meta,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        Switch(ui.notifyOn, onNotify)
                    }
                }
            }

            item {
                Section("About") {
                    Text(
                        "Each morning's edition is selected, grouped and summarized by an AI model from " +
                            "national, local and international news feeds. Summaries can contain mistakes; every " +
                            "story links the original articles on the outlets' sites.",
                        style = MaterialTheme.typography.bodyMedium,
                    )
                    val ctx = LocalContext.current
                    val version = remember {
                        runCatching { ctx.packageManager.getPackageInfo(ctx.packageName, 0) }.getOrNull()
                            ?.let { "Version ${it.versionName} (${PackageInfoCompat.getLongVersionCode(it)})" }
                    }
                    Spacer(Modifier.height(12.dp))
                    Text(
                        "Privacy policy", style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.clickable(onClick = onPrivacy).padding(vertical = 4.dp),
                    )
                    if (version != null) {
                        Spacer(Modifier.height(12.dp))
                        Text(version, style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }
        }
    }
}

@Composable
private fun Section(title: String, content: @Composable ColumnScope.() -> Unit) {
    Column {
        Text(title, style = Type.sectionHeading, modifier = Modifier.padding(top = 12.dp, bottom = 10.dp))
        Surface(
            color = MaterialTheme.colorScheme.surfaceContainerHigh,
            // Explicit: in the dark scheme this colour equals surfaceVariant, which would
            // otherwise give the panel's text the grey "variant" colour.
            contentColor = MaterialTheme.colorScheme.onSurface,
            shape = RoundedCornerShape(8.dp),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(Modifier.padding(16.dp), content = content)
        }
    }
}
