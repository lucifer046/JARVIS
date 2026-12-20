<!-- The HUD (v1.29, D72, D242): Jarvis full screen, for a second screen or a glance from across the room. The arc
     reactor large in the middle with the state and the live words; tiles around it: the time, today's work and
     study, focus, the next deadline, battery, CPU and memory, the music, the last exchange. No top bar or tab bar
     (App.vue shows this page alone); Esc or the corner button goes back to the Overview. The numbers come from the
     panel's and the phone card's own commands (`panel`, `pc_status`), asked every REFRESH_MS while it is open. -->
<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue";
import Icon from "../components/Icon.vue";
import Orb from "../components/Orb.vue";
import { STATE_WORDS, api, jarvis } from "../jarvis.js";

const emit = defineEmits(["go"]);
const REFRESH_MS = 10000;
const panel = ref({});
const pc = ref({});
const now = ref(new Date());
let refresher = 0;
let ticker = 0;

async function refresh() {
  panel.value = await api("panel").catch(() => ({}));
  pc.value = await api("pc_status").catch(() => ({}));
}
const leave = (event) => { if (event.key === "Escape") emit("go", "home"); };
onMounted(() => {
  refresh();
  refresher = setInterval(refresh, REFRESH_MS);
  ticker = setInterval(() => (now.value = new Date()), 1000);
  window.addEventListener("keydown", leave);
});
onUnmounted(() => {
  clearInterval(refresher);
  clearInterval(ticker);
  window.removeEventListener("keydown", leave);
});

// "2 h 05 m" from seconds (today's numbers are seconds)
const hm = (s) => (s ? `${Math.floor(s / 3600)} h ${String(Math.floor((s % 3600) / 60)).padStart(2, "0")} m` : "0 m");
const time = computed(() => now.value.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }));
const date = computed(() => now.value.toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" }));
const words = computed(() => jarvis.status === "listening" ? jarvis.partial || "Listening…"
  : jarvis.status === "speaking" ? jarvis.caption : STATE_WORDS[jarvis.status] || jarvis.status);
const lastTurn = computed(() => jarvis.turns[jarvis.turns.length - 1]);
const focusLeft = computed(() => {
  const end = panel.value.focus_until;
  return end ? Math.max(0, Math.round((end * 1000 - now.value) / 60000)) : 0;
});
// F502: the call Jarvis thinks you are in, so it is clear why it is quiet ("In a call on Meet since 22:19")
const callLine = computed(() => panel.value.call
  ? `In a call on ${panel.value.call.with} since ${new Date(panel.value.call.since * 1000).toTimeString().slice(0, 5)}` : "");
const studyGoal = computed(() => panel.value.study ? `of ${hm(panel.value.study.goal_s)} by ${panel.value.study.by}` : "");
</script>

<template>
  <div class="hud">
    <button class="back btn small" @click="emit('go', 'home')" aria-label="Back to the Overview">
      <Icon name="left" :size="14" />Overview</button>
    <div class="tiles left">
      <section class="card tile"><span class="label">Time</span><b class="huge mono">{{ time }}</b><span class="faint">{{ date }}</span></section>
      <section class="card tile"><span class="label">Work today</span><b class="big">{{ hm(panel.day?.work_s) }}</b>
        <span class="faint" v-if="panel.day?.limit_s">limit {{ hm(panel.day.limit_s) }}</span></section>
      <section class="card tile"><span class="label">Study today</span><b class="big">{{ hm(panel.day?.study_s) }}</b>
        <span class="faint">{{ studyGoal }}</span></section>
    </div>
    <div class="centre">
      <Orb :status="jarvis.status" :level="jarvis.level" :size="260" />
      <p class="state">{{ words }}</p>
      <p class="last faint" v-if="lastTurn?.reply">“{{ lastTurn.reply }}”</p>
    </div>
    <div class="tiles right">
      <section class="card tile"><span class="label">Focus</span>
        <b class="big">{{ focusLeft ? `${focusLeft} min left` : "Off" }}</b>
        <span class="faint" v-if="panel.held">{{ panel.held }} held for you</span>
        <span class="faint" v-if="callLine">{{ callLine }}</span></section>
      <section class="card tile"><span class="label">Next deadline</span>
        <b class="mid">{{ panel.next?.text || "Nothing in the next 7 days" }}</b></section>
      <section class="card tile"><span class="label">This {{ $pc }}</span>
        <div class="meters">
          <span v-if="pc.battery != null">Battery <b>{{ pc.battery }}%</b>{{ pc.charging ? " ⚡" : "" }}</span>
          <span>CPU <b>{{ pc.cpu ?? "–" }}%</b></span><span>Memory <b>{{ pc.memory ?? "–" }}%</b></span>
          <span v-if="pc.heat != null">Heat <b>{{ pc.heat }}°C</b></span>
        </div>
        <span class="faint clip" v-if="pc.playing">♪ {{ pc.playing }}</span></section>
    </div>
  </div>
</template>

<style scoped>
.hud { position: fixed; inset: 0; background: linear-gradient(180deg, var(--page-a), var(--page-b)); color: var(--ink);
       display: grid;
       grid-template-columns: minmax(220px, 1fr) minmax(300px, 1.4fr) minmax(220px, 1fr); gap: 32px;
       align-items: center; padding: 48px; overflow: auto; }
.back { position: absolute; top: 16px; left: 16px; }
.tiles { display: grid; gap: 18px; }
.tile { display: grid; gap: 4px; padding: 18px 20px; min-width: 0; }  /* .card: the theme's raised surface */
.label { font-size: 12px; letter-spacing: 0.02em; color: var(--ink-2); }
.huge { font-size: 44px; line-height: 1.1; }
.big { font-size: 26px; }
.mid { font-size: 16px; }
.centre { display: grid; justify-items: center; gap: 14px; text-align: center; min-width: 0; }
.state { font-size: 22px; font-weight: 600; margin: 0; max-width: 32ch; }
.last { font-size: 14px; max-width: 46ch; margin: 0; display: -webkit-box; -webkit-line-clamp: 3; line-clamp: 3;
        -webkit-box-orient: vertical; overflow: hidden; }
.meters { display: flex; flex-wrap: wrap; gap: 6px 14px; font-size: 14px; }
.clip { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.faint { font-size: 13px; }
@media (max-width: 1000px) {
  .hud { grid-template-columns: 1fr; padding: 64px 16px 24px; }
  .centre { order: -1; }
}
</style>
