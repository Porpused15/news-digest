package io.github.porpused15.newsdigest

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
import kotlinx.coroutines.launch

private val GUTTER = 20.dp

/** The reading screen: masthead with date picker, one tab per level, stories in order. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DigestScreen(
    ui: DigestUi,
    snackbar: SnackbarHostState,
    onRefresh: () -> Unit,
    onSelectDate: (String) -> Unit,
    onFilter: (String, StoryFilter) -> Unit,
    onOpen: (String) -> Unit,
    onSettings: () -> Unit,
) {
    var showInfo by rememberSaveable { mutableStateOf(false) }

    Scaffold(
        topBar = { Masthead(ui, onSelectDate, onSettings) },
        snackbarHost = { SnackbarHost(snackbar) },
        containerColor = MaterialTheme.colorScheme.background,
    ) { pad ->
        val d = ui.digest
        Box(Modifier.padding(pad).fillMaxSize()) {
            when {
                d != null -> PullToRefreshBox(isRefreshing = ui.loading, onRefresh = onRefresh) {
                    Sections(d, ui.filters, onFilter, onOpen, onInfo = { showInfo = true })
                }
                ui.loading -> CircularProgressIndicator(Modifier.align(Alignment.Center))
                ui.error != null -> Message("Couldn't load the digest (${ui.error}).", "Try again", onRefresh)
                else -> Message("No digests yet. They appear here after the next morning run.", "Refresh", onRefresh)
            }
        }
    }

    if (showInfo && ui.digest != null) {
        ModalBottomSheet(onDismissRequest = { showInfo = false }) { DigestInfo(ui.digest) }
    }
}

@Composable
private fun Masthead(ui: DigestUi, onSelectDate: (String) -> Unit, onSettings: () -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box(
        Modifier.fillMaxWidth().statusBarsPadding().padding(top = 10.dp, bottom = 4.dp),
    ) {
        Column(Modifier.align(Alignment.Center), horizontalAlignment = Alignment.CenterHorizontally) {
            Text("News Digest", style = Type.masthead)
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

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun Sections(
    d: Digest,
    filters: Map<String, StoryFilter>,
    onFilter: (String, StoryFilter) -> Unit,
    onOpen: (String) -> Unit,
    onInfo: () -> Unit,
) {
    val sections = remember(d) { sectionsOf(d) }
    val pager = rememberPagerState { sections.size }
    val scope = rememberCoroutineScope()
    val page = pager.currentPage.coerceAtMost(sections.lastIndex)

    Column(Modifier.fillMaxSize()) {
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
        HorizontalPager(pager, Modifier.fillMaxSize(), key = { sections[it].key }) { i ->
            val s = sections[i]
            SectionPage(d, s, filters[s.key] ?: StoryFilter.All, { onFilter(s.key, it) }, onOpen, onInfo)
        }
    }
}

@Composable
private fun SectionPage(
    d: Digest,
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
        item(key = "filter") { FilterBar(d, s, filter, stories.size, onFilter) }
        if (stories.isEmpty()) item(key = "empty") {
            Text(
                if (s.stories.isEmpty()) "Nothing at this level today." else "Nothing for this filter.",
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
                "${d.scanned} articles scanned · About this digest",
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
private fun FilterBar(d: Digest, s: Section, filter: StoryFilter, count: Int, onFilter: (StoryFilter) -> Unit) {
    var open by remember { mutableStateOf(false) }
    val (topics, outlets) = remember(d, s) { filterChoices(d, s) }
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

@Composable
private fun DigestInfo(d: Digest) {
    val articles = d.stories.sumOf { it.articles.size }
    LazyColumn(contentPadding = PaddingValues(start = GUTTER, end = GUTTER, bottom = 32.dp)) {
        item {
            Text("About this digest", style = Type.sectionHeading)
            Spacer(Modifier.height(8.dp))
            Text(
                "${d.stories.size} stories ($articles articles) selected from ${d.scanned} scanned.",
                style = MaterialTheme.typography.bodyMedium,
            )
            Spacer(Modifier.height(16.dp))
            Text("In the feeds", style = MaterialTheme.typography.titleSmall)
        }
        itemsIndexed(outletStats(d)) { _, (outlet, scanned, picked) ->
            Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(outlet, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
                Text("$scanned scanned · $picked picked", style = Type.meta,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        if (d.errors.isNotEmpty()) {
            item {
                Spacer(Modifier.height(16.dp))
                Text("Feeds that failed", style = MaterialTheme.typography.titleSmall)
            }
            itemsIndexed(d.errors) { _, e ->
                Text(e, style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(vertical = 4.dp))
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
