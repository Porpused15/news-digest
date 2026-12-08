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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material3.Checkbox
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.semantics
import sh.calvin.reorderable.ReorderableItem
import sh.calvin.reorderable.rememberReorderableLazyListState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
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
private const val TAB = "t:"  // list keys of the "Your tabs" rows (the country lists use the bare keys)

/**
 * Choosing the editions to follow, in either country: International, national, provinces or
 * states, and their regions. Each followed edition is a tab. On first launch it's the start
 * screen (no back arrow); from the tabs' + and from Settings it's a normal screen with back.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PickerScreen(
    regions: Map<Country, RegionList>,
    error: String?,
    current: List<Followed>?,
    currentLanguage: String,
    onLoad: (Country) -> Unit,
    onBack: (() -> Unit)?,
    onDone: (List<Followed>, String) -> Unit,
) {
    val start = current ?: Country.default.let { listOf(Followed(it, "international"), Followed(it, it.nationalId)) }
    // the followed editions as keys ("ca/on", so the list survives rotation), in tab order
    var picked by rememberSaveable { mutableStateOf(start.map { it.key }) }
    var open by rememberSaveable { mutableStateOf(start.map { it.country.code }.distinct()) }
    var openProvinces by rememberSaveable { mutableStateOf(listOf<String>()) }
    var language by rememberSaveable { mutableStateOf(currentLanguage) }
    fun toggle(f: Followed) {
        picked = if (f.key in picked) picked - f.key
                  else ordered(picked.mapNotNull { Followed.parse(it) }, picked + f.key, regions).map { it.key }
    }
    fun move(from: Int, to: Int) {
        if (from in picked.indices && to in picked.indices) picked = picked.toMutableList().apply { add(to, removeAt(from)) }
    }
    val labels = levelsFor(picked.mapNotNull { Followed.parse(it) }, regions).associate { it.key to it.label }
    val listState = rememberLazyListState()
    val haptics = LocalHapticFeedback.current
    // Only the "Your tabs" rows move, and only among themselves.
    val reorder = rememberReorderableLazyListState(listState) { from, to ->
        val a = (from.key as? String)?.removePrefix(TAB)?.takeIf { from.key.toString().startsWith(TAB) }
        val b = (to.key as? String)?.removePrefix(TAB)?.takeIf { to.key.toString().startsWith(TAB) }
        if (a != null && b != null) {
            move(picked.indexOf(a), picked.indexOf(b))
            haptics.performHapticFeedback(HapticFeedbackType.SegmentFrequentTick)
        }
    }
    val anyFrench = picked.any { k -> Followed.parse(k)?.country?.languages.orEmpty().size > 1 }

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
            Surface(color = MaterialTheme.colorScheme.background) {
                Button(
                    onClick = { onDone(picked.mapNotNull { Followed.parse(it) }, language) },
                    enabled = picked.isNotEmpty(),
                    modifier = Modifier.fillMaxWidth().navigationBarsPadding()
                        .padding(horizontal = GUTTER, vertical = 12.dp),
                ) { Text(if (onBack == null) "Start reading" else "Done") }
            }
        },
        containerColor = MaterialTheme.colorScheme.background,
    ) { pad ->
        LazyColumn(
            Modifier.padding(pad).fillMaxSize(),
            state = listState,
            contentPadding = PaddingValues(start = GUTTER, end = GUTTER, bottom = 24.dp),
        ) {
            item {
                Text("Your editions", style = Type.pageTitle)
                Spacer(Modifier.height(8.dp))
                Text(
                    "Follow any editions, in either country. Each one is a tab, in the order below.",
                    style = Type.summary, color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                if (anyFrench) {
                    Heading("Summaries in")
                    Spacer(Modifier.height(12.dp))
                    Segments(LANGUAGES, language) { language = it }
                    Text("For Canadian editions; U.S. editions are in English.", style = Type.meta,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 6.dp))
                }
            }
            if (picked.isNotEmpty()) item(key = "h:tabs") { Heading("Your tabs") }
            for ((n, key) in picked.withIndex()) {
                item(key = TAB + key) {
                    ReorderableItem(reorder, key = TAB + key) { dragging ->
                        val label = labels[key] ?: Followed.parse(key)?.id?.uppercase() ?: key
                        Surface(shadowElevation = if (dragging) 4.dp else 0.dp, color = MaterialTheme.colorScheme.background) {
                            ListItem(
                                headlineContent = { Text(label) },
                                trailingContent = {
                                    IconButton(
                                        onClick = {},
                                        modifier = Modifier.draggableHandle(
                                            onDragStarted = { haptics.performHapticFeedback(HapticFeedbackType.GestureThresholdActivate) },
                                            onDragStopped = { haptics.performHapticFeedback(HapticFeedbackType.GestureEnd) },
                                        ),
                                    ) { Icon(painterResource(R.drawable.ic_drag_handle), contentDescription = "Drag to reorder $label") }
                                },
                                colors = ListItemDefaults.colors(containerColor = MaterialTheme.colorScheme.background),
                                // without dragging (TalkBack, switch access): the same moves as actions
                                modifier = Modifier.semantics {
                                    customActions = listOfNotNull(
                                        CustomAccessibilityAction("Move up") { move(n, n - 1); true }.takeIf { n > 0 },
                                        CustomAccessibilityAction("Move down") { move(n, n + 1); true }.takeIf { n < picked.lastIndex },
                                    )
                                },
                            )
                        }
                    }
                }
            }
            for (country in Country.entries) {
                val expanded = country.code in open
                val list = regions[country]
                val count = picked.count { it.startsWith(country.code + "/") }
                item(key = "c:" + country.code) {
                    Row(
                        Modifier.fillMaxWidth().padding(top = 20.dp)
                            .clickable { open = if (expanded) open - country.code else open + country.code }
                            .padding(vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(country.title, style = Type.sectionHeading)
                            if (count > 0) Text("$count followed", style = Type.meta,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        Icon(if (expanded) Icons.Filled.KeyboardArrowUp else Icons.Filled.KeyboardArrowDown,
                            contentDescription = if (expanded) "Hide ${country.title}" else "Show ${country.title}")
                    }
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                }
                if (!expanded) continue
                item(key = "l:" + country.code) { LaunchedEffect(list == null) { if (list == null) onLoad(country) } }
                when {
                    list == null && error != null -> item(key = "e:" + country.code) {
                        Column(Modifier.fillMaxWidth().padding(vertical = 24.dp),
                            horizontalAlignment = Alignment.CenterHorizontally) {
                            Text("Couldn't load the list of editions ($error).", style = Type.summary,
                                textAlign = TextAlign.Center)
                            Spacer(Modifier.height(16.dp))
                            Button({ onLoad(country) }) { Text("Try again") }
                        }
                    }
                    list == null -> item(key = "w:" + country.code) {
                        Column(Modifier.fillMaxWidth().padding(vertical = 24.dp),
                            horizontalAlignment = Alignment.CenterHorizontally) { CircularProgressIndicator() }
                    }
                    else -> {
                        val intl = Followed(country, "international")
                        val national = Followed(country, country.nationalId)
                        item(key = intl.key) { Check("International", null, intl.key in picked) { toggle(intl) } }
                        item(key = national.key) { Check(country.tab, null, national.key in picked) { toggle(national) } }
                        item(key = "h:" + country.code) { Heading(country.stateWord) }
                        for (p in list.provinces) {
                            val pf = Followed(country, p.code.lowercase())
                            val inside = list.regionsIn(p.code).filter { !it.wholeProvince }
                            val pOpen = pf.key in openProvinces
                            val followedInside = inside.count { Followed(country, it.id).key in picked }
                            item(key = pf.key) {
                                Check(p.name, if (followedInside > 0) "$followedInside ${country.regionWord.lowercase()}" +
                                    (if (followedInside > 1) "s" else "") + " followed" else null, pf.key in picked,
                                    expand = if (inside.isEmpty()) null else pOpen,
                                    onExpand = { openProvinces = if (pOpen) openProvinces - pf.key else openProvinces + pf.key },
                                ) { toggle(pf) }
                            }
                            if (pOpen) for (r in inside) {
                                val rf = Followed(country, r.id)
                                // Ottawa–Gatineau is under two provinces: one row each, same edition
                                item(key = pf.key + ">" + r.id) {
                                    Check(r.short, r.name.takeIf { it != r.short }, rf.key in picked, indent = true) { toggle(rf) }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

/**
 * The tab order after the picker: editions already followed keep their place; new ones go at
 * the end, broadest first (International, national, then each province with its regions).
 */
fun ordered(current: List<Followed>, picked: List<String>, regions: Map<Country, RegionList>): List<Followed> {
    val kept = current.filter { it.key in picked }
    val canonical = Country.entries.flatMap { c ->
        val list = regions[c]
        listOf(Followed(c, "international"), Followed(c, c.nationalId)) + list?.provinces.orEmpty().flatMap { p ->
            listOf(Followed(c, p.code.lowercase())) +
                list!!.regionsIn(p.code).filter { !it.wholeProvince }.map { Followed(c, it.id) }
        }.orEmpty()
    }.distinct()
    val added = canonical.filter { it.key in picked && it !in kept } +
        picked.mapNotNull { Followed.parse(it) }.filter { it !in kept && it !in canonical }
    return kept + added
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

/** A followable edition (Material list item with a checkbox): tap to follow or unfollow;
 *  [expand] (when not null) shows its regions. */
@Composable
private fun Check(
    label: String, detail: String?, checked: Boolean, indent: Boolean = false,
    expand: Boolean? = null, onExpand: () -> Unit = {}, onClick: () -> Unit,
) {
    ListItem(
        headlineContent = { Text(label) },
        supportingContent = detail?.let { { Text(it) } },
        leadingContent = { Checkbox(checked, onCheckedChange = null) },
        trailingContent = expand?.let { e ->
            {
                IconButton(onExpand) {
                    Icon(if (e) Icons.Filled.KeyboardArrowUp else Icons.Filled.KeyboardArrowDown,
                        contentDescription = if (e) "Hide regions of $label" else "Show regions of $label")
                }
            }
        },
        colors = ListItemDefaults.colors(containerColor = MaterialTheme.colorScheme.background),
        modifier = Modifier.toggleable(checked, role = Role.Checkbox, onValueChange = { onClick() })
            .padding(start = if (indent) 28.dp else 0.dp),
    )
}
