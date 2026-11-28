import { defineConfig } from "vite";

// Builds the Phone page into plain browser files in phone_page/dist, which the Front desk serves (ADRs 38, 54).
export default defineConfig({
  root: "phone_page",
  build: { outDir: "dist", emptyOutDir: true },
});
