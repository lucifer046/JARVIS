<!-- About and updates (v1.29, D242; updates D238): its updates (the state from the last check, Check now, the changes
     of a ready version with Update now, the "look for updates" switch, the runs so far and Undo the last update) and
     this install (version, where the code and your data are, the voice model). Installing and undoing go
     through the safety gate (the `do` command), so the level you chose decides whether Jarvis asks first. -->
<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import Icon from "../components/Icon.vue";
import Seg from "../components/Seg.vue";
import { api, update, when } from "../jarvis.js";

const about = ref({});
const data = reactive({ status: {}, runs: [] });
const checking = ref(false);
const note = ref("");
const autoCheck = ref(true);
const ON_OFF = [{ value: true, label: "On" }, { value: false, label: "Off" }];
const VOICES = { supertonic: "Supertonic 3 (Hindi and English)", phonon: "Phonon 31M (English, lighter)",
                 none: "none installed" };
const RESULTS = { updated: "up", undone: "warn", "rolled back": "down" };

async function load(check = false) {
  checking.value = check;
  Object.assign(data, await api("updates", { check }).catch(() => ({ status: { why: "Jarvis didn't answer" } })));
  update.status = data.status; // D244: the top bar's Install update and the rail's key follow this check
  checking.value = false;
}
onMounted(async () => {
  about.value = await api("about").catch(() => ({}));
  const all = await api("settings").catch(() => ({}));
  autoCheck.value = all.settings?.updates?.check !== false;
  load();
});
const ready = computed(() => data.status.ok && data.status.behind > 0);
const undoable = computed(() => data.runs[0]?.result === "updated");
async function run(kind) {
  // Update now (v1.40): the click is the yes, Jarvis installs and restarts by itself (update_install). Undo still goes
  // through `do`: at "ask" or "task" Jarvis asks first (the question shows in the top bar)
  note.value = kind === "jarvis.update" ? "Installing…" : "Asked Jarvis…";
  const result = await (kind === "jarvis.update" ? api("update_install") : api("do", { kind, args: {} }))
    .catch((error) => ({ message: String(error.message || error) }));
  note.value = result?.message || "";
}
async function setAuto(value) {
  autoCheck.value = value;
  await api("set", { key: "updates.check", value }).catch(() => {});
}
</script>

<template>
  <div class="page">
    <div class="head"><div><h1>About {{ $name }}</h1>
      <p class="muted">Version {{ about.version || "…" }}. Updates come from GitHub; {{ $name }} asks before installing one.</p>
    </div></div>
    <div class="cols">
      <section class="card panel">
        <div class="between"><h2>Updates</h2>
          <button class="btn small" @click="load(true)" :disabled="checking"><Icon name="download" :size="14" />
            {{ checking ? "Checking…" : "Check now" }}</button></div>
        <p v-if="data.status.checked" class="faint small">Checked {{ when(data.status.checked) }}</p>
        <template v-if="ready">
          <p class="big">Version {{ data.status.new_version || "new" }} is ready
            <span class="chip up">{{ data.status.count || data.status.behind }} change{{ (data.status.count || data.status.behind) === 1 ? "" : "s" }}</span></p>
          <ul class="changes"><li v-for="(line, i) in data.status.changes" :key="i">{{ line }}</li></ul>
          <button class="btn" @click="run('jarvis.update')"><Icon name="download" :size="14" />Update now</button>
          <p class="faint small">{{ $name }} restarts in a minute or two. If the new version doesn't start, the old one comes back by itself.</p>
        </template>
        <p v-else-if="data.status.ok" class="big">{{ $name }} {{ data.status.version }} is up to date.</p>
        <p v-else class="empty">{{ data.status.why ? `Updates aren't installed here: ${data.status.why}.` : "Checking…" }}</p>
        <p v-if="note" class="small note">{{ $n(note) }}</p>
        <div class="row-set"><span class="label">Look for updates by itself</span>
          <Seg :model-value="autoCheck" :options="ON_OFF" @update:model-value="setAuto" /></div>
        <!-- D257: the runs so far sit under the updates they belong to -->
        <h3>Updates so far</h3>
        <div class="rows">
          <div v-for="(r, i) in data.runs" :key="i" class="row">
            <span class="chip" :class="RESULTS[r.result]">{{ r.result }}</span>
            <span class="small">{{ r.from_version }} → {{ r.to_version }}</span>
            <span class="faint small">{{ when(r.at) }}</span>
          </div>
        </div>
        <p v-if="!data.runs.length" class="faint empty">No updates yet.</p>
        <button v-if="undoable" class="btn small undo" @click="run('jarvis.update_undo')"><Icon name="undo" :size="14" />
          Undo the last update</button>
      </section>
      <section class="card panel">
        <h2>This install</h2>
        <dl class="facts">
          <dt>Version</dt><dd class="mono">{{ about.version }}</dd>
          <dt>Branch</dt><dd class="mono">{{ data.status.branch || "…" }}<span v-if="data.status.head"> · {{ data.status.head.slice(0, 8) }}</span></dd>
          <dt>Voice</dt><dd>{{ VOICES[about.voice] || about.voice }}</dd>
          <dt>Code</dt><dd class="mono clip">{{ about.code }}</dd>
          <dt>Your data</dt><dd class="mono clip">{{ about.data }}</dd>
          <dt>Python</dt><dd class="mono">{{ about.python }}</dd>
        </dl>
        <p class="faint small">Your data stays in its own folder: an update or a reinstall never touches it. {{ $name }} keeps the
          last version, so an update that doesn't start puts it back by itself.</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
/* paired cards are as tall as each other (D257) */
.cols { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; align-items: stretch; }
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 8px; }
.between h2 { margin: 0; }
.big { font-size: 16px; font-weight: 600; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.changes { margin: 4px 0 14px; padding-left: 18px; display: grid; gap: 4px; font-size: 14px; }
.row-set { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-top: 16px;
           padding-top: 12px; border-top: 1px solid var(--line); }
.label { font-size: 14px; }
.note { color: var(--ink-2); }
.facts { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 10px 18px; margin: 0 0 8px; font-size: 14px; }
.facts dt { color: var(--ink-2); }
.facts dd { margin: 0; min-width: 0; }
.clip { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
h3 { margin: 18px 0 4px; font-size: 14px; }
.undo { align-self: flex-start; margin-top: 12px; }
.rows { display: grid; }
.row { display: grid; grid-template-columns: auto 1fr auto; gap: 10px; align-items: center; padding: 8px 0;
       border-bottom: 1px solid var(--line); }
.small { font-size: 12px; }
.empty { text-align: center; margin: 16px 0; }
@media (max-width: 1000px) { .cols { grid-template-columns: 1fr; } }
</style>
