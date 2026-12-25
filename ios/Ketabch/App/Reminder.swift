import Observation
import UserNotifications

/// A notification each morning about the free book, planned on the device.
@MainActor
@Observable
final class Reminder {
    private(set) var isOn = UserDefaults.standard.bool(forKey: "reminder")
    static let refused = "اجازهٔ اعلان داده نشده است. می‌توانید آن را در تنظیمات دستگاه، بخش کتابچ، روشن کنید."
    private let name = "daily-book"

    /// Answers false when the reader has not allowed notifications.
    @discardableResult
    func turnOn() async -> Bool {
        let center = UNUserNotificationCenter.current()
        guard (try? await center.requestAuthorization(options: [.alert, .sound])) == true else {
            set(false)
            return false
        }
        let content = UNMutableNotificationContent()
        content.title = "کتاب رایگان امروز"
        content.body = "کتاب تازه‌ای برای امروز آماده است. چند دقیقه وقت دارید؟"
        content.sound = .default
        let trigger = UNCalendarNotificationTrigger(dateMatching: DateComponents(hour: 9), repeats: true)
        do {
            try await center.add(UNNotificationRequest(identifier: name, content: content, trigger: trigger))
        } catch {
            set(false)
            return false
        }
        set(true)
        return true
    }

    func turnOff() {
        UNUserNotificationCenter.current().removePendingNotificationRequests(withIdentifiers: [name])
        set(false)
    }

    private func set(_ value: Bool) {
        isOn = value
        UserDefaults.standard.set(value, forKey: "reminder")
    }
}
