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
    /** Lean toward each actor relative to the story's other sources (+ toward, - against). */
    @SerialName("tilt_rel") val tiltRel: Map<String, Double>? = null,
    val claims: List<String> = emptyList(),
    val loaded: List<String> = emptyList(),
    val sources: List<CoverageSource> = emptyList(),
    val read: String = "lead",
)

@Serializable
data class OnlyFact(val fact: String, val outlets: List<String> = emptyList())

/** Someone quoted in the story: who they are, their stake in how it turns out, and who quoted them. */
@Serializable
data class Voice(
    val name: String,
    val role: String = "",
    val stake: String = "other",
    val outlets: List<String> = emptyList(),
)

@Serializable
data class LeadGroup(val lead: String, val outlets: List<String> = emptyList())

/** A fact a fully read article left out though two or more other sources carried it. */
@Serializable
data class MissingFact(
    val fact: String,
    val lacking: String,
    @SerialName("carried_by") val carriedBy: List<String> = emptyList(),
)

/** A contested claim our summary made in its own voice, and whose position it is in the articles. */
@Serializable
data class OwnClaim(val text: String, val holder: String = "")

@Serializable
data class ReadCount(val full: Int = 0, val of: Int = 0)

@Serializable
data class DigestCoverage(
    val claims: List<String> = emptyList(),
    val ours: List<OwnClaim> = emptyList(),
    val loaded: List<String> = emptyList(),
    @SerialName("lead_with") val leadWith: String? = null,
    @SerialName("lead_agree") val leadAgree: Int = 0,
    @SerialName("lead_of") val leadOf: Int = 0,
    @SerialName("left_out") val leftOut: List<String> = emptyList(),
    @SerialName("tilt_rel") val tiltRel: Map<String, Double>? = null,
)

/** When the reader's own lean was measured (the mirror test) and the lean below which a tilt
 *  can't be told from the reader. */
@Serializable
data class DecoderNote(val measured: String = "", val floor: Double = 0.0)

/** "Toward X; against Y", relative to the other outlets; null when it leans no way. */
internal fun tiltLine(t: Map<String, Double>?): String? {
    if (t == null) return null
    val toward = t.filter { it.value > 0 }.keys
    val against = t.filter { it.value < 0 }.keys
    if (toward.isEmpty() && against.isEmpty()) return null
    return listOfNotNull(
        toward.takeIf { it.isNotEmpty() }?.joinToString(", ", prefix = "toward "),
        against.takeIf { it.isNotEmpty() }?.joinToString(", ", prefix = "against "),
    ).joinToString("; ")
}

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
    val decoder: DecoderNote? = null,
    /** How the coverage as a whole leans, with the reading model's own lean taken off. */
    @SerialName("field_tilt") val fieldTilt: Map<String, Double>? = null,
    val voices: List<Voice> = emptyList(),
    /** The story's sides that no outlet quoted. */
    val unheard: List<String> = emptyList(),
    /** What each outlet put first; empty when they all put the same fact first. */
    val leads: List<LeadGroup> = emptyList(),
    val missing: List<MissingFact> = emptyList(),
    val read: ReadCount? = null,
)

private fun stakeWord(stake: String) = when (stake) {
    "party" -> "has a stake"
    "authority" -> "official"
    "expert" -> "independent expert"
    "affected" -> "affected"
    else -> null
}

/** Under an article's link: only what sets this article apart at a glance (its kind, a headline its
 *  own text doesn't bear out, whose reporting it rests on, its lean next to the others). What goes
 *  across the story (voices, leads, omissions) is in the block after the articles. */
@Composable
internal fun ArticleCoverageLines(c: ArticleCoverage) {
    val lines = buildList {
        if (c.kind != "news") add("" to c.kind.replaceFirstChar { it.uppercase() })
        if (c.read == "body" && c.headline != "supported") add("Headline: " to "${c.headline} by its own text")
        if (c.reliesOn.isNotEmpty()) add("Relies on: " to c.reliesOn.joinToString(", "))
        tiltLine(c.tiltRel)?.let { add("Leans, next to the other outlets: " to it) }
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
            // Who speaks, and who doesn't: the stake of each voice is what a reader needs to weigh it.
            if (c.voices.isNotEmpty()) {
                Labelled("Voices:", "")
                c.voices.forEach { v ->
                    val who = listOfNotNull(v.role.takeIf { it.isNotBlank() }, stakeWord(v.stake)).joinToString(", ")
                    Labelled("", "• ${v.name}" + (if (who.isEmpty()) "" else " ($who)") + ": " + v.outlets.joinToString(", "))
                }
            }
            if (c.unheard.isNotEmpty()) Labelled("Not heard from: ", c.unheard.joinToString(", "))
            if (c.leads.isNotEmpty()) {
                Labelled("Led with:", "")
                c.leads.forEach { g -> Labelled("", "• ${g.lead} (${g.outlets.joinToString(", ")})") }
            }
            if (c.missing.isNotEmpty()) {
                Labelled("Left out:", "")
                c.missing.forEach { m -> Labelled("", "• ${m.lacking} left out: ${m.fact} (carried by ${m.carriedBy.joinToString(", ")})") }
            }
            c.same.forEach { Labelled("Same text: ", it.joinToString(" = ")) }
            tiltLine(c.fieldTilt)?.let { Labelled("The coverage as a whole leans: ", it) }
            c.digest?.let { d ->
                val stated = d.ours.ifEmpty { d.claims.map { OwnClaim(it) } }
                if (stated.isNotEmpty()) {
                    Labelled("Our summary stated as fact:", "")
                    stated.forEach { o -> Labelled("", "• ${o.text}" + if (o.holder.isNotBlank()) " (${o.holder}'s position)" else "") }
                }
                if (d.loaded.isNotEmpty()) Labelled("Our summary's loaded words: ", d.loaded.joinToString(", "))
                tiltLine(d.tiltRel)?.let { Labelled("Our summary leans, next to the outlets: ", it) }
            }
            c.read?.takeIf { it.of > 0 }?.let {
                Text("Read in full: ${it.full} of ${it.of} sources; the rest from their feed's lead only.",
                    style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 6.dp))
            }
            c.decoder?.let {
                Text("Leans are counted from each outlet's choices (what it leads with, leaves out, quotes and " +
                    "how it words things). The model reading them was checked for its own lean on ${it.measured} " +
                    "by reading mirror-image articles, and its lean taken off the whole coverage's; leans relative to " +
                    "other outlets don't depend on it.",
                    style = Type.meta, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 6.dp))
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
