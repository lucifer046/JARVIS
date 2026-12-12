<!-- Overview → Command (D253): the command centre. All live data, nothing made up.
       Left:   TODAY (turns, actions, heard on this PC, turns by hour), YOUR DAY (work, study, the work limit, the
               week; the day watcher's numbers, v1.35), PULSE (stage timings today, a heartbeat line while live).
       Middle: the greeting, the core (state, live words, a click is Talk), WAITING ON YOU (questions with Approve /
               Deny; the last exchange when nothing waits).
       Right:  REPLY SPEED (median first words, the last 20 as a line with a hover readout), PARTS (hearing, voice,
               brain, safety, standby, gestures, link, from the switches), ACTIVITY (the gate's latest actions).
     Whenever the page is at least 1000 px wide (a container query, so a laptop with the sidebar open gets it too),
     three columns of equal height, the core in the middle (D256). Leader lines with a square dot at each end run
     from TODAY, YOUR DAY, REPLY SPEED and PARTS into the core's ring, from PULSE and ACTIVITY into the sides of
     WAITING ON YOU, and three short lines drop from the core into WAITING ON YOU; each lights up for the panel
     under the mouse. Narrower: the core on top, panels in two columns; phones: one column. -->
<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from "vue";
import Core from "../components/Core.vue";
import Count from "../components/Count.vue";
import Meter from "../components/Meter.vue";
import Panel from "../components/Panel.vue";
import { STATE_WORDS, actionTitle, api, clock, greeting, jarvis, median, mergeAudit } from "../jarvis.js";
import { burst, centre, enter, fx, hover } from "../motion.js";

const emit = defineEmits(["go"]);
onMounted(async () => { if (!jarvis.day) jarvis.day = await api("day").catch(() => null); });

// ---------- today ----------
const today = new Date().toDateString();
const yesterday = new Date(Date.now() - 86400000).toDateString();
const onDay = (t, day) => new Date(t.at * 1000).toDateString() === day;
const todays = computed(() => jarvis.turns.filter((t) => onDay(t, today)));
const actions = computed(() => jarvis.audit.filter((a) => a.decision === "RAN" && a.result === "done" && onDay(a, today)).length);
const heard = computed(() => {
  // today's voice turns: heard on this PC vs in the cloud
  const voice = todays.value.filter((t) => t.engine);
  const cloud = voice.filter((t) => t.engine === "cloud").length;
  return { local: voice.length - cloud, cloud, pct: voice.length ? Math.round(((voice.length - cloud) / voice.length) * 100) : null };
});
const nowHour = new Date().getHours();
const hours = computed(() => {
  const counts = Array(24).fill(0);
  for (const t of todays.value) counts[new Date(t.at * 1000).getHours()]++;
  const top = Math.max(1, ...counts);
  return counts.map((n, h) => ({ n, h, height: { height: `${8 + (n / top) * 92}%` } }));
});

// ---------- your day (v1.35) ----------
const hm = (s) => {
  const minutes = Math.floor((s || 0) / 60);
  return minutes < 60 ? `${minutes}m` : `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, "0")}m`;
};
const day = computed(() => jarvis.day);
const limitPct = computed(() => (day.value?.on ? (day.value.work_s / Math.max(1, day.value.limit_s)) * 100 : 0));
const limitTag = computed(() => !day.value ? "WAITING" : !day.value.on ? "LIMIT OFF" : day.value.reached ? "TIME UP" : "ON TRACK");
const limitWords = computed(() => {
  if (!day.value?.on) return "Work limit off";
  const left = day.value.limit_s - day.value.work_s;
  return day.value.reached || left <= 0 ? `Time is up · ${hm(-left)} over` : `${hm(left)} left of ${hm(day.value.limit_s)}`;
});
const week = computed(() => {
  const days = day.value?.week || [];
  const top = Math.max(1, ...days.map((x) => x.work_s + x.study_s));
  return days.map((x, i) => ({ key: i, short: i === days.length - 1 ? "TODAY" : String(x.day || "").slice(0, 3).toUpperCase(),
                               work: { height: `${(x.work_s / top) * 100}%` }, study: { height: `${(x.study_s / top) * 100}%` } }));
});

// ---------- timings ----------
const stage = (list, key) => median(list.map((t) => t.ms?.[key]));
const firstWords = computed(() => stage(todays.value, "first_words") || null);
const change = computed(() => {
  const before = stage(jarvis.turns.filter((t) => onDay(t, yesterday)), "first_words");
  return before && firstWords.value ? Math.round(firstWords.value - before) : null;
});
const speedTag = computed(() => !firstWords.value ? "NO TURNS" : firstWords.value < 900 ? "FAST" : firstWords.value < 1800 ? "STEADY" : "SLOW");
const last20 = computed(() => jarvis.turns.slice(-20).map((t) => t.ms?.first_words).filter((v) => typeof v === "number"));
const spark = computed(() => {
  // the last 20 first-words times as a line in a 200 x 60 box (higher = slower); null with fewer than 2
  const v = last20.value;
  if (v.length < 2) return null;
  const low = Math.min(...v), span = Math.max(...v) - low || 1;
  const pts = v.map((n, i) => [(i / (v.length - 1)) * 200, 56 - ((n - low) / span) * 50]);
  const line = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
  return { line, area: `${line} L200 60 L0 60 Z` };
});
const sparkAt = ref(null); // the reply under the mouse
function sparkMove(e) {
  const box = e.currentTarget.getBoundingClientRect(), n = last20.value.length;
  if (n < 2) return;
  const i = Math.max(0, Math.min(n - 1, Math.round(((e.clientX - box.left) / box.width) * (n - 1))));
  // D260: on the right half the readout hangs to the left of the line, so it never runs past the card's edge
  const at = (i / (n - 1)) * 100;
  sparkAt.value = { i, x: (i / (n - 1)) * 200, left: at > 50 ? { right: `${100 - at}%`, transform: "translateX(-6px)" } : { left: `${at}%` } };
}
const ECG = [0, 200, 400].map((o) => `M${o} 22 L${o + 40} 22 L${o + 46} 17 L${o + 52} 22 L${o + 70} 22 L${o + 74} 26 L${o + 80} 3 `
  + `L${o + 86} 35 L${o + 91} 22 L${o + 110} 22 L${o + 118} 15 L${o + 128} 22 L${o + 200} 22`).join(" ");

// ---------- parts: what each switch says right now ----------
// while the page has no link, no part can be known: they all read OFFLINE
const parts = computed(() => (jarvis.live ? liveParts.value : liveParts.value.map((p) => ({ ...p, state: "off", word: "OFFLINE" }))));
const liveParts = computed(() => [
  { name: "BRAIN", role: "Claude", ...(["thinking", "working"].includes(jarvis.status) ? { state: "working", word: "WORKING" } : { state: "ready", word: "READY" }) },
  { name: "HEARING", role: jarvis.handsFree ? `Hands-free, says ${jarvis.name}` : `${jarvis.talkKey || "A key"} to talk`,
    ...(jarvis.handsFree && !jarvis.voiceEnrolled ? { state: "needs", word: "VOICE CHECK OFF" } : { state: "ready", word: jarvis.status === "listening" ? "LISTENING" : "READY" }) },
  { name: "VOICE", role: jarvis.voice || "Speech", ...(jarvis.muted ? { state: "off", word: "TEXT ONLY" } : { state: "ready", word: jarvis.status === "speaking" ? "SPEAKING" : "OUT LOUD" }) },
  { name: "SAFETY", role: `Level ${jarvis.safetyLevel}`, ...(jarvis.questions.length ? { state: "needs", word: "NEEDS YOU" } : { state: "ready", word: "ARMED" }) },
  { name: "WAKE", role: "Standby", ...(jarvis.standby ? { state: "off", word: "STANDBY" } : { state: "ready", word: "AWAKE" }) },
  { name: "GESTURES", role: "Camera", ...(jarvis.camera ? { state: "ready", word: "ON" } : { state: "off", word: "OFF" }) },
  { name: "LINK", role: "This page", ...(jarvis.live ? { state: "ready", word: "LIVE" } : { state: "off", word: "OFFLINE" }) },
]);
const partsReady = computed(() => parts.value.filter((p) => p.state === "ready" || p.state === "working").length);
const ring = computed(() => `${jarvis.name.toUpperCase()} CORE // ${parts.value.map((p) => p.name).join(" // ")} // ${todays.value.length} TURNS TODAY // LEVEL ${jarvis.safetyLevel.toUpperCase()} // V${jarvis.version || "—"} // `);
// under the core's number: the state, and how many parts need you ("READY · 1 NEEDS YOU"). F340: the turns of
// today went (the greeting above says them), so the line stays short enough to fit inside the core's dark disc
const coreSub = computed(() => {
  const needs = parts.value.filter((p) => p.state === "needs").length;
  return [STATE_WORDS[jarvis.status] || jarvis.status, needs ? `${needs} ${needs === 1 ? "NEEDS" : "NEED"} YOU` : ""]
    .filter(Boolean).join(" · ");
});
const live = computed(() => jarvis.status === "listening" ? jarvis.partial || "LISTENING…"
  : jarvis.status === "speaking" ? jarvis.caption : jarvis.status === "thinking" ? "THINKING…" : "");

// ---------- activity and questions ----------
const DECISION = { RAN: "ok-t", CONFIRMED: "ok-t", UNDO: "ok-t", ALLOW: "ok-t", CONFIRM: "warn-t", DENY: "alert-t", DECLINED: "alert-t" };
const activity = computed(() => mergeAudit(jarvis.audit).slice(-8).reverse());
const leaving = ref(new Set()); // questions answered here, hidden while the daemon catches up
const questions = computed(() => jarvis.questions.filter((q) => !leaving.value.has(q.token)));
function answer(q, yes, e) {
  const [x, y] = centre(e.currentTarget);
  burst(x, y, yes ? "var(--signal-hi)" : "var(--alert)");
  const row = e.currentTarget.closest(".ap");
  const out = yes ? [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateX(56px) scale(.97)" }]
    : [{ transform: "none" }, { transform: "translateX(-7px)" }, { transform: "translateX(7px)" }, { transform: "translateX(-5px)" }, { opacity: 0, transform: "translateX(-60px)" }];
  const anim = fx(row, out, { duration: yes ? 300 : 460, easing: "ease-in", fill: "forwards" });
  const done = () => { leaving.value = new Set([...leaving.value, q.token]); api("answer", { token: q.token, yes }).catch(() => {}); };
  if (anim) anim.onfinish = done; else done();
}
const lastTurn = computed(() => jarvis.turns[jarvis.turns.length - 1]);
const name = computed(() => jarvis.userName || "there");

// ---------- leader lines: side panels into the core and into WAITING ON YOU ----------
const deck = ref(null);
const leaders = ref({ paths: [], drops: [], drawn: false });
// [panel key, label, where it ends: an angle on the core's ring (0° = right, 90° = down) or "waiting", side]
const LEADS = [["today", "TODAY", 212, -1], ["day", "YOUR DAY", 172, -1], ["pulse", "PULSE", "waiting", -1],
               ["speed", "SPEED", 328, 1], ["parts", "PARTS", 8, 1], ["activity", "ACTIVITY", "waiting", 1]];
function drawLeaders() {
  const box = deck.value, core = box?.querySelector(".core");
  if (!box || !core || getComputedStyle(box).gridTemplateColumns.split(" ").length !== 3) { leaders.value = { paths: [], drops: [], drawn: false }; return; }
  // 1. where the core and WAITING ON YOU are, in the deck's own coordinates
  // the boxes are measured on screen, but the lines are drawn inside the zoomed deck (D257): k turns one into the other
  const o = box.getBoundingClientRect(), k = o.width / box.offsetWidth || 1;
  const local = (el) => {
    const r = el.getBoundingClientRect();
    return { left: (r.left - o.left) / k, top: (r.top - o.top) / k, right: (r.right - o.left) / k, bottom: (r.bottom - o.top) / k,
             width: r.width / k, height: r.height / k };
  };
  const a = local(core);
  const cx = a.left + a.width / 2, cy = a.top + a.height / 2, R = (a.width / 2) * 0.95;
  const wEl = box.querySelector('[data-k="waiting"]');
  const wait = wEl && local(wEl);
  // 2. one line per side panel: out of its inner edge, along, then a 45° run onto its end point
  const paths = [];
  LEADS.forEach(([key, label, to, side], i) => {
    const el = box.querySelector(`[data-k="${key}"]`);
    if (!el || (to === "waiting" && !wait)) return;
    const r = local(el);
    const sx = side < 0 ? r.right : r.left;
    let sy = r.top + Math.min(90, r.height / 2), tx, ty;
    if (to === "waiting") {
      // into the side of WAITING ON YOU, below its header
      tx = side < 0 ? wait.left : wait.right;
      ty = Math.min(Math.max(sy, wait.top + 56), wait.bottom - 24);
      sy = Math.min(Math.max(sy, r.top + 18), r.bottom - 18);
    } else {
      const t = (to * Math.PI) / 180;
      tx = cx + R * Math.cos(t); ty = cy + R * Math.sin(t);
      // leave the panel a little above or below the point it meets, so the line is a long straight run (with its
      // label) and a short 45° step onto the ring
      sy = Math.min(Math.max(ty + (ty < cy ? -36 : 36), r.top + 18), r.bottom - 18);
      if (wait && sy > wait.top - 28) sy = Math.max(r.top + 18, wait.top - 28); // keep the label clear of the middle panel
    }
    let ex = tx + (side < 0 ? -1 : 1) * Math.abs(ty - sy);
    if (side < 0 ? ex < sx : ex > sx) ex = sx;
    // a label only where its straight run is long enough to hold it (about 6.6 px a letter at 11 px mono, and a margin)
    if (Math.abs(ex - sx) < label.length * 6.6 + 20) label = "";
    paths.push({ k: key, label, points: `${sx},${sy} ${ex},${sy} ${tx},${ty}`, sx, sy, tx, ty, lx: sx - side * 14, ly: sy - 8,
                 anchor: side < 0 ? "start" : "end", delay: { transitionDelay: `${400 + i * 40}ms, 0s, 0s` },
                 later: { transitionDelay: `${1100 + i * 40}ms, 0s` } });
  });
  // 3. three short lines from the bottom of the ring into the top of WAITING ON YOU: out to the left, straight, out to the right
  const drops = !wait ? [] : [[112, -1], [90, 0], [68, 1]].map(([deg, lean], i) => {
    const t = (deg * Math.PI) / 180, x = cx + R * Math.cos(t), y = cy + R * Math.sin(t);
    const fall = Math.max(0, wait.top - y);
    return { x, y, points: `${x},${y} ${x + lean * fall},${wait.top}`, delay: { transitionDelay: `${700 + i * 60}ms, 0s, 0s` },
             later: { transitionDelay: `${1300 + i * 60}ms, 0s` } };
  });
  leaders.value = { paths, drops, drawn: leaders.value.drawn };
  if (!leaders.value.drawn) setTimeout(() => (leaders.value = { ...leaders.value, drawn: true }), 300);
}
let sizes = null, firstDraw = 0;
onMounted(async () => {
  await nextTick();
  firstDraw = setTimeout(drawLeaders, 950); // after the panels have risen into place
  sizes = new ResizeObserver(drawLeaders);
  sizes.observe(deck.value);
  enter([...deck.value.querySelectorAll(".row, .ap")].slice(0, 30), { step: 25, start: 400 });
});
onUnmounted(() => { clearTimeout(firstDraw); sizes?.disconnect(); });
</script>

<template>
  <div class="room"><div ref="deck" class="deck">
    <svg class="leaders" :class="{ drawn: leaders.drawn }" aria-hidden="true">
      <template v-for="p in leaders.paths" :key="p.k">
        <polyline class="ld" :class="{ hl: hover.key === p.k }" :points="p.points" pathLength="1" :style="p.delay" />
        <rect class="ldq" :class="{ hl: hover.key === p.k }" :x="p.tx - 3" :y="p.ty - 3" width="6" height="6" :style="p.later" />
        <rect class="ldq" :class="{ hl: hover.key === p.k }" :x="p.sx - 3" :y="p.sy - 3" width="6" height="6" :style="p.later" />
        <text class="ldt" :class="{ hl: hover.key === p.k }" :x="p.lx" :y="p.ly" :text-anchor="p.anchor">{{ p.label }}</text>
      </template>
      <template v-for="(d, i) in leaders.drops" :key="'drop' + i">
        <polyline class="ld" :class="{ hl: hover.key === 'waiting' }" :points="d.points" pathLength="1" :style="d.delay" />
        <rect class="ldq" :class="{ hl: hover.key === 'waiting' }" :x="d.x - 3" :y="d.y - 3" width="6" height="6" :style="d.later" />
      </template>
    </svg>

    <!-- ---------- left ---------- -->
    <div class="col">
      <Panel title="TODAY" :tag="`${todays.length} TURNS`" k="today" data-k="today" :delay="300">
        <div class="stack">
          <div class="pair"><div class="kv"><span class="lbl">Turns</span><span class="n22"><Count :value="todays.length" /></span></div>
            <div class="kv"><span class="lbl">Actions done</span><span class="n22"><Count :value="actions" /></span></div></div>
          <div class="line"><div class="hz"><span class="nm">Heard on this {{ $pc }}</span>
            <span class="m11 push"><Count :value="heard.pct" after="%" /></span><span class="m10">{{ heard.local }} here · {{ heard.cloud }} cloud</span></div>
            <Meter :pct="heard.pct || 0" /></div>
          <div class="line"><span class="lbl">Turns by hour</span>
            <div class="hours"><span v-for="h in hours" :key="h.h" class="hbar" :class="{ now: h.h === nowHour, none: !h.n }" :style="h.height"
                                    :title="`${String(h.h).padStart(2, '0')}:00 · ${h.n}`"></span></div>
            <div class="hz m10 spread"><span>00:00</span><span>12:00</span><span>23:00</span></div></div>
        </div>
      </Panel>
      <Panel title="YOUR DAY" :tag="limitTag" :warn="!!day?.reached" k="day" data-k="day" :delay="380">
        <p v-if="!day" class="note">The day watcher hasn't reported yet.</p>
        <div v-else class="stack">
          <div class="trio"><div class="kv"><span class="lbl">Work</span><span class="m11 big2">{{ hm(day.work_s) }}</span></div>
            <div class="kv"><span class="lbl">Study</span><span class="m11 big2">{{ hm(day.study_s) }}</span></div>
            <div class="kv"><span class="lbl">Other</span><span class="m11 big2">{{ hm(day.other_s) }}</span></div></div>
          <div class="line"><div class="hz"><span class="nm">Work limit</span><span class="m10 push">{{ limitWords }}</span></div>
            <Meter :pct="limitPct" :warn-at="28" /></div>
          <div v-if="week.length" class="week" @click="emit('go', 'settings/day')">
            <div v-for="d in week" :key="d.key" class="wcol"><span class="wbar"><i class="study" :style="d.study"></i><i class="work" :style="d.work"></i></span>
              <span class="m10">{{ d.short }}</span></div>
          </div>
        </div>
      </Panel>
      <Panel title="PULSE" :tag="jarvis.live ? 'LIVE' : 'OFFLINE'" :warn="!jarvis.live" k="pulse" data-k="pulse" :delay="460">
        <div class="stack">
          <div class="hz mid-y"><span class="n30"><Count :value="hours[nowHour].n" /></span><span class="lbl">Turns this hour</span>
            <svg class="ecg" :class="{ still: !jarvis.live }" viewBox="0 0 200 40" preserveAspectRatio="none" aria-hidden="true"><g class="trace"><path :d="ECG" /></g></svg></div>
          <div class="quad">
            <div v-for="[label, key] in [['Heard', 'heard'], ['Decided', 'decided'], ['First words', 'first_words'], ['Total', 'total']]" :key="key" class="kv">
              <span class="lbl">{{ label }}</span><span class="m11"><Count :value="stage(todays, key) || null" after=" ms" /></span></div>
          </div>
          <div class="hz m10 gap14"><span>MEDIANS TODAY</span><span>{{ jarvis.turns.length }} TURNS KEPT</span></div>
        </div>
      </Panel>
    </div>

    <!-- ---------- middle ---------- -->
    <div class="mid">
      <div class="greet"><b>{{ greeting() }}, <em>{{ name }}.</em></b>
        <span>{{ todays.length }} turns today, {{ actions }} actions done.
          <strong v-if="questions.length">{{ questions.length }} {{ questions.length === 1 ? "needs" : "need" }} your OK.</strong>
          <template v-else>Nothing needs you right now.</template></span></div>
      <Core :status="jarvis.status" :level="jarvis.level" label="Systems" :value="`${partsReady} / ${parts.length}`"
            :sub="live || coreSub" :ring="ring" :parts="parts" @talk="api('talk', { action: 'toggle' }).catch(() => {})" />
      <Panel title="WAITING ON YOU" :tag="`${questions.length} PENDING`" :warn="questions.length > 0" k="waiting" data-k="waiting" :delay="540">
        <div v-for="q in questions" :key="q.token" class="ap">
          <span class="m11">SAFETY</span><span class="s13 ap-t">{{ q.question }}</span>
          <button class="btn no" type="button" @click="answer(q, false, $event)">Deny</button>
          <button class="btn go" type="button" @click="answer(q, true, $event)">Approve</button>
        </div>
        <template v-if="!questions.length">
          <div v-if="lastTurn" class="lastx">
            <span class="m10">YOU · {{ clock(lastTurn.at) }}</span><span class="s13">{{ lastTurn.text }}</span>
            <span class="m10">{{ $name.toUpperCase() }}</span><span class="s13 dim">{{ lastTurn.reply || "…" }}</span>
          </div>
          <p class="note">Nothing waiting. Risky actions ask here, by voice, or on the phone.</p>
        </template>
        <div class="hz spread foot2"><span class="m10">Say "yes" or "no" to answer by voice</span>
          <a class="lnk" href="#/safety" @click.prevent="emit('go', 'safety')">OPEN SAFETY</a></div>
      </Panel>
    </div>

    <!-- ---------- right ---------- -->
    <div class="col">
      <Panel title="REPLY SPEED" :tag="speedTag" k="speed" data-k="speed" :delay="340">
        <div class="stack">
          <div class="hz"><span class="n30"><Count :value="firstWords" /></span><span class="m10">MS</span>
            <span v-if="change !== null" class="m11 push" :class="change <= 0 ? 'ok-t' : 'warn-t'">{{ change <= 0 ? "−" : "+" }}{{ Math.abs(change) }} ms vs yesterday</span>
          </div>
          <div class="hz"><span class="lbl">Median time to first words today</span></div>
          <div v-if="spark" class="spark" @mousemove="sparkMove" @mouseleave="sparkAt = null">
            <svg viewBox="0 0 200 60" preserveAspectRatio="none" aria-hidden="true">
              <line x1="0" y1="59.5" x2="200" y2="59.5" class="base" vector-effect="non-scaling-stroke" />
              <path :d="spark.area" class="area" /><path :d="spark.line" class="lineP" vector-effect="non-scaling-stroke" />
              <line v-if="sparkAt" :x1="sparkAt.x" :x2="sparkAt.x" y1="0" y2="60" class="cross" vector-effect="non-scaling-stroke" />
            </svg>
            <span v-if="sparkAt" class="tip" :style="sparkAt.left">REPLY {{ sparkAt.i + 1 }}  {{ Math.round(last20[sparkAt.i]) }} MS</span>
          </div>
          <p v-else class="note">A few more replies and the line shows here.</p>
          <div class="quad three"><div v-for="[label, key] in [['Heard', 'heard'], ['Decided', 'decided'], ['Total', 'total']]" :key="key" class="kv">
            <span class="lbl">{{ label }}</span><span class="m11"><Count :value="stage(jarvis.turns.slice(-20), key) || null" after=" ms" /></span></div></div>
        </div>
      </Panel>
      <Panel title="PARTS" :tag="`${partsReady} / ${parts.length} READY`" k="parts" data-k="parts" :delay="420">
        <div v-for="p in parts" :key="p.name" class="row rs"><span class="m11">{{ p.name }}</span><span class="ell s13 dim">{{ p.role }}</span>
          <span class="st" :class="p.state">{{ p.word }}</span></div>
      </Panel>
      <Panel title="ACTIVITY" tag="LIVE" k="activity" data-k="activity" :delay="500">
        <TransitionGroup name="list" tag="div">
          <div v-for="(e, i) in activity" :key="e.at + e.decision + i" class="row lg">
            <span class="m10 tab">{{ clock(e.at) }}</span><span class="m10" :class="DECISION[e.decision] || 'mut-t'">{{ e.decision }}</span>
            <span class="ell s13" :title="e.kind">{{ actionTitle(e.kind) }}</span></div>
        </TransitionGroup>
        <p v-if="!activity.length" class="note">Nothing done yet.</p>
      </Panel>
    </div>
  </div></div>
</template>

<style scoped>
/* the room the page has decides the layout (not the screen: the sidebar takes some of it) */
.room { container-type: inline-size; }
.deck { position: relative; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px 28px; align-items: start; }
.col { display: flex; flex-direction: column; gap: 16px; min-width: 0; }
.mid { grid-column: 1 / -1; order: -1; display: flex; flex-direction: column; align-items: center; gap: 10px; min-width: 0; }
.mid > :deep(.pn) { width: 100%; }
/* three columns of equal height: the side panels share their column's height, and in the middle the greeting is at
   the top, WAITING ON YOU at the bottom and the core as large as fits between them */
@container (min-width: 1000px) {
  /* the sides a quarter each (at most 360 px), so the core keeps most of the room */
  .deck { grid-template-columns: minmax(250px, min(25%, 360px)) minmax(0, 1fr) minmax(250px, min(25%, 360px)); align-items: stretch; gap: 18px 32px; }
  .mid { grid-column: auto; order: 0; }
  .col > :deep(.pn) { flex: 1 1 auto; }
  /* the core leaves room on each side for the leader lines' straight runs and their labels */
  .mid :deep(.core) { width: min(calc(100% - 120px), 560px); margin: auto; }
}
.stack { display: flex; flex-direction: column; gap: 12px; }
.line { display: flex; flex-direction: column; gap: 5px; }
.hz { display: flex; align-items: baseline; gap: 8px; min-width: 0; }
.hz.mid-y { align-items: center; }
.push { margin-left: auto; }
.spread { justify-content: space-between; }
.gap14 { gap: 14px; color: var(--second); }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.trio { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.quad { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.quad.three { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.big2 { font-size: 16px; }
.dim { color: var(--second); }
/* turns by hour, and the week */
.hours { display: flex; align-items: flex-end; gap: 2px; height: 46px; margin-top: 6px; }
.hbar { flex: 1; background: var(--signal-dim); transform-origin: bottom; }
.hbar.none { background: var(--grid); }
.hbar.now { background: var(--signal); box-shadow: 0 0 8px var(--signal); }
.week { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; cursor: pointer; }
.wcol { display: flex; flex-direction: column; align-items: center; gap: 4px; }
.wbar { width: 100%; height: 44px; display: flex; flex-direction: column-reverse; background: var(--grid); }
.wbar i { display: block; } .wbar .work { background: var(--signal); } .wbar .study { background: var(--second); }
/* the heartbeat line: it scrolls while Jarvis is live */
.ecg { flex: 1; height: 34px; overflow: hidden; }
.ecg path { fill: none; stroke: var(--signal); stroke-width: 1.25; vector-effect: non-scaling-stroke; filter: var(--glow); }
.ecg .trace { animation: ecg 1.6s linear infinite; }
.ecg.still .trace { animation: none; opacity: 0.4; }
@keyframes ecg { to { transform: translateX(-200px); } }
/* the speed line */
.spark { position: relative; height: 56px; cursor: crosshair; }
.spark svg { width: 100%; height: 100%; display: block; overflow: visible; }
.base { stroke: var(--line); } .area { fill: color-mix(in srgb, var(--signal) 8%, transparent); }
.lineP { fill: none; stroke: var(--signal); stroke-width: 1.25; }
.cross { stroke: var(--signal-hi); stroke-width: 1; }
.tip { position: absolute; top: -4px; transform: translateX(6px); padding: 2px 5px; white-space: pre; pointer-events: none;
       font: 500 11.5px var(--mono); color: var(--void); background: var(--signal-hi); }
/* parts and activity rows */
.rs { display: grid; grid-template-columns: 76px minmax(0, 1fr) auto; gap: 10px; align-items: baseline; padding: 4px 4px; border-bottom: 1px solid var(--grid); }
.lg { display: grid; grid-template-columns: auto 72px minmax(0, 1fr); gap: 10px; align-items: baseline; padding: 5px 0; border-bottom: 1px solid var(--grid); }
/* the greeting */
.greet { display: flex; flex-direction: column; gap: 4px; text-align: center; }
.greet b { font: 500 34px/1.1 var(--ch); letter-spacing: -0.01em; }
.greet em { font-style: normal; color: var(--signal); }
.greet span { font: 400 16px var(--sa); }
.greet strong { font-weight: 500; color: var(--warn); }
/* waiting on you */
.ap { display: grid; grid-template-columns: 62px minmax(0, 1fr) auto auto; gap: 10px; align-items: center; padding: 6px 8px;
      background: color-mix(in srgb, var(--warn) 5%, transparent); }
.ap + .ap { margin-top: 4px; }
.lastx { display: grid; grid-template-columns: 90px minmax(0, 1fr); gap: 4px 10px; margin-bottom: 10px; }
.foot2 { margin-top: 10px; }
.lnk { font: 500 11.5px var(--mono); letter-spacing: 0.06em; color: var(--signal); text-decoration: none; }
.lnk:hover { color: var(--signal-hi); }
/* leader lines: drawn on (dashoffset 1 -> 0), brighter for the panel under the mouse */
.leaders { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; overflow: visible; }
.ld { fill: none; stroke: var(--signal-dim); stroke-width: 1; stroke-dasharray: 1; stroke-dashoffset: 1; transition: stroke-dashoffset 1s var(--arrive), stroke 0.2s, stroke-width 0.2s; }
.ldq { fill: var(--signal); opacity: 0; transition: opacity 0.3s, fill 0.2s; }
.ldt { font: 400 11px var(--mono); letter-spacing: 1px; fill: var(--muted); transition: fill 0.2s; }
.drawn .ld { stroke-dashoffset: 0; } .drawn .ldq { opacity: 1; }
.ld.hl { stroke: var(--signal-hi); stroke-width: 1.5; } .ldq.hl { fill: var(--signal-hi); } .ldt.hl { fill: var(--signal); }
/* phones: one column */
@media (max-width: 760px) {
  .deck { grid-template-columns: minmax(0, 1fr); }
  .greet b { font-size: 28px; }
  .ap { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ap > .m11, .ap > .ap-t { grid-column: 1 / -1; }
}
@media (prefers-reduced-motion: reduce) { .ecg .trace { animation: none; } }
</style>
