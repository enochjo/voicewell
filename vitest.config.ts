import { defineConfig } from "vitest/config";

// Vitest runs only the Phone page's seam test, which sits with the other seam tests in tests/ (ADR 39);
// the journey tests in tests/phone_page_journeys/ run in a browser under their own limit.
export default defineConfig({
  test: { include: ["tests/phone_page.test.ts"] },
});
