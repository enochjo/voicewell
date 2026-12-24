import { defineConfig } from "vitest/config";

// Vitest runs every JS program's seam test, found by its name, <program>.test.ts, beside its program.
export default defineConfig({
  test: {
    include: ["**/*.test.ts"],
  },
});
