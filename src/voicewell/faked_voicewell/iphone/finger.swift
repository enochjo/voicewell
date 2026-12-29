import XCTest

private struct Ask: Decodable {
  let does: String
  let what: String
  let within: Double
  let belowTheTab: CGFloat?
}

private enum Went {
  case started
  case did
  case notThere(screen: String)

  var path: String {
    switch self {
    case .started: "started"
    case .did: "did"
    case .notThere: "not-there"
    }
  }

  var body: Data {
    if case .notThere(let screen) = self { Data(screen.utf8) } else { Data() }
  }
}

private struct NotThere: Error {}

final class Finger: XCTestCase {
  private let safari = XCUIApplication(bundleIdentifier: "com.apple.mobilesafari")

  @MainActor func testFinger() throws {
    var went = Went.started
    while let ask = asked(having: went) {
      do {
        try make(ask)
        went = .did
      } catch {
        went = .notThere(screen: safari.debugDescription)
      }
    }
  }

  private func asked(having went: Went) -> Ask? {
    let ends = Date(timeIntervalSinceNow: 600)
    while Date() < ends {
      if let ask = answer(to: went) { return ask }
      Thread.sleep(forTimeInterval: 0.2)
    }
    return nil
  }

  private func answer(to went: Went) -> Ask? {
    let asks = ProcessInfo.processInfo.environment["FINGER_ASKS"]!
    var asking = URLRequest(url: URL(string: asks + went.path)!, timeoutInterval: 3600)
    asking.httpMethod = "POST"
    asking.httpBody = went.body
    var told: Data?
    let answered = DispatchSemaphore(value: 0)
    URLSession.shared.dataTask(with: asking) { data, _, _ in
      told = data
      answered.signal()
    }.resume()
    answered.wait()
    return told.flatMap { try? JSONDecoder().decode(Ask.self, from: $0) }
  }

  @MainActor private func make(_ ask: Ask) throws {
    let page = safari.webViews.firstMatch
    let shown = page.descendants(matching: .any)
    switch ask.does {
    case "open":
      safari.open(URL(string: ask.what)!)
    case "tap":
      let tappable = [XCUIElement.ElementType.button, .link, .textField, .switch].map(\.rawValue)
      let named = NSPredicate(format: "elementType IN %@ AND label == %@ AND enabled == YES", tappable, ask.what)
      let sought = try there(shown.matching(named).firstMatch, ask)
      let tip = safari.descendants(matching: .any)["dismiss popup"].firstMatch
      if tip.exists { tip.tap() }
      still(sought).tap()
    case "type":
      _ = try there(safari.keyboards.firstMatch, ask)
      safari.typeText(ask.what)
    case "see":
      _ = try there(shown.matching(NSPredicate(format: "label CONTAINS %@", ask.what)).firstMatch, ask)
    case "swipe-down":
      page.swipeDown()
    case "scroll":
      try scroll(ask, belowTheTab: ask.belowTheTab!)
    case "reload":
      try there(safari.buttons[ask.what], ask).tap()
    case "picture":
      try pictured(ask).write(to: URL(fileURLWithPath: ask.what))
    default:
      fatalError("no finger can \(ask.does)")
    }
  }

  @MainActor private func scroll(_ ask: Ask, belowTheTab wanted: CGFloat) throws {
    let page = safari.webViews.firstMatch
    let words = try there(page.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", ask.what)).firstMatch, ask)
    let tab = page.buttons["Menu"]
    let ends = Date(timeIntervalSinceNow: ask.within)
    while true {
      let left = wanted - (words.frame.minY - tab.frame.midY)
      if abs(left) <= 4 { return }
      guard Date() < ends else { throw NotThere() }
      let drag = max(-400, min(400, left + (left > 0 ? 10 : -10)))
      let from = page.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.5))
        .withOffset(CGVector(dx: 0, dy: -drag / 2))
      from.press(
        forDuration: 0, thenDragTo: from.withOffset(CGVector(dx: 0, dy: drag)), withVelocity: .fast,
        thenHoldForDuration: 0.3)
    }
  }

  @MainActor private func there(_ element: XCUIElement, _ ask: Ask) throws -> XCUIElement {
    let ends = Date(timeIntervalSinceNow: ask.within)
    while !element.exists {
      guard Date() < ends else { throw NotThere() }
      Thread.sleep(forTimeInterval: 0.05)
    }
    return element
  }

  @MainActor private func still(_ element: XCUIElement) -> XCUIElement {
    var before = element.frame
    while true {
      Thread.sleep(forTimeInterval: 0.1)
      let now = element.frame
      if now == before { return element }
      before = now
    }
  }

  @MainActor private func pictured(_ ask: Ask) -> Data {
    let ends = Date(timeIntervalSinceNow: ask.within)
    var before = Data()
    while true {
      let now = XCUIScreen.main.screenshot().pngRepresentation
      if now == before || Date() > ends { return now }
      before = now
    }
  }
}
