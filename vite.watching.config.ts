import { defineConfig } from "vite";

// Builds the Bench's Watching page into its own dist, which scripts/bench watch serves on the Mac; apart from the Phone
// page's build, so it never ships with the Front desk (ADR 158).
export default defineConfig({
  root: "src/voicewell/bench/watching/page",
  build: { outDir: "dist", emptyOutDir: true },
});
