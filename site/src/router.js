/* The website's pages, one route each (D284), with clean addresses under /JARVIS/. Each page's title and description
   come from meta.js, which the build also reads to write each page as its own HTML file (prerender.js, D288).
   makeRouter takes the history: the browser's own (main.js), or one in memory when the build draws a page
   (entry-server.js). A #part in an address (/install#step-7e) scrolls to it once the page is drawn, unfolding it
   when it is a folded part; the docs reader scrolls itself, after its document has loaded. */
import { createRouter } from "vue-router";
import { PAGES } from "./meta.js";
import Home from "./pages/Home.vue";
import Features from "./pages/Features.vue";
import Install from "./pages/Install.vue";
import Download from "./pages/Download.vue";
import Use from "./pages/Use.vue";
import Help from "./pages/Help.vue";
import Docs from "./pages/Docs.vue";
import NotFound from "./pages/NotFound.vue";

export const routes = [
  { path: "/", component: Home, meta: PAGES["/"] },
  { path: "/features", component: Features, meta: PAGES["/features"] },
  { path: "/install", component: Install, meta: PAGES["/install"] },
  { path: "/download", component: Download, meta: PAGES["/download"] },
  { path: "/use", component: Use, meta: PAGES["/use"] },
  { path: "/help", component: Help, meta: PAGES["/help"] },
  { path: "/docs", component: Docs, meta: PAGES["/docs"] },
  // the reader sets its own title once it knows the document; it and markdown-it load only when first opened
  { path: "/docs/:slug", component: () => import("./pages/Doc.vue"), meta: { title: "Docs", about: "A Jarvis document, shown on the website.", reader: true } },
  { path: "/:rest(.*)*", component: NotFound, meta: { title: "Not found", about: "This page isn't on the Jarvis website." } },
];

/** The router over the given history (createWebHistory in the browser, createMemoryHistory in the build). */
export function makeRouter(history) {
  return createRouter({
    history,
    routes,
    scrollBehavior(to, from, saved) {
      if (saved) return saved;              // back and forward land where you were
      if (to.meta.reader && to.hash) return false;  // the reader scrolls once its document is there
      if (to.hash) {
        const target = document.getElementById(decodeURIComponent(to.hash.slice(1)));
        if (target) {
          if (target instanceof HTMLDetailsElement) target.open = true;  // "step 7e" opens the folded step
          target.scrollIntoView();          // html's scroll-padding keeps it clear of the top bar
          return false;
        }
      }
      if (to.path === from.path) return false;  // only the #part changed and there is none: stay
      return { top: 0 };
    },
  });
}
