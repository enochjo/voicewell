import { defineConfig } from "vite";

// Builds the Benchmark's Viewer into its own dist, which scripts/bench view serves on the Mac; apart from the Phone
// page's build, so it never ships with the Front desk.
export default defineConfig({
  root: "src/voicewell/benchmark/viewer/page",
  build: { outDir: "dist", emptyOutDir: true },
});
