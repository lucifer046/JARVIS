<!-- DayCard: "Your day" on Overview (D213, taken from the phone's PC page, D206 and D207 §4.6): one card with a
     Today | Week switch.
     Today: three number tiles (work, study, other, each with its colour dot) and the work limit as one bar with
     "2h 10m left of 3h" / "Time is up · 20m over" / "Work limit off" under it (a click opens Settings → Day).
     Week: a column per day (work under study, on the week's own scale, today on the right); a click on a column
     shows that day's numbers under the chart; the week's totals below.
     Reads jarvis.day (the day watcher's numbers, live every 30 s). Opens on Today; remembers the choice while the
     page is open (not saved). -->
<script setup>
import { computed, ref } from "vue";
import Seg from "./Seg.vue";
import { jarvis, ui } from "../jarvis.js";

const emit = defineEmits(["go"]);
const view = ref("today");
const VIEWS = [{ value: "today", label: "Today" }, { value: "week", label: "Week" }];

const hm = (s) => {
  // 7800 -> "2h 10m" (short, so nothing wraps; the phone's form)
  const minutes = Math.floor((s || 0) / 60);
  if (minutes < 60) return `${minutes}m`;
  return minutes % 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${Math.floor(minutes / 60)}h`;
};
const d = computed(() => jarvis.day);

// ---------- Today: the work limit bar and its words ----------
const limitWords = computed(() => {
  if (!d.value?.on) return "Work limit off";
  const left = d.value.limit_s - d.value.work_s;
  return d.value.reached || left <= 0 ? `Time is up · ${hm(-left)} over` : `${hm(left)} left of ${hm(d.value.limit_s)}`;
});
const limitFill = computed(() => d.value?.on ? Math.min(100, (d.value.work_s / Math.max(1, d.value.limit_s)) * 100) : 0);

// ---------- Week: seven columns, oldest left, today right ----------
const week = computed(() => {
  const days = d.value?.week || []; // oldest first, today last
  const top = Math.max(1, ...days.map((x) => x.work_s + x.study_s));
  return days.map((x, i) => ({ ...x, short: i === days.length - 1 ? "Today" : String(x.day || "").slice(0, 3),
                               work: (x.work_s / top) * 100, study: (x.study_s / top) * 100 }));
});
const picked = ref(-1); // -1 = today (the last column)
const shownDay = computed(() => week.value[picked.value < 0 ? week.value.length - 1 : picked.value]);
const totals = computed(() => week.value.reduce((t, x) => ({ work: t.work + x.work_s, study: t.study + x.study_s }),
                                                { work: 0, study: 0 }));
const openLimit = () => { ui.settingsTab = "day"; emit("go", "settings"); };
</script>

<template>
  <section class="card day">
    <div class="row between"><h2>Your day</h2><Seg v-model="view" :options="VIEWS" /></div>
    <p v-if="!d" class="faint small">The day's numbers arrive within half a minute.</p>

    <template v-else-if="view === 'today'">
      <div class="tiles">
        <div v-for="part in [['Work', d.work_s, 'work'], ['Study', d.study_s, 'study'], ['Other', d.other_s, 'other']]"
             :key="part[0]" class="tile inset">
          <span class="small muted"><i class="dot" :class="part[2]"></i>{{ part[0] }}</span>
          <b class="num">{{ hm(part[1]) }}</b>
        </div>
      </div>
      <div class="limit">
        <div class="track inset"><i :class="{ over: d.reached }" :style="{ width: limitFill + '%' }"></i></div>
        <button class="link small" :class="{ warn: d.reached }" @click="openLimit">{{ limitWords }}</button>
      </div>
    </template>

    <template v-else>
      <div class="chart inset">
        <button v-for="(x, i) in week" :key="x.date" class="col" :title="x.date"
                :class="{ on: shownDay === x }" @click="picked = i === week.length - 1 ? -1 : i">
          <span class="bar"><i class="study" :style="{ height: x.study + '%' }"></i><i class="work" :style="{ height: x.work + '%' }"></i></span>
          <span>{{ x.short }}</span>
        </button>
      </div>
      <div v-if="shownDay" class="picked small"><b>{{ shownDay.short === "Today" ? "Today" : shownDay.day }}</b>
        <span><i class="dot work"></i>{{ hm(shownDay.work_s) }} work</span>
        <span><i class="dot study"></i>{{ hm(shownDay.study_s) }} study</span></div>
      <div class="faint small">This week: {{ hm(totals.work) }} work, {{ hm(totals.study) }} study</div>
    </template>
  </section>
</template>

<style scoped>
.day { display: grid; gap: 14px; align-content: start; }
.row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.between { justify-content: space-between; }
.row h2 { margin: 0; }
.small { font-size: 12px; }
.num { font-variant-numeric: tabular-nums; }
.tiles { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
.tile { display: grid; gap: 6px; padding: 14px 16px; }
.tile span { display: flex; align-items: center; gap: 7px; }
.tile b { font-size: 24px; font-weight: 600; letter-spacing: -0.02em; }
.dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--taupe); margin-right: 2px; }
.dot.work { background: var(--led); }
.dot.study { background: var(--reactor); }
.limit { display: grid; gap: 6px; }
.track { height: 10px; border-radius: 99px; overflow: hidden; }
.track i { display: block; height: 100%; border-radius: 99px; background: var(--led); transition: width 700ms var(--ease); }
.track i.over { background: var(--coral); }
.link { justify-self: start; border: 0; background: none; padding: 0; cursor: pointer; color: var(--ink-2); }
.link:hover { color: var(--ink); }
.link.warn { color: var(--coral); font-weight: 600; }
/* the week: seven columns, work (LED colour) under study (reactor colour); bars grow smoothly to new values */
.chart { display: flex; align-items: flex-end; justify-content: space-between; gap: 6px; height: 170px; padding: 14px 18px 10px; }
.col { flex: 1; height: 100%; display: flex; flex-direction: column; align-items: center; gap: 6px; border: 0; background: none;
       cursor: pointer; font-size: 11px; color: var(--ink-3); padding: 0; transition: color var(--mid); }
.col:hover { color: var(--ink-2); }
.col.on { color: var(--ink); font-weight: 700; }
.bar { flex: 1; width: 18px; display: flex; flex-direction: column; justify-content: flex-end; border-radius: 5px; overflow: hidden; }
.bar i { display: block; transition: height 700ms var(--ease); }
.bar .work { background: var(--led); }
.bar .study { background: var(--reactor); }
.picked { display: flex; gap: 14px; flex-wrap: wrap; align-items: center; color: var(--ink-2); }
.picked b { color: var(--ink); }
@media (prefers-reduced-motion: reduce) { .track i, .bar i { transition: none; } }
</style>
