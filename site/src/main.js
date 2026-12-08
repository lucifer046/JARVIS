/* Jarvis's public website (D281, D284): a Vue app, each page a route (router.js), the top bar and footer in
   App.vue. This file starts it in the browser, with the page-wide jobs that run once per visit (motion.js,
   release.js). Each page arrives already drawn by the build (prerender.js, D288) for search engines and AI
   crawlers; the app then draws it afresh in #app and takes over. */
import { createApp } from "vue";
import { createWebHistory } from "vue-router";
import App from "./App.vue";
import { DEFAULT_TITLE, SITE_URL } from "./meta.js";
import { makeRouter } from "./router.js";
import { fitZoom, setupCopy, setupPress } from "./motion.js";
import { fillRelease } from "./release.js";
import "./styles/site.css";

const router = makeRouter(createWebHistory(import.meta.env.BASE_URL));

// the tab's title, the description and the canonical address follow the page as you move around in the app
// (the reader sets its own title once it knows the document)
router.afterEach((to) => {
  if (!to.meta.reader) document.title = to.path === "/" ? DEFAULT_TITLE : `${to.meta.title} · Jarvis`;
  document.querySelector('meta[name="description"]')?.setAttribute("content", to.meta.about);
  const path = to.path === "/" ? "" : `${to.path.replace(/^\/|\/$/g, "")}/`;
  document.querySelector('link[rel="canonical"]')?.setAttribute("href", SITE_URL + path);
});

fitZoom();
setupCopy();
setupPress();
fillRelease();
createApp(App).use(router).mount("#app");
