import { defineConfig } from "vitest/config";

// Vitest runs only the Phone page's and the Viewer's seam tests, which sit with the other seam tests in tests/.
// The include must match pyproject.toml's [[tool.voicewell.test-seams]], which scripts/shape.py holds it to. Before
// its tests, a run takes its turn on the Mac, as pytest's runs do (#424).
export default defineConfig({
  test: {
    include: ["tests/phone_page.test.ts", "tests/phone_page_drawn.test.ts", "tests/viewer.test.ts"],
    globalSetup: ["./scripts/test-runs-take-turns.mjs"],
  },
});
