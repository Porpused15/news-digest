package io.github.porpused15.editions

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import kotlinx.serialization.Serializable

// "How it was covered" (Lab app): traits read from each article by the lab pipeline (lab_run.py,
// coverage.py), shown as they are, with no score or verdict yet: a verdict is a learned weighting of
// the traits, and there are no labelled examples to learn it from (see profiles.py). Meanwhile the
// reader sees each outlet's choices and our own summary's, side by side.

@Serializable
data class CoverageSource(val name: String, val primary: Boolean = false)

/** One article: its kind, what it leads with, contested claims made in its own voice (not
 *  attributed to anyone), loaded words in its own voice, its sources, and whether the reading
 *  came from the body or only the feed's lead. */
@Serializable
data class ArticleCoverage(
    val kind: String = "news",
    val lead: String = "",
    val claims: List<String> = emptyList(),
    val loaded: List<String> = emptyList(),
    val sources: List<CoverageSource> = emptyList(),
    val read: String = "lead",
)

@Serializable
data class OnlyFact(val fact: String, val outlets: List<String> = emptyList())

@Serializable
data class DigestCoverage(val claims: List<String> = emptyList(), val loaded: List<String> = emptyList())

/** Across the story: our own summary read the same way, facts only one source has, and outlets
 *  that ran the same text (one source under several names). */
@Serializable
data class StoryCoverage(
    val digest: DigestCoverage? = null,
    val only: List<OnlyFact> = emptyList(),
    val same: List<List<String>> = emptyList(),
)

/** Under an article's link: what it did that others may not have. Nothing when there's nothing. */
@Composable
internal fun ArticleCoverageLines(c: ArticleCoverage) {
    val lines = buildList {
        if (c.kind != "news") add("" to c.kind.replaceFirstChar { it.uppercase() })
        if (c.claims.isNotEmpty()) add("In its own voice: " to c.claims.joinToString("; "))
        if (c.loaded.isNotEmpty()) add("Loaded words: " to c.loaded.joinToString(", "))
        if (c.sources.isNotEmpty()) add("Sources: " to c.sources.joinToString(", ") { s ->
            s.name + if (s.primary) "" else " (second-hand)" })
        if (c.read != "body") add("" to "Read from the lead only")
    }
    if (lines.isEmpty()) return
    Column(Modifier.padding(top = 4.dp)) {
        lines.forEach { (label, text) -> Labelled(label, text) }
    }
}

/** After a story's articles: across them, and our own summary. */
@Composable
internal fun StoryCoverageBlock(c: StoryCoverage) {
    Column(Modifier.fillMaxWidth().padding(top = 8.dp)) {
        Text("HOW IT WAS COVERED", style = Type.kicker, color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(bottom = 4.dp))
        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
        Column(Modifier.padding(top = 8.dp)) {
            c.same.forEach { Labelled("Same text: ", it.joinToString(" = ")) }
            if (c.only.isNotEmpty()) {
                Labelled("Only one source has:", "")
                c.only.forEach { f -> Labelled("", "• ${f.fact} (${f.outlets.joinToString(", ")})") }
            }
            c.digest?.let { d ->
                val ours = buildList {
                    if (d.claims.isNotEmpty()) add("in its own voice: " + d.claims.joinToString("; "))
                    if (d.loaded.isNotEmpty()) add("loaded words: " + d.loaded.joinToString(", "))
                }
                Labelled("Our summary: ", if (ours.isEmpty()) "no unattributed views or loaded words found" else ours.joinToString("; "))
            }
            Text("Experimental: read by a language model, which can be wrong.", style = Type.meta,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 6.dp))
        }
    }
}

@Composable
private fun Labelled(label: String, text: String) {
    Text(
        buildAnnotatedString {
            if (label.isNotEmpty()) withStyle(SpanStyle(fontWeight = FontWeight.Medium)) { append(label) }
            append(text)
        },
        style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(vertical = 1.dp),
    )
}
