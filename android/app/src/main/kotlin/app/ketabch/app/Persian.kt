package app.ketabch.app

import java.text.NumberFormat
import java.time.Instant
import java.time.ZoneId
import java.util.Locale

val persian: Locale = Locale.forLanguageTag("fa-IR")

private fun String.persianDigits() = map { if (it in '0'..'9') '۰' + (it - '0') else it }.joinToString("")

/** Persian digits: 1234 → ۱٬۲۳۴ */
val Int.fa: String get() = String.format(Locale.ROOT, "%,d", this).replace(',', '٬').persianDigits()

/** One decimal at most: 4.5 → ۴٫۵ */
val Double.fa: String get() = decimal(1)

fun Double.decimal(most: Int, least: Int = 0): String = NumberFormat.getInstance(Locale.ROOT).apply {
    maximumFractionDigits = most
    minimumFractionDigits = least
}.format(this).replace(',', '٬').replace('.', '٫').persianDigits()

/** A length of audio: 75 → ۱:۱۵ */
val Double.clock: String
    get() {
        val total = if (isFinite()) maxOf(0.0, this).toLong() else 0L
        val hours = total / 3600
        val minutes = total / 60 % 60
        val seconds = total % 60
        val text = if (hours > 0) "%d:%02d:%02d".format(Locale.ROOT, hours, minutes, seconds) else "%d:%02d".format(Locale.ROOT, minutes, seconds)
        return text.persianDigits()
    }

private val months = listOf("فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند")

/** In the Persian calendar: ۴ دی ۱۴۰۵ */
val Instant.fa: String
    get() {
        val date = atZone(ZoneId.systemDefault()).toLocalDate()
        // Days since 1 Farvardin 979, counted in the 33-year rounds of the calendar.
        var days = (date.toEpochDay() + 135_061).toInt()
        var year = 979 + 33 * (days / 12_053)
        days %= 12_053
        year += 4 * (days / 1461)
        days %= 1461
        if (days >= 366) {
            year += (days - 1) / 365
            days = (days - 1) % 365
        }
        val month = if (days < 186) days / 31 else 6 + (days - 186) / 30
        val day = 1 + if (days < 186) days % 31 else (days - 186) % 30
        return "$day ${months[month]} $year".persianDigits()
    }

/** Shown for each part of a book; the first part is its introduction. */
fun partName(order: Int) = if (order == 0) "مقدمه" else "ایدهٔ ${order.fa}"

/** How much room the downloads take. */
fun sizeName(bytes: Long): String = when {
    bytes < 1_000_000 -> "${maxOf(1, (bytes / 1000).toInt()).fa} کیلوبایت"
    bytes < 1_000_000_000 -> "${(bytes / 1e6).fa} مگابایت"
    else -> "${(bytes / 1e9).fa} گیگابایت"
}
