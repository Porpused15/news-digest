package io.github.porpused15.editions

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.mandatorySystemGestures
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.layout.union
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/**
 * Where a screen's scrolling content may start: inside the system bars and, at the bottom, above
 * the phone's home-gesture zone. A swipe that starts in that zone belongs to the system (Android
 * won't let an app take it) and sends the app home. On some phones (the OnePlus 12R among them)
 * the zone is taller than the navigation bar, so a list that stopped at the bar still had a strip
 * where scrolling minimized the app. The union takes the larger of the two on each side.
 */
val ContentInsets: WindowInsets
    @Composable get() = WindowInsets.systemBars.union(WindowInsets.mandatorySystemGestures.only(WindowInsetsSides.Bottom))

// Newspaper look: monochrome, serif headlines and summaries, sans-serif for everything
// that's navigation or metadata (tabs, bylines, section headings, buttons).

private val Light = lightColorScheme(
    primary = Color(0xFF121212), onPrimary = Color.White,
    secondaryContainer = Color(0xFFE6E6E6), onSecondaryContainer = Color(0xFF121212),
    background = Color.White, onBackground = Color(0xFF121212),
    surface = Color.White, onSurface = Color(0xFF121212),
    surfaceVariant = Color(0xFFF0F0F0), onSurfaceVariant = Color(0xFF424242),
    surfaceContainerLowest = Color.White, surfaceContainerLow = Color(0xFFF7F7F7),
    surfaceContainer = Color(0xFFF2F2F2), surfaceContainerHigh = Color(0xFFEDEDED),
    surfaceContainerHighest = Color(0xFFE6E6E6),
    outline = Color(0xFFBDBDBD), outlineVariant = Color(0xFFE0E0E0),
    error = Color(0xFFB3261E),
)

private val Dark = darkColorScheme(
    primary = Color(0xFFF2F2F2), onPrimary = Color(0xFF121212),
    secondaryContainer = Color(0xFF333333), onSecondaryContainer = Color(0xFFF2F2F2),
    background = Color(0xFF121212), onBackground = Color(0xFFF2F2F2),
    surface = Color(0xFF121212), onSurface = Color(0xFFF2F2F2),
    surfaceVariant = Color(0xFF262626), onSurfaceVariant = Color(0xFFA6A6A6),
    surfaceContainerLowest = Color(0xFF0D0D0D), surfaceContainerLow = Color(0xFF1A1A1A),
    surfaceContainer = Color(0xFF1E1E1E), surfaceContainerHigh = Color(0xFF262626),
    surfaceContainerHighest = Color(0xFF2E2E2E),
    outline = Color(0xFF5C5C5C), outlineVariant = Color(0xFF333333),
    error = Color(0xFFF2B8B5),
)

val Serif = FontFamily.Serif

/** Text styles beyond Material's defaults. */
object Type {
    val masthead = TextStyle(fontFamily = Serif, fontWeight = FontWeight.Bold, fontSize = 26.sp, lineHeight = 32.sp)
    val pageTitle = TextStyle(fontFamily = Serif, fontSize = 34.sp, lineHeight = 40.sp)
    val leadHeadline = TextStyle(fontFamily = Serif, fontWeight = FontWeight.Bold, fontSize = 30.sp, lineHeight = 35.sp)
    val headline = TextStyle(fontFamily = Serif, fontWeight = FontWeight.Bold, fontSize = 22.sp, lineHeight = 27.sp)
    val summary = TextStyle(fontFamily = Serif, fontSize = 17.sp, lineHeight = 25.sp)
    val sectionHeading = TextStyle(fontWeight = FontWeight.Bold, fontSize = 20.sp, lineHeight = 26.sp)
    val kicker = TextStyle(fontWeight = FontWeight.Medium, fontSize = 12.sp, lineHeight = 16.sp, letterSpacing = 0.8.sp)
    val articleTitle = TextStyle(fontWeight = FontWeight.Medium, fontSize = 15.sp, lineHeight = 20.sp)
    val meta = TextStyle(fontSize = 13.sp, lineHeight = 18.sp)
}

@Composable
fun isDark(themePref: String): Boolean = when (themePref) {
    "Light" -> false
    "Dark" -> true
    else -> isSystemInDarkTheme()
}

@Composable
fun EditionsTheme(dark: Boolean, content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = if (dark) Dark else Light, typography = Typography(), content = content)
}
