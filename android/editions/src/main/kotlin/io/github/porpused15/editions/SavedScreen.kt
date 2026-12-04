package io.github.porpused15.editions

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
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
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

private val GUTTER = 20.dp

/** Read later: stories and single articles swiped left, newest first. Swipe either way to remove. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SavedScreen(reading: Reading, onOpen: (String) -> Unit, onBack: () -> Unit) {
    val snackbar = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    fun remove(item: SavedItem) {
        val before = reading.change { it.unsave(item.key) }
        scope.launch {
            snackbar.currentSnackbarData?.dismiss()
            if (snackbar.showSnackbar("Removed from Read later", "Undo", duration = SnackbarDuration.Short) ==
                SnackbarResult.ActionPerformed) reading.restore(before)
        }
    }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Read later") },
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
            if (reading.triage.saved.isEmpty()) item {
                Text(
                    "Nothing saved. Swipe a story or an article to the left to keep it here.",
                    style = Type.summary, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(vertical = 32.dp),
                )
            }
            items(reading.triage.saved, key = { it.key }) { item ->
                var open by rememberSaveable(item.key) { mutableStateOf(false) }
                Swipeable(onLeft = { remove(item) }, onRight = { remove(item) }) {
                    Column(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.background)) {
                        Text(
                            "${item.section} · ${shortDate(item.date)}" + if (item.oneArticle) " · one article" else "",
                            style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(top = 14.dp),
                        )
                        StoryHeadline(
                            item.story, open, { open = !open },
                            menu = listOf("Share" to { shareStory(context, item.story) }, "Remove" to { remove(item) }),
                        )
                        AnimatedVisibility(open) {
                            StoryDetail(item.story, onOpen) { a -> ArticleLink(a, onOpen) }
                        }
                        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                    }
                }
            }
        }
    }
}
