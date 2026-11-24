<!-- Tasks & diagnostics (v1.26): the background tasks (research, backups) with how far they got and a Cancel button,
     and the last "why is my PC slow?" report with Check now (read only: a fix is always a separate, asked action). -->
<script setup>
import { onMounted, onUnmounted, ref } from "vue";
import Icon from "../components/Icon.vue";
import { api, when } from "../jarvis.js";

const list = ref([]);
const report = ref({});
const checking = ref(false);
let timer = null;

async function loadTasks() {
  list.value = await api("tasks").catch(() => []);
}
async function cancel(t) {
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
      <p class="muted">What Jarvis is doing in the background, and why your PC might be slow.</p></div></div>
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
        <p class="faint small">Say “what's running” or “cancel the research” too.</p>
      </section>
      <section class="card panel">
        <div class="between"><h2>Why is my PC slow?</h2>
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
        <p v-else-if="report.at" class="empty">Nothing is slowing the PC down: CPU, memory, disk, heat and network look fine.</p>
        <p v-else class="faint empty">No check yet. Press Check now, or ask “why is my PC slow?”.</p>
        <template v-if="report.cpu && report.cpu.length">
          <h3>Busiest programs</h3>
          <p class="small mono">CPU: {{ report.cpu.map((p) => `${p[0]} ${p[1]}%`).join(" · ") }}</p>
          <p class="small mono">Memory: {{ (report.memory || []).map((p) => `${p[0]} ${p[1]}%`).join(" · ") }}</p>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped>
.stale { color: var(--amber-ink); }
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.cols { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; align-items: start; }
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 8px; }
.between h2 { margin: 0; }
.rows { display: grid; }
.row { display: grid; grid-template-columns: auto minmax(0, 1fr) auto auto; gap: 10px; align-items: center; padding: 9px 0;
       border-bottom: 1px solid var(--line); font-size: 14px; }
.row.finding { grid-template-columns: auto 1fr; }
.what { display: grid; gap: 2px; min-width: 0; }
.clip { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.led.off { background: var(--led-off); box-shadow: none; }
.small { font-size: 12px; }
.empty { text-align: center; margin: 20px 0; }
h3 { margin: 16px 0 4px; font-size: 14px; }
@media (max-width: 1000px) { .cols { grid-template-columns: 1fr; } }
</style>
