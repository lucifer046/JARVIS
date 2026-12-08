/* The build's way to draw one page without a browser (D288), used by prerender.js after the normal build:
     const { html, title, about } = await render("/install", readDoc)
   It renders the same App.vue and pages with Vue's server renderer over an in-memory history, so the HTML a
   crawler reads is the HTML a visitor sees. readDoc(file) gives a document's text from the repository, for the
   docs reader's pages (pages/Doc.vue asks for it while drawing). Built with `vite build --ssr`. */
import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { createMemoryHistory } from "vue-router";
import App from "./App.vue";
import { DOCS, PAGES } from "./meta.js";
import { makeRouter } from "./router.js";

export async function render(url, readDoc) {
  const router = makeRouter(createMemoryHistory(import.meta.env.BASE_URL));
  const app = createSSRApp(App).use(router);
  app.provide("readDoc", readDoc);
  await router.push(url);
  await router.isReady();
  const html = await renderToString(app);
  // the words for the page's <head>: a document's own, or the page's
  const slug = url.startsWith("/docs/") ? url.slice("/docs/".length) : "";
  const page = slug ? { title: `${DOCS[slug].title} · Jarvis docs`, about: DOCS[slug].about } : PAGES[url];
  return { html, title: url === "/" ? page.title : slug ? page.title : `${page.title} · Jarvis`, about: page.about };
}
