<!-- Chat: the conversation in one deck panel (D253), its lines drawn as D276 says: your messages are tinted capsules with
     the deck's cut top-right corner; Jarvis's replies sit under a mono header line (● NAME · 13:58 · 712 MS) in glass
     capsules cut at the bottom left with a lit top edge, and a reply that did something lists it as chips
     (✓ JOINED THE CALL). Lines from the same side within two minutes join one group (one header). Spoken turns show
     how they were heard; "Fix" teaches Jarvis the right word (the name joins your vocabulary). While it thinks, a
     glass line with three bars says so. The composer under it sends what you type. -->
<script setup>
import { computed, nextTick, onMounted, ref, watch } from "vue";
import Icon from "../components/Icon.vue";
import Panel from "../components/Panel.vue";
import { api, clock, jarvis, originName } from "../jarvis.js";

const text = ref("");
const list = ref(null);
const fixing = ref(null); // id of the message being corrected
const fixText = ref("");

async function send() {
  const value = text.value.trim();
  if (!value) return;
  text.value = "";
  await api("ask", { text: value }).catch(() => {});
}
function startFix(m) { fixing.value = m.id; fixText.value = m.text; }

// ---------- how a line is drawn (D276) ----------
const GROUP_MS = 2 * 60 * 1000; // lines from the same side this close together share one header
function opensGroup(i) {
  const m = jarvis.messages[i], before = jarvis.messages[i - 1];
  return !before || before.who !== m.who || m.at - before.at > GROUP_MS;
}
const speed = (ms) => (ms == null ? "" : ms < 1000 ? `${Math.round(ms)} MS` : `${(ms / 1000).toFixed(1)} S`);
const MARK = { done: "check", failed: "x", denied: "x", cancelled: "x" }; // a chip's sign; anything else: a dot
const busy = computed(() => ["thinking", "working"].includes(jarvis.status));
function changedWords(before, after) {
  // Only the words that changed: "open Reka Verma chat" -> "open Rekha Verma chat" gives Reka -> Rekha.
  const a = before.split(/\s+/), b = after.split(/\s+/);
  let start = 0;
  while (start < a.length && start < b.length && a[start] === b[start]) start++;
  let end = 0;
  while (end < a.length - start && end < b.length - start && a[a.length - 1 - end] === b[b.length - 1 - end]) end++;
  const clean = (words) => words.join(" ").replace(/^[^\w]+|[^\w]+$/g, "");
  return { heard: clean(a.slice(start, a.length - end)), meant: clean(b.slice(start, b.length - end)) };
}
async function saveFix(m) {
  // Teach Jarvis just the changed words (they become a name it listens for), then show the fixed text.
  const fixed = fixText.value.trim();
  const { heard, meant } = changedWords(m.text, fixed);
  if (meant) await api("correct", { heard, meant }).catch(() => {});
  if (fixed) m.text = fixed;
  fixing.value = null;
}
// keep the newest message in view: at once when the page opens (F162: it opened at the oldest message, the newest
// 4000 px down), with a glide when a new one arrives
const toNewest = (behavior) => list.value?.scrollTo({ top: list.value.scrollHeight, behavior });
onMounted(async () => { await nextTick(); toNewest("instant"); });
watch(() => jarvis.messages.length, async () => { await nextTick(); toNewest("smooth"); });
</script>

<template>
  <div class="page">
    <Panel title="CONVERSATION" :tag="jarvis.status === 'listening' ? 'LISTENING' : `${jarvis.messages.length} MESSAGES`" :delay="80">
    <div class="thread" ref="list">
      <TransitionGroup name="list" tag="div" class="stack">
        <div v-for="(m, i) in jarvis.messages" :key="m.id" class="msg" :class="[m.who, { first: opensGroup(i) }]">
          <!-- Jarvis: one header line per group, the name lit, then the time and how fast it answered (A) -->
          <div v-if="m.who !== 'you' && opensGroup(i)" class="head-line mono">
            <i class="dot"></i><b>{{ $name.toUpperCase() }}</b><span>· {{ clock(m.at / 1000) }}</span>
            <span v-if="speed(m.ms)">· {{ speed(m.ms) }}</span></div>
          <div v-if="m.text || fixing === m.id" class="bubble" :class="{ full: m.full }">
            <template v-if="fixing === m.id">
              <input class="field" v-model="fixText" @keyup.enter="saveFix(m)" aria-label="What you really said" />
              <div class="row"><button class="btn small" @click="saveFix(m)"><Icon name="check" :size="14" />Save</button>
                <button class="btn small" @click="fixing = null">Cancel</button></div>
            </template>
            <template v-else>{{ m.text }}</template>
            <!-- what the reply did, as chips (C) -->
            <div v-if="m.acts && m.acts.length" class="acts">
              <span v-for="(a, n) in m.acts" :key="n" class="act mono" :class="a.status">
                <Icon v-if="MARK[a.status]" :name="MARK[a.status]" :size="11" /><i v-else class="pip"></i>{{ a.said }}</span>
            </div>
          </div>
          <div v-else-if="m.acts && m.acts.length" class="bubble only-acts">
            <div class="acts"><span v-for="(a, n) in m.acts" :key="n" class="act mono" :class="a.status">
              <Icon v-if="MARK[a.status]" :name="MARK[a.status]" :size="11" /><i v-else class="pip"></i>{{ a.said }}</span></div>
          </div>
          <!-- yours: how it came in and when; the time and Fix stay quiet until you point at the line -->
          <div v-if="m.who === 'you'" class="meta mono">
            <span><Icon :name="m.origin === 'voice' ? 'mic' : String(m.origin).startsWith('remote:') ? 'phone' : 'pencil'"
              :size="11" /> {{ originName(m.origin).toUpperCase() }}</span>
            <span v-if="m.repaired && m.repaired.length">· NAMES FIXED: {{ m.repaired.map((r) => r[1]).join(", ") }}</span>
            <span class="hover-time">· {{ clock(m.at / 1000) }}</span>
            <button v-if="m.heard && fixing !== m.id" class="fix" type="button" title="Heard wrong? Fix the words"
                    @click="startFix(m)"><Icon name="pencil" :size="11" /> FIX</button>
          </div>
        </div>
      </TransitionGroup>
      <div v-if="jarvis.status === 'listening'" class="msg you first"><div class="bubble live">{{ jarvis.partial || "Listening…" }}</div></div>
      <!-- while it thinks or works: a glass line with three bars, under the usual header -->
      <div v-if="busy" class="msg jarvis first" aria-live="polite">
        <div class="head-line mono"><i class="dot"></i><b>{{ $name.toUpperCase() }}</b><span>· {{ jarvis.status.toUpperCase() }}</span></div>
        <div class="bubble typing" :aria-label="`${$name} is ${jarvis.status}`"><i></i><i></i><i></i></div>
      </div>
      <div v-if="!jarvis.messages.length && jarvis.status !== 'listening'" class="empty faint">
        <p>Say something with {{ jarvis.talkKey || "your talk key" }}, or type below.</p>
      </div>
    </div>
    <form class="composer" @submit.prevent="send">
      <span class="lbl">YOU &gt;</span>
      <input class="grow" v-model="text" :placeholder="$n(`Type to Jarvis…`)" aria-label="Message" />
      <button class="btn dark" type="submit"><Icon name="chat" :size="16" />Send</button>
      <!-- F162: no Talk here; the top bar's Talk is the one talk button of the app -->
    </form>
    </Panel>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 16px; }
.head { display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap; }
/* the thread fills the window: its height minus the top bar, the panel's header and the composer (about 300 px) */
.thread { height: max(340px, calc(100vh / var(--z, 1) - 300px)); overflow-y: auto; padding: 4px 4px 12px; }
.stack { display: grid; gap: 4px; }
/* D276: a group starts with room above it; lines inside a group sit close */
.msg { display: grid; gap: 5px; max-width: min(720px, 86%); justify-items: start; }
.msg.first { margin-top: 14px; }
.msg.you { justify-self: end; justify-items: end; }
.bubble { padding: 10px 14px; font: 400 15px/1.5 var(--sa); display: grid; gap: 10px; color: var(--text); }
/* yours: tinted, the deck's cut corner at the top right */
.msg.you .bubble { background: color-mix(in srgb, var(--signal) 13%, var(--glass));
                   clip-path: polygon(0 0, calc(100% - 10px) 0, 100% 10px, 100% 100%, 0 100%); }
/* Jarvis's: glass, cut at the bottom left, a lit top edge */
.msg.jarvis .bubble { background: var(--glass); border: 1px solid var(--line); border-top: 2px solid var(--signal-dim);
                      clip-path: polygon(0 0, 100% 0, 100% 100%, 10px 100%, 0 calc(100% - 10px)); }
.head-line { display: flex; align-items: center; gap: 6px; font-size: 11px; letter-spacing: 0.08em; color: var(--muted); }
.head-line b { color: var(--signal); font-weight: 600; }
.dot { width: 6px; height: 6px; background: var(--signal); box-shadow: 0 0 6px var(--signal); }
/* the chips: what was done (C) */
.acts { display: flex; flex-wrap: wrap; gap: 6px; }
.bubble.only-acts { padding: 8px 10px; }
.act { display: inline-flex; align-items: center; gap: 5px; padding: 3px 8px; font-size: 11px; letter-spacing: 0.05em;
       text-transform: uppercase; color: var(--signal-hi); border: 1px solid color-mix(in srgb, var(--signal) 40%, transparent);
       background: color-mix(in srgb, var(--signal) 8%, transparent); }
.act.failed, .act.denied, .act.cancelled { color: var(--alert); border-color: color-mix(in srgb, var(--alert) 50%, transparent);
                                           background: color-mix(in srgb, var(--alert) 8%, transparent); }
.act.asked, .act.confirm { color: var(--warn); border-color: color-mix(in srgb, var(--warn) 60%, transparent);
                           background: color-mix(in srgb, var(--warn) 8%, transparent); }
.pip { width: 5px; height: 5px; background: currentColor; }
.bubble.live { opacity: 0.85; font-style: italic; }
.bubble.full { white-space: pre-wrap; font-size: 14px; overflow-wrap: anywhere; } /* a full answer, as plain text */
/* your line's details: quiet, the time shown when you point at the line (B) */
.meta { font-size: 11px; letter-spacing: 0.06em; display: flex; gap: 6px; align-items: center; flex-wrap: wrap; color: var(--muted); }
.hover-time { opacity: 0; transition: opacity var(--fast); }
.msg:hover .hover-time, .msg:focus-within .hover-time { opacity: 1; }
.fix { display: inline-flex; align-items: center; gap: 4px; border: 0; background: none; color: var(--warn); cursor: pointer;
       font: inherit; letter-spacing: inherit; padding: 0 0 0 4px; }
.fix:hover { color: var(--text); }
/* thinking: three bars that rise in turn (still, with reduced motion: theme.css stops animations) */
.bubble.typing { display: flex; gap: 4px; align-items: flex-end; height: 38px; padding: 0 16px 12px; }
.typing i { width: 4px; height: 8px; background: var(--signal); animation: bar 1s ease-in-out infinite; }
.typing i:nth-child(2) { animation-delay: 0.15s; }
.typing i:nth-child(3) { animation-delay: 0.3s; }
@keyframes bar { 0%, 100% { height: 6px; opacity: 0.5; } 50% { height: 16px; opacity: 1; } }
.row { display: flex; gap: 8px; }
.composer { display: flex; align-items: center; gap: 12px; height: 48px; margin-top: 10px; padding: 0 6px 0 14px; background: var(--void);
            border: 1px solid var(--line); transition: border-color var(--fast); }
.composer:focus-within { border-color: var(--signal-dim); }
.composer .lbl { color: var(--signal); }
.composer input { border: 0; background: none; outline: none; font: 400 15px var(--sa); min-width: 0; }
/* Send sits inside the bar with a margin, not stretched to its full height over the frame (D260) */
.composer > .btn.dark { align-self: center; min-height: 36px; }
.grow { flex: 1; }
.empty { display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center;
         height: 100%; gap: 14px; }
</style>
