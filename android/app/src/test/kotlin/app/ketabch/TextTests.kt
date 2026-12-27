package app.ketabch

import app.ketabch.app.clock
import app.ketabch.app.fa
import app.ketabch.listening.Timeline
import app.ketabch.reading.BookText
import app.ketabch.reading.BookText.Kind
import app.ketabch.reading.rangeOfHighlight
import app.ketabch.reading.words
import java.time.LocalDate
import java.time.ZoneId
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TextTests {
    @Test
    fun readsBlocks() {
        val text = BookText.of(
            "<h2>عنوان</h2><p>یک <strong>مهم</strong>\n و&zwnj;ها &amp; &#1587;</p><ul><li>الف</li><li><p>ب</p></li></ul><ol><li>ج</li></ol><blockquote><p>نقل</p></blockquote>",
        )
        assertEquals(listOf(Kind.HEADING, Kind.PARAGRAPH, Kind.ITEM, Kind.ITEM, Kind.ITEM, Kind.QUOTE), text.blocks.map { it.kind })
        assertEquals(listOf("•", "•", "۱."), text.blocks.filter { it.kind == Kind.ITEM }.map { it.marker })
        assertEquals("یک مهم و\u200Cها & س", text.blocks[1].text)
        assertEquals(listOf(false, true, false), text.blocks[1].runs.map { it.bold })
    }

    @Test
    fun survivesBrokenMarkup() {
        assertEquals("۲ < ۳ و باز", BookText.of("۲ < ۳ و <b>باز").plain)
        assertEquals("متن", BookText.of("<script>alert(1)</script><style>p{}</style><!-- x --><p>متن</p>").plain)
        assertEquals("&nbsp\n<", BookText.of("<p></p><p> &nbsp</p><").plain)
        assertTrue(BookText.of("").blocks.isEmpty())
    }

    @Test
    fun findsHighlightsAcrossListItems() {
        val drawn = BookText.of("<p>آغاز سخن</p><ul><li>نخست</li><li>دوم</li></ul>").plain
        assertEquals("آغاز سخن نخست دوم", drawn.words())
        assertEquals("سخن نخست", drawn.rangeOfHighlight("سخن  نخست")?.let { drawn.substring(it).words() })
        assertNull(drawn.rangeOfHighlight("نیست"))
        assertNull(drawn.rangeOfHighlight("  "))
    }

    @Test
    fun laysRecordingsEndToEnd() {
        assertEquals(listOf(10.0, 20.0), Timeline(listOf(null, null), listOf(140, 280)).lengths)
        // What is measured sets the pace for the rest.
        val line = Timeline(listOf(30.0, null, 12.0), listOf(100, 50, 20))
        assertEquals(listOf(30.0, 17.5, 12.0), line.lengths)
        assertEquals(47.5, line.start(2), 0.0)
        assertEquals(1 to 1.0, line.place(31.0))
        assertEquals(2, line.place(999.0).first)
        assertEquals(0 to 0.0, line.place(-5.0))
        assertEquals(0, Timeline(emptyList(), emptyList()).place(3.0).first)
    }

    @Test
    fun writesPersianNumbers() {
        assertEquals("۱٬۲۳۴", 1234.fa)
        assertEquals("۴٫۵", 4.5.fa)
        assertEquals("۱:۱۵", 75.0.clock)
        assertEquals("۱:۰۲:۰۵", 3725.0.clock)
        assertEquals("۰:۰۰", Double.NaN.clock)
    }

    @Test
    fun writesPersianDates() {
        val days = mapOf("2026-12-25" to "۴ دی ۱۴۰۵", "2025-03-20" to "۳۰ اسفند ۱۴۰۳", "2025-03-21" to "۱ فروردین ۱۴۰۴", "2024-03-20" to "۱ فروردین ۱۴۰۳")
        for ((day, wanted) in days) assertEquals(wanted, LocalDate.parse(day).atTime(12, 0).atZone(ZoneId.systemDefault()).toInstant().fa)
    }
}
