<!-- Chat: the conversation as bubbles — typed and spoken turns together. Spoken turns show how they
     were heard; "Fix" teaches Jarvis the right word (the name joins your vocabulary). -->
<script setup>
import { nextTick, onMounted, ref, watch } from "vue";
import Icon from "../components/Icon.vue";
import Orb from "../components/Orb.vue";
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
    <div class="head"><h1>Chat</h1><span class="muted">Typed and spoken, in one place</span></div>
    <div class="card thread" ref="list">
      <TransitionGroup name="list" tag="div" class="stack">
        <div v-for="m in jarvis.messages" :key="m.id" class="msg" :class="m.who">
          <div class="bubble" :class="[m.who === 'you' ? 'strong' : 'card', { full: m.full }]">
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
      <div v-if="jarvis.status === 'listening'" class="msg you"><div class="bubble strong live">{{ jarvis.partial || "Listening…" }}</div></div>
      <div v-if="!jarvis.messages.length && jarvis.status !== 'listening'" class="empty faint">
        <Orb :status="jarvis.status" :size="88" /><p>Say something with Super+Z, or type below.</p>
      </div>
    </div>
    <form class="composer card" @submit.prevent="send">
      <input class="field grow" v-model="text" placeholder="Type to Jarvis…" aria-label="Message" />
      <button class="btn dark" type="submit"><Icon name="chat" :size="16" />Send</button>
      <!-- F162: no Talk here; the tab bar's talk button is the one talk button of the app -->
    </form>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 16px; }
.head { display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap; }
/* the thread fills the window: its height minus the top bar, title, composer and tab bar (about 400 px) */
.thread { height: max(360px, calc(100vh - 400px)); overflow-y: auto; padding: 22px; }
.stack { display: grid; gap: 14px; }
.msg { display: grid; gap: 4px; max-width: min(720px, 86%); }
.msg.you { justify-self: end; justify-items: end; }
.bubble { padding: 12px 16px; border-radius: 18px; font-size: 15px; line-height: 1.45; display: grid; gap: 8px; }
.msg.you .bubble { border-bottom-right-radius: 6px; }
.msg.jarvis .bubble { border-bottom-left-radius: 6px; }
.bubble.live { opacity: 0.85; font-style: italic; }
.bubble.full { white-space: pre-wrap; font-size: 14px; overflow-wrap: anywhere; } /* a full answer, as plain text */
.meta { font-size: 12px; display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.fix { border: 0; background: none; color: var(--coral); cursor: pointer; font-size: 12px; font-weight: 600; padding: 0 0 0 6px; }
.row { display: flex; gap: 8px; }
.composer { display: flex; gap: 10px; padding: 12px; }
.grow { flex: 1; }
.empty { display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center;
         height: 100%; gap: 14px; }
</style>
