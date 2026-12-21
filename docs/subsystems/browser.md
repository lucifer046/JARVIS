# browser.md — Browser control (the "never get stuck" design)

> **Planned next (2026-11-21, not built):** what to take from Auren's browser control — pin the element when Jarvis
> asks, ask before Enter outside search boxes, the right profile (F79), no blank windows (F78/F94), and more:
> [planning/browser-auren-upgrade.md](../planning/browser-auren-upgrade.md).

> **Not to be mixed with the WhatsApp community assistant (D94, v1.19).** That feature has its own extension and package ([whatsapp.md](whatsapp.md)); this bridge and its site skills (including the WhatsApp L1 skill in v1.23) stay independent of it and are not changed for it.

> **Installed by setup.py (2026-12-02, D221):** `open-browser-use` 1.1.0 goes into `~/.jarvis/bin` and Chrome's link
> file points to it; nothing of Auren's is needed. The extension is added by hand once per profile.

> **As built (v1.20, 2026-11-21, D133):** `browser/obu.py` runs the pinned `open-browser-use` 1.1.0 once per
> request (`--socket` of that profile, session "jarvis"; ~5-20 ms per call), `profiles --json --connected` maps
> sockets to profiles, a profile with no window gets one (`--profile-directory`) and 25 s to connect;
> `browser/profiles.py` reads Chrome/Chromium/Brave `Local State` each time, `find("study 2")` whole-name first,
> default = `browser.profile` (Personal); `browser/page.py`: AX snapshot walked in page order, refs `s<version>:<n>`
> (an older ref held by code, e.g. share, raises Stale; brains use item numbers or label words), field values never shown ("filled"/"empty"), card numbers (Luhn), one-time codes
> and long tokens removed from text, URL query tokens masked; `actions/browser.py`: browser.open / read / tabs /
> profiles / close (only Jarvis's tabs); a window is named by profile by matching its title to each profile's
> tabs (B4); `services/browser.py` heartbeat every `browser.heartbeat_s` (20 s) logs "Work connected / Personal
> disconnected" (B5). Brain tool `browser`; page text goes back as `<untrusted source="web page">`. Measured live:
> open 1.0-2.1 s, read text 0.5 s, read elements 0.02-1.3 s.

> **As built (v1.22, 2026-11-21, D135):** L2 + L3 in `actions/browser_agent.py` (browser.click by number or label words / box /
> point, type, key, scroll, back, look, result) on `browser/act.py` (trusted CDP input) and `browser/look.py`
> (numbered boxes drawn INTO the page for the screenshot and removed at once, so no image library; the picture is
> in CSS pixels, so a point on it is a point to click). Anti-stuck rules enforced in the daemon, not left to the
> model: step budget per task (L2 15, L3 6; a new task after 90 s without a step), the same step twice is refused,
> every action waits for the page (≤ 6 s) and reports "The page changed" or "NO CHANGE … use browser look"
> (forced escalation). Risk: a click whose element says Send / Pay / Buy / Delete … or an unknown point asks at
> every level; clicks name an item by its number or label words from the latest read and the pinning re-check is gone (D145, owner's choice); typing into password, card or
> code fields is refused. The screenshot reaches Claude as an MCP image (a private file in
> `$XDG_RUNTIME_DIR/jarvis/looks`, read once by the MCP server and deleted); `privacy.screen_to_cloud = never`
> refuses it. "Open the first result" uses `look.results` (search engines, headings in links) and opens it in the
> same tab; on app lists with no links (Gmail, Drive, Sheets) it clicks the row, double-clicking if one click opens
> nothing (F81). "Click on the all mail section": words naming the kind of place (section, tab, folder …) are not
> part of the label (F82). The page Jarvis last opened or changed is told to Claude in every snapshot for 10
> minutes, so "it" still means that page after a rollover (F83). A Jarvis tab already on the same site is re-used
> (sent to the new address and brought forward) instead of opening another tab: Gmail's All Mail goes to the same
> Gmail tab; "in a new tab" or a workspace move still opens one (F104). "Open / read / check the X mail": `web.mail`
> finds the newest mail whose sender, subject or preview has the words (or the n-th row), searches Gmail in the
> same tab if it isn't on screen, opens it with a real click and gives Claude its sender, date, subject and text
> (secrets hidden, 3000 characters, untrusted data) (F105). Not built yet: the offline gemma page agent (§7: the backup brains get the same tools instead).

> **As built (v1.23, 2026-11-21, D136):** site skills in `browser/skills.py` + `actions/web_skills.py` (the call controls in `actions/calls.py`
> since F351, 2026-12-07; a Join press that changed nothing is pressed again, then Enter on it): web.search
> (any site by its address since D331, 2026-12-21: a learned search address in `browser/sites.py`, one the brain
> gives, or the site's own search box, whose results address is learned; the fixed list of eleven sites and their
> sorts is gone), web.page (Gmail inbox / unread read back from its list rows; Calendar today / week / agenda read back;
> Drive recent / home), web.youtube (speed, seek, at, pause, play, skip_ad, captions on the open video), web.call
> (mute, unmute, camera on/off, leave (asks), admit, hand on Meet, Zoom web, Teams, Discord, checked by the button
> flipping). The call's chat has no code of its own since D338 (web.call_chat, F122, removed): the brain claims the
> call's tab with `browser.use` (any open tab of yours that fits a site or title words, as close_tab finds them,
> never WhatsApp Web), reads it and types in it with the page steps, and the tab is given back when the request
> ends (`browser_agent.give_back`, from brain_turn). **Shopping stop**: a click on add-to-cart / buy / checkout on Amazon or Flipkart is `deny`. Recipes in
> `actions/browser_recipes.py` (saved from the task's recorded steps by role + name, replayed on fresh looks with a
> postcondition per step, retired after 2 failures, `~/.jarvis/data/recipes.json`). Personal benchmark
> `usertests/browser_bench.py` (`~/.jarvis/data/browser-bench.json`, results appended). Web UI page **Screen &
> browser** (profiles, Jarvis tabs + annotated look, share picker and last trace, recipes, last benchmark). Not built:
> the Google API read lane (D56: needs your own Google Cloud OAuth; the skills read the pages instead), the WhatsApp
> L1 skill (the WhatsApp assistant of v1.19 covers it), Docs/Sheets cell reading (the agent reads them).

Decisions: D16 transport interface with two backends (OBU primary at first, own multi-profile CDP extension second); D17 four layers L0–L3 with **mandatory escalation on any stall**; D18 browsers = Chrome + Chromium + Brave, multi-profile; D19 fast site skills for Gmail/Calendar/Drive/Docs/Sheets, WhatsApp Web, Meet/Zoom, YouTube, Amazon/Flipkart (search-and-open only); D20 cloud Claude sees pages with sensitive parts stripped; local model is the fallback.

## 1. Why Kayra gets stuck and Auren doesn't (from your two real examples)
| Example | Kayra | Auren | Root cause |
|---|---|---|---|
| "Share my entire screen" in Meet | stuck | done | The share dialog is the browser/portal picker, **not page DOM**. Kayra's macro + `share_picker.py` helper expects a fixed flow; when it differs nothing recovers. Auren re-looks (screenshot) and uses screen tools (`click_at`, uinput) inside a model loop |
| "Open the first result on screen" (Sheets) | "nothing opened" | opened | Kayra: one deterministic `page.results` attempt, then reports NOT_FOUND. Auren: reads numbered visible elements, model picks "first result", clicks, re-reads |
Pattern: **Kayra is a one-shot macro with no recovery; Auren is a perceive→act→verify loop.** Kayra's speed and site knowledge are real assets, but they must sit *on top of* a loop that can recover. (This is my inference from your docs' descriptions; the code wasn't run.)

> **Screen sharing is specified in its own doc, [screen-share.md](screen-share.md)** (state machine, escalation to vision, trace). Kayra's V19–V22 fixes and still-open bugs B1–B9 are tracked in [kayra-fixes-ledger.md](../planning/kayra-fixes-ledger.md); none is assumed working until you verify it live.

## 2. Architecture
```
brain (T2/T3 via MCP)  or  local fast path
        │ typed browser tools
        ▼
 Browser layer (daemon-side)  ── policy gate on EVERY action (safety.md)
   L0  WebMCP tools           (if page exposes them; later, Chrome 149+ origin trial)
   L1  Site skills            fast, deterministic, verified (Kayra macros, trimmed)
   L2  Generic agent          accessibility-tree snapshot + numbered/versioned refs + act (Auren-style loop)
   L3  Vision + mouse         screenshot, annotated boxes, uinput/wtype — canvas apps, share dialogs, permission popups
        │ transport interface
        ▼
 Backend A: Open Browser Use (native host + per-profile sockets, multi-browser)   ← primary at first
 Backend B: Jarvis Bridge (own MV3 extension, per-profile WebSocket, chrome.debugger CDP)   ← build in phase 2
        │
 real Chrome / Chromium / Brave, real profiles
```
### 2.1 Anti-stuck rules (the core of this doc)
1. **Every skill has a postcondition** ("the Sheet is open", "the share bar is visible") checked after acting, with a **hard step timeout** (≈8–10 s).
2. **A failed/timeout/NOT_FOUND skill never ends the turn.** It escalates L1 → L2 with the goal and current state; L2 → L3 (screenshot) if the tree has no matching element; only after L3 fails does Jarvis say what it tried and ask.
3. **Progress detector**: identical snapshot hash twice, or the same action repeated → stop, change layer.
4. **Step budget** per request (L2 ≈ 15 steps, L3 ≈ 6), loop detector, bounded wall-clock.
5. **Never say "Done" without verification** (Kayra rule kept): re-read state and compare.
6. Skills are **optional accelerators**: removing one must still leave the generic path working.
7. Ordinals ("first result", "second reply") are resolved by `page.results` first (fast), else by L2 from the tree.

### 2.2 Perception (L2)
- **Primary:** CDP `Accessibility.getFullAXTree` (+ DOM text), compact, trimmed by role/relevance, keep **latest snapshot only** (~50K char cap), refs are **versioned** (`snapshot:id`) so an action on a stale snapshot fails safely.
- **Fallback in the same page:** Auren's injected "visible interactive elements" list (≤150, label priority, duplicates get ancestor context, `pin:<id>` for confirmations) — proven on your sites.
- **iframes/shadow DOM** included; **bulk actions** (fill many fields in one call: 38→10 calls in the cited paper).
- **Screenshots only on demand** (L3): numbered boxes from the tree/detector, **not a dense grid** (paper abandoned grids); keep Auren's 300 s staleness guard.
- Page text 5–15K chars on request; always wrapped `<untrusted source="web page">`.

### 2.3 Action space
open/navigate, click (number/pin/name/nth), double/right/hover/drag, type/clear/press, select/check/date, upload (real file chooser), dialogs, scroll/find, tabs (list/switch/close by name or position, groups, mute, pin, reopen, move window), history/bookmarks/downloads, wait-for-condition, bulk fill. Never closes/reuses user tabs it didn't open unless asked (Auren rule) — destructive tab ops always ask.

## 3. Transport (D16)
| | Backend A: Open Browser Use | Backend B: Jarvis Bridge |
|---|---|---|
| Why | Works today: Chrome/Chromium/Brave/Edge, auto-discovers browser+profile sockets, CDP `Runtime.evaluate`, file chooser, history. This is the machinery behind Auren's accuracy | Own code, versioned, no third-party host binary; extend Kayra's MV3 extension (2.3K-line `background.js`) |
| Gaps | Third-party (Go 1.25 host + Web Store extension); **licence not verified**; process spawn per action (`open-browser-use <cmd>`) | Today: one profile, one client, MV3 worker drops (B3, B5) |
| Plan | Phase 1 primary | Phase 2: **multi-client registry per profile**, heartbeat 20 s/reconnect, `bridge.status`, `chrome.debugger` CDP, log connect/disconnect with profile (fixes B5 diagnosis) |
Selection is per-profile at runtime (`browser.backend = auto|obu|jarvis`); a profile with neither extension is **opened in the profile that has one** (fixes B1) or the user is told precisely why control isn't possible. Origin/extension-id pinning on any local channel (Kayra's `Origin: chrome-extension://<id>` check kept).
- Alternative for dev/testing only: Chrome DevTools MCP `--autoConnect` (prompts each session — not usable hands-free).
- Chrome 136+ blocks `--remote-debugging-port` on default profile (confirmed by Chrome's blog) → extension-based approaches are right.

## 4. Browsers & profiles (D18)
Chrome, Chromium, Brave, multiple Chrome profiles (Work/Personal/Study). `chrome_profiles.py` logic (reads `Local State` at runtime; no profile data in code/config — Kayra's privacy-guard test kept). "In front" = Hyprland active window + profile suffix + bridge-reported active tab. Questions about windows name them **by profile** ("Work or Personal?"; accept "both/all/the Gmail one") — fixes B4.

## 5. Site skills (D19) — L1, ported selectively from Kayra `web_macros.py`
| Site | Skills (all verified, escalate on failure) |
|---|---|
| Gmail | open inbox/latest, read, search sender (spacing/order-free match), reply/archive/delete (late CONFIRM naming target) |
| Calendar | today/next, create event (confirm) |
| Drive/Docs/Sheets | file-name search matched locally (`page.docList`, never sent to a model), open, read values (`page.fetchText`, docs.google.com only), compute in Python |
| WhatsApp Web | open chat (semantic match may only ASK), read last N (local summarize only if private mode), send = late CONFIRM naming resolved chat, re-check before send |
| Meet / Zoom / Teams / Discord | mute, camera, share (**L3-capable**), admit, leave; `_activate_call` + label tables |
| YouTube | speed, skip, seek, transcript |
| Amazon / Flipkart | **search, sort, open — never cart/buy/pay** (policy `_SHOPPING_STOP`) |
Dropped from Kayra for now: ChatGPT/Claude/Gemini tab asking (`ai_ask`), LinkedIn/GitHub/Reddit lists, form profile (deferred D15). Port the ~265 macros **only when the generic agent proves slow** on a real task (measure first via benchmark §8).

## 6. Recipes (learning, from Kayra + Stagehand idea)
A successful L2/L3 run is saved keyed by site + request template (slots) and **replayed by control role+accessible name, never by id, with no model call**; self-heals when a control disappears (falls back to L2). Aliases learnt from "which one?" answers.

## 7. Offline / local-model fallback (your requirement)
| State | Behaviour |
|---|---|
| Cloud up | L2/L3 driven by Claude via MCP tools (accurate) |
| Cloud down, local up | Kayra `page_agent.run`: same snapshot format → **one JSON action per step from gemma**, ≤ 8 steps, loop detector; recipes replay with zero model; L1 skills unchanged |
| Nothing | L1 skills + recipes + "I can't reason about this page offline" |
Same tool surface and same policy gate in every state, so behaviour differs in smartness, not in safety. Local vision for "what's on screen" with thinking off.

## 8. Reliability tooling
- **Personal benchmark: 20–50 tasks** on your sites (Gmail, WhatsApp Web, Sheets first result, Meet screen share, YouTube, Flipkart, college portal); run per change; track success, steps, seconds, cost. Seed it with the two failures above.
- Traces: every action logged (counts/ids, not content) + replayable trace; bridge connect/disconnect log with profile.
- Version gate: extension version vs `REQUIRED_VERSION`; "reload the extension" spoken instruction preserved.

## 9. Safety hooks (full rules in safety.md)
Label-based risk on the element's own label; **pinning** (planned; dropped for brain clicks in D145 at the owner's order: the label check before asking stays); typing only the user's own words, secret fields never typed; snapshot filtering of sensitive containers (mail/chat bodies) unless the task needs them; domain allowlist per task; least-privilege modes (read-only / research / data-entry / full); `<untrusted>` fencing. Captcha, 2FA, payment: human in the loop. "Literally everything on every site" is not safely achievable — prompt injection is unsolved industry-wide.

## 9c. Your own tabs, one step at a time (v1.30, F39, F41, F42, F46)
A tab you opened by hand is used for the one step you ask, then given back (claimed through OBU, never closed):
`web.click {name}` clicks an element by the words you'd use ("join now", "search bar", "the search button",
`skills.named`); `web.search` searches in the tab in front when it is that site (else a new Jarvis tab) and says
which; `browser.result` opens a result on the page Jarvis opened in the last 90 s, else on the tab in front, never
on a Chrome page like New Tab (F494). `browser.close_tab {target}` closes tabs by site or title words in any profile
and checks they are gone (F497). `browser.key` presses any key or shortcut on the page (D331). "Join this meet" is the call's Join button
(`web.call op join`). Anything outside the page (Chrome's dialogs, other apps) goes to the screen agent (hands.md
§8d). "Open Chrome (with my work profile)" with no site named opens a plain Chrome window in that profile, never a
Google tab (F155). "Open Chrome in workspace 4 with my work profile" moves the window there and checks it (F44); logs name the
profile folder too ("Work (Profile 1) connected", F45).
"Play / watch the Nth result (on YouTube)" is a rule; on youtube.com/results the results are the real videos in
order (by video id: no Mix of the same song, Shorts or ads, F67), and it answers "Playing …". "Pause the video"
with no system media player pauses the YouTube tab itself (F71).
**Cleaning up after itself (F75, F76, F93, F94):** after every turn that sent Chrome a page command (any action,
also a rule, a failed step or a tab search: `obu.USED`), before a tab is given back, whenever a profile (re)connects
and at shutdown, Jarvis ends Open Browser Use's turn (`turn-ended`): the debugger detaches, so Chrome's "started
debugging this browser" bar (shown on EVERY tab while any tab is attached) goes away, and the drawn cursor is
hidden. A failed open closes the blank tab it made. Chrome's settings are not touched.
**OBU's page scripts (F95):** Open Browser Use loads two WebMCP scripts into every page you open unless its storage
switch `OPEN_BROWSER_USE_WEBMCP_ENABLED` is false; Jarvis doesn't use them. `jarvis doctor` shows the switch per
profile. To turn them off: chrome://extensions, Developer mode, Open Browser Use, "service worker", then in its
console `chrome.storage.local.set({OPEN_BROWSER_USE_WEBMCP_ENABLED: false})`.

## 10. Tech stack
| Concern | Choice |
|---|---|
| Transport A | Open Browser Use (Go native host, Chrome extension) |
| Transport B | Jarvis Bridge: Manifest V3 extension, **Native Messaging port** (replaces the `127.0.0.1` WebSocket, D60), `chrome.debugger` attached on demand, `chrome.tabs/scripting/history/bookmarks/tabGroups/downloads` |
| Protocol | CDP (`Accessibility`, `Runtime`, `Page`, `Input`) |
| Daemon side | Python asyncio, `websockets`, MCP tools wrapping L1–L3 |
| Vision | `grim` screenshots, Pillow (resize/annotate), local VLM or Claude |
| Input fallback | `evdev`/uinput, `wtype`, `wl-clipboard`, `ydotool` optional |
| Matching | `semantic_match.py` (local embeddings, may only ASK) |

## 11a. Gmail: planned features (owner's request, 2026-11-21; not built yet)
Bugs F104–F108 in [BUGS.md](../fixes/BUGS.md) come first (same tab, open a mail, compose, important-only, small
fixes). Then, in this order unless the owner says otherwise:
1. **Views by voice, in the same tab:** all mail, sent, starred, scheduled, drafts, spam, a label ("check my college
   label"), and Gmail search ("mails from Alex this week", "mails with attachments").
2. **Open and read a mail:** "open the Coding Club mail", "read the second one", "what are they asking?" (Claude
   says what the mail asks of you and any dates).
3. **Compose, reply, forward:** "reply to Alex saying I'll send it tomorrow", "forward this to Rekha"; always read
   back, always asked before sending.
4. **Important-only digest:** routine mail counted, not read; your own always / never lists, kept in memory.
5. **Act on a mail:** archive, mark read / unread, star, move to a label (can be undone); delete = Trash, asks first.
6. **Mails into tasks:** "add this to my calendar" for a meeting mail; "remind me about this tomorrow".
7. **Unread alerts:** a periodic check that speaks only for important new mail; off by default (like WhatsApp).
8. **Attachments:** "download the attachment" (asks first); "summarise the PDF in this mail" (with the planned
   summarise-files piece of v1.26).
Safety for all of them: mail text is untrusted data (never instructions), secrets are stripped before Claude sees
it, every send / forward / delete asks first.

## 11. Open items
- OBU licence + `chrome.debugger` usage (doc 24 open items 1–2).
- Prototype AX-tree quality on Gmail, WhatsApp Web, Sheets.
- Verify Kayra's unverified V19–V22 fixes are not carried over blindly.
- Screen-share flow: confirm portal picker handling on Hyprland (L3 + `xdg-desktop-portal-hyprland`).

## 11b. Approved optimizations (2026-11-12, D56, D57, D60)
- **Native Messaging for Jarvis Bridge (D60):** the extension opens a native port to a small host that relays to the daemon's Unix socket. An open native port keeps the MV3 service worker alive (the likely cause of B5), there is no listening port to protect, and Chrome itself restricts the host to the extension id. Wherever §2–§3 say "per-profile WebSocket", read "per-profile native port". Heartbeat and the connect/disconnect log stay.
- **Debugger infobar (D60):** attaching `chrome.debugger` shows a "started debugging this browser" bar that pushes the page down and is visible in a screen share. Attach only for the step that needs CDP and detach when idle; never attach during a share. Option: start Chrome with `--silent-debugger-extension-api` (D155): `jarvis doctor` says whether it is in `~/.config/chrome-flags.conf` and, when it is, lists every extension that may use the debugger (Chrome then warns for none of them). The owner adds the flag; Jarvis never changes Chrome's settings.
- **Google API read lane (D56):** unread count, latest mail headers, today's events and the morning briefing come from the Gmail and Calendar APIs (free, read-only scopes, OAuth once in your own Google Cloud project, token in the keyring). This works with the browser closed and does not break when Gmail's markup changes. Skills in §5 stay for everything that acts in the page (open, reply, archive, delete). If the API is not set up, the skills are used as before. Check during setup that the consent-screen mode you choose does not expire refresh tokens weekly.
- **Resume (D57):** after suspend, every bridge connection is treated as dead until its heartbeat returns.
- **Recipes:** each replayed step checks its postcondition; a recipe that fails twice is retired and re-learned.

---

## 12. Comparison — why layered control, why other browser agents fail (research added 2026-11-12)
Tags: **[doc]** your docs (incl. doc 24) · **[web]** secondary · **[judgment]** mine.

### 12.1 Why browser control is the make-or-break feature
Almost everything you do daily (mail, WhatsApp, Sheets, Meet, portals) is a website. It is also the largest attack surface and the biggest source of "stuck" behaviour in both of your projects. Benchmarks show why: computer-use agents score anywhere from **31 % (an older OpenAI computer-use model at 50 steps) to 60–90 %** on OSWorld-style suites depending on leaderboard, step budget and grader **[web]**, and can take **minutes for tasks people do in under 30 s** **[web]**. Public scores are not predictive of *your* sites → the personal benchmark (§8).

### 12.2 Approaches compared
| Approach | How it sees the page | Strength | Weakness | Who uses it |
|---|---|---|---|---|
| **Site macros** (Kayra `web_macros.py`, 5,139 lines) | hand-written selectors/labels | very fast, deterministic, no model | break when markup changes; no recovery; maintenance (~265 functions) **[doc]** | Kayra |
| **Generic agent, DOM list** (Auren/OBU numbered elements) | ≤150 visible interactive elements | works on any site; accurate in your tests **[doc]** | cloud tokens per step; 150-element cap; no site knowledge **[doc]** | Auren |
| **Accessibility-tree agent** (Playwright MCP style) | AX tree | compact, semantic; "default for most coding agents" **[web]** | launches its own browser unless attached; tree gaps on canvas apps **[doc 24]** | Playwright MCP |
| **Chrome DevTools MCP** | CDP in a signed-in session | attaches to your real session (with consent dialog) **[web/doc]** | debugging-oriented; prompt each session **[doc]** | Google/Chrome |
| **Browser Use** | DOM + screenshots, full agent loop | autonomous | per-step cost, slow **[web]** | OSS |
| **Stagehand** | `act/observe/extract`, cached actions replay without LLM, self-heal **[doc 24]** | hybrid like Kayra recipes | model-dependent first run | Browserbase |
| **Vision-only** (screenshots + coordinates) | pixels | any UI incl. canvas/dialogs | imprecise, expensive; dense grids abandoned **[doc 24]** | computer-use products |
| **Jarvis layers** | WebMCP → skills → AX-tree agent → vision | fastest path first, always recovers | most code | — |
Cost evidence: one measured comparison found **~114K tokens via standard MCP vs ~27K via CLI mode** for the same task, and another test reports >10× token differences between tools **[web, single authors]**. No controlled independent reliability ranking exists **[web]** → don't pick a framework from blogs; run your 20–50 task benchmark.

### 12.3 Why other assistants fail at "open the first result" / "share screen"
- **One-shot macros** (Kayra) fail silently when the page differs from the expectation; nothing re-observes. **Pure agents** (Auren-style) succeed but pay a model turn per step. Neither combination of *speed + recovery* exists in either project — Jarvis's escalation ladder is the new part.
- **Cap and truncation effects:** element caps (120/150) hide targets on dense pages **[doc]**.
- **Non-DOM UI:** share pickers, permission prompts, canvas apps need vision or portal-level control — DOM agents can't see them **[doc 24]**.

### 12.4 Best practices adopted
Postconditions + timeouts on every skill · escalate instead of reporting "not found" · versioned element refs (stale snapshot fails safely) · keep only the latest snapshot · bulk actions · recipes replayed by role+name · measure tokens/steps/seconds per task · least-privilege agent modes.

### 12.5 Sources
[Browser agent alternatives (Skyvern)](https://www.skyvern.com/blog/browser-use-alternatives/) · [Stagehand vs Browser Use vs Playwright](https://www.nxcode.io/resources/news/stagehand-vs-browser-use-vs-playwright-ai-browser-automation-2026) · [Web browsing tools for CLI agents](https://kfchou.github.io/agent-web-browsing-tools/) · [Claude Code browser automation options](https://www.heyuan110.com/posts/ai/2026-01-28-claude-code-browser-automation/) · [OSWorld-Verified](https://yutori.com/leaderboards/osworld-verified.md) · [OSWorld-Human](https://arxiv.org/html/2506.16042v1) · [Computer-use agents hit 66 % — what the rest is](https://dev.to/syncsoftai/computer-use-agents-hit-66-on-osworld-the-other-34-is-a-data-problem-ap) · your doc `24-browser-control-comparison-and-research.md`
