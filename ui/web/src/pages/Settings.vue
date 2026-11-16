<!-- Settings: voice (audition all 10, speed, quality), hearing (engine, your names), brain (v1.12; which brains
     can answer now and the screen-picture choice, v1.14), API keys
     (write-only: the page only ever learns whether a key is set), you (name), desktop (the companion, v1.18),
     WhatsApp (v1.19: which community the assistant works in; its groups and their modes; what it sent today). -->
<script setup>
import { onMounted, reactive, ref } from "vue";
import Icon from "../components/Icon.vue";
import Seg from "../components/Seg.vue";
import { api, jarvis } from "../jarvis.js";

const data = reactive({ settings: {}, voices: [], secrets: {}, vocab: [], brains: [], whatsapp: {}, sent: [] });
const keyInput = reactive({});
const newName = ref("");
const saved = ref("");

async function load() {
  // Everything the page shows, in one go.
  Object.assign(data, await api("settings").catch(() => ({})));
  data.vocab = await api("vocab").catch(() => []);
  data.brains = await api("brains").catch(() => []);
  data.whatsapp = await api("whatsapp").catch(() => ({}));
  data.sent = await api("whatsapp_sent").catch(() => []); // kept in Jarvis's memory only, for today
  editLimits();
}
onMounted(load);

async function set(key, value) {
  // Change one setting, show a short "Saved", reload what changed.
  await api("set", { key, value }).catch(() => {});
  flash("Saved");
  await load();
}
function flash(text) { saved.value = text; setTimeout(() => (saved.value = ""), 1800); }
const audition = (voice) => api("audition", { voice }).catch(() => {});
async function saveKey(name) {
  await api("set_secret", { name, value: keyInput[name] || "" }).catch(() => {});
  keyInput[name] = "";
  flash("Key saved");
  await load();
}
async function saveVocab(names) { data.vocab = await api("vocab", { names }).catch(() => data.vocab); flash("Saved"); }
function addName() {
  const name = newName.value.trim();
  if (name) saveVocab([name, ...data.vocab]);
  newName.value = "";
}
const STEPS = [{ value: 2, label: "Fast" }, { value: 4, label: "Balanced" }, { value: 8, label: "Best" }];
const ENGINES = [{ value: "auto", label: "Auto" }, { value: "cloud", label: "Cloud" }, { value: "local", label: "Local" }];
const KEY_LABELS = { ASSEMBLYAI_API_KEY: "AssemblyAI (hearing)", GROQ_API_KEY: "Groq (backup brain, v1.14)",
                     ANTHROPIC_API_KEY: "Anthropic API (optional, later)" };
const ON_OFF = [{ value: true, label: "On" }, { value: false, label: "Off" }];
const MODELS = [{ value: "haiku", label: "Haiku" }, { value: "sonnet", label: "Sonnet" }];
const EFFORTS = [{ value: "low", label: "Quick" }, { value: "medium", label: "Medium" }, { value: "high", label: "Thorough" }];
const PERSONAS = [{ value: "jarvis", label: "Jarvis" }, { value: "plain", label: "Plain" }];
const LISTEN = [{ value: false, label: "Super+Z" }, { value: true, label: "Hands-free" }];
const listenNote = ref("");
async function handsFree(on) {
  // Turn hands-free on/off; Jarvis's answer (e.g. why it can't) is shown under the switch.
  listenNote.value = await api("handsfree", { on }).catch((e) => e.message);
  setTimeout(() => (listenNote.value = ""), 6000);
}
// WhatsApp: switch the assistant to another community (its groups are confirmed again, starting read-only)
const community = ref("");
const waNote = ref("");
async function saveCommunity() {
  try {
    data.whatsapp = { ...data.whatsapp, ...(await api("whatsapp_community", { name: community.value })) };
    community.value = "";
    communityFound.value = false; // a new name must be found in WhatsApp again
    search.value = null;
    found.value = null;
    flash("Community saved");
  } catch (e) {
    waNote.value = e.message;
    setTimeout(() => (waNote.value = ""), 6000);
  }
}
// a group's mode (part 6): what Jarvis may do there. Auto never for the announcements group (your answer, D103)
const MODES = [{ value: "off", label: "Off" }, { value: "read", label: "Read only" },
               { value: "draft", label: "Drafts" }, { value: "auto", label: "Auto" }];
// the limits card (part 6): a working copy you edit, saved in one go (the daemon checks every value)
const limits = reactive({ topics: [], people: [] });
const newTopic = ref("");
const newPerson = ref("");
function editLimits() {
  // Fill the working copy from what Jarvis has saved.
  const l = data.whatsapp.limits || {};
  Object.assign(limits, { max_chars: l.max_chars, max_age_hours: l.max_age_hours, per_check: l.per_check,
                          per_hour: l.per_hour, quiet_from: l.quiet_from, quiet_to: l.quiet_to, undo_minutes: l.undo_minutes,
                          context_messages: data.whatsapp.context_messages,
                          topics: [...(l.always_ask_topics || [])], people: [...(data.whatsapp.always_ask_people || [])] });
}
function addTo(list, name) {
  // Add a topic or a person once (any capitals).
  name = name.trim();
  if (name && !list.some((x) => x.toLowerCase() === name.toLowerCase())) list.push(name);
}
function addTopic() { addTo(limits.topics, newTopic.value); newTopic.value = ""; }
function addPerson() { addTo(limits.people, newPerson.value); newPerson.value = ""; }
async function saveLimits() {
  try {
    const answer = await api("whatsapp_limits", { limits: {
      max_chars: Number(limits.max_chars), max_age_hours: Number(limits.max_age_hours), per_check: Number(limits.per_check),
      per_hour: Number(limits.per_hour), quiet_from: limits.quiet_from, quiet_to: limits.quiet_to,
      undo_minutes: Number(limits.undo_minutes),
      context_messages: Number(limits.context_messages), always_ask_topics: limits.topics, always_ask_people: limits.people } });
    data.whatsapp = { ...data.whatsapp, ...answer };
    editLimits();
    flash("Saved");
  } catch (e) { note(e.message || "Couldn't save the limits"); }
}

// checks by themselves (part 7): off, or every 15 / 30 / 60 minutes (quiet hours respected; says nothing if nothing new)
const PERIODIC = [{ value: "off", label: "Off" }, { value: "15", label: "15 min" }, { value: "30", label: "30 min" },
                  { value: "60", label: "60 min" }];
function periodicValue() {
  const p = data.whatsapp.periodic || {};
  return p.enabled ? String(p.minutes) : "off";
}
async function setPeriodic(value) {
  const p = data.whatsapp.periodic || {};
  try {
    const answer = await api("whatsapp_periodic", { enabled: value !== "off", minutes: value === "off" ? (p.minutes || 30) : Number(value) });
    data.whatsapp = { ...data.whatsapp, ...answer };
    flash("Saved");
  } catch (e) { note(e.message || "Couldn't change that"); }
}

async function setMode(group, mode) {
  try {
    data.whatsapp = { ...data.whatsapp, ...(await api("whatsapp_mode", { group: group.name, mode })) };
    flash("Saved");
  } catch (e) { note(e.message || "Couldn't change that"); }
}
// Two steps (the owner's request): 1. find the typed community in WhatsApp (saved with WhatsApp's own
// spelling when exactly one matches), which unlocks 2. find all its groups, tick them, confirm.
const search = ref(null); // the answer of step 1: {matches, communities, scanned}
const communityFound = ref(false);
const found = ref(null); // step 2: null = not looked yet; [] = none found
const scanned = ref(0);
const ticked = reactive({});
const finding = ref("");  // "" | "community" | "groups": which search is running
function note(text) { waNote.value = text; setTimeout(() => (waNote.value = ""), 8000); }
async function findCommunity() {
  finding.value = "community";
  found.value = null;
  try {
    search.value = await api("whatsapp_find_community");
    communityFound.value = search.value.matches.length === 1;
    if (communityFound.value) data.whatsapp = { ...data.whatsapp, community: search.value.community };
  } catch (e) { note(e.message || "WhatsApp didn't answer in time"); }
  finding.value = "";
}
async function pickCommunity(name) {
  // one of the communities WhatsApp shows: switch to it, then look again (it will match exactly)
  community.value = name;
  await saveCommunity();
  await findCommunity();
}
async function findGroups() {
  finding.value = "groups";
  try {
    const answer = await api("whatsapp_groups");
    found.value = answer.groups;
    scanned.value = answer.scanned;
    for (const g of found.value) ticked[g.name] = true;
  } catch (e) { note(e.message || "WhatsApp didn't answer in time"); }
  finding.value = "";
}
async function confirmGroups() {
  const groups = found.value.filter((g) => ticked[g.name]);
  data.whatsapp = { ...data.whatsapp, ...(await api("whatsapp_confirm", { groups }).catch(() => ({}))) };
  found.value = null;
  flash("Groups saved");
}
const PICTURES = [{ value: "ask", label: "Ask each time" }, { value: "always", label: "Always" }, { value: "never", label: "Never" }];
</script>

<template>
  <div class="page">
    <div class="head rise"><div><h1>Settings</h1><p class="muted">Saved in ~/.jarvis/config — they survive reinstalling Jarvis.</p></div>
      <Transition name="list"><span v-if="saved" class="chip up">{{ saved }}</span></Transition></div>

    <section class="card rise" style="--i: 1">
      <h2>Voice</h2>
      <div class="voices">
        <div v-for="(v, i) in data.voices" :key="v" class="voice card hover" :class="{ on: v === (data.settings.voice?.name) }"
             :style="{ '--i': i }" @click="set('voice.name', v)">
          <div class="vname">{{ v }}</div><div class="faint small">{{ v.startsWith("F") ? "female" : "male" }}</div>
          <button class="play" @click.stop="audition(v)" :aria-label="`Hear ${v}`"><Icon name="play" :size="14" /></button>
        </div>
      </div>
      <div class="controls">
        <label class="ctl"><span class="label">Speed {{ Number(data.settings.voice?.speed ?? 1).toFixed(2) }}×</span>
          <input type="range" min="0.8" max="1.4" step="0.05" :value="data.settings.voice?.speed ?? 1"
                 @change="set('voice.speed', Number($event.target.value))" /></label>
        <div class="ctl"><span class="label">Quality</span>
          <Seg :model-value="data.settings.voice?.steps ?? 4" :options="STEPS" @update:model-value="(v) => set('voice.steps', v)" /></div>
        <div class="ctl"><span class="label">Speak replies</span>
          <Seg :model-value="jarvis.muted ? 'off' : 'on'" :options="[{ value: 'on', label: 'Out loud' }, { value: 'off', label: 'Text only' }]"
               @update:model-value="(v) => api('ask', { text: v === 'off' ? 'text only' : 'voice on' })" /></div>
      </div>
    </section>

    <div class="row2">
      <section class="card rise" style="--i: 2">
        <h2>Hearing</h2>
        <div class="ctl"><span class="label">Speech engine</span>
          <Seg :model-value="data.settings.stt?.engine ?? 'auto'" :options="ENGINES" @update:model-value="(v) => set('stt.engine', v)" /></div>
        <p class="faint small">Auto = cloud (best for names), local Parakeet if the cloud fails. Local = never leaves this PC.</p>
        <div class="ctl"><span class="label">How you start talking</span>
          <Seg :model-value="jarvis.handsFree" :options="LISTEN" @update:model-value="handsFree" /></div>
        <p class="faint small">Hands-free keeps the mic open and listens on this PC for “Jarvis” or “Hey Jarvis”; nothing
          leaves the PC before that. On the speakers it turns on echo cancelling while it runs. Super+Z always works.</p>
        <Transition name="list"><p v-if="listenNote" class="note small">{{ listenNote }}</p></Transition>
        <span class="label">Names Jarvis must hear right</span>
        <form class="add" @submit.prevent="addName"><input class="field grow" v-model="newName" placeholder="Add a contact, chat, app or file name" />
          <button class="btn small dark" type="submit"><Icon name="plus" :size="14" />Add</button></form>
        <TransitionGroup name="list" tag="div" class="names">
          <span v-for="n in data.vocab" :key="n" class="name chip">{{ n }}
            <button @click="saveVocab(data.vocab.filter((x) => x !== n))" :aria-label="`Remove ${n}`"><Icon name="x" :size="12" /></button></span>
        </TransitionGroup>
        <h2 class="gap">Brain</h2>
        <div class="controls">
          <div class="ctl"><span class="label">Model brains</span>
            <Seg :model-value="data.settings.brain?.enabled ?? true" :options="ON_OFF" @update:model-value="(v) => set('brain.enabled', v)" /></div>
          <div class="ctl"><span class="label">Model</span>
            <Seg :model-value="data.settings.brain?.model ?? 'haiku'" :options="MODELS" @update:model-value="(v) => set('brain.model', v)" /></div>
          <div class="ctl"><span class="label">Effort</span>
            <Seg :model-value="data.settings.brain?.effort ?? 'low'" :options="EFFORTS" @update:model-value="(v) => set('brain.effort', v)" /></div>
          <div class="ctl"><span class="label">Manner</span>
            <Seg :model-value="data.settings.brain?.persona ?? 'jarvis'" :options="PERSONAS" @update:model-value="(v) => set('brain.persona', v)" /></div>
        </div>
        <p class="faint small">Claude through your own plan (claude -p). Anything the quick rules don't know goes here; it acts only through the same safety gate.
          Hard requests ("think step by step", "solve this") go to Sonnet.</p>
        <div class="ctl"><span class="label">Picture of your window for Sonnet</span>
          <Seg :model-value="data.settings.privacy?.screen_to_cloud ?? 'ask'" :options="PICTURES" @update:model-value="(v) => set('privacy.screen_to_cloud', v)" /></div>
        <h2 class="gap">Who can answer now</h2>
        <p class="faint small">Tried in this order; when one can't answer, the next one does.</p>
        <div v-for="b in data.brains" :key="b.name" class="brain">
          <span class="chip" :class="b.ok ? 'up' : 'down'">{{ b.ok ? "ready" : "not now" }}</span>
          <b>{{ b.label }}</b><span class="faint small">{{ b.why }}</span>
        </div>
      </section>

      <section class="card rise" style="--i: 3">
        <h2>API keys</h2>
        <p class="faint small">Stored privately in ~/.jarvis/config/secrets.env. This page can set a key but never read one back.</p>
        <form v-for="(isSet, name) in data.secrets" :key="name" class="keyrow" @submit.prevent="saveKey(name)">
          <div><div><Icon name="key" :size="14" /> {{ KEY_LABELS[name] || name }}</div>
            <span class="chip" :class="isSet ? 'up' : ''">{{ isSet ? "set" : "not set" }}</span></div>
          <input class="field" type="password" autocomplete="off" v-model="keyInput[name]" :placeholder="isSet ? 'Replace key' : 'Paste key'" />
          <button class="btn small" type="submit" :disabled="!keyInput[name]">Save</button>
        </form>
        <h2 class="gap">You</h2>
        <form class="add" @submit.prevent="set('user.name', $event.target.elements.name.value)">
          <input class="field grow" name="name" :placeholder="jarvis.userName || 'Your name'" />
          <button class="btn small" type="submit">Save</button></form>
        <h2 class="gap">Desktop</h2>
        <div class="ctl"><span class="label">Desktop character</span>
          <Seg :model-value="data.settings.companion?.enabled ? 'on' : 'off'" :options="[{ value: 'on', label: 'On' }, { value: 'off', label: 'Off' }]"
               @update:model-value="(v) => set('companion.enabled', v === 'on')" /></div>
        <p class="faint small">Takes effect next time Jarvis starts. Pick the character and its look in the bar panel.</p>
      </section>
    </div>

    <section class="card rise" style="--i: 4">
      <h2>WhatsApp</h2>
      <p class="faint small">The assistant works only inside this one community. Its name stays on this computer
        (~/.jarvis/config/whatsapp.toml), never in the project or the logs.</p>
      <div class="ctl"><span class="label">Community</span>
        <b class="community">{{ data.whatsapp.community || "Not chosen yet" }}</b></div>
      <form class="add" @submit.prevent="saveCommunity">
        <input class="field grow" v-model="community" autocomplete="off"
               placeholder="Type or paste the community name (fancy fonts are fine)" />
        <button class="btn small dark" type="submit" :disabled="!community.trim()">Switch</button></form>
      <Transition name="list"><p v-if="waNote" class="note small">{{ waNote }}</p></Transition>
      <p class="faint small">Switching to another community clears its groups: once WhatsApp is connected, Jarvis lists
        the new community's groups for you to confirm, and each one starts read-only.</p>
      <div class="ctl"><span class="label">Groups</span>
        <span class="chip" :class="data.whatsapp.connected ? 'up' : ''">{{ data.whatsapp.connected ? "WhatsApp connected" : "WhatsApp not connected" }}</span></div>
      <div class="steps">
        <button class="btn small" :disabled="!data.whatsapp.connected || !data.whatsapp.community || !!finding" @click="findCommunity">
          {{ finding === "community" ? "Looking through your chats…" : "1. Find my community in WhatsApp" }}</button>
        <button class="btn small" :class="{ dark: communityFound }" :disabled="!communityFound || !!finding" @click="findGroups">
          {{ finding === "groups" ? "Looking through your chats…" : "2. Find all its groups" }}</button>
      </div>
      <p class="faint small">Both look through your whole WhatsApp chat list; WhatsApp may be in the background.</p>
      <div v-if="search" class="found">
        <p v-if="communityFound" class="small"><span class="chip up">found</span> in WhatsApp
          (looked through {{ search.scanned }} chats). Now find its groups.</p>
        <template v-else>
          <p class="small">{{ search.matches.length ? "Several communities match. Pick yours:" :
            `Not found among ${search.scanned} chats. The communities WhatsApp shows (pick yours):` }}</p>
          <button v-for="name in (search.matches.length ? search.matches : search.communities)" :key="name"
                  class="btn small pick" @click="pickCommunity(name)">{{ name }}</button>
          <p v-if="!search.matches.length && !search.communities.length" class="faint small">WhatsApp shows no communities in your chat list.</p>
        </template>
      </div>
      <div v-if="found" class="found">
        <p class="faint small">{{ found.length ? `Found ${found.length} groups among ${scanned} chats. Tick the ones Jarvis may read; each starts read-only.`
                                                 : `No groups of this community among ${scanned} chats.` }}</p>
        <label v-for="g in found" :key="g.name" class="tick">
          <input type="checkbox" v-model="ticked[g.name]" /> {{ g.name }}
          <span v-if="g.announcements" class="faint small">announcements: posts only with your yes</span></label>
        <button v-if="found.length" class="btn small dark" @click="confirmGroups">Confirm these groups</button>
      </div>
      <p v-if="!(data.whatsapp.groups || []).length" class="faint small">None confirmed yet.</p>
      <div v-for="g in data.whatsapp.groups || []" :key="g.name" class="brain">
        <Seg :model-value="g.mode" :options="g.announcements ? MODES.slice(0, 3) : MODES" @update:model-value="(m) => setMode(g, m)" />
        <b>{{ g.name }}</b><span class="faint small">{{ g.announcements ? "announcements: posts only with your yes" : "" }}</span>
      </div>
      <p v-if="(data.whatsapp.groups || []).length" class="faint small">
        Read only: Jarvis reads and tells you what needs you. Drafts: it also prepares replies from your facts and asks
        "send all, or one by one?". Auto: it sends those replies by itself after a 10-second "say stop" countdown, only
        within the limits below. Say "stop WhatsApp" to put every auto group back to drafts.</p>
      <div class="gap"><b>Check WhatsApp by itself</b></div>
      <p class="faint small">Off by default. When on, Jarvis checks your groups on its own, never in quiet hours, in
        standby or while you talk to it, and says something only when there is something new.</p>
      <Seg :model-value="periodicValue()" :options="PERIODIC" @update:model-value="setPeriodic" />
      <div class="gap"><b>Limits for replies sent by themselves</b></div>
      <div class="limits">
        <label>Longest reply (characters)<input class="field" type="number" min="20" max="1000" v-model="limits.max_chars" /></label>
        <label>Only to messages from the last (hours)<input class="field" type="number" min="1" max="48" v-model="limits.max_age_hours" /></label>
        <label>At most per check<input class="field" type="number" min="1" max="10" v-model="limits.per_check" /></label>
        <label>At most per hour<input class="field" type="number" min="1" max="50" v-model="limits.per_hour" /></label>
        <label>Quiet from<input class="field" type="time" v-model="limits.quiet_from" /></label>
        <label>Quiet until<input class="field" type="time" v-model="limits.quiet_to" /></label>
        <label>Messages read per group<input class="field" type="number" min="50" max="100" v-model="limits.context_messages" /></label>
        <label>Delete my sent message within (minutes)<input class="field" type="number" min="1" max="60" v-model="limits.undo_minutes" /></label>
      </div>
      <p class="small">Always ask me about these topics</p>
      <form class="add" @submit.prevent="addTopic">
        <input class="field grow" v-model="newTopic" placeholder="Add a topic (e.g. budget)" />
        <button class="btn small" type="submit"><Icon name="plus" :size="14" />Add</button></form>
      <div class="names"><span v-for="(t, i) in limits.topics" :key="t" class="name chip">{{ t }}
        <button type="button" :aria-label="`Remove ${t}`" @click="limits.topics.splice(i, 1)"><Icon name="x" :size="12" /></button></span></div>
      <p class="small">Always ask me about messages from these people</p>
      <form class="add" @submit.prevent="addPerson">
        <input class="field grow" v-model="newPerson" placeholder="Add a name as WhatsApp shows it" />
        <button class="btn small" type="submit"><Icon name="plus" :size="14" />Add</button></form>
      <div class="names"><span v-for="(p, i) in limits.people" :key="p" class="name chip">{{ p }}
        <button type="button" :aria-label="`Remove ${p}`" @click="limits.people.splice(i, 1)"><Icon name="x" :size="12" /></button></span></div>
      <p v-if="!limits.people.length" class="faint small">Nobody yet.</p>
      <div class="steps"><button class="btn small dark" @click="saveLimits">Save limits</button>
        <button class="btn small" @click="editLimits">Undo changes</button></div>
      <div class="sent-head gap"><b>Sent today</b>
        <button class="btn small" @click="load">Refresh</button></div>
      <p class="faint small">What Jarvis sent for you today, each after your yes. Kept in memory only: gone when Jarvis restarts.
        Say "undo that" or "delete my last message" within {{ data.whatsapp.limits?.undo_minutes ?? 10 }} minutes of a
        send to delete it for everyone (you'll be asked first).</p>
      <p v-if="!data.sent.length" class="faint small">Nothing sent today.</p>
      <div v-for="(s, i) in data.sent" :key="i" class="sent">
        <span class="faint small">{{ s.time }}</span>
        <span class="chip" :class="s.deleted ? 'down' : s.status === 'sent' ? 'up' : ''">
          {{ s.deleted ? "deleted" : s.status === "sent" ? "sent" : "no tick yet" }}</span>
        <span><b>{{ s.group }}</b><br />{{ s.text }}</span>
      </div>
    </section>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; }
.voices { display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)); gap: 12px; margin-bottom: 18px; }
.voice { cursor: pointer; padding: 14px; display: grid; gap: 2px; position: relative; animation: rise 0.6s var(--ease) both;
         animation-delay: calc(var(--i) * 40ms); }
.voice.on { background: linear-gradient(180deg, var(--choc-700), var(--choc-900)); color: var(--on-choc); box-shadow: var(--shadow-choc); }
.voice.on .faint { color: var(--on-choc-2); }
.vname { font-size: 20px; font-weight: 600; }
.play { position: absolute; right: 10px; top: 50%; transform: translateY(-50%); width: 32px; height: 32px; border-radius: 50%;
        border: 0; cursor: pointer; display: grid; place-items: center; color: var(--choc-800);
        background: linear-gradient(180deg, #fbf8f4, #e6ddd0); box-shadow: var(--shadow-card); transition: transform var(--fast) var(--ease); }
.play:active { transform: translateY(-50%) scale(0.9); }
.controls { display: flex; gap: 28px; flex-wrap: wrap; align-items: flex-end; }
.ctl { display: grid; gap: 8px; margin-bottom: 8px; justify-items: start; }
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; align-items: start; }
.small { font-size: 12px; }
.gap { margin-top: 22px; }
.brain { display: grid; grid-template-columns: auto auto 1fr; gap: 10px; align-items: center; padding: 6px 0; font-size: 14px; }
@media (max-width: 640px) { .brain { grid-template-columns: auto 1fr; } .brain .small { grid-column: 1 / -1; } }
.add { display: flex; gap: 8px; margin: 10px 0 12px; }
.grow { flex: 1; }
.community { font-size: 16px; overflow-wrap: anywhere; }
.found { display: grid; gap: 8px; margin: 12px 0; justify-items: start; }
.steps { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 8px; }
.pick { overflow-wrap: anywhere; text-align: left; }
.limits { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 10px 16px; margin: 10px 0 14px; }
.limits label { display: grid; gap: 6px; font-size: 13px; }
.sent-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.sent { display: grid; grid-template-columns: auto auto 1fr; gap: 10px; align-items: start; padding: 6px 0; font-size: 14px;
        overflow-wrap: anywhere; border-bottom: 1px solid rgba(80, 55, 35, 0.07); }
.tick { display: flex; gap: 10px; align-items: center; font-size: 14px; overflow-wrap: anywhere; }
.names { display: flex; flex-wrap: wrap; gap: 8px; }
.name { height: 28px; padding: 0 6px 0 12px; font-weight: 500; color: var(--ink); background: var(--cream-2); box-shadow: var(--shadow-card); }
.name button { border: 0; background: none; cursor: pointer; color: var(--ink-3); display: grid; place-items: center; padding: 2px; }
.name button:hover { color: var(--red); }
.keyrow { display: grid; grid-template-columns: 1fr 1.2fr auto; gap: 10px; align-items: center; padding: 10px 0;
          border-bottom: 1px solid rgba(80, 55, 35, 0.07); font-size: 14px; }
.keyrow .chip { margin-top: 4px; }
input[type="range"] { -webkit-appearance: none; appearance: none; width: 220px; height: 8px; border-radius: 99px;
                      background: var(--cream-3); box-shadow: var(--shadow-inset); }
input[type="range"]::-webkit-slider-thumb { -webkit-appearance: none; width: 22px; height: 22px; border-radius: 50%; cursor: pointer;
                      background: linear-gradient(180deg, var(--choc-700), var(--choc-900)); box-shadow: var(--shadow-choc); }
input[type="range"]::-moz-range-thumb { width: 22px; height: 22px; border-radius: 50%; border: 0; cursor: pointer;
                      background: linear-gradient(180deg, var(--choc-700), var(--choc-900)); box-shadow: var(--shadow-choc); }
@media (max-width: 900px) { .row2 { grid-template-columns: 1fr; } .keyrow { grid-template-columns: 1fr; } }
</style>
