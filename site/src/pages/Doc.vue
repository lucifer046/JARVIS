<!-- The docs reader (/docs/<name>, D284): one of the project's own documents, read from GitHub's main branch and
     drawn here (src/docs.js says how). Three columns: every document on the left, the document in the middle, "On
     this page" on the right, lighting the section being read. A link to another document stays on the site (the
     router takes the click); an address with #section lands on it once the text has arrived.
     The drawn document is set with innerHTML into an element Vue leaves empty: it is the repository's own Markdown,
     cleaned of scripts (docs.js clean), never anything a visitor or a daemon sends. -->
<script setup>
import { computed, inject, nextTick, onBeforeUnmount, onServerPrefetch, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { BLOB, DOCS, RAW, clean, documentHtml, dress, fixLinks, makeRenderer } from "../docs.js";
import "../styles/docs.css";

const route = useRoute();
// the build (entry-server.js, D288): the document's text from the repository, drawn into the page's HTML
const readDoc = inject("readDoc", null);
const built = ref("");
const router = useRouter();
const body = ref(null);
const state = ref("loading");   // loading | ready | failed | missing | built (drawn by the build)
const toc = ref([]);            // [{ id, text }] of the document's ## sections
const reading = ref("");        // the id of the section being read
let watcher = null;

const slug = computed(() => route.params.slug);
const doc = computed(() => DOCS[slug.value]);
// the documents in their groups, for the list on the left
const groups = computed(() => {
  const out = [];
  for (const [key, d] of Object.entries(DOCS)) {
    if (out.at(-1)?.name !== d.group) out.push({ name: d.group, docs: [] });
    out.at(-1).docs.push({ key, title: d.title });
  }
  return out;
});

/** Fetch the document, draw it, list its sections, and land on the #section in the address. */
async function load() {
  if (import.meta.env.SSR) return;  // the build draws the document in onServerPrefetch instead
  watcher?.disconnect();
  toc.value = [];
  if (!doc.value) { state.value = "missing"; document.title = "No such document · Jarvis"; return; }
  document.title = `${doc.value.title} · Jarvis docs`;
  state.value = "loading";
  // 1. the text, from main
  let text;
  try {
    const answer = await fetch(RAW + doc.value.file);
    if (!answer.ok) throw new Error(answer.status);
    text = await answer.text();
  } catch {
    state.value = "failed";
    return;
  }
  // 2. draw it: a license is plain text; the rest is Markdown without its own title (the header has it)
  state.value = "ready";
  await nextTick();
  const el = body.value;
  if (!doc.value.file.endsWith(".md")) {
    el.innerHTML = "";
    const pre = document.createElement("pre");
    pre.className = "plain";
    pre.textContent = text;
    el.append(pre);
  } else {
    // the README opens with a centred title and badges for GitHub's page; the site has its own header
    if (slug.value === "readme") text = text.replace(/^<div align="center">[\s\S]*?<\/div>\s*/, "");
    el.innerHTML = makeRenderer().render(text);
    // its own title and any rule under it (the README's header block ends with one)
    while (["H1", "HR"].includes(el.firstElementChild?.tagName)) el.firstElementChild.remove();
    clean(el);
    fixLinks(el, doc.value.file);
    dress(el);
  }
  // 3. "On this page": a line per ## section, the one in the top third of the screen lit
  const heads = [...el.querySelectorAll("h2[id]")];
  toc.value = heads.map((h) => ({ id: h.id, text: h.textContent }));
  watcher = new IntersectionObserver((entries) => {
    for (const entry of entries) if (entry.isIntersecting) reading.value = entry.target.id;
  }, { rootMargin: "0px 0px -66% 0px" });
  heads.forEach((h) => watcher.observe(h));
  // 4. land on the #section, at once and after the fonts, so later layout can't leave it short of the heading
  const target = route.hash && document.getElementById(decodeURIComponent(route.hash.slice(1)));
  if (target) document.fonts.ready.then(() => target.scrollIntoView({ behavior: "instant" }));
  else window.scrollTo({ top: 0, behavior: "instant" });
}

/** A click on a link to another document shown here: the router opens it, no page load. */
function follow(e) {
  const a = e.target.closest("a[href]");
  if (!a || e.ctrlKey || e.metaKey || e.shiftKey || a.origin !== location.origin) return;
  const path = a.pathname.slice(import.meta.env.BASE_URL.length - 1);  // "/JARVIS/docs/x" -> "/docs/x"
  if (!path.startsWith("/docs/") || (path === route.path && a.hash)) return;  // same page #section: the browser does it
  e.preventDefault();
  router.push(path + a.hash);
}

watch(slug, load, { immediate: true });
// the build: the document drawn from its file, so a crawler reads it without running anything; in the browser the
// page starts afresh and load() draws it from GitHub (`built` stays empty there)
onServerPrefetch(async () => {
  if (!doc.value || !readDoc) return;
  built.value = documentHtml(await readDoc(doc.value.file), slug.value);
  state.value = "built";
});
onBeforeUnmount(() => watcher?.disconnect());
</script>

<template>
  <aside class="doc-side" aria-label="Documents">
    <h4>Documents</h4>
    <nav>
      <template v-for="group in groups" :key="group.name">
        <p class="doc-group">{{ group.name }}</p>
        <RouterLink v-for="d in group.docs" :key="d.key" :to="`/docs/${d.key}`"
                    :aria-current="d.key === slug ? 'page' : undefined">{{ d.title }}</RouterLink>
      </template>
    </nav>
  </aside>

  <article class="doc">
    <p class="eyebrow">{{ doc ? doc.group : "Docs" }}</p>
    <h1>{{ doc ? doc.title : "No such document" }}</h1>
    <p class="doc-meta">
      <a v-if="doc" :href="BLOB + doc.file">{{ doc.file }} on GitHub</a>
      <RouterLink v-else to="/docs">See every document</RouterLink>
    </p>
    <p v-if="state === 'loading'" class="fine status">Loading the document from GitHub.</p>
    <p v-else-if="state === 'failed'" class="status">The document couldn't be loaded (offline, or GitHub didn't
      answer). Read it <a :href="BLOB + doc.file">on GitHub</a> instead.</p>
    <p v-else-if="state === 'missing'" class="status">That document isn't here.</p>
    <!-- the build's copy of the document (D288), from the repository's own file -->
    <div v-if="built" class="prose" v-html="built"></div>
    <!-- the drawn document; Vue never puts anything of its own in here -->
    <div v-show="state === 'ready'" ref="body" class="prose" @click="follow"></div>
  </article>

  <nav v-if="toc.length > 1" class="doc-toc" aria-label="On this page">
    <h4>On this page</h4>
    <ol>
      <li v-for="h in toc" :key="h.id">
        <a :href="`#${h.id}`" :aria-current="h.id === reading ? 'true' : undefined">{{ h.text }}</a>
      </li>
    </ol>
  </nav>
</template>
