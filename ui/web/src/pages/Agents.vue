<!-- Coding agents (v1.34 part 3, D182; D195): Claude Code and Codex, each in its own terminal window. Each agent with
     its state (working, waiting for you, ready), and the latest prompts Jarvis sent with the start of each answer
     (input and output only). Every button is an agent.* action through the safety gate ("do"), the same as saying
     it: Read, Show, Stop, and Close for a job Jarvis started. Agents' words are shown as text, never as HTML. -->
<script setup>
import { onMounted, onUnmounted, ref } from "vue";
import Icon from "../components/Icon.vue";
import { confirm } from "../components/Confirm.vue"; // D262: ask before removing
import { api } from "../jarvis.js";

const agents = ref([]);
const prompts = ref([]);
const said = ref(""); // what the last button's action answered ("Claude Code in Jarvis said: …")
const busy = ref("");
let timer = null;

// an agent's state -> its LED colour (theme tokens) and its chip
const LEDS = { working: "var(--amber)", blocked: "var(--coral)", idle: "var(--green)", done: "var(--green)" };
const CHIPS = { working: "warn", blocked: "down", idle: "up", done: "up" };

async function load() {
  const found = await api("agents").catch(() => ({ agents: [], prompts: [] }));
  agents.value = found.agents || [];
  prompts.value = found.prompts || [];
}
async function act(kind, agent) {
  busy.value = `${kind} ${agent.key}`;
  const outcome = await api("do", { kind, args: { key: agent.key } }).catch((e) => ({ message: e.message || String(e) }));
  said.value = outcome.message || "";
  busy.value = "";
  load();
}
async function closeAgent(agent) {
  // closing ends the agent's terminal and anything it is doing, so it asks first (D262)
  if (await confirm({ title: `Close ${agent.label}?`, yes: "Close", text: "Its terminal window closes and any work in progress stops." }))
    act("agent.close", agent);
}
onMounted(() => {
  load();
  timer = setInterval(load, 3000); // an agent's state changes while you watch (it is a few file reads)
});
onUnmounted(() => clearInterval(timer));
</script>

<template>
  <div class="page">
    <div class="head"><div><h1>Coding agents</h1>
      <p class="muted">Claude Code and Codex, each in its own terminal window. Say “open Claude Code in my site”,
        “tell it to add dark mode”, or “connect me to Claude Code”.</p></div>
      <button class="btn" @click="load"><Icon name="undo" :size="15" />Refresh</button></div>
    <div class="cols">
      <section class="card panel">
        <h2>Running now</h2>
        <div class="rows">
          <div v-for="a in agents" :key="a.key" class="row">
            <i class="led" :style="{ '--led': LEDS[a.status] || 'var(--ink-3)', '--led-glow': 'transparent' }"></i>
            <div class="what">
              <b class="clip" :title="a.label">{{ a.label }}</b>
              <span class="faint small clip">{{ a.folder }}<span v-if="a.own"> · started by {{ $name }}</span></span>
              <span v-if="a.waiting_for" class="small wait">{{ a.waiting_for === "trust" ? "Asking whether you trust its folder"
                : `Waiting for ${a.waiting_for}` }}: answer it in its window, or say your pick.</span>
            </div>
            <span class="chip" :class="CHIPS[a.status]">{{ a.state.replace(/^is |^has /, "") }}</span>
            <div class="buttons">
              <button class="btn small" @click="act('agent.read', a)" :disabled="!!busy" :aria-label="`What ${a.label} said`">
                <Icon name="chat" :size="14" />Read</button>
              <button class="btn small" @click="act('agent.show', a)" :disabled="!!busy" :aria-label="`Show ${a.label}`">
                <Icon name="globe" :size="14" />Show</button>
              <button v-if="a.status === 'working'" class="btn small" @click="act('agent.stop', a)" :disabled="!!busy"
                      :aria-label="`Stop ${a.label}`"><Icon name="stop" :size="14" />Stop</button>
              <button v-if="a.own" class="btn small" @click="closeAgent(a)" :disabled="!!busy"
                      :aria-label="`Close ${a.label}`"><Icon name="x" :size="14" />Close</button>
            </div>
          </div>
        </div>
        <p v-if="!agents.length" class="faint empty">No coding agent is running. Say “open Claude Code in Jarvis”.</p>
        <p v-if="said" class="said">{{ said }}</p>
      </section>
      <section class="card panel">
        <h2>What you asked, what they answered</h2>
        <div class="rows">
          <div v-for="(p, i) in prompts" :key="i" class="asked">
            <span class="faint small mono">{{ p.at }} · {{ p.agent }}</span>
            <b>{{ p.text }}</b>
            <span v-if="p.answer" class="muted small">{{ p.answer }}</span>
          </div>
        </div>
        <p v-if="!prompts.length" class="faint empty">Nothing sent yet.</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
/* paired cards are as tall as each other (D257) */
.cols { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 18px; align-items: stretch; }
.rows { display: grid; }
.row { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 10px 0;
       border-bottom: 1px solid var(--line); font-size: 14px; }
.buttons { grid-column: 2 / -1; display: flex; gap: 8px; flex-wrap: wrap; }
.what { display: grid; gap: 2px; min-width: 0; }
.clip { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.wait { color: var(--coral); }
.small { font-size: 12px; }
.empty { text-align: center; margin: 20px 0; }
.said { margin: 12px 0 0; padding: 10px 12px; background: var(--void); border: 1px solid var(--line);
        white-space: pre-wrap; font-size: 14px; }
.asked { display: grid; gap: 2px; padding: 9px 0; border-bottom: 1px solid var(--line); font-size: 14px; }
@media (max-width: 1000px) { .cols { grid-template-columns: 1fr; } }
</style>
