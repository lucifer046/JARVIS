// Jarvis connection for the web UI: one reactive store every page reads, and api() to send commands.
//
// 1. Login: `python run.py ui` opens /#token=…; it is swapped for an HttpOnly cookie (POST /api/login)
//    and removed from the address bar.
// 2. Live: one WebSocket (/ws). First message = full snapshot, then events in order. State events
//    carry a revision number; anything older than what is shown is ignored.
// 3. Reconnect: if Jarvis stops or restarts, retry with a growing delay; the next snapshot replaces all.
// 4. Commands: POST /api/<command> with the X-Jarvis header (the server refuses POSTs without it).
// 5. New build: when `npm run build` writes a new UI, an open page notices and reloads by itself.
// 6. Look: the character palette (D253), remembered in this browser.
import { computed, reactive, ref, unref, watch } from "vue";

// A Jarvis command to type in the project folder, as this computer runs it (v1.45): a Mac's own python3 is too old,
// so there it goes through uv ("uv run python run.py ui"); on Linux plain "python run.py ui"
export function pyCommand(args) {
  return `${jarvis.mac ? "uv run python" : "python"} ${args}`;
}

export const jarvis = reactive({
  live: false, loggedIn: true,
  status: "off", reason: "", rev: -1, updateWaiting: false, talkKey: "Super+Z",
  // the daemon runs on a Mac (v1.45): the pages word keys, commands and features the Mac's way. Until the first
  // snapshot, this browser's own system answers (the web UI is opened on the computer Jarvis runs on)
  mac: typeof navigator !== "undefined" && /Mac/.test(navigator.platform || ""),
  partial: "", caption: "", level: 0,
  muted: false, standby: false, dictating: false, handsFree: false, handsFreeOutput: "", voiceEnrolled: false,
  camera: false, // the hand-gesture camera is on (v1.27; the rail's Gestures button lights up)
  followUntil: 0, strangerAt: 0, // follow-up window end (ms) and when a voice wasn't recognised (v1.17)
  safetyLevel: "task", questions: [],
  userName: "", voice: "", version: "", uptime: 0,
  name: "Jarvis", // v1.42 (D274): what the assistant is called (assistant.name); the brand in the top left stays JARVIS
  messages: [], // chat: {id, who: "you"|"jarvis", text, origin, heard, raw}
  turns: [],    // finished turns with timings (Timeline)
  audit: [],    // newest last (Safety)
  learnedAt: 0, // bumped when the learned fast path changes (the Memory page reloads)
  settingAt: 0, // bumped when any setting changes, even by voice (the Settings page reloads)
  snapshotAt: 0, // when the last snapshot came (uptime = its uptime + the time since)
  character: "jarvis", // the desktop character (companion.character): the web UI's colours follow it
  pairing: null, // v1.28: a phone that just sent its pairing code {device_id, name, model, check} (Devices page)
  devicesAt: 0, // bumped when a phone pairs or starts viewing the screen (the Devices page reloads)
  day: null, // v1.35: today at the PC {work_s, study_s, other_s, limit_s, enabled, on, reached, week}, every 30 s
  answerAt: 0, // D214: bumped when a full worked answer arrives (the reader window loads it)
});

// small page-to-page wishes: which Settings section to show (Memory's "Your name list" opens Hearing)
export const ui = reactive({ settingsTab: "voice" });

let nextId = 1;

export async function api(command, args = {}) {
  // Send one command; returns its result or throws with the daemon's error text.
  const response = await fetch(`/api/${command}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Jarvis": "1" },
    body: JSON.stringify(args),
  });
  const reply = await response.json().catch(() => ({ ok: false, error: `HTTP ${response.status}` }));
  if (!reply.ok) throw new Error(reply.error);
  return reply.result;
}

async function login() {
  // #token=…[&page=history] -> cookie; then check we are allowed in. page: the bar panel's buttons
  // (History, Memory, Settings) open the web UI straight on that page.
  const params = new URLSearchParams(location.hash.slice(1));
  const token = params.get("token");
  if (token) {
    await api("login", { token }).catch(() => {});
    const page = /^[a-z]+$/.test(params.get("page") || "") ? `#/${params.get("page")}` : "";
    history.replaceState(null, "", location.pathname + page); // "/" or "/reader" (D214): the page stays itself
    window.dispatchEvent(new PopStateEvent("popstate")); // App.vue shows the page from the address
  }
  const check = await fetch("/api/status");
  jarvis.loggedIn = check.status !== 401;
  return check.ok;
}

function say(who, text, extra = {}) {
  // Add a chat line; consecutive Jarvis clauses of one reply join into one bubble.
  const last = jarvis.messages[jarvis.messages.length - 1];
  if (who === "jarvis" && extra.part > 0 && last && last.who === "jarvis") {
    last.text += " " + text;
    return;
  }
  jarvis.messages.push({ id: nextId++, who, text, at: Date.now(), ...extra });
  if (jarvis.messages.length > 200) jarvis.messages.shift();
}

function attachTurn(t) {
  // D276: a finished turn gives its reply what was done and how fast: chips and a speed in the chat's header line.
  // The reply is the newest Jarvis line since your last message; a turn that only acted gets a line of its own.
  const acts = (t.actions || []).filter((a) => a.said || a.kind).map((a) => ({ said: a.said || actionTitle(a.kind), status: a.status }));
  const ms = t.ms ? (t.ms.first_words ?? t.ms.total) : null;
  let reply = null;
  for (let i = jarvis.messages.length - 1; i >= 0 && jarvis.messages[i].who !== "you"; i--) {
    if (!jarvis.messages[i].full) { reply = jarvis.messages[i]; break; }
  }
  if (!reply && acts.length) {
    jarvis.messages.push({ id: nextId++, who: "jarvis", text: "", at: (t.at ? t.at * 1000 : Date.now()) });
    reply = jarvis.messages[jarvis.messages.length - 1];
  }
  if (reply) Object.assign(reply, { acts, ms });
}

// ---------- the GitHub update (D244): the rail's Check update key and the top bar's Install update ----------
// status is the `updates` command's: {ok, why, behind, version, new_version, count, changes, …} (update.py's)
// note: what the Install button says after a click (said: Jarvis's words in full)
export const update = reactive({ status: {}, checking: false, asked: false, note: "", said: "" });
export const updateReady = computed(() => !!update.status.ok && update.status.behind > 0);

export async function checkUpdate(fetchNow = false) {
  // fetchNow=false (the page opens): instant, from what the last check brought from GitHub (Jarvis checks every
  // 6 hours); true (the key, About's Check now): asks GitHub now, a few seconds
  if (update.checking) return;
  update.checking = fetchNow;
  const found = await api("updates", { check: fetchNow })
    .catch((error) => ({ status: { why: String(error.message || error) } }));
  update.status = found.status || {};
  update.checking = false;
  if (fetchNow) update.asked = true;
  return found;
}

export async function installUpdate() {
  // v1.40 (D272): your click on Install is the yes: Jarvis installs the update and restarts by itself, without
  // asking again (the gate still checks and audits it). This page reconnects once the new version is up.
  update.note = "Installing…";
  const result = await api("update_install")
    .catch((error) => ({ status: "failed", message: String(error.message || error) }));
  update.said = result?.message || ""; // in full, as the button's tooltip
  update.note = result?.status === "done" ? "Installing: Jarvis restarts by itself in a minute or two"
    : result?.status === "asked" ? "Waiting for your fingerprint on the phone" : update.said;
}

export async function refreshAudit() {
  // The newest audit entries (Safety page and Home). 120 lines = about 60 actions (most write two lines).
  jarvis.audit = await api("audit", { count: 120 }).catch(() => jarvis.audit);
}

function handle(e) {
  // One daemon event -> the store.
  const kind = e.event;
  if (kind === "snapshot") {
    jarvis.rev = e.rev; jarvis.status = e.state; jarvis.reason = e.reason || "";
    jarvis.muted = !!e.muted; jarvis.standby = !!e.standby; jarvis.dictating = !!e.dictating;
    jarvis.handsFree = !!e.hands_free; jarvis.handsFreeOutput = e.hands_free_output || "";
    jarvis.camera = !!e.camera;
    jarvis.voiceEnrolled = !!e.voice_enrolled; jarvis.safetyLevel = e.safety_level || "task";
    jarvis.questions = e.questions || []; jarvis.userName = e.user_name || "";
    jarvis.name = e.assistant_name || "Jarvis";
    jarvis.voice = e.voice || ""; jarvis.version = e.version; jarvis.uptime = e.uptime_s; jarvis.snapshotAt = Date.now();
    jarvis.character = (e.companion || {}).character || "jarvis";
    jarvis.updateWaiting = !!e.update_waiting; // F54: newer code on disk: "Restart to update"
    jarvis.talkKey = e.talk_key || ""; // D305: as this computer names it ("Super+Z", or "Cmd+Option+Z" on a Mac)
    jarvis.mac = e.system === "macos";
    jarvis.partial = ""; jarvis.level = 0;
    api("history", { count: 200 }).then((turns) => {
      jarvis.turns = turns;
      if (!jarvis.messages.length) { // a fresh page: show the recent conversation from Jarvis's own history
        for (const t of turns.slice(-30)) {
          if (t.text) say("you", t.text, { origin: t.origin, heard: t.origin === "voice", at: t.at * 1000 });
          if (t.reply) say("jarvis", t.reply, { at: t.at * 1000 });
          attachTurn(t); // D276: its actions and speed
        }
      }
    }).catch(() => {});
    refreshAudit();
    checkUpdate(); // D244: on every (re)connect: Install update shows if one is known, and goes after an update
  } else if (kind === "state") {
    if (e.rev <= jarvis.rev) return; // older than what we show
    jarvis.rev = e.rev; jarvis.status = e.state; jarvis.reason = e.reason || "";
    if (e.state === "listening") { jarvis.partial = ""; jarvis.caption = ""; }
    if (e.state === "idle") jarvis.level = 0;
  } else if (kind === "update_waiting") {
    jarvis.updateWaiting = true;
  } else if (kind === "partial") {
    jarvis.partial = e.text;
  } else if (kind === "heard") {
    jarvis.partial = "";
    if (e.text) say("you", e.text, { origin: "voice", heard: true, raw: e.raw, repaired: e.repaired });
  } else if (kind === "turn") {
    if (e.origin !== "voice") say("you", e.text, { origin: e.origin });
  } else if (kind === "caption") {
    jarvis.caption = e.part > 0 ? `${jarvis.caption} ${e.text}` : e.text;
    say("jarvis", e.text, { part: e.part || 0 });
  } else if (kind === "level") {
    jarvis.level = e.value;
  } else if (kind === "turn_done") {
    attachTurn(e); // D276: the reply's chips and speed
    jarvis.turns.push(e);
    if (jarvis.turns.length > 200) jarvis.turns.shift();
  } else if (kind === "confirm") {
    jarvis.questions.push({ token: e.token, question: e.question, origin: e.origin });
    refreshAudit();
  } else if (kind === "confirm_done") {
    jarvis.questions = jarvis.questions.filter((q) => q.token !== e.token);
    refreshAudit();
  } else if (kind === "action") {
    refreshAudit();
  } else if (kind === "follow_up") {
    jarvis.followUntil = e.seconds > 0 ? Date.now() + e.seconds * 1000 : 0;
  } else if (kind === "speaker") {
    jarvis.strangerAt = Date.now();
  } else if (kind === "answer") {
    say("jarvis", e.text, { full: true }); // Sonnet's full worked answer: shown, never read aloud
    if (e.reader) jarvis.answerAt = Date.now(); // D214: the reader window shows it with its formulas
  } else if (kind === "learned" || kind === "feedback") {
    jarvis.learnedAt = Date.now();
  } else if (kind === "phone_pairing") {
    jarvis.pairing = { device_id: e.device_id, name: e.name, model: e.model, check: e.check };
    jarvis.devicesAt = Date.now();
  } else if (kind === "phone_viewing") {
    jarvis.devicesAt = Date.now();
  } else if (kind === "day") {
    jarvis.day = e; // the day watcher's numbers (Overview's Today card, Settings → Day)
  } else if (kind === "setting") {
    jarvis.settingAt = Date.now();
    if (e.key === "muted") jarvis.muted = !!e.value;
    if (e.key === "standby") jarvis.standby = !!e.value;
    if (e.key === "dictating") jarvis.dictating = !!e.value;
    if (e.key === "camera") jarvis.camera = !!e.value; // gestures on/off from voice, the panel or the rail
    if (e.key === "hands_free") { jarvis.handsFree = !!e.value; jarvis.handsFreeOutput = e.output || ""; }
    if (e.key === "safety.level") jarvis.safetyLevel = e.value;
    if (e.key === "voice.name") jarvis.voice = e.value;
    if (e.key === "assistant.name") jarvis.name = e.value || "Jarvis"; // v1.42: renamed by voice, the phone or a page
    if (e.key === "companion.character") jarvis.character = e.value; // the character theme follows (D123)
  }
}

function connect(delay = 500) {
  // Open /ws; on close keep retrying (max 5 s apart) until Jarvis is back.
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  ws.onopen = () => { jarvis.live = true; delay = 500; };
  ws.onmessage = (message) => handle(JSON.parse(message.data));
  ws.onclose = () => {
    jarvis.live = false; jarvis.status = "off"; jarvis.rev = -1;
    setTimeout(async () => {
      const ok = await login().catch(() => false);
      connect(ok ? 500 : Math.min(delay * 2, 5000));
    }, delay);
  };
}

export function start() {
  // Called once by main.js.
  login().then(() => connect()).catch(() => connect());
  if (BUILD) { // only a built page (the dev server reloads by itself)
    setInterval(checkBuild, 3000);
    document.addEventListener("visibilitychange", checkBuild);
  }
}

// ---------- new build: reload by itself ----------
// Vue updates the page when data changes, but new code needs a fresh page. The daemon serves the page uncached,
// so we compare the script it names now with the one this page was loaded from. Two pages use this (D214): the
// web UI (/, index-….js) and the answer reader (/reader, reader-….js).

const ENTRY = /\/assets\/(index|reader)-[\w-]+\.js/;
const BUILD = [...document.querySelectorAll('script[src*="/assets/"]')].map((s) => s.getAttribute("src"))
  .find((src) => ENTRY.test(src)) || "";

async function checkBuild() {
  // Reload when a new build is fully on disk; never while you are typing (your text would be lost).
  if (document.hidden) return;
  const typing = document.activeElement?.matches?.("input, textarea") && document.activeElement.value;
  if (typing) return; // asked again in 3 s
  const page = await fetch(location.pathname, { cache: "no-store" }).then((r) => (r.ok ? r.text() : "")).catch(() => "");
  const found = page.match(ENTRY)?.[0];
  if (!found || found === BUILD) return; // same build, or the daemon is down / mid-build
  // vite writes index.html near the end; make sure the new script really loads before leaving this page
  const ready = await fetch(found, { method: "HEAD", cache: "no-store" }).then((r) => r.ok).catch(() => false);
  if (ready) location.reload();
}

// ---------- look: the character palette (D253: dark only) ----------
// "auto" follows the desktop character (companion.character, live: the bar panel's switch arrives as a setting
// event); or one palette pinned in Settings, kept in this browser only (a look, not Jarvis data). jarvis.js sets
// <html data-skin> to the palette in use; theme.css + skins.css read it. Switching crossfades the page.

const SKIN_KEY = "jarvis.skin";
export const SKINS = ["jarvis", "panda", "owl", "penguin"];
export const look = reactive({ skinChoice: "auto" });
// an old or unknown character (auren, veyra, orb) shows Jarvis, as the desktop does
export const skin = computed(() => look.skinChoice !== "auto" ? look.skinChoice
  : SKINS.includes(jarvis.character) ? jarvis.character : "jarvis");

export function startTheme() {
  // Called once by main.js before the app shows, so the first paint already has the right colours.
  try {
    localStorage.removeItem("jarvis.theme"); // D253: the old light / dark choice is gone
    const pinned = localStorage.getItem(SKIN_KEY);
    if (SKINS.includes(pinned)) look.skinChoice = pinned;
  } catch { /* storage blocked: follow the character */ }
  applyTheme();
  lockLook();
  // from now on every change (your pick, the character) crossfades into the new colours
  watch(skin, () => {
    if (document.startViewTransition && !document.hidden) document.startViewTransition(applyTheme);
    else applyTheme();
  });
}

export function setSkin(choice) {
  // "auto" (follow the character) | "jarvis" | "panda" | "owl" | "penguin": show it now and remember it
  look.skinChoice = choice;
  try {
    if (choice === "auto") localStorage.removeItem(SKIN_KEY);
    else localStorage.setItem(SKIN_KEY, choice);
  } catch { /* storage blocked: still works until the page closes */ }
}

// F343: theme extensions (dark-mode switchers, colour inverters) must not repaint the deck. Dark Reader and Chrome's
// auto dark mode stay off through index.html's meta tags; this watches for what any other extension adds to the page
// and takes it out: a stylesheet that isn't this server's own, a style sheet set from script, a filter on the page.
// (An extension that inserts CSS through the browser itself never reaches the page, so nothing can catch that.)
const ours = (node) => node.nodeName === "LINK" ? new URL(node.href, location.href).origin === location.origin
  : node.hasAttribute("data-vite-dev-id"); // the dev server's own <style> (npm run dev); the build uses <link>
function unpaint() {
  // remove foreign stylesheets, sheets set from script and filters on <html> / <body>
  for (const node of document.querySelectorAll("style, link[rel~='stylesheet']")) if (!ours(node)) node.remove();
  if (document.adoptedStyleSheets.length) document.adoptedStyleSheets = []; // the deck never uses them
  for (const el of [document.documentElement, document.body]) {
    if (el?.style.filter || el?.style.backgroundColor) { el.style.removeProperty("filter"); el.style.removeProperty("background-color"); }
  }
}
function lockLook() {
  // once now, then whenever something is added to <head>, <html> or <body>, or <html> / <body> is restyled. Not the
  // whole page: the deck restyles its own parts many times a second (the core's swell), and extensions add up top
  unpaint();
  const guard = new MutationObserver(unpaint), restyled = { childList: true, attributes: true, attributeFilter: ["style"] };
  guard.observe(document.documentElement, restyled);
  guard.observe(document.head, { childList: true });
  if (document.body) guard.observe(document.body, restyled);
}

function applyTheme() {
  document.documentElement.dataset.theme = "dark"; // kept for the answer reader's own styles
  document.documentElement.dataset.skin = skin.value;
}

// ---------- small helpers the pages share ----------

export function median(values) {
  // The middle value (ignores missing ones); 0 if there are none.
  const list = values.filter((v) => typeof v === "number").sort((a, b) => a - b);
  if (!list.length) return 0;
  const mid = Math.floor(list.length / 2);
  return list.length % 2 ? list[mid] : (list[mid - 1] + list[mid]) / 2;
}

// Jarvis's state in words (the top bar and Overview)
export const STATE_WORDS = { idle: "Ready", listening: "Listening", thinking: "Thinking", working: "Working",
                             speaking: "Speaking", confirm: "Waiting for you", error: "Something's wrong", off: "Offline" };

export function greeting() {
  // "Good morning" / "Good afternoon" / "Good evening" by the local clock.
  const hour = new Date().getHours();
  return hour < 5 ? "Good evening" : hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
}

// A part of the user manual on the website's docs reader, for the "More" links (D293): the detail moved off the deck.
// `part` is the heading's GitHub id ("7-whatsapp", "its-name"). It opens in your browser.
export const MANUAL = "https://lucifer046.github.io/JARVIS/docs/user-manual";
export const manual = (part) => `${MANUAL}#${part}`;

export function clock(seconds) {
  // Unix seconds -> "14:05" (today's turns need no date).
  return new Date(seconds * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
}

// who answered a turn -> its colour (theme tokens, so the colours suit light and dark)
export const TIER_COLOURS = { control: "var(--amber)", action: "var(--coral)", placeholder: "var(--ink-2)",
                              local: "var(--mint)", claude: "var(--blue)", sonnet: "var(--blue-deep)", groq: "var(--violet)",
                              coding: "var(--blue)", talk: "var(--taupe)",
                              rule: "var(--green)", learned: "var(--mint)", agent: "var(--taupe)", dictation: "var(--taupe)",
                              classifier: "var(--mint)", whatsapp: "var(--green)" };

// ---------- internal names in plain words (F162: "remote:1a2b3c4d", "share.status", "agent" were shown as is) ----------
// who answered a turn (turns.jsonl "tier"); "agent" = a brain was meant to answer but Jarvis asked "Did you say …?"
export const TIER_WORDS = { control: "Control word", rule: "Instant rule", learned: "Learned shortcut",
                            classifier: "Local model", local: "Local model", claude: "Claude", sonnet: "Claude (deep)",
                            groq: "Groq", agent: "Asked you first", placeholder: "No brain", whatsapp: "WhatsApp",
                            coding: "Claude (coding desk)", talk: "Talk mode",
                            echo: "Own voice", action: "Action", dictation: "Dictation", other: "Not heard" };
export const tierName = (tier) => TIER_WORDS[tier || "other"] || tier;

// the gate's own titles for action kinds ("share.status" -> its title), and the paired phones' names; both are
// asked for once, the first time a page needs them
const words = reactive({ titles: {}, phones: {} });
let wordsAsked = false;
function askWords() {
  if (wordsAsked || !jarvis.loggedIn) return;
  wordsAsked = true;
  api("actions").then((list) => list.forEach((a) => (words.titles[a.kind] = a.title))).catch(() => (wordsAsked = false));
  api("devices").then((info) => (info.devices || []).forEach((d) => (words.phones[d.id] = d.name))).catch(() => {});
}
export function actionTitle(kind) {
  askWords();
  return words.titles[kind] || kind;
}
export function originName(origin) {
  // "voice" -> "Spoken", "remote:1a2b3c4d" -> the phone's name, anything typed -> "Typed"
  askWords();
  if (String(origin).startsWith("remote:")) return words.phones[origin.slice(7)] || "Phone";
  return origin === "voice" ? "Spoken" : origin === "guest" ? "A guest's voice" : "Typed";
}

export function when(seconds) {
  // Unix seconds -> "14:05" today, else "16 Nov 14:05" (History and Memory list older things).
  const date = new Date(seconds * 1000);
  return date.toDateString() === new Date().toDateString() ? clock(seconds)
    : date.toLocaleDateString([], { day: "numeric", month: "short" }) + " " + clock(seconds);
}

export function mergeAudit(entries) {
  // One line per action: the gate writes ALLOW (or CONFIRMED after your yes) and then RAN for the same
  // action, so a RAN right after an ALLOW/CONFIRMED of the same kind and origin replaces it.
  // `asked: true` remembers that you were asked first. Entries stay newest last.
  const out = [];
  for (const e of entries) {
    const last = out[out.length - 1];
    if (e.decision === "RAN" && last && (last.decision === "ALLOW" || last.decision === "CONFIRMED")
        && last.kind === e.kind && last.origin === e.origin) {
      out.pop();
      out.push(last.decision === "CONFIRMED" ? { ...e, asked: true } : e);
    } else {
      out.push(e);
    }
  }
  return out;
}

export function paged(list, size) {
  // Split a list (a ref or computed) into pages of `size` rows, for <Pager>. Use p.shown in the v-for.
  // The page is kept in range when the list shrinks (a filter changed, a row was removed).
  const page = ref(1);
  const pages = computed(() => Math.max(1, Math.ceil(unref(list).length / size)));
  const shown = computed(() => {
    const at = Math.min(page.value, pages.value);
    return unref(list).slice((at - 1) * size, at * size);
  });
  watch(pages, (count) => { if (page.value > count) page.value = count; });
  return reactive({ page, pages, shown, size, total: computed(() => unref(list).length) });
}

export function counted(options, list, field) {
  // Filter chips with counts: [{value, label}] -> labels like "Read 4"; "all" counts everything.
  // Options with nothing to show are left out (except "all").
  return options
    .map((o) => ({ ...o, n: o.value === "all" ? list.length : list.filter((x) => field(x) === o.value).length }))
    .filter((o) => o.value === "all" || o.n)
    .map((o) => ({ value: o.value, label: `${o.label} ${o.n}` }));
}

export function download(name, text, type = "application/json") {
  // Save text as a file (built in the browser; nothing is sent anywhere).
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type }));
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}

// ---------- copying to the clipboard (F354) ----------

// Put text on the clipboard; true when it worked. The clipboard API needs a secure page with focus; when it refuses,
// a hidden text box is selected and copied the old way, so every Copy button works in the app windows too.
export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const box = document.createElement("textarea");
    box.value = text;
    box.setAttribute("readonly", "");
    box.style.position = "fixed";
    box.style.opacity = "0";
    document.body.appendChild(box);
    box.select();
    const done = document.execCommand("copy");
    box.remove();
    return done;
  }
}

// ---------- the assistant's own name (v1.42, D274) ----------
// "Jarvis" in a sentence is shown as the name you gave it (Friday …); never inside a path, a command or a key
// ("~/.jarvis", "jarvis doctor", JARVIS_HOME), and never the brand in the top left, which is always JARVIS.
export function named(text) {
  const words = String(text ?? "");
  return jarvis.name === "Jarvis" ? words : words.replace(/(?<![\w./~-])Jarvis(?![\w/]|\.\w)/g, jarvis.name);
}
export function addNames(app) {
  // every template can say {{ $name }} or $n("… Jarvis …") without an import; both follow a rename at once
  Object.defineProperty(app.config.globalProperties, "$name", { get: () => jarvis.name });
  // the computer in the words shown: "Mac" on a Mac, "PC" elsewhere (it follows the daemon's system, not the browser)
  Object.defineProperty(app.config.globalProperties, "$pc", { get: () => (jarvis.mac ? "Mac" : "PC") });
  app.config.globalProperties.$n = named;
}
