<!-- App shell: chocolate top bar (welcome, command pill with the orb, Jarvis's state, safety level, light/dark
     switch, questions bell), chocolate rail of quick actions on the left (round raised keys with their names under
     them, D213), the sheet with the current page, and a
     floating tab bar at the bottom (icons + labels; on narrow windows icons only, but the open group keeps its
     name, F162) ending in the talk knob (the one talk button of the app), and a status line under the page
     (version, uptime, reply speed: the link and the level are in the top bar already).
     D186: the twelve pages are five groups, as the phone app was organized (D184, D185): the tab bar holds the
     groups (Overview, Talk, Work, Memory, Settings) and a small switch at the top of the sheet moves between the
     pages of a group (Talk: Chat, History, Speed). Safety and Devices are tabs of Settings now.
     The page lives in the address (#/history), so reload and back/forward keep you where you were; the old
     addresses #/safety and #/devices open those Settings tabs. -->
<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import Icon from "./components/Icon.vue";
import Orb from "./components/Orb.vue";
import Seg from "./components/Seg.vue";
import { STATE_WORDS, api, checkUpdate, dark, installUpdate, jarvis, median, setTheme, ui, update, updateReady }
  from "./jarvis.js";
import Chat from "./pages/Chat.vue";
import History from "./pages/History.vue";
import Home from "./pages/Home.vue";
import Browser from "./pages/Browser.vue";
import Memory from "./pages/Memory.vue";
import Research from "./pages/Research.vue";
import Agents from "./pages/Agents.vue";
import System from "./pages/System.vue";
import Settings from "./pages/Settings.vue";
import About from "./pages/About.vue";
import Hud from "./pages/Hud.vue";
import Timeline from "./pages/Timeline.vue";

// D186: each page belongs to one group; the tab bar shows the groups, the switch above the page its pages
const GROUPS = [
  { id: "home", label: "Overview", icon: "home" },
  { id: "talk", label: "Talk", icon: "chat" },
  { id: "work", label: "Work", icon: "code" },
  { id: "memory", label: "Memory", icon: "bookmark" },
  { id: "settings", label: "Settings", icon: "settings" },
];
const PAGES = [
  { id: "home", group: "home", label: "Overview", component: Home },
  { id: "chat", group: "talk", label: "Chat", component: Chat },
  { id: "history", group: "talk", label: "History", component: History },
  { id: "timeline", group: "talk", label: "Speed", component: Timeline },
  { id: "agents", group: "work", label: "Agents", component: Agents },
  { id: "research", group: "work", label: "Research", component: Research },
  { id: "browser", group: "work", label: "Browser", component: Browser },
  { id: "system", group: "work", label: "Tasks", component: System },
  { id: "memory", group: "memory", label: "Memory", component: Memory },
  { id: "settings", group: "settings", label: "Settings", component: Settings },
  { id: "about", group: "settings", label: "About", component: About }, // v1.29 (D242): version and updates
];
// v1.29 (D242): the HUD is a page of its own with no top bar, rail or tab bar (#/hud, from the Overview)
const hud = ref(location.hash === "#/hud");
// pages that became Settings tabs (D186): their old addresses, the bell and the level button still lead there
const SETTINGS_TABS = { safety: "safety", devices: "devices" };
const page = ref(fromHash());
const current = computed(() => PAGES.find((p) => p.id === page.value) || PAGES[0]);

function fromHash() {
  hud.value = location.hash === "#/hud";
  // "#/timeline" -> "timeline"; "#/safety" -> Settings on its Safety tab; anything unknown -> home
  const id = location.hash.replace(/^#\/?/, "");
  if (SETTINGS_TABS[id]) {
    ui.settingsTab = SETTINGS_TABS[id];
    return "settings";
  }
  return PAGES.some((p) => p.id === id) ? id : "home";
}
// the page last open in each group: a group's tab brings you back to it
const lastIn = ref({});
watch(page, (id) => (lastIn.value[PAGES.find((p) => p.id === id)?.group] = id), { immediate: true });
const group = computed(() => current.value.group);
const siblings = computed(() => PAGES.filter((p) => p.group === group.value).map((p) => ({ value: p.id, label: p.label })));
const goGroup = (g) => go(lastIn.value[g] || PAGES.find((p) => p.group === g).id);
function go(id) {
  if (id === "hud" || (hud.value && id)) {  // into the HUD, or out of it to a page
    hud.value = id === "hud";
    history.pushState(null, "", `#/${id}`);
    if (id === "hud") return;
  }
  if (SETTINGS_TABS[id]) {  // a page that is a Settings tab now
    ui.settingsTab = SETTINGS_TABS[id];
    id = "settings";
  }
  if (id === page.value) return;
  page.value = id;
  history.pushState(null, "", `#/${id}`);
  window.scrollTo({ top: 0, behavior: "smooth" }); // a new page starts at its top
}
const onPop = () => (page.value = fromHash());
// the new page slides in from the side of its tab: a page to the right (in the groups' order) comes from the right
const turn = ref("turn-on");
const order = (id) => PAGES.findIndex((p) => p.id === id);
watch(page, (now, before) => (turn.value = order(now) >= order(before) ? "turn-on" : "turn-back"));

// ---------- bottom tab bar: a short glowing line slides under the open tab (D213, the phone's dock) ----------
// The open tab's icon is lit in the reactor colour; the line under it glides from tab to tab. It is measured from
// the open tab. Measuring once at start was a bug: when the font finished loading or the window changed size, the
// tabs changed width and the marker was left in the wrong place. A ResizeObserver measures again on every change.
const tabs = ref(null);
const pill = ref({});
const LINE = 18; // px: the glowing line's width, centred under the tab
async function placePill() {
  await nextTick();
  const on = tabs.value?.querySelector(".tab.on");
  // F164: placed from the tab's own box, so the line sits under its words whatever the bar's height
  if (on) pill.value = { left: on.offsetLeft + (on.offsetWidth - LINE) / 2 + "px", width: LINE + "px",
                         top: on.offsetTop + on.offsetHeight - 2 + "px" };
}
watch(group, placePill);
let sizes = null;
onMounted(() => {
  window.addEventListener("popstate", onPop);
  placePill();
  sizes = new ResizeObserver(placePill);
  sizes.observe(tabs.value);
  document.fonts?.ready.then(placePill); // the label widths change once Inter has loaded
});
onUnmounted(() => {
  window.removeEventListener("popstate", onPop);
  sizes?.disconnect();
});

// ---------- command pill: type to Jarvis; while Jarvis listens or speaks, its live words show here ----------
const typed = ref("");
const live = computed(() => jarvis.status === "listening" ? jarvis.partial || "Listening…"
  : jarvis.status === "speaking" ? jarvis.caption : jarvis.status === "thinking" ? "Thinking…" : "");
async function send() {
  const text = typed.value.trim();
  if (!text) return;
  typed.value = "";
  await api("ask", { text }).catch(() => {});
}
// F88: newer code on disk; the button restarts the service (the daemon refuses while a request runs)
const restartWords = ref("Restart to update");
async function restartJarvis() {
  try {
    const said = await api("restart");
    restartWords.value = String(said).startsWith("busy") ? "Busy: try again after this request" : "Restarting…";
  } catch {
    restartWords.value = "Couldn't restart: run python run.py restart";
  }
}
const talking = computed(() => jarvis.status === "listening");
const talk = () => api("talk", { action: "toggle" }).catch(() => {});

// ---------- left rail: quick actions ----------
// F162: three groups (stop / the switches / undo). D213: each is a round raised key with its name under it (the
// phone's remote keys); a switch stays pressed in, its icon lit, while it is on. Talk lives only in the tab bar,
// and typing in the top bar (the rail's mic and pencil were copies of them).
const RAIL = [
  [{ icon: "stop", label: "Stop", run: () => api("cancel") }],
  [{ icon: "quiet", label: "Text only", on: () => jarvis.muted,
     run: () => api("ask", { text: jarvis.muted ? "voice on" : "text only" }) },
   { icon: "moon", label: "Standby", on: () => jarvis.standby,
     run: () => api("ask", { text: jarvis.standby ? "wake up" : "standby" }) },
   { icon: "ear", label: "Hands-free", on: () => jarvis.handsFree, run: () => api("handsfree", { on: !jarvis.handsFree }) },
   // v1.27 known issue: the web UI had no Gestures switch. Same command as the companion panel's button.
   { icon: "hand", label: "Gestures", on: () => jarvis.camera,
     run: () => api("switch", { name: "gestures", on: !jarvis.camera }) }],
  [{ icon: "undo", label: "Undo", run: () => api("undo") }],
  // D244: Update checks GitHub now; once an update is ready it is lit, reads Install and installs it (the gate)
  [{ icon: "download", label: () => updateWords.value, title: () => updateTip.value, on: () => updateReady.value,
     run: () => (updateReady.value ? installUpdate() : checkUpdate(true)) }],
];
// at most 10 letters, like "Hands-free": a longer label runs past the rail's edge (12-06, "Can't update" did);
// the tooltip says the rest
const updateWords = computed(() => update.checking ? "Checking" : updateReady.value ? "Install"
  : update.asked ? (update.status.ok ? "Up to date" : "No update") : "Update");
const updateTip = computed(() => {
  const s = update.status;
  if (updateReady.value) return `Version ${s.new_version || "new"} is ready (${s.count || s.behind} changes): `
    + "install it; Jarvis restarts in a minute or two";
  if (update.asked) return s.ok ? `Jarvis ${s.version || ""} is up to date` : `Can't update here: ${s.why || "unknown"}`;
  return "Check for update: look for a new Jarvis version on GitHub";
});
const initial = computed(() => (jarvis.userName || "?").slice(0, 1).toUpperCase());

// ---------- talk knob: its LED ring fills with your voice while Jarvis listens ----------
const talkFill = computed(() => (talking.value ? 0.15 + Math.min(jarvis.level, 1) * 0.85 : 0));

// ---------- status line: like an instrument's readout strip ----------
const now = ref(Date.now());
let clockTimer = 0;
onMounted(() => { clockTimer = setInterval(() => (now.value = Date.now()), 30000); }); // minutes are enough
onUnmounted(() => clearInterval(clockTimer));
const uptime = computed(() => {
  // the daemon's uptime at the last snapshot + the time since, as "3h 12m"
  if (!jarvis.snapshotAt) return "—";
  const minutes = Math.floor((jarvis.uptime + (now.value - jarvis.snapshotAt) / 1000) / 60);
  return minutes >= 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${minutes}m`;
});
const speed = computed(() => Math.round(median(jarvis.turns.slice(-20).map((t) => t.ms?.first_words))));
// the light/dark switch flips the look you see now (Settings also offers "follow the system")
const flipTheme = () => setTheme(dark.value ? "light" : "dark");
</script>

<template>
  <Hud v-if="hud" @go="go" />
  <div v-else class="app">
    <!-- top bar -->
    <header class="topbar choc">
      <div class="who"><span class="avatar knob">{{ initial }}</span><span class="name">Welcome, {{ jarvis.userName || "…" }}</span></div>
      <form class="command" @submit.prevent="send">
        <Orb :status="jarvis.status" :level="jarvis.level" :size="24" />
        <input v-model="typed" :placeholder="live || 'Ask Jarvis anything…'" aria-label="Ask Jarvis"
               :class="{ livetext: live && !typed }" />
      </form>
      <div class="side">
        <button v-if="jarvis.updateWaiting" class="update" title="Jarvis's code was updated: restart to use it"
                @click="restartJarvis">{{ restartWords }}</button>
        <!-- D244: an update from GitHub is ready (seen when the page opened, by the rail's key or by Jarvis's own
             check): one click installs it; afterwards it shows what Jarvis said (it asks first at task and ask) -->
        <button v-else-if="updateReady" class="update" :title="update.said || updateTip" @click="installUpdate">
          <Icon name="download" :size="13" />{{ update.note || `Install update ${update.status.new_version || ""}` }}</button>
        <span class="state" :class="jarvis.status" :title="jarvis.reason || ''"><i></i>{{ STATE_WORDS[jarvis.status] || jarvis.status }}</span>
        <button class="level" title="Safety level (open Safety)" @click="go('safety')"><Icon name="shield" :size="14" />{{ jarvis.safetyLevel }}</button>
        <button class="round knob" :title="dark ? 'Switch to the light look' : 'Switch to the dark look'"
                :aria-label="dark ? 'Light look' : 'Dark look'" @click="flipTheme">
          <Icon :name="dark ? 'sun' : 'moon'" :size="17" /></button>
        <button class="round knob bell" title="Questions waiting for you" aria-label="Questions waiting for you"
                @click="go('safety')"><Icon name="bell" :size="17" /><i v-if="jarvis.questions.length"></i></button>
      </div>
    </header>

    <!-- Jarvis stopped: a note in the page flow (it used to float over the top bar) -->
    <Transition name="list">
      <div class="offline" v-if="!jarvis.live && jarvis.loggedIn">Jarvis isn't running — start it with <code>python run.py</code>. Reconnecting…</div>
    </Transition>

    <!-- left rail: round raised keys, each with its name under it -->
    <nav class="rail choc" aria-label="Quick actions">
      <template v-for="(group, g) in RAIL" :key="g">
        <hr v-if="g" class="rail-gap" />
        <button v-for="a in group" :key="a.icon" class="rail-btn" :class="{ on: a.on?.() }"
                :aria-pressed="a.on ? a.on() : undefined" :title="a.title?.()" @click="a.run()">
          <span class="rail-key knob"><Icon :name="a.icon" :size="17" /></span>
          <span class="rail-label">{{ typeof a.label === "function" ? a.label() : a.label }}</span>
        </button>
      </template>
    </nav>

    <!-- the sheet -->
    <main class="sheet">
      <div v-if="!jarvis.loggedIn" class="card login">
        <h2>Not logged in</h2>
        <p class="muted">Open this page with <code>python run.py ui</code> — it logs you in by itself.</p>
      </div>
      <!-- D186: the pages of the open group (Talk: Chat, History, Speed); only when it has more than one -->
      <nav v-if="siblings.length > 1" class="subnav" :aria-label="`${GROUPS.find((g) => g.id === group).label} pages`">
        <Seg :model-value="page" :options="siblings" @update:model-value="go" /></nav>
      <Transition :name="turn" mode="out-in">
        <component :is="current.component" :key="current.id" @go="go" />
      </Transition>
      <footer class="readout mono">
        <span>v{{ jarvis.version || "—" }}</span>
        <span>up {{ uptime }}</span>
        <span>first words {{ speed ? speed + " ms" : "—" }}</span>
      </footer>
    </main>

    <!-- under the tab bar: the page fades out, so cards never show half-hidden around the bar (F162) -->
    <div class="scrim" aria-hidden="true"></div>

    <!-- bottom tab bar -->
    <nav class="tabbar choc" ref="tabs" aria-label="Pages">
      <span class="pill" :style="pill"></span>
      <button v-for="g in GROUPS" :key="g.id" class="tab" :class="{ on: g.id === group }" :aria-label="g.label"
              :aria-current="g.id === group ? 'page' : undefined" @click="goGroup(g.id)">
        <Icon :name="g.icon" :size="16" /><span class="tl">{{ g.label }}</span><span class="tab-tip">{{ g.label }}</span></button>
      <button class="talk" :class="{ on: talking }" :style="{ '--fill': talkFill }" @click="talk" aria-label="Talk (Super+Z)"
              title="Talk (Super+Z)"><span class="cap knob"><Icon name="mic" :size="20" /></span></button>
    </nav>
  </div>
</template>

<style scoped>
.app { min-height: 100vh; padding: 18px 22px 120px 112px; display: grid; gap: 18px; align-content: start; }

/* ---------- top bar ---------- */
.topbar { display: grid; grid-template-columns: minmax(0, 1fr) minmax(220px, 620px) minmax(0, 1fr); align-items: center; gap: 14px;
          border-radius: 24px; padding: 8px 10px 8px 8px; max-width: 1400px; width: 100%; margin: 0 auto; }
.who { display: flex; align-items: center; gap: 10px; font-size: 14px; font-weight: 500; white-space: nowrap; min-width: 0; }
.name { overflow: hidden; text-overflow: ellipsis; }
.avatar { width: 34px; height: 34px; border-radius: 50%; display: grid; place-items: center; font-weight: 600; flex: none; }
.command { display: flex; align-items: center; gap: 10px; height: 38px; padding: 0 14px; border-radius: 99px; width: 100%;
           background: var(--well); box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.55), 0 1px 0 rgba(255, 255, 255, 0.08); }
.command input { flex: 1; min-width: 0; background: none; border: 0; outline: none; color: var(--on-choc);
                 font-family: ui-monospace, "JetBrains Mono", monospace; font-size: 13px; }
.command input::placeholder { color: var(--on-choc-2); transition: color var(--mid); }
.command input.livetext::placeholder { color: var(--on-choc); }
.side { display: flex; align-items: center; justify-content: flex-end; gap: 8px; min-width: 0; }
/* Jarvis's state: a coloured dot + the word, so you can see it from any page */
.state { display: inline-flex; align-items: center; gap: 7px; height: 30px; padding: 0 12px; border-radius: 99px;
         font-size: 12px; font-weight: 500; color: var(--on-choc); background: rgba(255, 255, 255, 0.06); white-space: nowrap; }
/* the dot uses the same colours as the orb's LEDs */
.state i { width: 8px; height: 8px; border-radius: 50%; background: var(--reactor); box-shadow: 0 0 6px var(--reactor-glow);
           transition: background var(--mid); }
.state.listening i { background: var(--mint); animation: pulse 1.2s ease-in-out infinite; }
.state.thinking i, .state.working i { background: var(--blue); animation: pulse 1.2s ease-in-out infinite; }
.state.confirm i { background: var(--coral); }
.state.error i { background: var(--red); }
.state.off i { background: var(--taupe); box-shadow: none; }
/* one line, never squeezed (F162: it wrapped into a three-line circle beside the state) */
.update { font-size: 12px; height: 30px; padding: 0 12px; border-radius: 999px; color: var(--coral); border: 1px solid var(--coral);
          background: transparent; cursor: pointer; white-space: nowrap; flex: none;
          display: inline-flex; align-items: center; gap: 6px; } /* D244: Install update carries an icon */
.level { display: inline-flex; align-items: center; gap: 6px; height: 30px; padding: 0 12px; border: 0; border-radius: 99px;
         cursor: pointer; font-size: 12px; font-weight: 500; color: var(--on-choc-2); background: rgba(255, 255, 255, 0.06);
         text-transform: capitalize; transition: color var(--mid), background var(--mid); }
.level:hover { color: var(--on-choc); background: rgba(255, 255, 255, 0.1); }
.round { position: relative; width: 38px; height: 38px; border-radius: 50%; border: 0; cursor: pointer; flex: none;
         display: grid; place-items: center; transition: transform var(--fast) var(--ease); }
.round:active { transform: scale(0.94); }
.bell i { position: absolute; top: 7px; right: 8px; width: 8px; height: 8px; border-radius: 50%; background: var(--red);
          box-shadow: 0 0 0 2px var(--knob-a); animation: pulse 1.6s ease-in-out 3; } /* F162: 3 pulses, then still */
@keyframes pulse { 50% { transform: scale(1.35); } }

/* ---------- offline note ---------- */
.offline { max-width: 1400px; width: 100%; margin: 0 auto; font-size: 13px; padding: 10px 16px; border-radius: 14px;
           color: var(--amber-ink); background: var(--amber-soft); }

/* ---------- rail ---------- */
/* D213: round raised keys (the phone's remote keys) with their names under them; a switch that is on stays pressed
   in with its icon lit. A key presses in when clicked, on the same short timing as every button. */
.rail { position: fixed; left: 18px; top: 50%; translate: 0 -50%; display: grid; gap: 8px; justify-items: center;
        padding: 12px 6px; width: 76px; border-radius: 38px; z-index: 5; }
.rail-gap { width: 26px; margin: 0 auto; border: 0; border-top: 1px solid rgba(255, 255, 255, 0.12); }
.rail-btn { display: grid; justify-items: center; gap: 5px; border: 0; background: none; cursor: pointer; padding: 0;
            color: var(--on-choc-2); transition: color var(--mid); }
.rail-key { width: 40px; height: 40px; border-radius: 50%; display: grid; place-items: center;
            transition: transform var(--fast) var(--ease), box-shadow var(--fast) var(--ease), color var(--mid); }
.rail-btn:hover { color: var(--on-choc); }
.rail-btn:active .rail-key { transform: translateY(1px) scale(0.96); box-shadow: 0 1px 2px rgba(0, 0, 0, 0.5) inset; }
.rail-btn.on .rail-key { box-shadow: 0 1px 3px rgba(0, 0, 0, 0.55) inset; color: var(--accent); } /* pressed in, lit */
.rail-btn.on { color: var(--on-choc); }
.rail-label { font-size: 10.5px; font-weight: 600; white-space: nowrap; }

/* ---------- sheet ---------- */
.sheet { position: relative; max-width: 1400px; width: 100%; margin: 0 auto; padding: 30px 30px 40px; min-height: 70vh; }
.login { margin-bottom: 18px; }
/* the readout strip under the page: quiet, monospace, but readable (F162: it was 11 px in the faintest ink) */
/* D186: the switch between the pages of one group, at the top of the sheet */
.subnav { display: flex; justify-content: flex-start; margin-bottom: -2px; }
.readout { display: flex; flex-wrap: wrap; gap: 6px 22px; margin-top: 28px; padding-top: 14px; font-size: 12px;
           color: var(--ink-2); border-top: 1px dashed var(--line); }
.readout span { display: inline-flex; align-items: center; gap: 7px; }

/* ---------- tab bar ---------- */
/* Never scrolls: a scrolling bar hid some tabs (and the active pill) off its edge. Narrow windows drop
   the labels instead, so all seven tabs and the talk button always fit. */
.tabbar { position: fixed; left: 50%; bottom: 18px; translate: -50% 0; display: flex; align-items: center;
          gap: 2px; padding: 6px; border-radius: 99px; z-index: 5; max-width: calc(100vw - 24px); }
.tab { position: relative; z-index: 1; border: 0; background: none; cursor: pointer; height: 38px; padding: 0 16px 0 14px;
       display: inline-flex; align-items: center; gap: 7px; flex: none;
       border-radius: 99px; color: var(--on-choc-2); font-size: 13px; font-weight: 500; white-space: nowrap;
       transition: color var(--glide) var(--glide-ease); }
/* D213: the open tab's icon lit in the reactor colour (Jarvis alive), its label bright */
.tab.on { color: var(--on-choc); }
.tab svg { transition: color var(--glide) var(--glide-ease), filter var(--glide) var(--glide-ease); }
.tab.on svg { color: var(--reactor); filter: drop-shadow(0 0 5px var(--reactor-glow)); }
/* F163: the label's box is trimmed to its capital letters, so the flex centring lines the words up with the icon's
   middle (Inter's line box has more room below than above: the words sat lower than the icons) */
.tab svg, .rail-btn svg { display: block; flex: none; }
.tl { line-height: 1; text-box: trim-both cap alphabetic; }
/* the name over an icon-only tab, at once on hover (the browser's own tooltip took a second) */
.tab-tip { display: none; position: absolute; bottom: calc(100% + 12px); left: 50%; translate: -50% 0; pointer-events: none;
           font-size: 12px; padding: 5px 10px; border-radius: 8px; color: var(--ink); background: var(--cream-2);
           box-shadow: var(--shadow-card); }
.tab:not(.on):hover { color: var(--on-choc); }
/* D213: a short glowing line under the open tab (the phone's dock); F162: it slides and stops exactly under the tab */
.pill { position: absolute; height: 3px; border-radius: 2px; background: var(--reactor); box-shadow: 0 0 6px var(--reactor);
        transition: left var(--slide), top var(--slide); } /* placed by placePill */
/* the page fades out under the bar */
.scrim { position: fixed; left: 0; right: 0; bottom: 0; height: 110px; z-index: 4; pointer-events: none;
         background: linear-gradient(180deg, transparent, var(--page-b) 78%); }
/* talk (D213, the phone's knob): a raised knob standing above the bar, a dark collar round it, then a ring of LEDs
   that glows faintly in the reactor colour and fills with your voice (--fill) */
.talk { margin: -16px 0 0 8px; width: 56px; height: 56px; padding: 4px; border-radius: 50%; border: 0; cursor: pointer; flex: none;
        background: repeating-conic-gradient(transparent 0 12deg, rgba(0, 0, 0, 0.5) 12deg 15deg),
                    conic-gradient(var(--mint) calc(var(--fill) * 1turn), color-mix(in srgb, var(--reactor) 38%, transparent) 0);
        box-shadow: 0 0 0 5px var(--bar-b), 0 8px 14px rgba(0, 0, 0, 0.45); transition: --fill 140ms linear; }
.cap { width: 100%; height: 100%; border-radius: 50%; display: grid; place-items: center;
       transition: transform var(--fast) var(--ease), box-shadow var(--fast); }
.talk:active .cap, .talk.on .cap { transform: scale(0.93); box-shadow: 0 1px 2px rgba(0, 0, 0, 0.5) inset; } /* pressed in */
.talk.on .cap { color: var(--green); }

@media (max-width: 1120px) {
  .level { display: none; }
  .topbar { grid-template-columns: auto minmax(0, 1fr) auto; }
}
/* eleven pages (v1.28): below this width not every name fits (the bar with all names is about 1190 px), so the
   bar shows icons, the open page keeps its name (F162), and the others show theirs on hover */
@media (max-width: 1240px) {
  .tab:not(.on) .tl { display: none; }
  .tab:not(.on) { padding: 0; width: 42px; justify-content: center; }
  .tab:not(.on):hover .tab-tip { display: block; }
}
@media (max-width: 960px) {
  .state { display: none; }
}
@media (max-width: 760px) {
  .app { padding: 12px 12px 92px; gap: 12px; }
  .tab.on .tl { display: none; } /* a phone-sized window: icons only, even the open page */
  .tab.on { padding: 0; justify-content: center; }
  .rail { display: none; }
  .name { display: none; }
  .sheet { padding: 20px 16px 28px; border-radius: 26px; }
  .tabbar { bottom: 12px; }
  .tab.on, .tab:not(.on) { width: 38px; } /* both kinds: the 1240 px rule above is more specific than .tab */
  .readout { gap: 6px 14px; }
}
/* a phone-sized window: eleven icons and the talk button still fit in one row */
@media (max-width: 520px) {
  .tab.on, .tab:not(.on) { width: 28px; }
  .tabbar { padding: 4px; }
  .talk { width: 44px; height: 44px; margin: -10px 0 0 4px; }
}
</style>
