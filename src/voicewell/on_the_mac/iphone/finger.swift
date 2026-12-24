// The finger on the simulated iPhone: a UI test that asserts nothing. It asks this folder's __init__.py for one thing to do at
// a time, does it in Safari, and answers with nothing, or with all the screen holds where what it was to find isn't there.
import XCTest

private struct Ask: Decodable {
  let does: String
  // A web address, a name on the screen, what to type, which way to swipe, or the file a picture goes in.
  let what: String
  // How many seconds it may take to show.
  let within: Double
}

private struct NotThere: Error {}

final class Finger: XCTestCase {
  private let safari = XCUIApplication(bundleIdentifier: "com.apple.mobilesafari")
  private var opened = false

  @MainActor func testFinger() throws {
    var said = ""
    while let ask = asked(having: said) {
      do {
        try make(ask)
        said = ""
      } catch {
        said = safari.debugDescription
      }
    }
  }

  // The next thing to do, given how the last went, or none once no run has had any for 10 minutes. Until then it stays for the
  // next run, as it and Safari take long to start.
  private func asked(having said: String) -> Ask? {
    let ends = Date(timeIntervalSinceNow: 600)
    while Date() < ends {
      if let ask = answer(to: said) { return ask }
      Thread.sleep(forTimeInterval: 0.2)
    }
    return nil
  }

  private func answer(to said: String) -> Ask? {
    let asks = ProcessInfo.processInfo.environment["FINGER_ASKS"]!
    var asking = URLRequest(url: URL(string: asks)!, timeoutInterval: 3600)
    asking.httpMethod = "POST"
    asking.httpBody = Data(said.utf8)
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
      // Only a Safari it opened itself can be touched.
      if !opened { safari.terminate() }
      opened = true
      safari.open(URL(string: ask.what)!)
    case "tap":
      let tappable = [XCUIElement.ElementType.button, .link, .textField, .switch].map(\.rawValue)
      let named = NSPredicate(format: "elementType IN %@ AND label == %@ AND enabled == YES", tappable, ask.what)
      try still(there(shown.matching(named).firstMatch, ask)).tap()
    case "type":
      _ = try there(safari.keyboards.firstMatch, ask)
      safari.typeText(ask.what)
    case "see":
      _ = try there(shown.matching(NSPredicate(format: "label CONTAINS %@", ask.what)).firstMatch, ask)
    case "swipe":
      ask.what == "up" ? page.swipeUp() : page.swipeDown()
    case "reload":
      try there(safari.buttons[ask.what], ask).tap()
    case "picture":
      try pictured(ask).write(to: URL(fileURLWithPath: ask.what))
    default:
      fatalError("no finger can \(ask.does)")
    }
  }

  @MainActor private func there(_ element: XCUIElement, _ ask: Ask) throws -> XCUIElement {
    // XCTest's own wait looks only once a second.
    let ends = Date(timeIntervalSinceNow: ask.within)
    while !element.exists {
      guard Date() < ends else { throw NotThere() }
      Thread.sleep(forTimeInterval: 0.05)
    }
    return element
  }

  // What still moves, such as a row folding open, would be tapped where it no longer is.
  @MainActor private func still(_ element: XCUIElement) -> XCUIElement {
    var before = element.frame
    while true {
      Thread.sleep(forTimeInterval: 0.1)
      let now = element.frame
      if now == before { return element }
      before = now
    }
  }

  // The whole screen at full size, once it stands still, or as it is where something never does.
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
