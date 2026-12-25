import XCTest

/// Uses the app as a new reader would, against `Tools/demo_server.py`.
final class WalkThrough: XCTestCase {
    private var app: XCUIApplication!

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

        // A guest sees the shop window and today's free book.
        find(app.buttons["daily"])
        shot("01-home-guest")

        open("حساب")
        find(app.buttons["open-sign-in"]).tap()
        find(app.buttons["ثبت‌نام"]).tap()
        shot("02-sign-up")
        let email = find(app.textFields["email"])
        email.tap()
        email.typeText("reader\(Int.random(in: 0...999_999))@example.com")
        let password = app.secureTextFields["password"]
        password.tap()
        password.typeText("a-long-password")
        app.buttons["send"].tap()

        // iOS offers to keep the password, at a moment of its own choosing.
        let habit = find(app.buttons["عادت"]), system = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        for _ in 1...6 where !habit.isSelected {
            for place in [app!, system] {
                let later = place.buttons["Not Now"].firstMatch
                if later.waitForExistence(timeout: 2) { later.tap() }
            }
            if habit.isHittable { habit.tap() }
            Thread.sleep(forTimeInterval: 1)
        }
        XCTAssertTrue(habit.isSelected)
        shot("03-interests")
        app.buttons["ذخیره"].tap()

        // The trial opens every book.
        find(app.buttons["trial"]).tap()
        find(app.staticTexts.matching(NSPredicate(format: "label CONTAINS 'فعال تا'")).firstMatch)
        shot("04-account")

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
        app.launchArguments = ["-reset", "-dark"]
        app.launch()
        find(app.buttons["daily"]).tap()
        find(app.buttons["read"])
        shot("20-dark-book")
        app.buttons["read"].tap()
        find(app.textViews["idea-text"])
        shot("21-dark-reader")
    }
}
