<!-- Chat: the conversation in one deck panel (D253): typed and spoken turns together, yours marked with a lit
     edge, Jarvis's on glass. Spoken turns show how they were heard; "Fix" teaches Jarvis the right word (the name
     joins your vocabulary). The composer under it sends what you type. -->
<script setup>
import { nextTick, onMounted, ref, watch } from "vue";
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
        <div v-for="m in jarvis.messages" :key="m.id" class="msg" :class="m.who">
          <div class="who lbl">{{ m.who === "you" ? "YOU" : "JARVIS" }}</div>
          <div class="bubble" :class="{ full: m.full }">
            <template v-if="fixing === m.id">
              <input class="field" v-model="fixText" @keyup.enter="saveFix(m)" aria-label="What you really said" />
              <div class="row"><button class="btn small" @click="saveFix(m)"><Icon name="check" :size="14" />Save</button>
                <button class="btn small" @click="fixing = null">Cancel</button></div>
            </template>
            <template v-else>{{ m.text }}</template>
          </div>
          <div class="meta faint">
            <span v-if="m.who === 'you'"><Icon :name="m.origin === 'voice' ? 'mic' : String(m.origin).startsWith('remote:') ? 'phone' : 'pencil'"
              :size="12" /> {{ originName(m.origin) }}</span>
            <span v-if="m.repaired && m.repaired.length">· names fixed: {{ m.repaired.map((r) => r[1]).join(", ") }}</span>
            <span>{{ m.who === "you" ? "· " : "" }}{{ clock(m.at / 1000) }}</span>
            <button v-if="m.heard && fixing !== m.id" class="fix" @click="startFix(m)">Heard wrong? Fix</button>
          </div>
        </div>
      </TransitionGroup>
      <div v-if="jarvis.status === 'listening'" class="msg you"><div class="bubble live">{{ jarvis.partial || "Listening…" }}</div></div>
      <div v-if="!jarvis.messages.length && jarvis.status !== 'listening'" class="empty faint">
        <p>Say something with Super+Z, or type below.</p>
      </div>
    </div>
    <form class="composer" @submit.prevent="send">
      <span class="lbl">YOU &gt;</span>
      <input class="grow" v-model="text" placeholder="Type to Jarvis…" aria-label="Message" />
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
.stack { display: grid; gap: 14px; }
.msg { display: grid; gap: 4px; max-width: min(720px, 86%); }
.msg.you { justify-self: end; justify-items: end; }
.bubble { padding: 10px 14px; font: 400 15px/1.45 var(--sa); display: grid; gap: 8px; background: var(--void); border: 1px solid var(--line); }
.msg.you .bubble { background: color-mix(in srgb, var(--signal) 10%, var(--glass)); border-color: transparent; border-right: 2px solid var(--signal); }
.msg.jarvis .who { color: var(--signal); }
.bubble.live { opacity: 0.85; font-style: italic; }
.bubble.full { white-space: pre-wrap; font-size: 14px; overflow-wrap: anywhere; } /* a full answer, as plain text */
.meta { font-size: 12px; display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.fix { border: 0; background: none; color: var(--warn); cursor: pointer; font-size: 12px; font-weight: 600; padding: 0 0 0 6px; }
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
