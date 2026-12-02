package io.github.porpused15.editions

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectable
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.RadioButtonDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp

private val GUTTER = 20.dp

/**
 * Choosing the edition: a province, then a region in it. On first launch it's the start
 * screen (no back arrow); from Settings it's a normal screen with back.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PickerScreen(
    regions: Map<Country, RegionList>,
    error: String?,
    current: Choice?,
    currentLanguage: String,
    onLoad: (Country) -> Unit,
    onBack: (() -> Unit)?,
    onDone: (Choice, String) -> Unit,
) {
    var countryCode by rememberSaveable { mutableStateOf((current?.country ?: Country.default).code) }
    val country = Country.of(countryCode) ?: Country.CA
    var language by rememberSaveable { mutableStateOf(currentLanguage) }
    var province by rememberSaveable { mutableStateOf(current?.province) }
    var region by rememberSaveable { mutableStateOf(current?.region) }
    val list = regions[country]
    LaunchedEffect(country, list == null) { if (list == null) onLoad(country) }

    val inProvince = province?.let { list?.regionsIn(it) }.orEmpty()
        .sortedBy { it.wholeProvince }  // "Elsewhere in <state>" after the metros
    // A province that is a single region (PEI, the territories, a US state without a metro)
    // needs no second choice.
    val chosenRegion = region?.takeIf { r -> inProvince.any { it.id == r } }
        ?: inProvince.singleOrNull()?.id
    val languages = country.languages

    Scaffold(
        topBar = {
            TopAppBar(
                title = {},
                navigationIcon = {
                    if (onBack != null) IconButton(onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            )
        },
        bottomBar = {
            if (list != null) Surface(color = MaterialTheme.colorScheme.background) {
                Button(
                    onClick = {
                        val lang = language.takeIf { l -> languages.any { it.first == l } } ?: "en"
                        onDone(Choice(province!!, chosenRegion!!, country), lang)
                    },
                    enabled = province != null && chosenRegion != null,
                    modifier = Modifier.fillMaxWidth().navigationBarsPadding()
                        .padding(horizontal = GUTTER, vertical = 12.dp),
                ) { Text(if (onBack == null) "Start reading" else "Done") }
            }
        },
        containerColor = MaterialTheme.colorScheme.background,
    ) { pad ->
        LazyColumn(
            Modifier.padding(pad).fillMaxSize(),
            contentPadding = PaddingValues(start = GUTTER, end = GUTTER, bottom = 24.dp),
        ) {
            item {
                Text("Your edition", style = Type.pageTitle)
                Spacer(Modifier.height(8.dp))
                Text(country.blurb, style = Type.summary, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Heading("Country")
                Spacer(Modifier.height(12.dp))
                Segments(Country.entries.map { it.code to it.title }, countryCode) {
                    if (it != countryCode) { countryCode = it; province = null; region = null }
                }
                if (languages.size > 1) {
                    Heading("Summaries in")
                    Spacer(Modifier.height(12.dp))
                    Segments(languages, language) { language = it }
                }
                Heading(country.stateWord)
            }
            when {
                list == null && error != null -> item {
                    Column(Modifier.fillMaxWidth().padding(vertical = 24.dp),
                        horizontalAlignment = Alignment.CenterHorizontally) {
                        Text("Couldn't load the list of editions ($error).", style = Type.summary,
                            textAlign = TextAlign.Center)
                        Spacer(Modifier.height(16.dp))
                        Button({ onLoad(country) }) { Text("Try again") }
                    }
                }
                list == null -> item {
                    Column(Modifier.fillMaxWidth().padding(vertical = 24.dp),
                        horizontalAlignment = Alignment.CenterHorizontally) { CircularProgressIndicator() }
                }
                else -> {
                    val picked = province?.let { list.province(it) }
                    if (picked == null) {
                        items(list.provinces, key = { "p:" + it.code }) { p ->
                            Choice(p.name, null, selected = false) { province = p.code; region = null }
                        }
                    } else {
                        // Once chosen, the province folds to one row so its regions are on screen.
                        item(key = "picked") {
                            Row(
                                Modifier.fillMaxWidth().clickable { province = null; region = null }
                                    .padding(vertical = 10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text(picked.name, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
                                Text("Change", style = MaterialTheme.typography.labelLarge)
                            }
                        }
                        if (inProvince.size > 1) {
                            item { Heading(country.regionWord) }
                            items(inProvince, key = { "r:" + it.id }) { r ->
                                // the state edition alone, for everywhere outside its metro areas
                                val label = if (r.wholeProvince) "Elsewhere in ${picked.name}" else r.short
                                val detail = r.name.takeIf { !r.wholeProvince && it != r.short }
                                Choice(label, detail, selected = chosenRegion == r.id) { region = r.id }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun Segments(options: List<Pair<String, String>>, selected: String, onSelect: (String) -> Unit) {
    SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
        options.forEachIndexed { i, (code, name) ->
            SegmentedButton(
                selected = selected == code,
                onClick = { onSelect(code) },
                shape = SegmentedButtonDefaults.itemShape(i, options.size),
                colors = SegmentedButtonDefaults.colors(
                    activeContainerColor = MaterialTheme.colorScheme.primary,
                    activeContentColor = MaterialTheme.colorScheme.onPrimary,
                ),
                icon = {},
            ) { Text(name) }
        }
    }
}

@Composable
private fun Heading(text: String) {
    Text(
        text.uppercase(), style = Type.kicker, color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(top = 28.dp, bottom = 4.dp),
    )
    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
}

@Composable
private fun Choice(label: String, detail: String?, selected: Boolean, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().selectable(selected, role = Role.RadioButton, onClick = onClick)
            .padding(vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(label, style = MaterialTheme.typography.bodyLarge)
            if (detail != null) {
                Text(detail, style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        RadioButton(
            selected = selected, onClick = null,
            colors = RadioButtonDefaults.colors(selectedColor = MaterialTheme.colorScheme.onBackground),
        )
    }
}
