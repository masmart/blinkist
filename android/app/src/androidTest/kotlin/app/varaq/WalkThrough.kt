package app.varaq

import android.content.Intent
import android.os.Build
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.By
import androidx.test.uiautomator.BySelector
import androidx.test.uiautomator.Configurator
import androidx.test.uiautomator.Direction
import androidx.test.uiautomator.StaleObjectException
import androidx.test.uiautomator.UiDevice
import androidx.test.uiautomator.UiObject2
import androidx.test.uiautomator.Until
import app.varaq.app.VaraqApp
import app.varaq.app.MainActivity
import app.varaq.app.turn
import kotlin.random.Random
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TestWatcher
import org.junit.runner.Description
import org.junit.runner.RunWith

/** Uses the app as a new reader would. Run by `tools/walk.sh`, against `ios/Tools/demo_server.py`. */
@RunWith(AndroidJUnit4::class)
class WalkThrough {
    private val tools = InstrumentationRegistry.getInstrumentation()
    private val phone = UiDevice.getInstance(tools)
    private val isTablet get() = InstrumentationRegistry.getArguments().getString("tablet") == "yes"

    @get:Rule
    val watcher = object : TestWatcher() {
        override fun failed(error: Throwable, description: Description) = shot("99-failed-${description.methodName}")
    }

    @Before
    fun prepare() {
        // The player moves all the time, and waiting for a still screen would take forever.
        Configurator.getInstance().waitForIdleTimeout = 300
    }

    private fun shell(command: String) {
        ParcelFileDescriptor.AutoCloseInputStream(tools.uiAutomation.executeShellCommand(command)).use { it.readBytes() }
    }

    private fun shot(name: String) {
        // Covers and animations need a moment.
        Thread.sleep(1200)
        shell("screencap -p /data/local/tmp/shots/$name.png")
    }

    private fun launch() = tools.targetContext.startActivity(
        Intent(tools.targetContext, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
    )

    private fun find(what: BySelector, seconds: Int = 40): UiObject2 {
        val end = SystemClock.uptimeMillis() + seconds * 1000L
        while (SystemClock.uptimeMillis() < end) {
            phone.wait(Until.findObject(what), 2000)?.let { return it }
            // The tool sometimes goes on looking at a page that is long gone.
            if (Build.VERSION.SDK_INT >= 34) tools.uiAutomation.clearCache()
        }
        throw AssertionError("$what is missing")
    }

    /** The text of an idea is a view of the system, with an id of its own kind. */
    private val words = By.res(tools.targetContext.packageName, "idea_text")

    private fun tag(name: String) = By.res(name)
    private fun tap(name: String) = tap(tag(name))

    private fun tap(what: BySelector) {
        find(what)
        // It may still be sliding into its place.
        Thread.sleep(500)
        act(what) { it.click() }
    }

    /** Finds it again when the page was drawn anew between the finding and the doing. */
    private fun act(what: BySelector, action: (UiObject2) -> Unit) {
        repeat(4) {
            try {
                return action(find(what))
            } catch (_: StaleObjectException) {
                Thread.sleep(500)
            }
        }
        action(find(what))
    }

    private fun swipeUp() {
        phone.swipe(phone.displayWidth / 2, phone.displayHeight * 7 / 10, phone.displayWidth / 2, phone.displayHeight * 3 / 10, 20)
    }

    private fun open(place: String) = tap("place-$place")

    private fun back() {
        Thread.sleep(500)
        phone.pressBack()
        Thread.sleep(800)
    }

    @Test
    fun a_readerJourney() {
        if (isTablet) phone.setOrientationLandscape()
        launch()

        // The welcome: what the app is, then four questions.
        find(tag("start"))
        shot("01-start")
        tap("start")
        find(tag("tell"))
        shot("02-moment")
        for (number in 1..3) {
            phone.swipe(phone.displayWidth / 5, phone.displayHeight / 3, phone.displayWidth * 4 / 5, phone.displayHeight / 3, 12)
            shot("02-moment-$number")
        }
        tap("tell")
        assertFalse(find(tag("continue")).isEnabled)
        tap(By.text("ساختن عادت‌های بهتر"))
        shot("03-goals")
        tap("continue")
        find(By.text("۱۵ دقیقه در روز"))
        shot("03-promise")
        tap("continue")
        val area = find(By.hasDescendant(By.text("سلامت و آرامش")).clickable(true))
        assertTrue("The goal suggests this", area.isSelected || area.isChecked)
        shot("03-areas")
        tap("continue")
        tap(By.text("روان‌شناسی"))
        tap(By.text("سلامت"))
        shot("03-categories")
        tap("continue")
        phone.wait(Until.findObject(By.res("com.android.permissioncontroller:id/permission_allow_button")), 15_000)?.click()
        find(tag("like"))
        shot("03-books")
        tap("like")
        Thread.sleep(1000)
        shot("03-books-next")
        phone.findObject(tag("skip"))?.click()
        find(tag("journey-sign-up"))
        shot("03-journey")
        tap("journey-sign-up")

        find(tag("email"))
        shot("04-sign-up")
        find(tag("email")).text = "reader${Random.nextInt(1_000_000)}@example.com"
        find(tag("password")).text = "a-long-password"
        tap("send")
        find(tag("daily"))
        shot("04-home-member")

        // The trial opens every book.
        tap("gift")
        find(tag("trial"))
        shot("04-trial")
        tap("trial")
        assertTrue(phone.wait(Until.gone(tag("gift")), 30_000))

        if (isTablet) open("ACCOUNT") else tap("settings")
        find(By.text("فعال تا"))
        shot("04-account")
        if (!isTablet) back()

        open("SHORTS")
        find(tag("short"))
        shot("05-short")
        swipeUp()
        shot("05-short-next")

        open("SEARCH")
        find(tag("search"))
        shot("05-search")
        find(tag("search")).text = "قدم"
        find(By.textContains("قدم‌های کوچک"))
        shot("06-results")
        tap(By.textContains("قدم‌های کوچک"))
        find(tag("read"))
        shot("07-book")
        swipeUp()
        shot("07-book-scrolled")
        find(tag("read"))
        tap(By.text("فهرست"))
        shot("07-book-outline")

        tap("download")
        find(tag("downloaded"))

        // A shelf of one's own, with this book on it.
        tap("shelves")
        tap(By.text("قفسهٔ تازه"))
        find(By.clazz("android.widget.EditText").focusable(true)).text = "برای تعطیلات"
        tap(By.text("ساختن"))
        val chosen = find(By.hasDescendant(By.text("برای تعطیلات")).clickable(true))
        assertTrue("A new shelf takes the book at once", chosen.isSelected || chosen.isChecked)
        shot("07-book-shelves")
        back()

        tap("read")
        val text = find(words)
        shot("08-reader")
        // Select a word and keep it.
        val place = text.visibleBounds
        val x = place.left + place.width() * 3 / 4
        phone.swipe(x, place.top + 40, x, place.top + 40, 240)
        find(By.text("هایلایت"))
        shot("09-selection")
        tap(By.text("هایلایت"))
        tap("text-settings")
        shot("09-settings")
        back()

        tap("next")
        shot("09-reader-next")
        assertTrue("The page moves to the next idea", phone.hasObject(By.text("ایدهٔ ۱")))
        tap("listen")
        assertTrue(phone.wait(Until.gone(tag("time").text("۰:۰۰")), 20_000))
        shot("10-reader-playing")
        tap("open-player")
        find(tag("part"))
        shot("10-player")
        // The recordings are short; the next idea starts by itself.
        find(tag("part").textContains("ایدهٔ ۲"))
        tap("close-player")
        // Otherwise the voice would finish the short demo book meanwhile.
        tap("listen")
        shot("10-reader-followed")
        tap("close-reader")
        find(tag("mini-player"))
        shot("11-mini-player")

        open("LIBRARY")
        find(tag("continue"))
        shot("12-library")
        // The book liked in the welcome came along.
        tap("library-SAVED")
        find(tag("saved"))
        shot("12-saved")
        back()
        tap("library-HIGHLIGHTS")
        tap("highlighted")
        shot("13-highlights")
        back()
        back()
        tap("library-COPIES")
        shot("14-downloads")
        back()
        tap("history")
        shot("14-history")
        back()
        if (!phone.hasObject(By.text("برای تعطیلات"))) act(tag("library")) { it.scroll(Direction.DOWN, 0.8f) }
        tap(By.text("برای تعطیلات"))
        tap("share-shelf")
        find(tag("send-shelf"))
        shot("14-shelf")
        back()

        open("HOME")
        shot("15-home")
        if (isTablet) phone.setOrientationPortrait() else phone.setOrientationLandscape()
        shot("16-home-turned")
        phone.setOrientationNatural()
        phone.unfreezeRotation()
    }

    /** Started again after the journey: the place in the book had reached the server. */
    @Test
    fun b_comesBack() {
        launch()
        find(By.text("ادامهٔ مطالعه"))
    }

    @Test
    fun c_darkMode() {
        (tools.targetContext.applicationContext as VaraqApp).storage.turn("welcomed", true)
        shell("cmd uimode night yes")
        try {
            launch()
            find(tag("daily"))
            shot("20-dark-home")
            // The end of a row, where a book with a long title is; its cover is as large as the others.
            swipeUp()
            var row = 0
            act(By.text("پرطرفدارها")) { row = it.visibleBounds.bottom + phone.displayWidth / 5 }
            repeat(3) {
                phone.swipe(phone.displayWidth / 5, row, phone.displayWidth * 4 / 5, row, 20)
                shot("20-dark-row-$it")
            }
            phone.swipe(phone.displayWidth / 2, phone.displayHeight * 3 / 10, phone.displayWidth / 2, phone.displayHeight * 8 / 10, 20)
            tap("daily")
            find(tag("read"))
            shot("20-dark-book")
            tap("read")
            find(words)
            shot("21-dark-reader")
        } finally {
            shell("cmd uimode night no")
        }
    }
}
