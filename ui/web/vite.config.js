// Vite build for the Jarvis web UI. Output: ui/web/dist (served by jarvis/ipc/web.py).
// Two pages: index.html (the web UI) and reader.html (D214: the answer reader, docked on the right of the screen).
// No inline scripts in the output (the daemon's Content-Security-Policy forbids them), so the
// module-preload polyfill, which Vite would inline, is turned off.
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  plugins: [vue()],
  base: "/",
  build: {
    outDir: "dist",
    emptyOutDir: true,
    modulePreload: { polyfill: false },
    assetsInlineLimit: 0, // fonts/images as files, never inline data
    // "index" keeps the web UI's script named index-….js; jarvis.js compares that name to see a new build
    rollupOptions: { input: { index: "index.html", reader: "reader.html" } },
  },
});
