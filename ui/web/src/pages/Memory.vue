<!-- Memory: what Jarvis remembers and has learned. Things you asked it to remember (v1.24: add, edit, delete; past
     events and replaced facts on their own tabs), a readout strip (learned, still learning, times used), the
     learned shortcuts (filtered by state, in pages) and, beside them, the names you corrected and how learning works. -->
<script setup>
import { computed, onMounted, ref, watch } from "vue";
import Icon from "../components/Icon.vue";
import PageSlide from "../components/PageSlide.vue";
import Pager from "../components/Pager.vue";
import Seg from "../components/Seg.vue";
import { confirm } from "../components/Confirm.vue"; // D262: ask before removing
import { actionTitle, api, counted, jarvis, paged, ui, when } from "../jarvis.js";

const emit = defineEmits(["go"]);
const learned = ref([]);
const memories = ref({ active: [], past: [], replaced: [] });
const memTab = ref("active");
const draft = ref("");
const editing = ref(null); // {id, text} while a memory is being edited
const memNote = ref("");
const corrections = ref([]);

async function loadMemories() {
  memories.value = await api("memories").catch(() => ({ active: [], past: [], replaced: [] }));
}
async function addMemory() {
  const text = draft.value.trim();
  if (!text) return;
  try {
    const result = await api("memory_add", { text });
    memNote.value = result.replaced ? `Replaced: “${result.replaced}”` : "Remembered.";
    draft.value = "";
  } catch (e) {
    memNote.value = String(e.message || e);
  }
  loadMemories();
}
async function saveEdit() {
  if (!editing.value) return;
  await api("memory_edit", { id: editing.value.id, text: editing.value.text }).catch((e) => (memNote.value = String(e.message || e)));
  editing.value = null;
  loadMemories();
}
async function forget(m) {
  if (!(await confirm({ title: "Delete this memory?", text: `“${m.text}” is forgotten for good.`, yes: "Delete" }))) return;
  await api("memory_delete", { id: m.id }).catch(() => {});
  loadMemories();
}
function day(seconds) {
  // epoch seconds -> "Fri 27 Nov"
  return new Date(seconds * 1000).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
}
const MEM_TABS = computed(() => [{ value: "active", label: `Remembered ${memories.value.active.length}` },
  { value: "past", label: `Past ${memories.value.past.length}` }, { value: "replaced", label: `Replaced ${memories.value.replaced.length}` }]);
const memoryPages = paged(computed(() => memories.value[memTab.value] || []), 6);

async function load() {
  loadMemories();
  learned.value = await api("learned").catch(() => []);
  corrections.value = await api("corrections", { count: 60 }).catch(() => []);
}
async function remove(entry) {
  if (!(await confirm({ title: "Remove this shortcut?", yes: "Remove",
                        text: `“${entry.sentence}” goes back to Claude; ${jarvis.name} starts learning it again from zero.` }))) return;
  await api("unlearn", { sentence: entry.sentence }).catch(() => {});
  learned.value = learned.value.filter((e) => e.sentence !== entry.sentence);
}
function status(e) {
  // learned (instant now) / blocked (you said it was wrong) / learning (still counting)
  return e.blocked ? "blocked" : e.learned ? "learned" : "learning";
}
function args(e) {
  // {"level": "+10"} -> "level +10" (short, for the list)
  return Object.entries(e.args || {}).map(([k, v]) => `${k} ${v}`).join(", ");
}
const counts = computed(() => ({
  learned: learned.value.filter((e) => e.learned && !e.blocked).length,
  learning: learned.value.filter((e) => !e.learned && !e.blocked).length,
  uses: learned.value.reduce((sum, e) => sum + (e.uses || 0), 0),
}));

// ---------- lists in pages; shortcuts filtered by state ----------
const state = ref("all");
const STATES = computed(() => counted([{ value: "all", label: "All" }, { value: "learning", label: "Learning" },
  { value: "learned", label: "Learned" }, { value: "blocked", label: "Blocked" }], learned.value, status));
const shownLearned = computed(() => state.value === "all" ? learned.value : learned.value.filter((e) => status(e) === state.value));
const learnedPages = paged(shownLearned, 7);
const correctionPages = paged(corrections, 6);
function nameList() {
  // open Settings straight on Hearing, where the name list is
  ui.settingsTab = "hearing";
  emit("go", "settings");
}

watch(() => jarvis.learnedAt, load); // something was learned or marked wrong
watch(() => jarvis.turns.length, load); // a Claude turn may have counted towards a shortcut
onMounted(load);
</script>

<template>
  <div class="page">
    <div class="head"><div><h1>Memory</h1><p class="muted">What {{ $name }} has learned from you. Remove anything you don't want it to keep.</p></div></div>

    <!-- v1.24: what you asked Jarvis to remember -->
    <section class="card panel">
      <div class="between"><h2>Things you asked me to remember</h2><Seg v-model="memTab" :options="MEM_TABS" /></div>
      <form class="add" @submit.prevent="addMemory" v-if="memTab === 'active'">
        <input class="inset" v-model="draft" maxlength="300" placeholder="e.g. my roll number is 21CS042 · exam on Friday · I like the male voice" aria-label="Something to remember" />
        <button class="btn small" type="submit" :disabled="!draft.trim()"><Icon name="plus" :size="14" />Remember</button>
      </form>
      <p v-if="memNote" class="faint small">{{ memNote }}</p>
      <PageSlide :p="memoryPages" :k="memTab"><div class="rows">
        <div v-for="m in memoryPages.shown" :key="m.id" class="row mem">
          <span class="chip" :class="{ warn: m.type === 'event', up: m.type === 'preference' }">{{ m.type }}</span>
          <input v-if="editing && editing.id === m.id" class="inset" v-model="editing.text" @keyup.enter="saveEdit"
            @keyup.escape="editing = null" aria-label="Edit the memory" />
          <b v-else class="clip" :title="m.text">{{ m.text }}</b>
          <span class="faint small mono">{{ m.valid_until ? `until ${day(m.valid_until)}` : when(m.created) }}</span>
          <span class="acts">
            <button v-if="editing && editing.id === m.id" class="btn small" @click="saveEdit"><Icon name="check" :size="14" />Save</button>
            <button v-else-if="memTab === 'active'" class="btn small" @click="editing = { id: m.id, text: m.text }" :aria-label="`Edit ${m.text}`"><Icon name="pencil" :size="14" />Edit</button>
            <button class="btn small" @click="forget(m)" :aria-label="`Delete ${m.text}`"><Icon name="x" :size="14" />Delete</button>
          </span>
        </div>
      </div></PageSlide>
      <p v-if="!(memories[memTab] || []).length" class="faint empty">
        {{ memTab === "active" ? "Nothing yet. Say “remember that …”, or type it above." : "Nothing here." }}</p>
      <Pager :p="memoryPages" />
      <p class="faint small">Only what fits a request goes to Claude with it (at most 5 lines). A newer fact about the same thing replaces the old one; dated events move to Past after their day.</p>
    </section>

    <!-- one slim readout strip (it was three tall cards) -->
    <section class="card strip">
      <div class="read"><span class="icon-chip"><Icon name="bolt" :size="15" /></span>
        <div><span class="big">{{ counts.learned }}</span><span class="label">learned shortcuts · answered instantly</span></div></div>
      <div class="read"><span class="icon-chip"><Icon name="clock" :size="15" /></span>
        <div><span class="big">{{ counts.learning }}</span><span class="label">still learning · seen fewer than 3 times</span></div></div>
      <div class="read"><span class="icon-chip"><Icon name="check" :size="15" /></span>
        <div><span class="big">{{ counts.uses }}</span><span class="label">times used · without asking Claude</span></div></div>
    </section>

    <div class="lists">
      <section class="card panel">
        <div class="between"><h2>Learned shortcuts</h2><Seg v-model="state" :options="STATES" /></div>
        <PageSlide :p="learnedPages" :k="state"><TransitionGroup name="list" tag="div" class="rows">
          <div v-for="e in learnedPages.shown" :key="e.sentence" class="row">
            <div class="what"><b>“{{ e.sentence }}”</b>
              <!-- long technical arguments stay on one line; the whole text is in the tooltip -->
              <span class="faint mono small clip" v-if="e.kind" :title="`${e.kind} ${args(e)}`">→ {{ actionTitle(e.kind) }} {{ args(e) }}</span></div>
            <!-- F162: the bar says what it counts ("2 of 3 times": learned after 3 right answers) -->
            <span class="meter"><span class="progress inset" :title="`seen ${e.hits} of the ${e.needed} times it needs`">
              <span :style="{ width: Math.min(100, (e.hits / e.needed) * 100) + '%' }"></span></span>
              <span class="faint small">{{ Math.min(e.hits, e.needed) }} of {{ e.needed }} times</span></span>
            <span class="chip" :class="{ up: status(e) === 'learned', down: status(e) === 'blocked' }">{{ status(e) }}</span>
            <span class="faint small mono clip" :title="e.last_at ? `last ${when(e.last_at)}` : ''">{{ e.uses ? `used ${e.uses}×` : "not used yet" }}</span>
            <button class="btn small" @click="remove(e)" :aria-label="`Remove ${e.sentence}`"><Icon name="x" :size="14" />Remove</button>
          </div>
        </TransitionGroup></PageSlide>
        <p v-if="!shownLearned.length" class="faint empty">Nothing here yet. Ask {{ $name }} something Claude handles, a few times.</p>
        <Pager :p="learnedPages" />
      </section>

      <!-- the right column: corrections, then how learning works (fills the column instead of empty space) -->
      <div class="side">
        <section class="card panel">
          <div class="between"><h2>Names you corrected</h2>
            <button class="btn small" @click="nameList"><Icon name="settings" :size="14" />Your name list</button></div>
          <PageSlide :p="correctionPages"><div class="rows">
            <div v-for="(c, i) in correctionPages.shown" :key="c.at + '-' + i" class="row fix">
              <span class="faint mono small">{{ when(c.at) }}</span>
              <span><span class="faint">{{ c.heard || "…" }}</span> → <b>{{ c.meant }}</b></span>
              <span class="faint small">{{ c.origin }}</span>
            </div>
          </div></PageSlide>
          <div v-if="!corrections.length" class="hint inset">
            <p>No corrections yet. When {{ $name }} mishears a name, say <b>“no, I said …”</b>, or press <b>Heard wrong? Fix</b>
              under the message in Chat.</p>
            <button class="btn small" @click="emit('go', 'chat')"><Icon name="chat" :size="14" />Open Chat</button>
          </div>
          <Pager :p="correctionPages" />
        </section>
        <section class="card how">
          <h2>How learning works</h2>
          <ol class="steps">
            <li><i class="led"></i>Claude answers a sentence with one simple action.</li>
            <li><i class="led"></i>The same sentence and action, <b>three times</b>: it becomes a shortcut.</li>
            <li><i class="led"></i>From then on {{ $name }} does it instantly. It still passes the safety gate.</li>
            <li><i class="led"></i>Say <b>“that was wrong”</b> right after one to block it, or Remove it here.</li>
          </ol>
          <p class="faint small">Corrected names are sent to the speech engine first, so it hears them right next time.</p>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.strip { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; padding: 14px 18px; }
.read { display: flex; align-items: center; gap: 12px; min-width: 0; }
.read > div { display: grid; }
.read .big { font-size: 26px; line-height: 1.1; }
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 10px; }
.between h2 { margin: 0; }
.small { font-size: 12px; }
/* the shortcuts list beside a column of two cards; both sides end level */
.lists { display: grid; grid-template-columns: minmax(0, 1.7fr) minmax(0, 1fr); gap: 18px; align-items: stretch; }
.side { display: flex; flex-direction: column; gap: 18px; min-width: 0; }
.side .how { flex: 1; }
.rows { display: grid; }
/* fixed columns: every row's bar, tag and date start in the same place (D257) */
.row { display: grid; grid-template-columns: minmax(0, 1fr) 110px 92px 150px auto; gap: 14px; align-items: center; padding: 10px 0;
       border-bottom: 1px solid var(--line); font-size: 14px; }
.row.fix { grid-template-columns: 84px 1fr auto; }
.row.mem { grid-template-columns: 96px minmax(0, 1fr) auto auto; }
.acts { display: flex; gap: 6px; }
.add { display: flex; gap: 10px; margin-bottom: 8px; }
.add input, .row.mem input { flex: 1; min-width: 0; border: 0; padding: 8px 12px; font: inherit; color: inherit; }
.what { display: grid; gap: 2px; min-width: 0; }
.clip { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.progress { display: block; width: 100%; height: 4px; overflow: hidden; padding: 0; background: var(--grid); border: 0; }
.progress span { display: block; height: 100%; background: var(--signal); transition: width var(--mid) var(--ease); }
.meter { display: grid; gap: 6px; width: 100%; }
.row > .chip { justify-self: start; }
.empty { text-align: center; margin: 28px 0; }
.hint { padding: 14px 16px; display: grid; gap: 10px; justify-items: start; font-size: 14px; }
.hint p { margin: 0; }
.steps { list-style: none; padding: 0; margin: 4px 0 12px; display: grid; gap: 10px; font-size: 14px; }
/* the LED sits in the margin, so bold words inside a step flow with the text (flex split them into columns) */
.steps li { position: relative; padding-left: 18px; }
.steps .led { position: absolute; left: 0; top: 0.5em; }
@media (max-width: 1100px) { .lists { grid-template-columns: 1fr; } }
@media (max-width: 900px) { .strip { grid-template-columns: 1fr; } }
@media (max-width: 760px) { .row { grid-template-columns: 1fr auto; } .row .meter, .row > .faint.small { display: none; } }
</style>
