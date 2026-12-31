import { configDefaults, defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    include: ["**/*.test.ts"],
    exclude: [...configDefaults.exclude, ".claude/worktrees/**"],
    globalSetup: ["scripts/running_tests/vitest_only_by_name.mjs"],
  },
});
