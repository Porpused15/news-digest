package io.github.porpused15.newsdigest

import androidx.compose.animation.AnimatedVisibility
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
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExposedDropdownMenu
import androidx.compose.material3.ExposedDropdownMenuAnchorType
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp

private val GUTTER = 20.dp

/** Settings: its own screen (back arrow), not a tab. Sections in rounded panels. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    ui: SettingsUi,
    snackbar: SnackbarHostState,
    onBack: () -> Unit,
    onTheme: (String) -> Unit,
    onNotify: (Boolean) -> Unit,
    onReload: () -> Unit,
    onEdit: ((Settings) -> Settings) -> Unit,
    onSave: () -> Unit,
    onDiscard: () -> Unit,
    onRunNow: () -> Unit,
    onToken: (String) -> Unit,
) {
    // Source being edited: null = dialog closed, "" = adding a new one.
    var editing by rememberSaveable { mutableStateOf<String?>(null) }
    val canEdit = ui.hasToken && ui.tokenStatus != TokenStatus.Invalid && ui.tokenStatus != TokenStatus.NoAccess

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
        bottomBar = {
            AnimatedVisibility(ui.dirty) {
                Surface(color = MaterialTheme.colorScheme.surfaceContainer, tonalElevation = 3.dp) {
                    Row(
                        Modifier.fillMaxWidth().navigationBarsPadding().padding(horizontal = GUTTER, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text("Unsaved changes", Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                        TextButton(onDiscard) { Text("Discard") }
                        Spacer(Modifier.width(8.dp))
                        Button(onSave, enabled = !ui.saving) { Text(if (ui.saving) "Saving…" else "Save") }
                    }
                }
            }
        },
        snackbarHost = { SnackbarHost(snackbar) },
        containerColor = MaterialTheme.colorScheme.background,
    ) { pad ->
        LazyColumn(
            Modifier.padding(pad).fillMaxSize(),
            contentPadding = PaddingValues(start = GUTTER, end = GUTTER, bottom = 32.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item { Text("Settings", style = Type.pageTitle, modifier = Modifier.padding(bottom = 8.dp)) }

            item {
                Section("This phone") {
                    Label("Theme")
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
                    SwitchRow("Morning notification", "When today's digest is out", ui.notifyOn, true, onNotify)
                }
            }

            item {
                Section("Delivery") {
                    val s = ui.edit
                    when {
                        ui.loading -> Loading()
                        s == null -> Retry(ui.error?.let { "Couldn't load settings ($it)." } ?: "Settings not loaded.", onReload)
                        else -> {
                            if (!canEdit) Hint("Add a GitHub token below to change these.")
                            Choice("Send around", hourLabel(s.sendHour), (0..23).map(::hourLabel), canEdit) { i ->
                                onEdit { it.copy(sendHour = i) }
                            }
                            Choice("Summary language", s.language, LANGUAGES, canEdit) { i ->
                                onEdit { it.copy(language = LANGUAGES[i]) }
                            }
                            Choice("Look back", "${s.lookbackHours} hours", LOOKBACKS.map { "$it hours" }, canEdit) { i ->
                                onEdit { it.copy(lookbackHours = LOOKBACKS[i]) }
                            }
                            SwitchRow("Send email", null, s.emailEnabled, canEdit) { on -> onEdit { it.copy(emailEnabled = on) } }
                            val groups = EMAIL_GROUPINGS.map { it.replaceFirstChar(Char::titlecase) }
                            Choice("Email grouped by", s.emailGroupBy.replaceFirstChar(Char::titlecase), groups,
                                canEdit && s.emailEnabled) { i -> onEdit { it.copy(emailGroupBy = EMAIL_GROUPINGS[i]) } }
                        }
                    }
                }
            }

            item {
                Section("Sources") {
                    val s = ui.edit
                    when {
                        ui.loading -> Loading()
                        s == null -> Retry("Sources not loaded.", onReload)
                        else -> {
                            s.sources.forEachIndexed { i, src ->
                                if (i > 0) HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                                Row(
                                    Modifier.fillMaxWidth().clickable(enabled = canEdit) { editing = src.name }
                                        .padding(vertical = 12.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Column(Modifier.weight(1f)) {
                                        Text(src.name, style = MaterialTheme.typography.bodyLarge)
                                        Text("${src.urls.size} ${if (src.urls.size == 1) "feed" else "feeds"}",
                                            style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                    }
                                    if (canEdit) Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null,
                                        tint = MaterialTheme.colorScheme.onSurfaceVariant)
                                }
                            }
                            Spacer(Modifier.height(8.dp))
                            OutlinedButton({ editing = "" }, enabled = canEdit) { Text("Add source") }
                        }
                    }
                }
            }

            item {
                Section("Run now") {
                    Hint("Runs today's digest again right away. It also sends the email.")
                    OutlinedButton(onRunNow, enabled = canEdit) { Text("Run digest now") }
                }
            }

            item { TokenSection(ui, onToken) }
        }
    }

    val e = ui.edit
    if (editing != null && e != null) {
        SourceDialog(
            original = e.sources.firstOrNull { it.name == editing },
            onDismiss = { editing = null },
            onDelete = { name -> onEdit { s -> s.copy(sources = s.sources.filter { it.name != name }) }; editing = null },
            onDone = { src -> val from = editing; onEdit { s -> s.copy(sources = upsertSource(s.sources, from?.ifEmpty { null }, src)) }; editing = null },
        )
    }
}

@Composable
private fun TokenSection(ui: SettingsUi, onToken: (String) -> Unit) {
    var text by rememberSaveable { mutableStateOf("") }
    Section("GitHub access") {
        Hint("Needed to change settings and run the digest. Reading works without it. " +
            "Use a token for news-digest-config only (Contents and Actions: read and write).")
        OutlinedTextField(
            value = text,
            onValueChange = { text = it },
            label = { Text(if (ui.hasToken) "Replace token" else "Paste token") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
            modifier = Modifier.fillMaxWidth(),
        )
        Spacer(Modifier.height(8.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Button({ onToken(text); text = "" }, enabled = text.isNotBlank()) { Text("Save token") }
            if (ui.hasToken) {
                Spacer(Modifier.width(8.dp))
                TextButton({ onToken(""); text = "" }) { Text("Remove") }
            }
        }
        Spacer(Modifier.height(8.dp))
        val status = when (ui.tokenStatus) {
            TokenStatus.None -> "No token saved."
            TokenStatus.Checking -> "Checking token…"
            TokenStatus.Working -> "✓ Token saved and working."
            TokenStatus.Invalid -> "✗ Token expired or invalid. Create a new one on GitHub and paste it above."
            TokenStatus.NoAccess -> "✗ This token can't reach news-digest-config."
            TokenStatus.Offline -> "Couldn't check the token (no connection). It's saved."
        }
        Text(status, style = MaterialTheme.typography.bodyMedium,
            color = if (ui.tokenStatus == TokenStatus.Invalid || ui.tokenStatus == TokenStatus.NoAccess)
                MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface)
    }
}

@Composable
private fun SourceDialog(
    original: Source?,
    onDismiss: () -> Unit,
    onDelete: (String) -> Unit,
    onDone: (Source) -> Unit,
) {
    var name by rememberSaveable { mutableStateOf(original?.name ?: "") }
    var urls by rememberSaveable { mutableStateOf(original?.urls?.joinToString("\n") ?: "") }
    val parsed = parseUrls(urls)
    val valid = name.isNotBlank() && parsed.isNotEmpty()
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(if (original == null) "Add source" else "Edit source") },
        text = {
            Column {
                OutlinedTextField(name, { name = it }, label = { Text("Name") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth())
                Spacer(Modifier.height(8.dp))
                OutlinedTextField(urls, { urls = it }, label = { Text("Feed URLs, one per line") },
                    minLines = 3, maxLines = 8, modifier = Modifier.fillMaxWidth(),
                    supportingText = { if (urls.isNotBlank() && parsed.isEmpty()) Text("Needs at least one http(s) URL") })
            }
        },
        confirmButton = { TextButton({ onDone(Source(name.trim(), parsed)) }, enabled = valid) { Text("Done") } },
        dismissButton = {
            Row {
                if (original != null) TextButton({ onDelete(original.name) }) {
                    Text("Delete", color = MaterialTheme.colorScheme.error)
                }
                TextButton(onDismiss) { Text("Cancel") }
            }
        },
    )
}

// ------------------------------------------------------------------ building blocks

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

@Composable
private fun Label(text: String) =
    Text(text, style = MaterialTheme.typography.labelLarge, modifier = Modifier.padding(bottom = 8.dp))

@Composable
private fun Hint(text: String) =
    Text(text, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(bottom = 12.dp))

@Composable
private fun Loading() = Row(Modifier.fillMaxWidth().padding(8.dp), horizontalArrangement = Arrangement.Center) {
    CircularProgressIndicator(Modifier.size(28.dp))
}

@Composable
private fun Retry(text: String, onRetry: () -> Unit) {
    Hint(text)
    OutlinedButton(onRetry) { Text("Try again") }
}

@Composable
private fun SwitchRow(title: String, subtitle: String?, checked: Boolean, enabled: Boolean, onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().clickable(enabled = enabled) { onChange(!checked) }.padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyLarge)
            if (subtitle != null) Text(subtitle, style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Switch(checked, onChange, enabled = enabled)
    }
}

/** A labelled dropdown (Material exposed dropdown menu). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun Choice(label: String, value: String, options: List<String>, enabled: Boolean, onPick: (Int) -> Unit) {
    var open by remember { mutableStateOf(false) }
    ExposedDropdownMenuBox(open, { if (enabled) open = it }, Modifier.padding(vertical = 6.dp)) {
        OutlinedTextField(
            value = value, onValueChange = {}, readOnly = true, enabled = enabled,
            label = { Text(label) },
            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(open) },
            modifier = Modifier.fillMaxWidth().menuAnchor(ExposedDropdownMenuAnchorType.PrimaryNotEditable, enabled),
        )
        ExposedDropdownMenu(open, { open = false }) {
            options.forEachIndexed { i, o ->
                DropdownMenuItem({ Text(o) }, { open = false; onPick(i) })
            }
        }
    }
}
