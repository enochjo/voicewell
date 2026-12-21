import { defineConfig } from "vite";

// Builds the try page, the Phone page in the Scripted World, into its own folder, which the drawing test serves; apart
// from the Phone page's build, so it never ships with the Front desk.
export default defineConfig({
  root: "phone_page",
  build: { outDir: "try_dist", emptyOutDir: true, rollupOptions: { input: "phone_page/try.html" } },
});
