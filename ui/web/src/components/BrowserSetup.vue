<!-- Setup checklists (D245, D246; split in two by D255): `part` picks which one.
       part="browser"  (Browser → Setup) gets Jarvis working in your Chrome: 1 Chrome installed · 2 browser control
                       installed and linked (python setup.py) · 3 Open Browser Use in each Chrome profile, with Add (a
                       window of that profile opens on the extension's store page) · 4 the profile used when you name none.
       part="whatsapp" (WhatsApp → Setup): 1 the browser setup is finished (a link to it while it isn't) · 2 WhatsApp:
                       its profile, sign in, the host (setup.py --whatsapp), chrome://extensions, Load unpacked with
                       the folder, then WhatsApp → Community & groups.
     Each step has a round badge (its number, or a tick when done) and its tasks as rows: what to do on the left, its
     button on the right, commands and folders in a sunken code box with Copy.
     Profiles are picked with Seg (the app's own switch; 2026-12-06: the browser's own dropdown looked foreign).
     The buttons that open a window go through the safety gate (browser.setup); adding an extension is always
     yours, because Chrome asks. Emits "ready" (true / false) after each check, and "go" with a page id. -->
<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue";
import Icon from "./Icon.vue";
import Seg from "./Seg.vue";
import { api, copyText, jarvis, pyCommand } from "../jarvis.js";

const props = defineProps({ part: { type: String, default: "browser" } }); // "browser" | "whatsapp"
const emit = defineEmits(["ready", "go"]);
const info = ref(null);
const note = ref("");
const whatsappOn = ref(false); // the WhatsApp extension is connected right now
const waProfile = ref("");     // the profile WhatsApp opens in (where its extension is loaded)
// how Chrome is installed on this computer (v1.45: Homebrew on a Mac, the AUR on Arch)
const chromeInstall = computed(() => (jarvis.mac ? "brew install --cask google-chrome" : "yay -S google-chrome"));
const chromeProfiles = computed(() => (info.value?.profiles || []).filter((p) => p.browser === "Chrome"));
const withExtension = computed(() => chromeProfiles.value.filter((p) => p.obu));
const asOptions = (list) => list.map((p) => ({ value: p.folder, label: p.name }));
const defaultFolder = computed(() => withExtension.value.find((p) => p.name === info.value?.default)?.folder || "");
// each step: done or not (the badges); the first one not done is where to start
const steps = computed(() => {
  const s = info.value?.setup || {};
  return { chrome: !!s.chrome, control: !!(s.program && s.linked), extension: withExtension.value.length > 0,
           whatsapp: whatsappOn.value };
});
const ready = computed(() => steps.value.chrome && steps.value.control && steps.value.extension);

async function load() {
  // 1. the browser's state (the same command as the Browser page), 2. whether WhatsApp's extension is connected
  info.value = await api("browser").catch((e) => ({ problem: String(e.message || e), profiles: [], setup: {} }));
  const wa = await api("whatsapp").catch(() => ({}));
  whatsappOn.value = !!wa.connected;
  // WhatsApp's profile is the one named Profile 1 when there is one (setup.py --whatsapp), else the first
  if (!waProfile.value) waProfile.value = chromeProfiles.value.find((p) => p.folder === "Profile 1")?.folder
    || chromeProfiles.value[0]?.folder || "";
  emit("ready", props.part === "whatsapp" ? whatsappOn.value : ready.value);
}
async function openInProfile(profile, page) {
  // through the safety gate: at "ask" Jarvis asks first (the question is under the bell)
  note.value = "Asking Jarvis…";
  const r = await api("do", { kind: "browser.setup", args: { profile, page } })
    .catch((e) => ({ message: String(e.message || e) }));
  note.value = r?.message || "";
}
async function setDefault(folder) {
  await api("set", { key: "browser.profile", value: folder }).catch(() => {});
  await load();
}
async function registerHost() {
  // F331: what python setup.py --whatsapp did, as a button; through the safety gate like every change
  note.value = "Asking Jarvis…";
  const r = await api("do", { kind: "browser.whatsapp_host", args: {} })
    .catch((e) => ({ message: String(e.message || e) }));
  note.value = r?.message || "";
  await load();
}
async function copy(text) {   // F354: the shared helper, which also works when the clipboard API refuses
  note.value = (await copyText(text)) ? "Copied to the clipboard." : "I couldn't reach the clipboard.";
}
const whatsappSettings = () => emit("go", "whatsapp"); // WhatsApp → Community & groups
// F331: while a step is still open, look again every 4 s, so an extension added in Chrome turns green by itself
let timer = 0;
onMounted(() => {
  load();
  timer = setInterval(() => { if (!ready.value || !whatsappOn.value) load(); }, 4000);
});
onUnmounted(() => clearInterval(timer));
defineExpose({ load });
</script>

<template>
  <section class="card panel setup">
    <div class="top">
      <!-- the page's heading names the checklist; the card starts with what it is for -->
      <div v-if="part === 'browser'">
        <p class="muted small">{{ $name }} works in your own Google Chrome through the Open Browser Use extension. Do these
          once, then press Check again.</p></div>
      <div v-else>
        <p class="muted small">{{ $name }} reads and answers your community through WhatsApp Web in one Chrome profile, with
          its own small extension. Do these once.</p></div>
      <div class="top-actions">
        <span v-if="info" class="chip" :class="(part === 'browser' ? ready : steps.whatsapp) ? 'up' : 'warn'">
          {{ (part === "browser" ? ready : steps.whatsapp) ? "Ready" : "Not finished" }}</span>
        <button class="btn small" @click="load"><Icon name="undo" :size="13" />Check again</button></div>
    </div>
    <p v-if="!info" class="faint small">Checking…</p>

    <ol v-else-if="part === 'browser'" class="steps">
      <!-- 1. Chrome -->
      <li class="step" :class="{ done: steps.chrome }">
        <span class="badge"><Icon v-if="steps.chrome" name="check" :size="14" /><template v-else>1</template></span>
        <div class="body">
          <div class="title"><h3>Google Chrome is installed</h3></div>
          <div v-if="!steps.chrome" class="task">
            <div class="what">Install it in a terminal:<code class="code mono inset">{{ chromeInstall }}</code></div>
            <button class="btn small" @click="copy(chromeInstall)"><Icon name="copy" :size="13" />Copy</button>
          </div>
        </div>
      </li>

      <!-- 2. browser control -->
      <li class="step" :class="{ done: steps.control }">
        <span class="badge"><Icon v-if="steps.control" name="check" :size="14" /><template v-else>2</template></span>
        <div class="body">
          <div class="title"><h3>Browser control is installed and linked to Chrome</h3></div>
          <div v-if="!steps.control" class="task">
            <div class="what">{{ info.setup.program ? "The program is there; Chrome isn't linked yet." : "The program is missing." }}
              In the Jarvis folder run:<code class="code mono inset">{{ pyCommand("setup.py") }}</code></div>
            <button class="btn small" @click="copy(pyCommand('setup.py'))"><Icon name="copy" :size="13" />Copy</button>
          </div>
        </div>
      </li>

      <!-- 3. the extension in each profile -->
      <li class="step" :class="{ done: steps.extension }">
        <span class="badge"><Icon v-if="steps.extension" name="check" :size="14" /><template v-else>3</template></span>
        <div class="body">
          <div class="title"><h3>Open Browser Use in each profile {{ $name }} may use</h3></div>
          <p class="muted small">Click <b>Add</b>, then <b>Add to Chrome</b> on the page that opens. A profile connects
            while one of its windows is open. Profiles without it are never touched.</p>
          <div v-for="p in chromeProfiles" :key="p.folder" class="task">
            <div class="what profile"><i class="led" :class="{ off: !p.connected }"></i><b>{{ p.name }}</b>
              <span class="chip" :class="p.obu ? 'up' : 'warn'">{{ p.obu ? (p.connected ? "connected" : "added") : "not added" }}</span></div>
            <button v-if="!p.obu" class="btn small" @click="openInProfile(p.folder, 'store')"><Icon name="plus" :size="13" />Add</button>
          </div>
        </div>
      </li>

      <!-- 4. the default profile -->
      <li class="step" :class="{ done: steps.extension }">
        <span class="badge"><Icon v-if="steps.extension" name="check" :size="14" /><template v-else>4</template></span>
        <div class="body">
          <div class="title"><h3>The profile {{ $name }} uses when you name none</h3></div>
          <Seg v-if="withExtension.length" :model-value="defaultFolder" :options="asOptions(withExtension)"
               @update:model-value="setDefault" />
          <p class="muted small">{{ withExtension.length ? 'Say "in work profile" to use another one for a request.'
                                                          : "Add the extension to a profile first (step 3)." }}</p>
        </div>
      </li>
    </ol>
    <p v-if="info && part === 'browser'" class="muted small after">WhatsApp has its own setup:
      <a href="#/whatsapp/setup" @click.prevent="emit('go', 'whatsapp/setup')">WhatsApp → Setup</a>.</p>

    <ol v-if="info && part === 'whatsapp'" class="steps">
      <!-- 1. the browser part has to work first: WhatsApp's extension lives in one of these Chrome profiles -->
      <li class="step" :class="{ done: ready }">
        <span class="badge"><Icon v-if="ready" name="check" :size="14" /><template v-else>1</template></span>
        <div class="body">
          <div class="title"><h3>Browser setup is finished</h3></div>
          <div v-if="!ready" class="task">
            <div class="what">Chrome and browser control come first.</div>
            <button class="btn small" @click="emit('go', 'browser/setup')"><Icon name="globe" :size="13" />Browser → Setup</button>
          </div>
        </div>
      </li>

      <!-- 2. WhatsApp -->
      <li class="step" :class="{ done: steps.whatsapp }">
        <span class="badge"><Icon v-if="steps.whatsapp" name="check" :size="14" /><template v-else>2</template></span>
        <div class="body">
          <div class="title"><h3>WhatsApp is connected</h3>
            <span class="chip" :class="steps.whatsapp ? 'up' : 'warn'">{{ steps.whatsapp ? "connected" : "not connected" }}</span></div>
          <template v-if="!steps.whatsapp">
            <div class="field-row"><span class="label">WhatsApp's Chrome profile</span>
              <Seg v-if="chromeProfiles.length" v-model="waProfile" :options="asOptions(chromeProfiles)" /></div>
            <div class="task">
              <span class="num">1</span>
              <div class="what">Sign in to WhatsApp Web there: on your phone, WhatsApp → Linked devices → Link a device,
                and scan the QR code.</div>
              <button class="btn small" :disabled="!waProfile" @click="openInProfile(waProfile, 'whatsapp')">
                <Icon name="globe" :size="13" />Open WhatsApp Web</button>
            </div>
            <div v-if="!info.setup.whatsapp_host" class="task">
              <span class="num">2</span>
              <div class="what">Let Chrome talk to {{ $name }} (once).</div>
              <button class="btn small" @click="registerHost"><Icon name="check" :size="13" />Allow</button>
            </div>
            <div class="task">
              <span class="num">{{ info.setup.whatsapp_host ? 2 : 3 }}</span>
              <div class="what">Open the profile's extensions page and turn on <b>Developer mode</b> (top right).</div>
              <button class="btn small" :disabled="!waProfile" @click="openInProfile(waProfile, 'extensions')">
                <Icon name="globe" :size="13" />Open extensions</button>
            </div>
            <!-- F331: the folder is hidden (~/.local/share/jarvis) and on some desktops Chrome's picker won't open,
                 so dragging the folder onto the page comes first; the picker with a pasted path is the fallback -->
            <div class="task">
              <span class="num">{{ info.setup.whatsapp_host ? 3 : 4 }}</span>
              <div class="what">Drag the <b>jarvis-whatsapp</b> folder from the window that opens onto the extensions
                page. Or click <b>Load unpacked</b>, press <b>{{ jarvis.mac ? "Cmd+Shift+G" : "Ctrl+L" }}</b>, paste the copied path and press Enter:
                <code class="code mono inset">{{ info.setup.whatsapp_folder }}</code></div>
              <div class="buttons">
                <button class="btn small" :disabled="!waProfile" @click="openInProfile(waProfile, 'folder')">
                  <Icon name="folder" :size="13" />Show folder</button>
                <button class="btn small" @click="copy(info.setup.whatsapp_folder)"><Icon name="copy" :size="13" />Copy</button>
              </div>
            </div>
            <div class="task">
              <span class="num">{{ info.setup.whatsapp_host ? 4 : 5 }}</span>
              <div class="what">Reload the WhatsApp tab, then choose your community and its groups.</div>
              <button class="btn small dark" @click="whatsappSettings">Community &amp; groups</button>
            </div>
          </template>
          <p v-else class="muted small">Your community and its groups: <a href="#/whatsapp" @click.prevent="whatsappSettings">WhatsApp → Community &amp; groups</a>.</p>
        </div>
      </li>
    </ol>

    <p v-if="note" class="note small" role="status"><Icon name="check" :size="13" />{{ $n(note) }}</p>
  </section>
</template>

<style scoped>
.top { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 6px; }
.top p { margin: 0; }
.top-actions { display: flex; align-items: center; gap: 8px; flex: none; }
.small { font-size: 12.5px; }
.steps { list-style: none; margin: 10px 0 0; padding: 0; display: grid; }
/* a step: the badge in its own column, so every row of the step lines up under the title */
.step { display: grid; grid-template-columns: 28px minmax(0, 1fr); gap: 14px; padding: 16px 0;
        border-top: 1px solid var(--line); }
.badge { width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; font-size: 13px;
         font-weight: 600; color: var(--ink-2); box-shadow: var(--shadow-inset); }
.step.done .badge { color: var(--green); background: var(--green-soft); box-shadow: none; }
.body { display: grid; gap: 10px; min-width: 0; }
.title { display: flex; align-items: center; gap: 10px; min-height: 28px; }
.title h3 { margin: 0; font-size: 14.5px; }
.body p { margin: 0; }
/* a task: what to do | its button, on one line; the button column stays at the right edge */
.task { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 14px; align-items: center;
        padding: 10px 0; border-top: 1px solid var(--line); font-size: 13.5px; }
.task:has(.num) { grid-template-columns: 22px minmax(0, 1fr) auto; }
.num { width: 22px; height: 22px; border-radius: 50%; display: grid; place-items: center; font-size: 11.5px;
       font-weight: 600; color: var(--ink-2); border: 1px solid var(--line); }
.what { min-width: 0; line-height: 1.5; }
.buttons { display: flex; gap: 8px; }  /* F331: Show folder and Copy side by side */
/* every profile row as tall as one with an Add button, so the list keeps an even rhythm */
.what.profile { display: flex; align-items: center; gap: 10px; min-height: 32px; }
/* the app's switch, only as wide as its choices (Seg's root gets this component's scope) */
.seg { justify-self: start; width: max-content; max-width: 100%; }
.what.profile .chip { margin-left: auto; }
/* commands and folders: a sunken box of their own, wrapping anywhere so a long path never pushes the button away */
.code { display: block; margin-top: 6px; padding: 7px 11px; border-radius: 10px; font-size: 12.5px;
        overflow-wrap: anywhere; user-select: all; }
.field-row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.label { font-size: 13px; color: var(--ink-2); }
.led.off { background: var(--led-off); box-shadow: none; }
.after { margin: 14px 0 0 42px; }
.note { display: flex; align-items: center; gap: 8px; margin: 12px 0 0 42px; color: var(--ink-2); }
@media (max-width: 700px) {
  .task, .task:has(.num) { grid-template-columns: minmax(0, 1fr); }
  .task .num { display: none; }
  .note { margin-left: 0; }
}
</style>
