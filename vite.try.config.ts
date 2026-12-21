import { defineConfig } from "vite";

// Builds the try page, the Page in the Scripted World, into its own folder, which the drawing test serves; apart from
// the Page's build, so it never ships with the Front desk.
export default defineConfig({
  root: "phone_page/scripted",
  build: { outDir: "../try_dist", emptyOutDir: true, rollupOptions: { input: "phone_page/scripted/try.html" } },
});
