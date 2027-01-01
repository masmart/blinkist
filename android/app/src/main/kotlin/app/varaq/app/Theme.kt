package app.varaq.app

import androidx.activity.compose.LocalActivity
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import androidx.core.view.WindowCompat
import app.varaq.R

val Navy = Color(0xFF113149)
val Leaf = Color(0xFF6DDC89)

/** The same colours as the site and the iPhone app. */
data class Palette(
    val isDark: Boolean,
    val page: Color,
    val card: Color,
    /** Titles and the text of quiet buttons. */
    val ink: Color,
    val text: Color,
    val quiet: Color,
    /** A button that cannot be pressed yet. */
    val resting: Color,
    val mint: Color,
    val sky: Color,
    val sand: Color,
    val accent: Color,
    val danger: Color,
)

val Day = Palette(
    false, page = Color.White, card = Color(0xFFF2F6F4), ink = Navy, text = Color(0xFF1B2329), quiet = Color(0xFF5F6B73),
    resting = Color(0xFFBAC8CE), mint = Color(0xFFDFF7E7), sky = Color(0xFFD8E8FD), sand = Color(0xFFFCF1DA),
    accent = Color(0xFF1F5FD6), danger = Color(0xFFC62828),
)
val Night = Palette(
    true, page = Color(0xFF0D141C), card = Color(0xFF1A2630), ink = Color(0xFFEAF1F5), text = Color(0xFFE3E8EB), quiet = Color(0xFF9FABB3),
    resting = Color(0xFF33424D), mint = Color(0xFF1D3B2C), sky = Color(0xFF1B3350), sand = Color(0xFF3A3222),
    accent = Color(0xFF7FB0FF), danger = Color(0xFFFF8A80),
)

val LocalPalette = staticCompositionLocalOf { Day }

val colors: Palette @Composable get() = LocalPalette.current

/** The site's own font. It has two weights; medium falls on the regular one. */
val IranSansX = FontFamily(
    Font(R.font.iransansx_regular, FontWeight.Normal),
    Font(R.font.iransansx_bold, FontWeight.Bold),
)

object Type {
    private fun style(size: Int, weight: FontWeight, line: Double) =
        TextStyle(fontFamily = IranSansX, fontSize = size.sp, fontWeight = weight, lineHeight = line.em)

    val large = style(28, FontWeight.Bold, 1.45)
    val title = style(24, FontWeight.Bold, 1.45)
    val section = style(20, FontWeight.Bold, 1.45)
    val lead = style(18, FontWeight.Normal, 1.6)
    val strong = style(16, FontWeight.Bold, 1.5)
    val body = style(16, FontWeight.Normal, 1.7)
    val small = style(14, FontWeight.Normal, 1.6)
    val tiny = style(12, FontWeight.Normal, 1.55)
}

val TextStyle.bold get() = copy(fontWeight = FontWeight.Bold)
val TextStyle.medium get() = copy(fontWeight = FontWeight.Medium)

@Composable
fun Themed(palette: Palette = if (isSystemInDarkTheme()) Night else Day, content: @Composable () -> Unit) {
    val scheme = (if (palette.isDark) darkColorScheme() else lightColorScheme()).copy(
        primary = palette.accent, onPrimary = palette.page, secondary = palette.accent, onSecondary = palette.page,
        primaryContainer = palette.mint, onPrimaryContainer = palette.ink,
        secondaryContainer = palette.mint, onSecondaryContainer = palette.ink,
        background = palette.page, onBackground = palette.text, surface = palette.page, onSurface = palette.text,
        surfaceVariant = palette.card, onSurfaceVariant = palette.quiet, surfaceTint = palette.page,
        surfaceContainerLowest = palette.page, surfaceContainerLow = palette.page, surfaceContainer = palette.page,
        surfaceContainerHigh = palette.page, surfaceContainerHighest = palette.card,
        outline = palette.resting, outlineVariant = palette.resting.copy(alpha = 0.5f), error = palette.danger,
    )
    val type = Typography().run {
        copy(
            headlineSmall = Type.section, titleLarge = Type.section, titleMedium = Type.strong, titleSmall = Type.small.bold,
            bodyLarge = Type.body, bodyMedium = Type.small, bodySmall = Type.tiny,
            labelLarge = Type.small.bold, labelMedium = Type.tiny.medium, labelSmall = Type.tiny,
        )
    }
    val window = LocalActivity.current?.window
    if (window != null) {
        DisposableEffect(palette.isDark) {
            val bars = WindowCompat.getInsetsController(window, window.decorView)
            val before = bars.isAppearanceLightStatusBars
            bars.isAppearanceLightStatusBars = !palette.isDark
            bars.isAppearanceLightNavigationBars = !palette.isDark
            onDispose {
                bars.isAppearanceLightStatusBars = before
                bars.isAppearanceLightNavigationBars = before
            }
        }
    }
    MaterialTheme(scheme, typography = type) {
        CompositionLocalProvider(
            LocalPalette provides palette,
            LocalContentColor provides palette.text,
            LocalTextStyle provides Type.body,
            LocalLayoutDirection provides LayoutDirection.Rtl,
            content = content,
        )
    }
}
