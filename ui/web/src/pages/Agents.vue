<!-- Coding agents (v1.34 part 3, D182; D195; layout D294): a strip on top with a tile for every agent Jarvis knows
     (dim when none runs, lit with its buttons when one works or waits for you), then what you asked them: the list
     on the left (grouped by day, in pages) and the chosen prompt's full question and answer on the right, so the page
     has no empty half whether nothing runs or four agents do. Every button is an agent.* action through the safety
     gate ("do"), the same as saying it: Read, Show, Stop, and Close for a job Jarvis started. Agents' words are drawn
     as text by a small line renderer (headings, bullets, code), never as HTML. -->
<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue";
import CopyCode from "../components/CopyCode.vue"; // F354: code is shown with its copy button
import Icon from "../components/Icon.vue";
import PageSlide from "../components/PageSlide.vue";
import Pager from "../components/Pager.vue";
import { confirm } from "../components/Confirm.vue"; // D262: ask before removing
import { api, paged } from "../jarvis.js";

const kinds = ref([]); // every agent Jarvis knows ("Claude Code", "Codex", "Antigravity")
const agents = ref([]); // the ones running now
const prompts = ref([]); // newest first
const chosen = ref(""); // the prompt shown on the right, by at + text (its place moves as new ones arrive)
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
  kinds.value = found.kinds || [];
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

// ---------- the strip: one tile per running agent, and a dim one for each kind with none running ----------
const tiles = computed(() => {
  const names = [...kinds.value, ...agents.value.map((a) => a.kind).filter((k) => !kinds.value.includes(k))];
  return [...new Set(names)].flatMap((kind) => {
    const running = agents.value.filter((a) => a.kind === kind);
    return running.length ? running : [{ key: `none-${kind}`, kind, idleKind: true }];
  });
});
// short chip words, so a chip never wraps under the agent's name ("ready for the next task" did)
const SHORT = { working: "working", blocked: "waiting for you", idle: "ready", done: "done" };
const state = (a) => SHORT[a.status] || a.state.replace(/^is |^has /, "");

// ---------- the list: newest first, a day heading where the day changes, in pages ----------
const idOf = (p) => `${p.at}|${p.text}`;
const promptPages = paged(prompts, 6); // 6 fit beside the answer with four agents in the strip
function dayOf(at) {
  // "2026-12-06 13:25" -> "Today", "Yesterday" or "6 Dec"
  const day = String(at).slice(0, 10), now = new Date();
  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  if (day === iso(now)) return "Today";
  if (day === iso(new Date(now - 86400000))) return "Yesterday";
  const d = new Date(`${day}T12:00`);
  return Number.isNaN(d.getTime()) ? day : d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}
const timeOf = (at) => String(at).slice(11, 16) || at;
// "Claude Code in site finished: Done." -> "Done." (the list and the panel already name the agent)
const answerOf = (p) => (p.answer_full || p.answer || "").replace(/^[^:\n]{3,60} (finished|said|answered):\s*/, "");
// a short answer ("ready") fits on the list itself; a long one waits for the panel
const shortAnswer = (p) => { const a = answerOf(p); return a && a.length <= 24 && !a.includes("\n") ? a : ""; };
const shownRows = computed(() => promptPages.shown.map((p, i) => {
  const before = i ? promptPages.shown[i - 1] : null;
  return { p, day: !before || dayOf(before.at) !== dayOf(p.at) ? dayOf(p.at) : "" };
}));
// the chosen prompt, else the newest, so the answer panel is never blank
const current = computed(() => prompts.value.find((p) => idOf(p) === chosen.value) || prompts.value[0] || null);

// ---------- the answer: lines -> headings, bullets, code blocks and paragraphs, inline `code` and **bold** ----------
function inline(text) {
  return text.split(/(`[^`]+`|\*\*[^*]+\*\*)/).filter(Boolean).map((part) =>
    part.startsWith("`") ? { code: part.slice(1, -1) }
      : part.startsWith("**") ? { bold: part.slice(2, -2) } : { text: part.replace(/\*\*/g, "") });
}
const blocks = computed(() => {
  const out = [];
  let code = null; // the lines of an open ``` block
  for (const line of answerOf(current.value || {}).split("\n")) {
    if (line.trim().startsWith("```")) {
      if (code) { out.push({ kind: "pre", text: code.join("\n") }); code = null; } else code = [];
      continue;
    }
    if (code) { code.push(line); continue; }
    const t = line.trim();
    if (!t) continue;
    const heading = t.match(/^#{1,4}\s+(.*)/);
    const bullet = t.match(/^([-*•]|\d+[.)])\s+(.*)/);  // a numbered step keeps its number
    if (heading) out.push({ kind: "h", parts: inline(heading[1]) });
    else if (bullet) out.push({ kind: "li", mark: /\d/.test(bullet[1]) ? bullet[1] : "•", parts: inline(bullet[2]) });
    else out.push({ kind: "p", parts: inline(t) });
  }
  if (code) out.push({ kind: "pre", text: code.join("\n") });  // an answer cut inside a code block
  return out;
});
const copied = ref(false);
async function copyAnswer() {
  await navigator.clipboard?.writeText(answerOf(current.value)).catch(() => {});
  copied.value = true;
  setTimeout(() => (copied.value = false), 1500);
}
</script>

<template>
  <div class="page">
    <div class="head"><div><h1>Coding agents</h1>
      <p class="muted">Each agent in its own terminal. Try “open Claude Code in my site”.</p></div>
      <button class="btn" @click="load"><Icon name="undo" :size="15" />Refresh</button></div>

    <!-- the strip: every agent, lit when it works or waits for you -->
    <div class="strip">
      <section v-for="a in tiles" :key="a.key" class="card tile" :class="[a.idleKind ? 'off' : a.status]">
        <div class="top">
          <i class="led" :style="{ '--led': a.idleKind ? 'var(--ink-3)' : LEDS[a.status] || 'var(--ink-3)', '--led-glow': 'transparent' }"></i>
          <b>{{ a.kind }}</b>
          <span v-if="!a.idleKind" class="chip" :class="CHIPS[a.status]">{{ state(a) }}</span>
        </div>
        <span class="faint small clip">{{ a.idleKind ? "not running" : a.folder + (a.own ? ` · started by ${$name}` : "") }}</span>
        <span v-if="a.waiting_for" class="small wait clip" :title="a.waiting_for">{{ a.waiting_for === "trust"
          ? "Asking whether you trust its folder" : `Waiting for ${a.waiting_for}` }}</span>
        <div v-if="!a.idleKind" class="buttons">
          <button class="btn small" @click="act('agent.read', a)" :disabled="!!busy" :aria-label="`What ${a.label} said`">
            <Icon name="chat" :size="14" />Read</button>
          <button class="btn small" @click="act('agent.show', a)" :disabled="!!busy" :aria-label="`Show ${a.label}`">
            <Icon name="globe" :size="14" />Show</button>
          <button v-if="a.status === 'working'" class="btn small" @click="act('agent.stop', a)" :disabled="!!busy"
                  :aria-label="`Stop ${a.label}`"><Icon name="stop" :size="14" />Stop</button>
          <button v-if="a.own" class="btn small" @click="closeAgent(a)" :disabled="!!busy"
                  :aria-label="`Close ${a.label}`"><Icon name="x" :size="14" />Close</button>
        </div>
      </section>
    </div>
    <p v-if="said" class="said">{{ said }}</p>

    <!-- what you asked: the list on the left, the chosen one in full on the right -->
    <div class="cols">
      <section class="card panel">
        <h2>What you asked</h2>
        <PageSlide :p="promptPages"><div class="list">
          <template v-for="row in shownRows" :key="idOf(row.p)">
            <span v-if="row.day" class="day">{{ row.day }}</span>
            <button type="button" class="ask" :class="{ on: current && idOf(row.p) === idOf(current) }"
                    :aria-pressed="!!current && idOf(row.p) === idOf(current)" @click="chosen = idOf(row.p)">
              <span class="meta small"><span class="mono">{{ timeOf(row.p.at) }}</span> {{ row.p.agent }}
                <span v-if="shortAnswer(row.p)" class="quick">✓ {{ shortAnswer(row.p) }}</span>
                <span v-else-if="!answerOf(row.p)" class="faint">· waiting</span></span>
              <span class="clip q">{{ row.p.text }}</span>
            </button>
          </template>
        </div></PageSlide>
        <p v-if="!prompts.length" class="faint empty">Nothing sent yet.</p>
        <Pager :p="promptPages" />
      </section>

      <section class="card panel answer">
        <h2>Answer</h2>
        <!-- the answer scrolls inside the card, so a long one never makes the list's card taller -->
        <div v-if="current" class="scroll">
          <span class="faint small mono">{{ current.at }} · {{ current.agent }}<span v-if="current.folder"> · {{ current.folder }}</span></span>
          <p class="question">{{ current.text }}</p>
          <div class="rule"></div>
          <template v-if="answerOf(current)">
            <template v-for="(b, i) in blocks" :key="i">
              <CopyCode v-if="b.kind === 'pre'" :text="b.text" class="code" />
              <component v-else :is="b.kind === 'h' ? 'h3' : 'p'" :class="b.kind">
                <span v-if="b.kind === 'li'" class="dot" aria-hidden="true">{{ b.mark }}</span>
                <span><template v-for="(s, j) in b.parts" :key="j"><span v-if="s.code" class="ic">{{ s.code }}</span><b v-else-if="s.bold">{{ s.bold }}</b><template v-else>{{ s.text }}</template></template></span>
              </component>
            </template>
            <p v-if="!current.answer_full && current.answer" class="faint small">Only the start of this answer was kept.</p>
            <div class="end"><button class="btn small" @click="copyAnswer"><Icon v-if="copied" name="check" :size="14" />{{ copied ? "Copied" : "Copy answer" }}</button></div>
          </template>
          <p v-else class="faint">{{ current.agent }} hasn't answered yet.</p>
        </div>
        <p v-else class="faint empty">Nothing sent yet.</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.clip { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.small { font-size: 12px; }
.empty { text-align: center; margin: 20px 0; }

/* ---------- the strip: tiles side by side, as tall as each other (D257) ---------- */
.strip { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 14px; }
.tile { display: grid; gap: 6px; align-content: start; padding: 14px 16px; min-width: 0; }
.tile .top { display: flex; align-items: center; gap: 10px; min-width: 0; }
.tile .top b { font-size: 14px; }
.tile .top .chip { margin-left: auto; }
.tile.off { opacity: 0.55; }
.tile.blocked { border-color: var(--coral); }
.wait { color: var(--coral); }
.buttons { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 4px; }
.said { margin: 0; padding: 10px 12px; background: var(--void); border: 1px solid var(--line); white-space: pre-wrap; font-size: 14px; }

/* ---------- the list and the answer: about two fifths and three fifths, as tall as each other ---------- */
.cols { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 3fr); gap: 18px; align-items: stretch; }
.list { display: grid; }
.day { margin: 12px 0 4px; font: 600 11px var(--ch); letter-spacing: 0.14em; text-transform: uppercase; color: var(--muted); }
.day:first-child { margin-top: 0; }
.ask { position: relative; display: grid; gap: 3px; padding: 9px 12px; border: 0; border-bottom: 1px solid var(--line);
       background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; min-width: 0; }
.ask:hover { background: color-mix(in srgb, var(--signal) 5%, transparent); }
/* the chosen prompt: lit like the sidebar's open page */
.ask.on { background: color-mix(in srgb, var(--signal) 9%, transparent); }
.ask.on::before { content: ""; position: absolute; left: 0; top: 8px; bottom: 8px; width: 2px; background: var(--signal); }
.meta { display: flex; gap: 8px; align-items: baseline; color: var(--muted); min-width: 0; }
.quick { margin-left: auto; color: var(--green); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.q { font-size: 14px; font-weight: 600; }

/* the answer card takes its height from the list beside it; its text scrolls inside */
.answer { position: relative; min-height: 360px; }
.scroll { position: absolute; inset: 56px 18px 18px; overflow: auto; padding-right: 6px; }
.question { margin: 6px 0 0; font-size: 15px; font-weight: 600; line-height: 1.45; }
.rule { height: 1px; margin: 14px 0; background: var(--line); }
.scroll p, .scroll h3 { margin: 0 0 8px; line-height: 1.55; font-size: 14px; }
.scroll h3 { margin-top: 14px; font: 600 12.5px var(--ch); letter-spacing: 0.1em; text-transform: uppercase; color: var(--signal); }
.scroll .li { display: flex; gap: 8px; }
.dot { color: var(--signal); }
/* inline `code` in an answer: a name in mono, not a command to copy */
.ic { padding: 0 4px; font-family: var(--mono); font-size: 12.5px; background: var(--void); border: 1px solid var(--line); }
.code { display: flex; margin: 0 0 10px; white-space: pre-wrap; }
.end { display: flex; justify-content: flex-end; margin-top: 10px; }

/* one column on a narrow window: the answer follows the list and grows with its text */
@media (max-width: 1000px) {
  .strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }  /* four tiles as 2 + 2, not 3 + 1 */
  .cols { grid-template-columns: 1fr; }
  .answer { min-height: 0; }
  .scroll { position: static; }
}
</style>
