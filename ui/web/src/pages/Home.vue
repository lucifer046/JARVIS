<!-- Overview: Jarvis right now (orb, state, last exchange), quick numbers about today, response
     times, open questions, and the latest conversation. Cards rise in one after another. -->
<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue";
import AreaChart from "../components/AreaChart.vue";
import Icon from "../components/Icon.vue";
import Orb from "../components/Orb.vue";
import Stat from "../components/Stat.vue";
import { api, clock, greeting, jarvis, median } from "../jarvis.js";

const emit = defineEmits(["go"]);
const today = new Date().toDateString();
const todays = computed(() => jarvis.turns.filter((t) => new Date(t.at * 1000).toDateString() === today));
const firstWords = computed(() => median(todays.value.map((t) => t.ms?.first_words)));
const heardBy = computed(() => {
  const voice = todays.value.filter((t) => t.engine);
  return voice.length ? Math.round((voice.filter((t) => t.engine === "cloud").length / voice.length) * 100) : 0;
});
const actionsRun = computed(() => jarvis.audit.filter((a) => a.decision === "RAN" && a.result === "done"
  && new Date(a.at * 1000).toDateString() === today).length);
const recent = computed(() => jarvis.turns.slice(-24));
const lastTurn = computed(() => jarvis.turns[jarvis.turns.length - 1]);
const STATE_WORDS = { idle: "Ready", listening: "Listening", thinking: "Thinking", working: "Working",
                      speaking: "Speaking", confirm: "Waiting for you", error: "Something's wrong", off: "Offline" };
// v1.17 hints: they expire on their own, so a clock ticks while either could be showing
const tick = ref(Date.now());
let ticker = 0;
onMounted(() => { ticker = setInterval(() => (tick.value = Date.now()), 500); });
onUnmounted(() => clearInterval(ticker));
const following = computed(() => jarvis.followUntil > tick.value);
const stranger = computed(() => tick.value - jarvis.strangerAt < 6000);
const LEVEL_WORDS = { ask: "Asks before every change", task: "Asks only for risky steps", free: "Fewest questions" };
</script>

<template>
  <div class="page">
    <h1 class="rise">{{ greeting() }}, {{ jarvis.userName || "there" }}</h1>
    <p class="muted rise" style="--i: 1">{{ new Date().toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" }) }}</p>

    <div class="grid">
      <!-- Jarvis now -->
      <section class="card status rise" style="--i: 2">
        <div class="row between"><span class="label">Jarvis</span><span class="chip" :class="jarvis.live ? 'up' : 'down'">{{ jarvis.live ? "Live" : "Offline" }}</span></div>
        <div class="now">
          <Orb :status="jarvis.status" :level="jarvis.level" :size="74" />
          <div><div class="big">{{ STATE_WORDS[jarvis.status] || jarvis.status }}</div>
            <div class="faint small">{{ jarvis.reason }}</div>
            <span v-if="jarvis.dictating" class="chip warn" title="Say &quot;stop dictation&quot; to finish">Dictating</span>
            <span v-if="jarvis.handsFree && !jarvis.voiceEnrolled" class="chip warn"
                  title="Until your voice is enrolled, any voice can give commands">Voice check off: python run.py enrol</span>
            <span v-if="following" class="chip up">Listening for a follow-up…</span>
            <span v-if="stranger" class="chip warn">Voice not recognised: nothing was changed</span>
            <span v-if="jarvis.handsFree" class="chip up" :title="jarvis.handsFreeOutput === 'speakers' ? 'Echo cancelling is on for the speakers' : 'Listening for the wake word'">Hands-free: say “Jarvis”</span></div>
        </div>
        <div class="last inset" v-if="lastTurn">
          <div class="small faint">You · {{ clock(lastTurn.at) }}</div><div class="clip">{{ lastTurn.text }}</div>
          <div class="small faint">Jarvis</div><div class="clip">{{ lastTurn.reply || "…" }}</div>
        </div>
        <div class="row gap">
          <button class="btn dark" @click="api('talk', { action: 'toggle' })"><Icon name="mic" :size="16" />Talk</button>
          <button class="btn" @click="emit('go', 'chat')"><Icon name="chat" :size="16" />Chat</button>
        </div>
      </section>

      <!-- today in numbers -->
      <section class="card quad rise" style="--i: 3">
        <div class="card mint hover level" @click="emit('go', 'safety')">
          <span class="icon-chip"><Icon name="shield" :size="16" /></span>
          <div class="label">Safety level</div>
          <div class="big cap">{{ jarvis.safetyLevel }}</div>
          <div class="faint small">{{ LEVEL_WORDS[jarvis.safetyLevel] }}</div>
        </div>
        <Stat icon="chat" label="Turns today" :value="todays.length" note="spoken + typed" />
        <Stat icon="clock" label="Median reply" :value="firstWords" unit="ms" note="until first words" good="down" />
        <Stat icon="cloud" label="Heard in the cloud" :value="heardBy" unit="%" :note="`${actionsRun} actions run`" />
      </section>

      <!-- response times -->
      <section class="card chart rise" style="--i: 4">
        <div class="row between"><h2>Response time</h2><button class="btn small" @click="emit('go', 'timeline')">Timeline</button></div>
        <AreaChart v-if="recent.length" :height="190" unit=" ms"
                   :labels="recent.map((t) => clock(t.at))"
                   :series="[{ name: 'first words', color: '#e0745e', fill: true, values: recent.map((t) => t.ms?.first_words ?? null) }]" />
        <p v-else class="faint empty">Talk to Jarvis (Super+Z) and your response times appear here.</p>
      </section>

      <!-- questions -->
      <section class="card questions rise" style="--i: 5">
        <h2>Waiting for you</h2>
        <TransitionGroup name="list" tag="div" class="stack">
          <div v-for="q in jarvis.questions" :key="q.token" class="question inset">
            <span>{{ q.question }}</span>
            <div class="row gap"><button class="btn small dark" @click="api('answer', { token: q.token, yes: true })">Yes</button>
              <button class="btn small" @click="api('answer', { token: q.token, yes: false })">No</button></div>
          </div>
        </TransitionGroup>
        <p v-if="!jarvis.questions.length" class="faint">Nothing to approve. Risky actions will ask here, on the orb, or by voice.</p>
      </section>

      <!-- conversation -->
      <section class="card convo rise" style="--i: 6">
        <div class="row between"><h2>Recent conversation</h2><button class="btn small" @click="emit('go', 'chat')">Open chat</button></div>
        <TransitionGroup name="list" tag="div" class="stack">
          <div v-for="m in jarvis.messages.slice(-5)" :key="m.id" class="line" :class="m.who">
            <b>{{ m.who === "you" ? "You" : "Jarvis" }}</b><span>{{ m.text }}</span>
          </div>
        </TransitionGroup>
        <p v-if="!jarvis.messages.length" class="faint">No conversation yet in this session.</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 6px; }
.grid { display: grid; grid-template-columns: repeat(12, 1fr); gap: 18px; margin-top: 20px; }
.status { grid-column: span 4; display: grid; gap: 16px; align-content: start; }
.quad { grid-column: span 5; display: grid; grid-template-columns: 1fr 1fr; gap: 14px; padding: 14px; }
.chart { grid-column: span 3; display: grid; gap: 10px; align-content: start; }
.questions { grid-column: span 4; }
.convo { grid-column: span 8; }
.row { display: flex; align-items: center; }
.between { justify-content: space-between; }
.gap { gap: 10px; }
.now { display: flex; align-items: center; gap: 18px; }
.small { font-size: 12px; }
.cap { text-transform: capitalize; }
.last { padding: 12px 14px; display: grid; gap: 2px; font-size: 14px; }
.clip { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; margin-bottom: 4px; }
.level { cursor: pointer; display: flex; flex-direction: column; gap: 8px; min-height: 140px; }
.stack { display: grid; gap: 10px; }
.question { padding: 12px 14px; display: grid; gap: 10px; font-size: 14px; }
.line { display: grid; grid-template-columns: 56px 1fr; gap: 10px; font-size: 14px; padding: 8px 0;
        border-bottom: 1px solid rgba(80, 55, 35, 0.07); }
.line.jarvis b { color: var(--coral); }
.empty { margin: 30px 0; text-align: center; }
@media (max-width: 1100px) {
  .status, .quad { grid-column: span 6; } .chart, .questions { grid-column: span 6; } .convo { grid-column: span 12; }
}
@media (max-width: 760px) { .grid > * { grid-column: span 12 !important; } .quad { grid-template-columns: 1fr 1fr; } }
</style>
