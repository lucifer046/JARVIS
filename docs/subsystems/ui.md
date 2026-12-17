# ui.md — Interface (minimal Quickshell overlay + bar panel, full Web UI in the browser)

> **Revised 2026-11-15 (D69–D75):** the full app is now a **web UI served by the daemon and opened in the browser** — it replaces the QML app window of D48. Quickshell keeps only the always-on, minimal surfaces (overlay mascot/orb + bar panel), modelled on Auren's real UI (§8). The full web spec is §9–§14. Where §1, §5 and §6b below mention a "Quickshell app window", §9 wins.

Decisions: D25 UI = mixture of Auren (Quickshell mascot/bar panel) and Kayra (full desktop app); stack chosen for low resource use and GPU acceleration → **Qt Quick/QML everywhere**, UI as a **separate thin client** of the daemon.

## 1. Surfaces
| Surface | Tech | Lives | Purpose |
|---|---|---|---|
| **Overlay orb/mascot** | Quickshell (QML, layer-shell) | always on | listening/thinking/speaking states, live captions, loudness-driven animation, yes/no buttons for confirmations, **safety-level toggle** (ask/task/free), mode switch (push-to-talk ↔ hands-free), mute |
| **Bar panel plugin** | Omarchy shell bar plugin (QML) | always on | status icon + quick settings (Auren's `kvm404.auren` pattern): brain mode, voice gender, privacy indicator ("audio leaving machine"), cloud/local state |
| **Full app = Web UI (D69, supersedes the D48 window)** | **Browser page served by the daemon** (`http://jarvis.localhost:<port>` since v1.18, D101; opened by `jarvis ui` in a Chrome app window; phone/LAN-ready, D71) — no Qt app window, no Electron/Tauri | on demand (daemon always serves; browser tab costs RAM only while open) | Home (status, last turns), Chat (typed), **Settings** (keys, voices, STT/TTS, brain, safety, browser profiles), **Memory** (list/delete/clear), History/logs, Research reports, Diagnostics (`jarvis doctor`), Gesture preview, benchmark/eval results |
All three read the **same state** and send the **same commands**; none contains business logic. Minimal = Quickshell (always-on, ~tens of MB). Maximal = Web UI (everything else).

## 2. Why not Kayra's PySide6 or Auren's QML-only
- Kayra's PySide6 dashboard lives **inside the assistant process**: Qt traps already cost you (PySide6 6.12 crash on 3.10/3.11, signals vs shutdown, `bootstrap` on a worker thread losing `signal.signal`, orb painting, GPU backdrop widget). A separate UI process removes that whole class of coupling.
- Auren's QML overlay is excellent for resource use but has no full app. Jarvis reuses its design and adds the app from the same QML components.
- Qt Widgets/`QPainter` are CPU-composited; Qt Quick's scene graph is GPU-rendered (RHI) by default → smoother and cheaper per frame. Kayra needed an OpenGL widget to approximate this.

## 3. Resource and GPU plan
- UI renders on the **integrated GPU** where the laptop has one (Ryzen 9 8945HS has a Radeon iGPU — verify): set render device so the **RTX 4060 stays reserved for compute** (local LLM/Whisper). Env/config switch `JARVIS_UI_GPU=igpu|dgpu|off`.
- Quickshell overlay: a few tens of MB (verify); animation driven by a 20 Hz loudness/state feed, not polling files.
- Full app is launched on demand and **exits to 0 MB**; the daemon never depends on it.
- No continuous repaint when idle (animations stop on idle state); shadows cached; avoid per-frame blur.
- Responsive from 480×520 up (compact rail <1100 px); never pin a column with fixed width inside a resize handler (Kayra lesson); smooth-scroll component reused on every scroll area.

## 4. Daemon ↔ UI protocol
- **State**: daemon exposes a Unix socket `jarvis.sock` (JSON-lines), read by Quickshell's socket type; the `state.json` file-watch path is dropped (D48). Events: `state`, `caption`, `level`(loudness), `confirm` (question + token id), `log`, `turn` events; UI sends commands (`talk`, `cancel`, `yes`, `no`, `set safety`, `set voice`, `ask <text>`, `reload`). `jarvis-ctl` is the same client from the shell (Hyprland keybind `Super+A` → `jarvis-ctl talk`).
- Voice state machine (Kayra `voice_state.py`): UI **renders** state by revision number, never resolves it; drops older revisions.
- **As built (v1.3):** states `off, starting, idle, listening, thinking, working, speaking, confirm, error, stopping` (`jarvis/core/events.py`). Events on `subscribe`: `snapshot` (first, full state), `state` (`rev`, `state`, `previous`, `reason`), `turn`, `caption`, `cancelled`, `setting`, `log`. Commands: `help ping status talk ask cancel set shutdown`. Protocol details at the top of `jarvis/ipc/socket.py`.
- A view built before the backend is ready subscribes and re-reads (Kayra "latched pre-boot read" bug).
- Confirmations: in-window confirm dialog + overlay buttons + key + voice, all the same `answer` command.
- Theme: reads Omarchy theme colours live; no hard-coded colours outside the theme file; mascot art external later.

## 5. Tech stack
| Concern | Choice |
|---|---|
| Toolkit | Quickshell (QML) for overlay, bar panel and the full app window (D48) |
| Language | QML only; no C++ build; **no Python in the UI process** |
| Rendering | Qt Quick RHI (OpenGL/Vulkan), iGPU preferred |
| IPC | Unix socket JSON-lines only |
| Packaging | QML files + `.desktop` entry that asks the running Quickshell instance to open the window; installs as part of Jarvis |

## 5b. Additions from the Jarvis/ease-of-use review (D33, D34)
- **HUD overlay mode** (off by default): translucent arc-reactor-style orb + tiles (time, weather, next event, CPU/GPU/battery, active tasks, captions) from existing services; **timeline panel** per turn (stage timings, which tier ran), **confidence indicator**, **camera-on indicator**, **private-mode indicator**, **text command bar** (hotkey), background **task list** with cancel. All read from `jarvis.sock`; no new data collection.
- Protocol note: the socket protocol is versioned and carries `origin`; the same stream will later feed a phone client ([remote-control-future](../future/remote-control-future.md)).

## 6. Open items
- Verify which GPU Qt picks on this machine and the actual RAM of the Quickshell overlay.
- Mascot/orb art direction (static orb first; character later).
- ~~Decide whether the full app is C++/QML or QML run by `qml6`~~ — decided: Quickshell window (D48).

## 6b. Approved optimizations (2026-11-12, D48, D67)
- **One codebase (D48):** Quickshell 0.3.2 is installed and already running the Omarchy shell, so its libraries are in memory. The full app is a normal window defined in the same QML tree and created only when opened; closing it destroys the window objects. Mentions of a C++ app, `qmake6` or `jarvis-app` elsewhere in this doc are superseded. Risk: Quickshell is pre-1.0 and its API can change — pin the version `install.sh` expects and check it in `doctor`.
- **Socket only (D48):** verify in M0 that Quickshell's socket type reconnects cleanly when the daemon restarts; if it does not, a 1-line reconnect timer in QML covers it.
- **New indicators (D67):** mic-health warning, dictation-active marker, follow-up-window countdown, speaker-not-recognised hint. Earcon choice and verbosity in Settings. Learned fast-path entries listed and removable in the Memory screen.
- **During a share (D64):** overlay and private windows are marked no-screen-share where Hyprland supports it.

---

## 7. Comparison — why Qt Quick for both surfaces (added 2026-11-12)
Tags: **[web]** secondary · **[doc]** your docs · **[judgment]** mine. **Honest gap: I found no usable memory benchmark for Qt Quick, GTK4 or Quickshell** in the searches, so those claims below are design reasoning that M0 must measure (`usertests/12_ui`).

### 7.1 Why the UI choice matters
It decides idle RAM, GPU use, crash isolation, and whether the overlay can sit on screen all day without cost. Kayra's in-process PySide6 app coupled UI crashes, threading and shutdown to the assistant itself **[doc]**.

### 7.2 Toolkits compared
| Option | Idle memory evidence | GPU rendering | Pros | Cons | Verdict |
|---|---|---|---|---|---|
| **Qt Quick/QML (+ Quickshell overlay)** | none found; one old (2020) app test saw ~70 MB less than Electron **[web]** | scene graph on GPU (RHI) by default [judgment] | native on Hyprland, Quickshell is QML, Omarchy apps already use it [doc], themes live | C++/QML skills; Qt traps [doc] | **chosen** |
| **Electron** | ~128–300 MB idle depending on source **[web]** | Chromium | web skills, huge ecosystem | heaviest; separate Chromium per app | no |
| **Tauri** | ~42–142 MB idle depending on source/platform **[web]** | system WebView | smaller than Electron | WebKitGTK quirks on Linux; web stack in a low-RAM design | possible alt for the *settings app* only |
| **GTK4 (+libadwaita)** | none found | GPU (GSK) | native, GNOME-style | not Qt/Quickshell; theme sync with Omarchy harder [judgment] | no |
| **PySide6 widgets (Kayra)** | in-process cost [doc] | CPU-composited widgets, GPU only via special widget [doc] | Python everywhere | coupled to daemon, crashes, 3.10/3.11 shiboken bug [doc] | no |
| **TUI only** | tiny | n/a | tiny | no overlay/HUD | complement (`jarvis chat`) |
Electron-vs-Tauri figures vary widely by methodology (e.g. 42 vs 168 MB in one test, 109 vs 128 MB in another) **[web]** → treat "Electron is huge" as true but the multiples as unreliable.

### 7.3 Why other assistants' UIs hurt
In-process UI (crash/shutdown coupling), CPU-composited blur/shadows, always-repainting animations, web-view apps on a low-RAM budget. Jarvis: separate thin client, idle animations stopped, iGPU rendering preference, on-demand full app that exits to 0 MB.

### 7.4 Sources
[Electron vs Tauri 2026](https://tech-insider.org/tauri-vs-electron-desktop-app-framework-2026/) · [Better Stack: Tauri vs Electron](https://betterstack.com/community/guides/scaling-nodejs/tauri-vs-electron-vs-deno-vs-electrobun/) · [Electron alternatives (KeeWeb)](https://github.com/keeweb/keeweb/wiki/Electron-alternatives) · your `KAYRA_UI_ARCHITECTURE.md`, `UI.md`, Auren `mascot.md`

---

# Part II — Minimal UI (Auren model) and maximal Web UI (added 2026-11-15)

> **As built (v1.7, D88):** minimal look on purpose, your design replaces it later. `ui/quickshell/JarvisLink.qml` (shared connection to `jarvis.sock`, reconnects every 2 s, drops older revisions), `ui/quickshell/shell.qml` (overlay: orb + bubble bottom-right, click-through except the orb, idle fade, Omarchy colours live; own `qs -p ui/quickshell` process the daemon starts when `ui.overlay = true`), `ui/quickshell/BarWidget.qml` + `manifest.json` (Omarchy bar plugin `jarvis.assistant`, runs inside the Omarchy shell; left = talk, middle = cancel, right = web UI). Installed by `python setup.py --desktop` (removed by `--undo-desktop`). Not yet: drag/resize, Yes/No buttons (v1.9), quick-settings panel (your design), no-screen-share rule (v1.21).
>
> **Replaced in v1.18 (D102):** the orb became the desktop companion (a Jarvis character, Auren, Veyra or the orb; drag/resize; fade/sleep). **Changed by D111:** the characters are now Jarvis, Panda, Owl and Penguin, with acting and a head-crash after mishaps ([companion.md](companion.md) §12) and `BarWidget.qml` became the bar panel `Panel.qml`; `ui.overlay` became `companion.enabled`. See [companion.md](companion.md) §11.

## 8. The minimal UI — what Auren actually has today (read from `~/Documents/Auren/docs/mascot.md`, `omarchy-plugin/Panel.qml`)
Source: **[doc]** Auren's own files. Jarvis keeps this as the "always-on, tiny" tier and does **not** grow it.

### 8.1 Overlay mascot (`mascot/shell.qml`, `mascots/common/MascotBase.qml`)
- A small character floats over the desktop: **Auren** (cobalt hover-bot, gold LED eyes) or **Veyra** (lavender fox spirit). Layer-shell overlay surface, on every workspace, never takes keyboard focus, not in the window list; **click-through everywhere except the body** (input mask) and the Yes/No buttons.
- **States → pose → bubble:** starting ("Waking up…") · idle (hovers, blinks, fades after 12 s, sleeps after 4 min) · listening (rings grow with voice; bubble = live transcript; "Press Super+A to send") · thinking (what you said) · working (typing pose; phrase like "Opening WhatsApp"; pointer pose when using the mouse) · speaking (mouth = equaliser; bubble = caption) · waiting for yes/no (head tilt, "?", **Yes**/**No** buttons) · error (X eyes) · off (grey, "click to start"). After a reply it smiles.
- **Interaction:** drag to move (place remembered), click = talk / click again = send / click while busy = stop, right-click = stop, hover = wake + hint; the size is the setting `companion.size` (small / medium / large, D167). Remote control: `qs … ipc call companion toggle|show|hide|poke|reset|state`.
- **Inputs:** daemon state file (state, live transcript, activity, caption, yes/no question) + a ~20 Hz loudness feed. Bubble colours follow the Omarchy theme (`~/.local/state/omarchy/current/theme/colors.toml`).
- **Preferences** (`mascot.json`): `mascot`, `idleOpacity` 0.45, `fadeAfter` 12 s, `sleepAfter` 240 s, `bubble`, `sleepAnimation`, `matchVoice`.
- **Measured (Auren, 2026-10-10):** ~104 MB private as its own Quickshell instance (bare Quickshell window ≈78 MB, mascot itself ≈25 MB); CPU ≈1 % awake-idle, ≈0.6 % faded, ≈6 % with the smooth sleep animation. Auren notes that moving it **into the Omarchy shell process** would save the ≈78 MB.

### 8.2 Bar plugin (`omarchy-plugin/Panel.qml`, module `kvm404.auren`)
- **Bar icon:** the mascot in pixels; bar colour when idle, mascot colour + bobbing while active, dim with shut eyes when off, a dot when an update is waiting. Right-click = fresh conversation.
- **Click → panel** (like Omarchy's settings panels; keyboard: arrows/hjkl, Enter, Esc, Tab to next panel): pages **Home** (live mascot, status, Yes/No, last exchange, quick switches) · **Mascot** (character, bubble, sleep animation, voice-follows-mascot, fade, size) · **Voice** (voice F2/M3/F1/M1, speed, quality, volume, pause, test, auto-send + delay) · **Brain** (auto/Claude/Codex, effort, how much it asks before risky actions, today's numbers) · **Updates** · **Vocabulary**. On/off, restart, log below.
- Talks to the daemon through a small ctl CLI; services via `systemctl --user`.

### 8.3 Jarvis minimal tier (what we keep, what changes)
| Keep from Auren | Change for Jarvis |
|---|---|
| Mascot states, bubble, click-through input mask, drag, fixed-size layer surface (no resize while dragging), Yes/No in the bubble, Omarchy-theme colours, idle fade/sleep, bar icon + dot, Home/Voice/Brain-style quick pages | Read **`jarvis.sock`** (not `state.json`) and the loudness event; run **inside the Omarchy shell process** as a plugin (saves ≈78 MB, D48); character art stays a plugin (Auren/Veyra remain selectable; "Jarvis orb" added, §12); the bar panel shrinks to **quick settings only** (brain mode, voice, safety level, privacy indicator, mute) with an **"Open Jarvis UI"** button → `jarvis ui`. Full Settings/Memory/History/Diagnostics pages are removed from the panel and live in the Web UI |

**Minimal-tier acceptance:** overlay + bar panel work with the Web UI never opened, and with the browser closed.

> **Planned (D100):** the full Auren-style companion (a new Jarvis character + Auren/Veyra, drag/resize/fade/sleep, and the bar panel with quick pages) is step **v1.18**: [companion.md](companion.md).

## 9. The maximal UI — the Jarvis Web UI (D69)
A local web app served by the daemon, opened in the default browser by `jarvis ui` (also a `.desktop` entry, bar-panel button, and a PWA "Install" so it gets its own window without a browser chrome).

### 9.1 Pages (full list; ✅ = core, ➕ = later)
| Page | What it holds | |
|---|---|---|
| **Home / Live** | state orb, live captions, loudness, last turns, current task, **confirm banner** (Yes/No, same `answer` command), mic/privacy/private-mode/camera/dictation indicators, safety-level + mode (push-to-talk ↔ hands-free) + mute | ✅ |
| **Chat** | typed chat sharing history with voice turns; markdown rendering; attach file/screenshot; "speak this reply" button | ✅ |
| **Timeline** | per-turn stage timings (VAD → STT → tier T0/T1/T2/T3 → safety → executor → verify → TTS), confidence, which tier ran, tool calls, cost/tokens | ✅ |
| **Safety & approvals** | pending confirmations, audit log (allow/confirm/deny with reason), per-task allowlists, policy viewer, kill switch | ✅ |
| **Settings** | keys (stored in keyring, never shown back), STT/TTS engines, **voice audition** (all 10 voices), speed/steps/volume, brain tiers & effort, wake word & name (`assistant.name`), safety level, browser profiles, privacy (`privacy.screen_to_cloud`), earcons/verbosity, UI GPU switch | ✅ |
| **WhatsApp → Chats** *(built v1.19; was Settings → WhatsApp until D255; several communities and other groups from v1.46, D312)* | find your communities and tick their groups (each confirmed by exact name), add other groups through WhatsApp's own Groups filter, take any out; each group's mode (Off / Read only / Drafts / Auto; no Auto for an announcements group); "Watch my groups" (On / Off: a check every 5 min that replies in auto groups, off by default, D114); the limits for replies sent by themselves, quiet hours, messages read per group, the delete time, the media switch (voice notes, pictures and small PDFs, off by default, D313); always-ask topics (checked before saving) and a rule for each person (ask, draft or skip, D314: ask = always needs you, draft = a draft is welcome but never sent by itself, skip = left out, except a message that mentions you); the replies waiting and the sends scheduled for later (Send, Skip, Cancel); "Sent today" (memory only); a connected chip. Changes only from this computer (`whatsapp_mode`, `whatsapp_limits`, `whatsapp_periodic`, `whatsapp_people`), never by a brain | ✅ |
| **Memory** | *(v1.13 first version: learned shortcuts with count + Remove, corrected names; typed memories come in v1.24)* typed memories with expiry, edit/delete/clear, learned fast-path entries (list/remove), vocabulary/corrections table, notes search | ✅ |
| **History & logs** | *(v1.13: page "History" — search all saved turns, ask again, mark wrong, export JSON; the event/audit log stays on Safety; retention in v1.26)* searchable turns, event log, replay a turn, export; retention controls | ✅ |
| **Tasks & agents** | background task list with cancel, coding-agent sessions (Claude Code/Codex) with live output, scheduled/proactive jobs | ✅ |
| **Screen & browser** | what Jarvis sees (annotated screenshot with numbered boxes), browser profile/page being driven, screen-share state machine trace; **no continuous capture** — frames only on demand or during an action | ✅ (live view ➕) |
| **Research & reports** | rendered markdown reports, sources, save/export | ✅ |
| **Diagnostics** | `jarvis doctor`, service health, mic health, GPU/RAM/CPU, benchmark & eval results, usertests runner | ✅ |
| **Automations & skills** | catalogue of actions/skills with enable/disable, trigger editor (routines, schedules), try-it box | ➕ |
| **Devices / Phone** | paired devices, QR pairing, revoke, push-notification (ntfy/Telegram) settings | ✅ (D71) |
| **HUD page** | full-screen "Jarvis" arc-reactor view: orb + tiles (time, weather, next event, CPU/GPU/battery, tasks, captions) — also the wall-display / second-monitor mode | ➕ (D72) |
| **Updates / About** | version, update check, changelog, licences | ➕ |

### 9.2 Cross-cutting UX
Command palette (`Ctrl+K`) to run any action/setting; global search; keyboard-first (same Vim keys as the bar panel); responsive (phone layout, compact rail <1100 px, never fixed-width columns in resize handlers — Kayra lesson); dark/light from the Omarchy theme; i18n-ready strings; accessibility (focus rings, reduced-motion switch, captions always available).

> **As built (v1.8, D90):** `ui/web/` is a Vue 3 + Vite project (`src/App.vue` shell, `src/jarvis.js` store + connection, `src/theme.css` design tokens, `src/components/` Orb, AreaChart, Donut, Stat, Seg, Icon; `src/pages/` Home, Chat, Timeline, Safety, Settings). `python setup.py` builds it into `ui/web/dist`, which the daemon serves (`/` and `/assets`). Design: your references — warm cream sheet and cards, chocolate top bar / left rail / floating tab bar, skeuomorphic raised and inset surfaces, Inter font bundled locally, glass orb; motion: staggered rise, page glide, sliding tab pill and segmented thumbs, counting numbers, self-drawing charts, breathing/listening/thinking orb; all off under "reduce motion". The web UI no longer follows the Omarchy theme (the overlay still does).

> **Light and dark, live builds (D117, 2026-11-17):** `theme.css` holds every colour as a token, with a dark "espresso" set of the same tokens (pinned by `<html data-theme>`, else the system's `prefers-color-scheme`). Settings → You & keys (System / Light / Dark) and the top bar's moon/sun button set it; it is remembered in the browser. A built page reloads itself within ~3 s of a new `npm run build` (`jarvis.js checkBuild`; not while typing). The bottom tab bar has icons + labels and drops the labels below 960 px so all tabs always fit (it never scrolls); the top bar also shows Jarvis's state and the safety level. Settings reloads by itself when a setting changes elsewhere (voice, bar panel, `ctl`).

> **Level cards, pages, instrument look (D118, 2026-11-17):** cards in one row end level; long lists page with `<Pager>` (`paged()` in `jarvis.js`) and filter chips with counts. Safety: level | Today; capabilities as tiles | the audit log, one line per action. Memory: a readout strip; shortcuts | corrections + how learning works. Settings: section tabs (Voice, Hearing, Brain, WhatsApp, You & keys); WhatsApp in `SettingsWhatsApp.vue`, groups as tiles. The orb is a reactor dial (bezel, LED ring, glass lens; colour = state), the talk button a push-button in an LED ring; amber LEDs, monospace readouts, corner brackets, a dot grid and a readout line under each page.

> **Calm motion, clearer controls (D173, 2026-11-24; replaces D119's motion and D118's corner brackets):** nothing springs: sliding pills and thumbs use `--slide` (stops on the button). F163: one shared timing, `--glide` (520 ms, ease-in-out), for the pills, a page change (the new page glides in from its tab's side as the pill lands), `<PageSlide>`'s cross-fade; the rail opens on its own curve (F165: all names widen together on a 380 ms ease-out, their fade-in runs down the rail 25 ms apart); labels are trimmed to their capitals so words and icons share a centre line. No cards rising in, no staggered rows, new rows and notes fade in, no hover lifts, charts appear at once. The tab bar shows the open page's name in its pill even on narrow windows (all names from 1240 px; others show an instant tip on hover). The rail: Stop | Text only, Standby, Hands-free, Hand gestures (lit while on) | Undo; hovering it shows every name. One talk button: the tab bar's. Action kinds, brains and where a message came from show in words (`actionTitle`, `tierName`, `originName` in `jarvis.js`). A fade under the tab bar; the scrollbar's space is always kept.

> **Motion (D119, 2026-11-17; its motion replaced by D173):** paged lists change through `<PageSlide>` (slide + fade in the direction you went, staggered rows, height glides); app pages and Settings sections slide from their tab's side; the pager thumb glides and its count rolls; switches use a soft spring; removals fade and the rest glide into place; "Saved" and notes pop in. Everything respects "reduce motion".

> **Arc reactor (D120, 2026-11-17):** the orb is an SVG arc reactor (original design): housing with bolts, 10 copper coils with light strips, turning rings, a glowing core. Cyan when ready or speaking, mint while listening (coils fill with your voice), blue while thinking (fast spin, scanner), coral/red blink for a question/an error, dark when off; it powers up coil by coil.

> **Gauges on Overview (D121):** the four number cards show a level switch, hourly turn bars, a reply-time sparkline (with a change chip vs yesterday) and a cloud/local ring.

> **Dark = Graphite Reactor (D122):** near-black graphite, silver knobs, cyan accent (`--accent`, chosen options, charts), amber status lights. The light theme is unchanged.

> **Character themes (D123):** `skins.css` gives each desktop character its own light and dark palette (Jarvis Lab White / Graphite Reactor, Owl Library / Night Owl, Panda Snow & Ink / Bamboo Night, Penguin Ice Floe / Polar Night). The page follows `companion.character` live and crossfades; Settings → Colours can pin one. The reactor glows in the character's colour. The character itself can be picked in Settings → You & keys (four tiles; same setting as the bar panel).

> **v1.29 (D242, 2026-12-05):** two pages: **About** in the Settings group (`pages/About.vue`: version, folders, voice
> model, updates with Check now / Update now / Undo, D238) and the **HUD** (`pages/Hud.vue`, `#/hud`, opened from the
> Overview's HUD button): full screen with no top bar, rail or tab bar (App.vue shows it alone), the reactor and
> tiles from the `panel` and `pc_status` commands; Esc returns. No new motion (the reactor's own respects
> reduced motion).

> **The command deck (D253, 2026-12-07) replaces the look described below (D173, D186, D213):** sections down the
> left (Overview, Talk, Work, Memory, Safety, Settings), each section's views as tabs on top (D255 replaced the tabs
> with one sidebar tree); cut-corner panels
> (`components/Panel.vue`) round the ringed core (`components/Core.vue`) on Overview → Command, with leader lines;
> motion in `src/motion.js`; dark only, one palette per character in `skins.css`, the older token names mapped onto
> the deck in `theme.css` for pages not redrawn yet. See decisions.md D253; D254: the readability floor (11px, muted
> 7:1, Saira), Ember for Owl and Ice for Penguin, Settings' four groups as a second sidebar level. **D255:** every page in one
> sidebar tree (Deck: Overview, Talk, Work, Memory · Connected: Browser, WhatsApp, Phone · Setup: Safety, Jarvis, Your
> day, You), a section's pages opening under it; no page tabs in the top bar; each feature's setup beside it (Browser →
> Setup, WhatsApp → Setup); the drawer on phones. The map is `GROUPS` in `App.vue`; Settings pages are `tab`s of
> `pages/Settings.vue`. **D256:** Overview → Command in three equal-height columns whenever the page is at least
> 1000 px wide (a container query), the core between the greeting and WAITING ON YOU, leader lines with dots into the ring
> and into WAITING ON YOU (`drawLeaders()` in `pages/Home.vue`). **D257:** one layout on every screen: the deck is drawn for
> 1420 x 860 and zoomed to fit (`--z`, 0.8-2.2, from 1100 px wide); cards in a row stretch to one height, their headers, notes and
> field boxes line up (the layout rules at the end of `theme.css`). **D258:** no lean toward the cursor; every card gets the
> panels' hover (brackets and edge lights, `motion.js` `cardHover()`); the sidebar's lists open by height over 0.5 s; pages fade and
> rise in over 0.42 s. **D259:** the footer is the last thing in each page (no longer fixed over it); Check for updates at
> the bottom of the sidebar; the palette switch reads Cyan, Bamboo, Ember, Ice. **D260:** times are picked with
> `components/TimeField.vue` (the deck's picker, not the browser's); list rows stay still under the mouse. **D261:** state
> tags (up, warn, down) get a tinted frame and a faint fill, plain tags are muted; a click on a panel does nothing. **D262:**
> anything that removes, deletes, cancels or overwrites asks first through `components/Confirm.vue`.

> **Elements from the phone's look (D213, 2026-12-01; replaced by D253):** the web keeps its D173/D186 frame and takes five things from the phone: round raised rail keys with their names under them, the open tab's reactor glow with a sliding glowing line, the raised talk knob, the light-key segmented switch and pager thumb, and the Your day card (`components/DayCard.vue`, Today | Week) on Overview.

> **Shortcuts (D218, 2026-12-01):** Jarvis → Shortcuts (`src/pages/SettingsKeys.vue`) lists Jarvis's keyboard shortcuts from the `shortcuts` command and changes them with `set keys.<name>`; the daemon checks the keys (`hands/shortcuts.py`: a modifier and one key, not another Jarvis shortcut's, not one Hyprland already binds), writes `~/.jarvis/config/keys.lua` and has Hyprland run it (`eval dofile`), so the key works at once. Recording uses `KeyboardEvent.code` (the physical key); keys Hyprland already binds never reach the page.

> **Answer reader (D214, 2026-12-01):** a second page, `/reader` (`reader.html`, `src/reader.js`, `src/Reader.vue`, `src/answer.js`), opened by `jarvis/ipc/reader.py` as a Chrome app window placed beside the hover bot by a Hyprland window rule (D216; on the right when there is no bot). It moves only with the hover bot (D217: `reader.follow` watches the bot's layer and places the reader beside it again when the bot moves; F283: 60 Hz while the bot is still, 240 Hz while it moves). Over a fullscreen or maximized window, Hyprland keeps an unfocused floating window from redrawing (a scroll showed ~1 s late, in one jump), so the same loop gives the reader focus when the pointer moves onto it (F295, `reader.hover_focus`, what `follow_mouse` does elsewhere). Its corner grip calls `reader_resize`: the daemon follows Hyprland's cursor position at 60 Hz and resizes the window with the top-left kept (Hyprland resizes floating windows around their centre) until the page sends `end`; the size is kept in `~/.jarvis/data/reader.json`. Markdown by markdown-it (raw HTML off) and formulas by KaTeX (trust off); the only page with `v-html` and with `style-src 'unsafe-inline'` in its CSP. It shares `jarvis.js` (login keeps its own path; the new-build reload compares `index-…js` or `reader-…js`).

> **Quickshell reader (D229, 2026-12-03, trial):** with `ui.reader = "quickshell"` (the default during the trial) the reader is not this page but `ui/quickshell/Reader.qml`, a layer surface beside the hover bot (above fullscreen windows, no focus tricks, follows the bot by a binding). `ipc/reader.py` publishes `reader_show` instead of opening Chrome; the card asks `reader_page` for one answer as Qt rich text made by `ipc/reader_qt.py` (markdown-it-py, raw HTML off) with each formula an SVG by MathJax (`ui/web/tools/tex2svg.mjs`, cached in `~/.jarvis/cache/formulas/`), padded so Qt's `align="middle"` puts it on the text's baseline; every line is at least 26 px. Headings arrive as classed paragraphs (Qt ignores sizes on `<h1>`-`<h6>`), formulas at 0.88 of the text's x-height, a table with faint lines and grey column names, and a table whose words don't fit the reader (measured by its longest words at the width of a character of the reader's text, F299) as one block per row: the first cell as a bold title, the other cells beside their column's names (F298; the width sent is the reader's own size less its margins, so a reader not laid out yet never stacks a table that fits). `reader_page` gives the answer as `blocks`: each top-level code block is a rounded, padded box of its own whose lines never wrap (a wide one scrolls sideways) and whose code Pygments colours (F297, D230). Scrolling is its own: every wheel click (120 px) or touchpad move (7x the fingers, at any speed) moves a target the page eases towards each frame; the page stops with the fingers, with no glide after a swipe (F296: the glide felt accelerated). `reader_size` keeps the size in the same `reader.json`. **Follow-ups (D234):** a box at the bottom (`ReaderAsk.qml`) asks about the answer shown, like a chat: the question as a bubble under the answer, the reply streamed below it (`reader_ask`, `reader_chat` events, `reader_live`), the next follow-up under that; finished ones are saved in the answer's own file, and the brain is told the whole thread each time (`services/reader_chat.py`), so the screen is never sent again. **Its mic (D235):** speak into the box (`reader_listen`, Jarvis's one listener; live words from the `partial` events), ending on a tap or a 1.5 s pause; `ui.reader_voice_send` (right-click the mic) sends them by itself. **The reader key toggles it (D236):** `keys.reader` runs `ctl reader toggle`, so pressed while the reader is open it closes it (`reader_show` with `toggle`; the web reader's window is closed by Jarvis). `ui.reader = "web"` brings this page back. [Plan](../planning/quickshell-reader.md).

## 10. Frontend stack
> **Revised 2026-11-16 (D85): Vue 3 + Vite**, built to static files in `ui/web/dist/` and served by the daemon; design and animations supplied by you at v1.8; UI memory budget 300–400 MB. The table below (htmx + Alpine, no build step) is superseded.

### Original plan — light, no build step (D70)
> **As built (v1.4, D83):** server = `aiohttp` inside the daemon (`jarvis/ipc/web.py`), on `127.0.0.1:28653` (setting `ui.port`; a free port if busy, written to `$XDG_RUNTIME_DIR/jarvis/ui-port`). Login token in `~/.jarvis/config/ui-token` (0600), opened by `python run.py ui` as `/#token=…`, swapped for an HttpOnly SameSite=Strict cookie. The v1.4 page is plain JS (no library yet): `ui/web/index.html`, `app.js`, `style.css`. Alpine needs `unsafe-eval` under our CSP, so v1.8 uses Alpine's CSP build.
| Concern | Choice | Why |
|---|---|---|
| Served by | the daemon's own HTTP server (`aiohttp`/`starlette` in the **UI/IPC worker**, not the event loop's hot path, D59) | one process, no extra service |
| Markup/logic | static HTML + **htmx** (server-rendered fragments) + **Alpine.js** for small local state; **no Node, no bundler, no npm at install** | low RAM, nothing to build, easy for you to edit; files live in `ui/web/` |
| Live data | one **WebSocket** `/ws` (same JSON events as `jarvis.sock`, versioned, carries `origin`) + REST `/api/*` for commands | thin client; phone uses the same |
| Styling | plain CSS with custom properties; **theme tokens injected from the Omarchy colour file**, hot-swapped on theme change; no CSS framework required | follows Omarchy live |
| Charts/timeline | inline SVG / tiny canvas helper | no heavy chart library |
| Offline/PWA | `manifest.json` + service worker caching only the static shell | installable, opens instantly |
| Escape hatch | if a page outgrows htmx (e.g. live screen/timeline), swap **that page only** for a small Svelte/Preact island built once and committed as static files | avoids a Node build for the whole app |
Excluded: Electron/Tauri (RAM, §7), SPA frameworks with a runtime build, any CDN at runtime (all assets vendored; works offline).

## 11. Protocol, auth and security (D71, D73)
> **As built for phones (v1.28, D163, D165):** the loopback web UI is unchanged; phones get their **own** HTTPS
> listener (`jarvis/ipc/phone.py`, `phone.port` 8766) bound only to the LAN and Tailscale IPs while `phone.enabled`
> is on (off by default; there is no `ui.remote`). Pairing: the **Devices** page or `python run.py phone pair` shows a
> QR (addresses, port, certificate fingerprint, a one-time code valid **120 s**, one try); the phone pins the
> self-signed certificate's SHA-256; both screens show a 6-digit check and the PC confirms. Each phone has a device
> token (stored hashed) and an approval key (in the Android Keystore behind the fingerprint): a phone's yes to a
> question counts only with that signature (`POST /api/answer`). Phones may send only the commands in `PHONE_OK`
> (v1.32, D179, adds `pc_status` for the status card and `inbox` for the bell);
> origin `remote:<device-id>`. Files, screen and voice frames: [phone-control.md](../planning/phone-control.md).
- **Single source of truth stays the daemon.** The Web UI contains no business logic: it renders state by **revision number** (drops older revisions) and sends the same commands as `jarvis-ctl` (`talk`, `cancel`, `answer yes|no <token>`, `set …`, `ask <text>`). The latched-pre-boot-read bug (Kayra) is avoided by "subscribe, then re-read".
- **Bind:** `127.0.0.1` by default. LAN/phone access is an explicit toggle (`ui.remote = off|lan|tailscale`), off until paired.
- **Auth:** every request needs a **per-device token**. Loopback: token placed in a `0600` file opened by `jarvis ui` (URL fragment, never logged). Remote: **QR pairing** (one-time code, 60 s) → device token stored hashed; per-device **revoke**; idle expiry; optional PIN for floor actions.
- **Transport:** loopback plain HTTP; remote = **HTTPS** (self-signed with pinned fingerprint shown in the QR, or Tailscale/`tailscale serve` certificates). Strict `Origin`/`Host` check on WebSocket (blocks DNS-rebinding and other-tab attacks), CSRF token on state-changing calls, tight CSP (no inline script, no third-party origins), `SameSite=Strict`.
- **Scope of remote devices:** a phone gets chat, status, confirmations and push-to-talk. **Safety floor actions require the confirmation to come from a trusted device** (D63 spirit); secrets and key values are never sent to any client; screenshots to remote clients follow `privacy.screen_to_cloud`.
- **Privacy:** UI shows an "audio leaving this machine" indicator; the audit log is local; no analytics, no external fonts or scripts.
- Remote-control hooks already planned in [remote-control-future](../future/remote-control-future.md) become the **same** API (that doc's "future app" is just this PWA plus push).

## 12. Look and feel — Jarvis HUD style, Omarchy-themed (D72)
- **Default web theme = "Jarvis HUD":** dark glass panels, thin cyan/amber line accents, monospaced numerics, subtle scan-line/grid background, an **arc-reactor orb** (concentric rings that react to loudness and state) as the persistent header element. Accent colour is taken from the active Omarchy theme so it still follows the desktop.
- **Follow Omarchy:** colours read live from `~/.local/state/omarchy/current/theme/colors.toml` (via a tiny daemon endpoint `/theme.css`); no hard-coded colours outside the theme file. A "classic" light/dark switch exists for readability.
- **Mascots stay optional:** Auren/Veyra characters are QML (overlay only). The web header shows the orb; an SVG/Lottie port of a mascot is a ➕ later item, not required.
- **Idle cost:** animations stop when state is idle and when the tab is hidden (`visibilitychange`); `prefers-reduced-motion` honoured; no continuous full-screen blur (CPU-composited in browsers) — blur is cached/static.
- **HUD mode** (D33/D34 extension): full-screen route `/hud` showing orb + tiles from existing services; shares the same `jarvis.sock` events, no extra data collection.

## 12b. Screen agent setting (v1.30)
Safety → Privacy → "Screen agent looks (pointer clicks)" (in Settings → Brain until D186 and D255): **Ask after each start** (the first look after Jarvis
starts asks you) or **Don't ask** (`privacy.screen_agent` = ask / allow, owner's choice, D141). "Picture of your
window for Sonnet: Never" also turns the screen agent off.

## 12c. Restart to update (F54)
When Jarvis's code on disk is newer than the code running (checked every minute), the header shows **Restart to
update**. Jarvis never restarts itself (a turn or a share may be running): `python run.py restart` does it.

## 13. Resources and failure modes
| Item | Plan |
|---|---|
| Daemon cost | HTTP/WebSocket server idle ≈ a few MB; no polling — push events only; coalesce loudness to ≤20 Hz and drop to 2 Hz when no client is subscribed |
| Browser tab | only paid while open; hidden tab pauses animation and drops to state-only events |
| Crash isolation | UI server crash must not stop the voice loop (own task, restart-on-failure); the Quickshell overlay keeps working without it |
| Browser not default / no browser | `jarvis ui --print-url`; overlay and bar panel still give confirmations |
| Port clash | choose a free port at start, write it to the runtime dir; `jarvis doctor` reports it |
| Stale assets after update | assets are hashed/versioned; service worker refreshes on version change |

## 14. Build order and tests
> The M-labels below are UI phases. Where each page lands in the main build is set by [BUILD-ORDER.md](../overview/BUILD-ORDER.md): base server v1.4, core pages v1.8, Safety v1.9, History/Memory v1.13, Screen & browser v1.23, Memory (full) v1.24, Research v1.25, Tasks/Diagnostics v1.26, Devices/Phone v1.28, HUD and Updates v1.29.
- **M0:** daemon HTTP + `/ws` hello-world with token auth; `jarvis ui` opens it; mirror state in a plain page (proves reconnect on daemon restart, revision dropping).
- **M1:** Home/Live, Chat, confirm banner, Settings (voice audition, brain, safety); Quickshell overlay + slim bar panel read `jarvis.sock`.
- **M2:** Timeline, Memory, History, Diagnostics, Tasks; theme endpoint.
- **M3:** Devices/Phone (pairing, HTTPS, PWA, push); Screen & browser; Research.
- **Later:** Automations editor, HUD page, mascot ports, Updates.
- **Tests (`usertests/12_ui` + `tests/`):** WebSocket event-replay tests with a stub daemon; auth/Origin/CSRF negative tests; pairing/revoke flow; "daemon restarts → page reconnects, no stale state"; Playwright smoke test of each page against the stub (screenshots kept as eval artefacts); idle-RAM and idle-CPU of daemon-with-UI recorded (target to be set after M0 measurement — **no figure assumed here**).

## 15. Open items
- Pick port range, Python HTTP framework, and confirm WebSocket server cost inside the existing event loop (measure in M0).
- Confirm Quickshell plugin-in-shell route for the overlay on the installed Omarchy shell version (Auren ran it as a separate instance).
- Decide HTTPS approach for LAN (self-signed + pinned fingerprint vs Tailscale-only).
- Decide whether the Orb is drawn as SVG/CSS or canvas (measure idle CPU).
- HUD tile list (weather source, calendar via D56).
