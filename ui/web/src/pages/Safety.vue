<!-- Safety (its own section, D253; also inside Settings → Safety): four deck panels: the level switch, today's
     numbers with the questions waiting for you (Approve with a burst, Deny with a shake), what Jarvis can do
     (tiles, filtered by risk, in pages) and the audit log (one line per action, filtered, in pages).
     Panels side by side always end level: long lists page instead of growing (D118). -->
<script setup>
import { computed, onMounted, ref } from "vue";
import CopyCode from "../components/CopyCode.vue";
import Count from "../components/Count.vue";
import Icon from "../components/Icon.vue";
import Panel from "../components/Panel.vue";
import { burst, centre, fx } from "../motion.js";
import PageSlide from "../components/PageSlide.vue";
import Pager from "../components/Pager.vue";
import Seg from "../components/Seg.vue";
import { actionTitle, api, counted, jarvis, mergeAudit, paged, refreshAudit, when } from "../jarvis.js";

const LEVELS = [{ value: "ask", label: "Ask" }, { value: "task", label: "Task" }, { value: "free", label: "Free" }];
const EXPLAIN = {
  ask: "Every change asks you first. Looking things up, switching windows and volume never ask.",
  task: "Ordinary changes just happen; closing an app, sleep, Wi-Fi off, sending, deleting, shutting down and unknown commands ask.",
  free: "Almost nothing asks. Risky steps are said first and run after 3 s (say stop). Back to Task after a restart.",
};
// the exception to Free, on hover over its card (kept off the card to keep it one line, D293)
const FREE_STILL_ASKS = "Clicking Pay, Buy or Send on a page still asks.";
const level = computed({
  get: () => jarvis.safetyLevel,
  set: (value) => api("level", { level: value }).catch(() => {}), // "free" asks first; the store updates on the event
});
// answering here: a burst at the button, the row slides out (yes) or shakes off (no), then the answer goes
function answer(q, yes, e) {
  const [x, y] = centre(e.currentTarget);
  burst(x, y, yes ? "var(--signal-hi)" : "var(--alert)");
  const row = e.currentTarget.closest(".question");
  const anim = fx(row, yes ? [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateX(56px)" }]
    : [{ transform: "none" }, { transform: "translateX(-7px)" }, { transform: "translateX(7px)" }, { opacity: 0, transform: "translateX(-60px)" }],
  { duration: yes ? 300 : 460, easing: "ease-in", fill: "forwards" });
  const send = () => api("answer", { token: q.token, yes }).catch(() => {});
  if (anim) anim.onfinish = send; else send();
}
const note = ref("");
async function undo() { note.value = await api("undo").catch((e) => e.message); setTimeout(() => (note.value = ""), 4000); }

// ---------- what Jarvis can do: tiles, a risk filter, 8 per page ----------
const actions = ref([]);
onMounted(async () => { actions.value = await api("actions").catch(() => []); refreshAudit(); });
// D261: what changes the PC stands out; looking things up stays quiet
const RISK = { read: "", change: "up", floor: "warn", deny: "down" };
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
    <div class="head"><div><h1>Safety</h1><p class="muted">One gate checks everything {{ $name }} does. You decide how often it asks.</p></div>
      <button class="btn dark" @click="undo"><Icon name="undo" :size="16" />Undo last</button></div>
    <Transition name="pop"><p v-if="note" class="card note">{{ note }}</p></Transition>

    <div class="row2">
      <Panel title="SAFETY LEVEL" :tag="jarvis.safetyLevel.toUpperCase()" :delay="100">
        <Seg v-model="level" :options="LEVELS" />
        <!-- D257: the three levels side by side, the one in force lit, so you can compare before you switch -->
        <div class="levels">
          <div v-for="l in LEVELS" :key="l.value" class="lv" :class="{ on: l.value === jarvis.safetyLevel }"
               :title="l.value === 'free' ? FREE_STILL_ASKS : undefined">
            <span class="nm">{{ l.label }}</span><span class="s13">{{ $n(EXPLAIN[l.value]) }}</span></div>
        </div>
        <p class="faint small">Only you can change this: here, by voice, or <CopyCode text="ctl level" inline />.</p>
      </Panel>

      <!-- today: the numbers, then any question waiting (it used to be an empty card most of the time) -->
      <Panel title="TODAY" :tag="`${jarvis.questions.length} PENDING`" :warn="jarvis.questions.length > 0" :delay="170">
        <div class="meters">
          <div class="kv"><span class="label">Ran</span><span class="n22 ok-t"><Count :value="today.ran" /></span></div>
          <div class="kv"><span class="label">Asked you</span><span class="n22 warn-t"><Count :value="today.asked" /></span></div>
          <div class="kv"><span class="label">Refused</span><span class="n22 alert-t"><Count :value="today.denied" /></span></div>
        </div>
        <TransitionGroup name="list" tag="div" class="stack">
          <div v-for="q in jarvis.questions" :key="q.token" class="question">
            <span><i class="led warn"></i> {{ q.question }}</span>
            <div class="buttons"><button class="btn small go" @click="answer(q, true, $event)"><Icon name="check" :size="14" />Approve</button>
              <button class="btn small no" @click="answer(q, false, $event)"><Icon name="x" :size="14" />Deny</button></div>
          </div>
        </TransitionGroup>
        <p v-if="!jarvis.questions.length" class="calm"><Icon name="check" :size="15" /> No questions waiting for you.</p>
      </Panel>
    </div>

    <div class="row2">
      <Panel :title="`WHAT ${$name.toUpperCase()} CAN DO`" :tag="`${actions.length} ACTIONS`" :delay="240">
        <div class="between"><Seg v-model="risk" :options="RISKS" /></div>
        <PageSlide :p="actionPages" :k="risk"><div class="tiles">
          <div v-for="a in actionPages.shown" :key="a.kind" class="tile inset">
            <div class="tile-top"><b>{{ a.title }}</b><span class="chip" :class="RISK[a.risk]">{{ a.risk }}</span></div>
            <div class="faint mono small">{{ a.kind }}<span v-if="a.can_undo"> · can undo</span></div>
          </div>
        </div></PageSlide>
        <p class="faint small legend">read = just looks · change = asks at "ask" · floor = always asks · deny = never.</p>
        <Pager :p="actionPages" />
      </Panel>

      <Panel title="AUDIT LOG" tag="LIVE" :delay="310">
        <div class="between"><Seg v-model="show" :options="SHOWS" /></div>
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
      </Panel>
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
.levels { display: grid; gap: 6px; margin: 14px 0 6px; }
.lv { position: relative; display: grid; grid-template-columns: 52px minmax(0, 1fr); gap: 12px; padding: 8px 10px; color: var(--muted); }
.lv .s13 { color: var(--muted); }
.lv.on { background: color-mix(in srgb, var(--signal) 8%, transparent); }
.lv.on .nm { color: var(--signal-hi); } .lv.on .s13 { color: var(--text); }
.lv.on::before { content: ""; position: absolute; left: 0; top: 6px; bottom: 6px; width: 2px; background: var(--signal); }
.small { font-size: 12px; }
.meters { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 12px; }
.stack { display: grid; gap: 10px; }
.question { padding: 10px 12px; display: grid; gap: 10px; background: color-mix(in srgb, var(--warn) 6%, transparent); }
.led.warn { background: var(--warn); box-shadow: 0 0 8px var(--warn); }
.buttons { display: flex; gap: 8px; }
.calm { display: flex; align-items: center; gap: 8px; margin: 4px 0 0; color: var(--signal); font-size: 14px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
.tile { padding: 10px 12px; display: grid; gap: 4px; min-width: 0; background: color-mix(in srgb, var(--grid) 70%, transparent); }
.tile-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; font-size: 14px; }
.legend { margin: 12px 0 0; }
.audit { display: grid; }
.entry { display: grid; grid-template-columns: minmax(44px, auto) auto 1fr auto; gap: 10px; align-items: center; padding: 8px 0;
         font-size: 13px; border-bottom: 1px solid var(--line); }
.kind { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@media (max-width: 1000px) { .row2 { grid-template-columns: 1fr; } }
</style>
