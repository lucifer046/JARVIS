<!-- Settings pages (D118; D255: each one is its own page in the shell's sidebar, which picks it through jarvis.js
     `ui.settingsTab`). One component holds them, so they share the settings load and the "Saved" chip:
       voice      audition all 10 voices, speed, quality, out loud / text only            (sidebar: Jarvis → Voice)
       hearing    push-to-talk or hands-free | the names Jarvis must hear right            (Jarvis → Hearing)
       brain      model brains, model, effort, manner, who answers questions (D226) | who can answer now   (Jarvis → Brain)
       shortcuts  Jarvis's keyboard shortcuts, each changeable (SettingsKeys.vue, D218)    (Jarvis → Shortcuts)
       day        the work limit, speaking up, briefing (SettingsDay.vue, D183)            (Your day)
       whatsapp   community, groups, limits (SettingsWhatsApp.vue, v1.19)                  (WhatsApp → Community & groups)
       whatsapp-setup  connecting WhatsApp (components/BrowserSetup.vue part="whatsapp")    (WhatsApp → Setup)
       browser    the browser setup checklist (components/BrowserSetup.vue, D246)          (Browser → Setup)
       devices    phone access and pairing (Devices.vue, D186)                              (Phone)
       privacy    pictures of your screen and the screen agent's looks                      (Safety → Privacy)
       you        the desktop character (picking it here = the bar panel's switch), your name and the colours (You → Profile & look)
       keys       API keys (write-only: the page only learns whether a key is set)         (You → API keys)
     Cards side by side end level. -->
<script>
// Each page's heading and the line under it. Exported so the shell can check its sidebar names a page for each.
export const SECTIONS = [
  { value: "voice", title: "Voice", about: "How Jarvis sounds." },
  { value: "hearing", title: "Hearing", about: "How Jarvis listens, and the names it must hear right." },
  { value: "brain", title: "Brain", about: "Which model answers, and how hard it thinks." },
  { value: "shortcuts", title: "Shortcuts", about: "Jarvis's keyboard shortcuts." },
  { value: "day", title: "Your day", about: "The work limit, what Jarvis may bring up by itself, and the briefing." },
  { value: "whatsapp", title: "WhatsApp", about: "The community Jarvis works in, its groups and the limits on replies." },
  { value: "whatsapp-setup", title: "WhatsApp setup", about: "Connect WhatsApp Web once." },
  { value: "browser", title: "Browser setup", about: "Get Jarvis working in your Chrome once." },
  { value: "devices", title: "Phone", about: "Control Jarvis from your Android phone on your Wi-Fi; away from home with Tailscale (optional)." },
  { value: "privacy", title: "Privacy", about: "What Jarvis may show Claude of your screen." },
  { value: "you", title: "Profile & look", about: "Your name, the desktop character and the colours." },
  { value: "keys", title: "API keys", about: "Saved privately on this computer; this page can set a key, never read one." },
];
</script>

<script setup>
import { computed, onMounted, reactive, ref, watch } from "vue";
import Icon from "../components/Icon.vue";
import PageSlide from "../components/PageSlide.vue";
import Pager from "../components/Pager.vue";
import Dropdown from "../components/Dropdown.vue"; // D275: never the browser's <select>
import Seg from "../components/Seg.vue";
import { confirm } from "../components/Confirm.vue"; // D262: ask before removing
import { api, jarvis, look, manual, paged, setSkin, ui } from "../jarvis.js";
import BrowserSetup from "../components/BrowserSetup.vue"; // D246: Settings → Browser
import Devices from "./Devices.vue";
import SettingsDay from "./SettingsDay.vue";
import SettingsKeys from "./SettingsKeys.vue";
import SettingsWhatsApp from "./SettingsWhatsApp.vue";

const emit = defineEmits(["go"]); // a setup page's links to another page (Browser → Setup, WhatsApp → Community)
// a section further down the sidebar slides in from the right
const sectionTurn = ref("turn-on");
const here = computed(() => SECTIONS.find((s) => s.value === ui.settingsTab) || SECTIONS[0]);

const data = reactive({ settings: {}, voices: [], secrets: {}, key_health: {}, vocab: [], brains: [] });
// F493: the keys Jarvis can ask their service about (Test), and each key's chip: set, not set or not working
const CHECKABLE = ["GROQ_API_KEY", "ASSEMBLYAI_API_KEY"];
const keyBad = (name) => data.secrets[name] && data.key_health[name]?.ok === false;
const keyChip = (name) => (keyBad(name) ? { cls: "down", text: "not working" }
  : data.secrets[name] ? { cls: "up", text: "set" } : { cls: "", text: "not set" });
const testing = ref("");
async function testKey(name) {
  testing.value = name;
  const answer = await api("check_secret", { name }).catch((error) => `couldn't check: ${error.message || error}`);
  testing.value = "";
  flash(answer === "ok" ? "The key works" : answer === "refused" ? "The key was refused" : answer);
  await load();
}
const keyInput = reactive({});
const newName = ref("");
const saved = ref("");

async function load() {
  // Everything this page shows (WhatsApp loads its own).
  Object.assign(data, await api("settings").catch(() => ({})));
  data.vocab = await api("vocab").catch(() => []);
  data.brains = await api("brains").catch(() => []);
}
onMounted(load);
const sectionOrder = (id) => SECTIONS.findIndex((s) => s.value === id);
watch(() => ui.settingsTab, (now, before) => (sectionTurn.value = sectionOrder(now) >= sectionOrder(before) ? "turn-on" : "turn-back"));
// A setting changed somewhere else (by voice, the bar panel or `ctl`): show it without a page refresh.
watch(() => jarvis.settingAt, load);

async function set(key, value) {
  // Change one setting, show a short "Saved", reload what changed.
  await api("set", { key, value }).catch(() => {});
  flash("Saved");
  await load();
}
function flash(text) { saved.value = text; setTimeout(() => (saved.value = ""), 1800); }
const audition = (voice) => api("audition", { voice }).catch(() => {});
// "F2" -> "Female 2" (the 10 voice slots: F1-F5 female, M1-M5 male)
const voiceName = (v) => `${v.startsWith("F") ? "Female" : "Male"} ${v.slice(1)}`;
// "gsk_ab12…9xyz (56 characters)": enough of a pasted key to see it is the right one, never the whole of it
const masked = (key) => `${key.length > 12 ? `${key.slice(0, 4)}…${key.slice(-4)}` : "•".repeat(key.length)} (${key.length} characters)`;
async function saveKey(name) {
  // F342: every key asks first, a new one too, and shows the pasted key masked so a wrong paste is caught; replacing
  // one that is set says the old one is gone. The daemon refuses a key with spaces or line breaks inside.
  const value = (keyInput[name] || "").trim(), label = KEY_LABELS[name] || name;
  if (!value) return;
  const replacing = data.secrets[name];
  if (!(await confirm({ title: replacing ? `Replace the ${label} key?` : `Save the ${label} key?`,
      yes: replacing ? "Replace" : "Save", danger: !!replacing,
      text: `Key: ${masked(value)}.${replacing ? " The saved key is overwritten; this page can't show the old one." : ""}` }))) return;
  try {
    const answer = await api("set_secret", { name, value });
    keyInput[name] = "";
    // F493: a key that can be checked is checked as it is saved: "saved (refused)" means it doesn't work
    flash(String(answer).includes("refused") ? "Saved, but the service refused this key" : "Key saved");
  } catch (error) {
    flash(`Not saved: ${error.message || error}`);  // the key stays in the box to fix it
  }
  await load();
}

// ---------- the names Jarvis must hear right: chips, 30 per page ----------
async function removeName(name) {
  if (await confirm({ title: `Remove ${name}?`, text: "The speech engine is no longer told to listen for it.", yes: "Remove" }))
    saveVocab(data.vocab.filter((x) => x !== name));
}
async function saveVocab(names) { data.vocab = await api("vocab", { names }).catch(() => data.vocab); flash("Saved"); }
function addName() {
  const name = newName.value.trim();
  if (name) saveVocab([name, ...data.vocab]);
  newName.value = "";
}
const vocab = computed(() => data.vocab);
const namePages = paged(vocab, 30);

const KEY_LABELS = { ASSEMBLYAI_API_KEY: "AssemblyAI (hearing)",
                     GROQ_API_KEY: "Groq (hearing: Hindi and Hinglish, WhatsApp voice notes)",
                     ANTHROPIC_API_KEY: "Anthropic API (optional, later)",
                     NTFY_TOPIC: "ntfy topic (phone notifications, v1.26)" };
// v1.41 (D273): the calendars' addresses are set in Settings → Day → Calendars, each beside its Chrome profile
const apiKeys = computed(() => Object.fromEntries(Object.entries(data.secrets).filter(([name]) => !name.startsWith("CALENDAR_ICS"))));
// the voice's steps (D227): more is clearer and slower
const STEPS = [{ value: 2, label: "Fast" }, { value: 4, label: "Balanced" }, { value: 8, label: "Best" }];
const ON_OFF = [{ value: true, label: "On" }, { value: false, label: "Off" }];
const MODELS = [{ value: "haiku", label: "Haiku" }, { value: "sonnet", label: "Sonnet" }];
// D226: who answers questions, and how long it thinks (named as Claude names them)
const QUESTION_EFFORTS = [{ value: "low", label: "Low" }, { value: "medium", label: "Medium" }, { value: "high", label: "High" }];
const EFFORTS = [{ value: "low", label: "Quick" }, { value: "medium", label: "Medium" }, { value: "high", label: "Thorough" }];
// v1.39: how Jarvis addresses you, picked in the deck's own dropdown (D275)
const GENDERS = [{ value: "", label: "Not set" }, { value: "male", label: "Male (sir)" }, { value: "female", label: "Female (ma'am)" }];
// v1.42: the manner is shown under the assistant's own name (its value stays "jarvis")
const PERSONAS = computed(() => [{ value: "jarvis", label: jarvis.name }, { value: "plain", label: "Plain" }]);
// the talk key as this computer names it (D305: Cmd+Option+Z on a Mac)
const LISTEN = computed(() => [{ value: false, label: jarvis.talkKey || "Talk key" }, { value: true, label: "Hands-free" }]);
const PICTURES = [{ value: "ask", label: "Ask each time" }, { value: "always", label: "Always" }, { value: "never", label: "Never" }];
// the screen agent's pictures (v1.30, D141): ask once after each start of Jarvis, or never ask
const AGENT_LOOKS = [{ value: "ask", label: "Ask after each start" }, { value: "allow", label: "Don't ask" }];
// the desktop characters (v1.18, D111); an old name (auren, veyra, orb) counts as Jarvis, as on the desktop
// companion.size (D167, bug F148): the same three sizes as the bar panel; the character changes at once
const SIZES = [{ value: "small", label: "Small" }, { value: "medium", label: "Medium" }, { value: "large", label: "Large" }];
const CHARACTERS = [{ value: "jarvis", label: "Jarvis", colours: "navy · brass · cyan" },
                    { value: "owl", label: "Owl", colours: "brown · cream · purple" },
                    { value: "panda", label: "Panda", colours: "black · white · green" },
                    { value: "penguin", label: "Penguin", colours: "navy · orange · red" }];
const character = computed(() => {
  const name = data.settings.companion?.character || jarvis.character;
  return CHARACTERS.some((c) => c.value === name) ? name : "jarvis";
});
function pickCharacter(name) {
  // the same setting the bar panel changes; the companion swaps at once and the setting event recolours this page
  if (name !== character.value) set("companion.character", name);
}
// the colours: follow the desktop character (default) or pin one character's palette (D253)
// named by colour like the top bar's switch (D259): Jarvis's palette is Cyan, Panda's Bamboo, Owl's Ember, Penguin's Ice
const COLOURS = [{ value: "auto", label: "My character" }, { value: "jarvis", label: "Cyan" }, { value: "panda", label: "Bamboo" },
                 { value: "owl", label: "Ember" }, { value: "penguin", label: "Ice" }];
const listenNote = ref("");
async function handsFree(on) {
  // Turn hands-free on/off; Jarvis's answer (e.g. why it can't) is shown under the switch.
  listenNote.value = await api("handsfree", { on }).catch((e) => e.message);
  setTimeout(() => (listenNote.value = ""), 6000);
}
</script>

<template>
  <div class="page">
    <div class="head">
      <div><h1>{{ here.title }}</h1><p class="muted">{{ $n(here.about) }}</p></div>
      <div class="tools"><Transition name="pop"><span v-if="saved" class="chip up">{{ saved }}</span></Transition></div>
    </div>

    <Transition :name="sectionTurn" mode="out-in">
      <!-- ---------- voice ---------- -->
      <section v-if="ui.settingsTab === 'voice'" key="voice" class="card">
        <h2>Voice</h2>
        <div class="voices">
          <!-- F162 (D2): "F1" alone said nothing; the tile says what it is and whether it is in use -->
          <div v-for="v in data.voices" :key="v" class="voice card hover" :class="{ on: v === (data.settings.voice?.name) }"
               @click="set('voice.name', v)">
            <div class="vname">{{ voiceName(v) }}</div>
            <div class="faint small">{{ v === data.settings.voice?.name ? "in use" : "press ▶ to hear" }}</div>
            <button class="play" @click.stop="audition(v)" :aria-label="`Hear ${v}`"><Icon name="play" :size="14" /></button>
          </div>
        </div>
        <div class="controls">
          <label class="ctl"><span class="label">Speed <span class="mono">{{ Number(data.settings.voice?.speed ?? 1).toFixed(2) }}×</span></span>
            <input type="range" min="0.8" max="1.4" step="0.05" :value="data.settings.voice?.speed ?? 1"
                   @change="set('voice.speed', Number($event.target.value))" /></label>
          <!-- D237: Quality is Supertonic's; a weak PC's Phonon voice has none, so its name is shown instead -->
          <div v-if="data.settings.voice?.engine !== 'phonon'" class="ctl"><span class="label">Quality</span>
            <Seg :model-value="data.settings.voice?.steps ?? 8" :options="STEPS" @update:model-value="(v) => set('voice.steps', v)" /></div>
          <div v-else class="ctl"><span class="label">Voice model</span>
            <span class="faint small">Phonon (light voice for this {{ $pc }})</span></div>
          <div class="ctl"><span class="label">Speak replies</span>
            <Seg :model-value="jarvis.muted ? 'off' : 'on'" :options="[{ value: 'on', label: 'Out loud' }, { value: 'off', label: 'Text only' }]"
                 @update:model-value="(v) => api('ask', { text: v === 'off' ? 'text only' : 'voice on' })" /></div>
        </div>
      </section>

      <!-- ---------- hearing ---------- -->
      <div v-else-if="ui.settingsTab === 'hearing'" key="hearing" class="row2">
        <section class="card panel">
          <h2>Hearing</h2>
          <p class="faint small">Speech is heard in the cloud (Groq, AssemblyAI).</p>
          <div class="ctl gap"><span class="label">How you start talking</span>
            <Seg :model-value="jarvis.handsFree" :options="LISTEN" @update:model-value="handsFree" /></div>
          <p class="faint small">Hands-free is paused. Use {{ jarvis.talkKey || "your talk key" }}.</p>
          <Transition name="list"><p v-if="listenNote" class="small">{{ listenNote }}</p></Transition>
        </section>
        <section class="card panel">
          <h2>Names {{ $name }} must hear right</h2>
          <form class="add" @submit.prevent="addName"><input class="field grow" v-model="newName" placeholder="Add a contact, chat, app or file name" />
            <button class="btn small dark" type="submit"><Icon name="plus" :size="14" />Add</button></form>
          <PageSlide :p="namePages"><TransitionGroup name="list" tag="div" class="names">
            <span v-for="n in namePages.shown" :key="n" class="name chip">{{ n }}
              <button @click="removeName(n)" :aria-label="`Remove ${n}`"><Icon name="x" :size="12" /></button></span>
          </TransitionGroup></PageSlide>
          <p v-if="!data.vocab.length" class="faint small">No names yet.</p>
          <Pager :p="namePages" />
        </section>
      </div>

      <!-- ---------- brain ---------- -->
      <div v-else-if="ui.settingsTab === 'brain'" key="brain" class="row2">
        <section class="card panel">
          <h2>Brain</h2>
          <!-- D257: one row per choice, what it does on the left and its switch on the right -->
          <div class="setrows">
            <div class="setrow"><div class="txt"><b>Model brains</b><span class="faint small">Claude answers what the quick rules don't know.</span></div>
              <Seg :model-value="data.settings.brain?.enabled ?? true" :options="ON_OFF" @update:model-value="(v) => set('brain.enabled', v)" /></div>
            <div class="setrow"><div class="txt"><b>Model</b><span class="faint small">Haiku answers sooner; Sonnet thinks more.</span></div>
              <Seg :model-value="data.settings.brain?.model ?? 'haiku'" :options="MODELS" @update:model-value="(v) => set('brain.model', v)" /></div>
            <div class="setrow"><div class="txt"><b>Effort</b><span class="faint small">How long it thinks before it answers.</span></div>
              <Seg :model-value="data.settings.brain?.effort ?? 'low'" :options="EFFORTS" @update:model-value="(v) => set('brain.effort', v)" /></div>
            <div class="setrow"><div class="txt"><b>Manner</b><span class="faint small">How it talks: {{ $name }}'s own manner, or plain.</span></div>
              <Seg :model-value="data.settings.brain?.persona ?? 'jarvis'" :options="PERSONAS" @update:model-value="(v) => set('brain.persona', v)" /></div>
            <div class="setrow"><div class="txt"><b>Sonnet for other work</b><span class="faint small">Screen help and research. Off: Haiku.</span></div>
              <Seg :model-value="data.settings.brain?.sonnet ?? true" :options="ON_OFF" @update:model-value="(v) => set('brain.sonnet', v)" /></div>
          </div>
          <p class="faint small">Uses your Claude plan. Actions still pass the safety gate.</p>
        </section>
        <!-- D257: the right column holds Questions and Who can answer now, so it ends level with Brain -->
        <div class="col">
        <section class="card panel">
          <h2>Questions</h2>
          <div class="setrows">
            <div class="setrow"><div class="txt"><b>Answered by</b><span class="faint small">The model for questions to think through.</span></div>
              <Seg :model-value="data.settings.brain?.question_model ?? 'sonnet'" :options="MODELS" @update:model-value="(v) => set('brain.question_model', v)" /></div>
            <div class="setrow"><div class="txt"><b>Effort</b><span class="faint small">More effort thinks longer and answers later.</span></div>
              <Seg :model-value="data.settings.brain?.question_effort ?? 'medium'" :options="QUESTION_EFFORTS" @update:model-value="(v) => set('brain.question_effort', v)" /></div>
          </div>
          <p class="faint small">Homework, exams, explanations, "think step by step".</p>
        </section>
        <section class="card panel grow-card">
          <h2>Who can answer now</h2>
          <p class="faint small">Tried top to bottom.</p>
          <div v-for="(b, i) in data.brains" :key="b.name" class="brain">
            <span class="mono faint">{{ String(i + 1).padStart(2, "0") }}</span>
            <span class="chip" :class="b.ok ? 'up' : 'down'"><i v-if="b.ok" class="led ok"></i>{{ b.ok ? "ready" : "not now" }}</span>
            <b>{{ b.label }}</b><span class="faint small">{{ b.why }}</span>
          </div>
        </section>
        </div>
      </div>

      <!-- ---------- WhatsApp ---------- -->
      <SettingsWhatsApp v-else-if="ui.settingsTab === 'whatsapp'" key="whatsapp" @saved="flash" />

      <!-- ---------- day: the work limit, speaking up, briefing (v1.35, D183) ---------- -->
      <SettingsDay v-else-if="ui.settingsTab === 'day'" key="day" @saved="flash" />

      <!-- ---------- privacy: the screen pictures (D255: under Safety; the Safety page itself is Safety → Level & audit) ---------- -->
      <div v-else-if="ui.settingsTab === 'privacy'" key="privacy" class="stack">
        <section class="card panel">
          <h2>Pictures of your screen</h2>
          <div class="ctl gap"><span class="label">Pictures of your screen to Claude</span>
            <Seg :model-value="data.settings.privacy?.screen_to_cloud ?? 'ask'" :options="PICTURES" @update:model-value="(v) => set('privacy.screen_to_cloud', v)" /></div>
          <div class="ctl gap"><span class="label">Screen agent looks (pointer clicks)</span>
            <Seg :model-value="data.settings.privacy?.screen_agent ?? 'ask'" :options="AGENT_LOOKS" @update:model-value="(v) => set('privacy.screen_agent', v)" /></div>
          <p class="faint small">If it can't find a button, {{ $name }} looks at the screen (sent to Claude). Password, bank and
            sign-in windows are never sent. <a class="more" :href="manual('5-your-screen')" target="_blank" rel="noopener noreferrer">More</a></p>
        </section>
      </div>

      <!-- ---------- devices: your phone (D186: was a page of its own) ---------- -->
      <Devices v-else-if="ui.settingsTab === 'devices'" key="devices" inside />
      <BrowserSetup v-else-if="ui.settingsTab === 'browser'" key="browser" @go="(id) => emit('go', id)" />
      <BrowserSetup v-else-if="ui.settingsTab === 'whatsapp-setup'" key="whatsapp-setup" part="whatsapp" @go="(id) => emit('go', id)" />

      <!-- ---------- keyboard shortcuts (D218) ---------- -->
      <SettingsKeys v-else-if="ui.settingsTab === 'shortcuts'" key="shortcuts" @saved="flash" />

      <!-- ---------- API keys ---------- -->
      <section v-else-if="ui.settingsTab === 'keys'" key="keys" class="card panel">
        <h2>API keys</h2>
        <p class="faint small">Calendar addresses are in Your day.</p>
        <form v-for="(isSet, name) in apiKeys" :key="name" class="keyrow" @submit.prevent="saveKey(name)">
          <div><div><Icon name="key" :size="14" /> {{ KEY_LABELS[name] || name }}</div>
            <span class="chip" :class="keyChip(name).cls">{{ keyChip(name).text }}</span>
            <p v-if="keyBad(name)" class="faint small">{{ data.key_health[name].reason }}</p></div>
          <input class="field" type="password" autocomplete="off" v-model="keyInput[name]" :placeholder="isSet ? 'Replace key' : 'Paste key'" />
          <span class="keybtns">
            <button v-if="isSet && CHECKABLE.includes(name)" class="btn small" type="button" :disabled="testing === name"
                    @click="testKey(name)">{{ testing === name ? "Testing" : "Test" }}</button>
            <button class="btn small" type="submit" :disabled="!keyInput[name]">Save</button>
          </span>
        </form>
      </section>

      <!-- ---------- profile & look ---------- -->
      <div v-else key="you" class="stack">
        <!-- the desktop character: the same switch as the bar panel; it changes on the desktop at once and,
             with Colours on "My character", this page's colours follow -->
        <section class="card">
          <div class="between"><h2>Desktop character</h2>
            <Seg :model-value="data.settings.companion?.enabled ? 'on' : 'off'" :options="[{ value: 'on', label: 'On' }, { value: 'off', label: 'Off' }]"
                 @update:model-value="(v) => set('companion.enabled', v === 'on')" /></div>
          <div class="characters">
            <button v-for="c in CHARACTERS" :key="c.value" type="button" class="character card hover"
                    :class="{ on: c.value === character }" :aria-pressed="c.value === character" @click="pickCharacter(c.value)">
              <span class="swatches"><i v-for="n in 3" :key="n" :style="{ background: `var(--sw-${c.value}-${n})` }"></i></span>
              <b>{{ c.label }}</b><span class="small">{{ c.colours }}</span>
              <i v-if="c.value === character" class="led picked"></i>
            </button>
          </div>
          <div class="ctl size"><span class="label">Size</span>
            <Seg :model-value="data.settings.companion?.size ?? 'medium'" :options="SIZES"
                 @update:model-value="(v) => set('companion.size', v)" /></div>
          <p class="faint small">On / Off applies after a restart.</p>
        </section>
        <div>
          <section class="card panel">
            <h2>You</h2>
            <!-- one row (v1.42): your name, how Jarvis addresses you (v1.39), and what you call it (D274); each field is
                 saved on its own: Save, a pick from the list, Rename (a blank name puts Jarvis back) -->
            <div class="you">
              <label class="lbl-field"><span class="label">Your name</span>
                <form class="add" @submit.prevent="set('user.name', $event.target.elements.name.value)">
                  <input class="field grow" name="name" aria-label="Your name" :placeholder="jarvis.userName || 'Your name'" />
                  <button class="btn small" type="submit">Save</button></form></label>
              <label class="lbl-field"><span class="label">Gender</span>
                <Dropdown :model-value="data.settings.user?.gender ?? ''" :options="GENDERS"
                          :label="$n('Gender: how Jarvis addresses you')" @change="(v) => set('user.gender', v)" /></label>
              <label class="lbl-field"><span class="label">What you call me</span>
                <form class="add" @submit.prevent="set('assistant.name', $event.target.elements.aname.value.trim() || 'Jarvis')">
                  <input class="field grow" name="aname" maxlength="24" aria-label="The assistant's name: what you call it"
                         :placeholder="jarvis.name" />
                  <button class="btn small" type="submit">Rename</button></form></label>
            </div>
            <p class="faint small">It answers to the new name and to Jarvis. Leave empty to go back.
              <a class="more" :href="manual('its-name')" target="_blank" rel="noopener noreferrer">More</a></p>
            <h2 class="gap">Colours</h2>
            <Seg :model-value="look.skinChoice" :options="COLOURS" @update:model-value="setSkin" />
            <p class="faint small">"My character" follows your desktop character.</p>
          </section>
        </div>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.tools { display: flex; align-items: center; gap: 12px; max-width: 100%; }
/* the five female voices on one row, the five male ones under them (D257: 6 + 4 left a hole) */
.voices { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; margin-bottom: 18px; }
@media (max-width: 900px) { .voices { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.voice { cursor: pointer; padding: 14px 52px 14px 14px; display: grid; gap: 2px; position: relative; }
.voice.on { background: linear-gradient(180deg, var(--strong-a), var(--strong-b)); color: var(--strong-ink); box-shadow: var(--shadow-choc); }
.voice.on .faint { color: var(--strong-ink-2); }
.vname { font-size: 16px; font-weight: 600; }
.play { position: absolute; right: 10px; top: 50%; transform: translateY(-50%); width: 32px; height: 32px; border-radius: 50%;
        border: 0; cursor: pointer; display: grid; place-items: center; color: var(--ink);
        background: linear-gradient(180deg, var(--btn-a), var(--btn-b)); box-shadow: var(--shadow-card); transition: transform var(--fast) var(--ease); }
.play:active { transform: translateY(-50%) scale(0.9); }
/* labels on one line (F162: "Speed" sat lower than "Quality") */
.controls { display: flex; gap: 28px; flex-wrap: wrap; align-items: flex-start; }
.ctl input[type="range"] { margin: 16px 0; } /* its 8 px track in the middle of a 40 px switch's height */
.ctl { display: grid; gap: 8px; margin-bottom: 8px; justify-items: start; }
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; align-items: stretch; } /* paired cards end level */
.wide { grid-column: 1 / -1; }
.col { display: flex; flex-direction: column; gap: 18px; min-width: 0; }
.setrows { display: grid; }
.setrow { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 16px; align-items: center; padding: 11px 0;
          border-bottom: 1px solid var(--line); font-size: 14px; }
.setrow > .txt { display: grid; gap: 2px; min-width: 0; }
.grow-card { flex: 1; }
.stack { display: grid; gap: 18px; }
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }
.between h2 { margin: 0; }
/* the character tiles: three swatches of its colours, its name; the chosen one is lit */
.size { margin: 14px 0 8px; }
.characters { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 12px; margin-bottom: 8px; }
.character { position: relative; border: 0; cursor: pointer; text-align: left; display: grid; gap: 4px; padding: 14px 16px;
             font: inherit; color: var(--ink); }
.character .small { color: var(--ink-3); }
.character.on { background: linear-gradient(180deg, var(--strong-a), var(--strong-b)); color: var(--strong-ink); box-shadow: var(--shadow-choc); }
.character.on .small { color: var(--strong-ink-2); }
.swatches { display: flex; gap: 5px; margin-bottom: 6px; }
.swatches i { width: 16px; height: 16px; border-radius: 50%; box-shadow: 0 0 0 1.5px rgba(255, 255, 255, 0.5), 0 2px 4px rgba(0, 0, 0, 0.3); }
.picked { position: absolute; top: 14px; right: 14px; }
.small { font-size: 12px; }
.gap { margin-top: 20px; }
.brain { display: grid; grid-template-columns: auto auto auto 1fr; gap: 10px; align-items: center; padding: 8px 0; font-size: 14px;
         border-bottom: 1px solid var(--line); }
.led.ok { background: var(--green); box-shadow: 0 0 6px var(--green-soft); }
@media (max-width: 640px) { .brain { grid-template-columns: auto auto 1fr; } .brain .small { grid-column: 1 / -1; } }
.add { display: flex; gap: 8px; margin: 10px 0 12px; }
/* v1.39: name | gender side by side; the dropdown as tall as the name field */
/* v1.42: the three fields of You on one row (your name, gender, the assistant's name), labels above, one height */
.you { display: grid; grid-template-columns: minmax(0, 1.3fr) minmax(150px, 0.7fr) minmax(0, 1.3fr); gap: 14px;
       align-items: end; margin: 10px 0 12px; }
.you .add { margin: 0; }
.lbl-field { display: grid; gap: 6px; min-width: 0; }
@media (max-width: 900px) { .you { grid-template-columns: minmax(0, 1fr); } }
.grow { flex: 1; }
.names { display: flex; flex-wrap: wrap; gap: 8px; }
.name { height: 28px; padding: 0 6px 0 12px; font-weight: 500; color: var(--ink); background: var(--cream-2); box-shadow: var(--shadow-card); }
.name button { border: 0; background: none; cursor: pointer; color: var(--ink-3); display: grid; place-items: center; padding: 2px; }
.name button:hover { color: var(--red); }
.keyrow { display: grid; grid-template-columns: 1fr 1.2fr auto; gap: 10px; align-items: center; padding: 10px 0;
          border-bottom: 1px solid var(--line); font-size: 14px; }
.keyrow .chip { margin-top: 4px; }
.keyrow .keybtns { display: flex; gap: 6px; }
.keyrow p { margin: 4px 0 0; }
input[type="range"] { -webkit-appearance: none; appearance: none; width: 220px; height: 8px; border-radius: 99px;
                      background: var(--cream-3); box-shadow: var(--shadow-inset); }
input[type="range"]::-webkit-slider-thumb { -webkit-appearance: none; width: 22px; height: 22px; border-radius: 50%; cursor: pointer;
                      background: linear-gradient(180deg, var(--strong-a), var(--strong-b)); box-shadow: var(--shadow-choc); }
input[type="range"]::-moz-range-thumb { width: 22px; height: 22px; border-radius: 50%; border: 0; cursor: pointer;
                      background: linear-gradient(180deg, var(--strong-a), var(--strong-b)); box-shadow: var(--shadow-choc); }
@media (max-width: 900px) { .row2 { grid-template-columns: 1fr; } .keyrow { grid-template-columns: 1fr; } }
</style>
