import XCTest

/// Uses the app as a new reader would, against `Tools/demo_server.py`.
final class WalkThrough: XCTestCase {
    private var app: XCUIApplication!
    private let system = XCUIApplication(bundleIdentifier: "com.apple.springboard")

    override func setUp() {
        continueAfterFailure = false
        app = XCUIApplication()
        // Shorts move on by themselves, faster than a slow machine takes pictures.
        app.launchArguments = ["-reset", "-still"]
        app.launchEnvironment = ["VARAQ_SERVER": "http://localhost:5055"]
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

    /// The system names the button after the page before, or just "Back".
    private func back(to title: String) {
        let bar = app.navigationBars.buttons
        let named = bar.matching(NSPredicate(format: "identifier == 'BackButton' OR label IN %@", [title, "Back", "بازگشت"])).firstMatch
        find(named).tap()
        Thread.sleep(forTimeInterval: 0.8)
    }

    /// Pages above and below are there too, so go by the place on screen.
    private func onScreen(_ query: XCUIElementQuery) -> XCUIElement? {
        let screen = app.frame
        return query.allElementsBoundByIndex.first { item in
            guard item.exists else { return false }
            let frame = item.frame
            return !frame.isEmpty && screen.contains(CGPoint(x: frame.midX, y: frame.midY))
        }
    }

    /// Touches the middle of it, as a finger would.
    private func touch(_ id: String, _ wait: TimeInterval = 30, line: UInt = #line) {
        let end = Date.now.addingTimeInterval(wait)
        repeat {
            if let found = onScreen(app.buttons.matching(identifier: id)) {
                return found.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
            }
            Thread.sleep(forTimeInterval: 0.5)
        } while Date.now < end
        let tree = XCTAttachment(string: app.debugDescription)
        tree.name = "tree"
        tree.lifetime = .keepAlways
        add(tree)
        XCTFail("\(id) is not on screen", line: line)
    }

    /// Goes through every stage of the short on screen, or first to the next one.
    private func finishShort(_ name: String) {
        let book = app.buttons.matching(identifier: "short"), option = app.buttons.matching(identifier: "short-option-0")
        if onScreen(book) != nil { app.swipeUp() }
        shot("\(name)-cover")
        for stage in 1...6 {
            touch("short-forward")
            shot("\(name)-\(stage)")
            if onScreen(option) != nil {
                touch("short-option-0")
                shot("\(name)-\(stage)-answer")
            }
            if onScreen(book) != nil { return }
        }
        XCTFail("The short has no end")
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
        find(app.buttons["journey-continue"])
        shot("03-journey")
        app.buttons["journey-continue"].tap()
        find(app.buttons["journey-sign-up"])
        shot("03-journey-days")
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
        find(app.buttons["journey-continue"]).tap()
        find(app.buttons["trial"])
        shot("04-trial")
        app.buttons["trial"].tap()
        XCTAssertTrue(gift.waitForNonExistence(timeout: 30))

        if isPad { open("حساب") } else { find(app.buttons["settings"]).tap() }
        find(app.staticTexts.matching(NSPredicate(format: "label CONTAINS 'فعال تا'")).firstMatch)
        shot("04-account")
        app.swipeUp()
        find(app.switches["usage"])
        shot("04-account-end")
        if !isPad { app.navigationBars.buttons.firstMatch.tap() }

        open("کوتاه")
        find(app.staticTexts["راهنمای کوتاه‌ها"])
        shot("05-shorts-guide")
        app.swipeUp()
        for number in 1...2 { finishShort("05-short-\(number)") }
        touch("short-like")
        XCTAssertFalse(app.buttons["short-count"].exists, "The trial has no limit")
        touch("short")
        find(app.buttons["read"])
        back(to: "کوتاه")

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

        // A shelf of one's own, with this book on it.
        app.buttons["shelves"].firstMatch.tap()
        find(app.buttons["add-shelf"]).tap()
        let shelf = find(app.alerts.textFields.firstMatch)
        shelf.typeText("برای تعطیلات")
        app.alerts.buttons["ساختن"].tap()
        let chosen = find(app.buttons.matching(NSPredicate(format: "label CONTAINS 'برای تعطیلات'")).firstMatch)
        XCTAssertTrue(chosen.isSelected, "A new shelf takes the book at once")
        shot("07-book-shelves")
        app.buttons["close-shelves"].tap()

        find(app.buttons["read"]).tap()
        let text = app.textViews.matching(identifier: "idea-text")
        find(text.firstMatch)
        shot("08-reader")
        // Select a word and keep it.
        text.firstMatch.coordinate(withNormalizedOffset: CGVector(dx: 0.75, dy: 0)).withOffset(CGVector(dx: 0, dy: 16)).press(forDuration: 1.2)
        let mark = app.descendants(matching: .any)["هایلایت"].firstMatch
        find(mark)
        shot("09-selection")
        mark.tap()
        app.buttons["text-settings"].firstMatch.tap()
        shot("09-settings")
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.6)).tap()

        app.buttons["next"].tap()
        shot("09-reader-next")
        // On an iPad the list beside the page has the same words.
        if !isPad { XCTAssertTrue(app.staticTexts["ایدهٔ ۱"].firstMatch.isHittable, "The page moves to the next idea") }
        app.buttons["listen"].tap()
        let time = find(app.staticTexts["time"].firstMatch)
        let moved = expectation(for: NSPredicate(format: "label != '۰:۰۰'"), evaluatedWith: time)
        wait(for: [moved], timeout: 20)
        shot("10-reader-playing")
        app.buttons["open-player"].tap()
        find(app.staticTexts["part"])
        shot("10-player")
        // The recordings are short; the next idea starts by itself.
        let next = expectation(for: NSPredicate(format: "label CONTAINS 'ایدهٔ ۲'"), evaluatedWith: app.staticTexts["part"])
        wait(for: [next], timeout: 40)
        app.buttons["close-player"].tap()
        // Otherwise the voice would finish the short demo book meanwhile.
        app.buttons["listen"].tap()
        shot("10-reader-followed")
        app.buttons["close-reader"].tap()

        find(app.buttons["mini-player"])
        shot("11-mini-player")

        open("کتابخانه")
        find(app.buttons["continue"].firstMatch)
        shot("12-library")
        // The book liked in the welcome came along.
        app.buttons["library-saved"].tap()
        find(app.buttons["برداشتن از کتابخانه"].firstMatch)
        shot("12-saved")
        back(to: "کتابخانه")
        find(app.buttons["library-highlights"]).tap()
        find(app.buttons["highlighted"].firstMatch).tap()
        shot("13-highlights")
        back(to: "هایلایت‌ها")
        back(to: "کتابخانه")
        find(app.buttons["library-copies"]).tap()
        shot("14-downloads")
        back(to: "کتابخانه")
        find(app.buttons["history"]).tap()
        shot("14-history")
        back(to: "کتابخانه")
        let mine = app.buttons.matching(NSPredicate(format: "label CONTAINS 'برای تعطیلات'")).firstMatch
        find(mine)
        if !mine.isHittable { app.swipeUp() }
        mine.tap()
        find(app.buttons["share-shelf"]).tap()
        find(app.buttons["send-shelf"])
        shot("14-shelf")
        back(to: "کتابخانه")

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

    /// A long title far down a row must not squeeze its cover or move it from the line of the others.
    private func rowKeepsItsShape() {
        let title = app.staticTexts["پرطرفدارها"].firstMatch
        for _ in 1...6 where !title.exists || title.frame.minY > app.frame.height * 0.4 { drag(from: 0.7, to: 0.5) }
        func card(_ name: String) -> XCUIElement? {
            let cards = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", name)).allElementsBoundByIndex
            return cards.first { card in
                let space = card.frame.minY - title.frame.maxY
                return space > 0 && space < 120 && card.frame.midX > 0 && card.frame.midX < app.frame.width
            }
        }
        // The book with the most ratings opens the row.
        guard let first = card("ریاضی در آشپزخانه") else { return XCTFail("The row is missing") }
        let top = first.frame.minY
        let middle = (top + 60) / app.frame.height
        var long = card("Difficult Conversations")
        for _ in 1...8 where long == nil {
            let start = app.coordinate(withNormalizedOffset: CGVector(dx: 0.2, dy: middle))
            start.press(forDuration: 0.05, thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: 0.7, dy: middle)))
            Thread.sleep(forTimeInterval: 1)
            long = card("Difficult Conversations")
        }
        shot("20-dark-row")
        guard let long else { return XCTFail("The long title is missing") }
        XCTAssertEqual(long.frame.minY, top, accuracy: 1)
        // A square cover and at least three lines under it.
        XCTAssertGreaterThan(long.frame.height, long.frame.width + 60)
    }

    private func drag(from start: CGFloat, to end: CGFloat) {
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: start))
            .press(forDuration: 0.05, thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: end)))
        Thread.sleep(forTimeInterval: 1)
    }

    func testDarkMode() {
        app.launchArguments = ["-reset", "-dark", "-still", "-welcomed", "YES", "-shorts-guide", "YES"]
        app.launch()
        find(app.buttons["daily"])
        shot("20-dark-home")
        rowKeepsItsShape()
        app.terminate()
        app.launch()
        find(app.buttons["daily"])
        app.buttons["daily"].tap()
        find(app.buttons["read"])
        shot("20-dark-book")
        app.buttons["read"].tap()
        find(app.textViews["idea-text"].firstMatch)
        shot("21-dark-reader")
        app.buttons["close-reader"].tap()
        open("کوتاه")
        finishShort("22-dark-short")
        // A guest has a few shorts a day.
        touch("short-count")
        find(app.buttons["journey-continue"])
        shot("23-dark-journey")
        app.buttons["journey-continue"].tap()
        find(app.buttons["journey-sign-up"])
        shot("23-dark-journey-days")
    }
}
