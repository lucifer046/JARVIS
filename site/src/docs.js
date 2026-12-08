/* The docs reader's documents and drawing (D284), used by pages/Doc.vue.
     /docs/user-manual#13-the-phone-app   -> docs/USER-MANUAL.md, scrolled to "13. The phone app"
   The text is fetched from the repository's main branch on GitHub (raw.githubusercontent.com allows it), so the
   site always shows what GitHub shows, with no copy to keep in step; a document changed on a branch shows once it
   reaches main. markdown-it (the library the web UI uses) turns it into HTML. Then:
     - every heading gets GitHub's id for it, so links like #step-7e and #18-troubleshooting land in the same place;
     - a link to another document shown here stays on the site; a link to any other file goes to it on GitHub;
     - a code block gets the site's Copy button; a wide table scrolls on its own.
   The documents are the project's own files on main (the same people who change them change this site), so their
   few HTML tags (<details>, <div align>) are allowed; scripts, frames and on... handlers are removed anyway.
   The build draws each document too (documentHtml, D288), from the repository's own file, into the page's HTML,
   so search engines and AI crawlers read it without running anything; the browser then draws it afresh. */
import MarkdownIt from "markdown-it";
import { DOCS } from "./meta.js";
import { REPO } from "./release.js";

// ---------- the documents (their list is in meta.js, shared with the build) ----------
export { DOCS };
export const RAW = `https://raw.githubusercontent.com/${REPO}/main/`;
export const BLOB = `https://github.com/${REPO}/blob/main/`;

// ---------- headings ----------
/** GitHub's id for a heading: lower case, punctuation dropped, spaces to dashes ("18. Troubleshooting" -> "18-troubleshooting"). */
function slugify(text) {
  return text.trim().toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, "").replace(/\s/g, "-");
}

/** markdown-it with GitHub's heading ids; a second heading with the same words gets -1, -2 ... as on GitHub. */
export function makeRenderer() {
  const md = new MarkdownIt({ html: true, linkify: true });
  md.core.ruler.push("heading_ids", (state) => {
    const used = new Map();
    for (const [i, token] of state.tokens.entries()) {
      if (token.type !== "heading_open") continue;
      // the heading's words as shown (no ** or backticks), from its inline token's children
      const words = (state.tokens[i + 1].children || []).filter((t) => t.type === "text" || t.type === "code_inline")
        .map((t) => t.content).join("");
      const base = slugify(words), n = used.get(base) || 0;
      used.set(base, n + 1);
      token.attrSet("id", n ? `${base}-${n}` : base);
    }
  });
  return md;
}

// ---------- after rendering ----------
/** Take out anything that could run code; the documents never need it. */
export function clean(root) {
  root.querySelectorAll("script, iframe, object, embed, style, form").forEach((el) => el.remove());
  for (const el of root.querySelectorAll("*")) {
    for (const attr of [...el.attributes]) {
      if (attr.name.startsWith("on") || /^\s*javascript:/i.test(attr.value)) el.removeAttribute(attr.name);
    }
  }
}

/** A link written in a document (relative to the document's own folder) as the site should have it: another
 *  document shown here keeps the site's address, any other repository file opens on GitHub; a web address, a mail
 *  address or a place on the same page is left as it is. Used in the browser (fixLinks) and by the build. */
export function linkFor(href, file) {
  if (/^[a-z]+:/i.test(href) || href.startsWith("#")) return href;
  const byFile = new Map(Object.entries(DOCS).map(([slug, doc]) => [doc.file, slug]));
  const url = new URL(href, new URL(file, "https://repo.invalid/"));  // a made-up origin, only to resolve "../x.md"
  const path = decodeURIComponent(url.pathname.slice(1));
  const slug = byFile.get(path);
  return slug ? `${import.meta.env.BASE_URL}docs/${slug}${url.hash}` : `${BLOB}${path}${url.hash}`;
}

/** Links and pictures written relative to the document's own folder -> the site's reader, or the file on GitHub. */
export function fixLinks(root, file) {
  for (const a of root.querySelectorAll("a[href]")) a.href = linkFor(a.getAttribute("href"), file);
  const base = new URL(file, "https://repo.invalid/");
  for (const img of root.querySelectorAll("img[src]")) {
    const src = img.getAttribute("src");
    if (!/^[a-z]+:/i.test(src)) img.src = RAW + new URL(src, base).pathname.slice(1);
    img.loading = "lazy";
  }
}

/** A document as HTML without a browser (the build's prerender): the same Markdown, the README's centred header and
 *  the leading title dropped, links as linkFor gives them, scripts and on... handlers out. A licence is plain text. */
export function documentHtml(text, slug) {
  const doc = DOCS[slug];
  if (!doc.file.endsWith(".md")) {
    return `<pre class="plain">${text.replace(/&/g, "&amp;").replace(/</g, "&lt;")}</pre>`;
  }
  if (slug === "readme") text = text.replace(/^<div align="center">[\s\S]*?<\/div>\s*/, "");
  let html = makeRenderer().render(text);
  html = html.replace(/^\s*(<h1[^>]*>[\s\S]*?<\/h1>|<hr>)\s*/, "").replace(/^\s*<hr>\s*/, "");
  html = html.replace(/<script[\s\S]*?<\/script>/gi, "").replace(/\son\w+="[^"]*"/gi, "");
  return html.replace(/href="([^"]+)"/g, (_, href) => `href="${linkFor(href.replace(/&amp;/g, "&"), doc.file)}"`);
}

/** A code block becomes a command box with a Copy button (motion.js copies its <code>); a table scrolls sideways. */
export function dress(root) {
  for (const pre of root.querySelectorAll("pre")) {
    if (!pre.querySelector("code")) pre.innerHTML = `<code>${pre.innerHTML}</code>`;
    const box = document.createElement("div");
    box.className = "cmd";
    pre.replaceWith(box);
    box.append(pre);
    box.insertAdjacentHTML("beforeend", '<button class="copy" type="button">Copy</button>');
  }
  for (const table of root.querySelectorAll("table")) {
    const wrap = document.createElement("div");
    wrap.className = "table-wrap";
    table.replaceWith(wrap);
    wrap.append(table);
  }
}
