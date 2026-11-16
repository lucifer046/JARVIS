<!-- App shell: chocolate top bar (welcome, command pill with the orb, questions bell), chocolate rail of
     quick actions on the left, the cream sheet with the current page, and a floating tab bar at the bottom.
     The page lives in the address (#/timeline), so reload and back/forward keep you where you were. -->
<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import Icon from "./components/Icon.vue";
import Orb from "./components/Orb.vue";
import { api, jarvis } from "./jarvis.js";
import Chat from "./pages/Chat.vue";
import History from "./pages/History.vue";
import Home from "./pages/Home.vue";
import Memory from "./pages/Memory.vue";
import Safety from "./pages/Safety.vue";
import Settings from "./pages/Settings.vue";
import Timeline from "./pages/Timeline.vue";

const PAGES = [
  { id: "home", label: "Overview", component: Home },
  { id: "chat", label: "Chat", component: Chat },
  { id: "timeline", label: "Timeline", component: Timeline },
  { id: "history", label: "History", component: History },
  { id: "memory", label: "Memory", component: Memory },
  { id: "safety", label: "Safety", component: Safety },
  { id: "settings", label: "Settings", component: Settings },
];
const page = ref(fromHash());
const current = computed(() => PAGES.find((p) => p.id === page.value) || PAGES[0]);

function fromHash() {
  // "#/timeline" -> "timeline" (anything unknown -> home)
  const id = location.hash.replace(/^#\/?/, "");
  return PAGES.some((p) => p.id === id) ? id : "home";
}
function go(id) {
  page.value = id;
  history.pushState(null, "", `#/${id}`);
  window.scrollTo({ top: 0, behavior: "smooth" }); // a new page starts at its top
}
const onPop = () => (page.value = fromHash());
onMounted(() => window.addEventListener("popstate", onPop));
onUnmounted(() => window.removeEventListener("popstate", onPop));

// ---- bottom tab bar: a cream pill slides under the active tab
const tabs = ref(null);
const pill = ref({});
async function placePill() {
  await nextTick();
  const on = tabs.value?.querySelector(".tab.on");
  if (on) pill.value = { left: on.offsetLeft + "px", width: on.offsetWidth + "px" };
}
watch(page, placePill);
onMounted(() => { placePill(); window.addEventListener("resize", placePill); });

// ---- command pill: type to Jarvis; while Jarvis listens or speaks, its live words show here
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
const talking = computed(() => jarvis.status === "listening");
const talk = () => api("talk", { action: "toggle" }).catch(() => {});

// ---- left rail: quick actions
const RAIL = [
  { icon: "mic", tip: "Talk (Super+Z)", run: talk },
  { icon: "stop", tip: "Stop", run: () => api("cancel") },
  { icon: "text", tip: "Text only / voice on", run: () => api("ask", { text: jarvis.muted ? "voice on" : "text only" }) },
  { icon: "undo", tip: "Undo last action", run: () => api("undo") },
  { icon: "moon", tip: "Standby / wake up", run: () => api("ask", { text: jarvis.standby ? "wake up" : "standby" }) },
  { icon: "ear", tip: "Hands-free on / off", run: () => api("handsfree", { on: !jarvis.handsFree }) },
  { icon: "pencil", tip: "Type a request", run: () => input.value?.focus() },
];
const initial = computed(() => (jarvis.userName || "?").slice(0, 1).toUpperCase());
</script>

<template>
  <div class="app">
    <!-- top bar -->
    <header class="topbar choc rise">
      <div class="who"><span class="avatar">{{ initial }}</span><span>Welcome, {{ jarvis.userName || "…" }}</span></div>
      <form class="command" @submit.prevent="send">
        <Orb :status="jarvis.status" :level="jarvis.level" :size="22" />
        <input ref="input" v-model="typed" :placeholder="live || 'Ask Jarvis anything…'" aria-label="Ask Jarvis"
               :class="{ livetext: live && !typed }" />
      </form>
      <button class="bell" :class="{ ping: jarvis.questions.length }" title="Questions waiting for you"
              @click="go('safety')"><Icon name="bell" :size="17" /><i v-if="jarvis.questions.length"></i></button>
    </header>

    <!-- left rail -->
    <nav class="rail choc rise" style="--i: 2" aria-label="Quick actions">
      <button v-for="a in RAIL" :key="a.icon" class="rail-btn" :class="{ on: a.icon === 'mic' && talking }"
              :aria-label="a.tip" @click="a.run()">
        <Icon :name="a.icon" /><span class="tip">{{ a.tip }}</span>
      </button>
    </nav>

    <!-- the sheet -->
    <main class="sheet rise" style="--i: 1">
      <div v-if="!jarvis.loggedIn" class="card login">
        <h2>Not logged in</h2>
        <p class="muted">Open this page with <code>python run.py ui</code> — it logs you in by itself.</p>
      </div>
      <Transition name="page" mode="out-in">
        <component :is="current.component" :key="current.id" @go="go" />
      </Transition>
    </main>

    <!-- bottom tab bar -->
    <nav class="tabbar choc rise" style="--i: 3" ref="tabs" aria-label="Pages">
      <span class="pill" :style="pill"></span>
      <button v-for="p in PAGES" :key="p.id" class="tab" :class="{ on: p.id === page }" @click="go(p.id)">{{ p.label }}</button>
      <button class="talk" :class="{ on: talking }" @click="talk" aria-label="Talk"><Orb :status="jarvis.status" :level="jarvis.level" :size="26" /></button>
    </nav>

    <div class="offline" v-if="!jarvis.live && jarvis.loggedIn">Jarvis isn't running — start it with <code>python run.py</code>. Reconnecting…</div>
  </div>
</template>

<style scoped>
.app { min-height: 100vh; padding: 18px 22px 110px 96px; display: grid; gap: 18px; align-content: start; }

/* top bar */
.topbar { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 14px;
          border-radius: 24px; padding: 8px 10px 8px 8px; max-width: 1240px; width: 100%; margin: 0 auto; }
.who { display: flex; align-items: center; gap: 10px; font-size: 14px; font-weight: 500; white-space: nowrap; }
.avatar { width: 34px; height: 34px; border-radius: 50%; display: grid; place-items: center; font-weight: 600;
          background: linear-gradient(180deg, #f6efe6, #cdbfb0); color: var(--choc-800);
          box-shadow: 0 1px 0 rgba(255, 255, 255, 0.6) inset, 0 3px 8px rgba(0, 0, 0, 0.35); }
.command { display: flex; align-items: center; gap: 10px; height: 38px; padding: 0 14px; border-radius: 99px;
           max-width: 560px; width: 100%; justify-self: center;
           background: var(--choc-950); box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.55), 0 1px 0 rgba(255, 255, 255, 0.08); }
.command input { flex: 1; min-width: 0; background: none; border: 0; outline: none; color: var(--on-choc);
                 font-family: ui-monospace, "JetBrains Mono", monospace; font-size: 13px; }
.command input::placeholder { color: var(--on-choc-2); transition: color var(--mid); }
.command input.livetext::placeholder { color: var(--on-choc); }
.bell { position: relative; width: 38px; height: 38px; border-radius: 50%; border: 0; cursor: pointer; color: var(--choc-800);
        background: linear-gradient(180deg, #f6efe6, #d8cbbd); box-shadow: 0 1px 0 rgba(255, 255, 255, 0.6) inset, 0 3px 8px rgba(0, 0, 0, 0.35);
        display: grid; place-items: center; transition: transform var(--fast) var(--ease); }
.bell:active { transform: scale(0.94); }
.bell i { position: absolute; top: 7px; right: 8px; width: 8px; height: 8px; border-radius: 50%; background: var(--red);
          box-shadow: 0 0 0 2px #e9dccd; animation: pulse 1.6s ease-in-out infinite; }
@keyframes pulse { 50% { transform: scale(1.35); } }

/* rail */
.rail { position: fixed; left: 22px; top: 50%; transform: translateY(-50%); display: grid; gap: 6px;
        padding: 8px; border-radius: 30px; z-index: 5; }
.rail-btn { position: relative; width: 40px; height: 40px; border-radius: 50%; border: 0; cursor: pointer;
            background: none; color: var(--on-choc-2); display: grid; place-items: center;
            transition: background var(--mid) var(--ease), color var(--mid), transform var(--fast) var(--ease); }
.rail-btn:hover { background: rgba(255, 255, 255, 0.08); color: var(--on-choc); }
.rail-btn:active { transform: scale(0.92); }
.rail-btn.on { background: linear-gradient(180deg, #f6efe6, #d8cbbd); color: var(--choc-800); }
.tip { position: absolute; left: 52px; top: 50%; transform: translate(-6px, -50%); opacity: 0; pointer-events: none;
       white-space: nowrap; font-size: 12px; padding: 5px 10px; border-radius: 8px; color: var(--ink);
       background: var(--cream-2); box-shadow: var(--shadow-card); transition: opacity var(--fast), transform var(--mid) var(--ease); }
.rail-btn:hover .tip, .rail-btn:focus-visible .tip { opacity: 1; transform: translate(0, -50%); }

/* sheet */
.sheet { position: relative; max-width: 1240px; width: 100%; margin: 0 auto; padding: 30px 30px 40px; min-height: 70vh; }
.login { margin-bottom: 18px; }

/* tab bar */
.tabbar { position: fixed; left: 50%; bottom: 18px; transform: translateX(-50%); display: flex; align-items: center;
          gap: 2px; padding: 6px; border-radius: 99px; z-index: 5; max-width: calc(100vw - 24px); overflow-x: auto; }
.tab { position: relative; z-index: 1; border: 0; background: none; cursor: pointer; height: 38px; padding: 0 18px;
       border-radius: 99px; color: var(--on-choc-2); font-size: 13px; font-weight: 500; white-space: nowrap;
       transition: color var(--mid) var(--ease); }
.tab.on { color: var(--choc-900); }
.tab:not(.on):hover { color: var(--on-choc); }
.pill { position: absolute; top: 6px; height: 38px; border-radius: 99px;
        background: linear-gradient(180deg, #faf6f0, #e3d8cb); box-shadow: 0 1px 0 #fff inset, 0 4px 10px rgba(0, 0, 0, 0.35);
        transition: left 460ms var(--ease), width 460ms var(--ease); }
.talk { margin-left: 6px; width: 40px; height: 40px; border-radius: 50%; border: 0; cursor: pointer; display: grid; place-items: center;
        background: linear-gradient(180deg, #f6efe6, #d8cbbd); box-shadow: 0 1px 0 #fff inset, 0 4px 10px rgba(0, 0, 0, 0.35);
        transition: transform var(--fast) var(--ease); }
.talk:active, .talk.on { transform: scale(0.94); }

.offline { position: fixed; top: 74px; left: 50%; transform: translateX(-50%); z-index: 6; font-size: 13px;
           padding: 8px 14px; border-radius: 12px; background: var(--cream-2); box-shadow: var(--shadow-lift); }

@media (max-width: 760px) {
  .app { padding: 12px 12px 96px; }
  .rail { display: none; }
  .who span:last-child { display: none; }
  .sheet { padding: 20px 16px 28px; border-radius: 26px; }
}
</style>
