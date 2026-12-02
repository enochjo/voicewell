import { defineConfig } from "vitest/config";

// Vitest runs only the Phone page's seam test, which sits with the other seam tests in tests/ (ADR 39);
// the journey tests run in a browser under their own Slow line. The include must match pyproject.toml's
// [[tool.voicewell.test-seams]], which scripts/check_tests.py shape holds it to.
export default defineConfig({
  test: { include: ["tests/phone_page.test.ts"] },
});
