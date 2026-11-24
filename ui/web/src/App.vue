<!-- App shell: chocolate top bar (welcome, command pill with the orb, Jarvis's state, safety level, light/dark
     switch, questions bell), chocolate rail of quick actions on the left, the sheet with the current page, and a
     floating tab bar at the bottom (icons + labels; icons only on narrow windows, so every tab always fits)
     ending in the talk push-button, and a status line under the page (version, uptime, reply speed, link).
     The page lives in the address (#/timeline), so reload and back/forward keep you where you were. -->
<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import Icon from "./components/Icon.vue";
import Orb from "./components/Orb.vue";
import { STATE_WORDS, api, dark, jarvis, median, setTheme } from "./jarvis.js";
import Chat from "./pages/Chat.vue";
import Devices from "./pages/Devices.vue";
import History from "./pages/History.vue";
import Home from "./pages/Home.vue";
import Browser from "./pages/Browser.vue";
import Memory from "./pages/Memory.vue";
import Research from "./pages/Research.vue";
import System from "./pages/System.vue";
import Safety from "./pages/Safety.vue";
import Settings from "./pages/Settings.vue";
import Timeline from "./pages/Timeline.vue";

const PAGES = [
  { id: "home", label: "Overview", icon: "home", component: Home },
  { id: "chat", label: "Chat", icon: "chat", component: Chat },
  { id: "timeline", label: "Timeline", icon: "timeline", component: Timeline },
  { id: "history", label: "History", icon: "history", component: History },
  { id: "memory", label: "Memory", icon: "memory", component: Memory },
  { id: "browser", label: "Browser", icon: "globe", component: Browser },
  { id: "research", label: "Research", icon: "text", component: Research },
  { id: "system", label: "Tasks", icon: "cpu", component: System },
  { id: "safety", label: "Safety", icon: "shield", component: Safety },
  { id: "devices", label: "Devices", icon: "phone", component: Devices },
  { id: "settings", label: "Settings", icon: "settings", component: Settings },
];
const page = ref(fromHash());
const current = computed(() => PAGES.find((p) => p.id === page.value) || PAGES[0]);

function fromHash() {
  // "#/timeline" -> "timeline" (anything unknown -> home)
  const id = location.hash.replace(/^#\/?/, "");
  return PAGES.some((p) => p.id === id) ? id : "home";
}
function go(id) {
  if (id === page.value) return;
  page.value = id;
  history.pushState(null, "", `#/${id}`);
  window.scrollTo({ top: 0, behavior: "smooth" }); // a new page starts at its top
}
const onPop = () => (page.value = fromHash());
// the new page slides in from the side of its tab: a tab to the right comes from the right
const turn = ref("turn-on");
const order = (id) => PAGES.findIndex((p) => p.id === id);
watch(page, (now, before) => (turn.value = order(now) >= order(before) ? "turn-on" : "turn-back"));

// ---------- bottom tab bar: a light pill slides under the active tab ----------
// The pill is measured from the active tab. Measuring once at start was a bug: when the font finished
// loading or the window changed size, the tabs changed width and the pill was left in the wrong place.
// A ResizeObserver measures again on every size change.
const tabs = ref(null);
const pill = ref({});
async function placePill() {
  await nextTick();
  const on = tabs.value?.querySelector(".tab.on");
  if (on) pill.value = { left: on.offsetLeft + "px", width: on.offsetWidth + "px" };
}
watch(page, placePill);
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
const input = ref(null);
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
const RAIL = [
  { icon: "mic", tip: "Talk (Super+Z)", run: talk },
  { icon: "stop", tip: "Stop", run: () => api("cancel") },
  { icon: "text", tip: "Text only / voice on", run: () => api("ask", { text: jarvis.muted ? "voice on" : "text only" }) },
  { icon: "undo", tip: "Undo last action", run: () => api("undo") },
  { icon: "moon", tip: "Standby / wake up", run: () => api("ask", { text: jarvis.standby ? "wake up" : "standby" }) },
  { icon: "ear", tip: "Hands-free on / off", run: () => api("handsfree", { on: !jarvis.handsFree }) },
  // v1.27 known issue: the web UI had no Gestures switch. Same command as the companion panel's button.
  { icon: "hand", tip: "Hand gestures on / off (camera)", run: () => api("switch", { name: "gestures", on: !jarvis.camera }) },
  { icon: "pencil", tip: "Type a request", run: () => input.value?.focus() },
];
const initial = computed(() => (jarvis.userName || "?").slice(0, 1).toUpperCase());

// ---------- talk push-button: its LED ring fills with your voice while Jarvis listens ----------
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
  <div class="app">
    <!-- top bar -->
    <header class="topbar choc rise">
      <div class="who"><span class="avatar knob">{{ initial }}</span><span class="name">Welcome, {{ jarvis.userName || "…" }}</span></div>
      <form class="command" @submit.prevent="send">
        <Orb :status="jarvis.status" :level="jarvis.level" :size="24" />
        <input ref="input" v-model="typed" :placeholder="live || 'Ask Jarvis anything…'" aria-label="Ask Jarvis"
               :class="{ livetext: live && !typed }" />
      </form>
      <div class="side">
        <button v-if="jarvis.updateWaiting" class="update" title="Jarvis's code was updated: restart to use it"
                @click="restartJarvis">{{ restartWords }}</button>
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

    <!-- left rail -->
    <nav class="rail choc rise" data-i="2" aria-label="Quick actions">
      <button v-for="a in RAIL" :key="a.icon" class="rail-btn"
              :class="{ on: (a.icon === 'mic' && talking) || (a.icon === 'hand' && jarvis.camera) }"
              :aria-label="a.tip" @click="a.run()">
        <Icon :name="a.icon" /><span class="tip">{{ a.tip }}</span>
      </button>
    </nav>

    <!-- the sheet -->
    <main class="sheet rise" data-i="1">
      <div v-if="!jarvis.loggedIn" class="card login">
        <h2>Not logged in</h2>
        <p class="muted">Open this page with <code>python run.py ui</code> — it logs you in by itself.</p>
      </div>
      <Transition :name="turn" mode="out-in">
        <component :is="current.component" :key="current.id" @go="go" />
      </Transition>
      <footer class="readout mono">
        <span><i class="led" :class="{ dim: !jarvis.live }"></i>{{ jarvis.live ? "link ok" : "no link" }}</span>
        <span>v{{ jarvis.version || "—" }}</span>
        <span>up {{ uptime }}</span>
        <span>first words {{ speed ? speed + " ms" : "—" }}</span>
        <span>level {{ jarvis.safetyLevel }}</span>
      </footer>
    </main>

    <!-- bottom tab bar -->
    <nav class="tabbar choc rise" data-i="3" ref="tabs" aria-label="Pages">
      <span class="pill knob" :style="pill"></span>
      <button v-for="p in PAGES" :key="p.id" class="tab" :class="{ on: p.id === page }" :title="p.label"
              :aria-current="p.id === page ? 'page' : undefined" @click="go(p.id)">
        <Icon :name="p.icon" :size="16" /><span class="tl">{{ p.label }}</span></button>
      <button class="talk" :class="{ on: talking }" :style="{ '--fill': talkFill }" @click="talk" aria-label="Talk (Super+Z)"
              title="Talk (Super+Z)"><span class="cap knob"><Icon name="mic" :size="17" /></span></button>
    </nav>
  </div>
</template>

<style scoped>
.app { min-height: 100vh; padding: 18px 22px 112px 96px; display: grid; gap: 18px; align-content: start; }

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
.update { font-size: 12px; padding: 4px 10px; border-radius: 999px; color: var(--coral); border: 1px solid var(--coral);
          background: transparent; cursor: pointer; }
.level { display: inline-flex; align-items: center; gap: 6px; height: 30px; padding: 0 12px; border: 0; border-radius: 99px;
         cursor: pointer; font-size: 12px; font-weight: 500; color: var(--on-choc-2); background: rgba(255, 255, 255, 0.06);
         text-transform: capitalize; transition: color var(--mid), background var(--mid); }
.level:hover { color: var(--on-choc); background: rgba(255, 255, 255, 0.1); }
.round { position: relative; width: 38px; height: 38px; border-radius: 50%; border: 0; cursor: pointer; flex: none;
         display: grid; place-items: center; transition: transform var(--fast) var(--ease); }
.round:active { transform: scale(0.94); }
.bell i { position: absolute; top: 7px; right: 8px; width: 8px; height: 8px; border-radius: 50%; background: var(--red);
          box-shadow: 0 0 0 2px var(--knob-a); animation: pulse 1.6s ease-in-out infinite; }
@keyframes pulse { 50% { transform: scale(1.35); } }

/* ---------- offline note ---------- */
.offline { max-width: 1400px; width: 100%; margin: 0 auto; font-size: 13px; padding: 10px 16px; border-radius: 14px;
           color: var(--amber-ink); background: var(--amber-soft); }

/* ---------- rail ---------- */
/* centred with `translate`, not `transform`: the rise animation uses transform, and sharing it made the rail jump */
.rail { position: fixed; left: 22px; top: 50%; translate: 0 -50%; display: grid; gap: 6px;
        padding: 8px; border-radius: 30px; z-index: 5; }
.rail-btn { position: relative; width: 40px; height: 40px; border-radius: 50%; border: 0; cursor: pointer;
            background: none; color: var(--on-choc-2); display: grid; place-items: center;
            transition: background var(--mid) var(--ease), color var(--mid), transform var(--fast) var(--ease); }
.rail-btn:hover { background: rgba(255, 255, 255, 0.08); color: var(--on-choc); }
.rail-btn:active { transform: scale(0.92); }
.rail-btn.on { background: linear-gradient(180deg, var(--knob-a), var(--knob-b)); color: var(--knob-ink); }
.tip { position: absolute; left: 52px; top: 50%; transform: translate(-6px, -50%); opacity: 0; pointer-events: none;
       white-space: nowrap; font-size: 12px; padding: 5px 10px; border-radius: 8px; color: var(--ink);
       background: var(--cream-2); box-shadow: var(--shadow-card); transition: opacity var(--fast), transform var(--mid) var(--ease); }
.rail-btn:hover .tip, .rail-btn:focus-visible .tip { opacity: 1; transform: translate(0, -50%); }

/* ---------- sheet ---------- */
.sheet { position: relative; max-width: 1400px; width: 100%; margin: 0 auto; padding: 30px 30px 40px; min-height: 70vh; }
.login { margin-bottom: 18px; }
/* the readout strip under the page: small, quiet, monospace */
.readout { display: flex; flex-wrap: wrap; gap: 6px 22px; margin-top: 28px; padding-top: 14px; font-size: 11px;
           color: var(--ink-3); border-top: 1px dashed var(--line); }
.readout span { display: inline-flex; align-items: center; gap: 7px; }
.readout .led.dim { background: var(--taupe); box-shadow: none; }

/* ---------- tab bar ---------- */
/* Never scrolls: a scrolling bar hid some tabs (and the active pill) off its edge. Narrow windows drop
   the labels instead, so all seven tabs and the talk button always fit. */
.tabbar { position: fixed; left: 50%; bottom: 18px; translate: -50% 0; display: flex; align-items: center;
          gap: 2px; padding: 6px; border-radius: 99px; z-index: 5; max-width: calc(100vw - 24px); }
.tab { position: relative; z-index: 1; border: 0; background: none; cursor: pointer; height: 38px; padding: 0 16px 0 14px;
       display: inline-flex; align-items: center; gap: 7px; flex: none;
       border-radius: 99px; color: var(--on-choc-2); font-size: 13px; font-weight: 500; white-space: nowrap;
       transition: color var(--mid) var(--ease); }
.tab.on { color: var(--knob-ink); }
.tab:not(.on):hover { color: var(--on-choc); }
.pill { position: absolute; top: 6px; height: 38px; border-radius: 99px;
        transition: left 480ms var(--spring), width 480ms var(--spring); }
/* talk: a machined push-button inside a ring of LEDs (lit up to --fill with your voice) */
.talk { margin-left: 6px; width: 44px; height: 44px; padding: 3px; border-radius: 50%; border: 0; cursor: pointer; flex: none;
        background: repeating-conic-gradient(transparent 0 12deg, rgba(0, 0, 0, 0.5) 12deg 15deg),
                    conic-gradient(var(--mint) calc(var(--fill) * 1turn), rgba(255, 255, 255, 0.1) 0);
        box-shadow: 0 0 0 1px rgba(0, 0, 0, 0.35) inset; transition: --fill 140ms linear; }
.cap { width: 100%; height: 100%; border-radius: 50%; display: grid; place-items: center;
       transition: transform var(--fast) var(--ease), box-shadow var(--fast); }
.talk:active .cap, .talk.on .cap { transform: scale(0.93); box-shadow: 0 1px 2px rgba(0, 0, 0, 0.5) inset; } /* pressed in */
.talk.on .cap { color: var(--green); }

@media (max-width: 1120px) {
  .level { display: none; }
  .topbar { grid-template-columns: auto minmax(0, 1fr) auto; }
}
/* eleven pages (v1.28): below this width the bar shows icons only (each keeps its name as a tooltip) */
@media (max-width: 1360px) {
  .tl { display: none; }
  .tab { padding: 0; width: 42px; justify-content: center; }
}
@media (max-width: 960px) {
  .state { display: none; }
}
@media (max-width: 760px) {
  .app { padding: 12px 12px 92px; gap: 12px; }
  .rail { display: none; }
  .name { display: none; }
  .sheet { padding: 20px 16px 28px; border-radius: 26px; }
  .tabbar { bottom: 12px; }
  .tab { width: 38px; }
  .readout { gap: 6px 14px; }
}
/* a phone-sized window: eleven icons and the talk button still fit in one row */
@media (max-width: 520px) {
  .tab { width: 28px; }
  .tabbar { padding: 4px; }
  .talk { width: 38px; height: 38px; margin-left: 2px; }
}
</style>
