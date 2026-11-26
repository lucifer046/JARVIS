<!-- Overview: Jarvis right now (orb, state, last exchange), quick numbers about today, response
     times, open questions with the latest actions, today at the PC (v1.35) and the latest conversation.
     Layout (12 columns): status 4 + numbers 8 / chart 8 + questions 4 / today 12 / conversation 12. -->
<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue";
import AreaChart from "../components/AreaChart.vue";
import Icon from "../components/Icon.vue";
import Orb from "../components/Orb.vue";
import Stat from "../components/Stat.vue";
import { STATE_WORDS, actionTitle, api, clock, greeting, jarvis, median, mergeAudit, ui } from "../jarvis.js";

const emit = defineEmits(["go"]);
// ---------- today at the PC (v1.35, D183): the day watcher's numbers, live every 30 s ----------
onMounted(async () => { if (!jarvis.day) jarvis.day = await api("day").catch(() => null); });
const hm = (s) => {
  // 7800 -> "2 h 10 m"
  const minutes = Math.floor((s || 0) / 60);
  return minutes >= 60 ? `${Math.floor(minutes / 60)} h ${minutes % 60} m` : `${minutes} m`;
};
const atPc = computed(() => {
  // the three bars on one scale: the longest of work, study, other and the work limit
  const d = jarvis.day;
  if (!d) return null;
  const top = Math.max(1, d.work_s, d.study_s, d.other_s, d.on ? d.limit_s : 0);
  return { ...d, top, limitAt: d.on ? (d.limit_s / top) * 100 : null };
});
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
// newest first, under the questions; one line per action (ALLOW + RAN shown once, like the Safety page)
const latestActions = computed(() => mergeAudit(jarvis.audit).slice(-4).reverse());
// the reason under the state word, unless it only repeats it ("Ready" over "ready")
const reason = computed(() => {
  const word = (STATE_WORDS[jarvis.status] || jarvis.status || "").toLowerCase();
  return jarvis.reason && jarvis.reason.toLowerCase() !== word ? jarvis.reason : "";
});
const lastTurn = computed(() => jarvis.turns[jarvis.turns.length - 1]);
// v1.17 hints: they expire on their own, so a clock ticks while either could be showing
const tick = ref(Date.now());
let ticker = 0;
onMounted(() => { ticker = setInterval(() => (tick.value = Date.now()), 500); });
onUnmounted(() => clearInterval(ticker));
const following = computed(() => jarvis.followUntil > tick.value);
const stranger = computed(() => tick.value - jarvis.strangerAt < 6000);
const LEVEL_WORDS = { ask: "Asks before every change", task: "Asks only for risky steps", free: "Says it first, stop cancels" };

// ---------- the number cards' gauges (D121: they fill the cards instead of empty space) ----------
const LEVELS = ["ask", "task", "free"];
const nowHour = new Date().getHours();
const hours = computed(() => {
  // turns per hour today, 0..23
  const counts = Array(24).fill(0);
  for (const t of todays.value) counts[new Date(t.at * 1000).getHours()]++;
  return counts;
});
const busiest = computed(() => Math.max(1, ...hours.value));
const spark = computed(() => {
  // the last 20 replies' first-words times as SVG points (100 x 40 box, higher = slower); "" with fewer than 2
  const values = jarvis.turns.slice(-20).map((t) => t.ms?.first_words).filter((v) => typeof v === "number");
  if (values.length < 2) return "";
  const low = Math.min(...values), span = Math.max(...values) - low || 1;
  return values.map((v, i) => `${(i / (values.length - 1)) * 100},${38 - ((v - low) / span) * 34}`).join(" ");
});
const yesterday = new Date(Date.now() - 86400000).toDateString();
const replyChange = computed(() => {
  // today's median reply against yesterday's, in percent (null when one of them is missing)
  const before = median(jarvis.turns.filter((t) => new Date(t.at * 1000).toDateString() === yesterday)
    .map((t) => t.ms?.first_words));
  return before && firstWords.value ? Math.round(((firstWords.value - before) / before) * 100) : null;
});
const heard = computed(() => {
  // today's voice turns: heard in the cloud vs on this PC
  const voice = todays.value.filter((t) => t.engine);
  const cloud = voice.filter((t) => t.engine === "cloud").length;
  return { cloud, local: voice.length - cloud };
});
const RING = 2 * Math.PI * 15; // the cloud ring's length (r = 15)
</script>

<template>
  <div class="page">
    <h1>{{ greeting() }}, {{ jarvis.userName || "there" }}</h1>
    <p class="muted">{{ new Date().toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" }) }}</p>

    <div class="grid">
      <!-- Jarvis now -->
      <section class="card status">
        <div class="row between"><span class="label">Jarvis</span><span class="chip" :class="jarvis.live ? 'up' : 'down'">{{ jarvis.live ? "Live" : "Offline" }}</span></div>
        <div class="now">
          <!-- the reactor sits in a sunken metal socket -->
          <span class="socket"><Orb :status="jarvis.status" :level="jarvis.level" :size="150" /></span>
          <div class="words"><div class="big">{{ STATE_WORDS[jarvis.status] || jarvis.status }}</div>
            <div v-if="reason" class="faint small">{{ reason }}</div>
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
          <!-- F162: no Talk here; the tab bar's talk button is the one talk button of the app -->
          <button class="btn" @click="emit('go', 'chat')"><Icon name="chat" :size="16" />Open chat</button>
        </div>
      </section>

      <!-- today in numbers -->
      <section class="card quad">
        <!-- laid out exactly like the Stat cards beside it: icon + title on one line, the value, a note at the bottom -->
        <div class="card mint hover level" @click="emit('go', 'safety')">
          <div class="level-head"><span class="icon-chip"><Icon name="shield" :size="16" /></span><span class="label">Safety level</span></div>
          <div class="big cap">{{ jarvis.safetyLevel }}</div>
          <!-- the three levels as a switch, the current one lit (change it on the Safety page) -->
          <div class="level-viz"><div class="switch inset">
            <span v-for="l in LEVELS" :key="l" :class="{ on: l === jarvis.safetyLevel }"><i class="led"></i>{{ l }}</span>
          </div></div>
          <div class="level-foot faint">{{ LEVEL_WORDS[jarvis.safetyLevel] }}</div>
        </div>
        <Stat icon="chat" label="Turns today" :value="todays.length" note="spoken + typed · per hour">
          <!-- 24 bars, one per hour; the current hour glows -->
          <div class="bars">
            <i v-for="(n, h) in hours" :key="h" :class="{ now: h === nowHour, none: !n }"
               :style="{ height: Math.max(6, (n / busiest) * 100) + '%' }" :title="`${String(h).padStart(2, '0')}:00 · ${n}`"></i>
          </div>
        </Stat>
        <Stat icon="clock" label="Median reply" :value="firstWords" unit="ms" good="down" :delta="replyChange"
              :note="replyChange === null ? 'until first words · last 20' : 'vs yesterday · last 20'">
          <!-- the last 20 replies: lower is faster -->
          <svg v-if="spark" class="spark" viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden="true">
            <polygon :points="`0,40 ${spark} 100,40`" />
            <polyline :points="spark" />
          </svg>
          <span v-else class="faint small">A few more replies and the trend shows here.</span>
        </Stat>
        <Stat icon="cloud" label="Heard in the cloud" :value="heardBy" unit="%" :note="`${actionsRun} actions run`">
          <!-- a ring: the cloud's share of today's voice turns, with the counts beside it -->
          <div class="split">
            <svg class="ring" viewBox="0 0 36 36" aria-hidden="true">
              <circle cx="18" cy="18" r="15" class="track" />
              <circle cx="18" cy="18" r="15" class="arc" :style="{ strokeDasharray: `${(heardBy / 100) * RING} ${RING}` }" />
            </svg>
            <div class="legend">
              <span><i class="dot cloud"></i>cloud <b class="mono">{{ heard.cloud }}</b></span>
              <span><i class="dot local"></i>on this PC <b class="mono">{{ heard.local }}</b></span>
            </div>
          </div>
        </Stat>
      </section>

      <!-- response times. Class "speed", not "chart": a scoped class also lands on the AreaChart root and squeezed it -->
      <section class="card speed">
        <div class="row between"><h2>Response time</h2><button class="btn small" @click="emit('go', 'timeline')">Speed</button></div>
        <AreaChart v-if="recent.length" :height="230" unit=" ms"
                   :labels="recent.map((t) => clock(t.at))"
                   :series="[{ name: 'first words', color: 'var(--accent)', fill: true, values: recent.map((t) => t.ms?.first_words ?? null) }]" />
        <p v-else class="faint empty">Talk to Jarvis (Super+Z) and your response times appear here.</p>
      </section>

      <!-- questions -->
      <section class="card questions">
        <h2>Waiting for you</h2>
        <TransitionGroup name="list" tag="div" class="stack">
          <div v-for="q in jarvis.questions" :key="q.token" class="question inset">
            <span>{{ q.question }}</span>
            <div class="row gap"><button class="btn small dark" @click="api('answer', { token: q.token, yes: true })">Yes</button>
              <button class="btn small" @click="api('answer', { token: q.token, yes: false })">No</button></div>
          </div>
        </TransitionGroup>
        <p v-if="!jarvis.questions.length" class="faint small">Nothing to approve. Risky actions will ask here, on the orb, or by voice.</p>
        <div class="row between acts-head"><h2>Latest actions</h2><button class="btn small" @click="emit('go', 'safety')">Audit log</button></div>
        <div v-for="(e, i) in latestActions" :key="e.at + e.decision + i" class="act">
          <span class="mono faint small">{{ clock(e.at) }}</span>
          <span class="chip" :class="{ up: e.decision === 'RAN' || e.decision === 'CONFIRMED' || e.decision === 'UNDO',
                                       down: e.decision === 'DENY' || e.decision === 'DECLINED', warn: e.decision === 'CONFIRM' }">{{ e.decision }}</span>
          <span class="kind" :title="e.kind">{{ actionTitle(e.kind) }}</span>
        </div>
        <p v-if="!latestActions.length" class="faint small">Nothing done yet.</p>
      </section>

      <!-- today at the PC: work, study and other time; the work limit as a line on the work bar -->
      <section v-if="atPc" class="card today">
        <div class="row between"><h2>Today at the PC</h2>
          <span v-if="atPc.reached" class="chip warn">Work time is up</span>
          <span v-else-if="atPc.on" class="chip up">{{ hm(atPc.limit_s - atPc.work_s) }} of work left</span>
          <button v-else class="btn small" @click="ui.settingsTab = 'day'; emit('go', 'settings')">Work limit off</button></div>
        <div v-for="part in [['Work', atPc.work_s], ['Study', atPc.study_s], ['Other', atPc.other_s]]" :key="part[0]" class="bar-row">
          <span class="small">{{ part[0] }}</span>
          <div class="track inset"><i :class="[part[0].toLowerCase(), { over: part[0] === 'Work' && atPc.reached }]"
                                      :style="{ width: (part[1] / atPc.top) * 100 + '%' }"></i>
            <b v-if="part[0] === 'Work' && atPc.limitAt !== null" class="limit" :style="{ left: atPc.limitAt + '%' }"
               :title="`limit ${hm(atPc.limit_s)}`"></b></div>
          <span class="mono small">{{ hm(part[1]) }}</span>
        </div>
      </section>

      <!-- conversation -->
      <section class="card convo">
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
/* the status card spreads its parts over its full height, so the buttons sit at the bottom like the cards beside it */
.status { grid-column: span 4; display: grid; gap: 16px; align-content: space-between; }
.quad { grid-column: span 8; display: grid; grid-template-columns: 1fr 1fr; gap: 14px; padding: 14px; }
.speed { grid-column: span 8; display: grid; gap: 10px; align-content: start; }
.questions { grid-column: span 4; display: grid; gap: 10px; align-content: start; }
.convo { grid-column: span 12; }
.today { grid-column: span 12; display: grid; gap: 10px; }
.bar-row { display: grid; grid-template-columns: 56px 1fr 72px; gap: 12px; align-items: center; }
.track { position: relative; height: 12px; border-radius: 99px; }
.track i { display: block; height: 100%; border-radius: 99px; background: var(--taupe); transition: width 700ms var(--ease); }
.track i.work { background: var(--led); }
.track i.study { background: var(--reactor); }
.track i.over { background: var(--coral); }
.track .limit { position: absolute; top: -3px; bottom: -3px; width: 2px; background: var(--ink-2); border-radius: 1px; }
@media (prefers-reduced-motion: reduce) { .track i { transition: none; } }
.row { display: flex; align-items: center; }
.between { justify-content: space-between; }
.gap { gap: 10px; }
.now { display: flex; align-items: center; gap: 22px; }
.socket { flex: none; display: grid; place-items: center; padding: 7px; border-radius: 50%;
          background: var(--cream-3); box-shadow: var(--shadow-inset); }
.words { display: grid; gap: 6px; justify-items: start; min-width: 0; }
.words .big { font-size: 34px; }
.small { font-size: 12px; }
.cap { text-transform: capitalize; }
.last { padding: 12px 14px; display: grid; gap: 2px; font-size: 14px; }
.clip { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; margin-bottom: 4px; }
/* the same measures as Stat.vue: 12 px gaps, 140 px tall, the note pinned to the bottom */
.level { cursor: pointer; display: flex; flex-direction: column; gap: 12px; min-height: 140px; }
.level-head { display: flex; align-items: center; gap: 10px; }
.level-foot { margin-top: auto; font-size: 12px; }

/* ---------- gauges in the number cards ---------- */
.level-viz { flex: 1; min-height: 44px; display: flex; align-items: flex-end; }
.switch { display: flex; gap: 2px; padding: 3px; border-radius: var(--r-pill); width: 100%; }
.switch span { flex: 1; display: inline-flex; align-items: center; justify-content: center; gap: 6px; height: 28px;
               border-radius: var(--r-pill); font-size: 12px; font-weight: 500; text-transform: capitalize; color: var(--ink-3);
               transition: background var(--mid) var(--ease), color var(--mid); }
.switch span.on { background: linear-gradient(180deg, var(--strong-a), var(--strong-b)); color: var(--strong-ink); box-shadow: var(--shadow-choc); }
.switch span:not(.on) .led { background: var(--led-off); box-shadow: none; }
.bars { align-self: stretch; width: 100%; display: flex; align-items: flex-end; gap: 3px; }
.bars i { flex: 1; min-width: 0; border-radius: 3px 3px 1px 1px; background: var(--led); opacity: 0.55;
          transition: height 700ms var(--ease), opacity var(--mid); }
.bars i.none { background: var(--line); opacity: 1; }
.bars i.now { opacity: 1; box-shadow: 0 0 8px var(--led-glow); }
.bars i:hover { opacity: 1; }
.spark { width: 100%; height: 48px; overflow: visible; }
.spark polyline { fill: none; stroke: var(--accent); stroke-width: 2; stroke-linejoin: round; vector-effect: non-scaling-stroke; }
.spark polygon { fill: var(--accent); fill-opacity: 0.16; stroke: none; }
.split { display: flex; align-items: center; gap: 16px; }
.ring { width: 60px; height: 60px; transform: rotate(-90deg); flex: none; }
.ring circle { fill: none; stroke-width: 4.5; }
.ring .track { stroke: var(--cream-3); }
.ring .arc { stroke: var(--reactor); stroke-linecap: round; filter: drop-shadow(0 0 2px var(--reactor-glow));
             transition: stroke-dasharray 900ms var(--ease); }
.legend { display: grid; gap: 6px; font-size: 13px; color: var(--ink-2); }
.legend span { display: flex; align-items: center; gap: 8px; }
.dot { width: 8px; height: 8px; border-radius: 50%; }
.dot.cloud { background: var(--reactor); }
.dot.local { background: var(--taupe); }
.stack { display: grid; gap: 10px; }
.question { padding: 12px 14px; display: grid; gap: 10px; font-size: 14px; }
.line { display: grid; grid-template-columns: 56px 1fr; gap: 10px; font-size: 14px; padding: 8px 0;
        border-bottom: 1px solid var(--line); }
.line.jarvis b { color: var(--coral); }
.empty { margin: 30px 0; text-align: center; }
.acts-head { margin-top: 8px; }
.acts-head h2 { margin: 0; }
.act { display: grid; grid-template-columns: 44px auto 1fr; gap: 10px; align-items: center; font-size: 13px; }
.kind { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.questions h2 { margin-bottom: 0; }
@media (max-width: 1100px) {
  .status { grid-column: span 5; } .quad { grid-column: span 7; }
  .speed, .questions { grid-column: span 12; }
}
@media (max-width: 760px) { .grid > * { grid-column: span 12 !important; } .quad { grid-template-columns: 1fr 1fr; }
  .now { flex-direction: column; align-items: flex-start; } /* the big reactor above the words on a phone */ }
</style>
