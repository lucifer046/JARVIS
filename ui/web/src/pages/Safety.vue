<!-- Safety: your safety level (only you can change it), questions waiting for a yes/no, undo,
     everything Jarvis is able to do with its risk class, and the audit log of what it did. -->
<script setup>
import { computed, onMounted, ref } from "vue";
import Icon from "../components/Icon.vue";
import Seg from "../components/Seg.vue";
import { api, clock, jarvis, refreshAudit } from "../jarvis.js";

const LEVELS = [{ value: "ask", label: "Ask" }, { value: "task", label: "Task" }, { value: "free", label: "Free" }];
const EXPLAIN = {
  ask: "Every change asks you first. Looking things up never asks.",
  task: "Ordinary changes just happen; risky ones (send, delete, power, unknown commands) ask.",
  free: "Fewest questions. Risky ones still always ask, and dangerous ones are never done.",
};
const level = computed({
  get: () => jarvis.safetyLevel,
  set: (value) => api("level", { level: value }).catch(() => {}), // "free" asks first; the store updates on the event
});
const actions = ref([]);
const note = ref("");
onMounted(async () => { actions.value = await api("actions").catch(() => []); refreshAudit(); });
async function undo() { note.value = await api("undo").catch((e) => e.message); setTimeout(() => (note.value = ""), 4000); }
const RISK = { read: "up", change: "", floor: "warn", deny: "down" };
const newestFirst = computed(() => [...jarvis.audit].reverse());
</script>

<template>
  <div class="page">
    <div class="head rise"><div><h1>Safety</h1><p class="muted">One gate checks everything Jarvis does. You decide how often it asks.</p></div>
      <button class="btn dark" @click="undo"><Icon name="undo" :size="16" />Undo last</button></div>
    <Transition name="list"><p v-if="note" class="card note">{{ note }}</p></Transition>

    <div class="row2">
      <section class="card mint rise" style="--i: 1">
        <h2>Safety level</h2>
        <Seg v-model="level" :options="LEVELS" />
        <Transition name="page" mode="out-in"><p class="explain" :key="jarvis.safetyLevel">{{ EXPLAIN[jarvis.safetyLevel] }}</p></Transition>
        <p class="faint small">Only you can change this — here, with <code>ctl level</code>, or by saying "set safety to ask". Jarvis itself never can.</p>
      </section>
      <section class="card rise" style="--i: 2">
        <h2>Waiting for you</h2>
        <TransitionGroup name="list" tag="div" class="stack">
          <div v-for="q in jarvis.questions" :key="q.token" class="question inset">
            <span>{{ q.question }}</span>
            <div class="buttons"><button class="btn small dark" @click="api('answer', { token: q.token, yes: true })"><Icon name="check" :size="14" />Yes</button>
              <button class="btn small" @click="api('answer', { token: q.token, yes: false })"><Icon name="x" :size="14" />No</button></div>
          </div>
        </TransitionGroup>
        <p v-if="!jarvis.questions.length" class="faint">No questions open.</p>
      </section>
    </div>

    <div class="row2">
      <section class="card rise" style="--i: 3">
        <h2>What Jarvis can do</h2>
        <div v-for="a in actions" :key="a.kind" class="action">
          <div><b>{{ a.title }}</b><div class="faint mono small">{{ a.kind }}</div></div>
          <span class="chip" :class="RISK[a.risk]">{{ a.risk }}</span>
          <span class="faint small">{{ a.can_undo ? "can undo" : "" }}</span>
        </div>
        <p class="faint small">read = just looks · change = asks at "ask" · floor = always asks · deny = never.</p>
      </section>
      <section class="card rise" style="--i: 4">
        <h2>Audit log</h2>
        <TransitionGroup name="list" tag="div" class="audit">
          <div v-for="(e, i) in newestFirst" :key="e.at + e.decision + i" class="entry">
            <span class="mono faint">{{ clock(e.at) }}</span>
            <span class="chip" :class="{ up: e.decision === 'RAN' || e.decision === 'CONFIRMED' || e.decision === 'UNDO',
                                         down: e.decision === 'DENY' || e.decision === 'DECLINED', warn: e.decision === 'CONFIRM' }">{{ e.decision }}</span>
            <span class="mono">{{ e.kind }}</span><span class="faint">{{ e.origin }} · {{ e.result }}</span>
          </div>
        </TransitionGroup>
        <p v-if="!jarvis.audit.length" class="faint">Nothing has been done yet.</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.note { padding: 12px 16px; margin: 0; }
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; align-items: start; }
.explain { font-size: 15px; margin: 16px 0 10px; min-height: 44px; }
.small { font-size: 12px; }
.stack { display: grid; gap: 10px; }
.question { padding: 12px 14px; display: grid; gap: 10px; }
.buttons { display: flex; gap: 8px; }
.action { display: grid; grid-template-columns: 1fr auto 70px; gap: 12px; align-items: center; padding: 10px 0;
          border-bottom: 1px solid rgba(80, 55, 35, 0.07); }
.audit { display: grid; max-height: 420px; overflow-y: auto; }
.entry { display: grid; grid-template-columns: 48px auto 1fr auto; gap: 10px; align-items: center; padding: 7px 0;
         font-size: 13px; border-bottom: 1px solid rgba(80, 55, 35, 0.06); }
@media (max-width: 900px) { .row2 { grid-template-columns: 1fr; } }
</style>
