<!-- History: every saved turn (not only the last 200), searchable. Each turn shows what you said, the
     reply, who answered and what was done; "Ask again" replays it for real, "Wrong" tells Jarvis the
     answer was wrong (it is noted, never learned, and Claude is told). Export saves the found turns as JSON. -->
<script setup>
import { onMounted, onUnmounted, ref, watch } from "vue";
import Icon from "../components/Icon.vue";
import PageSlide from "../components/PageSlide.vue";
import Pager from "../components/Pager.vue";
import { TIER_COLOURS, api, download, jarvis, paged, when } from "../jarvis.js";

const PAGE = 50;
const query = ref("");
const turns = ref([]);
const more = ref(false); // true when an older page may exist
const note = ref("");
let timer = 0;
const turnPages = paged(turns, 10); // 10 turns a page; "Load older" fetches 50 more from Jarvis

async function load(older = false) {
  // First page (or the next older page) of turns matching the search.
  const before = older && turns.value.length ? turns.value[turns.value.length - 1].id : undefined;
  const found = await api("turns", { query: query.value, before, count: PAGE }).catch(() => []);
  turns.value = older ? [...turns.value, ...found] : found;
  more.value = found.length === PAGE;
}
function flash(text) { note.value = text; setTimeout(() => (note.value = ""), 4000); }
async function again(turn) { await api("ask", { text: turn.text }).catch(() => {}); flash(`Asked again: “${turn.text}”`); }
async function wrong(turn) {
  flash(await api("wrong", { id: turn.id }).catch((e) => e.message));
  turn.wrong = true;
}
function exportJson() {
  download(`jarvis-history-${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(turns.value, null, 2));
}

// search as you type (a short pause first, so each key press isn't a request)
watch(query, () => { clearTimeout(timer); timer = setTimeout(() => { turnPages.page = 1; load(); }, 250); });
// a new turn finished: show it at the top (only when not searching, so a search isn't disturbed)
watch(() => jarvis.turns.length, () => { if (!query.value) load(); });
onMounted(() => load());
onUnmounted(() => clearTimeout(timer));
</script>

<template>
  <div class="page">
    <div class="head">
      <div><h1>History</h1><p class="muted">Everything you asked, what {{ $name }} answered, and what it did.</p></div>
      <div class="tools">
        <input class="field search" v-model="query" :placeholder="$n(`Search what you said or Jarvis replied…`)" aria-label="Search turns" />
        <button class="btn dark" @click="exportJson" :disabled="!turns.length"><Icon name="download" :size="16" />Export</button>
      </div>
    </div>
    <Transition name="pop"><p v-if="note" class="card note">{{ note }}</p></Transition>

    <section class="card panel">
      <PageSlide :p="turnPages"><TransitionGroup name="list" tag="div" class="turns">
        <div v-for="t in turnPages.shown" :key="t.id" class="turn" :class="{ wrong: t.wrong }">
          <span class="faint mono small">{{ when(t.at) }}</span>
          <div class="body">
            <div><b>{{ t.text }}</b> <span class="faint small">· {{ t.origin }}</span></div>
            <div class="muted">{{ t.reply || t.status }}</div>
            <div v-if="t.actions?.length" class="acts">
              <span v-for="(a, i) in t.actions" :key="i" class="act small" :class="a.status">{{ a.said }} · {{ a.status }}</span>
            </div>
          </div>
          <span class="chip tint" :style="{ color: TIER_COLOURS[t.tier] || 'var(--ink-2)' }">{{ t.tier || "—" }}</span>
          <div class="buttons">
            <span v-if="t.wrong" class="chip down">wrong</span>
            <button v-else class="btn small" @click="wrong(t)" title="This answer was wrong"><Icon name="x" :size="14" />Wrong</button>
            <button class="btn small" @click="again(t)" :disabled="!t.text" :title="$n(`Ask Jarvis this again`)"><Icon name="play" :size="14" />Ask again</button>
          </div>
        </div>
      </TransitionGroup></PageSlide>
      <p v-if="!turns.length" class="faint empty">{{ query ? "Nothing matches that." : "No turns yet." }}</p>
      <Pager :p="turnPages" />
      <!-- on the last page: fetch the next 50 older turns from Jarvis -->
      <div v-if="more && turnPages.page === turnPages.pages" class="center"><button class="btn small" @click="load(true)">Load older turns</button></div>
    </section>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.tools { display: flex; gap: 10px; align-items: center; }
.search { width: 340px; max-width: 100%; }
@media (max-width: 760px) { .tools { flex-wrap: wrap; } }
.note { padding: 12px 16px; margin: 0; }
.turns { display: grid; }
.turn { display: grid; grid-template-columns: 96px 1fr auto auto; gap: 14px; align-items: start; padding: 12px 0;
        border-bottom: 1px solid var(--line); font-size: 14px; }
.turn.wrong .body b { text-decoration: line-through; text-decoration-color: var(--red); }
.body { display: grid; gap: 3px; min-width: 0; overflow-wrap: anywhere; }
.acts { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; }
.act { padding: 2px 8px; border-radius: 8px; background: var(--cream-3); color: var(--ink-2); }
.act.done { color: var(--green); } .act.denied, .act.failed { color: var(--red); } .act.asked { color: var(--amber-ink); }
.buttons { display: flex; gap: 8px; align-items: center; }
.small { font-size: 12px; }
.empty { text-align: center; margin: 40px 0; }
.center { display: flex; justify-content: center; margin-top: 14px; }
@media (max-width: 760px) {
  .turn { grid-template-columns: 1fr; gap: 6px; }
  .turn .chip { justify-self: start; }
}
</style>
