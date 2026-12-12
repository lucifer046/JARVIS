# companion.md — The desktop companion: a Jarvis character + a bar panel, Auren-style (built: v1.18)

> **Status:** built 2026-11-16 (v1.18, D102), following the plan below; the owner's answers to §10 are in
> §11 and "As built" notes mark where the build differs from the plan. Read [ui.md](ui.md) §8 (what
> Auren has, what Jarvis keeps) first. Update log: [updates/v1/v1.18.md](../../updates/v1/v1.18.md).

## 0. Instructions for whoever builds this (read first)
- **Ask the owner before deciding anything left open** (§10), and **show the character before
  building every pose**: a still picture or the gallery (§7) of 2–3 ideas, then the chosen one. The look
  is the owner's call; questions are cheap, rebuilding a character is not.
- Port, don't rewrite: Auren is the owner's own project, **MIT licensed**
  (`~/Documents/Auren/mascot/`, `~/Documents/Auren/omarchy-plugin/`, ~3,800 lines of QML). Keep its
  proven parts (input mask, drag, fixed-size surface, bubble, fade/sleep, panel layout and keys) and
  change only what Jarvis needs (§4). Keep the MIT notice in the copied files.
- Follow AGENTS.md: comments in QML too, no file over 600 lines (Auren's `Panel.qml` is 1,569: split it
  by page), plain text only in bubbles (`Text.PlainText`: speech is never markup), no network, a
  usertest, an update log. The daemon side stays small: the UI only reads `jarvis.sock` and sends the
  same commands as `ctl` and the web UI.
- Respect reduced motion where Quickshell allows (a setting: "calm animations"), and keep CPU low
  (§8 budget).

## 1. What it is for
The web UI is the full app, but it lives in a browser tab. The companion is what you see **all day
without opening anything**: a small character in the corner that shows what Jarvis is doing (listening,
thinking, working, speaking, waiting for your yes), and one click on the bar for the switches you use
most (hands-free, voice, safety level, brains). Both must work with the web UI and the browser closed.

## 2. Decisions already made by the owner (2026-11-16, D100)
| Topic | Decision |
|---|---|
| When | **Next step, v1.18**, before the WhatsApp assistant (now v1.19); later steps renumbered (v1 ends at v1.29) |
| Character | **A new Jarvis character**, built on Auren's mascot base; **Auren (hover-bot) and Veyra (fox) kept as alternatives**, switchable on the panel |
| Scope | the overlay character + the bar panel (Auren's two surfaces), wired to Jarvis |

## 3. What gets built
**3.1 The overlay character** (replaces `ui/quickshell/shell.qml`'s orb; the orb stays available as a
"plain orb" choice for anyone who wants no character).
- A layer-shell overlay on every workspace, never takes keyboard focus, click-through everywhere
  except the character and the bubble's buttons (Auren's input mask).
- **Moves and remembers:** drag to move, place remembered (`~/.jarvis/data/companion.json`; owner
  preferences in `~/.jarvis/config/config.toml` `[companion]`). **Size** is the setting `companion.size`
  (small | medium | large = 3 | 4 | 6 px per pixel-art unit; medium the default), picked in the web UI's
  Settings or the bar panel and followed live (D167, bug F148: it replaced the scroll-wheel resize).
- **Fades** after 12 s idle, **sleeps** after 4 min (sleep animation optional, ~6 % CPU in Auren).
- **Bubble:** live transcript while listening, what you said while thinking, the caption while
  speaking, the question with Yes / No while waiting. Plain text only.
- **Clicks:** click = talk (again = send; while busy = stop), right-click = poke / stop (decide, §10),
  hover = wake + hint.
- **Theme:** colours follow the Omarchy theme for the bubble; the character keeps its own colours.

**3.2 Every Jarvis state gets a pose** (Auren had fewer states; the new ones are Jarvis's):

| Jarvis state / event | Pose (to design) | Bubble |
|---|---|---|
| starting / voice loading | wakes up | "Waking up…" |
| idle | hovers, blinks, looks around; fades; sleeps | — |
| listening (Super+Z or wake word) | listening pose, rings grow with your voice | live words |
| thinking | thinking pose | what you said |
| working (an action running) | working pose; mouse pose for clicks | the action in words |
| speaking | mouth/light follows the voice level | the caption |
| waiting for yes/no | head tilt, "?" | the question + Yes / No |
| error / brain unavailable | error pose | the reason |
| off (daemon not running) | asleep, dim | "Jarvis isn't running" |
| **hands-free on** (v1.16) | a small "ear"/mic light on the character (the privacy marker) | — |
| **follow-up window** (v1.17) | attentive pose + countdown ring | "Listening for a follow-up… 4 s" |
| **voice not recognised** (v1.17) | puzzled / shrug | "Voice not recognised: I won't change anything" |
| **dictation** (v1.13) | writing pose | "Dictating" |
| **standby** (v1.11) | dozing (not the full sleep) | — |
| **Sonnet thinking hard** (v1.14) | deeper thinking pose | "Thinking it through…" |
| **text only** (v1.7) | mouth closed, captions only | the caption |

**3.3 The bar icon + panel** (Auren's `Panel.qml`, split by page):
- The full web UI opens from the footer's globe button (the owner's request, 2026-11-16; on Home until D202).
- **Icon:** a tiny version of the character: bar colour when idle, character colour + bobbing when
  active, dim when off, a dot when a question waits. Click = panel, right-click = talk / open web UI
  (decide, §10). `omarchy-shell jarvis.assistant toggle` from a key.
- **Panel** (Omarchy settings-panel layout and keys: arrows/hjkl, Enter, Esc, Tab), pages:

| Page | What |
|---|---|
| **Home** | live character (click or `t` to talk) with a live line (your words as you speak, what Jarvis is doing) and the follow-up countdown; Yes / No + the question; **Today** (D202, `TodayCard.qml`): work against the limit, study against the goal with a tick where you should be by now ("behind 25m"), focus (Start / Stop), what was held ("Say them"), the next deadline, the coding agents (a dot: working, waiting for you); switches: hands-free, gestures, text only, standby, fresh, stop; last exchange |
| **Speaking up** | (D202, `PageSpeaking.qml`) speak up on / off, the 22 proactive kinds in the phone's groups, the study goal |
| **Character** | Jarvis / Panda / Owl / Penguin as live previews (D111; was Jarvis / Auren / Veyra / plain orb); bubble on/off; sleep animation; idle fade; size; reset place; "voice follows character" |
| **Voice** | the 10 voices (click = sample), speed; push-to-talk / hands-free; voice enrolled or not (+ how to enrol); follow-up seconds; the speech engine (D202 joined the old Listening page here) |
| **Brain** | who can answer now (Claude, Sonnet, Groq, local, classifier); model, effort, manner; picture of your window ask/always/never; safety level ask/task/free |

D202's design (2026-11-29, the owner: "go ahead with designing a new UI"): the status is shown **once**, as a chip
in the header (a lit, breathing dot while Jarvis listens, works, speaks or waits; `StatusChip.qml`); no Close button
(Esc, or clicking outside); the old **Open** page's buttons and on / off, restart and the log are the footer's **icon
buttons**, wide rectangles four to a row with the icon and its name (Turn on/off, Restart, Web UI, Log, History,
Memory, Settings; 2026-12-01, the owner had to hover small icon squares to tell them apart; `Choice.qml`'s
`columns`), and since D244 *Check for update*, which reads *Install update*, lit, once an update is ready (opening
the panel looks too, without GitHub); the footer is `PanelFooter.qml`. A sixth page, **Phone** (`PagePhone.qml`, 2026-12-01, the owner's request), does what the web UI's
Devices tab does: phone access on / off, Pair a phone (the QR drawn on a white card from the daemon's rows, the
6-digit check with Confirm / Refuse from the `phone_pairing` event, now in `JarvisLink.qml`), and the paired phones
with Remove; the same PC-only commands (`devices`, `phone_pair`, `device_confirm`, `device_revoke`,
`phone_access`). The panel runs inside the
Omarchy bar, which keeps the plugin files it loaded: after changing them run `omarchy-restart-shell`; the plugin
reload, `omarchy-shell shell rescanPlugins`, reuses the cached files and is not enough; an update from GitHub that changes these files restarts the bar by itself, D244), over a **key line** like a terminal program's: `hjkl move · ⏎ select · t talk · f focus · y/n answer ·
s stop · m held · 1-7 pages · esc`. Secondary text is the main colour at 72 % (readable on dark themes); the accent
marks state only (dots, the pace tick, borders), and important words are bold. Animations stop with Omarchy's
`Style.reduceMotion`. The **bar icon** (`BarIcon.qml`) adds a small number when something waits for you (held
things, an agent waiting) and a thin line under the character while a focus session runs; its tooltip has a
second line (work, study, focus, held). The Today block comes from the daemon's `panel` command
(`ipc/panel_commands.py`, every 10 s while the panel is open, 30 s while closed); `held` says what was held.

**3.4 A friendly address for the web UI** (instead of `http://127.0.0.1:28653`):
- **`http://jarvis.localhost:28653`.** Any name ending in `.localhost` always means "this computer" (RFC 6761):
  Chrome maps it to the laptop itself without asking DNS, and this laptop's resolver already answers
  `jarvis.localhost` with `::1`. No hosts file and no root needed. It is as safe as `127.0.0.1`: nobody
  can register a `.localhost` name, so the server's DNS-rebinding check simply adds this one name.
  Changes: allow `jarvis.localhost:<port>` in the Host/Origin check, listen on `::1` as well as
  `127.0.0.1`, and make `ui_url()` use it (the login cookie is per address, so you log in once there).
- **Without the `:28653`**: possible only by serving on port 80, which needs root or a system-wide
  proxy. Not worth it; the app window below hides the address anyway.
- **"Open in Chrome" as its own window:** `google-chrome --app=<address>` opens the web UI as an app
  window (no tabs, no address bar, its own icon in the window list), like Omarchy's web apps. A
  **"Jarvis" entry in the app launcher** (a desktop file installed by `setup.py --desktop`) opens the same.
  Which Chrome profile: Jarvis's own small Chrome (`--user-data-dir` under `~/.jarvis/cache`, D250; it was
  `ui.chrome_profile` = Default, removed because Open Browser Use could put Jarvis's tabs in that window, F326).

Every switch sends the same command the web UI sends (`set`, `handsfree`, `level`, `answer` …): no new
daemon logic, and the safety level still changes only by your hand.

## 4. What changes from Auren
| Auren | Jarvis |
|---|---|
| reads `$XDG_RUNTIME_DIR/auren/state.json` + a `level` file | reads **`jarvis.sock`** events through the existing `JarvisLink.qml` (state, partial, caption, level, confirm, setting, follow_up, speaker …) |
| `auren-ctl …`, `systemctl --user … auren` | the `jarvis.sock` commands (`talk`, `cancel`, `answer`, `set`, `handsfree`, `level`, `open_ui` …) |
| its own `qs` process (~104 MB) | decide (§10): Jarvis's own `qs` process (as today), or **inside the Omarchy shell** as a plugin (saves ~78 MB, ui.md §8.3) |
| Vocabulary / Updates pages | not needed in the panel (names live in Settings; updates come with v1.29) |
| voices F2/M3/F1/M1 | Jarvis's 10 voices |

## 5. The new Jarvis character (to design with the owner)
Ideas to show first (owner picks or mixes; none is decided):
1. **Arc-reactor bot**: a small round bot whose chest is a glowing ring (the HUD's arc reactor, D72): the
   ring is Jarvis's state light; it spins while thinking, pulses with the voice.
2. **Floating visor**: a sleek floating helmet/visor with a light bar for eyes; the light bar is the
   equaliser when speaking.
3. **Living orb, upgraded**: today's orb grown into a character: layered glass rings, small "hands" of
   light for working and pointing, eyes that appear when it listens.
Built the Auren way: vector shapes in QML on the shared `MascotBase` (no image files), so it scales,
recolours and animates cheaply. Its own colours and a default voice ("voice follows character").

## 6. Daemon-side changes (small)
- Publish what the poses need that isn't an event yet (e.g. "working on: <action in words>",
  "brain: sonnet") if missing, and include `dictating`, `hands_free`, `standby` in the overlay snapshot
  (some already are).
- `ui.overlay` becomes `[companion] character = jarvis | auren | veyra | orb` (+ bubble, fade, sleep
  animation, size), set from the panel through `set`.
- `setup.py --desktop` installs the new panel plugin (and removes the old simple widget).

## 7. Tests
- **No test opens windows.** QML is checked by loading it headless where possible, and by a
  **gallery** (`usertests/companion.py --gallery`): every character in every pose side by side, fed
  fake events (Auren's `gallery.qml` idea), for the owner to look at.
- `usertests/companion.py --cycle`: walks the real overlay through every state from a fake socket.
- Python side: the new settings, the snapshot fields, `setup.py` install/undo of the plugin (pure
  functions, like `add_keys`).
- **Measure** memory and CPU: idle, faded, asleep, speaking (budget §8).

## 8. Budget
Overlay ≤ ~110 MB as its own process (or ~25 MB inside the shell), CPU ≤ 1 % awake-idle, ≤ 0.6 %
faded; sleep animation optional (Auren: ~6 %). Nothing animates while the character is hidden.

## 9. Done when (v1.18)
- The owner has chosen the Jarvis character from shown ideas, and it has every pose in §3.2.
- Auren, Veyra and the plain orb can be picked on the panel and switch live.
- Drag, size (D167), remembered place, fade and sleep work; Yes / No works from the bubble and the panel.
- The bar panel's pages work with the keyboard and the mouse, and every switch takes effect live.
- Works with the web UI and browser closed; the budget in §8 is met and measured.

## 10. Open questions (ask the owner when building)
1. The Jarvis character's look: which idea from §5 (or another), its colours, its default voice.
2. Run inside the Omarchy shell (saves ~78 MB; restarts with the shell) or as Jarvis's own process?
3. Right-click on the character: poke (Auren) or stop? And on the bar icon: talk or open the web UI?
4. Default size and corner; should it hide during screen sharing (D64 says Jarvis is marked
   no-screen-share; hide entirely or just stay out of the share)?
5. Sleep animation on by default (~6 % CPU) or off?
6. Keep the plain orb as an option, or remove it?
7. Anything from Auren's panel to add (e.g. a "fresh conversation" button for Claude)?
8. ~~App window or tab~~ **decided 2026-11-16: a Chrome app window at `http://jarvis.localhost:28653`,
   plus a "Jarvis" app-launcher entry** (owner: "go with your suggestion"). Still open: which Chrome
   profile (Default, or Profile 1 where WhatsApp is), and whether to add a key (e.g. Super+Shift+J).

## 11. The owner's answers and how it was built (2026-11-16, D102)
| Question (§10) | Answer |
|---|---|
| 1. Character | **Arc-reactor bot** (idea 1 of 3 shown as a gallery): navy body, brass trim, dark faceplate with cyan LED eyes, the chest ring as the state light. Default voice **M1** ("voice follows character" on) |
| 2. Process | **Jarvis's own `qs` process** (as before); the daemon starts it when `companion.enabled` |
| 3. Right-click | character: **stop**; bar icon: **open the web UI** |
| 4. Place / shares | **bottom-right**, drag to any corner (place remembered; size is `companion.size`, D167); **kept out of shares** by Hyprland's `no_screen_share` layer rule (black box in a share, visible on your screen) |
| 5. Sleep animation | **off** by default |
| 6. Plain orb | **kept** as the fourth choice |
| 7. Panel extras | **Fresh conversation** button, **today's numbers** on the Brain page, **voice follows character** on |
| 8. Web UI | Chrome **Default** profile (Profile 1 stays for WhatsApp), key **Super+Shift+J**, plus "Jarvis" in the app launcher |

**As built:**
- **Three surfaces, not one** (differs from Auren's full-screen surface): `jarvis-overlay` is the drawing,
  small and moved with the character (Hyprland's no-screen-share rule blacks out a whole surface, and
  `hands/screen.py` skips words inside this box); `jarvis-input` is full-screen and transparent, and only
  the character's box takes clicks (dragging needs a surface that doesn't move under the pointer);
  `jarvis-bubble` is the bubble. All click-through except the character and Yes/No.
  A fourth, `jarvis-reader` (D229, trial), is the Quickshell answer reader (`Reader.qml`), beside the character
  and moving with it, shown on the `reader_show` event when `ui.reader` is `quickshell`
  ([plan](../planning/quickshell-reader.md)).
- Files (`ui/quickshell/`): `shell.qml` (overlay), `JarvisLink.qml` (now also gets replies: `request()`),
  `mascots/jarvis/Jarvis.qml` (the character, every §3.2 pose), `mascots/orb/Orb.qml`, Auren's
  `mascots/common|auren|veyra` and `MascotDragArea.qml` (MIT notice + `LICENSE-AUREN`), `Panel.qml` +
  `Page*.qml` (the panel split by page), `Choice.qml`, `SliderRow.qml`, `MiniMascot.qml`, `gallery.qml`.
  `BarWidget.qml` was removed (the panel replaces it).
- `MascotBase` gained Jarvis's extra inputs (handsFree, follow, stranger, dictating, standby, deep,
  textOnly, calm); Auren and Veyra ignore them (the shell maps dictating → working, standby → drowsy).
  Quiet idle breathing steps at 8 fps (was 10) to keep CPU down.
- Daemon: `[companion]` settings (replace `ui.overlay`), the snapshot carries them and `answering`;
  new events `doing` (an action starts, in words) and `brain` (which model answers); new commands
  `fresh`, `today`, `switch` (text only / standby, same as the control words); `open_ui page=…`;
  `ram` (memory of the daemon and everything it started, incl. the overlay, in MB: shown next to the
  panel's title, asked every 3 s while the panel is open; PSS, so shared pages are not counted twice).
  Web UI on `jarvis.localhost` (+ `::1`), opened by `web.open_command()` (Chrome `--app`, else xdg-open).
- **Show in screen shares** (owner's request after the install): `companion.show_in_shares` (default on since F355,
  D270: hidden, Hyprland can only paint it black, and people on a call saw a black dot). The
  bindings.lua rule is the global `JARVIS_NO_SHARE`; Jarvis turns it on/off live over Hyprland's socket
  (`eval … set_enabled`), and the line reads config.toml so a Hyprland reload keeps the choice (it hides only when
  the file says `show_in_shares = false`).
- **On/off in the panel** (added after the install, owner's request): Home's On switch and the footer's Turn on/off and
  Restart run `systemctl --user start|stop|restart jarvis`; a Jarvis started by hand is stopped with `shutdown`.
- Measured (usertests/companion.py --measure): CPU awake idle 1.2 % with Jarvis (orb 0.7–0.9 %), faded
  0.4–0.5 %, asleep 0.3–0.4 %, speaking ~10 %. Private memory 100–155 MB, varying from run to run
  (graphics-driver buffers); Auren's own overlay measured 138 MB the same way the same day.

## 12. Four characters, acting and the head-crash (owner's request 2026-11-17, D111)
- **The characters:** Jarvis (unchanged drawing), **Panda**, **Owl** and **Penguin**, one folder each in `ui/quickshell/mascots/`,
  all on `MascotBase` with every §3.2 pose. Auren, Veyra and the plain orb moved to `archive/mascots/`; a saved `auren`, `veyra`
  or `orb` shows Jarvis. Voices with "voice follows character": Jarvis M1, Panda F1, Owl M3, Penguin F3.
- **Panda, Owl and Penguin as baby animals (D268, 2026-12-07):** redrawn as vector paths in stage units (`Art` in `Panda.qml`, QtQuick.Shapes,
  scaled to pixels): a big fluffy head, drooping teardrop patches with shiny dark eyes, a muzzle with a button nose, an "ω"
  smile at rest and an open smile when happy, a black shoulder band, feet and paws with pink pads. No image files: Quickshell
  serves only the QML it finds, and each part has to move. The bar's 16 px `MiniMascot` keeps its pixel characters.
  The **Owl** and **Penguin** followed the same day the same way: shared `common/Art.qml` and `common/Limb.qml` (tapered
  flippers and wings); the Owl keeps its glasses and tufts (the left tuft is the hands-free marker), the Penguin its scarf
  (the cyan dot on it is the marker).
- **Angry on your behalf (D269):** `MascotBase.anger(why)` (about 3 s): brows down, a glare, gritted teeth, a red anger mark
  and steam, hands on hips; Jarvis's LED eyes go red and slant. Sent as the bus event `angry` when the gate blocks something
  Jarvis never does (`Outcome.blocked`: no head-crash then) or a security alert is said. Never at the owner.
- **Acting** (`MascotBase`, read by every drawing): `face` (focus, determined, hmm, aha while working; hmm/aha while thinking; worried,
  puzzled, curious, happy, sleepy, ouch otherwise), `mouthShape`, the brow pose, `typing()` (typing speed follows the face),
  `wHmm` (paw to the chin), `wAha`, `wDetermined`, `effort` (sweat). Calm mode keeps one face.
- **Effects** (`common/Reactions.qml`): sweat drop, steam puffs, light bulb, crash stars and sign, the yes/no "?". Hidden effects never
  read the clock, so they cost nothing while idle.
- **The head-crash:** the daemon publishes `mishap` (`Conversation.mishap(kind)`): **unheard** (nothing understood), **refused** (a denied
  action), **failed** (a failed action or brain turn). Your own "no" is not a mishap. The shell adds **stuck** after 45 s of thinking or
  working. `crash(kind)` slams the head onto the keyboard (X eyes, red keys, stars, a sign ? × ! …) for about 2 s.
- **Where a character is listed** (change all when adding one): `shell.qml` (import, `kind` list, `Component`, `Loader`), `Panel.qml`
  (`characters`), `MiniMascot.qml` (bar icon), `gallery.qml`, `core/config.py` (comment), `usertests/companion.py` (`--character`),
  `tests/test_companion.py`.
- **Measured** (`usertests/companion.py --measure`, 2026-11-17): awake idle Jarvis 1.2 %, Panda 1.4 %, Owl 1.3 %, Penguin 1.2 %; faded
  0.5–0.7 %; asleep 0.4–0.5 %; speaking 8–9 %; 140–160 MB. Same as v1.18; the 1 % awake-idle aim is still missed (a known v1.18 issue).

## 13. On a Mac (D306, 2026-12-12)
Quickshell needs Wayland, so on a Mac the hover bot runs in `macos/companion/`: `companion.py` (PySide6, installed
only on a Mac) runs `Companion.qml`, which loads the character files in `ui/quickshell/mascots/` unchanged.
- **Started by** the daemon (`main.py mac_companion`) when `companion.enabled` is on; errors go to
  `~/Library/Logs/Jarvis/hover-bot.log`. It reads jarvis.sock like the Quickshell one (origin `overlay`).
- **Two windows:** the character (it takes the clicks and the drag) and the bubble (clicks go through except on Yes
  and No). Both float on every desktop and over full-screen apps, never take the keyboard, and are kept out of
  screen shares unless `companion.show_in_shares` (the NSWindow's sharing type).
- **Jarvis's own:** its process id is in `hands/macos.OWN_PIDS`, so its windows are named `jarvis.companion` and are
  never listed, closed or read as yours.
- **The same as Linux:** the moods, the bubble's texts (with the Mac's shortcut names), click to talk or stop,
  right-click to stop, fade and sleep, `companion.size` and `companion.character` live, the place in
  `companion.json`. `Companion.qml` copies those parts of `shell.qml` and `JarvisLink.qml`: keep them in step.
- **Not yet on a Mac:** the Quickshell answer reader beside it (the web reader is used) and the bar panel's
  show/hide/reset. Check: `python usertests/macos.py --live`, step "hover bot".
