package io.github.porpused15.editions

import androidx.compose.foundation.clickable
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.size
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.sp
import coil3.compose.AsyncImage
import coil3.compose.LocalPlatformContext
import coil3.request.ImageRequest
import coil3.request.crossfade
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.animation.core.animate
import androidx.compose.foundation.pager.PagerState
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.PrimaryScrollableTabRow
import androidx.compose.material3.Scaffold
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.TopAppBarState
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.unit.Constraints
import kotlin.math.roundToInt
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRowDefaults
import androidx.compose.material3.TabRowDefaults.tabIndicatorOffset
import androidx.compose.material3.Text
import androidx.compose.material3.VerticalDivider
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.res.stringResource
import kotlinx.coroutines.launch

private val GUTTER = 20.dp

/** The reading screen: masthead with date picker, one tab per level of the reader's edition. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun EditionScreen(
    ui: EditionUi,
    snackbar: SnackbarHostState,
    onRefresh: () -> Unit,
    onSelectDate: (String) -> Unit,
    onFilter: (String, StoryFilter) -> Unit,
    onOpen: (String) -> Unit,
    onSettings: () -> Unit,
) {
    var showInfo by rememberSaveable { mutableStateOf(false) }

    // The whole header (masthead, banners, section tabs) slides away while reading down and comes
    // back on any scroll up (Material's enter-always behaviour). Sections change by swiping too,
    // and a swipe brings the header back so the new section's tab is on screen.
    val collapse = TopAppBarDefaults.enterAlwaysScrollBehavior()
    val e = ui.edition
    val keys = e?.sections?.map { it.key }.orEmpty()
    // A different edition can have a different number of tabs: fresh pager state.
    val pager = key(keys) { rememberPagerState { keys.size } }
    LaunchedEffect(pager, pager.currentPage) {
        val from = collapse.state.heightOffset
        if (from < 0f) animate(from, 0f) { v, _ -> collapse.state.heightOffset = v }
    }
    Scaffold(
        modifier = Modifier.nestedScroll(collapse.nestedScrollConnection),
        topBar = {
            Box(Modifier.statusBarsPadding()) {
                Collapsing(collapse.state) {
                    Column {
                        Masthead(ui, onSelectDate, onSettings)
                        if (e != null) SectionHeader(e, pager)
                    }
                }
            }
        },
        snackbarHost = { SnackbarHost(snackbar) },
        containerColor = MaterialTheme.colorScheme.background,
    ) { pad ->
        Box(Modifier.padding(pad).fillMaxSize()) {
            when {
                e != null -> PullToRefreshBox(isRefreshing = ui.loading, onRefresh = onRefresh) {
                    Pages(e, pager, ui.filters, onFilter, onOpen, onInfo = { showInfo = true })
                }
                ui.loading -> CircularProgressIndicator(Modifier.align(Alignment.Center))
                ui.error != null -> Message("Couldn't load the edition (${ui.error}).", "Try again", onRefresh)
                else -> Message("No editions yet. They appear here after the next morning run.", "Refresh", onRefresh)
            }
        }
    }

    if (showInfo && ui.edition != null) {
        ModalBottomSheet(onDismissRequest = { showInfo = false }) { EditionInfo(ui.edition) }
    }
}

/** Shows [content] at full height minus how far [state] says it has scrolled away (clipped). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun Collapsing(state: TopAppBarState, content: @Composable () -> Unit) {
    Layout(content, Modifier.clipToBounds()) { measurables, constraints ->
        val p = measurables.first().measure(constraints.copy(minHeight = 0, maxHeight = Constraints.Infinity))
        state.heightOffsetLimit = -p.height.toFloat()
        val h = (p.height + state.heightOffset).roundToInt().coerceIn(0, p.height)
        layout(p.width, h) { p.place(0, h - p.height) }
    }
}

@Composable
private fun Masthead(ui: EditionUi, onSelectDate: (String) -> Unit, onSettings: () -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box(
        Modifier.fillMaxWidth().padding(top = 10.dp, bottom = 4.dp),
    ) {
        Column(Modifier.align(Alignment.Center), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(stringResource(R.string.app_name), style = Type.masthead)
            Box {
                Row(
                    Modifier
                        .clickable(enabled = ui.dates.isNotEmpty()) { open = true }
                        .padding(start = 8.dp, top = 2.dp, bottom = 2.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        ui.date?.let { longDate(it) } ?: " ",
                        style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Icon(Icons.Filled.ArrowDropDown, contentDescription = "Choose date",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                DropdownMenu(open, { open = false }, Modifier.heightIn(max = 420.dp)) {
                    ui.dates.forEach { date ->
                        DropdownMenuItem(
                            text = {
                                Text(shortDate(date),
                                    fontWeight = if (date == ui.date) FontWeight.Bold else FontWeight.Normal)
                            },
                            onClick = { open = false; onSelectDate(date) },
                        )
                    }
                }
            }
        }
        IconButton(onSettings, Modifier.align(Alignment.CenterEnd).padding(end = 8.dp)) {
            Icon(Icons.Outlined.Settings, contentDescription = "Settings")
        }
    }
}

/** Banners and the section tabs: part of the header, so they slide away with the masthead. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun SectionHeader(d: Edition, pager: PagerState) {
    val sections = d.sections
    val scope = rememberCoroutineScope()
    val page = pager.currentPage.coerceAtMost(sections.lastIndex)
    Column(Modifier.fillMaxWidth()) {
        if (d.saved) Banner("Offline · showing the saved copy")
        if (sections.size > 1) {
            PrimaryScrollableTabRow(
                selectedTabIndex = page,
                edgePadding = GUTTER - 16.dp,
                containerColor = MaterialTheme.colorScheme.background,
                indicator = {
                    TabRowDefaults.PrimaryIndicator(
                        Modifier.tabIndicatorOffset(page, matchContentSize = true),
                        width = androidx.compose.ui.unit.Dp.Unspecified,
                        color = MaterialTheme.colorScheme.onBackground,
                    )
                },
            ) {
                sections.forEachIndexed { i, s ->
                    Tab(
                        selected = i == page,
                        onClick = { scope.launch { pager.animateScrollToPage(i) } },
                        selectedContentColor = MaterialTheme.colorScheme.onBackground,
                        unselectedContentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                        text = { Text(s.label, style = MaterialTheme.typography.titleMedium) },
                    )
                }
            }
        }
    }
}

/** One page per section, swiped left and right. */
@Composable
private fun Pages(
    d: Edition,
    pager: PagerState,
    filters: Map<String, StoryFilter>,
    onFilter: (String, StoryFilter) -> Unit,
    onOpen: (String) -> Unit,
    onInfo: () -> Unit,
) {
    val sections = d.sections
    HorizontalPager(pager, Modifier.fillMaxSize(), key = { sections[it].key }) { i ->
        val s = sections[i]
        SectionPage(d, s, filters[s.key] ?: StoryFilter.All, { onFilter(s.key, it) }, onOpen, onInfo)
    }
}

@Composable
private fun SectionPage(
    d: Edition,
    s: Section,
    filter: StoryFilter,
    onFilter: (StoryFilter) -> Unit,
    onOpen: (String) -> Unit,
    onInfo: () -> Unit,
) {
    val stories = remember(s, filter) { applyFilter(s.stories, filter) }
    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = GUTTER, end = GUTTER, bottom = 24.dp),
    ) {
        item(key = "filter") { FilterBar(s, filter, stories.size, onFilter) }
        if (stories.isEmpty()) item(key = "empty") {
            Text(
                when {
                    s.status == SectionStatus.Failed -> "Couldn't load this section. Pull down to try again."
                    s.status == SectionStatus.Missing -> "Not published for this day."
                    s.stories.isEmpty() -> "Nothing at this level today."
                    else -> "Nothing for this filter."
                },
                style = Type.summary, color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(vertical = 32.dp),
            )
        }
        itemsIndexed(stories, key = { i, st -> "$i:${st.headline}" }) { i, st ->
            if (i > 0) HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            StoryItem(st, lead = i == 0 && filter == StoryFilter.All, showTopic = filter !is StoryFilter.Topic, onOpen)
        }
        item(key = "footer") {
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            Text(
                "About this edition",
                style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.fillMaxWidth().clickable(onClick = onInfo).padding(vertical = 20.dp)
                    .navigationBarsPadding(),
                textAlign = TextAlign.Center,
            )
        }
    }
}

/** "All stories ▾" — narrows the tab to one topic or one outlet. */
@Composable
private fun FilterBar(s: Section, filter: StoryFilter, count: Int, onFilter: (StoryFilter) -> Unit) {
    var open by remember { mutableStateOf(false) }
    val (topics, outlets) = remember(s) { filterChoices(s) }
    Row(
        Modifier.fillMaxWidth().padding(top = 8.dp, bottom = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Box {
            Row(
                Modifier.clickable(enabled = s.stories.isNotEmpty()) { open = true }.padding(vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(filter.label, style = MaterialTheme.typography.labelLarge)
                Icon(Icons.Filled.ArrowDropDown, contentDescription = "Filter")
            }
            DropdownMenu(open, { open = false }, Modifier.heightIn(max = 480.dp)) {
                fun pick(f: StoryFilter) { open = false; onFilter(f) }
                DropdownMenuItem({ Text("All stories") }, { pick(StoryFilter.All) })
                if (topics.isNotEmpty()) {
                    MenuHeading("Topics")
                    topics.forEach { t -> DropdownMenuItem({ Text(t) }, { pick(StoryFilter.Topic(t)) }) }
                }
                if (outlets.isNotEmpty()) {
                    MenuHeading("Outlets")
                    outlets.forEach { o -> DropdownMenuItem({ Text(o) }, { pick(StoryFilter.Outlet(o)) }) }
                }
            }
        }
        Text(
            "$count ${if (count == 1) "story" else "stories"}",
            style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun MenuHeading(text: String) {
    HorizontalDivider()
    Text(
        text.uppercase(), style = Type.kicker, color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(start = 12.dp, top = 12.dp, bottom = 4.dp),
    )
}

@Composable
private fun StoryItem(s: Story, lead: Boolean, showTopic: Boolean, onOpen: (String) -> Unit) {
    val pic = s.picture
    Column(Modifier.fillMaxWidth().padding(vertical = 20.dp)) {
        if (showTopic && s.topic.isNotBlank()) {
            Text(s.topic.uppercase(), style = Type.kicker, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Spacer(Modifier.height(6.dp))
        }
        if (lead || pic == null) {
            Text(s.headline, style = if (lead) Type.leadHeadline else Type.headline)
        } else {
            // Other stories: thumbnail beside the headline keeps a long list compact.
            Row(verticalAlignment = Alignment.Top) {
                Text(s.headline, style = Type.headline, modifier = Modifier.weight(1f))
                StoryPicture(pic, Modifier.padding(start = 14.dp, top = 4.dp).size(88.dp))
            }
        }
        Spacer(Modifier.height(8.dp))
        Text(s.summary, style = Type.summary, color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (lead && pic != null) {
            // Lead story of the tab: full-width picture with its credit, as in a newspaper.
            Spacer(Modifier.height(16.dp))
            StoryPicture(pic, Modifier.fillMaxWidth().aspectRatio(16f / 9f), credit = true)
        }
        Spacer(Modifier.height(10.dp))
        s.articles.forEach { a -> ArticleLink(a, onOpen) }
    }
}

/** The outlet's own picture, loaded from its server. Hidden if it fails to load. */
@Composable
private fun StoryPicture(a: Article, modifier: Modifier, credit: Boolean = false) {
    var failed by remember(a.image) { mutableStateOf(false) }
    if (failed) return
    Column {
        AsyncImage(
            model = ImageRequest.Builder(LocalPlatformContext.current).data(a.image).crossfade(true).build(),
            contentDescription = null,
            contentScale = ContentScale.Crop,
            onError = { failed = true },
            modifier = modifier.background(MaterialTheme.colorScheme.surfaceVariant),
        )
        val c = a.imageCredit
        if (credit && !c.isNullOrBlank()) {
            Text(
                c, style = Type.meta.copy(fontSize = 11.sp), color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.End, modifier = Modifier.fillMaxWidth().padding(top = 4.dp),
            )
        }
    }
}

/** One outlet's article: byline, title, and (when there are several) how it differs. */
@Composable
private fun ArticleLink(a: Article, onOpen: (String) -> Unit) {
    Row(
        Modifier.fillMaxWidth().height(IntrinsicSize.Min).clickable { onOpen(a.link) }.padding(vertical = 8.dp),
    ) {
        VerticalDivider(thickness = 2.dp, color = MaterialTheme.colorScheme.outline)
        Spacer(Modifier.width(12.dp))
        Column {
            Text(a.byline, style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(a.title, style = Type.articleTitle)
            if (!a.angle.isNullOrBlank()) {
                Text(a.angle, style = Type.meta.copy(fontStyle = FontStyle.Italic),
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

/** A note above the tabs: the edition shown is the phone's saved copy (no connection). */
@Composable
private fun Banner(text: String) {
    Text(
        text, style = Type.meta, color = MaterialTheme.colorScheme.onSecondaryContainer,
        textAlign = TextAlign.Center,
        modifier = Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.secondaryContainer)
            .padding(horizontal = GUTTER, vertical = 6.dp),
    )
}

@Composable
private fun EditionInfo(e: Edition) {
    val articles = e.sections.sumOf { s -> s.stories.sumOf { it.articles.size } }
    LazyColumn(contentPadding = PaddingValues(start = GUTTER, end = GUTTER, bottom = 32.dp)) {
        item {
            Text("About this edition", style = Type.sectionHeading)
            Spacer(Modifier.height(8.dp))
            Text(
                "${e.storyCount} stories, linking $articles articles" +
                    (if (e.scanned > 0) ", chosen from ${e.scanned} published in the last day." else "."),
                style = MaterialTheme.typography.bodyMedium,
            )
            Spacer(Modifier.height(12.dp))
            Text(
                "Stories are selected, grouped and summarized by an AI model from the outlets' own " +
                    "headlines and descriptions, and can contain mistakes. Each story links the original " +
                    "articles: tap one to read it on the outlet's site.",
                style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(16.dp))
            Text("Outlets in this edition", style = MaterialTheme.typography.titleSmall)
        }
        itemsIndexed(outletCounts(e)) { _, (outlet, n) ->
            Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(outlet, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
                Text("$n ${if (n == 1) "article" else "articles"}", style = Type.meta,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
private fun Message(text: String, action: String, onAction: () -> Unit) {
    Column(
        Modifier.fillMaxSize().padding(32.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(text, style = Type.summary, textAlign = TextAlign.Center)
        Spacer(Modifier.height(16.dp))
        Button(onAction) { Text(action) }
    }
}
