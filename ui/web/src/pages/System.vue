<!-- Tasks & diagnostics (v1.26): the background tasks (research, backups) with how far they got and a Cancel button,
     and the last "why is my PC slow?" report with Check now (read only: a fix is always a separate, asked action). -->
<script setup>
import { onMounted, onUnmounted, ref } from "vue";
import Icon from "../components/Icon.vue";
import { confirm } from "../components/Confirm.vue"; // D262: ask before removing
import { api, when } from "../jarvis.js";

const list = ref([]);
const report = ref({});
const checking = ref(false);
let timer = null;

async function loadTasks() {
  list.value = await api("tasks").catch(() => []);
}
async function cancel(t) {
  if (!(await confirm({ title: "Cancel this task?", text: `“${t.title}” stops now; what it found so far is kept.`,
                        yes: "Cancel task", no: "Keep running" }))) return;
  await api("task_cancel", { id: t.id }).catch(() => {});
  loadTasks();
}
async function loadReport(run = false) {
  checking.value = run;
  report.value = await api("diagnosis", { run }).catch(() => ({}));
  checking.value = false;
}
onMounted(() => {
  loadTasks();
  loadReport();
  timer = setInterval(loadTasks, 3000); // a running task's progress moves while you watch
});
onUnmounted(() => clearInterval(timer));
</script>

<template>
  <div class="page">
    <div class="head"><div><h1>Tasks &amp; diagnostics</h1>
      <p class="muted">What {{ $name }} is doing in the background, and why your {{ $pc }} might be slow.</p></div></div>
    <div class="cols">
      <section class="card panel">
        <h2>Background tasks</h2>
        <div class="rows">
          <div v-for="t in list" :key="t.id" class="row">
            <i class="led" :class="{ off: t.status !== 'running' }"></i>
            <div class="what"><b class="clip">{{ t.title }}</b>
              <span class="faint small clip">{{ t.progress || t.status }} · {{ when(t.started) }}</span></div>
            <span class="chip" :class="{ up: t.status === 'done', down: t.status === 'failed', warn: t.status === 'cancelled' || t.status === 'interrupted' }">{{ t.status }}</span>
            <button v-if="t.status === 'running'" class="btn small" @click="cancel(t)" :aria-label="`Cancel ${t.title}`">
              <Icon name="stop" :size="14" />Cancel</button>
          </div>
        </div>
        <p v-if="!list.length" class="faint empty">Nothing has run yet. Research and backups show up here.</p>
        <span v-else class="faint small sum">{{ list.filter((t) => t.status === "running").length }} running ·
          {{ list.filter((t) => t.status === "done").length }} done · {{ list.length }} in all</span>
        <p class="faint small">Say “what's running” or “cancel the research” too.</p>
      </section>
      <section class="card panel">
        <div class="between"><h2>Why is my {{ $pc }} slow?</h2>
          <button class="btn small" @click="loadReport(true)" :disabled="checking"><Icon name="cpu" :size="14" />
            {{ checking ? "Checking…" : "Check now" }}</button></div>
        <!-- F162: a check older than a day says so (an old "all fine" can mislead) -->
        <p v-if="report.at" class="faint small">Checked {{ when(report.at) }}<span v-if="Date.now() / 1000 - report.at > 86400"
           class="stale"> · over a day ago: press Check now for today's picture</span></p>
        <div class="rows" v-if="report.findings && report.findings.length">
          <div v-for="(f, i) in report.findings" :key="i" class="row finding">
            <span class="chip" :class="f.weight >= 60 ? 'down' : 'warn'">{{ f.weight >= 60 ? "main" : "minor" }}</span>
            <div class="what"><b>{{ f.problem }}</b><span class="faint small">{{ f.fix }}</span></div>
          </div>
        </div>
        <p v-else-if="report.at" class="empty">Nothing is slowing the {{ $pc }} down: CPU, memory, disk, heat and network look fine.</p>
        <p v-else class="faint empty">No check yet. Press Check now, or ask “why is my {{ $pc }} slow?”.</p>
        <!-- the busiest programs, as bars (D257: they were two lines of text) -->
        <div v-if="report.cpu && report.cpu.length" class="busy">
          <div v-for="[label, list] in [['CPU', report.cpu], ['Memory', report.memory || []]]" :key="label">
            <h3>Busiest · {{ label }}</h3>
            <div v-for="p in list" :key="p[0]" class="prog"><span class="mono clip">{{ p[0] }}</span><span class="mono faint">{{ p[1] }}%</span>
              <span class="bar"><i :style="{ width: `${Math.min(100, p[1])}%` }"></i></span></div>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.stale { color: var(--amber-ink); }
.sum { margin-top: 10px; }
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
/* paired cards are as tall as each other (D257) */
.cols { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; align-items: stretch; }
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 8px; }
.between h2 { margin: 0; }
.rows { display: grid; }
/* fixed columns for the tag and the button, so each row's tag sits in the same place with or without Cancel */
.row { display: grid; grid-template-columns: auto minmax(0, 1fr) 110px 96px; gap: 10px; align-items: center; padding: 9px 0;
       border-bottom: 1px solid var(--line); font-size: 14px; }
.row.finding { grid-template-columns: 64px 1fr; }
.row .chip { justify-self: start; }
.busy { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-top: 4px; }
.prog { display: grid; grid-template-columns: minmax(0, 1fr) 44px; gap: 4px 10px; align-items: center; font-size: 13.5px; margin-top: 8px; }
.bar { grid-column: 1 / -1; height: 4px; background: var(--grid); }
.bar i { display: block; height: 100%; background: var(--signal); }
.what { display: grid; gap: 2px; min-width: 0; }
.clip { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.led.off { background: var(--led-off); box-shadow: none; }
.small { font-size: 12px; }
.empty { text-align: center; margin: 20px 0; }
h3 { margin: 16px 0 4px; font-size: 14px; }
@media (max-width: 1000px) { .cols { grid-template-columns: 1fr; } }
</style>
