<!-- Timeline: how fast Jarvis hears, decides and answers, turn by turn (like a report page).
     Range switch, four stat cards, a response-time chart, "who answered" donut, and every turn with a
     stage bar (heard -> decided -> first words -> done). Export CSV downloads the visible turns. -->
<script setup>
import { computed, ref } from "vue";
import AreaChart from "../components/AreaChart.vue";
import Donut from "../components/Donut.vue";
import Icon from "../components/Icon.vue";
import PageSlide from "../components/PageSlide.vue";
import Pager from "../components/Pager.vue";
import Seg from "../components/Seg.vue";
import Stat from "../components/Stat.vue";
import { TIER_COLOURS, clock, jarvis, median, paged } from "../jarvis.js";

const range = ref(20);
const RANGES = [{ value: 10, label: "Last 10" }, { value: 20, label: "Last 20" }, { value: 200, label: "All" }];
const turns = computed(() => jarvis.turns.slice(-range.value));
const earlier = computed(() => jarvis.turns.slice(-2 * range.value, -range.value)); // for the change chips

function change(now, before) {
  // Percent change between two medians (null when there is nothing to compare with).
  return before ? Math.round(((now - before) / before) * 100) : null;
}
const stat = (list, key) => median(list.map((t) => t.ms?.[key]));
const heard = computed(() => stat(turns.value, "heard"));
const first = computed(() => stat(turns.value, "first_words"));
const total = computed(() => stat(turns.value, "total"));
const tiers = computed(() => {
  // Who answered each turn: control word, action, placeholder (the brain arrives in v1.12) …
  const counts = {};
  for (const t of turns.value) counts[t.tier || "other"] = (counts[t.tier || "other"] || 0) + 1;
  return Object.entries(counts).sort((a, b) => b[1] - a[1])
    .map(([label, value]) => ({ label, value, color: TIER_COLOURS[label] || "var(--taupe)" }));
});
const newestFirst = computed(() => [...turns.value].reverse());
const turnPages = paged(newestFirst, 10);
const widest = computed(() => Math.max(1, ...turns.value.map((t) => t.ms?.total || 0)));

function exportCsv() {
  // The visible turns as a CSV file (built in the browser; nothing is sent anywhere).
  const rows = [["time", "origin", "kind", "tier", "engine", "heard_ms", "decided_ms", "first_words_ms", "total_ms", "text", "reply"]];
  for (const t of turns.value) {
    rows.push([new Date(t.at * 1000).toISOString(), t.origin, t.kind, t.tier, t.engine, t.ms?.heard, t.ms?.decided,
               t.ms?.first_words, t.ms?.total, t.text, t.reply]);
  }
  const csv = rows.map((r) => r.map((c) => `"${String(c ?? "").replaceAll('"', '""')}"`).join(",")).join("\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  link.download = `jarvis-turns-${new Date().toISOString().slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}
</script>

<template>
  <div class="page">
    <div class="head rise">
      <div><h1>Timeline</h1><p class="muted">How fast Jarvis hears you, decides, and starts answering.</p></div>
      <div class="tools"><Seg v-model="range" :options="RANGES" />
        <button class="btn dark" @click="exportCsv" :disabled="!turns.length"><Icon name="download" :size="16" />Export CSV</button></div>
    </div>

    <div class="stats">
      <Stat class="rise" data-i="1" icon="chat" label="Turns" :value="turns.length" :note="`of ${jarvis.turns.length} saved`" />
      <Stat class="rise" data-i="2" icon="ear" label="Heard after release" :value="heard" unit="ms"
            :delta="change(heard, stat(earlier, 'heard'))" good="down" note="vs earlier turns" />
      <Stat class="rise" data-i="3" icon="wave" label="First words" :value="first" unit="ms"
            :delta="change(first, stat(earlier, 'first_words'))" good="down" note="vs earlier turns" />
      <Stat class="rise" data-i="4" icon="clock" label="Whole turn" :value="total" unit="ms"
            :delta="change(total, stat(earlier, 'total'))" good="down" note="median" />
    </div>

    <div class="row2">
      <section class="card rise" data-i="5">
        <div class="between"><div><h2>Response time per turn</h2><p class="faint small">Hover the chart to compare any turn.</p></div>
          <div class="legend"><span><i class="accent"></i>first words</span><span><i class="choc-dot"></i>heard</span></div></div>
        <AreaChart v-if="turns.length" :height="280" unit=" ms" :labels="turns.map((t) => clock(t.at))"
                   :series="[{ name: 'first words', color: 'var(--accent)', fill: true, values: turns.map((t) => t.ms?.first_words ?? null) },
                             { name: 'heard', color: 'var(--ink)', fill: false, values: turns.map((t) => t.ms?.heard ?? null) }]" />
        <p v-else class="faint empty">No turns yet. Press Super+Z and talk, or type in the bar above.</p>
      </section>
      <section class="card rise" data-i="6">
        <h2>Who answered</h2>
        <Donut v-if="tiers.length" :segments="tiers" :title="String(turns.length)" caption="turns" />
        <p v-else class="faint empty">—</p>
      </section>
    </div>

    <section class="card panel rise" data-i="7">
      <h2>Turns</h2>
      <PageSlide :p="turnPages" :k="range"><TransitionGroup name="list" tag="div" class="turns">
        <div v-for="t in turnPages.shown" :key="t.id" class="turn">
          <span class="faint mono">{{ clock(t.at) }}</span>
          <span class="text"><b>{{ t.text || "…" }}</b><span class="faint"> → {{ t.reply || t.status }}</span></span>
          <span class="chip" :style="{ color: TIER_COLOURS[t.tier] || 'var(--ink-2)' }">{{ t.tier || "—" }}</span>
          <span class="stages inset" :title="`heard ${t.ms?.heard ?? '–'} · decided ${t.ms?.decided ?? '–'} · first words ${t.ms?.first_words ?? '–'} · total ${t.ms?.total} ms`">
            <span class="s heard" :style="{ width: ((t.ms?.heard || 0) / widest) * 100 + '%' }"></span>
            <span class="s speak" :style="{ width: (((t.ms?.first_words || 0) - (t.ms?.heard || t.ms?.decided || 0)) / widest) * 100 + '%' }"></span>
            <span class="s rest" :style="{ width: ((t.ms?.total - (t.ms?.first_words || 0)) / widest) * 100 + '%' }"></span>
          </span>
          <span class="mono ms">{{ Math.round(t.ms?.first_words ?? t.ms?.total ?? 0) }} ms</span>
        </div>
      </TransitionGroup></PageSlide>
      <Pager :p="turnPages" />
    </section>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.tools { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
.stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 18px; }
.row2 { display: grid; grid-template-columns: 2fr 1fr; gap: 18px; }
.between { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.small { font-size: 12px; margin: 0 0 8px; }
.legend { display: flex; gap: 14px; font-size: 12px; color: var(--ink-2); }
.legend i { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; }
.accent { background: var(--accent); } .choc-dot { background: var(--ink); }
.turns { display: grid; }
.turn { display: grid; grid-template-columns: 52px 1fr auto minmax(120px, 220px) 70px; gap: 14px; align-items: center;
        padding: 10px 0; border-bottom: 1px solid var(--line); font-size: 14px; }
.text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.stages { display: flex; height: 10px; border-radius: 99px; overflow: hidden; padding: 0; }
.s { height: 100%; transition: width 0.9s var(--ease); }
.s.heard { background: var(--ink-2); } .s.speak { background: var(--coral); } .s.rest { background: var(--mint); }
.ms { text-align: right; font-size: 12px; }
.empty { text-align: center; margin: 40px 0; }
@media (max-width: 1000px) { .stats { grid-template-columns: 1fr 1fr; } .row2 { grid-template-columns: 1fr; } }
@media (max-width: 640px) { .turn { grid-template-columns: 44px 1fr 64px; } .turn .chip, .turn .stages { display: none; } }
</style>
