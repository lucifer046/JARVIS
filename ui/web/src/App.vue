<!-- App shell: the command deck (D253; navigation D255).
       Left: every page in one tree. Three groups (Deck, Connected, Setup) of sections; a section with several pages
             opens under itself while it is open (Talk → Chat, History, Speed), one with a single page is the page.
             A lit bar marks where you are; Safety shows how many questions wait. At the bottom: Check for updates and Search (Ctrl+K); the search is in the top bar too (v1.39).
             Each thing has one home: a feature's setup sits beside it (Browser → Setup, WhatsApp → Setup).
       Top: Jarvis's state, the search field, which shows the live words while you or Jarvis speak (D341: nothing in the
            bar changes size), and the controls: the palette switch (Cyan, Bamboo, Ember, Ice),
            Stop, Undo, Modes (the switches), Talk and the clock. A light line under the bar moves with the voice.
       Footer: at the end of every page, after its content (D259: it was fixed to the window and faded the content
               scrolling under it): where you are, uptime, version | reply speed, level, with corner marks. A short
               page pushes it to the bottom of the window.
       Sidebar's bottom: Check for updates (D259; it was a row in Modes) and Search (Ctrl+K, v1.39); the uptime is in the footer.
       Under 1100 px the tree is a drawer (the menu button); on a phone too, so nothing scrolls sideways.
       One design on every screen (D257): from 1100 px wide the whole deck is drawn for a 1420 x 860 window and zoomed
            to fit (`--z`, between 0.8 and 2.2), so a 1080p monitor, a 24" or an ultrawide shows the same layout, larger.
     The page lives in the address (#/history, #/settings/voice, #/whatsapp/setup), so reload and back/forward keep
     your place; old addresses still work (#/devices, #/settings/whatsapp). #/hud is the full-screen HUD (no shell). -->
<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import Icon from "./components/Icon.vue";
import Confirm from "./components/Confirm.vue";
import CopyCode from "./components/CopyCode.vue";
import { STATE_WORDS, api, checkUpdate, installUpdate, jarvis, median, pyCommand, setSkin, skin, ui, update,
  updateReady } from "./jarvis.js";
import { cardHover, pressFeedback } from "./motion.js";
import { buildIndex, search } from "./search.js";
import Chat from "./pages/Chat.vue";
import History from "./pages/History.vue";
import Home from "./pages/Home.vue";
import Browser from "./pages/Browser.vue";
import Memory from "./pages/Memory.vue";
import Research from "./pages/Research.vue";
import Agents from "./pages/Agents.vue";
import System from "./pages/System.vue";
import Safety from "./pages/Safety.vue";
import Settings from "./pages/Settings.vue";
import About from "./pages/About.vue";
import Hud from "./pages/Hud.vue";
import Timeline from "./pages/Timeline.vue";

// ---------- the map: groups of sections, each section one page or a few ----------
// A page: its address (id), its name, and what shows it: a page component, or a Settings page (`tab`, D255).
const COMPONENTS = { home: Home, chat: Chat, history: History, timeline: Timeline, agents: Agents, research: Research,
                     browser: Browser, system: System, memory: Memory, safety: Safety, settings: Settings, about: About };
const tabPage = (tab, label) => ({ id: `settings/${tab}`, label, page: "settings", tab });
const one = (id, label) => ({ id, label, page: id });
const GROUPS = [
  { label: "Deck", sections: [
    { id: "overview", label: "Overview", icon: "home", views: [one("home", "Command"), { id: "hud", label: "Full-screen HUD" }] },
    { id: "talk", label: "Talk", icon: "chat", views: [one("chat", "Chat"), one("history", "History"), one("timeline", "Speed")] },
    { id: "work", label: "Work", icon: "code", views: [one("agents", "Coding agents"), one("research", "Research"),
                                                      one("system", "Tasks & diagnostics")] },
    { id: "memory", label: "Memory", icon: "bookmark", views: [one("memory", "Memory")] },
  ] },
  // each outside thing Jarvis works through, with its own setup beside it
  { label: "Connected", sections: [
    { id: "browser", label: "Browser", icon: "globe", views: [one("browser", "Pages & profiles"),
                                                             { ...tabPage("browser", "Setup"), id: "browser/setup" }] },
    { id: "whatsapp", label: "WhatsApp", icon: "group", views: [{ ...tabPage("whatsapp", "Community & groups"), id: "whatsapp" },
                                                               { ...tabPage("whatsapp-setup", "Setup"), id: "whatsapp/setup" }] },
    { id: "phone", label: "Phone", icon: "phone", views: [{ ...tabPage("devices", "Phone"), id: "devices" }] },
  ] },
  // how Jarvis behaves, and you
  { label: "Setup", sections: [
    { id: "safety", label: "Safety", icon: "shield", views: [one("safety", "Level & audit"), { ...tabPage("privacy", "Privacy"), id: "safety/privacy" }] },
    { id: "jarvis", label: "Jarvis", icon: "cpu", views: [tabPage("voice", "Voice"), tabPage("hearing", "Hearing"), tabPage("brain", "Brain"),
                                                         tabPage("shortcuts", "Shortcuts")] },
    { id: "day", label: "Your day", icon: "clock", views: [tabPage("day", "Your day")] },
    { id: "you", label: "You", icon: "user", views: [tabPage("you", "Profile & look"), tabPage("keys", "API keys"), one("about", "About & updates")] },
  ] },
];
const SECTIONS = GROUPS.flatMap((g) => g.sections);
const VIEWS = SECTIONS.flatMap((s) => s.views.map((v, i) => ({ ...v, section: s.id, index: i })));
// old addresses (the bar panel's buttons, D253's Settings tabs) and the Settings page each tab is now
const OLD = { "settings/whatsapp": "whatsapp", "settings/browser": "browser/setup", "settings/devices": "devices",
              "settings/safety": "safety/privacy", "settings/about": "about" };
const TAB_VIEW = Object.fromEntries(VIEWS.filter((v) => v.tab).map((v) => [v.tab, v.id]));
// the colour switch names colours, not characters (D259): it changes only the colours; the character itself is
// chosen in You → Profile & look. The values stay the palettes' names in skins.css.
const THEMES = [["jarvis", "Cyan", "var(--sw-jarvis-3)"], ["panda", "Bamboo", "var(--sw-panda-3)"],
                ["owl", "Ember", "var(--sw-owl-3)"], ["penguin", "Ice", "var(--sw-penguin-3)"]];

// ---------- the address ----------
// "#/history" -> history; "#/settings/voice" -> Jarvis → Voice; "#/settings" -> the Settings page you had last;
// an old address -> its page now; anything unknown -> the Overview
function resolve(id) {
  if (id === "settings") return TAB_VIEW[ui.settingsTab] || "settings/voice";
  return OLD[id] || id;
}
function fromHash() {
  const id = resolve(location.hash.replace(/^#\/?/, ""));
  return VIEWS.some((v) => v.id === id) ? id : "home";
}
const view = ref(fromHash());
const hud = computed(() => view.value === "hud");
const current = computed(() => VIEWS.find((v) => v.id === view.value) || VIEWS[0]);
const section = computed(() => SECTIONS.find((s) => s.id === current.value.section));
// "TALK › CHAT", or "MEMORY" when the section is its one page
const trail = computed(() => (section.value.views.length > 1 ? `${section.value.label} › ${current.value.label}` : section.value.label)
  .toUpperCase());
const component = computed(() => COMPONENTS[current.value.page]);
const viewKey = computed(() => current.value.page); // the Settings pages are one component; only its tab changes
watch(current, (v) => { if (v.tab) ui.settingsTab = v.tab; }, { immediate: true });
// a page that changes the Settings tab by itself (Memory's "Your name list" opens Hearing) moves there too
watch(() => ui.settingsTab, (tab) => { if (current.value.tab && current.value.tab !== tab && TAB_VIEW[tab]) go(TAB_VIEW[tab]); });

// the last page seen in each section: opening the section again goes back there
const lastIn = {};
// the sidebar's lit bar grows from above or below, the way you moved
const barFrom = ref("top");
function go(target, keepDrawer = false) {
  const id = resolve(target);
  const next = VIEWS.find((v) => v.id === id);
  if (!next || id === view.value) return;
  barFrom.value = VIEWS.indexOf(next) < VIEWS.indexOf(current.value) ? "bottom" : "top";
  lastIn[next.section] = id;
  view.value = id;
  history.pushState(null, "", `#/${id}`);
  if (!keepDrawer) drawer.value = false;
  window.scrollTo({ top: 0 });
}
const onPop = () => (view.value = fromHash());
// in the drawer (phone, narrow window) a section with several pages stays open, so you can pick one of them
const openSection = (s) => go(lastIn[s.id] || s.views[0].id, s.views.length > 1);
const pageOf = (s) => lastIn[s.id] || s.views[0].id;

// ---------- state, live words, the voice line ----------
const live = computed(() => jarvis.status === "listening" ? jarvis.partial || "Listening…"
  : jarvis.status === "speaking" ? jarvis.caption : jarvis.status === "thinking" ? "Thinking…" : "");
// D341: the live words are shown in the search field, which keeps one size; past this many characters the field
// shows the newest words and fades the older ones out at its left edge
const LIVE_FITS = 42;
// the top bar's state words: short ones for the two long states (the full words are in its tooltip and the sidebar),
// drawn on top of each other, so the label is as wide as the longest of them and never resizes
const BAR_WORDS = { ...STATE_WORDS, confirm: "Asking", error: "Error" };
const STATES = Object.keys(BAR_WORDS);
const beam = computed(() => ({ "--beam": jarvis.status === "listening" || jarvis.status === "speaking"
  ? (0.25 + Math.min(jarvis.level, 1) * 0.75).toFixed(3) : jarvis.status === "idle" || jarvis.status === "off" ? 0 : 0.3 }));
const talking = computed(() => jarvis.status === "listening");
const talk = () => api("talk", { action: "toggle" }).catch(() => {});

// ---------- modes: the switches that used to be the left rail ----------
const modesOpen = ref(false);
const MODES = [
  { label: "Text only", on: () => jarvis.muted, run: () => api("ask", { text: jarvis.muted ? "voice on" : "text only" }) },
  { label: "Standby", on: () => jarvis.standby, run: () => api("ask", { text: jarvis.standby ? "wake up" : "standby" }) },
  { label: "Hands-free", on: () => jarvis.handsFree, run: () => api("handsfree", { on: !jarvis.handsFree }) },
  { label: "Gestures", on: () => jarvis.camera, run: () => api("switch", { name: "gestures", on: !jarvis.camera }) },
];
// D244: the sidebar's Check for updates (D259) looks on GitHub; once an update is ready it reads Install and installs it
// (through the gate).
// At most 10 letters, like "Hands-free" (12-06, a longer label ran past its key); the tooltip says the rest.
const updateWords = computed(() => update.checking ? "Checking" : updateReady.value ? "Install"
  : update.asked ? (update.status.ok ? "Up to date" : "No update") : "Update");
const updateTip = computed(() => {
  const s = update.status;
  if (updateReady.value) return `Version ${s.new_version || "new"} is ready (${s.count || s.behind} changes): `
    + "click to install; Jarvis installs it and restarts by itself";
  if (update.asked) return s.ok ? `Jarvis ${s.version || ""} is up to date` : `Can't update here: ${s.why || "unknown"}`;
  return "Check for update: look for a new Jarvis version on GitHub";
});
const updateKey = () => (updateReady.value ? installUpdate() : checkUpdate(true));
// F88: newer code on disk; the button restarts the service (the daemon refuses while a request runs)
const restartWords = ref("Restart to update");
async function restartJarvis() {
  try {
    const said = await api("restart");
    restartWords.value = String(said).startsWith("busy") ? "Busy: try again after this request" : "Restarting…";
  } catch {
    restartWords.value = `Couldn't restart: run ${pyCommand("run.py restart")}`;
  }
}

// ---------- search (Ctrl+K, /, or the bar in the top bar; v1.39): pages, settings and switches by any words ----------
// the key that opens it, as this computer names it (Cmd on a Mac; the key handler takes Ctrl or Cmd everywhere)
const searchKey = computed(() => (jarvis.mac ? "⌘ K" : "CTRL K"));
// It used to be "Jump to" at the bottom of the sidebar, matching page names only. search.js holds the index: each
// page with the words for what is on it, and every setting's help line from the daemon's schema (loaded once).
const jumpOpen = ref(false);
const query = ref("");
const picked = ref(0);
const jumpInput = ref(null);
const schema = ref([]);
const index = computed(() => buildIndex(VIEWS, SECTIONS, MODES, schema.value, go));
const hits = computed(() => {
  const q = query.value.trim();
  const found = search(index.value, q);
  // the old command pill: whatever you typed can go to Jarvis as a question or a command
  return q ? [...found, { kind: "Ask Jarvis", label: q, icon: "chat", run: () => api("ask", { text: q }).catch(() => {}) }] : found;
});
function openJump() {
  modesOpen.value = false;
  jumpOpen.value = true;
  query.value = "";
  picked.value = 0;
  if (!schema.value.length) api("settings_schema").then((rows) => (schema.value = rows || [])).catch(() => {});
  setTimeout(() => jumpInput.value?.focus(), 0);
}
function runHit(hit) { if (hit) { jumpOpen.value = false; hit.run(); } }
watch(query, () => (picked.value = 0));
function key(e) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openJump(); return; }
  // "/" opens the search too, unless you are typing in a field
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName || "") || e.target?.isContentEditable;
  if (e.key === "/" && !typing && !jumpOpen.value) { e.preventDefault(); openJump(); return; }
  if (e.key === "Escape") { jumpOpen.value = modesOpen.value = drawer.value = false; return; }
  if (!jumpOpen.value) return;
  if (e.key === "ArrowDown") { picked.value = Math.min(picked.value + 1, hits.value.length - 1); e.preventDefault(); }
  if (e.key === "ArrowUp") { picked.value = Math.max(picked.value - 1, 0); e.preventDefault(); }
  if (e.key === "Enter") runHit(hits.value[picked.value]);
}

// ---------- clock and the footer readouts ----------
const now = ref(new Date());
let clockTimer = 0;
const pad = (n) => String(n).padStart(2, "0");
const clockTime = computed(() => `${pad(now.value.getHours())}:${pad(now.value.getMinutes())}:${pad(now.value.getSeconds())}`);
const clockDate = computed(() => now.value.toLocaleDateString([], { weekday: "short", day: "numeric", month: "short", year: "numeric" }).toUpperCase());
const uptime = computed(() => {
  // the daemon's uptime at the last snapshot + the time since, as "3H 12M"
  if (!jarvis.snapshotAt) return "—";
  const minutes = Math.floor((jarvis.uptime + (now.value.getTime() - jarvis.snapshotAt) / 1000) / 60);
  return minutes >= 60 ? `${Math.floor(minutes / 60)}H ${minutes % 60}M` : `${minutes}M`;
});
const speed = computed(() => Math.round(median(jarvis.turns.slice(-20).map((t) => t.ms?.first_words))));

// ---------- one design on every screen (D257) ----------
// The deck is laid out for a 1420 x 860 window (the owner's laptop) and zoomed to fit the real one: by the smaller of
// the two ratios, so it is never wider or taller than it should be. Under 1100 px the phone and drawer layouts take
// over at their own size. Every height that uses vh is divided by --z (inside a zoomed box, 100vh is zoomed too).
const BASE = [1420, 860];
function fit() {
  const z = innerWidth < 1100 ? 1 : Math.min(2.2, Math.max(0.8, Math.min(innerWidth / BASE[0], innerHeight / BASE[1])));
  document.documentElement.style.setProperty("--z", z.toFixed(3));
}
fit();

// ---------- start and stop ----------
const drawer = ref(false);
onMounted(() => {
  window.addEventListener("resize", fit);
  window.addEventListener("popstate", onPop);
  window.addEventListener("keydown", key);
  document.addEventListener("pointerdown", pressFeedback);
  cardHover(); // D258: every card gets the panels' brackets and edge lights
  clockTimer = setInterval(() => (now.value = new Date()), 1000);
});
onUnmounted(() => {
  window.removeEventListener("resize", fit);
  window.removeEventListener("popstate", onPop);
  window.removeEventListener("keydown", key);
  document.removeEventListener("pointerdown", pressFeedback);
  clearInterval(clockTimer);
});
</script>

<template>
  <Hud v-if="hud" @go="go" />
  <div v-else class="app">
    <!-- ---------- sections ---------- -->
    <aside class="side" :class="{ open: drawer }" aria-label="Sections">
      <div class="brand"><b>JARVIS</b><span class="tab">v{{ jarvis.version || "—" }} · {{ (STATE_WORDS[jarvis.status] || jarvis.status).toLowerCase() }}</span></div>
      <nav class="secs">
        <template v-for="g in GROUPS" :key="g.label">
          <span class="grp">{{ $n(g.label) }}</span>
          <template v-for="s in g.sections" :key="s.id">
            <a class="sv" :class="{ on: s.id === section.id }" :href="`#/${pageOf(s)}`"
               :aria-current="s.id === section.id && s.views.length === 1 ? 'page' : undefined"
               :aria-expanded="s.views.length > 1 ? s.id === section.id : undefined" @click.prevent="openSection(s)">
              <Icon :name="s.icon" :size="16" /><span>{{ $n(s.label) }}</span>
              <small v-if="s.id === 'safety' && jarvis.questions.length" class="n tab">{{ jarvis.questions.length }}</small>
              <small v-else-if="s.views.length > 1" class="tab">{{ pad(s.views.length) }}</small>
              <i :class="barFrom"></i>
            </a>
            <!-- the open section's pages, indented under it. Always there, so opening and closing can glide (D258):
                 the list grows from no height to its own while its pages fade in one after another; a closed list
                 is inert (no tabbing into it) -->
            <div v-if="s.views.length > 1" class="subwrap" :class="{ open: s.id === section.id }" :inert="s.id !== section.id">
              <div class="clip"><div class="subs">
                <a v-for="(v, i) in s.views" :key="v.id" class="sv sub" :class="{ on: v.id === view }" :href="`#/${v.id}`"
                   :style="{ '--i': i }" :aria-current="v.id === view ? 'page' : undefined" @click.prevent="go(v.id)">
                  <span>{{ v.label }}</span><i :class="barFrom"></i></a>
              </div></div>
            </div>
          </template>
        </template>
      </nav>
      <div class="sfoot">
        <!-- D244/D259: Check for updates looks on GitHub; once an update is ready it reads Install and installs it
             (through the gate, so Jarvis asks first at task and ask) -->
        <button class="upd" :class="{ ready: updateReady }" type="button" :title="$n(updateTip)" :disabled="update.checking" @click="updateKey">
          <Icon name="download" :size="14" /><span>{{ updateWords === "Update" ? "Check for updates" : updateWords }}</span></button>
        <button class="jump" type="button" @click="openJump"><Icon name="search" :size="14" />SEARCH…<kbd>{{ searchKey }}</kbd></button>
      </div>
    </aside>
    <div v-if="drawer" class="veil" @click="drawer = false"></div>

    <div class="main">
      <!-- ---------- the top bar: Jarvis's state and the controls (D255: no page tabs) ---------- -->
      <header class="topbar" :style="beam">
        <button class="btn menu" type="button" aria-label="Open the pages" @click="drawer = true"><Icon name="menu" :size="16" /></button>
        <span class="state" :class="jarvis.status" :title="[STATE_WORDS[jarvis.status], jarvis.reason].filter(Boolean).join(': ')">
          <span class="led"></span>
          <span class="words"><span v-for="s in STATES" :key="s" :class="{ now: s === jarvis.status }"
                :aria-hidden="s !== jarvis.status">{{ BAR_WORDS[s] }}</span></span></span>
        <!-- v1.39: the search, always in sight: pages, settings and switches by any words. D341: while you or Jarvis
             speak it shows the live words instead of its placeholder, at the same size, so nothing in the bar moves -->
        <button class="tsearch" :class="[{ live: !!live }, jarvis.status]" type="button"
                :aria-label="`Search pages and settings (${searchKey})`" @click="openJump">
          <Icon :name="jarvis.status === 'listening' ? 'mic' : jarvis.status === 'speaking' ? 'wave' : 'search'" :size="14" />
          <span class="ph" :aria-hidden="!!live">Search pages, settings…</span>
          <span class="said" :class="{ long: live.length > LIVE_FITS }" aria-hidden="true"><span>{{ live }}</span></span>
          <kbd>{{ searchKey }}</kbd></button>
        <div class="tb-r">
          <button v-if="jarvis.updateWaiting" class="btn go" type="button" :title="$n(`Jarvis's code was updated: restart to use it`)"
                  @click="restartJarvis">{{ restartWords }}</button>
          <!-- D244: an update from GitHub is ready: one click installs it (Jarvis asks first at task and ask) -->
          <button v-else-if="updateReady" class="btn go" type="button" :title="$n(update.said || updateTip)" @click="installUpdate">
            <Icon name="download" :size="14" />{{ $n(update.note) || `Install ${update.status.new_version || "update"}` }}</button>
          <div class="themes" role="group" aria-label="Palette">
            <span class="lbl">PALETTE</span>
            <button v-for="[id, name, colour] in THEMES" :key="id" class="pc" :class="{ on: skin === id }" type="button"
                    :aria-pressed="skin === id" @click="setSkin(id)"><i :style="{ background: colour }"></i>{{ name }}</button>
          </div>
          <button class="btn wide" type="button" :title="$n(`Stop what Jarvis is doing`)" @click="api('cancel')"><Icon name="stop" :size="14" />Stop</button>
          <button class="btn" type="button" title="Undo the last action" aria-label="Undo" @click="api('undo')"><Icon name="undo" :size="14" /></button>
          <button class="btn" type="button" title="Modes" aria-label="Modes" :aria-expanded="modesOpen" @click.stop="modesOpen = !modesOpen">
            <Icon name="sliders" :size="14" /></button>
          <button class="btn go talk" :class="{ live: talking }" type="button" :title="`Talk (${jarvis.talkKey || 'its key is off'})`" @click="talk">
            <Icon name="mic" :size="14" /><span class="wide">Talk</span></button>
          <div class="clk"><b class="tab">{{ clockTime }}</b><span class="tab">{{ clockDate }}</span></div>
        </div>
        <div class="beam" :class="jarvis.status"></div>
        <!-- modes: the switches (Check for updates is at the bottom of the sidebar, D259) -->
        <div v-if="modesOpen" class="pop modes" @click.stop>
          <span class="lbl">MODES</span>
          <button v-for="m in MODES" :key="m.label" class="mrow" type="button" role="switch" :aria-checked="m.on()" @click="m.run()">
            <span>{{ m.label }}</span><i class="swt" :class="{ on: m.on() }"></i></button>
        </div>
      </header>

      <Transition name="list">
        <div v-if="!jarvis.live && jarvis.loggedIn" class="offline">{{ $name }} isn't running — <template v-if="jarvis.mac">open the Jarvis app from Applications</template><template v-else>start it with <CopyCode text="python run.py" inline /></template>. Reconnecting…</div>
      </Transition>
      <main class="view" @click="modesOpen = false">
        <div v-if="!jarvis.loggedIn" class="card login">
          <h2>Not logged in</h2>
          <p class="muted">Open this page with <CopyCode :text="pyCommand('run.py ui')" inline /> — it logs you in by itself.</p>
        </div>
        <Transition name="turn-on" mode="out-in">
          <component :is="component" :key="viewKey" @go="go" />
        </Transition>
      </main>
      <!-- ---------- the footer: after the page's content, never over it (D259) ---------- -->
      <footer class="foot tab">
        <span class="fl"><span>{{ trail }}</span><span>UPTIME {{ uptime }}</span><span>V{{ jarvis.version || "—" }}</span></span>
        <span class="fr"><span>FIRST WORDS {{ speed ? `${speed} MS` : "—" }}</span><span>LEVEL {{ jarvis.safetyLevel.toUpperCase() }}</span><span>LOCAL NODE</span></span>
      </footer>
    </div>

    <!-- ---------- the "are you sure?" box every removal asks through (D262) ---------- -->
    <Confirm />

    <!-- ---------- jump to ---------- -->
    <div v-if="jumpOpen" class="veil" @click="jumpOpen = false"></div>
    <div v-if="jumpOpen" class="pop jumpbox" role="dialog" aria-label="Search">
      <input ref="jumpInput" v-model="query" :placeholder="$n(`Search a page, a setting or a switch, or ask Jarvis`)" autocomplete="off" aria-label="Search" />
      <div class="hits">
        <button v-for="(h, i) in hits" :key="h.kind + h.label" class="hit" :class="{ sel: i === picked }" type="button"
                @mouseenter="picked = i" @click="runHit(h)"><Icon :name="h.icon" :size="15" /><span class="ell">{{ h.label }}</span><small>{{ $n(h.kind).toUpperCase() }}</small></button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.app { position: relative; display: grid; grid-template-columns: 224px minmax(0, 1fr); min-height: calc(100vh / var(--z, 1)); zoom: var(--z, 1); }
/* ---------- sidebar ---------- */
.side { position: sticky; top: 0; height: calc(100vh / var(--z, 1)); z-index: 8; display: flex; flex-direction: column; border-right: 1px solid var(--line);
        background: color-mix(in srgb, var(--void) 86%, transparent); backdrop-filter: blur(6px); }
.brand { display: flex; flex-direction: column; justify-content: center; gap: 3px; height: 60px; padding: 0 22px; border-bottom: 1px solid var(--line); }
.brand b { font: 600 13px var(--ch); letter-spacing: 0.22em; }
.brand span { font: 400 11.5px var(--mono); color: var(--muted); }
.secs { display: flex; flex-direction: column; gap: 1px; padding: 6px 10px 14px; flex: 1; overflow-y: auto; scrollbar-width: thin; }
/* a group's name: small and quiet, above its sections */
.grp { padding: 14px 12px 6px; font: 600 11px var(--ch); letter-spacing: 0.2em; text-transform: uppercase; color: var(--muted); opacity: 0.8; }
.sv { position: relative; display: flex; align-items: center; gap: 11px; min-height: 38px; padding: 0 12px; color: var(--muted); text-decoration: none;
      transition: background 0.3s;
      transition: background var(--fast); }
/* D258: the sidebar moves a little slower than before (it felt hurried), on soft curves */
.sv svg { color: var(--signal-dim); transition: transform 0.45s var(--arrive), color 0.3s; }
.sv span { font: 600 12.5px var(--ch); letter-spacing: 0.1em; text-transform: uppercase; transition: color var(--fast); }
.sv small { margin-left: auto; font: 400 11.5px var(--mono); color: var(--muted); }
.sv small.n { color: var(--warn); }
.sv i { position: absolute; left: 0; top: 8px; bottom: 8px; width: 2px; background: var(--signal); transform: scaleY(0); transition: transform 0.45s var(--arrive); }
.sv i.top { transform-origin: top; } .sv i.bottom { transform-origin: bottom; }
.sv:hover { background: color-mix(in srgb, var(--signal) 5%, transparent); }
.sv:hover svg { color: var(--signal); transform: translateY(-1px) scale(1.15) rotate(-8deg); }
.sv:hover span { color: var(--text); }
.sv.on { background: color-mix(in srgb, var(--signal) 7%, transparent); }
.sv.on svg { color: var(--signal); } .sv.on span { color: var(--signal-hi); } .sv.on i { transform: scaleY(1); }
/* the open section's pages: indented under it on a thin line, in normal case so they read as names */
/* opening and closing: the wrapper's one row grows from 0fr to 1fr (the list's own height) over 0.5 s on an even ease-in-out (an ease-out did most of it in the first 0.2 s); its pages fade and
   slide in 50 ms apart after it starts, and fade out together when it closes */
.subwrap { display: grid; grid-template-rows: 0fr; transition: grid-template-rows 0.5s cubic-bezier(.4, 0, .2, 1); }
.subwrap.open { grid-template-rows: 1fr; }
/* the clip holds the list with its margins, so a closed list takes no room at all */
.subwrap > .clip { min-height: 0; overflow: hidden; }
.subs { display: flex; flex-direction: column; gap: 1px; margin: 1px 0 6px 19px; padding-left: 8px; border-left: 1px solid var(--line); }
.subwrap .sv.sub { opacity: 0; transform: translateX(-6px); transition: opacity 0.2s, transform 0.2s, background 0.3s; }
.subwrap.open .sv.sub { opacity: 1; transform: none;
  transition: opacity 0.35s calc(0.12s + var(--i) * 50ms), transform 0.45s var(--arrive) calc(0.12s + var(--i) * 50ms), background 0.3s; }
.sv.sub { min-height: 33px; }
.sv.sub span { font: 500 13.5px var(--sa); letter-spacing: 0.01em; text-transform: none; }
.sv.sub.on { background: color-mix(in srgb, var(--signal) 10%, transparent); }
.sfoot { display: grid; gap: 10px; padding: 12px 16px 16px; border-top: 1px solid var(--line); }
.upd { display: flex; align-items: center; justify-content: flex-start; gap: 8px; white-space: nowrap; height: 34px; padding: 0 10px; border: 1px solid var(--line); background: var(--glass);
       color: var(--text); font: 600 11.5px var(--ch); letter-spacing: 0.08em; text-transform: uppercase; transition: border-color 0.25s, color 0.25s; }
.upd svg { color: var(--signal); }
.upd:hover { border-color: var(--signal-dim); color: var(--signal-hi); }
.upd.ready { border-color: var(--signal); color: var(--signal-hi); }
.upd:disabled { opacity: 0.6; cursor: default; }
.jump { display: flex; align-items: center; gap: 8px; height: 34px; padding: 0 10px; border: 1px solid var(--line); background: var(--glass);
        color: var(--muted); font: 400 12px var(--mono); letter-spacing: 0.04em; }
/* v1.39: the top bar's search: looks like a field, opens the search box; only the icon on a narrow screen */
/* D341: one size whatever it shows (it never grows with the words; it may only shrink when the window is narrow) */
.tsearch { position: relative; display: flex; align-items: center; gap: 8px; height: 34px; flex: 0 1 360px; min-width: 0; padding: 0 10px;
           border: 1px solid var(--line); background: var(--glass); color: var(--muted); cursor: pointer; font: inherit; font-size: 12.5px;
           transition: border-color var(--fast) var(--ease), color var(--fast) var(--ease); }
.tsearch:hover { border-color: var(--signal-dim); color: var(--text); }
.tsearch .ph { flex: 1; min-width: 0; text-align: left; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tsearch kbd { font: 400 11px var(--mono); color: var(--muted); }
/* the live words lie over the placeholder (absolute: they never change the field's size), which goes at once while
   they fade in. The box runs right to left, so words that don't fit spill out on the left and the newest stay in
   sight, while a short line still starts at the left (`safe flex-end`: the left end, unless it overflows); the
   inner span is left to right, so the sentence itself reads normally */
.tsearch .said { position: absolute; left: 32px; right: 10px; top: 0; bottom: 0; display: flex; align-items: center;
                 justify-content: safe flex-end; overflow: hidden; direction: rtl; white-space: nowrap; font: 400 13.5px var(--sa); color: var(--second);
                 opacity: 0; pointer-events: none; transition: opacity var(--fast) var(--ease); }
.tsearch .said > span { flex: none; direction: ltr; unicode-bidi: isolate; }
.tsearch .said.long { mask-image: linear-gradient(90deg, transparent, #000 36px); }
.tsearch.live { border-color: var(--signal-dim); }
.tsearch.live .said { opacity: 1; }
.tsearch.live .ph, .tsearch.live kbd { opacity: 0; }
.tsearch.listening .said { color: var(--text); }  /* your words */
.tsearch.listening :deep(svg), .tsearch.speaking :deep(svg) { color: var(--signal-hi); }
@media (prefers-reduced-motion: reduce) { .tsearch, .tsearch .said { transition: none; } }
.jump kbd { margin-left: auto; font: 400 11px var(--mono); color: var(--muted); }
.jump:hover { border-color: var(--signal-dim); color: var(--text); }
/* ---------- top bar ---------- */
/* the page fills the window's height, so the footer is at the bottom of the window on a short page and after the
   content on a long one */
.main { min-width: 0; display: flex; flex-direction: column; min-height: calc(100vh / var(--z, 1)); }
.topbar { position: sticky; top: 0; z-index: 6; height: 60px; display: flex; align-items: center; gap: 16px; padding: 0 24px 0 18px;
          border-bottom: 1px solid var(--line); background: color-mix(in srgb, var(--void) 86%, transparent); backdrop-filter: blur(6px); }
.menu { display: none; }
.state { display: inline-flex; align-items: center; gap: 7px; flex: none; white-space: nowrap; font: 600 12px var(--ch); letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
/* the state words share one grid cell: the label is as wide as the longest word, whichever is shown (D341) */
.state .words { display: inline-grid; }
.state .words > span { grid-area: 1 / 1; visibility: hidden; }
.state .words > span.now { visibility: visible; }
.state.listening .led { background: var(--signal-hi); box-shadow: 0 0 10px var(--signal-hi); }
.state.confirm .led, .state.error .led { background: var(--warn); box-shadow: 0 0 10px var(--warn); }
.state.off .led { background: var(--muted); box-shadow: none; }
.tb-r { margin-left: auto; display: flex; align-items: center; gap: 6px; flex: none; }
.themes { display: flex; align-items: center; gap: 2px; margin-right: 8px; }
.themes .lbl { margin-right: 8px; }
.pc { display: flex; align-items: center; gap: 6px; padding: 7px 9px; border: 0; background: var(--glass); color: var(--muted);
      font: 600 11px var(--ch); letter-spacing: 0.08em; text-transform: uppercase; transition: background var(--fast);
      clip-path: polygon(0 0, calc(100% - 6px) 0, 100% 6px, 100% 100%, 6px 100%, 0 calc(100% - 6px)); }
.pc i { width: 7px; height: 7px; }
.pc.on { background: var(--signal-hi); color: var(--void); }
.talk.live { background: var(--signal-hi); box-shadow: 0 0 16px var(--signal); }
.clk { display: flex; flex-direction: column; align-items: flex-end; gap: 2px; margin-left: 10px; }
.clk b { font: 500 16px var(--mono); } .clk span { font: 400 11px var(--mono); color: var(--muted); }
/* the voice line: scaled by --beam (0 at rest); a sweep while thinking */
.beam { position: absolute; left: 0; right: 0; bottom: -1px; height: 1px; pointer-events: none; transform: scaleX(var(--beam));
        background: linear-gradient(90deg, transparent, var(--signal-hi) 30%, var(--signal-hi) 70%, transparent); box-shadow: 0 0 10px var(--signal);
        transition: transform 0.09s linear; }
.beam.thinking, .beam.working { animation: sweep 1.1s var(--arrive) infinite; }
@keyframes sweep { 0% { transform: scaleX(0.15) translateX(-200%); } 50% { transform: scaleX(0.35); } 100% { transform: scaleX(0.15) translateX(200%); } }
/* ---------- popovers ---------- */
.pop { position: absolute; z-index: 40; background: var(--glass); border: 1px solid var(--line); box-shadow: 0 20px 60px rgb(0 0 0 / 60%);
       animation: popin 0.2s var(--arrive); }
.modes { top: 64px; right: 24px; width: 270px; padding: 10px 6px 6px; display: grid; }
.modes > .lbl { padding: 0 10px 6px; }
.mrow { display: flex; align-items: center; justify-content: space-between; gap: 14px; min-height: 42px; padding: 0 10px; border: 0; background: none;
        font: 400 14px var(--sa); text-align: left; transition: background var(--fast); }
.mrow:hover { background: color-mix(in srgb, var(--signal) 8%, transparent); }
.swt { position: relative; width: 44px; height: 22px; border: 1px solid var(--line); background: var(--void); flex: none; }
.swt::after { content: ""; position: absolute; top: 3px; left: 3px; width: 14px; height: 14px; background: var(--muted); transition: transform 0.3s var(--snap), background 0.2s; }
.swt.on { border-color: var(--signal-dim); }
.swt.on::after { transform: translateX(22px); background: var(--signal); box-shadow: 0 0 8px var(--signal); }
.jumpbox { position: fixed; left: 50%; top: calc(12vh / var(--z, 1)); translate: -50% 0; width: min(560px, calc(100vw - 24px)); }
.jumpbox input { width: 100%; height: 50px; padding: 0 16px; border: 0; border-bottom: 1px solid var(--line); background: none; outline: none; font: 400 15px var(--sa); }
.hits { max-height: calc(50vh / var(--z, 1)); overflow-y: auto; padding: 6px; }
.hit { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 40px; padding: 0 10px; border: 0; background: none; text-align: left; font: 400 14px var(--sa); }
.hit small { margin-left: auto; flex: none; font: 400 11px var(--mono); color: var(--muted); }
.hit.sel { background: color-mix(in srgb, var(--signal) 12%, transparent); color: var(--signal-hi); }
.veil { position: fixed; inset: 0; z-index: 35; background: rgb(0 0 0 / 55%); }
@keyframes popin { from { opacity: 0; transform: translateY(-4px); } }
/* ---------- page ---------- */
.view { position: relative; flex: 1; padding: 20px 24px 28px; }
.offline { margin: 12px 24px 0; padding: 10px 14px; border: 1px solid var(--warn); color: var(--warn); font: 400 13px var(--sa); }
.login { max-width: 520px; }
/* ---------- the frame ---------- */
/* the footer: one strip after the page, a corner mark at each end */
.foot { position: relative; display: flex; justify-content: space-between; align-items: center; gap: 18px; margin: 0 12px 12px;
        padding: 8px 24px 6px; font: 400 11px var(--mono); letter-spacing: 0.06em; color: var(--muted); }
.foot::before, .foot::after { content: ""; position: absolute; bottom: 0; width: 22px; height: 22px; border: 0 solid var(--signal); pointer-events: none; }
.foot::before { left: 0; border-width: 0 0 1px 1px; } .foot::after { right: 0; border-width: 0 1px 1px 0; }
.fl, .fr { display: flex; gap: 18px; flex-wrap: wrap; }
/* ---------- narrower screens ---------- */
@media (max-width: 1500px) { .themes .lbl { display: none; } }
@media (max-width: 1360px) { .themes { display: none; } }
@media (max-width: 1099px) {
  .app { grid-template-columns: minmax(0, 1fr); }
  .side { position: fixed; left: 0; top: 0; width: min(280px, 85vw); translate: -100% 0; transition: translate 0.3s var(--arrive); background: var(--void); z-index: 40; }
  .side.open { translate: 0 0; box-shadow: 0 0 60px rgb(0 0 0 / 70%); }
  .menu { display: inline-flex; }
}
@media (max-width: 760px) {
  .wide, .clk, .fr { display: none; }
  .tsearch { flex: none; width: 34px; padding: 0; justify-content: center; }  /* the icon alone on a phone */
  .tsearch .ph, .tsearch kbd, .tsearch .said { display: none; }
  .topbar { padding: 0 12px; gap: 8px; }
  .view { padding: 14px 12px 32px; }
  .modes { right: 8px; left: 8px; width: auto; }
}
@media (prefers-reduced-motion: reduce) { .beam { animation: none; } }
</style>
