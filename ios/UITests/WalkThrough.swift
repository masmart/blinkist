import XCTest

/// Uses the app as a new reader would, against `Tools/demo_server.py`.
final class WalkThrough: XCTestCase {
    private var app: XCUIApplication!
    private let system = XCUIApplication(bundleIdentifier: "com.apple.springboard")

    override func setUp() {
        continueAfterFailure = false
        app = XCUIApplication()
        app.launchArguments = ["-reset"]
        app.launchEnvironment = ["KETABCH_SERVER": "http://localhost:5055"]
    }

    override func tearDown() {
        if testRun?.failureCount ?? 0 > 0 { shot("99-failed") }
    }

    private func shot(_ name: String) {
        // Covers and animations need a moment.
        Thread.sleep(forTimeInterval: 1.2)
        let picture = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        picture.name = name
        picture.lifetime = .keepAlways
        add(picture)
    }

    private var isPad: Bool { UIDevice.current.userInterfaceIdiom == .pad }

    @discardableResult
    private func find(_ element: XCUIElement, _ wait: TimeInterval = 60, line: UInt = #line) -> XCUIElement {
        XCTAssertTrue(element.waitForExistence(timeout: wait), "\(element) is missing", line: line)
        return element
    }

    private func open(_ place: String) {
        if isPad {
            let row = app.staticTexts[place].firstMatch
            if !row.exists || !row.isHittable { app.navigationBars.buttons.firstMatch.tap() }
            find(row).tap()
        } else {
            find(app.tabBars.buttons[place]).tap()
        }
    }

    func testReaderJourney() {
        XCUIDevice.shared.orientation = isPad ? .landscapeLeft : .portrait
        app.launch()

        // The welcome: what the app is, then four questions.
        find(app.buttons["start"])
        shot("01-start")
        app.buttons["start"].tap()
        find(app.buttons["tell"])
        shot("02-moment")
        for number in 1...3 {
            app.swipeRight()
            shot("02-moment-\(number)")
        }
        app.buttons["tell"].tap()
        XCTAssertFalse(find(app.buttons["continue"]).isEnabled)
        app.buttons["ساختن عادت‌های بهتر"].tap()
        shot("03-goals")
        app.buttons["continue"].tap()
        find(app.staticTexts["۱۵ دقیقه در روز"])
        shot("03-promise")
        app.buttons["continue"].tap()
        let area = find(app.buttons["سلامت و آرامش"])
        XCTAssertTrue(area.isSelected, "The goal suggests this")
        shot("03-areas")
        app.buttons["continue"].tap()
        find(app.buttons["روان‌شناسی"]).tap()
        app.buttons["سلامت"].tap()
        shot("03-categories")
        app.buttons["continue"].tap()
        let allow = system.buttons["Allow"]
        if allow.waitForExistence(timeout: 15) { allow.tap() }
        find(app.buttons["like"])
        shot("03-books")
        app.buttons["like"].tap()
        Thread.sleep(forTimeInterval: 1)
        shot("03-books-next")
        if app.buttons["skip"].exists { app.buttons["skip"].tap() }
        find(app.buttons["journey-sign-up"])
        shot("03-journey")
        app.buttons["journey-sign-up"].tap()

        let email = find(app.textFields["email"])
        shot("04-sign-up")
        email.tap()
        email.typeText("reader\(Int.random(in: 0...999_999))@example.com")
        let password = app.secureTextFields["password"]
        password.tap()
        password.typeText("a-long-password")
        app.buttons["send"].tap()

        // iOS offers to keep the password, at a moment of its own choosing.
        let gift = app.buttons["gift"]
        for _ in 1...10 where !(gift.exists && gift.isHittable) {
            for place in [app!, system] {
                let later = place.buttons["Not Now"].firstMatch
                if later.waitForExistence(timeout: 2) { later.tap() }
            }
        }
        find(app.buttons["daily"])
        shot("04-home-member")

        // The trial opens every book.
        find(gift).tap()
        find(app.buttons["trial"])
        shot("04-trial")
        app.buttons["trial"].tap()
        XCTAssertTrue(gift.waitForNonExistence(timeout: 30))

        if isPad { open("حساب") } else { find(app.buttons["settings"]).tap() }
        find(app.staticTexts.matching(NSPredicate(format: "label CONTAINS 'فعال تا'")).firstMatch)
        shot("04-account")
        if !isPad { app.navigationBars.buttons.firstMatch.tap() }

        open("کوتاه")
        find(app.buttons["short"].firstMatch)
        shot("05-short")
        app.swipeUp()
        shot("05-short-next")

        open("جستجو")
        shot("05-search")
        let search = find(app.searchFields.firstMatch)
        search.tap()
        search.typeText("قدم")
        let result = find(app.buttons.matching(NSPredicate(format: "label CONTAINS 'قدم‌های کوچک'")).firstMatch)
        shot("06-results")
        result.tap()
        find(app.buttons["read"])
        shot("07-book")

        app.swipeUp()
        shot("07-book-scrolled")
        XCTAssertTrue(app.buttons["read"].isHittable, "The main button stays in reach")
        app.buttons["فهرست"].firstMatch.tap()
        shot("07-book-outline")

        app.buttons["دانلود برای مطالعهٔ آفلاین"].tap()
        find(app.buttons["حذف از دستگاه"], 30)

        app.buttons["read"].tap()
        find(app.textViews["idea-text"])
        shot("08-reader")
        app.buttons["next"].tap()
        find(app.staticTexts["ایدهٔ ۱"])

        // Select a word and keep it.
        app.textViews["idea-text"].press(forDuration: 1.2)
        let mark = app.descendants(matching: .any)["هایلایت"].firstMatch
        find(mark)
        shot("09-selection")
        mark.tap()

        find(app.buttons["listen"]).tap()
        find(app.buttons["open-player"]).tap()
        let time = find(app.staticTexts["time"])
        let moved = expectation(for: NSPredicate(format: "label != '۰:۰۰'"), evaluatedWith: time)
        wait(for: [moved], timeout: 20)
        shot("10-player")
        // The recordings are short; the next idea starts by itself.
        let next = expectation(for: NSPredicate(format: "label CONTAINS 'ایدهٔ ۲'"), evaluatedWith: app.staticTexts["part"])
        wait(for: [next], timeout: 40)
        app.buttons["close-player"].tap()
        find(app.staticTexts["ایدهٔ ۲"])
        app.buttons["close-reader"].tap()

        find(app.buttons["mini-player"])
        shot("11-mini-player")
        // Otherwise the voice would finish the short demo book meanwhile.
        app.buttons["play"].firstMatch.tap()

        open("کتابخانه")
        shot("12-library")
        // The book liked in the welcome came along.
        app.buttons["ذخیره‌شده"].tap()
        find(app.buttons["برداشتن از کتابخانه"].firstMatch)
        shot("12-saved")
        // On a phone the row of parts is wider than the screen.
        if !app.buttons["هایلایت‌ها"].isHittable { app.buttons["تمام‌شده"].swipeRight() }
        app.buttons["هایلایت‌ها"].tap()
        shot("13-highlights")
        app.buttons["دانلودها"].tap()
        shot("14-downloads")

        open("خانه")
        shot("15-home")
        XCUIDevice.shared.orientation = isPad ? .portrait : .landscapeLeft
        shot("16-home-turned")
        XCUIDevice.shared.orientation = isPad ? .landscapeLeft : .portrait

        // The place in the book reached the server.
        app.terminate()
        app.launchArguments = []
        app.launch()
        find(app.staticTexts["ادامهٔ مطالعه"])
    }

    func testDarkMode() {
        app.launchArguments = ["-reset", "-dark", "-welcomed", "YES"]
        app.launch()
        find(app.buttons["daily"])
        shot("20-dark-home")
        app.buttons["daily"].tap()
        find(app.buttons["read"])
        shot("20-dark-book")
        app.buttons["read"].tap()
        find(app.textViews["idea-text"])
        shot("21-dark-reader")
    }
}
