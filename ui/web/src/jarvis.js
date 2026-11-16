// Jarvis connection for the web UI: one reactive store every page reads, and api() to send commands.
//
// 1. Login: `python run.py ui` opens /#token=…; it is swapped for an HttpOnly cookie (POST /api/login)
//    and removed from the address bar.
// 2. Live: one WebSocket (/ws). First message = full snapshot, then events in order. State events
//    carry a revision number; anything older than what is shown is ignored.
// 3. Reconnect: if Jarvis stops or restarts, retry with a growing delay; the next snapshot replaces all.
// 4. Commands: POST /api/<command> with the X-Jarvis header (the server refuses POSTs without it).
import { reactive } from "vue";

export const jarvis = reactive({
  live: false, loggedIn: true,
  status: "off", reason: "", rev: -1,
  partial: "", caption: "", level: 0,
  muted: false, standby: false, dictating: false, handsFree: false, handsFreeOutput: "", voiceEnrolled: false,
  followUntil: 0, strangerAt: 0, // follow-up window end (ms) and when a voice wasn't recognised (v1.17) safetyLevel: "task", questions: [],
  userName: "", voice: "", version: "", uptime: 0,
  messages: [], // chat: {id, who: "you"|"jarvis", text, origin, heard, raw}
  turns: [],    // finished turns with timings (Timeline)
  audit: [],    // newest last (Safety)
  learnedAt: 0, // bumped when the learned fast path changes (the Memory page reloads)
});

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
    history.replaceState(null, "", "/" + page);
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

export async function refreshAudit() {
  // The newest audit entries (Safety page and Home).
  jarvis.audit = await api("audit", { count: 40 }).catch(() => jarvis.audit);
}

function handle(e) {
  // One daemon event -> the store.
  const kind = e.event;
  if (kind === "snapshot") {
    jarvis.rev = e.rev; jarvis.status = e.state; jarvis.reason = e.reason || "";
    jarvis.muted = !!e.muted; jarvis.standby = !!e.standby; jarvis.dictating = !!e.dictating;
    jarvis.handsFree = !!e.hands_free; jarvis.handsFreeOutput = e.hands_free_output || "";
    jarvis.voiceEnrolled = !!e.voice_enrolled; jarvis.safetyLevel = e.safety_level || "task";
    jarvis.questions = e.questions || []; jarvis.userName = e.user_name || "";
    jarvis.voice = e.voice || ""; jarvis.version = e.version; jarvis.uptime = e.uptime_s;
    jarvis.partial = ""; jarvis.level = 0;
    api("history", { count: 200 }).then((turns) => {
      jarvis.turns = turns;
      if (!jarvis.messages.length) { // a fresh page: show the recent conversation from Jarvis's own history
        for (const t of turns.slice(-30)) {
          if (t.text) say("you", t.text, { origin: t.origin, heard: t.origin === "voice", at: t.at * 1000 });
          if (t.reply) say("jarvis", t.reply, { at: t.at * 1000 });
        }
      }
    }).catch(() => {});
    refreshAudit();
  } else if (kind === "state") {
    if (e.rev <= jarvis.rev) return; // older than what we show
    jarvis.rev = e.rev; jarvis.status = e.state; jarvis.reason = e.reason || "";
    if (e.state === "listening") { jarvis.partial = ""; jarvis.caption = ""; }
    if (e.state === "idle") jarvis.level = 0;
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
  } else if (kind === "learned" || kind === "feedback") {
    jarvis.learnedAt = Date.now();
  } else if (kind === "setting") {
    if (e.key === "muted") jarvis.muted = !!e.value;
    if (e.key === "standby") jarvis.standby = !!e.value;
    if (e.key === "dictating") jarvis.dictating = !!e.value;
    if (e.key === "hands_free") { jarvis.handsFree = !!e.value; jarvis.handsFreeOutput = e.output || ""; }
    if (e.key === "safety.level") jarvis.safetyLevel = e.value;
    if (e.key === "voice.name") jarvis.voice = e.value;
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
}

// ---------- small helpers the pages share ----------

export function median(values) {
  // The middle value (ignores missing ones); 0 if there are none.
  const list = values.filter((v) => typeof v === "number").sort((a, b) => a - b);
  if (!list.length) return 0;
  const mid = Math.floor(list.length / 2);
  return list.length % 2 ? list[mid] : (list[mid - 1] + list[mid]) / 2;
}

export function greeting() {
  // "Good morning" / "Good afternoon" / "Good evening" by the local clock.
  const hour = new Date().getHours();
  return hour < 5 ? "Good evening" : hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
}

export function clock(seconds) {
  // Unix seconds -> "14:05" (today's turns need no date).
  return new Date(seconds * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
}

export const TIER_COLOURS = { control: "#e3a73f", action: "#e0745e", placeholder: "#3b2e26", local: "#6fc2ab",
                              claude: "#4f7fe0", sonnet: "#2b4fa8", groq: "#8a6cf0", rule: "#4c9a67", learned: "#6fc2ab",
                              agent: "#b9a597",
                              dictation: "#b9a597" };

export function when(seconds) {
  // Unix seconds -> "14:05" today, else "16 Nov 14:05" (History and Memory list older things).
  const date = new Date(seconds * 1000);
  return date.toDateString() === new Date().toDateString() ? clock(seconds)
    : date.toLocaleDateString([], { day: "numeric", month: "short" }) + " " + clock(seconds);
}

export function download(name, text, type = "application/json") {
  // Save text as a file (built in the browser; nothing is sent anywhere).
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type }));
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}
