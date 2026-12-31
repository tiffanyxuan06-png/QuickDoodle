import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Flask serves the page, so the build only has to produce app.js and app.css.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "../app/static/dist",
    emptyOutDir: true,
    rollupOptions: {
      input: { app: "src/main.jsx" },
      output: { entryFileNames: "[name].js", assetFileNames: "[name][extname]" },
    },
  },
});
