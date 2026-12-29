import { defineConfig } from "vite";

export default defineConfig({
  root: "phone_page/page",
  build: {
    outDir: "../dist",
    emptyOutDir: true,
    rolldownOptions: {
      input: [
        "phone_page/page/index.html",
        "phone_page/page/about/index.html",
        "phone_page/page/about/terms/index.html",
      ],
    },
  },
});
