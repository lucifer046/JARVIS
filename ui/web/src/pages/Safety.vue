<!-- Safety: the level switch, today's numbers with the questions waiting for you, what Jarvis can do (tiles,
     filtered by risk, in pages) and the audit log (one line per action, filtered, in pages).
     Cards side by side always end level: long lists page instead of growing (D118). -->
<script setup>
// D186: also shown as a tab inside Settings, then without its own big title
defineProps({ inside: Boolean });
import { computed, onMounted, ref } from "vue";
import Icon from "../components/Icon.vue";
import PageSlide from "../components/PageSlide.vue";
import Pager from "../components/Pager.vue";
import Seg from "../components/Seg.vue";
import { actionTitle, api, counted, jarvis, mergeAudit, paged, refreshAudit, when } from "../jarvis.js";

const LEVELS = [{ value: "ask", label: "Ask" }, { value: "task", label: "Task" }, { value: "free", label: "Free" }];
const EXPLAIN = {
  ask: "Every change asks you first. Looking things up, switching windows and volume never ask.",
  task: "Ordinary changes just happen; closing an app, sleep, Wi-Fi off, sending, deleting, shutting down and unknown commands ask.",
  free: "Almost nothing asks. Closing apps, sleep, shutting down, unknown commands and WhatsApp messages are said first and happen after 3 seconds: say stop to cancel. Clicking Pay, Buy or Send on a page still asks. Back to Task when Jarvis restarts.",
};
const level = computed({
  get: () => jarvis.safetyLevel,
  set: (value) => api("level", { level: value }).catch(() => {}), // "free" asks first; the store updates on the event
});
const note = ref("");
async function undo() { note.value = await api("undo").catch((e) => e.message); setTimeout(() => (note.value = ""), 4000); }

// ---------- what Jarvis can do: tiles, a risk filter, 8 per page ----------
const actions = ref([]);
onMounted(async () => { actions.value = await api("actions").catch(() => []); refreshAudit(); });
const RISK = { read: "up", change: "", floor: "warn", deny: "down" };
const risk = ref("all");
const RISKS = computed(() => counted([{ value: "all", label: "All" }, { value: "read", label: "Read" },
  { value: "change", label: "Change" }, { value: "floor", label: "Floor" }, { value: "deny", label: "Deny" }],
  actions.value, (a) => a.risk));
const shownActions = computed(() => risk.value === "all" ? actions.value : actions.value.filter((a) => a.risk === risk.value));
const actionPages = paged(shownActions, 8);

// ---------- audit log: one line per action, newest first, a filter, 9 per page ----------
function group(e) {
  // which filter an entry belongs to: asked you, was refused, or simply ran
  if (e.decision === "DENY" || e.decision === "DECLINED") return "denied";
  if (e.asked || e.decision === "CONFIRM" || e.decision === "CONFIRMED") return "asked";
  return "ran";
}
const steps = computed(() => mergeAudit(jarvis.audit).reverse());
const show = ref("all");
const SHOWS = computed(() => counted([{ value: "all", label: "All" }, { value: "ran", label: "Ran" },
  { value: "asked", label: "Asked" }, { value: "denied", label: "Denied" }], steps.value, group));
const shownSteps = computed(() => show.value === "all" ? steps.value : steps.value.filter((e) => group(e) === show.value));
const stepPages = paged(shownSteps, 9);
function chip(e) {
  // colour of the decision chip: green when it went through, red when refused or failed, amber while asking
  if (e.result === "failed" || e.decision === "DENY" || e.decision === "DECLINED") return "down";
  if (e.decision === "CONFIRM") return "warn";
  return "up";
}

// ---------- today in numbers (from the loaded log) ----------
const today = computed(() => {
  const day = new Date().toDateString();
  const list = steps.value.filter((e) => new Date(e.at * 1000).toDateString() === day);
  return { ran: list.filter((e) => group(e) === "ran" && e.result === "done").length,
           asked: list.filter((e) => group(e) === "asked").length,
           denied: list.filter((e) => group(e) === "denied").length };
});
</script>

<template>
  <div class="page">
    <div class="head"><div v-if="!inside"><h1>Safety</h1><p class="muted">One gate checks everything Jarvis does. You decide how often it asks.</p></div>
      <p v-else class="muted">One gate checks everything Jarvis does. You decide how often it asks.</p>
      <button class="btn dark" @click="undo"><Icon name="undo" :size="16" />Undo last</button></div>
    <Transition name="pop"><p v-if="note" class="card note">{{ note }}</p></Transition>

    <div class="row2">
      <section class="card mint">
        <h2>Safety level</h2>
        <Seg v-model="level" :options="LEVELS" />
        <Transition name="page" mode="out-in"><p class="explain" :key="jarvis.safetyLevel">{{ EXPLAIN[jarvis.safetyLevel] }}</p></Transition>
        <p class="faint small">Only you can change this — here, with <code>ctl level</code>, or by saying "set safety to ask". Jarvis itself never can.</p>
      </section>

      <!-- today: the numbers, then any question waiting (it used to be an empty card most of the time) -->
      <section class="card panel">
        <h2>Today</h2>
        <div class="meters">
          <div class="meter inset"><span class="big">{{ today.ran }}</span><span class="label">ran</span></div>
          <div class="meter inset"><span class="big">{{ today.asked }}</span><span class="label">asked you</span></div>
          <div class="meter inset"><span class="big">{{ today.denied }}</span><span class="label">refused</span></div>
        </div>
        <TransitionGroup name="list" tag="div" class="stack">
          <div v-for="q in jarvis.questions" :key="q.token" class="question inset">
            <span><i class="led"></i> {{ q.question }}</span>
            <div class="buttons"><button class="btn small dark" @click="api('answer', { token: q.token, yes: true })"><Icon name="check" :size="14" />Yes</button>
              <button class="btn small" @click="api('answer', { token: q.token, yes: false })"><Icon name="x" :size="14" />No</button></div>
          </div>
        </TransitionGroup>
        <p v-if="!jarvis.questions.length" class="calm"><Icon name="check" :size="15" /> No questions waiting for you.</p>
      </section>
    </div>

    <div class="row2">
      <section class="card panel">
        <div class="between"><h2>What Jarvis can do</h2><Seg v-model="risk" :options="RISKS" /></div>
        <PageSlide :p="actionPages" :k="risk"><div class="tiles">
          <div v-for="a in actionPages.shown" :key="a.kind" class="tile inset">
            <div class="tile-top"><b>{{ a.title }}</b><span class="chip" :class="RISK[a.risk]">{{ a.risk }}</span></div>
            <div class="faint mono small">{{ a.kind }}<span v-if="a.can_undo"> · can undo</span></div>
          </div>
        </div></PageSlide>
        <p class="faint small legend">read = just looks · change = asks at "ask" · floor = always asks · deny = never.</p>
        <Pager :p="actionPages" />
      </section>

      <section class="card panel">
        <div class="between"><h2>Audit log</h2><Seg v-model="show" :options="SHOWS" /></div>
        <PageSlide :p="stepPages" :k="show"><TransitionGroup name="list" tag="div" class="audit">
          <div v-for="(e, i) in stepPages.shown" :key="e.at + e.decision + i" class="entry" :title="e.reason">
            <span class="mono faint">{{ when(e.at) }}</span>
            <span class="chip" :class="chip(e)">{{ e.decision === "RAN" ? (e.result === "failed" ? "FAILED" : "RAN") : e.decision }}</span>
            <span class="kind" :title="e.kind">{{ actionTitle(e.kind) }}<span v-if="e.asked" class="faint"> · after your yes</span></span>
            <span class="faint small">{{ e.origin }}</span>
          </div>
        </TransitionGroup></PageSlide>
        <p v-if="!shownSteps.length" class="faint">Nothing here yet.</p>
        <Pager :p="stepPages" />
      </section>
    </div>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.note { padding: 12px 16px; margin: 0; }
/* paired cards stretch to the same height (stretch is the grid default; said here so nobody changes it) */
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; align-items: stretch; }
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.between h2 { margin: 0; }
.explain { font-size: 15px; margin: 16px 0 10px; min-height: 44px; }
.small { font-size: 12px; }
.meters { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 12px; }
.meter { display: grid; gap: 2px; padding: 12px 14px; }
.meter .big { font-size: 24px; }
.stack { display: grid; gap: 10px; }
.question { padding: 12px 14px; display: grid; gap: 10px; }
.buttons { display: flex; gap: 8px; }
.calm { display: flex; align-items: center; gap: 8px; margin: 4px 0 0; color: var(--green); font-size: 14px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
.tile { padding: 10px 12px; display: grid; gap: 4px; min-width: 0; }
.tile-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; font-size: 14px; }
.legend { margin: 12px 0 0; }
.audit { display: grid; }
.entry { display: grid; grid-template-columns: minmax(44px, auto) auto 1fr auto; gap: 10px; align-items: center; padding: 8px 0;
         font-size: 13px; border-bottom: 1px solid var(--line); }
.kind { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@media (max-width: 1000px) { .row2 { grid-template-columns: 1fr; } }
</style>
