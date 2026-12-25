import Foundation
import Observation

/// Who is signed in.
@MainActor
@Observable
final class Session {
    private(set) var user: User?
    /// Grows whenever a list on screen may be out of date.
    private(set) var changes = 0

    @ObservationIgnored let server: Server
    @ObservationIgnored var onSignOut: () -> Void = {}
    @ObservationIgnored private let storage: UserDefaults

    init(server: Server, storage: UserDefaults = .standard) {
        self.server = server
        self.storage = storage
        // The keychain outlives a deleted app, but the account should not.
        if !storage.bool(forKey: "installed") {
            Keychain.token = nil
            storage.set(true, forKey: "installed")
        }
        server.token = Keychain.token
        if server.token != nil, let data = storage.data(forKey: "user") {
            user = try? JSONDecoder().decode(User.self, from: data)
        }
        server.onSignedOut = { [weak self] in self?.end() }
    }

    var isSignedIn: Bool { user != nil }

    func changed() { changes += 1 }

    func signIn(email: String, password: String) async throws {
        start(try await server.send("POST", "login", ["email": email, "password": password]))
    }

    func register(email: String, password: String) async throws {
        start(try await server.send("POST", "register", ["email": email, "password": password]))
    }

    func changePassword(from old: String, to new: String) async throws {
        start(try await server.send("PUT", "me/password", ["password": old, "new_password": new]))
    }

    /// Ask the server again, for example after the email was confirmed.
    func refresh() async {
        guard server.token != nil, let fresh: User = try? await server.get("me") else { return }
        update(fresh)
    }

    func update(_ fresh: User) {
        guard server.token != nil else { return }
        let rights = user.map { [$0.canReadAll, $0.needsVerification] }
        user = fresh
        storage.set(try? JSONEncoder().encode(fresh), forKey: "user")
        if rights != [fresh.canReadAll, fresh.needsVerification] { changed() }
    }

    func signOut() { end() }

    func close(password: String) async throws {
        try await server.perform("POST", "me/close", ["password": password])
        end()
    }

    private func start(_ answer: SignedIn) {
        Keychain.token = answer.token
        server.token = answer.token
        update(answer.user)
        changed()
    }

    private func end() {
        guard server.token != nil || user != nil else { return }
        onSignOut()
        Keychain.token = nil
        server.token = nil
        user = nil
        storage.removeObject(forKey: "user")
        changed()
    }
}
