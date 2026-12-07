import { defineConfig } from "vitest/config";

// Vitest runs only the Phone page's seam test, which sits with the other seam tests in tests/ (ADR 150). The include
// must match pyproject.toml's [[tool.voicewell.test-seams]], which scripts/shape.py holds it to. Before its tests, a
// run takes its turn on the Mac, as pytest's runs do (#424).
export default defineConfig({
  test: { include: ["tests/phone_page.test.ts"], globalSetup: ["./scripts/test-runs-take-turns.mjs"] },
});
