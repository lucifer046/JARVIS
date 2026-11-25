# Screen peek: "what's happening on workspace 2?" and "send me a screenshot of it" (plan, 2026-11-25)

The owner (2026-11-25), asking from the phone: "check out what's happening on my first workspace or on my second
workspace, it will tell … and if I ask give me the screenshot of this screen or of that thing, it will take the
screenshot of that specific thing and throw it on my phone."
**Status: built 2026-11-25 in v1.32 ("Screen"), log [v1.32.md](../../updates/v1/v1.32.md).** The owner's answers are in
(D177), including the §11 questions. **As built, three things differ from the plan below:** (1) the picture goes to
the phone as a `picture` message on that phone's own link (`PhoneServer.send_picture`), not as a bus event, so the
web UI and the socket never receive it; (2) Claude reaches it through the existing `screen` tool as `op peek`
(workspace, app, send), not a new tool; (3) without a model brain the answer uses the window titles only (no OCR
lines). The phone also opens the picture full screen as soon as it arrives.

## 1. What the owner asked for (D177)

| # | The owner's words | What it means for the build |
|---|---|---|
| 1 | "a screenshot won't ask the fingerprint option" | Asking for a screenshot (spoken or typed) never asks for the fingerprint or a yes, at any safety level. |
| 2 | "if I mention specifically that I need the screenshot, then only it has to show" | A picture goes to the phone **only** when the words ask for one ("screenshot", "picture", "show me", "send me"). |
| 3 | "if I ask what's happening on that, it can tell me, but it won't have to show the screenshot" | "What's happening on workspace 2" is answered in words only. Jarvis looks at a picture to answer, but never sends it. |
| 4 | "switch to workspace 1, take the screenshot, switch back to workspace 2 … enough faster" | A workspace that isn't on screen is captured by switching to it, taking the picture, and switching straight back. |

## 2. Why the switch is needed

Hyprland only draws the workspace that is on the monitor. Workspace 2, while workspace 1 is shown, isn't drawn
anywhere, so `grim` has nothing to capture. A window on a hidden workspace can't be captured where it is either:
`grim` only reads what is on a monitor. So a "peek" is:

1. remember where you are (the workspace on screen, and the focused window);
2. switch to the asked workspace;
3. wait one frame for it to be drawn;
4. take the picture;
5. switch back and focus the same window again.

**Speed:** the owner's Hyprland has a workspace slide animation (`looknfeel.lua`: `workspaces`, speed 5, about
0.5 s). Waiting for the slide would make a peek about 1.2 s and show two slides. The peek turns that animation off
for its own two switches and puts the setting back afterwards (`hyprctl keyword`, the same way `hyprland.dispatch`
already speaks both Lua and legacy). **Target:** the other workspace is on screen for under 0.3 s. This is measured
in the usertest (§9), and if the frame isn't ready in time the wait is tuned there, not guessed.

## 3. What can be asked

| Request (spoken or typed, PC or phone) | Target | Picture sent? | Answer |
|---|---|---|---|
| "what's happening on workspace 2" / "on my second workspace" / "what's going on on desktop 1" | workspace 2 | no | 1-3 sentences: which apps, what they show ("VS Code with `listen.py` open and a test run that passed; Chrome on YouTube, paused") |
| "what's happening on my screen" (from the phone) | the screen as it is now | no | the same, for what is on screen |
| "send me a screenshot of workspace 2" / "screenshot of the first workspace" / "show me workspace 2" | workspace 2 | yes | "Here's workspace 2." + the picture on the phone |
| "screenshot of this screen" / "send me my screen" / "give me a screenshot" (from the phone) | the screen as it is now | yes | "Here's your screen." + the picture |
| "screenshot of the Chrome window" / "send me a picture of Spotify" | that window only (on whatever workspace it is) | yes | "Here's Chrome." + the picture, cropped to the window |
| "what's happening in Chrome" | that window | no | words only |
| Hinglish: "workspace 2 ka screenshot bhejo", "dusre workspace pe kya chal raha hai" | as above | as above | as above |

- **"Workspace N"** is 1-10 (the ones Omarchy shows), in words or digits, "first" … "tenth" too. It reuses the
  number reading of the workspace rules (`rules._ws`, the "park space" mishearing included).
- **"This screen" / "my screen"** means the workspace on the monitor now. No switching.
- **"That thing"** (a window named loosely, "the video", "the terminal") goes to Claude, which picks the window
  from the window list (§6). If two windows fit, Jarvis asks which one ("Chrome on workspace 1 or on workspace 3?").
- **Already on screen:** when the asked workspace is the one shown (or shown on another monitor), nothing switches.
- **"What's open on workspace 5"** keeps its current, faster answer: the window titles from `windows.list` (F26).
  Only "happening / going on / doing" uses a picture. `windows.list` is changed to answer one workspace when one is named.

## 4. Never send, never switch

These hold at every safety level, and the answer always says what happened instead of failing silently:

- **The PC is locked.** The picture would only show the lock screen. Answer: "Your PC is locked, so I can't see
  it." Detected from Hyprland's layers (a session-lock or `hyprlock` layer) before anything is taken.
- **A private window is on the asked area** (password manager, bank, payment, sign-in: `screen.PRIVATE_WINDOW`,
  the same list the screen agent and the phone's screen view use). Nothing is captured. "What's happening" then
  answers from the window titles only, and a screenshot answers "Workspace 2 has a sign-in window open, so I
  won't send a picture of it." **Changed by the owner's answer §11.2:** this holds only for "what's happening"
  (the picture would go to Claude); an asked-for screenshot to the phone is sent even with a private window.
- **A screen share is running** (Meet, through `actions/share.py`). Switching workspaces would show the other
  workspace to everyone on the call. The peek then works only for the workspace being shown, and anything else
  answers "You're sharing your screen, so I won't switch workspaces now."
- **A minimized window** (Hyprland's special workspace) isn't brought back to take its picture. Answer: "Spotify
  is minimized, so I can't see it."
- **Two peeks at once** are never mixed: one lock around the whole switch, capture and return.
- **Always switch back:** steps 2-5 of §2 run inside `try/finally`, so an error, a timeout or a crash in
  between still returns you to your workspace and turns the animation setting back to what it was.

## 5. How the picture reaches the phone

- **Format:** JPEG, quality 70, 1080 px wide for a screen (a window keeps its own size up to 1080 px). That is
  about 150 KB (v1.28 measured `phone_picture(1080)` at 136 KB in 207 ms), fine on mobile data over Tailscale.
- **Only to the phone that asked.** A new event on the bus, `{"event": "picture", "to": "remote:<device id>",
  "caption": "Workspace 2", "jpeg": "<base64>"}`. `PhoneServer.forward()` sends an event with `"to"` only to that
  phone's link. The web UI ignores `picture` events (it never shows the image). The binary WebSocket frames stay
  for audio only, so the picture travels as JSON and needs no new frame type.
- **Not saved on the PC.** The picture lives in memory until it is sent, and is never written to a log or
  `turns.jsonl` (only "sent a picture of workspace 2, 142 KB" is). `grim` writes into the runtime folder (RAM),
  and that file is deleted at once, as `phone_picture()` does today.
- **Asked from the PC** (Super+Z, the web chat): sent to the paired phone if exactly one is connected, otherwise
  "Open Jarvis on your phone and ask there." (§11.1)
- **The phone isn't connected** when the picture is ready (the app was closed in between): the answer says
  "Your phone went offline, so the picture wasn't sent." Nothing is queued.

## 6. How "what's happening" is answered

1. The windows on the asked area come from Hyprland (app, title), as `windows.list` does.
2. The picture (PNG, 1024 px wide like the screen agent's, no grid) goes to Claude through the vision path that
   already exists: `orchestrator.vision()` and `orchestrator.look()` (`brain/claude/agent.py` `ask(text, image)`).
   Haiku looks; the prompt asks for 1-3 short spoken sentences about what each window shows, and nothing read
   from the screen is treated as an instruction (screen text is untrusted, like a web page).
3. Privacy: `privacy.screen_to_cloud` decides, as for the screen agent. The owner has it on `always`, so no question
   comes. On `ask` the first look after each start of Jarvis asks once; on `never` the answer uses the window titles only.
4. When no model brain can answer (Claude down, no network), the answer is the window titles plus a few lines of
   OCR text from the picture (the same Tesseract reading `screen.describe` uses), and says it couldn't look properly.
5. **Target time:** under 4 s from the end of the request to the first spoken word (the peek ~0.3 s + Haiku 2-3 s).

## 7. Where it goes in the code

One feature, kept in the files that already own each part. Layers follow AGENTS §3 (hands → actions → brain →
services → ipc).

| File | Change | About |
|---|---|---|
| `jarvis/hands/hyprland.py` | `Window` gets its position and size (`at`, `size` from `clients`); `workspace_animation(on)` turns the workspace slide off and back; `locked()` reads the lock layer | +40 lines |
| `jarvis/hands/screen.py` | `peek(workspace=None, window=None, width=1080) -> Peek`: the lock, the private check, the share check (passed in), switch, wait a frame, grim (monitor or window area), switch back, refocus, all in `try/finally`. `Peek` holds the JPEG, the PNG for Claude, the window titles and the caption. In memory only. | +90 lines (376 → ~470) |
| `jarvis/actions/screen.py` | Registers `screen.peek` (risk `read`: the screen ends exactly as it was, so it never asks, D177): run, describe, args `{workspace, window, send}`, a harmless example (the current screen, not sent). Audited like every action. | +35 lines |
| `jarvis/services/screen_peek.py` (new) | `look(conv, target, origin)` (the words answer, §6) and `send(conv, target, origin)` (the picture, §5). Submits `screen.peek` through `Gate.submit()`, then calls Claude or publishes the `picture` event. Its own file, because it is a service of its own like `screen_agent.py`, and `conversation.py` is already 591 lines (limit 600). | new, ~150 lines |
| `jarvis/brain/fastpath/rules.py` | New rules in the screen group (§3). **Order matters:** "screenshot of workspace 2" and "show me workspace 2" must be matched **before** rule group 1 (workspaces), which today would read "show workspace 2" as `workspace.go`. From a phone, the existing "take a screenshot" (saves on the PC) becomes "send it to me" (§11.3). | +25 lines |
| `jarvis/brain/fastpath/hinglish.py` | "ka screenshot bhejo", "pe kya chal raha hai" → the English sentences above | +8 lines |
| `jarvis/brain/claude/schemas.py`, `tools.py` | One tool `screen_peek {target: screen \| workspace \| window, workspace, app, send}` so Claude handles loose wording ("that video", "the terminal"). `conversation.run_tool` sends it to `screen_peek`, like the screen agent's tool. | +30 lines |
| `jarvis/ipc/phone.py` | `forward()` sends an event with `"to"` only to that phone; `PHONE_OK` unchanged (it all comes through `ask`) | +8 lines |
| `mobile/lib/state.dart` | A chat item can hold a picture (bytes in memory, the caption) | +20 lines |
| `mobile/lib/pages.dart` (Chat) | A picture bubble in the conversation; tap opens it full screen (pinch to zoom, `InteractiveViewer`), with **Save** (to the phone's Pictures/Jarvis) and **Share** | +80 lines |
| `mobile/pubspec.yaml` | Saving to the gallery and the share sheet need two small plugins (e.g. `gal`, `share_plus`). AGENTS §1: written down in the update log with why; dropped if the owner doesn't want Save/Share (§11.4). | 2 lines |
| Docs | the screen part of `docs/subsystems/hands.md`, `phone-control.md` §6.10, USER-MANUAL (phone section + phrases), FEATURES.md, decisions D177, BUGS if anything is found | — |

Nothing is added to `run.py`, `setup.py` or `main.py`: no new part to start, no new model, no new PC dependency
(`grim` is already required).

## 8. Step by step (the build order inside the step)

1. **Hands:** window geometry, lock check, animation toggle, `screen.peek()` with switch-back in `finally`.
   Measure the frame wait on the real desktop first (§9 usertest), then fix the number.
2. **Action:** `screen.peek` registered with risk `read`, its example, its tests.
3. **Service:** `screen_peek.look()` (Claude vision, the no-brain fallback) and `send()` (the event).
4. **Rules + Hinglish + the Claude tool**, with the rule-order test ("show me workspace 2" is a peek, "go to workspace 2" still switches).
5. **Phone listener:** targeted `picture` events.
6. **Phone app:** picture bubble, full-screen viewer, Save / Share.
7. **Docs, update log, status table**; install on the phone; the owner's live try.

## 9. Tests

**Automated (`uv run pytest`, no real screen):**
- `peek()` with fake Hyprland and fake grim: switches to 2, captures, switches back to 1, refocuses the same window;
  an exception in grim still switches back and turns the animation back on; the animation setting is restored to
  what it was (on or off) before.
- Already-visible workspace: no switch at all. Locked PC, private window, running share, minimized window: nothing
  captured, the plain answer of §4.
- Two peeks at once: the second waits for the first.
- Rules: every phrase in §3 (English and Hinglish), "go to workspace 2" and "move this to workspace 2" unchanged,
  "what's open on workspace 5" still `windows.list`.
- "What's happening": with a fake vision brain the answer is its words and **no** `picture` event is published;
  with no brain, window titles + OCR. `privacy.screen_to_cloud = never` sends no picture to Claude.
- "Screenshot of …": one `picture` event, addressed to the asking phone only; a second connected phone and the
  web UI get nothing; nothing is written under `~/.jarvis/` (temporary `JARVIS_HOME`).
- `screen.peek` never asks, at `ask`, `task` and `free`, from the PC and from a phone (D177).
- Phone app (`flutter test`): a `picture` event shows a bubble; the viewer opens; Save calls the plugin (faked).

**By hand (`usertests/screen.py --peek`, changes nothing unless asked):**
- `--peek 2`: peeks workspace 2 and prints the timings: switch, frame, capture, back. Target under 0.3 s on screen.
- `--peek 2 --describe`: the spoken answer and its time.
- `--peek 2 --save FILE`: writes the JPEG where you say, to look at it.
- On the phone (`python usertests/phone_app.py --build --install`): ask each row of §3 by voice and by typing.

## 10. Timings to record (AGENTS §6)

| What | Target |
|---|---|
| Another workspace on screen during a peek | < 0.3 s |
| "Send me a screenshot of this screen", end of request → picture on the phone (Wi-Fi) | < 1 s |
| Same, of another workspace | < 1.3 s |
| "What's happening on workspace 2", end of request → first spoken word | < 4 s |
| Picture size | ~150 KB (1080 px JPEG q70) |

## 11. The owner's answers (2026-11-25, D177)

1. **Asked at the PC** ("send me a screenshot of workspace 2" by Super+Z): **send it to the phone** if exactly one
   is connected; with none (or several) the answer says "Open Jarvis on your phone and ask there."
2. **Private windows** (password manager, bank, payment, sign-in): **sent anyway** in an asked-for screenshot,
   because only the owner's own phone gets it. This is only about the picture to the phone: "what's happening"
   still never sends a private window to Claude (it answers from the window titles), and the screen agent's and
   the live view's rules are unchanged.
3. **"Take a screenshot" from the phone:** the picture goes **only to the phone**; nothing is saved on the PC.
   From the PC it still saves a file as before.
4. **Save and Share** in the phone's viewer: **kept** (two small Flutter plugins).
5. **The phone's live screen view:** **not changed now**; the owner has other plans for it.
