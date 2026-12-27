package app.ketabch.app

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.ketabch.server.Book
import app.ketabch.server.Library
import app.ketabch.server.Server
import app.ketabch.server.ServerError
import app.ketabch.server.SignedIn
import app.ketabch.server.User
import app.ketabch.server.json
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

/** Who is signed in. */
class Session(val server: Server, private val storage: Storage, private val scope: CoroutineScope) {
    var user by mutableStateOf<User?>(null)
        private set

    /** Grows whenever a list on screen may be out of date. */
    var changes by mutableIntStateOf(0)
        private set

    /** Slugs of the books kept in the library. */
    var saved by mutableStateOf(emptySet<String>())
        private set

    var onSignOut: () -> Unit = {}

    val isSignedIn get() = user != null

    init {
        server.token = storage["token"]
        if (server.token != null) user = storage["user"]?.let { runCatching { json.decodeFromString<User>(it) }.getOrNull() }
        server.onSignedOut = ::end
    }

    fun changed() { changes++ }

    suspend fun signIn(email: String, password: String) = start(server.send("POST", "login", "email" to email, "password" to password))

    suspend fun register(email: String, password: String) = start(server.send("POST", "register", "email" to email, "password" to password))

    suspend fun changePassword(old: String, new: String) = start(server.send("PUT", "me/password", "password" to old, "new_password" to new))

    /** Ask the server again, for example after the email was confirmed. */
    suspend fun refresh() {
        if (server.token == null) return
        try {
            update(server.get("me"))
        } catch (_: ServerError) {
            return
        }
        loadSaved()
    }

    suspend fun loadSaved() {
        if (!isSignedIn) return
        try {
            val library: Library = server.get("library")
            if (isSignedIn) saved = library.saved.map { it.slug }.toSet()
        } catch (_: ServerError) {
            // The marks stay as they were until the next try.
        }
    }

    /** Shows the change at once and takes it back if the server refuses. */
    suspend fun save(book: Book, wanted: Boolean) {
        saved = if (wanted) saved + book.slug else saved - book.slug
        try {
            server.perform(if (wanted) "PUT" else "DELETE", "books/${book.slug}/saved")
        } catch (error: ServerError) {
            saved = if (wanted) saved - book.slug else saved + book.slug
            throw error
        }
    }

    fun update(fresh: User) {
        if (server.token == null) return
        val old = user
        user = fresh
        storage["user"] = json.encodeToString(fresh)
        if (old?.canReadAll != fresh.canReadAll || old.needsVerification != fresh.needsVerification) changed()
    }

    fun signOut() = end()

    suspend fun close(password: String) {
        server.perform("POST", "me/close", "password" to password)
        end()
    }

    private fun start(answer: SignedIn) {
        storage["token"] = answer.token
        server.token = answer.token
        update(answer.user)
        changed()
        scope.launch { loadSaved() }
    }

    private fun end() {
        if (server.token == null && user == null) return
        onSignOut()
        storage["token"] = null
        storage["user"] = null
        server.token = null
        user = null
        saved = emptySet()
        changed()
    }
}
