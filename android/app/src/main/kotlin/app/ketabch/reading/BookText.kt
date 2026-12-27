package app.ketabch.reading

import app.ketabch.app.fa

/** The small part of HTML that book texts use, read without a web view. */
data class BookText(val blocks: List<Block>) {
    enum class Kind { PARAGRAPH, HEADING, QUOTE, ITEM }

    data class Run(val text: String, val bold: Boolean = false, val italic: Boolean = false)

    data class Block(val kind: Kind, val runs: List<Run>, val marker: String = "") {
        val text get() = runs.joinToString("") { it.text }
    }

    val plain get() = blocks.joinToString("\n") { it.text }

    companion object {
        fun of(html: String) = BookText(Reader().read(html))
    }

    private class Reader {
        private val blocks = mutableListOf<Block>()
        private val runs = mutableListOf<Run>()
        private var kind = Kind.PARAGRAPH
        private var marker = ""
        private var bold = 0
        private var italic = 0
        private var quote = 0

        /** One entry for each open list; null counts nothing and shows a dot. */
        private val lists = ArrayDeque<Int?>()

        /** Inside `<script>` or `<style>`, whose text is not for reading. */
        private var hidden: String? = null

        fun read(html: String): List<Block> {
            var at = 0
            while (at < html.length) {
                if (html[at] != '<') {
                    val end = html.indexOf('<', at).let { if (it < 0) html.length else it }
                    add(html.substring(at, end))
                    at = end
                    continue
                }
                if (html.startsWith("<!--", at)) {
                    val end = html.indexOf("-->", at)
                    at = if (end < 0) html.length else end + 3
                    continue
                }
                val next = html.getOrNull(at + 1)
                val end = html.indexOf('>', at)
                if (next == null || end < 0 || !(next in 'a'..'z' || next in 'A'..'Z' || next == '/' || next == '!')) {
                    add("<")
                    at++
                    continue
                }
                val inside = html.substring(at + 1, end)
                tag(inside.trimStart('/').takeWhile { it.isLetterOrDigit() }.lowercase(), closes = inside.startsWith("/"))
                at = end + 1
            }
            finish()
            return blocks
        }

        private fun tag(name: String, closes: Boolean) {
            if (hidden != null) {
                if (closes && name == hidden) hidden = null
                return
            }
            val step = if (closes) -1 else 1
            when (name) {
                "script", "style" -> if (!closes) hidden = name
                "b", "strong" -> bold = maxOf(0, bold + step)
                "i", "em" -> italic = maxOf(0, italic + step)
                "br" -> runs += Run("\n")
                "h1", "h2", "h3", "h4", "h5", "h6" -> {
                    finish()
                    if (!closes) kind = Kind.HEADING
                }
                "blockquote" -> {
                    finish()
                    quote = maxOf(0, quote + step)
                    ordinary()
                }
                "ul", "ol" -> {
                    finish()
                    if (closes) lists.removeLastOrNull() else lists.addLast(if (name == "ol") 0 else null)
                }
                "li" -> {
                    finish()
                    if (closes) return
                    kind = Kind.ITEM
                    val count = lists.lastOrNull()?.plus(1)
                    if (count != null) lists[lists.lastIndex] = count
                    marker = if (count == null) "•" else "${count.fa}."
                }
                // Some editors write <li><p>…</p></li>; the item keeps its mark.
                "p", "div", "section", "article", "tr", "hr" -> if (kind != Kind.ITEM || runs.any { it.text.isNotBlank() }) finish()
            }
        }

        private fun ordinary() {
            kind = if (quote > 0) Kind.QUOTE else Kind.PARAGRAPH
            marker = ""
        }

        private fun add(raw: String) {
            if (hidden != null) return
            val text = StringBuilder()
            var spaced = runs.lastOrNull()?.text?.lastOrNull()?.let { it == ' ' || it == '\n' } ?: true
            for (letter in decode(raw)) {
                // Half-spaces and no-break spaces matter in Persian; keep them.
                if (letter in " \n\t\r") {
                    if (!spaced) text.append(' ')
                    spaced = true
                } else {
                    text.append(letter)
                    spaced = false
                }
            }
            if (text.isEmpty()) return
            val last = runs.lastOrNull()
            if (last != null && last.bold == bold > 0 && last.italic == italic > 0) {
                runs[runs.lastIndex] = last.copy(text = last.text + text)
            } else {
                runs += Run(text.toString(), bold > 0, italic > 0)
            }
        }

        private fun finish() {
            while (runs.isNotEmpty()) {
                val kept = runs.last().text.trimEnd(' ', '\n')
                if (kept.isEmpty()) runs.removeAt(runs.lastIndex) else { runs[runs.lastIndex] = runs.last().copy(text = kept); break }
            }
            while (runs.isNotEmpty()) {
                val kept = runs.first().text.trimStart(' ', '\n')
                if (kept.isEmpty()) runs.removeAt(0) else { runs[0] = runs.first().copy(text = kept); break }
            }
            if (runs.isNotEmpty()) blocks += Block(kind, runs.toList(), marker)
            runs.clear()
            ordinary()
        }

        private fun decode(text: String) = entity.replace(text) { found ->
            val name = found.groupValues[1]
            val code = when {
                name.startsWith("#x", ignoreCase = true) -> name.drop(2).toIntOrNull(16)
                name.startsWith("#") -> name.drop(1).toIntOrNull()
                else -> null
            }
            if (code != null && Character.isValidCodePoint(code)) String(Character.toChars(code)) else named[name] ?: found.value
        }
    }
}

private val entity = Regex("&(#?[A-Za-z0-9]{1,9});")
private val named = mapOf(
    "amp" to "&", "lt" to "<", "gt" to ">", "quot" to "\"", "apos" to "'", "nbsp" to "\u00A0", "zwnj" to "\u200C",
    "zwj" to "\u200D", "rlm" to "\u200F", "lrm" to "\u200E", "laquo" to "«", "raquo" to "»", "hellip" to "…",
    "mdash" to "—", "ndash" to "–", "lsquo" to "‘", "rsquo" to "’", "ldquo" to "“", "rdquo" to "”", "shy" to "",
)

private fun Char.isGap() = isWhitespace() || this == '\u00A0'

/** Finds a saved highlight by comparing letters, whatever the spacing. */
fun String.rangeOfHighlight(text: String): IntRange? {
    val wanted = text.filterNot { it.isGap() }
    if (wanted.isEmpty()) return null
    val places = indices.filter { !this[it].isGap() }
    val start = filterNot { it.isGap() }.indexOf(wanted)
    return if (start < 0) null else places[start]..places[start + wanted.length - 1]
}

/** The words of a selection, without extra spaces. */
fun String.words() = split(Regex("[\\s\u00A0]+")).filter { it.isNotEmpty() }.joinToString(" ")
