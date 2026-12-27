package app.ketabch.server

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.LruCache
import androidx.compose.ui.graphics.Color
import java.io.File
import java.security.MessageDigest
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.withContext

/** Loads covers once and keeps them on disk, so they also show offline. */
class Pictures(private val folder: File, private val scope: CoroutineScope) {
    private val memory = object : LruCache<String, Bitmap>((Runtime.getRuntime().maxMemory() / 6).toInt()) {
        override fun sizeOf(key: String, value: Bitmap) = value.byteCount
    }
    private val loading = mutableMapOf<String, Deferred<Bitmap?>>()
    private val averages = mutableMapOf<String, Color>()

    /** The picture if it is at hand, so that a page comes back without a blink. */
    fun ready(address: String?): Bitmap? = address?.let(memory::get)

    fun readyAverage(address: String?): Color? = averages[address]

    suspend fun picture(address: String): Bitmap? {
        memory.get(address)?.let { return it }
        // Shared by everyone who asks, and not stopped when one of them leaves.
        val task = loading.getOrPut(address) {
            scope.async {
                try {
                    load(address)?.also { memory.put(address, it) }
                } finally {
                    loading.remove(address)
                }
            }
        }
        return task.await()
    }

    private suspend fun load(address: String): Bitmap? = withContext(Dispatchers.IO) {
        val name = MessageDigest.getInstance("SHA-256").digest(address.toByteArray()).joinToString("") { "%02x".format(it) }
        val file = File(folder, name)
        if (!file.exists()) {
            folder.mkdirs()
            val part = File.createTempFile("cover", null, folder)
            try {
                saveTo(part, address)
                part.renameTo(file)
            } catch (_: ServerError) {
                return@withContext null
            } finally {
                part.delete()
            }
        }
        read(file)
    }

    private fun read(file: File): Bitmap? {
        val shape = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(file.path, shape)
        var step = 1
        while (maxOf(shape.outWidth, shape.outHeight) / (step * 2) >= LARGEST) step *= 2
        return BitmapFactory.decodeFile(file.path, BitmapFactory.Options().apply { inSampleSize = step })
    }

    /** The average colour of a picture. */
    suspend fun average(address: String): Color? {
        averages[address]?.let { return it }
        val picture = picture(address) ?: return null
        return withContext(Dispatchers.Default) {
            val points = 24
            var red = 0L
            var green = 0L
            var blue = 0L
            for (x in 0 until points) for (y in 0 until points) {
                val color = picture.getPixel(x * picture.width / points, y * picture.height / points)
                red += color shr 16 and 0xFF
                green += color shr 8 and 0xFF
                blue += color and 0xFF
            }
            val count = points * points * 255f
            Color(red / count, green / count, blue / count)
        }.also { averages[address] = it }
    }

    private companion object {
        const val LARGEST = 600
    }
}
