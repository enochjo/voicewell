import { defineConfig } from "vite";

// Builds the Page into plain browser files in phone_page/dist, which the Front desk serves.
export default defineConfig({
  root: "phone_page/page",
  build: {
    outDir: "../dist",
    emptyOutDir: true,
  },
});
