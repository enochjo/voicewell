import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    expect: { requireAssertions: true },
    include: ["**/*.test.ts"],
    globalSetup: ["scripts/running_tests/vitest_only_by_name.mjs"],
  },
});
