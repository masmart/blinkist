package app.ketabch

import app.ketabch.app.Area
import app.ketabch.app.Goal
import app.ketabch.app.Session
import app.ketabch.app.Storage
import app.ketabch.app.Tastes
import app.ketabch.reading.Shelf
import app.ketabch.server.Answer
import app.ketabch.server.BookPage
import app.ketabch.server.Category
import app.ketabch.server.Request
import app.ketabch.server.Server
import app.ketabch.server.ServerError
import app.ketabch.server.User
import java.io.IOException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

/** Answers requests without a network. */
private class FakeSite {
    var answer: (Request) -> Answer = { Answer(200, "{}") }
    val requests = mutableListOf<String>()
    val server = Server("https://site.test") { request ->
        requests += "${request.method} ${request.url.removePrefix("https://site.test")}"
        answer(request)
    }
}

private class MapStorage : Storage {
    private val values = mutableMapOf<String, String>()
    override fun get(key: String) = values[key]
    override fun set(key: String, value: String?) {
        if (value == null) values.remove(key) else values[key] = value
    }
}

private suspend fun refused(work: suspend () -> Unit): ServerError {
    try {
        work()
    } catch (error: ServerError) {
        return error
    }
    throw AssertionError("Must fail")
}

class SiteTests {
    @get:Rule
    val folder = TemporaryFolder()

    private val site = FakeSite()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)

    private fun content(expires: String) = """
        {"book":{"slug":"a","title":"ت","author":"ن","tagline":"","cover":null,"minutes":5,"ideas":1,"rating":4.5,"ratings":2,"has_audio":false},
        "expires":"$expires","ideas":[{"id":1,"order":0,"title":"م","html":"<p>x</p>","has_audio":false}],"highlights":[],"progress":null}
    """

    private fun shelf(): Shelf {
        site.server.token = "t"
        return Shelf(site.server, scope, folder.root)
    }

    // Books on the device -----------------------------------------------------

    @Test
    fun copyOpensOfflineAndAfterRestart() = runBlocking {
        site.answer = { Answer(200, content("2999-01-01T00:00:00Z")) }
        shelf().download("a")
        site.answer = { throw IOException() }
        val shelf = shelf()
        assertEquals(1, shelf.content("a").ideas.size)
        assertTrue(shelf.size > 0)
        assertTrue(refused { shelf.content("b") }.isOffline)
        shelf.clear()
        assertTrue(shelf().copies.isEmpty())
    }

    @Test
    fun copyEndsWithTheSubscription() = runBlocking {
        val shelf = shelf()
        site.answer = { Answer(200, content("2020-01-01T00:00:00Z")) }
        shelf.download("a")
        assertNull("An expired copy must not open", shelf.copy("a"))
        site.answer = { Answer(200, content("2999-01-01T00:00:00Z")) }
        shelf.download("a")
        assertNotNull(shelf.copy("a"))
        site.answer = { Answer(403, """{"code":"subscription","message":"x"}""") }
        refused { shelf.content("a") }
        assertNull(shelf.copy("a"))
    }

    @Test
    fun progressWaitsForAConnection() = runBlocking {
        site.answer = { throw IOException() }
        val shelf = shelf()
        shelf.report("a", 2, 31.7)
        assertEquals(31, shelf().reports["a"]?.second)
        site.answer = { Answer(200, "{}") }
        shelf.sendReports()
        assertTrue(shelf.reports.isEmpty())
        assertTrue(shelf().reports.isEmpty())
        assertEquals("PUT /api/v1/books/a/progress", site.requests.last())
    }

    @Test
    fun refusedProgressIsDropped() {
        site.answer = { Answer(400, """{"code":"invalid","message":"x"}""") }
        val shelf = shelf()
        shelf.report("a", 2, 0.0)
        assertTrue(shelf.reports.isEmpty())
    }

    // The connection ----------------------------------------------------------

    @Test
    fun readingIsTriedAgainButWritingIsNot() = runBlocking {
        site.answer = { if (site.requests.size == 1) throw IOException() else Answer(200, """{"items":[],"total":0,"next":null}""") }
        assertEquals(0, site.server.get<BookPage>("books").total)
        assertEquals(2, site.requests.size)
        site.requests.clear()
        assertTrue(refused { site.server.perform("PUT", "books/a/saved") }.isOffline)
        assertEquals(1, site.requests.size)
    }

    @Test
    fun anEndedTokenSignsOut() = runBlocking {
        var ended = false
        site.server.token = "old"
        site.server.onSignedOut = { ended = true }
        site.answer = { Answer(401, """{"code":"signed_out","message":"x"}""") }
        refused { site.server.get<User>("me") }
        assertTrue(ended)
    }

    @Test
    fun anUnexpectedAnswerIsNotACrash() = runBlocking {
        site.answer = { Answer(200, "<html>") }
        assertEquals("unreadable", refused { site.server.get<User>("me") }.code)
        site.answer = { Answer(500, "<html>") }
        assertEquals("unreadable", refused { site.server.get<User>("me") }.code)
        site.answer = { Answer(502, "") }
        assertTrue(refused { site.server.get<User>("me") }.isOffline)
    }

    // The welcome's answers ---------------------------------------------------

    private fun category(id: Int, key: String) = Category(id, key, key, key)

    @Test
    fun everyCategoryOfTheSiteHasAnArea() {
        val names = listOf(
            "Economics", "Nature & the Environment", "Creativity", "Management & Leadership", "Marketing & Sales", "Productivity",
            "Motivation & Inspiration", "Personal Development", "Biography & Memoir", "Sex & Relationships", "Corporate Culture",
            "Education", "Health & Nutrition", "Science", "Career & Success", "Religion & Spirituality", "Communication Skills",
            "Mindfulness & Happiness", "Entrepreneurship", "Money & Investments", "Parenting", "Philosophy",
        )
        for (name in names) if (Area.entries.none { it.holds(category(1, name)) }) fail(name)
    }

    @Test
    fun answersSurviveARestartAndNarrowTheCategories() {
        val storage = MapStorage()
        val all = listOf(category(1, "Science"), category(2, "Money & Investments"))
        val tastes = Tastes(storage)
        assertEquals(2, tastes.suited(all).size)
        tastes.toggle(Goal.WORLD)
        tastes.suggestAreas()
        assertEquals(listOf(1), tastes.suited(all).map { it.id })
        tastes.choose(setOf(1))
        tastes.like("a")
        val again = Tastes(storage)
        assertEquals(setOf(Area.SCIENCE, Area.CULTURE), again.areas)
        assertEquals(setOf(1), again.categories)
        assertEquals(listOf("a"), again.liked)
    }

    @Test
    fun answersMoveToTheAccount() = runBlocking {
        val storage = MapStorage()
        val session = Session(site.server, storage, scope)
        val tastes = Tastes(storage)
        tastes.choose(setOf(1))
        tastes.like("a")
        tastes.like("gone")
        tastes.send(session)
        assertTrue("A guest has nowhere to send them", site.requests.isEmpty())

        site.answer = { request ->
            when (request.url.substringAfterLast("/")) {
                "login" -> Answer(
                    200,
                    """{"token":"t","user":{"email":"a@b.c","name":"","needs_verification":false,"subscription_required":false,"access_until":null,"trial_days":0,"can_read_all":true}}""",
                )
                "interests" -> Answer(200, """{"categories":[],"topics":[]}""")
                "library" -> Answer(200, """{"reading":[],"saved":[],"finished":[]}""")
                else -> if ("gone" in request.url) Answer(404, """{"code":"not_found","message":"x"}""") else Answer(204, "")
            }
        }
        session.signIn("a@b.c", "x")
        tastes.send(session)
        assertTrue(tastes.isEmpty)
        assertTrue("PUT /api/v1/me/interests" in site.requests)
        assertTrue("PUT /api/v1/books/a/saved" in site.requests)
        assertTrue("The account is still there after a restart", Session(site.server, storage, scope).isSignedIn)
        session.signOut()
        assertFalse(Session(site.server, storage, scope).isSignedIn)
    }
}
