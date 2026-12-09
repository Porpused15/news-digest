package io.github.porpused15.editions

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Coverage traits the lab pipeline (lab_run.py, coverage.py) attaches to its editions. Not shown
// in the app: per story they only restate what the articles already say, low information for a
// reader. Kept so lab files parse; the traits feed the outlet profiles (profiles.py).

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

