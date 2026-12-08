// The web UI's search (v1.39): find a page, a setting or a switch by any words you remember, and open it.
//
//   const index = buildIndex(views, sections, modes, schema)   // App.vue, once the settings schema is loaded
//   search(index, "voice speed")                               // -> the best hits first, at most `limit`
//
// What it knows: every page (its name, its section, and the words for what is on it: KEYWORDS below), every setting
// from the daemon's settings schema (its help line, opened on the Settings page it belongs to: SETTING_VIEW), and
// the Modes switches. Every typed word must match somewhere (any order, the start of a word is enough). A name match
// beats a match in the words about a page. Plain data in, plain data out: no Vue here, so it is easy to test.

// ---------- what each page holds, in the words someone would type ----------
export const KEYWORDS = {
  home: "overview command dashboard status today systems",
  hud: "full screen hud reactor",
  chat: "chat conversation message type ask talk",
  history: "history past turns what i said log requests",
  timeline: "speed timings latency fast slow first words",
  agents: "coding agents claude code codex antigravity claude desktop terminal jobs",
  research: "research reports web",
  system: "tasks diagnostics cpu ram memory usage processes slow pc battery disk temperature",
  memory: "memory notes remember facts saved",
  browser: "browser chrome profiles pages tabs work personal",
  "browser/setup": "chrome setup extension open browser use install",
  whatsapp: "whatsapp community groups replies limits auto draft",
  "whatsapp/setup": "whatsapp web connect qr setup",
  devices: "phone android mobile app pair pairing qr code firewall ufw tailscale wifi",
  safety: "safety level ask task free audit log refused permissions what jarvis can do actions",
  "safety/privacy": "privacy screen screenshots cloud claude vision screen agent",
  "settings/voice": "voice speed speak sound tts female male supertonic phonon voices",
  "settings/hearing": "hearing microphone mic speech stt groq deepgram names vocabulary accent hands free wake",
  "settings/brain": "brain model claude haiku sonnet effort persona thinking",
  "settings/shortcuts": "shortcuts keys keyboard hotkey super z talk key",
  "settings/day": "your day work limit study breaks proactive speaking up briefing focus meals sleep calendar calendars reminders meeting join mail gmail",
  "settings/you": "profile name gender male female sir ma'am character panda owl penguin jarvis colours palette theme size",
  "settings/keys": "api keys key groq deepgram anthropic secrets",
  about: "about updates update version github install release",
};

// a setting's section (the part of its key before the dot) -> the page that shows it
export const SETTING_VIEW = {
  assistant: "settings/you", user: "settings/you", companion: "settings/you", voice: "settings/voice",
  stt: "settings/hearing", hearing: "settings/hearing", handsfree: "settings/hearing", brain: "settings/brain",
  keys: "settings/shortcuts", safety: "safety", privacy: "safety/privacy", phone: "devices", day: "settings/day",
  work: "settings/day", proactive: "settings/day", routines: "settings/day", study: "settings/day",
  whatsapp: "whatsapp", browser: "browser/setup", updates: "about",
};

// ---------- building the index ----------
// views: App.vue's VIEWS ({id, label, section}); sections: its SECTIONS ({id, label, icon, views}); modes: its MODES
// ({label, run}); schema: the daemon's settings rows ({key, help}), or [] before they arrive. go(id) opens a page.
export function buildIndex(views, sections, modes, schema, go) {
  const sectionOf = (id) => sections.find((s) => s.views.some((v) => v.id === id));
  const items = [];
  for (const v of views) {
    const s = sectionOf(v.id);
    if (!s) continue;
    items.push({ kind: s.views.length > 1 ? s.label : "Page", label: v.label, icon: s.icon, about: KEYWORDS[v.id] || "",
                 run: () => go(v.id) });
  }
  for (const m of modes) items.push({ kind: "Switch", label: m.label, icon: "sliders", about: "mode switch on off", run: m.run });
  for (const row of schema) {
    const view = SETTING_VIEW[String(row.key).split(".")[0]];
    const target = view && views.find((v) => v.id === view);
    if (!target || !row.help) continue;
    items.push({ kind: `Setting · ${target.label}`, label: row.help, icon: sectionOf(view)?.icon || "settings",
                 about: String(row.key).replace(/[._]/g, " "), run: () => go(view), setting: true });
  }
  return items;
}

// ---------- matching ----------
const words = (text) => text.toLowerCase().split(/[^a-z0-9']+/).filter(Boolean);

// How well one item matches the typed words: 0 = not at all. Every typed word must start some word of the item.
function score(item, typed) {
  const name = words(item.label);
  const rest = words(`${item.kind} ${item.about}`);
  let total = 0;
  for (const t of typed) {
    if (name.some((w) => w.startsWith(t))) total += 3;
    else if (rest.some((w) => w.startsWith(t))) total += 1;
    else return 0;
  }
  return total + (item.setting ? 0 : 0.5); // a page before a setting that matches as well
}

// The hits for a query, best first; with nothing typed, the pages in sidebar order.
export function search(items, query, limit = 9) {
  const typed = words(query);
  if (!typed.length) return items.filter((i) => !i.setting).slice(0, limit);
  return items.map((item, order) => ({ item, order, s: score(item, typed) }))
    .filter((h) => h.s > 0)
    .sort((a, b) => b.s - a.s || a.order - b.order)
    .slice(0, limit)
    .map((h) => h.item);
}
