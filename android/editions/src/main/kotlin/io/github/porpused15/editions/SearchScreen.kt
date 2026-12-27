package io.github.porpused15.editions

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarDuration
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.SnackbarResult
import androidx.compose.material3.Text
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

private val GUTTER = 20.dp

/**
 * Search over what's on the phone: the reader's edition for each saved day, then Read later.
 * Results look like the edition's stories (tap for the articles, long press for Read later or
 * Share), under the day and tab they came from. No swipes: a stray swipe shouldn't put away
 * something just found.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SearchScreen(days: List<Edition>?, reading: Reading, onOpen: (String) -> Unit, onBack: () -> Unit) {
    var query by rememberSaveable { mutableStateOf("") }
    val hits = remember(query, days, reading.triage.saved) { search(query, days.orEmpty(), reading.triage.saved) }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
    val snackbar = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()
    val context = LocalContext.current

    Scaffold(
        contentWindowInsets = ContentInsets,
        topBar = {
            TopAppBar(
                title = {
                    TextField(
                        query, { query = it },
                        placeholder = { Text("Search saved editions") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                        trailingIcon = {
                            if (query.isNotEmpty()) IconButton({ query = "" }) {
                                Icon(Icons.Filled.Close, contentDescription = "Clear")
                            }
                        },
                        colors = TextFieldDefaults.colors(
                            focusedContainerColor = Color.Transparent, unfocusedContainerColor = Color.Transparent,
                            focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent,
                        ),
                        modifier = Modifier.fillMaxWidth().focusRequester(focus),
                    )
                },
                navigationIcon = {
                    IconButton(onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back") }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            )
        },
        snackbarHost = { SnackbarHost(snackbar) },
        containerColor = MaterialTheme.colorScheme.background,
    ) { pad ->
        val list = rememberLazyListState()
        LazyColumn(
            Modifier.padding(pad).fillMaxSize().scrollIndicator(list),
            state = list,
            contentPadding = PaddingValues(start = GUTTER, end = GUTTER, bottom = 32.dp),
        ) {
            when {
                days == null -> item { CircularProgressIndicator(Modifier.padding(vertical = 32.dp)) }
                query.isBlank() -> item {
                    Text(
                        "Searches headlines, summaries and outlets in the editions saved on this phone " +
                            "(${days.size} ${if (days.size == 1) "day" else "days"}) and in Read later.",
                        style = Type.summary, color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(vertical = 24.dp),
                    )
                }
                hits.isEmpty() -> item {
                    Text("Nothing found.", style = Type.summary, color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(vertical = 24.dp))
                }
                else -> item {
                    Text("${hits.size} ${if (hits.size == 1) "story" else "stories"}", style = Type.meta,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 12.dp))
                }
            }
            items(hits, key = { (if (it.saved) "s:" else "e:") + storyKey(it.date, it.sectionKey, it.story) }) { hit ->
                var open by rememberSaveable(hit.date + hit.story.headline) { mutableStateOf(false) }
                val later = {
                    val key = storyKey(hit.date, hit.sectionKey, hit.story)
                    val before = reading.change { it.readLater(key, hit.date, hit.section, hit.story) }
                    scope.launch {
                        snackbar.currentSnackbarData?.dismiss()
                        if (snackbar.showSnackbar("Saved to Read later", "Undo", duration = SnackbarDuration.Short) ==
                            SnackbarResult.ActionPerformed) reading.restore(before)
                    }
                    Unit
                }
                Column(Modifier.fillMaxWidth()) {
                    Text(
                        (if (hit.saved) "Read later · " else "") + "${hit.section} · ${shortDate(hit.date)}",
                        style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(top = 16.dp),
                    )
                    StoryCard(
                        hit.story, lead = false, { open = !open },
                        menu = listOfNotNull(
                            ("Read later" to later).takeIf { !hit.saved },
                            "Share" to { shareStory(context, hit.story) },
                        ),
                    )
                    AnimatedVisibility(open) { StoryArticles(hit.story) { a -> ArticleLink(a, onOpen) } }
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                }
            }
        }
    }
}
