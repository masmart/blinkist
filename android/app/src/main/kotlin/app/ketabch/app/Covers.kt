package app.ketabch.app

import android.graphics.Bitmap
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import app.ketabch.server.Book

/** The same title always gets the same colour. */
fun hue(title: String): Float = title.codePoints().toArray().fold(0) { sum, letter -> (sum * 31 + letter) and 0xFFFF } % 360f

/** A square cover, or a drawn one when the book has no picture. */
@Composable
fun Cover(address: String?, title: String, modifier: Modifier = Modifier) {
    val pictures = LocalApp.current.pictures
    val picture by produceState<Bitmap?>(pictures.ready(address), address) {
        value = pictures.ready(address) ?: address?.let { pictures.picture(it) }
    }
    Box(modifier.aspectRatio(1f).clip(RoundedCornerShape(8.dp)).clearAndSetSemantics {}) {
        val image = picture
        if (image != null) {
            Image(image.asImageBitmap(), null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
        } else {
            val hue = hue(title)
            val paint = Brush.linearGradient(listOf(Color.hsv(hue, 0.45f, 0.55f), Color.hsv(hue, 0.6f, 0.32f)))
            BoxWithConstraints(Modifier.fillMaxSize().background(paint), Alignment.Center) {
                val size = with(LocalDensity.current) { (maxWidth * 0.12f).toSp() }
                BasicText(
                    title, Modifier.padding(maxWidth * 0.1f),
                    style = Type.strong.copy(color = Color.White, textAlign = TextAlign.Center, lineHeight = 1.5.em),
                    maxLines = 4, overflow = TextOverflow.Ellipsis,
                    autoSize = TextAutoSize.StepBased(size * 0.6f, size, size * 0.1f),
                )
            }
        }
    }
}

@Composable
fun Cover(book: Book, modifier: Modifier = Modifier) = Cover(book.cover, book.title, modifier)

/** A soft colour that goes with a cover; from the title until the picture is here. */
@Composable
fun tint(book: Book): Color {
    val pictures = LocalApp.current.pictures
    val average by produceState(pictures.readyAverage(book.cover), book.cover) {
        value = pictures.readyAverage(book.cover) ?: book.cover?.let { pictures.average(it) }
    }
    val base = average ?: Color.hsv(hue(book.title), 0.55f, 0.75f)
    // Towards white by day and towards black by night, so that text stays readable.
    val isDark = colors.isDark
    fun mix(value: Float) = if (isDark) value * 0.38f else value * 0.35f + 0.65f
    return Color(mix(base.red), mix(base.green), mix(base.blue))
}

/** The upper half of a circle that stands on the bottom edge. */
fun Modifier.arch(color: Color, width: Float = 1f) = drawBehind {
    val radius = size.width * width / 2
    drawArc(color, 180f, 180f, true, Offset(size.width / 2 - radius, size.height - radius), Size(radius * 2, radius * 2))
}

/** A cover in front of an arch of its own colour, on a square. */
@Composable
fun ArchedCover(book: Book, modifier: Modifier = Modifier) {
    BoxWithConstraints(modifier.fillMaxWidth().aspectRatio(1f).arch(tint(book)), Alignment.BottomCenter) {
        Cover(book, Modifier.padding(bottom = maxWidth * 0.05f).fillMaxWidth(0.82f))
    }
}

/** A panel of the cover's own colour. */
@Composable
fun TintedPanel(book: Book, modifier: Modifier = Modifier, content: @Composable BoxScope.() -> Unit) {
    Box(modifier.clip(RoundedCornerShape(10.dp)).background(tint(book)), Alignment.Center, content = content)
}
