package io.github.porpused15.editions

import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.ui.platform.LocalContext
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.SnackbarDuration
import androidx.compose.material3.SnackbarResult
import androidx.compose.material3.SwipeToDismissBox
import androidx.compose.material3.SwipeToDismissBoxValue
import androidx.compose.material3.SwipeToDismissBoxState
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.res.painterResource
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
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.material.icons.filled.Add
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

/** The swipes on stories and articles, and Undo. change applies an edit and returns the state before it. */
class Reading(
    val triage: Triage,
    val change: ((Triage) -> Triage) -> Triage,
    val restore: (Triage) -> Unit,
)

/** Shows a message with Undo; Undo puts back the state from before the swipe. */
typealias Undoable = (message: String, before: Triage) -> Unit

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
    onSaved: () -> Unit = {},
    onSearch: () -> Unit = {},
    onEditions: () -> Unit = {},
    onMove: (key: String, by: Int) -> Unit = { _, _ -> },
    onUnfollow: (key: String) -> Unit = {},
    reading: Reading = Reading(Triage(), { Triage() }, {}),
) {
    var showInfo by rememberSaveable { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val undo: Undoable = { message, before ->
        scope.launch {
            snackbar.currentSnackbarData?.dismiss()
            if (snackbar.showSnackbar(message, "Undo", duration = SnackbarDuration.Short) == SnackbarResult.ActionPerformed)
                reading.restore(before)
        }
    }

    // The whole header (masthead, banners, section tabs) slides away while reading down and comes
    // back on any scroll up (Material's enter-always behaviour). Sideways swipes belong to the
    // stories (read later, not interested), so sections change by tapping their tab; changing
    // section brings the header back.
    val collapse = TopAppBarDefaults.enterAlwaysScrollBehavior()
    val e = ui.edition
    val keys = e?.sections?.map { it.key }.orEmpty()
    // The tab being read, by key: it stays selected when tabs are moved, added or removed.
    var readingKey by rememberSaveable { mutableStateOf<String?>(null) }
    // A different set or order of tabs: fresh pager state, on the same tab where it still exists.
    val pager = key(keys) { rememberPagerState(keys.indexOf(readingKey).coerceAtLeast(0)) { keys.size } }
    LaunchedEffect(pager, pager.currentPage) { keys.getOrNull(pager.currentPage)?.let { readingKey = it } }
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
                        Masthead(ui, onSelectDate, onSettings, onSaved, onSearch, reading.triage.saved.size)
                        if (e != null) SectionHeader(e, pager, onEditions, onMove, onUnfollow)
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
                    Pages(e, pager, ui.filters, onFilter, onOpen, onInfo = { showInfo = true }, reading, undo)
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
private fun Masthead(
    ui: EditionUi, onSelectDate: (String) -> Unit, onSettings: () -> Unit, onSaved: () -> Unit,
    onSearch: () -> Unit, saved: Int,
) {
    var open by remember { mutableStateOf(false) }
    // Search on the left, Read later and Settings on the right; both sides reserve the same width so
    // the title stays centred, and the title shrinks (one line) rather than run under the icons.
    val side = 96.dp
    Row(
        Modifier.fillMaxWidth().padding(start = 4.dp, end = 4.dp, top = 10.dp, bottom = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.width(side)) {
            IconButton(onSearch) { Icon(Icons.Outlined.Search, contentDescription = "Search") }
        }
        Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
            BasicText(
                stringResource(R.string.app_name),
                style = Type.masthead.copy(color = MaterialTheme.colorScheme.onSurface),
                maxLines = 1,
                autoSize = TextAutoSize.StepBased(minFontSize = 16.sp, maxFontSize = Type.masthead.fontSize),
            )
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
                        maxLines = 1,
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
        Row(Modifier.width(side), horizontalArrangement = Arrangement.End) {
            IconButton(onSaved) {
                Icon(painterResource(R.drawable.ic_bookmark),
                    contentDescription = if (saved == 0) "Read later" else "Read later, $saved saved")
            }
            IconButton(onSettings) { Icon(Icons.Outlined.Settings, contentDescription = "Settings") }
        }
    }
}

/** Banners and the section tabs: part of the header, so they slide away with the masthead.
 *  One tab per followed edition; long-press one to move or unfollow it; + adds editions. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun SectionHeader(
    d: Edition, pager: PagerState, onEditions: () -> Unit,
    onMove: (String, Int) -> Unit, onUnfollow: (String) -> Unit,
) {
    val sections = d.sections
    val scope = rememberCoroutineScope()
    val page = pager.currentPage.coerceAtMost(sections.lastIndex)
    Column(Modifier.fillMaxWidth()) {
        if (d.saved) Banner("Offline · showing the saved copy")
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
                SectionTab(
                    s.label, selected = i == page,
                    canLeft = i > 0, canRight = i < sections.lastIndex, canUnfollow = sections.size > 1,
                    onClick = { scope.launch { pager.animateScrollToPage(i) } },
                    onMove = { by -> onMove(s.key, by) },
                    onUnfollow = { onUnfollow(s.key) },
                )
            }
            Box(Modifier.heightIn(min = 48.dp), contentAlignment = Alignment.Center) {
                IconButton(onEditions) {
                    Icon(Icons.Filled.Add, contentDescription = "Add editions",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
}

/** A tab: tap to read it, long-press for Move left, Move right and Unfollow. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun SectionTab(
    label: String, selected: Boolean, canLeft: Boolean, canRight: Boolean, canUnfollow: Boolean,
    onClick: () -> Unit, onMove: (Int) -> Unit, onUnfollow: () -> Unit,
) {
    var menu by remember { mutableStateOf(false) }
    Box(
        Modifier.heightIn(min = 48.dp)
            .combinedClickable(onLongClickLabel = "Move or unfollow", onLongClick = { menu = true }, onClick = onClick)
            .padding(horizontal = 16.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            label, style = MaterialTheme.typography.titleMedium, maxLines = 1,
            color = if (selected) MaterialTheme.colorScheme.onBackground else MaterialTheme.colorScheme.onSurfaceVariant,
        )
        DropdownMenu(menu, { menu = false }) {
            if (canLeft) DropdownMenuItem({ Text("Move left") }, { menu = false; onMove(-1) })
            if (canRight) DropdownMenuItem({ Text("Move right") }, { menu = false; onMove(1) })
            if (canUnfollow) DropdownMenuItem({ Text("Unfollow") }, { menu = false; onUnfollow() })
        }
    }
}

/** One page per section, changed with the tabs (sideways swipes are for the stories). */
@Composable
private fun Pages(
    d: Edition,
    pager: PagerState,
    filters: Map<String, StoryFilter>,
    onFilter: (String, StoryFilter) -> Unit,
    onOpen: (String) -> Unit,
    onInfo: () -> Unit,
    reading: Reading,
    undo: Undoable,
) {
    val sections = d.sections
    HorizontalPager(pager, Modifier.fillMaxSize(), userScrollEnabled = false, key = { sections[it].key }) { i ->
        val s = sections[i]
        SectionPage(d, s, filters[s.key] ?: StoryFilter.All, { onFilter(s.key, it) }, onOpen, onInfo, reading, undo)
    }
}

/** A tab: its stories as headlines under their topics; tap one to open it, swipe to put it aside. */
@Composable
private fun SectionPage(
    d: Edition,
    s: Section,
    filter: StoryFilter,
    onFilter: (StoryFilter) -> Unit,
    onOpen: (String) -> Unit,
    onInfo: () -> Unit,
    reading: Reading,
    undo: Undoable,
) {
    val shown = remember(s, filter, reading.triage) { reading.triage.shown(d.date, s, filter) }
    val groups = remember(shown, filter) {
        if (filter is StoryFilter.Topic) listOf("" to shown) else groupByTopic(shown, s.topicOrder)
    }
    val list = rememberLazyListState()
    LazyColumn(
        Modifier.fillMaxSize().scrollIndicator(list),
        state = list,
        contentPadding = PaddingValues(start = GUTTER, end = GUTTER, bottom = 24.dp),
    ) {
        item(key = "filter") { FilterBar(s, filter, shown.size, onFilter) }
        if (shown.isEmpty()) item(key = "empty") {
            Text(
                when {
                    s.status == SectionStatus.Failed -> "Couldn't load this section. Pull down to try again."
                    s.status == SectionStatus.Missing -> "Not published for this day."
                    s.stories.isEmpty() -> "Nothing at this level today."
                    filter == StoryFilter.All -> "You've gone through everything here."
                    else -> "Nothing for this filter."
                },
                style = Type.summary, color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(vertical = 32.dp),
            )
        }
        val leadKey = shown.firstOrNull()?.key.takeIf { filter == StoryFilter.All }
        groups.forEach { (topic, stories) ->
            if (topic.isNotBlank()) item(key = "topic:$topic") { TopicHeading(topic) }
            items(stories, key = { it.key }) { sh -> StoryRow(sh, sh.key == leadKey, d.date, s, onOpen, reading, undo) }
        }
        item(key = "footer") {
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

@Composable
private fun TopicHeading(topic: String) {
    Column(Modifier.fillMaxWidth().padding(top = 20.dp)) {
        Text(topic.uppercase(), style = Type.kicker, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Spacer(Modifier.height(6.dp))
        HorizontalDivider(color = MaterialTheme.colorScheme.outline)
    }
}

/**
 * A story: headline, picture and summary. Tap it and its articles drop down under it (tap again
 * to fold them). Swipe left: read later; swipe right: not interested; both with Undo.
 * Long press for the same plus Share.
 */
@Composable
private fun StoryRow(sh: Shown, lead: Boolean, date: String, s: Section, onOpen: (String) -> Unit, r: Reading, undo: Undoable) {
    var open by rememberSaveable(sh.key) { mutableStateOf(false) }
    val context = LocalContext.current
    val later = { undo("Saved to Read later", r.change { it.readLater(sh.key, date, s.label, sh.story) }) }
    val notInterested = { undo("Removed: not interested", r.change { it.notInterested(sh.key) }) }
    Swipeable(onLeft = later, onRight = notInterested) {
        Column(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.background)) {
            StoryCard(
                sh.story, lead, { open = !open },
                menu = listOf("Read later" to later, "Share" to { shareStory(context, sh.story) },
                    "Not interested" to notInterested),
            )
            AnimatedVisibility(open) {
                StoryArticles(sh.story) { a ->
                    val k = articleKey(sh.key, a)
                    ArticleSwipes(
                        onLeft = { undo("Article saved to Read later", r.change { it.readArticleLater(k, date, s.label, sh.story, a) }) },
                        onRight = { undo("Article removed", r.change { it.hideArticle(k) }) },
                    ) { ArticleLink(a, onOpen) }
                }
            }
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
        }
    }
}

/**
 * Headline, picture and summary. The tab's lead story gets a large headline and a full-width
 * picture with its credit; the others a thumbnail beside the headline. Tap: [onToggle];
 * long press: [menu].
 */
@Composable
internal fun StoryCard(
    story: Story,
    lead: Boolean,
    onToggle: () -> Unit,
    menu: List<Pair<String, () -> Unit>> = emptyList(),
) {
    var showMenu by remember { mutableStateOf(false) }
    val pic = story.picture
    Box {
        Column(
            Modifier.fillMaxWidth()
                .combinedClickable(
                    onClick = onToggle,
                    onClickLabel = "Show or hide the articles",
                    onLongClick = if (menu.isEmpty()) null else ({ showMenu = true }),
                    onLongClickLabel = "Story options",
                )
                .padding(vertical = 20.dp),
        ) {
            if (lead || pic == null) {
                Text(story.headline, style = if (lead) Type.leadHeadline else Type.headline)
            } else {
                // a thumbnail beside the headline keeps a long list compact
                Row(verticalAlignment = Alignment.Top) {
                    Text(story.headline, style = Type.headline, modifier = Modifier.weight(1f))
                    StoryPicture(pic, Modifier.padding(start = 14.dp, top = 4.dp).size(88.dp))
                }
            }
            if (story.summary.isNotBlank()) {  // empty when the articles say nothing beyond the headline
                Spacer(Modifier.height(8.dp))
                Text(story.summary, style = Type.summary, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            if (lead && pic != null) {
                Spacer(Modifier.height(16.dp))
                StoryPicture(pic, Modifier.fillMaxWidth().aspectRatio(16f / 9f), credit = true)
            }
        }
        DropdownMenu(showMenu, { showMenu = false }, Modifier.align(Alignment.TopEnd)) {
            menu.forEach { (label, action) -> DropdownMenuItem({ Text(label) }, { showMenu = false; action() }) }
        }
    }
}

/** What drops down when a story is tapped: each outlet's article. */
@Composable
internal fun StoryArticles(story: Story, article: @Composable (Article) -> Unit) {
    Column(Modifier.fillMaxWidth().padding(bottom = 16.dp)) {
        story.articles.forEach { a -> key(a.link) { article(a) } }
    }
}

/** The phone's share sheet with the story as text (shareText). */
internal fun shareStory(context: android.content.Context, story: Story) {
    val send = android.content.Intent(android.content.Intent.ACTION_SEND).setType("text/plain")
        .putExtra(android.content.Intent.EXTRA_SUBJECT, story.headline)
        .putExtra(android.content.Intent.EXTRA_TEXT, story.shareText())
    context.startActivity(android.content.Intent.createChooser(send, null))
}

/**
 * Swipe state that isn't saved. Material's rememberSwipeToDismissBoxState is saveable, and the
 * list keeps saved state by key: a story brought back by Undo came back still swiped away, and
 * was dismissed again at once.
 */
@Composable
private fun rememberSwipeState() = remember {
    SwipeToDismissBoxState(SwipeToDismissBoxValue.Settled, positionalThreshold = { it * 0.4f })
}

/** Sideways swipes on a story: left [onLeft] (read later), right [onRight] (not interested). */
@Composable
internal fun Swipeable(onLeft: () -> Unit, onRight: () -> Unit, content: @Composable () -> Unit) {
    val state = rememberSwipeState()
    SwipeToDismissBox(
        state,
        backgroundContent = { SwipeHint(state.dismissDirection, "Read later", "Not interested") },
        onDismiss = { v ->
            when (v) {
                SwipeToDismissBoxValue.EndToStart -> onLeft()
                SwipeToDismissBoxValue.StartToEnd -> onRight()
                SwipeToDismissBoxValue.Settled -> {}
            }
        },
    ) { content() }
}

/** The same for one article inside an opened story: left read later, right remove it. */
@Composable
private fun ArticleSwipes(onLeft: () -> Unit, onRight: () -> Unit, content: @Composable () -> Unit) {
    val state = rememberSwipeState()
    SwipeToDismissBox(
        state,
        backgroundContent = { SwipeHint(state.dismissDirection, "Read later", "Remove") },
        onDismiss = { v ->
            when (v) {
                SwipeToDismissBoxValue.EndToStart -> onLeft()
                SwipeToDismissBoxValue.StartToEnd -> onRight()
                SwipeToDismissBoxValue.Settled -> {}
            }
        },
    ) { Box(Modifier.background(MaterialTheme.colorScheme.background)) { content() } }
}

/** What's under a row while it's being swiped: which way does what. */
@Composable
private fun SwipeHint(direction: SwipeToDismissBoxValue, left: String, right: String) {
    if (direction == SwipeToDismissBoxValue.Settled) return
    val toLeft = direction == SwipeToDismissBoxValue.EndToStart
    Box(
        Modifier.fillMaxSize().background(
            if (toLeft) MaterialTheme.colorScheme.secondaryContainer else MaterialTheme.colorScheme.surfaceVariant
        ).padding(horizontal = 16.dp),
        contentAlignment = if (toLeft) Alignment.CenterEnd else Alignment.CenterStart,
    ) {
        Text(
            if (toLeft) left else right, style = MaterialTheme.typography.labelLarge,
            color = if (toLeft) MaterialTheme.colorScheme.onSecondaryContainer else MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

/** A thin bar on the right edge while scrolling: how far down the list you are. Fades out after. */
@Composable
internal fun Modifier.scrollIndicator(state: LazyListState): Modifier {
    val scrolling = state.isScrollInProgress
    val alpha by animateFloatAsState(
        if (scrolling) 1f else 0f,
        tween(durationMillis = if (scrolling) 150 else 500, delayMillis = if (scrolling) 0 else 800),
        label = "scrollbar",
    )
    val color = MaterialTheme.colorScheme.onSurfaceVariant
    return drawWithContent {
        drawContent()
        val info = state.layoutInfo
        val visible = info.visibleItemsInfo
        val total = info.totalItemsCount
        if (alpha == 0f || visible.isEmpty() || visible.size >= total) return@drawWithContent
        val first = state.firstVisibleItemIndex + state.firstVisibleItemScrollOffset / visible.first().size.coerceAtLeast(1).toFloat()
        val fraction = (first / (total - visible.size).coerceAtLeast(1)).coerceIn(0f, 1f)
        val thumb = 32.dp.toPx()  // a small pill, one size throughout: only its position moves
        val w = 4.dp.toPx()
        drawRoundRect(
            color.copy(alpha = 0.6f * alpha),
            topLeft = Offset(size.width - w - 3.dp.toPx(), (size.height - thumb) * fraction),
            size = Size(w, thumb),
            cornerRadius = CornerRadius(w / 2),
        )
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

/** The outlet's own picture, loaded from its server. Hidden if it fails to load. */
@Composable
internal fun StoryPicture(a: Article, modifier: Modifier, credit: Boolean = false) {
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
internal fun ArticleLink(a: Article, onOpen: (String) -> Unit) {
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
                "Summaries are written by a local LLM from the outlets' own headlines and descriptions, " +
                    "and can contain mistakes. Each story links the original articles: tap one to read it " +
                    "on the outlet's site.",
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
