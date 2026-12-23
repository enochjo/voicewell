import { defineConfig } from "vitest/config";

// Vitest runs every JS program's seam test, found by its name, <program>.test.ts, beside its program. Before its
// tests, a run joins the Mac's memory budget, as pytest's runs do.
export default defineConfig({
  test: {
    include: ["**/*.test.ts"],
    globalSetup: ["./scripts/running_tests/memory_budget.mjs"],
  },
});
