<!-- Settings, in sections with a tab strip (D118; it was one very long page):
       Voice: audition all 10 voices, speed, quality, out loud / text only
       Hearing: speech engine, push-to-talk or hands-free | the names Jarvis must hear right
       Brain: model brains, model, effort, manner, the screen picture (v1.12), screen agent looks (v1.30) | who can answer now (v1.14)
       WhatsApp: SettingsWhatsApp.vue (v1.19)
       You & keys: the desktop character (on/off and which one, v1.18; picking it here = the bar panel's switch);
                   API keys (write-only: the page only learns whether a key is set) | your name, the light / dark
                   look (D117) and the colours (D123)
     Cards side by side end level. The section shown is kept in jarvis.js `ui`, so other pages can open one. -->
<script setup>
import { computed, onMounted, reactive, ref, watch } from "vue";
import Icon from "../components/Icon.vue";
import PageSlide from "../components/PageSlide.vue";
import Pager from "../components/Pager.vue";
import Seg from "../components/Seg.vue";
import { api, jarvis, look, paged, setSkin, setTheme, ui } from "../jarvis.js";
import SettingsWhatsApp from "./SettingsWhatsApp.vue";

// a section to the right of the current one slides in from the right
const sectionTurn = ref("turn-on");
const SECTIONS = [{ value: "voice", label: "Voice" }, { value: "hearing", label: "Hearing" }, { value: "brain", label: "Brain" },
                  { value: "whatsapp", label: "WhatsApp" }, { value: "you", label: "You & keys" }];
const data = reactive({ settings: {}, voices: [], secrets: {}, vocab: [], brains: [] });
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
async function saveKey(name) {
  await api("set_secret", { name, value: keyInput[name] || "" }).catch(() => {});
  keyInput[name] = "";
  flash("Key saved");
  await load();
}

// ---------- the names Jarvis must hear right: chips, 30 per page ----------
async function saveVocab(names) { data.vocab = await api("vocab", { names }).catch(() => data.vocab); flash("Saved"); }
function addName() {
  const name = newName.value.trim();
  if (name) saveVocab([name, ...data.vocab]);
  newName.value = "";
}
const vocab = computed(() => data.vocab);
const namePages = paged(vocab, 30);

const STEPS = [{ value: 2, label: "Fast" }, { value: 4, label: "Balanced" }, { value: 8, label: "Best" }];
const ENGINES = [{ value: "auto", label: "Auto" }, { value: "cloud", label: "Cloud" }, { value: "local", label: "Local" }];
const KEY_LABELS = { ASSEMBLYAI_API_KEY: "AssemblyAI (hearing)", GROQ_API_KEY: "Groq (backup brain, v1.14)",
                     ANTHROPIC_API_KEY: "Anthropic API (optional, later)",
                     NTFY_TOPIC: "ntfy topic (phone notifications, v1.26)" };
const ON_OFF = [{ value: true, label: "On" }, { value: false, label: "Off" }];
const MODELS = [{ value: "haiku", label: "Haiku" }, { value: "sonnet", label: "Sonnet" }];
const EFFORTS = [{ value: "low", label: "Quick" }, { value: "medium", label: "Medium" }, { value: "high", label: "Thorough" }];
const PERSONAS = [{ value: "jarvis", label: "Jarvis" }, { value: "plain", label: "Plain" }];
const LISTEN = [{ value: false, label: "Super+Z" }, { value: true, label: "Hands-free" }];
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
const LOOKS = [{ value: "system", label: "System" }, { value: "light", label: "Light" }, { value: "dark", label: "Dark" }];
// the colours: follow the desktop character (default) or pin one character's theme (D123)
const COLOURS = [{ value: "auto", label: "My character" }, { value: "jarvis", label: "Jarvis" }, { value: "owl", label: "Owl" },
                 { value: "panda", label: "Panda" }, { value: "penguin", label: "Penguin" }];
const listenNote = ref("");
async function handsFree(on) {
  // Turn hands-free on/off; Jarvis's answer (e.g. why it can't) is shown under the switch.
  listenNote.value = await api("handsfree", { on }).catch((e) => e.message);
  setTimeout(() => (listenNote.value = ""), 6000);
}
</script>

<template>
  <div class="page">
    <div class="head rise">
      <div><h1>Settings</h1><p class="muted">Saved in ~/.jarvis/config — they survive reinstalling Jarvis.</p></div>
      <div class="tools"><Transition name="pop"><span v-if="saved" class="chip up">{{ saved }}</span></Transition>
        <Seg v-model="ui.settingsTab" :options="SECTIONS" /></div>
    </div>

    <Transition :name="sectionTurn" mode="out-in">
      <!-- ---------- voice ---------- -->
      <section v-if="ui.settingsTab === 'voice'" key="voice" class="card">
        <h2>Voice</h2>
        <div class="voices">
          <div v-for="(v, i) in data.voices" :key="v" class="voice card hover" :class="{ on: v === (data.settings.voice?.name) }"
               :style="{ '--i': i }" @click="set('voice.name', v)">
            <div class="vname mono">{{ v }}</div><div class="faint small">{{ v.startsWith("F") ? "female" : "male" }}</div>
            <button class="play" @click.stop="audition(v)" :aria-label="`Hear ${v}`"><Icon name="play" :size="14" /></button>
          </div>
        </div>
        <div class="controls">
          <label class="ctl"><span class="label">Speed <span class="mono">{{ Number(data.settings.voice?.speed ?? 1).toFixed(2) }}×</span></span>
            <input type="range" min="0.8" max="1.4" step="0.05" :value="data.settings.voice?.speed ?? 1"
                   @change="set('voice.speed', Number($event.target.value))" /></label>
          <div class="ctl"><span class="label">Quality</span>
            <Seg :model-value="data.settings.voice?.steps ?? 4" :options="STEPS" @update:model-value="(v) => set('voice.steps', v)" /></div>
          <div class="ctl"><span class="label">Speak replies</span>
            <Seg :model-value="jarvis.muted ? 'off' : 'on'" :options="[{ value: 'on', label: 'Out loud' }, { value: 'off', label: 'Text only' }]"
                 @update:model-value="(v) => api('ask', { text: v === 'off' ? 'text only' : 'voice on' })" /></div>
        </div>
      </section>

      <!-- ---------- hearing ---------- -->
      <div v-else-if="ui.settingsTab === 'hearing'" key="hearing" class="row2">
        <section class="card panel">
          <h2>Hearing</h2>
          <div class="ctl"><span class="label">Speech engine</span>
            <Seg :model-value="data.settings.stt?.engine ?? 'auto'" :options="ENGINES" @update:model-value="(v) => set('stt.engine', v)" /></div>
          <p class="faint small">Auto = cloud (best for names), local Parakeet if the cloud fails. Local = never leaves this PC.</p>
          <div class="ctl gap"><span class="label">How you start talking</span>
            <Seg :model-value="jarvis.handsFree" :options="LISTEN" @update:model-value="handsFree" /></div>
          <p class="faint small">Hands-free keeps the mic open and listens on this PC for “Jarvis” or “Hey Jarvis”; nothing
            leaves the PC before that. On the speakers it turns on echo cancelling while it runs. Super+Z always works.</p>
          <Transition name="list"><p v-if="listenNote" class="small">{{ listenNote }}</p></Transition>
        </section>
        <section class="card panel">
          <h2>Names Jarvis must hear right</h2>
          <p class="faint small">Contacts, chats, apps and files. They go to the speech engine first, so it hears them right.</p>
          <form class="add" @submit.prevent="addName"><input class="field grow" v-model="newName" placeholder="Add a contact, chat, app or file name" />
            <button class="btn small dark" type="submit"><Icon name="plus" :size="14" />Add</button></form>
          <PageSlide :p="namePages"><TransitionGroup name="list" tag="div" class="names">
            <span v-for="n in namePages.shown" :key="n" class="name chip">{{ n }}
              <button @click="saveVocab(data.vocab.filter((x) => x !== n))" :aria-label="`Remove ${n}`"><Icon name="x" :size="12" /></button></span>
          </TransitionGroup></PageSlide>
          <p v-if="!data.vocab.length" class="faint small">No names yet.</p>
          <Pager :p="namePages" />
        </section>
      </div>

      <!-- ---------- brain ---------- -->
      <div v-else-if="ui.settingsTab === 'brain'" key="brain" class="row2">
        <section class="card panel">
          <h2>Brain</h2>
          <div class="controls">
            <div class="ctl"><span class="label">Model brains</span>
              <Seg :model-value="data.settings.brain?.enabled ?? true" :options="ON_OFF" @update:model-value="(v) => set('brain.enabled', v)" /></div>
            <div class="ctl"><span class="label">Model</span>
              <Seg :model-value="data.settings.brain?.model ?? 'haiku'" :options="MODELS" @update:model-value="(v) => set('brain.model', v)" /></div>
            <div class="ctl"><span class="label">Effort</span>
              <Seg :model-value="data.settings.brain?.effort ?? 'low'" :options="EFFORTS" @update:model-value="(v) => set('brain.effort', v)" /></div>
            <div class="ctl"><span class="label">Manner</span>
              <Seg :model-value="data.settings.brain?.persona ?? 'jarvis'" :options="PERSONAS" @update:model-value="(v) => set('brain.persona', v)" /></div>
            <div class="ctl"><span class="label">Sonnet</span>
              <Seg :model-value="data.settings.brain?.sonnet ?? true" :options="ON_OFF" @update:model-value="(v) => set('brain.sonnet', v)" /></div>
          </div>
          <p class="faint small">Claude through your own plan (claude -p). Anything the quick rules don't know goes here; it acts only
            through the same safety gate. Hard requests ("think step by step", "solve this") go to Sonnet; with Sonnet off,
            Haiku does everything (hard requests, the screen agent, research reports).</p>
          <div class="ctl gap"><span class="label">Pictures of your screen to Claude</span>
            <Seg :model-value="data.settings.privacy?.screen_to_cloud ?? 'ask'" :options="PICTURES" @update:model-value="(v) => set('privacy.screen_to_cloud', v)" /></div>
          <div class="ctl gap"><span class="label">Screen agent looks (pointer clicks)</span>
            <Seg :model-value="data.settings.privacy?.screen_agent ?? 'ask'" :options="AGENT_LOOKS" @update:model-value="(v) => set('privacy.screen_agent', v)" /></div>
          <p class="faint small">When the page and OCR can't find a button, Jarvis looks at the screen and moves the pointer
            (pictures go to Claude). Password, bank and sign-in windows are never sent. "Never" above sends no picture at
            all, which also turns the screen agent and page screenshots off.</p>
        </section>
        <section class="card panel">
          <h2>Who can answer now</h2>
          <p class="faint small">Tried in this order; when one can't answer, the next one does.</p>
          <div v-for="(b, i) in data.brains" :key="b.name" class="brain">
            <span class="mono faint">{{ String(i + 1).padStart(2, "0") }}</span>
            <span class="chip" :class="b.ok ? 'up' : 'down'"><i v-if="b.ok" class="led ok"></i>{{ b.ok ? "ready" : "not now" }}</span>
            <b>{{ b.label }}</b><span class="faint small">{{ b.why }}</span>
          </div>
        </section>
      </div>

      <!-- ---------- WhatsApp ---------- -->
      <SettingsWhatsApp v-else-if="ui.settingsTab === 'whatsapp'" key="whatsapp" @saved="flash" />

      <!-- ---------- you & keys ---------- -->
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
          <p class="faint small">Character and size change on your desktop at once. On / Off takes effect the next time Jarvis starts.</p>
        </section>
        <div class="row2">
          <section class="card panel">
            <h2>API keys</h2>
            <p class="faint small">Stored privately in ~/.jarvis/config/secrets.env. This page can set a key but never read one back.</p>
            <form v-for="(isSet, name) in data.secrets" :key="name" class="keyrow" @submit.prevent="saveKey(name)">
              <div><div><Icon name="key" :size="14" /> {{ KEY_LABELS[name] || name }}</div>
                <span class="chip" :class="isSet ? 'up' : ''">{{ isSet ? "set" : "not set" }}</span></div>
              <input class="field" type="password" autocomplete="off" v-model="keyInput[name]" :placeholder="isSet ? 'Replace key' : 'Paste key'" />
              <button class="btn small" type="submit" :disabled="!keyInput[name]">Save</button>
            </form>
          </section>
          <section class="card panel">
            <h2>You</h2>
            <form class="add" @submit.prevent="set('user.name', $event.target.elements.name.value)">
              <input class="field grow" name="name" :placeholder="jarvis.userName || 'Your name'" />
              <button class="btn small" type="submit">Save</button></form>
            <h2 class="gap">Look of this page</h2>
            <Seg :model-value="look.choice" :options="LOOKS" @update:model-value="setTheme" />
            <p class="faint small">System follows your computer's light or dark setting. Remembered in this browser;
              the moon / sun button in the top bar switches it too.</p>
            <h2 class="gap">Colours</h2>
            <Seg :model-value="look.skinChoice" :options="COLOURS" @update:model-value="setSkin" />
            <p class="faint small">Each character has its own colours, in light and dark. "My character" follows the one on
              your desktop: change it above or in the bar panel and this page changes with it.</p>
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
.voices { display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)); gap: 12px; margin-bottom: 18px; }
.voice { cursor: pointer; padding: 14px; display: grid; gap: 2px; position: relative; animation: rise 0.6s var(--ease) both;
         animation-delay: calc(var(--i) * 40ms); }
.voice.on { background: linear-gradient(180deg, var(--strong-a), var(--strong-b)); color: var(--strong-ink); box-shadow: var(--shadow-choc); }
.voice.on .faint { color: var(--strong-ink-2); }
.vname { font-size: 20px; font-weight: 600; }
.play { position: absolute; right: 10px; top: 50%; transform: translateY(-50%); width: 32px; height: 32px; border-radius: 50%;
        border: 0; cursor: pointer; display: grid; place-items: center; color: var(--ink);
        background: linear-gradient(180deg, var(--btn-a), var(--btn-b)); box-shadow: var(--shadow-card); transition: transform var(--fast) var(--ease); }
.play:active { transform: translateY(-50%) scale(0.9); }
.controls { display: flex; gap: 28px; flex-wrap: wrap; align-items: flex-end; }
.ctl { display: grid; gap: 8px; margin-bottom: 8px; justify-items: start; }
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; align-items: stretch; } /* paired cards end level */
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
.grow { flex: 1; }
.names { display: flex; flex-wrap: wrap; gap: 8px; }
.name { height: 28px; padding: 0 6px 0 12px; font-weight: 500; color: var(--ink); background: var(--cream-2); box-shadow: var(--shadow-card); }
.name button { border: 0; background: none; cursor: pointer; color: var(--ink-3); display: grid; place-items: center; padding: 2px; }
.name button:hover { color: var(--red); }
.keyrow { display: grid; grid-template-columns: 1fr 1.2fr auto; gap: 10px; align-items: center; padding: 10px 0;
          border-bottom: 1px solid var(--line); font-size: 14px; }
.keyrow .chip { margin-top: 4px; }
input[type="range"] { -webkit-appearance: none; appearance: none; width: 220px; height: 8px; border-radius: 99px;
                      background: var(--cream-3); box-shadow: var(--shadow-inset); }
input[type="range"]::-webkit-slider-thumb { -webkit-appearance: none; width: 22px; height: 22px; border-radius: 50%; cursor: pointer;
                      background: linear-gradient(180deg, var(--strong-a), var(--strong-b)); box-shadow: var(--shadow-choc); }
input[type="range"]::-moz-range-thumb { width: 22px; height: 22px; border-radius: 50%; border: 0; cursor: pointer;
                      background: linear-gradient(180deg, var(--strong-a), var(--strong-b)); box-shadow: var(--shadow-choc); }
@media (max-width: 900px) { .row2 { grid-template-columns: 1fr; } .keyrow { grid-template-columns: 1fr; } }
</style>
