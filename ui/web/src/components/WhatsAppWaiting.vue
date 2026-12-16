<!-- WhatsAppWaiting: the replies Jarvis has ready (Waiting) and the sends you scheduled (Later), on the WhatsApp page
     (v1.46 part 13, D314; the phone's WhatsApp page shows the same two lists).

       <WhatsAppWaiting @saved="(text) => emit('saved', text)" />

     Waiting: each ready reply shows the group, who asked and the reply; Send goes through the safety gate like any
     send (at "ask" or "task" a question appears on the deck to answer), Skip drops it. Later: each scheduled send,
     with Cancel. The draft is named by its place AND its message id and words, so a list that changed since it was drawn is
     refused with a reason, never guessed (the daemon checks it). Refreshes itself every 20 seconds. -->
<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";
import { api, manual } from "../jarvis.js";

const emit = defineEmits(["saved"]);
const waiting = ref([]);
const later = ref([]);
const note = ref("");
const busy = ref(false); // a change is running: Send, Skip and Cancel wait (a second click must not send twice)
let timer = 0;

function say(text) { note.value = text; setTimeout(() => (note.value = ""), 8000); }
async function load() {
  // Both lists are reads; a failure (daemon busy) keeps what is shown.
  try {
    waiting.value = await api("whatsapp_waiting");
    later.value = await api("whatsapp_later");
  } catch { /* the next refresh tries again */ }
}
async function act(cmd, args, saved) {
  // Run a change; the reason of a refusal (a list that moved on, a gate "no") is shown as the note.
  if (busy.value) return;
  busy.value = true;
  try {
    const answer = await api(cmd, args);
    if (answer.message && answer.message !== saved) say(answer.message);
    else if (saved) emit("saved", saved);
  } catch (e) { say(e.message || "Couldn't do that"); }
  busy.value = false;
  await load();
}
const mine = (d) => ({ index: d.index, message_id: d.message_id, group: d.group, reply: d.reply });
const send = (d) => act("whatsapp_send_draft", mine(d));
const skip = (d) => act("whatsapp_skip_draft", mine(d), "Skipped.");
const cancel = (e) => act("whatsapp_cancel_later", { id: e.id }, "Cancelled.");

onMounted(() => { load(); timer = setInterval(load, 20000); });
onBeforeUnmount(() => clearInterval(timer));
</script>

<template>
  <div class="row2">
    <section class="card panel">
      <div class="between"><h2>Waiting</h2><button class="btn small" @click="load">Refresh</button></div>
      <p v-if="note" class="note small">{{ note }}</p>
      <div v-for="d in waiting" :key="`${d.index}${d.group}${d.reply}`" class="item inset">
        <b class="gname">{{ d.group }}</b>
        <span class="faint small">{{ d.sender || "Someone" }} asked: {{ d.question }}</span>
        <span class="reply">{{ d.reply }}</span>
        <div class="steps"><button class="btn small dark" :disabled="busy" @click="send(d)">Send</button>
          <button class="btn small" :disabled="busy" @click="skip(d)">Skip</button></div>
      </div>
      <p v-if="!waiting.length" class="faint small">No replies waiting.</p>
      <p class="faint small">Send asks like any send. <a class="more" :href="manual('7-whatsapp')" target="_blank" rel="noopener noreferrer">More</a></p>
    </section>

    <section class="card panel">
      <div class="between"><h2>Later</h2></div>
      <div v-for="e in later" :key="e.id" class="item inset">
        <b class="gname">{{ e.group }}</b>
        <span class="faint small">{{ e.when }}{{ e.state === "missed" ? " (missed: asks again when you are back)" : "" }}</span>
        <span class="reply">{{ e.text }}</span>
        <div class="steps"><button class="btn small" :disabled="busy" @click="cancel(e)">Cancel</button></div>
      </div>
      <p v-if="!later.length" class="faint small">Nothing scheduled.</p>
    </section>
  </div>
</template>

<style scoped>
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; align-items: stretch; } /* paired cards end level */
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 10px; }
.between h2 { margin: 0; }
.small { font-size: 12px; }
.note { margin: 0 0 8px; color: var(--coral); }
.item { padding: 12px 14px; margin-top: 10px; display: grid; gap: 6px; justify-items: start; }
.gname { font-size: 14px; overflow-wrap: anywhere; }
.reply { font-size: 14px; overflow-wrap: anywhere; }
.steps { display: flex; gap: 10px; flex-wrap: wrap; }
@media (max-width: 900px) { .row2 { grid-template-columns: 1fr; } }
</style>
