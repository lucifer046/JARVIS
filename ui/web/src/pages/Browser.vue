<!-- Screen & browser (v1.23): your Chrome profiles and which are connected, the tabs Jarvis is driving with an
     annotated screenshot on request, screen sharing (the picker helper, what is shared, the last attempt step by
     step), saved recipes and the last benchmark run.
     D245: the **Browser setup** button opens the setup checklist (components/BrowserSetup.vue, also Settings →
     Browser), open by itself while something is missing. -->
<script setup>
import { computed, onMounted, ref } from "vue";
import BrowserSetup from "../components/BrowserSetup.vue";
import Icon from "../components/Icon.vue";
import { api } from "../jarvis.js";

const emit = defineEmits(["go"]);
const info = ref(null);
const shot = ref(null);
const looking = ref(false);
const lookError = ref("");

async function load() {
  info.value = await api("browser").catch((e) => ({ problem: String(e.message || e), profiles: [], tabs: [] }));
}
async function lookNow() {
  // a fresh annotated screenshot of the tab Jarvis is driving (it stays on this computer)
  looking.value = true;
  lookError.value = "";
  try {
    shot.value = await api("browser_look");
  } catch (e) {
    lookError.value = String(e.message || e);
  } finally {
    looking.value = false;
  }
}
const counts = computed(() => {
  const i = info.value || {};
  const bench = i.bench || [];
  return {
    connected: (i.profiles || []).filter((p) => p.connected).length,
    tabs: (i.tabs || []).length,
    recipes: (i.recipes || []).length,
    bench: bench.length ? `${bench.filter((r) => r.ok).length}/${bench.length}` : "–",
  };
});
const pickerText = { installed: "set: Jarvis picks the screen itself", "not-installed": "not set: you pick by hand",
  "no-portal": "no Hyprland portal" };

// ---------- browser setup (D245): the checklist is BrowserSetup.vue; open by itself while something is missing ----------
const showSetup = ref(false);
const setupReady = ref(true);
function onReady(ready) {
  if (!ready && setupReady.value) showSetup.value = true;
  setupReady.value = ready;
}
onMounted(load);
</script>

<template>
  <div class="page">
    <div class="head">
      <div><h1>Screen &amp; browser</h1>
        <p class="muted">Your Chrome profiles, the pages Jarvis is working in, screen sharing and saved recipes.</p></div>
      <div class="actions">
        <button class="btn" :class="{ on: showSetup }" @click="showSetup = !showSetup">
          <Icon name="settings" :size="15" />Browser setup<i v-if="!setupReady" class="dot"></i></button>
        <button class="btn" @click="load"><Icon name="undo" :size="15" />Refresh</button></div>
    </div>

    <!-- D245: the setup checklist (kept mounted while hidden, so it can open itself when something is missing) -->
    <BrowserSetup v-show="showSetup" @ready="onReady" @go="(id) => emit('go', id)" />

    <section class="card strip">
      <div class="read"><span class="icon-chip"><Icon name="globe" :size="15" /></span>
        <div><span class="big">{{ counts.connected }}</span><span class="label">profiles connected</span></div></div>
      <div class="read"><span class="icon-chip"><Icon name="text" :size="15" /></span>
        <div><span class="big">{{ counts.tabs }}</span><span class="label">tabs Jarvis opened</span></div></div>
      <div class="read"><span class="icon-chip"><Icon name="bolt" :size="15" /></span>
        <div><span class="big">{{ counts.recipes }}</span><span class="label">recipes · replayed without a model</span></div></div>
      <div class="read"><span class="icon-chip"><Icon name="check" :size="15" /></span>
        <div><span class="big">{{ counts.bench }}</span><span class="label">last benchmark run</span></div></div>
    </section>

    <p v-if="info && info.problem" class="card warnline">Browser control unavailable: {{ info.problem }}</p>

    <div class="grid">
      <section class="card panel">
        <h2>Profiles</h2>
        <div class="rows" v-if="info">
          <div v-for="p in info.profiles" :key="p.browser + p.folder" class="row">
            <i class="led" :class="{ off: !p.connected }"></i>
            <b>{{ p.name }}</b>
            <span class="faint small">{{ p.browser }} · {{ p.folder }}</span>
            <span class="chips">
              <span v-if="p.name === info.default" class="chip up">default</span>
              <span v-if="!p.obu" class="chip warn">no Open Browser Use</span>
              <span v-else-if="p.connected" class="chip">connected</span>
            </span>
          </div>
        </div>
        <p class="faint small">A profile connects when one of its Chrome windows is open. Say "in work profile" to use another.</p>
      </section>

      <section class="card panel">
        <div class="between"><h2>Pages Jarvis is driving</h2>
          <button class="btn small" @click="lookNow" :disabled="looking || !counts.tabs">
            <Icon name="play" :size="14" />{{ looking ? "Looking…" : "Look at it" }}</button></div>
        <div class="rows" v-if="info && info.tabs.length">
          <div v-for="(t, i) in info.tabs" :key="i" class="row tab">
            <b class="clip">{{ t.title || "(no title)" }}</b><span class="faint mono small clip">{{ t.url }}</span></div>
        </div>
        <p v-else class="faint empty">No Jarvis tabs open. Ask "open github.com" or "google something".</p>
        <p v-if="lookError" class="faint small">{{ lookError }}</p>
        <figure v-if="shot" class="shot inset">
          <img :src="shot.image" :alt="`Screenshot of ${shot.title}`" />
          <figcaption class="faint small">{{ shot.title }} · {{ shot.legend.length }} numbered boxes</figcaption>
          <ol class="legend mono small"><li v-for="line in shot.legend.slice(0, 40)" :key="line">{{ line }}</li></ol>
        </figure>
      </section>

      <section class="card panel">
        <h2>Screen sharing</h2>
        <p class="small" v-if="info">Picker helper: <b>{{ pickerText[info.picker] || info.picker }}</b>
          <span v-if="info.picker !== 'installed'" class="faint"> (run <span class="mono">python run.py share setup</span>)</span></p>
        <p class="small" v-if="info && info.sharing">Sharing now: <b>{{ info.sharing.what }}</b></p>
        <template v-if="info && info.trace">
          <p class="faint small">Last attempt {{ info.trace.at }}</p>
          <ol class="trace mono small">
            <li v-for="(s, i) in info.trace.steps" :key="i"><span class="faint">{{ s.t.toFixed(2) }} s</span>
              <b>{{ s.state }}</b> {{ s.note }}</li>
          </ol>
        </template>
        <p v-else class="faint empty">No share attempt yet. In a call, say "share my screen".</p>
      </section>

      <section class="card panel">
        <h2>Recipes</h2>
        <div class="rows" v-if="info && info.recipes.length">
          <div v-for="r in info.recipes" :key="r.name" class="row tab"><b>{{ r.name }}</b>
            <span class="faint small">{{ r.steps }} steps · starts at <span class="mono">{{ r.start }}</span></span></div>
        </div>
        <p v-else class="faint empty">No recipes yet. After a browser task, say "remember this as …".</p>
        <h2 class="gap">Last benchmark</h2>
        <div class="rows" v-if="info && info.bench.length">
          <div v-for="b in info.bench" :key="b.task" class="row bench">
            <span class="chip" :class="b.ok ? 'up' : 'down'">{{ b.ok ? "pass" : "fail" }}</span>
            <span>{{ b.task }}</span><span class="faint small mono">{{ b.seconds }} s</span></div>
        </div>
        <p v-else class="faint small">Run <span class="mono">python usertests/browser_bench.py</span> to score your usual tasks.</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.strip { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; padding: 14px 18px; }
.read { display: flex; align-items: center; gap: 12px; min-width: 0; }
.read > div { display: grid; }
.read .big { font-size: 26px; line-height: 1.1; }
.warnline { padding: 12px 16px; color: var(--amber-ink); }
.grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; align-items: start; }
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 10px; }
.between h2 { margin: 0; }
.gap { margin-top: 18px; }
.small { font-size: 12px; }
.rows { display: grid; }
.row { display: grid; grid-template-columns: auto auto 1fr auto; gap: 10px; align-items: center; padding: 8px 0;
       border-bottom: 1px solid var(--line); font-size: 14px; }
.row.tab { grid-template-columns: 1fr; gap: 2px; }
.row.bench { grid-template-columns: auto 1fr auto; }
.led.off { background: var(--led-off); box-shadow: none; }
.chips { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
.clip { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.empty { text-align: center; margin: 20px 0; }
.shot { margin: 12px 0 0; padding: 10px; display: grid; gap: 8px; }
.shot img { width: 100%; height: auto; border-radius: 10px; display: block; }
.legend, .trace { margin: 0; padding-left: 18px; display: grid; gap: 3px; max-height: 260px; overflow: auto; }
.trace { list-style: none; padding-left: 0; }
.trace li { display: grid; grid-template-columns: 64px 84px 1fr; gap: 8px; }
/* D245: the Browser setup button (a coral dot while setup isn't finished) */
.actions { display: flex; gap: 8px; }
.btn .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--coral); margin-left: 2px; }
@media (max-width: 1100px) { .grid { grid-template-columns: 1fr; } }
@media (max-width: 900px) { .strip { grid-template-columns: repeat(2, 1fr); } }
</style>
