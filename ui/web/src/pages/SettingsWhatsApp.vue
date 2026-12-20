<!-- Settings → WhatsApp (v1.19, own file since D118 so Settings.vue stays small): which communities and other groups the
     assistant works in (the WhatsAppChats component, D312: a row per community); "Watch my groups" and what was sent today;
     the confirmed groups as tiles with their mode and a remove button (filtered, in pages); the Waiting and Later lists (WhatsAppWaiting, D314); how you text (F451: the summary Jarvis wrote from your messages in every chat, with Forget); the limits for replies sent by themselves; topics that always ask and a rule per person (D314).
     Loads its own data. Emits "saved" with a short text for the page's "Saved" chip. -->
<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import WhatsAppChats from "../components/WhatsAppChats.vue"; // the communities and other groups you choose (D312)
import WhatsAppWaiting from "../components/WhatsAppWaiting.vue"; // ready replies and scheduled sends (D314)
import Icon from "../components/Icon.vue";
import { confirm } from "../components/Confirm.vue"; // D262: removing asks first
import PageSlide from "../components/PageSlide.vue";
import Pager from "../components/Pager.vue";
import Dropdown from "../components/Dropdown.vue"; // D275: the deck's own choice list
import Seg from "../components/Seg.vue";
import TimeField from "../components/TimeField.vue"; // D260: the deck's own time picker
import { api, counted, manual, paged } from "../jarvis.js";

const emit = defineEmits(["saved"]);
const whatsapp = ref({});
const sent = ref([]);
const style = ref({}); // F451: {summary, made_at, messages, needs}

async function load() {
  // The assistant's settings, what it sent today (kept in Jarvis's memory only) and how you text.
  whatsapp.value = await api("whatsapp").catch(() => ({}));
  sent.value = await api("whatsapp_sent").catch(() => []);
  style.value = await api("whatsapp_style").catch(() => ({}));
  brain.value = (await api("settings").catch(() => ({}))).settings?.whatsapp?.model || "sonnet";
  editLimits();
}
onMounted(load);
const merge = (answer) => (whatsapp.value = { ...whatsapp.value, ...answer }); // the daemon answers with what changed
const waNote = ref("");
function note(text) { waNote.value = text; setTimeout(() => (waNote.value = ""), 8000); }

// ---------- groups: tiles with their mode, a mode filter, 9 per page ----------
// a group's mode (part 6): what Jarvis may do there. Auto never for the announcements group (your answer, D103)
const MODES = [{ value: "off", label: "Off" }, { value: "read", label: "Read only" },
               { value: "draft", label: "Drafts" }, { value: "auto", label: "Auto" }];
const groups = computed(() => whatsapp.value.groups || []);
const mode = ref("all");
const MODE_FILTER = computed(() => counted([{ value: "all", label: "All" }, ...MODES], groups.value, (g) => g.mode));
const shownGroups = computed(() => mode.value === "all" ? groups.value : groups.value.filter((g) => g.mode === mode.value));
const groupPages = paged(shownGroups, 9);
async function removeGroup(group) {
  // A confirmed group is removed from its tile (the Chats card lists only communities, so no name shows twice).
  if (!(await confirm({ title: "Remove this group?", text: "The assistant stops reading and sending there.", yes: "Remove" }))) return;
  try {
    merge(await api("whatsapp_remove_group", { group: group.name }));
    emit("saved", "Group removed");
  } catch (e) { note(e.message || "Couldn't remove that"); }
}
async function setJoin(group, value) {
  // D319, D322: Jarvis joins this Auto group's light conversations like a member (it stays out of sensitive topics)
  try {
    merge(await api("whatsapp_join", { group: group.name, on: value === "on" }));
    emit("saved", "Saved");
  } catch (e) { note(e.message || "Couldn't change that"); }
}
const JOIN_SEND = [{ value: "off", label: "Suggest first" }, { value: "on", label: "Send by itself" }];
async function setMode(group, value) {
  try {
    merge(await api("whatsapp_mode", { group: group.name, mode: value }));
    emit("saved", "Saved");
  } catch (e) { note(e.message || "Couldn't change that"); }
}

// ---------- "Watch my groups" (D114, F77): on = periodic AND real-time checks with auto replies; off = none ----------
const PERIODIC = [{ value: "off", label: "Off" }, { value: "on", label: "On" }];
// D327: the model that reads your groups and writes the replies (whatsapp.model): Sonnet reads a chat best
const BRAINS = [{ value: "sonnet", label: "Sonnet" }, { value: "haiku", label: "Haiku" }];
const brain = ref("sonnet");
async function setBrain(value) {
  brain.value = value;
  await api("set", { key: "whatsapp.model", value }).catch(() => {});
}
const periodic = computed(() => ((whatsapp.value.periodic || {}).enabled ? "on" : "off"));
// how often a check runs by itself: the same choices as the phone app (the daemon allows only these)
const EVERY = [{ value: 5, label: "Every 5 min" }, { value: 15, label: "Every 15 min" },
  { value: 30, label: "Every 30 min" }, { value: 60, label: "Every hour" }];
const minutes = computed(() => (whatsapp.value.periodic || {}).minutes ?? 5);
const everyText = computed(() => (minutes.value === 60 ? "every hour" : `every ${minutes.value} min`));
async function setPeriodic(value, every = minutes.value) {
  // the switch keeps the interval you chose (it used to send 5 and undo the phone's choice)
  try {
    merge(await api("whatsapp_periodic", { enabled: value === "on", minutes: every }));
    emit("saved", "Saved");
  } catch (e) { note(e.message || "Couldn't change that"); }
}
const sentPages = paged(sent, 4);

// ---------- limits (part 6): a working copy you edit, saved in one go (the daemon checks every value) ----------
const limits = reactive({ topics: [] });
const newTopic = ref("");
const newPerson = ref("");
const RULES = [{ value: "ask", label: "Always ask me" }, { value: "draft", label: "Draft, never send" },
               { value: "skip", label: "Leave out of summaries" }];
function editLimits() {
  // Fill the working copy from what Jarvis has saved.
  const l = whatsapp.value.limits || {};
  Object.assign(limits, { max_chars: l.max_chars, max_age_hours: l.max_age_hours,
                          per_hour: l.per_hour, quiet_from: l.quiet_from, quiet_to: l.quiet_to, undo_minutes: l.undo_minutes,
                          context_messages: whatsapp.value.context_messages, read_media: !!whatsapp.value.read_media,
                          join_send: !!whatsapp.value.join_send,
                          topics: [...(l.always_ask_topics || [])] });
}
function addTopic() {
  // Add a topic once (any capitals).
  const name = newTopic.value.trim();
  if (name && !limits.topics.some((x) => x.toLowerCase() === name.toLowerCase())) limits.topics.push(name);
  newTopic.value = "";
}
async function savePeople(people) {
  // D314: each change to the list of people is saved at once (the daemon checks it); a refusal shows its reason.
  try { merge(await api("whatsapp_people", { people })); emit("saved", "Saved"); }
  catch (e) { note(e.message || "Couldn't save the people"); }
}
function addPerson() {
  // A new person starts with "Always ask me", the safest rule; the same name twice is ignored (any capitals).
  const name = newPerson.value.trim();
  const people = whatsapp.value.people || [];
  newPerson.value = "";
  if (name && !people.some((p) => p.name.toLowerCase() === name.toLowerCase())) savePeople([...people, { name, rule: "ask" }]);
}
const setRule = (index, rule) => savePeople((whatsapp.value.people || []).map((p, i) => (i === index ? { ...p, rule } : p)));
const removePerson = (index) => savePeople((whatsapp.value.people || []).filter((_, i) => i !== index));
// ---------- how you text (F451): written by Jarvis from your own messages in every chat ----------
const styleLines = computed(() => (style.value.summary || "").split("\n").map((l) => l.replace(/^- /, "")).filter(Boolean));
async function forgetStyle() {
  if (!(await confirm({ title: "Forget how you text?", text: "Jarvis writes it again from your messages later.", yes: "Forget" }))) return;
  try {
    await api("whatsapp_style_forget");
    style.value = await api("whatsapp_style").catch(() => ({}));
    emit("saved", "Forgotten");
  } catch (e) { note(e.message || "Couldn't forget it"); }
}

async function saveLimits() {
  try {
    merge(await api("whatsapp_limits", { limits: {
      max_chars: Number(limits.max_chars), max_age_hours: Number(limits.max_age_hours),
      per_hour: Number(limits.per_hour), quiet_from: limits.quiet_from, quiet_to: limits.quiet_to,
      undo_minutes: Number(limits.undo_minutes),
      context_messages: Number(limits.context_messages), read_media: !!limits.read_media, join_send: !!limits.join_send,
      always_ask_topics: limits.topics } }));
    editLimits();
    emit("saved", "Saved");
  } catch (e) { note(e.message || "Couldn't save the limits"); }
}
</script>

<template>
  <div class="wa">
    <Transition name="pop"><p v-if="waNote" class="card note">{{ waNote }}</p></Transition>

    <div class="row2">
      <!-- the communities and other groups (its own file) -->
      <WhatsAppChats :whatsapp="whatsapp" @changed="merge" @saved="(text) => emit('saved', text)" />

      <!-- watching, and what was sent today -->
      <section class="card panel">
        <div class="between"><h2>Watch my groups</h2>
          <div class="watch">
            <Dropdown :model-value="minutes" :options="EVERY" label="How often to check"
                      @change="(every) => setPeriodic(periodic, every)" />
            <Seg :model-value="periodic" :options="PERIODIC" @update:model-value="setPeriodic" />
          </div></div>
        <p class="faint small">On: checks {{ everyText }} and replies in Auto groups (not in quiet hours). Off: only when you ask.</p>
        <div class="between gap"><h2>Sent today</h2><button class="btn small" @click="load">Refresh</button></div>
        <PageSlide :p="sentPages"><div>
          <div v-for="(s, i) in sentPages.shown" :key="i" class="sent">
            <span class="faint small mono">{{ s.time }}</span>
            <span class="chip" :class="s.deleted ? 'down' : s.status === 'sent' ? 'up' : ''">
              {{ s.deleted ? "deleted" : s.status === "sent" ? "sent" : "no tick yet" }}</span>
            <span><b>{{ s.group }}</b><br />{{ s.text }}</span>
          </div>
        </div></PageSlide>
        <p v-if="!sent.length" class="faint small">Nothing sent today.</p>
        <p class="faint small">Sent only after your yes. "Undo that" within {{ whatsapp.limits?.undo_minutes ?? 10 }} min deletes it.</p>
        <Pager :p="sentPages" />
      </section>
    </div>

    <!-- the groups, as tiles -->
    <!-- the ready replies and the scheduled sends (its own file) -->
    <WhatsAppWaiting @saved="(text) => emit('saved', text)" />

    <section class="card panel">
      <div class="between"><h2>Groups</h2><Seg v-if="groups.length" v-model="mode" :options="MODE_FILTER" /></div>
      <p v-if="!groups.length" class="faint small">None confirmed yet. Find them in Chats above.</p>
      <PageSlide :p="groupPages" :k="mode"><div class="tiles">
        <div v-for="g in groupPages.shown" :key="g.name" class="tile inset" :class="{ auto: g.mode === 'auto' }">
          <div class="gtop"><div class="gname" :title="g.name"><i v-if="g.mode === 'auto'" class="led"></i>{{ g.name }}</div>
            <button type="button" class="drop" :aria-label="`Remove ${g.name}`" @click="removeGroup(g)"><Icon name="x" :size="12" /></button></div>
          <span class="faint small">{{ g.community || "Other groups" }}<template v-if="g.archived"> · archived</template></span>
          <span v-if="g.announcements" class="faint small">announcements: posts only with your yes</span>
          <Seg :model-value="g.mode" :options="g.announcements ? MODES.slice(0, 3) : MODES" @update:model-value="(m) => setMode(g, m)" />
          <div v-if="g.mode === 'auto' && !g.announcements" class="between"><span class="faint small">Join in</span>
            <Seg :model-value="g.join ? 'on' : 'off'" :options="PERIODIC" @update:model-value="(v) => setJoin(g, v)" /></div>
        </div>
      </div></PageSlide>
      <p v-if="groups.length" class="faint small legend">
        <b>Read only</b>: tells you what needs you. <b>Drafts</b>: writes replies, you send. <b>Auto</b>: sends everyday replies;
        anything sensitive comes to you. <b>Join in</b>: takes part in light talk like a friend. <a class="more" :href="manual('7-whatsapp')" target="_blank" rel="noopener noreferrer">More</a></p>
      <Pager :p="groupPages" />
    </section>

    <section class="card panel">
      <div class="between"><h2>How you text</h2>
        <button v-if="styleLines.length" class="btn small" @click="forgetStyle">Forget</button></div>
      <ul v-if="styleLines.length" class="style"><li v-for="(line, i) in styleLines" :key="i">{{ line }}</li></ul>
      <p v-else class="faint small">Written once Jarvis has {{ style.needs ?? 30 }} of your messages
        ({{ style.messages ?? 0 }} so far).</p>
      <div class="between"><span>Reads your groups and writes the replies</span>
        <Seg :model-value="brain" :options="BRAINS" @update:model-value="setBrain" /></div>
      <p class="faint small">Learned from your messages in every group Jarvis reads; every reply is written this way.</p>
    </section>

    <div class="row2">
      <section class="card panel">
        <h2>Limits for replies sent by themselves</h2>
        <div class="limits">
          <label>Longest reply (characters)<input class="field" type="number" min="20" max="1000" v-model="limits.max_chars" /></label>
          <label>Only to messages from the last (hours)<input class="field" type="number" min="1" max="48" v-model="limits.max_age_hours" /></label>
          <label>At most per hour<input class="field" type="number" min="1" max="200" v-model="limits.per_hour" /></label>
          <label>Quiet from<TimeField v-model="limits.quiet_from" label="Quiet from" /></label>
          <label>Quiet until<TimeField v-model="limits.quiet_to" label="Quiet until" /></label>
          <label>Messages read per group<input class="field" type="number" min="50" max="100" v-model="limits.context_messages" /></label>
          <label>Delete my sent message within (minutes)<input class="field" type="number" min="1" max="60" v-model="limits.undo_minutes" /></label>
        </div>
        <div class="between"><span>Read voice notes and pictures</span>
          <Seg :model-value="limits.read_media ? 'on' : 'off'" :options="PERIODIC" @update:model-value="(v) => (limits.read_media = v === 'on')" /></div>
        <p class="faint small">On: voice notes (played once, the sender sees it) go to Groq, pictures and PDFs to Claude.</p>
        <div class="between"><span>Join-ins</span>
          <Seg :model-value="limits.join_send ? 'on' : 'off'" :options="JOIN_SEND" @update:model-value="(v) => (limits.join_send = v === 'on')" /></div>
        <div class="steps end"><button class="btn small dark" @click="saveLimits">Save limits</button>
          <button class="btn small" @click="editLimits">Undo changes</button></div>
      </section>

      <section class="card panel">
        <h2>Always ask me about</h2>
        <p class="faint small lead">These never get an automatic reply, even in Auto groups.</p>
        <span class="label">These topics</span>
        <form class="add" @submit.prevent="addTopic">
          <input class="field grow" v-model="newTopic" placeholder="Add a topic (e.g. budget)" />
          <button class="btn small" type="submit"><Icon name="plus" :size="14" />Add</button></form>
        <div class="names"><span v-for="(t, i) in limits.topics" :key="t" class="name chip">{{ t }}
          <button type="button" :aria-label="`Remove ${t}`" @click="limits.topics.splice(i, 1)"><Icon name="x" :size="12" /></button></span></div>
        <p v-if="!limits.topics.length" class="faint small">No topics yet.</p>
        <span class="label later">A rule for each person</span>
        <form class="add" @submit.prevent="addPerson">
          <input class="field grow" v-model="newPerson" placeholder="Add a name as WhatsApp shows it" />
          <button class="btn small" type="submit"><Icon name="plus" :size="14" />Add</button></form>
        <div v-for="(p, i) in whatsapp.people || []" :key="p.name" class="person">
          <span class="pname">{{ p.name }}</span>
          <Dropdown :modelValue="p.rule" :options="RULES" :label="`Rule for ${p.name}`" @change="(rule) => setRule(i, rule)" />
          <button type="button" class="drop" :aria-label="`Remove ${p.name}`" @click="removePerson(i)"><Icon name="x" :size="12" /></button></div>
        <p v-if="!(whatsapp.people || []).length" class="faint small">Nobody yet.</p>
        <p class="faint small end">Topics are saved with "Save limits"; people at once.</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.style { margin: 0; padding-left: 1.1em; display: grid; gap: 4px; }
.wa { display: grid; gap: 18px; }
.note { padding: 12px 16px; margin: 0; }
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; align-items: stretch; } /* paired cards end level */
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 10px; }
.between h2 { margin: 0; }
.small { font-size: 12px; }
.gap { margin-top: 18px; }
.watch { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.later { display: block; margin-top: 16px; }
.lead { margin: 0 0 14px; }
.end { margin-top: auto; padding-top: 10px; } /* sits at the card's bottom, level with its partner */
.add { display: flex; gap: 8px; margin: 10px 0 8px; }
.grow { flex: 1; }
.steps { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 4px; }
.sent { display: grid; grid-template-columns: auto auto 1fr; gap: 10px; align-items: start; padding: 8px 0; font-size: 14px;
        overflow-wrap: anywhere; border-bottom: 1px solid var(--line); }
.tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 10px; }
/* the mode switch at the tile's bottom, so tiles of a row line up even when one has a note (D257) */
.tile { padding: 12px 14px; display: grid; gap: 8px; justify-items: start; align-content: space-between; min-width: 0; }
.tile.auto { box-shadow: var(--shadow-inset), 0 0 0 1px var(--led-glow); } /* auto groups send by themselves: lit */
.gtop { display: flex; align-items: center; justify-content: space-between; gap: 8px; width: 100%; min-width: 0; }
.gname { display: flex; align-items: center; gap: 8px; max-width: 100%; font-weight: 600; font-size: 14px;
         overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.legend { margin: 14px 0 0; line-height: 1.5; }
.limits { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 10px 16px; margin: 4px 0 6px; }
.limits label { display: grid; gap: 6px; font-size: 13px; }
.names { display: flex; flex-wrap: wrap; gap: 8px; }
.name { height: 28px; padding: 0 6px 0 12px; font-weight: 500; color: var(--text); background: var(--grid); }
.name button { border: 0; background: none; cursor: pointer; color: var(--ink-3); display: grid; place-items: center; padding: 2px; }
.name button:hover { color: var(--red); }
.person { display: grid; grid-template-columns: 1fr minmax(150px, 190px) auto; gap: 10px; align-items: center; padding: 6px 0;
          border-bottom: 1px solid var(--line); }
.pname { font-size: 14px; overflow-wrap: anywhere; }
.drop { border: 0; background: none; cursor: pointer; color: var(--ink-3); display: grid; place-items: center; padding: 2px; }
.drop:hover { color: var(--red); }
@media (max-width: 900px) { .row2 { grid-template-columns: 1fr; } }
</style>
