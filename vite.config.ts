import { defineConfig } from "vite";

// Builds the Phone page into plain browser files in phone_page/dist, which the Front desk serves: the page itself, and
// the specimen page of its design tokens and components, hidden at /specimen.html.
export default defineConfig({
  root: "phone_page",
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rolldownOptions: { input: ["phone_page/index.html", "phone_page/specimen.html"] },
  },
});
