/* The build's last step (D288): every page of the website as its own HTML file, already drawn, plus the files
   search engines and AI tools look for. Run by `npm run build` after Vite's two builds (the app, and
   src/entry-server.js with --ssr into dist-ssr/):
     node prerender.js
   Why: the site is a Vue app, and GitHub Pages has no rewrite rules. Before this, every page but the home page was
   served from 404.html with a "not found" status, which search engines drop, and crawlers that run no JavaScript
   (most AI crawlers) saw an empty page. Now:
     1. dist/<page>/index.html for every page and document: the page's real HTML inside #app, and its own title,
        description, canonical address and link-preview tags. Served with status 200; the app takes over in the
        browser (main.js draws it afresh).
     2. dist/404.html: the plain app, for any other address (it shows "not found").
     3. dist/sitemap.xml: every page's address, for Google (submit it in Search Console).
     4. dist/llms-full.txt: the README, the user manual and the feature list in one text file, for AI tools
        (public/llms.txt, the short index, points to it).
   Documents are read from this repository (one folder up), the same files the reader shows from main. */
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { DOCS, PAGES, SITE_URL } from "./src/meta.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const DIST = join(HERE, "dist");
const REPO = resolve(HERE, "..");
const { render } = await import(join(HERE, "dist-ssr", "entry-server.js"));

const readDoc = (file) => readFileSync(join(REPO, file), "utf-8");
const escape = (text) => text.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
/** A page's public address, as GitHub Pages serves it: a folder, so with a trailing slash ("/install" -> ".../install/"). */
const addressOf = (path) => SITE_URL + (path === "/" ? "" : `${path.slice(1)}/`);

// ---------- 1. the app's own page, kept as it is for 404.html, then one copy per page ----------
const shell = readFileSync(join(DIST, "index.html"), "utf-8");
writeFileSync(join(DIST, "404.html"), shell);

/** The shell with this page's words in its <head> and its drawn HTML inside #app. */
function pageHtml(path, { html, title, about }) {
  const url = addressOf(path);
  const swap = (pattern, value) => (page) => {
    if (!pattern.test(page)) throw new Error(`index.html has lost ${pattern}`);  // a renamed tag must not pass silently
    return page.replace(pattern, value);
  };
  return [
    swap(/<title>[^<]*<\/title>/, `<title>${escape(title)}</title>`),
    swap(/(<meta name="description" content=")[^"]*/, `$1${escape(about)}`),
    swap(/(<meta property="og:title" content=")[^"]*/, `$1${escape(title)}`),
    swap(/(<meta property="og:description" content=")[^"]*/, `$1${escape(about)}`),
    swap(/(<meta property="og:url" content=")[^"]*/, `$1${url}`),
    swap(/(<link rel="canonical" href=")[^"]*/, `$1${url}`),
    swap(/<div id="app"><\/div>/, `<div id="app">${html}</div>`),
  ].reduce((page, step) => step(page), shell);
}

const paths = [...Object.keys(PAGES), ...Object.keys(DOCS).map((slug) => `/docs/${slug}`)];
for (const path of paths) {
  const page = pageHtml(path, await render(path, readDoc));
  const folder = path === "/" ? DIST : join(DIST, path.slice(1));
  mkdirSync(folder, { recursive: true });
  writeFileSync(join(folder, "index.html"), page);
}

// ---------- 2. the sitemap: every page, the home page first and weighted most ----------
const today = new Date().toISOString().slice(0, 10);
const entries = paths.map((path) => {
  const weight = path === "/" ? "1.0" : path.startsWith("/docs/") ? "0.6" : "0.8";
  return `  <url><loc>${addressOf(path)}</loc><lastmod>${today}</lastmod><priority>${weight}</priority></url>`;
});
writeFileSync(join(DIST, "sitemap.xml"),
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${entries.join("\n")}\n</urlset>\n`);

// ---------- 3. the full text for AI tools: the three documents that say what Jarvis is and how to use it ----------
const full = ["readme", "features", "user-manual"].map((slug) =>
  `# ${DOCS[slug].title}\n\nSource: ${addressOf(`/docs/${slug}`)}\n\n${readDoc(DOCS[slug].file)}`);
writeFileSync(join(DIST, "llms-full.txt"), `${full.join("\n\n---\n\n")}\n`);

// ---------- 4. the server build was only a tool: it is not published ----------
rmSync(join(HERE, "dist-ssr"), { recursive: true, force: true });
console.log(`prerendered ${paths.length} pages, sitemap.xml, llms-full.txt and 404.html`);
