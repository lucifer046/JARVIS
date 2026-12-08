<!-- Research (v1.25): the deep-research reports Jarvis wrote ("research the best budget earbuds"). The list on the
     left, the chosen report on the right. Reports are shown with a tiny line renderer (headings, bullets,
     paragraphs, links), never as HTML: a report quotes web pages, and the page must not run anything from them. -->
<script setup>
import { computed, onMounted, ref, watch } from "vue";
import Icon from "../components/Icon.vue";
import { api, jarvis, when } from "../jarvis.js";

const list = ref([]);
const chosen = ref("");
const text = ref("");

async function load() {
  list.value = await api("research_list").catch(() => []);
  if (!chosen.value && list.value.length) open(list.value[0].name);
}
async function open(name) {
  chosen.value = name;
  text.value = await api("research_get", { name }).catch((e) => `# Couldn't open the report\n${e.message || e}`);
}
// "## Sources" -> {kind: "h2", text: "Sources"}; "- [1] Title - https://…" -> a bullet with its link
const blocks = computed(() => text.value.split("\n").filter((l) => l.trim()).map((line) => {
  if (line.startsWith("# ")) return { kind: "h1", text: line.slice(2) };
  if (line.startsWith("## ")) return { kind: "h2", text: line.slice(3) };
  const bullet = line.startsWith("- ");
  const body = bullet ? line.slice(2) : line;
  const url = (body.match(/https?:\/\/[^\s)]+/) || [""])[0];
  return { kind: bullet ? "li" : "p", text: url ? body.replace(url, "").replace(/\s+-\s*$/, "") : body, url };
}));
watch(() => jarvis.turns.length, load); // a research announced as done shows up without a refresh
onMounted(load);
</script>

<template>
  <div class="page">
    <div class="head"><div><h1>Research</h1>
      <p class="muted">Reports {{ $name }} wrote from the web. Say “research …” to start one; it tells you when it's ready.</p></div>
      <button class="btn" @click="load"><Icon name="undo" :size="15" />Refresh</button></div>
    <div class="cols">
      <section class="card panel">
        <h2>Reports</h2>
        <div class="rows">
          <button v-for="r in list" :key="r.name" class="row" :class="{ on: r.name === chosen }" @click="open(r.name)">
            <b class="clip">{{ r.question }}</b>
            <span class="faint small">{{ when(r.at) }} · {{ r.pages ?? "?" }} pages · {{ r.seconds ?? "?" }} s</span>
          </button>
        </div>
        <p v-if="!list.length" class="faint empty">No reports yet. Try: “research the best budget earbuds”.</p>
        <p class="faint small">Reports are kept in ~/.jarvis/data/research. Each one lists the pages it read under Sources.</p>
      </section>
      <section class="card panel report" v-if="text">
        <template v-for="(b, i) in blocks" :key="i">
          <h2 v-if="b.kind === 'h1'" class="title">{{ b.text }}</h2>
          <h3 v-else-if="b.kind === 'h2'">{{ b.text }}</h3>
          <p v-else-if="b.kind === 'li'" class="li">• {{ b.text }}
            <a v-if="b.url" :href="b.url" target="_blank" rel="noopener noreferrer" class="mono small">{{ b.url }}</a></p>
          <p v-else>{{ b.text }} <a v-if="b.url" :href="b.url" target="_blank" rel="noopener noreferrer" class="mono small">{{ b.url }}</a></p>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
/* paired cards are as tall as each other (D257) */
.cols { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 2fr); gap: 18px; align-items: stretch; }
.rows { display: grid; gap: 4px; }
.row { position: relative; display: grid; gap: 2px; text-align: left; padding: 10px 12px; border: 0; background: none;
       color: inherit; font: inherit; cursor: pointer; border-bottom: 1px solid var(--grid); }
/* the open report: lit like the sidebar's open page (D257: it was a rounded inset) */
.row.on { background: color-mix(in srgb, var(--signal) 9%, transparent); }
.row.on::before { content: ""; position: absolute; left: 0; top: 8px; bottom: 8px; width: 2px; background: var(--signal); }
.clip { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.small { font-size: 12px; }
.empty { text-align: center; margin: 20px 0; }
.report { line-height: 1.55; }
.report .title { margin-top: 0; }
.report h3 { margin: 18px 0 6px; font: 600 12.5px var(--ch); letter-spacing: 0.1em; text-transform: uppercase; color: var(--signal); }
.report p { margin: 6px 0; }
.report .li { padding-left: 4px; }
.report a { color: var(--signal); word-break: break-all; }
@media (max-width: 1000px) { .cols { grid-template-columns: 1fr; } }
</style>
