// Vite build for the Jarvis web UI. Output: ui/web/dist (served by jarvis/ipc/web.py).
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
  },
});
