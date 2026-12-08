// Vite build for Jarvis's public website (D281, D284). Output: site/dist, published to GitHub Pages by
// .github/workflows/pages.yml and served locally by usertests/site.py.
// The site lives under /JARVIS/ on github.io, so that is the base of every address. It is one Vue app with clean
// addresses (/JARVIS/install, /JARVIS/docs/user-manual). `npm run build` runs this twice (the app, then
// src/entry-server.js with --ssr) and then prerender.js, which writes each page as its own HTML file and the
// 404.html that Pages serves for any other address (D288).
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  plugins: [vue()],
  base: "/JARVIS/",
  build: {
    outDir: "dist",
    emptyOutDir: true,
    assetsInlineLimit: 0,  // fonts as files, never inline data
  },
});
