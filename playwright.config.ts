import { defineConfig, devices } from "@playwright/test";

// The Front desk's address on the Mac, as src/voicewell/startups/on_the_mac.py serves it.
const frontDesk = "http://localhost:8080";

// The Phone page's journey tests (ADR 52; CODING_STANDARDS.md), run by scripts/check through
// scripts/check_tests.py journeys, which holds them to their own time limit. Each runs in Safari's engine on an
// iPhone's screen and in Android's Chrome on an Android phone's screen. testDir and outputDir must match pyproject.toml's
// [tool.voicewell.journeys], which scripts/check_tests.py shape holds them to.
export default defineConfig({
  testDir: "tests/phone_page_journeys",
  // Every step's screenshot, and the screen a journey failed at, one folder per journey and browser. Emptied on each
  // run.
  outputDir: "journey-screenshots",
  forbidOnly: true,
  projects: [
    { name: "iphone-safari", use: { ...devices["iPhone 15"] } },
    { name: "android-chrome", use: { ...devices["Pixel 7"] } },
  ],
  // At localhost, the name a person types. Playwright's engines try both of the Mac's own addresses there, so unlike
  // Safari itself they don't catch a Mac run listening on only one (spec #34).
  use: { baseURL: frontDesk, screenshot: "only-on-failure" },
  // The programs run exactly as scripts/run-on-the-mac runs them: the page built, so a page that no longer builds
  // fails, then the Front desk and a local session, with RunPod faked. Started once for the run and stopped at its
  // end, pass or fail. A port already in use fails the run rather than testing whatever holds it.
  webServer: {
    command: "scripts/run-on-the-mac",
    url: frontDesk,
    reuseExistingServer: false,
    // Stopped as Ctrl-C stops it by hand. That takes well under a second, so five seconds means it is stuck.
    gracefulShutdown: { signal: "SIGINT", timeout: 5000 },
  },
});
