package app.ketabch.reading

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Typeface
import android.text.Layout
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.BackgroundColorSpan
import android.text.style.LeadingMarginSpan
import android.text.style.LineHeightSpan
import android.text.style.RelativeSizeSpan
import android.text.style.StyleSpan
import android.util.TypedValue
import android.view.ActionMode
import android.view.Menu
import android.view.MenuItem
import android.view.View
import android.widget.TextView
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.res.ResourcesCompat
import app.ketabch.R
import app.ketabch.app.Type
import app.ketabch.server.Highlight

/** Selectable text that can be highlighted. */
@Composable
fun TextPage(
    text: BookText, size: Int, color: Color, mark: Color, highlights: List<Highlight>,
    add: (String) -> Unit, remove: (Highlight) -> Unit, modifier: Modifier = Modifier,
) {
    AndroidView(
        factory = ::MarkableText,
        modifier = modifier.fillMaxWidth(),
        update = { view ->
            view.add = add
            view.remove = remove
            view.show(text, size, color.toArgb(), mark.toArgb(), highlights)
        },
    )
}

private class MarkableText(context: Context) : TextView(context), ActionMode.Callback {
    var add: (String) -> Unit = {}
    var remove: (Highlight) -> Unit = {}
    private var shown: List<Any>? = null
    private var marked = emptyList<Pair<Highlight, IntRange>>()

    init {
        id = R.id.idea_text
        typeface = ResourcesCompat.getFont(context, R.font.vazirmatn_regular)
        textDirection = View.TEXT_DIRECTION_RTL
        textAlignment = View.TEXT_ALIGNMENT_VIEW_START
        includeFontPadding = false
        setLineSpacing(0f, 1.25f)
        setTextIsSelectable(true)
        customSelectionActionModeCallback = this
    }

    fun show(content: BookText, size: Int, color: Int, mark: Int, highlights: List<Highlight>) {
        val wanted = listOf(content, size, color, mark, highlights)
        // Setting the text again would drop the reader's selection.
        if (wanted == shown) return
        shown = wanted
        setTextSize(TypedValue.COMPLEX_UNIT_SP, size.toFloat())
        setTextColor(color)
        val drawn = content.drawn(textSize)
        marked = highlights.mapNotNull { item -> drawn.toString().rangeOfHighlight(item.text)?.let { item to it } }
        for ((_, range) in marked) drawn.setSpan(BackgroundColorSpan(mark), range.first, range.last + 1, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        text = drawn
    }

    private val chosen: IntRange get() = minOf(selectionStart, selectionEnd) until maxOf(selectionStart, selectionEnd)
    private fun touched() = chosen.let { part -> marked.filter { it.second.first <= part.last && part.first <= it.second.last } }

    override fun onCreateActionMode(mode: ActionMode, menu: Menu): Boolean {
        menu.add(Menu.NONE, MARK, Menu.FIRST, "").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS)
        return true
    }

    override fun onPrepareActionMode(mode: ActionMode, menu: Menu): Boolean {
        menu.findItem(MARK)?.title = if (touched().isEmpty()) "هایلایت" else "حذف هایلایت"
        return true
    }

    override fun onActionItemClicked(mode: ActionMode, item: MenuItem): Boolean {
        if (item.itemId != MARK) return false
        val old = touched().map { it.first }
        val words = text.substring(chosen).words()
        mode.finish()
        clearFocus()
        if (old.isNotEmpty()) old.forEach(remove) else if (words.isNotEmpty()) add(words)
        return true
    }

    override fun onDestroyActionMode(mode: ActionMode) = Unit

    private companion object {
        const val MARK = 7301
    }
}

private fun BookText.drawn(size: Float): SpannableStringBuilder {
    val result = SpannableStringBuilder()
    blocks.forEachIndexed { index, block ->
        val start = result.length
        for (run in block.runs) {
            val from = result.length
            result.append(run.text)
            val style = (if (run.bold) Typeface.BOLD else 0) or (if (run.italic) Typeface.ITALIC else 0)
            if (style != 0) result.setSpan(StyleSpan(style), from, result.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        val end = result.length
        val isLast = index == blocks.lastIndex
        // The break belongs to the paragraph, or its spans would not hold the last line.
        if (!isLast) result.append("\n")
        fun put(span: Any) = result.setSpan(span, start, result.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        var below = 0.8f
        when (block.kind) {
            BookText.Kind.PARAGRAPH -> Unit
            BookText.Kind.HEADING -> {
                result.setSpan(StyleSpan(Typeface.BOLD), start, end, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                result.setSpan(RelativeSizeSpan(1.2f), start, end, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            }
            BookText.Kind.QUOTE -> put(QuoteLine((size * 1.1f).toInt(), size * 0.16f))
            BookText.Kind.ITEM -> {
                put(ItemMark(block.marker, (size * 1.6f).toInt()))
                below = 0.45f
            }
        }
        val above = if (block.kind == BookText.Kind.HEADING && index > 0) size * 0.6f else 0f
        put(Space(above.toInt(), if (isLast) 0 else (size * below).toInt()))
    }
    return result
}

/** Room before and after a paragraph. */
private class Space(private val above: Int, private val below: Int) : LineHeightSpan {
    override fun chooseHeight(text: CharSequence, start: Int, end: Int, spanStart: Int, line: Int, shape: Paint.FontMetricsInt) {
        val spans = text as Spanned
        if (start == spans.getSpanStart(this)) {
            shape.ascent -= above
            shape.top -= above
        }
        if (end >= spans.getSpanEnd(this)) {
            shape.descent += below
            shape.bottom += below
        }
    }
}

/** The dot or number of a list item. It is drawn, so nobody selects it. */
private class ItemMark(private val mark: String, private val room: Int) : LeadingMarginSpan {
    override fun getLeadingMargin(first: Boolean) = room

    override fun drawLeadingMargin(
        canvas: Canvas, paint: Paint, x: Int, side: Int, top: Int, baseline: Int, bottom: Int,
        text: CharSequence, start: Int, end: Int, first: Boolean, layout: Layout?,
    ) {
        if (start != (text as Spanned).getSpanStart(this)) return
        val before = paint.textAlign
        paint.textAlign = if (side < 0) Paint.Align.RIGHT else Paint.Align.LEFT
        canvas.drawText(mark, x.toFloat(), baseline.toFloat(), paint)
        paint.textAlign = before
    }
}

/** A thin line beside a quotation. */
private class QuoteLine(private val room: Int, private val width: Float) : LeadingMarginSpan {
    override fun getLeadingMargin(first: Boolean) = room

    override fun drawLeadingMargin(
        canvas: Canvas, paint: Paint, x: Int, side: Int, top: Int, baseline: Int, bottom: Int,
        text: CharSequence, start: Int, end: Int, first: Boolean, layout: Layout?,
    ) {
        val color = paint.color
        paint.color = 0xFF6DDC89.toInt()
        canvas.drawRect(minOf(x.toFloat(), x + side * width), top.toFloat(), maxOf(x.toFloat(), x + side * width), bottom.toFloat(), paint)
        paint.color = color
    }
}

/** Descriptions and biographies: the same text, in plain views. */
@Composable
fun RichText(html: String, modifier: Modifier = Modifier) {
    val text = remember(html) { BookText.of(html) }
    Column(modifier, Arrangement.spacedBy(10.dp)) {
        for (block in text.blocks) {
            Row(Modifier.padding(start = if (block.kind == BookText.Kind.QUOTE) 14.dp else 0.dp), Arrangement.spacedBy(8.dp)) {
                if (block.marker.isNotEmpty()) Text(block.marker)
                Text(
                    buildAnnotatedString {
                        for (run in block.runs) {
                            val isBold = run.bold || block.kind == BookText.Kind.HEADING
                            withStyle(SpanStyle(fontWeight = if (isBold) FontWeight.Bold else null)) { append(run.text) }
                        }
                    },
                    style = Type.body,
                )
            }
        }
    }
}
