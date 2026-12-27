package app.ketabch.listening

/** The recordings of a book laid end to end. */
class Timeline(known: List<Double?>, sizes: List<Int>) {
    val lengths: List<Double>

    init {
        val measured = known.zip(sizes).filter { it.first != null }
        val letters = measured.sumOf { it.second }
        // Without any measure: a voice reads about fourteen letters a second.
        val rate = if (letters > 0) measured.sumOf { it.first!! } / letters else 1.0 / 14
        lengths = known.zip(sizes) { length, size -> length ?: maxOf(1.0, size * rate) }
    }

    val total = lengths.sum()

    fun start(index: Int) = lengths.take(index).sum()

    /** Which recording a moment of the book falls in, and where. */
    fun place(moment: Double): Pair<Int, Double> {
        var rest = maxOf(0.0, moment)
        lengths.forEachIndexed { index, length ->
            if (rest < length) return index to rest
            rest -= length
        }
        return maxOf(0, lengths.lastIndex) to maxOf(0.0, (lengths.lastOrNull() ?: 0.0) - 1)
    }
}
