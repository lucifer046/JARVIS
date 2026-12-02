# screen-share.md — Screen sharing that never hangs (Meet first; Zoom/Teams/Discord/any site)

> **For now only the entire screen (D149, 2026-11-21):** "share my screen" shares it; a window or a tab says it is
> switched off. The rest of this note describes D147, which comes back when they are turned on again.
>
> **What to share, and Chrome's box (D147, 2026-11-21):** with no choice named Jarvis asks "Your entire screen, a
> window, or a tab?"; "a window" alone → "Which window?"; "this tab" = the web tab you used last that isn't the
> call (`actions/share_pick.py`). Chrome's own share box opens inside the call window: it is read with local OCR
> and its tab and Share (beside Cancel) are clicked with the real pointer, no cloud picture needed; else Jarvis
> says "Click Share in Chrome's box". "Stop everything" ends an attempt (F98).
>
> **Chrome's filled buttons (F277, 2026-12-02):** Chrome selects the screen by itself; its Cancel and Share are filled,
> rounded buttons OCR can't read in a whole window, so `share_pick.button_words` reads each alone, on the row of
> "Choose a different screen". The screen agent is only the fallback.

> **Meet's hidden bar and missed reads (F160, F161, 2026-11-24):** before the share button is looked for (and
> before a second press), Chrome's own pointer is moved over the call, so Meet draws its bottom bar again. When
> OCR misses Chrome's Share button twice, the screen agent is called at once; the trace keeps the box's own words
> and positions, and the call page's last 20 buttons when Share is missing. A tab Jarvis takes over is always in
> the "jarvis" group (F158).

Decision D28: screen share is a first-class, **observation-driven state machine** with a time budget and a vision fallback — not a macro with fixed key presses. Target: you say "share my entire screen / my second screen / the LM Studio window / this tab (with sound)", and within ~10 s it is sharing, or Jarvis tells you precisely what is blocking it. It never silently waits.

> **As built (v1.21, 2026-11-21, D134):** `actions/share.py` is the state machine (RESOLVE → PRECHECK → ARM →
> PRESS → OBSERVE every 250 ms → VERIFY 1 s → AFTER; stuck 4 s → ESCALATE twice: an old-Meet menu item, else the
> share button again; 25 s budget, then a precise report); `browser/share.py` finds the call tab (Meet, Zoom web,
> Teams, Discord) in any connected profile, claims it through OBU and releases it right after VERIFY (that detaches
> Chrome's debugger, so its bar is not in the share, D60), sets a page hook so Chrome preselects the surface (and
> sound), writes the one-shot request and reads the helper's **ack**; `extension/jarvis-share-picker` (stdlib,
> ported from Kayra) answers the portal exactly and writes the ack, else runs your normal picker. Buttons are found
> by accessible name and pressed with a **trusted CDP click** (`browser/act.py`: a script click has no user gesture,
> so getDisplayMedia would refuse; if something covers the button's middle, a free part of it is clicked). Chrome's own share dialog gets Enter only after it is seen AND has the focus (no
> blind Enter, H1). After: do-not-disturb on (restored by "stop sharing" only if Jarvis set it). Every attempt writes
> `~/.jarvis/logs/share-trace.json` (`python run.py share trace`). The helper is set by **you**:
> `python run.py share setup` (asks, backs up xdph.conf; `share remove` undoes it). Not yet: L3 vision (v1.22), the
> live acceptance test (§7, needs a real call), the "shared" state shown on the overlay.

## 1. What Kayra does today (read from `web_macros.meet_share`, `share_picker.py`, `kayra-share-picker`)
1. `common.share_request()` normalises every phrasing into ONE `meet.share{surface, name, audio, instead}`.
2. Resolve target: a monitor (focused / `#2` / `<` / `>`), a window (Hyprland address, exact; ambiguous → asks), or a tab.
3. If the **xdph helper** is installed, write a one-shot request file (`$XDG_RUNTIME_DIR/kayra/share-request.json`, TTL 30 s) so `xdg-desktop-portal-hyprland`'s `custom_picker_binary` answers the portal **itself** with `[SELECTION]/window:<handle>` or `[SELECTION]/screen:<name>` — no picker window.
4. Set page hooks (`__kayraShareSurface`, `__kayraShareAudio`) in the page's MAIN world, click Meet's share button by label.
5. `_drive_pickers`: poll up to 12 s; success when Meet shows "You are presenting"/"Stop presenting"; else look for a *new* window whose class contains `share-picker` (portal) or a new browser window (Chrome's picker) and **press Enter** (focus window first). Whole-screen with no helper = Enter on the portal's first entry.
6. On success: mako Do-Not-Disturb, hold unprompted speech, whole-screen question names private apps; stop share restores DND.
Strengths worth keeping: one-shot exact-address portal answer, readiness-not-clocks, DND, idempotent "already sharing", "instead", never guessing between two windows.
Status in your docs: **M0.7 "try it in a live call" was never done**; your real runs got stuck.

## 2. Why it likely sticks (hypotheses — confirm with the trace in §6, I haven't run it)
| # | Hypothesis | Why plausible |
|---|---|---|
| H1 | **Blind `Enter` keypresses** land in the wrong window or before the picker is ready (focus race on Hyprland) | Chrome-on-Wayland needs a second Enter "once the portal has answered" — the code guesses with `polls % 4` |
| H2 | **Picker detection by window class** (`"share-picker" in class`) misses the custom/preview picker class names | `hyprland-preview-share-picker`, other pickers differ |
| H3 | **Helper not installed** (`setup.py` offered it) → named windows fall back to "user must pick"; whole-screen presses Enter on whatever is first | message in code: "Run python setup.py once…" |
| H4 | **Page hook not applied**: the MAIN-world content script only matches Meet/Zoom/Teams/Discord; a Meet UI change or profile without the extension leaves the surface unset | `meet_main.js`; B3 (one profile) |
| H5 | **Bridge gone/wrong profile** → `_need_bridge` fails first (B1/B3/B5), "Chrome isn't connected" | BUGS.md |
| H6 | **Label drift**: Meet renames "Present now" ↔ "Share screen"; only a label table handles it, no tree/vision fallback | `_SITE_LABELS` |
| H7 | **No recovery**: one failed step → returns a sentence; nothing re-observes the screen | why Auren (screenshot loop) succeeds |
Auren shares the entire screen "easily" because its model **looks at the screen after each action** and clicks what is actually there (`look_at_screen` + uinput).

## 3. Jarvis design — state machine with observation at every step
```
RESOLVE ─► PRECHECK ─► ARM ─► PRESS ─► OBSERVE ◄──────┐
                                         │ answered?   │ (event-driven, 250 ms tick, ≤ 12 s)
                    ┌────────────────────┼─────────────┤
              portal picker up     Chrome picker up   nothing new (stuck > 4 s)
                    │                    │                │
              L1 helper answered?   L1 click by label   L2/L3 ESCALATE (§4)
                    ▼                    ▼
                VERIFY (presenting + stable 1 s) ─► AFTER (DND, privacy, overlay) ─► DONE
```
| State | What happens | Fixes |
|---|---|---|
| **RESOLVE** | monitor / window / tab → exact target. Window by Hyprland address (never fuzzy); two matches → "Which one?"; none → "I don't see X open" | H3 |
| **PRECHECK** | right profile has the Meet tab (profile registry, browser.md); call controls visible (AX tree: mic/camera/leave); `xdg-desktop-portal-hyprland` running; helper installed & configured (`doctor`); not already sharing the same thing (idempotent) | H3, H5 |
| **ARM** | write one-shot request (kind, address/class/title or monitor name, **request id**, TTL 30 s, 0600). Helper writes an **ack file** (`answered` / `fell-through` + reason) so Jarvis *knows* whether the portal was answered instead of inferring from windows | H1, H2 |
| **PRESS** | click the share control found by **accessible name from the AX tree** (label table as accelerator, not as the only way); if Meet shows a menu ("Your entire screen / A window / A tab"), pick the matching item. Page hook for surface/audio set via the bridge, version-gated | H4, H6 |
| **OBSERVE** | event-driven (Hyprland event socket: window opened/closed/active; bridge: presenting indicator; helper ack) — no fixed sleeps. Classify what appeared: portal picker (class list is **configurable + detected from `xdph.conf`**), Chrome picker, permission dialog, nothing | H1, H2 |
| **VERIFY** | presenting control present AND stays present 1 s AND (optional) a screenshot shows the "You're presenting" bar; record what is shared | H7 |
| **AFTER** | Do-Not-Disturb through the notification abstraction (on this machine `omarchy-toggle-notification-silencing`; `mako` is not installed — D42), only if Jarvis set it; Hyprland no-screen-share rule on Jarvis's overlay and listed private windows where supported (D64); unprompted speech held, **Jarvis's own overlay/orb/captions hidden or moved** (a layer-shell overlay on the shared monitor would be broadcast), warn if private windows are on the shared screen, state recorded for "am I sharing?" | new |

## 4. Escalation ladder (the anti-stuck core)
1. **L1 deterministic** (above) — helper answers the portal, label click. Budget ≈ 6 s.
2. **L2 tree agent on the Meet tab** — if the share control isn't found by label or the page didn't react: re-read the AX tree, find "present/share" semantically, click, re-observe. ≤ 4 steps.
3. **L3 vision agent** — screenshot (annotated numbered boxes), model identifies the actual dialog ("Chrome picker", "portal picker", "permission prompt"), then **click via uinput** on the right card/button (entire screen / window / tab → Share). Cloud Haiku with screenshot, or **local vision model offline**. ≤ 6 steps, each followed by a fresh observation. No blind Enter: Enter is only sent when a screenshot/AX read shows the intended entry is selected.
4. **Report**: if still not sharing at ~25 s total, stop; say what state it reached ("the share picker is open on windows — I couldn't select LM Studio"), leave the picker open for you, attach the trace (§6). Never loop silently, never say "sharing" without VERIFY.
Cooperates with the global rules in browser.md §2.1 (postconditions, hard timeouts, progress detector, step budget).

## 5. Variants and edge cases to support
- Targets: entire screen (focused/second/left/right), named window, tab (user picks in Chrome's list unless tab name resolvable), **with system audio**, "share X **instead**" (stop → re-share), "stop sharing", "am I sharing?", "share this tab and open the deck" (Slides present plan with confirm).
- Sites: Meet (primary), Zoom/Teams/Discord web (label tables + same pipeline), any site using `getDisplayMedia` (Classroom, Whereby…). Native Zoom/Discord apps: same portal pipeline; PRESS handled by L3.
- Browsers/profiles: Chrome, Chromium, Brave; profile that holds the call; Chrome's Wayland/PipeWire capture feature flags checked in `doctor` (verify what this Chrome version needs).
- Confirmation: whole-screen share asks and **names the private apps open on that screen**; "yes, don't ask again" trusts `share` only (Kayra M0.5 kept).
- Safety: sharing is a CONFIRM-class action at `ask`/`task`; at `free` still asks for entire screen when sensitive windows are open (floor).
- Multi-monitor naming, HiDPI scale for coordinates, screen-sharing while on battery/DND interactions, stuck "Chrome is sharing" infobar after call end (detect and offer stop).

## 6. Observability — how "stuck" gets diagnosed instead of guessed
Every share attempt writes a **trace**: ordered state transitions with timestamps, what was observed (window list diff, AX controls, helper ack, bridge status), the decision taken, and (in debug mode) screenshots at each OBSERVE tick. `jarvis doctor share` runs a dry check; `jarvis-ctl share --trace` prints the last one. This is also the first thing built in M5 so the hypotheses H1–H7 are confirmed or killed in an afternoon.

## 6b. Chrome's chooser and the screen agent (v1.30, F40, D141)
The live test of 11-21 showed Chrome's "Choose what to share" is drawn INSIDE the Chrome window: no new window
appears (so the Enter-on-dialog path never ran) and no page click reaches it. Now: (1) with no picker helper and no
screen agent, `share.start` says so at once ("say 'set up screen sharing'": `share.setup`, asked, undoable);
(2) ESCALATE first picks a page menu item, then hands Chrome's dialog and any portal picker window to the screen
agent with an exact goal (option, item, Share button); (3) the share button is never pressed twice; (4) presenting
is checked once more after the budget. The agent's click on Chrome's Share button is part of the share you said yes
to (only while that share runs); the question says Jarvis may look at the screen.
**The second picker (F60):** Chrome asks the portal twice for one share (its dialog's preview, then the stream), so
the "Windows / Outputs / Region" picker can open again AFTER Meet already says "presenting". Jarvis now watches
Hyprland's window list for 10 s after VERIFY and answers a picker that opens (helper, else the screen agent) before
it says "You're sharing"; the helper's request answers up to 3 portal requests per attempt and is withdrawn after.
**The call comes forward first (F72):** before the press, the call's tab and window are brought on screen (FRONT),
so Chrome's dialog opens where the screen agent can see it; after an entire-screen share Jarvis goes back to the
workspace you were on. The agent says "done" only after pressing Share (F73); when it clicked nothing, the share
button is pressed once more. **Traces (F74):** `logs/share-trace.json` is the last attempt with its result;
`logs/share-traces.jsonl` keeps the last 20; `python run.py share trace` shows both.

## 7. Acceptance test (live, you must run it)
Pass = 10/10 over 3 days, each ≤ 12 s to VERIFY (or a precise report): entire screen · second monitor · named window (LM Studio, VS Code) · tab with sound · "instead" · stop · already-sharing · Work profile **and** Personal profile · after a bridge reconnect · Meet UI in a different language/label · Chrome and Brave. Unit tier uses a fake Hyprland + fake portal + fake bridge (Kayra's rig pattern) and replays the recorded trace states.

## 8. Tech stack
`xdg-desktop-portal-hyprland` custom picker (stdlib helper + ack file), Hyprland IPC + **event socket**, bridge (AX tree, controls, page hooks), `grim` + annotated boxes, uinput/`wtype`, vision (Claude Haiku / local VLM), notification-silencing command (D42), PipeWire (portal capture), Kayra's `share_picker.py` logic ported.

## 9. Open items
Confirm which picker class names exist on your setup; confirm Chrome's Wayland share dialog sequence on your Chrome version; whether the overlay is captured by monitor share (expected yes on layer-shell — test); cases where Meet requires a user gesture the helper can't supply (Kayra solved one with a "trusted-key hook" for uploads; same idea may apply).
Added 2026-11-12: versions on this machine to record in every trace — Hyprland 0.56.2, xdg-desktop-portal 1.22.1, xdph 1.4.1; whether the no-screen-share rule works for layer surfaces (D64); `chrome.debugger` must be detached before PRESS, because its infobar is captured in the share (D60, browser.md §11b); the DND command here is a toggle, so read state before and after (D42).

---

## 10. Comparison — why screen sharing on Linux is hard, and what others do (research added 2026-11-12)
Tags: **[doc]** your docs · **[web]** forums/issue threads (anecdotal) · **[judgment]** mine.

### 10.1 Why this feature breaks more than almost any other
On Wayland an app can't just grab the screen: Chrome/Meet go through **xdg-desktop-portal → xdg-desktop-portal-hyprland (xdph) → PipeWire**, with a *picker* the user must answer. Every layer has had regressions. Evidence from forum and issue threads **[web]**:
- A **June 2026 Arch forum thread** reports Hyprland screen sharing breaking; workarounds posted were running the session through **uwsm** or **downgrading xdg-desktop-portal to 1.20.4-1** (one user notes uwsm is discouraged upstream; no confirmed permanent fix found).
- NixOS users report screen sharing breaking repeatedly after updates, attributed to portal/Hyprland incompatibilities.
- The Arch wiki says xdph needs **`XDG_CURRENT_DESKTOP` and `WAYLAND_DISPLAY` imported into the systemd user session** (`systemctl --user import-environment` / `dbus-update-activation-environment`).
- Chrome needs to run **natively on Wayland** and have the **WebRTC PipeWire capturer** enabled (`chrome://flags/#enable-webrtc-pipewire-capturer`); an older Ubuntu case failed because Chrome ran under Xwayland.
- The Hyprland portal's **share picker doesn't follow the system theme** and **it implements no file chooser** (a GTK portal is needed alongside).
**New hypothesis H8:** part of "Kayra gets stuck" may not be Kayra's code at all — it may be a portal/env/version problem that no macro can fix. (Omarchy uses uwsm [doc], which the June thread cites as a fix, but I haven't verified your session.) **Action:** add to PRECHECK/`doctor`: portal + xdph versions, env vars present in the systemd user session, Chrome Ozone/PipeWire flag state, whether xdph is the running backend, and record them in every share trace.

### 10.2 Approaches compared
| Approach | How | Strengths | Weaknesses | Verdict |
|---|---|---|---|---|
| **User picks manually** | click share, pick in the portal picker | always works when portal works | not hands-free | baseline |
| **Blind keypresses** (Kayra `_drive_pickers` Enter) | focus picker, send Enter | no extra software | races, wrong window, wrong entry [doc] | **replace** |
| **Custom picker binary** (Kayra xdph `custom_picker_binary`) | portal asks our helper, helper prints `[SELECTION]/window:<handle>` or `screen:<name>` | exact, no picker window, no focus races; real strength [doc] | depends on xdph config/version; only for portal-based capture | **keep as L1** + add ack file |
| **Vision-driven clicking** (Auren) | screenshot → model → uinput click | works whatever dialog appears; succeeded in your test [doc] | slower, costs a model call | **L3 fallback** |
| **Virtual camera / OBS-style capture** | share a virtual camera instead of the screen | bypasses the share picker entirely | different UX (shares as camera), extra software | optional emergency fallback **[judgment, untested]** |
| **Native app (Zoom/Discord)** | their own flow, still via portal | — | same portal issues | same pipeline |

### 10.3 Why others fail at "just share my screen"
Voice assistants rarely try: most open-source ones target home control **[web]**; desktop agents that do try rely on screenshots and clicks (slow) or keypress macros (brittle). Jarvis's differentiator is combining the **exact portal answer (fast)** with **observation and a vision fallback (robust)** and a trace that tells you which layer failed.

### 10.4 Sources
[Arch forum: Hyprland screen sharing broken (June 2026)](https://bbs.archlinux.org/viewtopic.php?id=313895) · [Arch forum thread](https://bbs.archlinux.org/viewtopic.php?id=304059) · [NixOS: Hyprland screen sharing](https://discourse.nixos.org/t/hyprland-screen-sharing/43658) · [Arch wiki: xdg-desktop-portal](https://wiki.archlinux.org/title/Xdg-desktop-portal) · [Hyprland wiki: desktop portal](https://wiki.hypr.land/0.32.0/Useful-Utilities/Hyprland-desktop-portal) · [xdph issue 136](https://www.github.com/hyprwm/xdg-desktop-portal-hyprland/issues/136) · [Zoom community: Hyprland screen share broken](https://community.zoom.com/meetings-2/screen-share-on-linux-nixos-hyprland-wayland-is-broken-15995)
