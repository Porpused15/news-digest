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
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// "How it was covered" (Lab app): traits read from each article by the lab pipeline (lab_run.py,
// coverage.py), shown as they are, with no score or verdict yet: a verdict is a learned weighting of
// the traits, and there are no labelled examples to learn it from (see profiles.py). Meanwhile the
// reader sees each outlet's choices and our own summary's, side by side.

@Serializable
data class CoverageSource(val name: String, val primary: Boolean = false, val side: Int = 0)

/** One article: its kind, what it leads with, the fact it puts first and how many of the other
 *  sources put the same fact first (framing), the shared facts it leaves out (omission), contested
 *  claims made in its own voice (not attributed to anyone), loaded words in its own voice, its
 *  sources, how many of the story's sides it quotes, whether its text bears out its headline, the
 *  other outlets whose reporting it rests on, and whether the reading came from the body or only
 *  the feed's lead. */
@Serializable
data class ArticleCoverage(
    val kind: String = "news",
    val lead: String = "",
    @SerialName("lead_with") val leadWith: String? = null,
    @SerialName("lead_agree") val leadAgree: Int = 0,
    @SerialName("lead_of") val leadOf: Int = 0,
    @SerialName("left_out") val leftOut: List<String> = emptyList(),
    @SerialName("sides_quoted") val sidesQuoted: Int = 0,
    @SerialName("sides_of") val sidesOf: Int = 0,
    val headline: String = "supported",
    @SerialName("relies_on") val reliesOn: List<String> = emptyList(),
    @SerialName("sides_named") val sidesNamed: List<String> = emptyList(),
    val claims: List<String> = emptyList(),
    val loaded: List<String> = emptyList(),
    val sources: List<CoverageSource> = emptyList(),
    val read: String = "lead",
)

@Serializable
data class OnlyFact(val fact: String, val outlets: List<String> = emptyList())

@Serializable
data class DigestCoverage(
    val claims: List<String> = emptyList(),
    val loaded: List<String> = emptyList(),
    @SerialName("lead_with") val leadWith: String? = null,
    @SerialName("lead_agree") val leadAgree: Int = 0,
    @SerialName("lead_of") val leadOf: Int = 0,
    @SerialName("left_out") val leftOut: List<String> = emptyList(),
)

/** "Leads with: X (2 of 3 other sources too)"; the count only where there are two or more others. */
internal fun leadLine(leadWith: String?, agree: Int, of: Int): String? = leadWith?.let {
    if (of >= 2) "$it ($agree of $of other sources too)" else it
}

/** Across the story: our own summary read the same way, facts only one source has, and outlets
 *  that ran the same text (one source under several names). */
@Serializable
data class StoryCoverage(
    val digest: DigestCoverage? = null,
    val only: List<OnlyFact> = emptyList(),
    val same: List<List<String>> = emptyList(),
    val sides: List<String> = emptyList(),
)

/** Under an article's link: what it did that others may not have. Nothing when there's nothing. */
@Composable
internal fun ArticleCoverageLines(c: ArticleCoverage) {
    val lines = buildList {
        if (c.kind != "news") add("" to c.kind.replaceFirstChar { it.uppercase() })
        leadLine(c.leadWith, c.leadAgree, c.leadOf)?.let { add("Leads with: " to it) }
        // A lead read leaves out most facts by length alone: only a body read's omissions mean anything.
        if (c.read == "body" && c.leftOut.isNotEmpty()) add("Left out: " to c.leftOut.joinToString("; "))
        if (c.read == "body" && c.sidesOf >= 2) {
            add("Sides quoted: " to "${c.sidesQuoted} of ${c.sidesOf}" +
                if (c.sidesNamed.isEmpty()) "" else " (${c.sidesNamed.joinToString(", ")})")
        }
        if (c.read == "body" && c.headline != "supported") add("Headline: " to "${c.headline} by its own text")
        if (c.reliesOn.isNotEmpty()) add("Relies on: " to c.reliesOn.joinToString(", "))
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
            if (c.sides.isNotEmpty()) Labelled("Sides: ", c.sides.joinToString(" / "))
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
                leadLine(d.leadWith, d.leadAgree, d.leadOf)?.let { Labelled("Our summary leads with: ", it) }
                if (d.leftOut.isNotEmpty()) Labelled("Our summary left out: ", d.leftOut.joinToString("; "))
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
