import Foundation
import Security

/// Keeps the sign-in token. It stays on this device and out of backups.
enum Keychain {
    private static let query: [CFString: Any] = [
        kSecClass: kSecClassGenericPassword,
        kSecAttrService: "app.ketabch.ios",
        kSecAttrAccount: "token",
    ]

    static var token: String? {
        get {
            var result: CFTypeRef?
            let wanted = query.merging([kSecReturnData: true, kSecMatchLimit: kSecMatchLimitOne]) { $1 }
            guard SecItemCopyMatching(wanted as CFDictionary, &result) == errSecSuccess, let data = result as? Data else { return nil }
            return String(decoding: data, as: UTF8.self)
        }
        set {
            SecItemDelete(query as CFDictionary)
            guard let newValue else { return }
            let item = query.merging([
                kSecValueData: Data(newValue.utf8),
                // Audio goes on behind the lock screen and still needs the token.
                kSecAttrAccessible: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
            ]) { $1 }
            SecItemAdd(item as CFDictionary, nil)
        }
    }
}
