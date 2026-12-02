# automation-catalog.md — Every Kayra OS automation, and where it lives in Jarvis

Source of truth: Kayra `docs/platforms/LINUX_AUTOMATION.md` (families A–K, clicking, undo, device questions, safety), `docs/reference/AUTOMATION.md`, and `src/kayra/automation/*` (read for this doc; not run). **Rule: nothing Kayra can do on Linux is dropped** except items you deferred (meeting notes, form profile) or that are Windows-only. Each row says how it is ported.

How to read "Tier": **T0** rule/exact match (<1 ms), **T1** local classifier token, **TOOL** MCP tool for the cloud agent. Every row is ONE typed action behind the same safety gate (hands.md, safety.md). "Phase" = milestone in BLUEPRINT §10.

## 1. Module → Jarvis disposition
| Kayra module (lines) | Becomes in Jarvis | Notes |
|---|---|---|
| `common.py` (4,356) | **split**: `actions/` (schema, normalizer, planner, executor, verify, undo), `hands/files.py`, `hands/timers.py`, `hands/terminal.py`, `actions/power_gate.py` | the monolith is the main maintainability problem; split by responsibility, keep behaviours and tests |
| `policy.py` (1,118) | `actions/policy.py`, `actions/confirmations.py` | ported near-verbatim (ALLOW/CONFIRM/DENY, shell classifier, confirmation reader, audit log) + Auren levels + tokens |
| `targets.py` (1,242) | `actions/resolver.py` | typed targets, exact identity, `pick_single`, ambiguity, Jarvis-PID exclusion |
| `linux.py` (2,601) | `hands/{apps,windows,media,connectivity,input,screen}.py` | Hyprland Lua dispatch wrapper kept |
| `linux_apps.py` (463) | `hands/apps.py` | XDG desktop entries + Flatpak exports + alias table, **exact identities only** |
| `linux_system.py` (1,152) | `hands/system/{audio,bluetooth,wifi,updates,display,input,theme,processes,docker,git,notifications,layouts,files}.py` | |
| `workflows.py` (744) | `services/scenes.py` (+ planner, triggers, watcher, briefing, recall, call detection) | |
| `screen_ai.py`, `ai.py` | `hands/screen.py`, `local/ai.py` | screen explain, OCR read/copy, recording, vision-located click |
| `diagnostics.py` (699) | `services/diagnostics.py` | |
| `interpreter.py` (349) | `local/interpreter.py` | understanding layer (model proposes, never authorises) |
| `chrome_profiles.py` (377) | `browser/profiles.py` | |
| `sites.py` (423), `semantic_match.py`, `learning.py` | `browser/sites.py`, `local/semantic_match.py`, `services/learning.py` | |
| `web_macros.py` (5,139) | `browser/skills/*` | **selective**, each skill gets postcondition + escalation (browser.md); see screen-share.md for Meet |
| `inbox.py` (156) | `services/inbox.py` | one inbox (phase 6) |
| `local_models.py`, `backup.py` | `services/local_models.py`, `services/backup.py` | |
| `status_file.py` + `omarchy-kayra-widget` | UI bar plugin state feed | ui.md |
| `share_picker.py` + `kayra-share-picker` | `browser/share/` | **screen-share.md** |
| `page_agent.py` (494) | `browser/page_agent_local.py` | local-model L2 fallback |
| `form_profile.py`, `meeting_notes.py` | **deferred** (D15) | revisit after M5 |
| `windows.py` (1,955) | not ported | Win32, Windows later |

## 2. Capability catalog (Linux)
### A. Apps, windows, workspaces (hands/apps, hands/windows)  — Phase M2
| Capability | Examples | Tier |
|---|---|---|
| open/focus app (focus existing, else launch, wait for window) | "open Chrome/files/terminal/calculator/btop" | T0/T1 |
| close app/window by exact address, verified; ambiguity asks | "close Spotify", "close this window", "close all Chrome windows" | T1 |
| close a site's tab (not window) | "close YouTube" | T1 |
| switch/focus window (MRU on tie) | "switch to VS Code" | T0/T1 |
| Omarchy settings/menus | "open control panel / settings", "open wifi/bluetooth/sound/power/display settings", "system menu", "keyboard shortcuts", "theme settings" | T0 |
| window state | maximize, fullscreen, snap left/right (swap), minimize, show desktop, float, pin, center, resize bigger/smaller (undoable) | T0 |
| workspaces | go to N, move window to N, "an empty workspace" = lowest-numbered empty, move all browsers to N, group windows, move to other screen | T0/T1 |
| layouts | "Chrome on the left and VS Code on the right"; save/restore layout; restore last session (auto-saved at shutdown) | T1 |
| "what's open?", "where is Chrome?" | grouped by workspace | T0 |
| "close everything except VS Code" 🔒 | never Jarvis | T1 |
| **B2 prevention** | workspace-N pattern evaluated **before** profile/scene parsing (`work space 5`, `park space 5`) | T0 |
### B. Input, clicking, typing (hands/input, hands/screen) — M2 (needs uinput)
type text (`wtype` via stdin), keyboard shortcuts, undo/new tab/refresh, click/double/right-click/scroll (uinput), "click at X Y", "move mouse to center/top right/Save", **click by visible text** (grim + tesseract, whole phrase, conf ≥ 50, ignore Jarvis's own window, one match or ask, risky words CONFIRM), ordinals ("the second Save"), vision-located click (experimental). Stuck-modifier rule: one `send_keys()`.
### C. Media, audio, display (hands/media, system/audio, system/display) — M2
play/pause/next/previous/what's playing (`playerctl`/MPRIS, Jarvis's own audio excluded by PID); volume set/step/mute (cap 100 %); brightness (never <5 % by voice); audio output switch (undoable), mic mute/volume, **per-app volume** ("lower Chrome", "mute Discord"), sleep timer (pause music when fires); screen resolution/refresh/scale/rotate (undoable), night light, do-not-disturb, screenshots (`grim`/`slurp`, copied to clipboard, last 30 kept), **screen recording** (Omarchy recorder), play lo-fi/"google search …" via xdg-open.
### D. Connectivity & devices (hands/connectivity) — M2
Wi-Fi on/off 🔒 / connect / forget 🔒 / which network / share password (QR); Bluetooth on/off, connect/disconnect by name, earbuds battery, connected devices; touchpad toggle, keyboard layout, keyboard backlight.
### E. Power & session — M2
lock, screen off (DPMS only if input wakes it, else lock), shutdown/restart 🔒 (power-target boundary: Jarvis-vs-computer), hibernate 🔒, **cancellable timers** ("shut down in 30 minutes", "cancel timer"), performance/balanced/power-saver profile (undoable).
### F. Timers, reminders, notifications — M2
timers, "remind me at 9 pm to call mom", "wake me at 7" (spoken when due + notification + chime); read/clear notifications (last 50 **in RAM only**, never disk); notify; "what did I miss?".
### G. Device & system questions (read-only, ~1 ms, deterministic) — M2
battery (percent, charging/discharging/idle/full, watts, time, health, cycles; sysfs), CPU/GPU temperature, RAM/disk/CPU/uptime/IP, Wi-Fi, Bluetooth, displays, device info, "what's using my CPU/memory?", "close the app using the most memory" 🔒 (through the window).
### H. Files (hands/files, system/files) — M2/M6
create/find (name/type/date, bounded)/open/delete 🔒/move/rename; "what did I work on today?" (recently-used); "organize my downloads" 🔒 (never unfinished, never deletes); duplicates (hash, nothing deleted); "what's taking up space?"; summarize PDF/DOCX/text; convert (LibreOffice/ffmpeg/ImageMagick); "back up my documents" 🔒 (rsync).
### I. System administration — M6
check/update 🔒 (`omarchy-update` in terminal; refused on battery <40 %), install/uninstall 🔒 (`yay` in terminal; core packages never removable), processes, **Docker** status/restart 🔒, **git** status/branch/commit 🔒 (repo of focused terminal), run tests/dev server (detected command), explain error in terminal.
### J. Diagnostics (services/diagnostics) — M6
"diagnose my computer" (CPU, memory, throttling, disks, battery wear, failed services, crashes, kernel errors, network, uptime, updates → 2–4 spoken sentences + `Reports/diagnosis_*.md`); "why is it slow/fan loud/battery draining/internet slow", "is my computer secure", "what crashed"; "fix it" 🔒 (runaway app, power profile, restart failed *user* service, clear thumbnail cache, empty Trash, trim pkg cache in terminal); background health watch (disk full, CPU ≥97 °C 3 min, network lost, user service failing; once per 2 h; `JARVIS_HEALTH_WATCH=0`).
### K. Scenes, plans, automations — M6
built-in scenes (work/study/focus/gaming/movie/presentation/night/battery-saver), user scenes ("save this layout as study", list/delete), AI **planner** (fixed catalog, each step validated, spoken, policy-gated; a step needing yes parks the rest), **triggers** (battery %, charged, plug-in, back online, daily time, in N minutes, "when download finishes shut down" 🔒 with 1-minute grace), list/cancel automations, "what did you just do? / why didn't you do that?" from the audit log, morning briefing ("good morning / brief me": time, weather, calendar, unread mail, battery, crashes, disks, automations), recall.
### L. Screen understanding (hands/screen) — M2 (local) / M3 (cloud)
"what's on my screen", "explain this error" (screenshot → local vision, thinking off; else OCR → text model), "read this to me", "copy the text on screen", "click the blue button" (vision).
### M. Undo — M2
last 10 actions / 5 min of **reversible** actions (volume incl. mute, brightness, Wi-Fi, Bluetooth, DND, night light, power profile, workspace switch, window move, minimize, maximize, fullscreen, float, pin, resize, display, theme, audio device). Irreversible actions record nothing and Jarvis says so. Bare "undo" stays Ctrl+Z.
### N. Presence & assistant control — M1/M6
speak unprompted only when idle, not in a call (D219: a real call: a call app on the mic, or the browser on the mic with a call tab or window open; never a dictation app such as Claude; Jarvis's own excluded), not in standby; urgent reminders immediate; wake word option; bar pill states; "speak faster/slower/normal", set speed (saved); voice gender; "proactive on/off"; "which model is loaded / can it see images", "load X" (unload other first), "unload the local model", "how fast is my local model" (`lms`); "check my API keys" (costs money → manual by default); "back up my Jarvis data" / "restore my last backup" 🔒 (never keys; 10 kept; 0600).
### O. Browser-side OS-adjacent — M5 (see browser.md, screen-share.md)
Chrome profiles ("open my Work Chrome", "open Gmail in my Study Chrome", list profiles, guest), tabs/groups/windows, Gmail/Calendar/Drive/Docs/Sheets, WhatsApp, Meet/Zoom/Teams/Discord controls, **screen share**, YouTube, shopping search, one inbox, notifications relay.
### P. Safety shared by all (safety.md)
power-target gate, shell policy (full DENY/CONFIRM tables in hands.md/safety.md), "Jarvis is never a target" (UI window class and own PIDs excluded from every resolution), no shell/no name-kill, honest failure ("I can't … here. Install X.").

## 3. Gaps Kayra already admitted (carry over as backlog, not as done)
weekly activity summary · "like this song"/"what was the last song" · follow-ups acting on a remembered window address (not just the focused one) · Sheets add-row/sort/chart · Gmail mark-all-read/attachments · Calendar "move my 3 pm to 4" · Meet layout/recording/noise cancel · Drive share · bar widget "not yet seen running" · vision-located clicks experimental.

## 4. Porting rule for each row
1. Port the **handler + its tests** (Kayra's fake compositor + recording runner make this cheap). 2. Expose as one typed action and one MCP tool (same function). 3. Keep verification and undo behaviour. 4. If it depends on a browser page, it follows browser.md's postcondition/escalation rule. 5. Mark live-verified status in `kayra-fixes-ledger.md` only after a live run on your machine.

## 4b. Approved changes to how the catalog is exposed (2026-11-12)
- **One typed action per row stays; one MCP tool per row does not (D52).** The cloud agent sees about 15–25 grouped tools with an `op` argument, plus `find_action`/`run_action` for rare rows. Rule 2 above now reads "one typed action, reachable through a grouped tool".
- **Learned fast path (D49):** rows marked T1 are promoted to T0 per sentence once the same wording has produced the same verified ALLOW-class action 3 times.
- **Follow-ups (D65, M2):** "close it / move it / same for the other one" use the last resolved target — this closes the §3 gap "follow-ups acting on a remembered window address".
- **Backends on this machine (D42):** Do-Not-Disturb = `omarchy-toggle-notification-silencing` (no `mako`); media = MPRIS over D-Bus, `playerctl` installed as fallback.
- **New rows (D67):** dictation mode (family B, M2) · mic health check (family G, M1) · local notes search over your documents (family H, M6) · phone push when a task finishes (family F, M6).
- **Probes (D65):** the `usertests/08_hands` probes for these rows are generated from the action registry (dev-testing.md §7b).

---

## 5. Comparison — coverage vs Auren and vs typical assistants (added 2026-11-12)
Tags: **[doc]** your doc 23 (Auren vs Kayra), `LINUX_AUTOMATION.md` · **[web]** secondary · **[judgment]** mine.
| Area | Auren | Kayra | Typical open-source assistants | Jarvis |
|---|---|---|---|---|
| Apps/windows/workspaces | ✅ | ✅ (exact identity, undo) | basic launch | Kayra's, verified |
| Media/audio/display/Wi-Fi/BT | ✅ | ✅ (per-app volume, devices) | partial | Kayra's |
| Clicking by text / vision | ✅ grid + uinput | ~ OCR + local vision | rare | OCR + annotated boxes + vision |
| Shell commands | ✅ risk-classified | ✅ refusal list | rare/unsafe | merged analyser + deny list |
| Files, backups, organize | ~ | ✅ | rare | Kayra's |
| Diagnostics + fixes | ~ (itself only) | ✅ | rare | Kayra's |
| Scenes/triggers/briefing | — | ✅ | HA automations (home-centric) [web] | Kayra's |
| Undo | — | ✅ | — | Kayra's |
| Browser/web apps | ✅ generic | ✅ macros | rare | layered |
| Open-ended multi-step | ✅ agent | ~ planner/interpreter | LLM optional | agent tier |
Why this breadth is Jarvis's differentiator: most open-source assistants stop at home/IoT control or launch-an-app; Home Assistant Assist is explicitly a voice layer inside a home platform, not a computer controller **[web]**. The cost of breadth is maintenance — hence one typed Action schema, per-row tests, and the phased plan. Source: [Home Assistant Assist review](https://www.promptquorum.com/power-local-llm/home-assistant-assist-review).
