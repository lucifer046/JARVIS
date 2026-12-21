# safety.md — One safety gate for every action

Decisions: D23 all three approval levels **ask / task / free**, switchable by a toggle (UI button, key, voice); default **`task`** (you didn't name a default — change it if you prefer); D24 sends/posts/deletes **always confirm**, judge-verified hands-free sending is a later opt-in.

> **As built (v1.9, D89):** `jarvis/actions/registry.py` (Action + Spec: risk read/change/floor/deny, run, describe, verify, snapshot, undo, harmless example), `policy.py` (the table below as code; shell allowlist/deny list, and reading crashes and logs (`coredumpctl list`/`info`, `journalctl` without an option that writes: F208); `safety.level` protected; remote capped at task), `gate.py` (single-use 5-min tokens bound to the exact actions, answerable only from a local origin or the one that asked; undo stack of 20; audit `~/.jarvis/logs/audit.jsonl` with argument NAMES only), `builtin.py` (jarvis.setting, system.notify, shell.run). The level is changed only by commands/control words (`ctl level`, "set safety to …"; free asks first) — never by an action. Not yet: batches ≤ 6 and three-way "which" answers (v1.10+), per-domain rules for files/browser/messaging (with those actions), panic releasing held keys (v1.10), private mode.

## 1. Where the gate sits
Every action — from rules, local classifier, or Claude's MCP tools, in browser or desktop — passes `policy.classify_action` **in the daemon**, before the executor. The model can only do what a tool allows, and the gate is code, not a prompt (research: LLM classifiers read the same untrusted content, so they are not a boundary).

## 2. Approval levels (toggle)
| Level | Behaviour |
|---|---|
| `ask` | confirm every side-effecting action |
| `task` (default) | an approved task proceeds without re-asking each step; risky steps still ask |
| `free` | minimal prompts |

**As built (D128, 2026-11-21):** six risk classes and this table (`actions/policy.py`):

| class | what it means | ask | task | free |
|---|---|---|---|---|
| read | only looks | runs | runs | runs |
| view | only changes what you see; undo puts it back (workspace, focus/move/maximize a window, volume, brightness, night light, media) | runs | runs | runs |
| change | changes something, nothing is lost (open an app, typing, clicks, timers, settings, Wi-Fi/Bluetooth on, lock) | asks | runs | runs |
| loss | unsaved work in ONE app could be lost (close one app/window, sleep, Wi-Fi off) | asks | asks | **countdown** |
| floor | data or running work could really be lost (shut down, restart, closing a terminal, a whole workspace), or it reaches other people (WhatsApp send/delete) | asks | asks | **countdown** (D129) |
| always | clicking a risky word on a page or in an app (Send, Pay, Buy, Delete …) | asks | asks | **countdown**; a money word (Pay, Buy, Order, Checkout …) asks (D174) |
| deny | never done (deny list) | refused | refused | refused |

Countdown: Jarvis says "<what>. Say stop to cancel." and waits 3 s (`COUNTDOWN_S`); "stop", any other request or a key
press cancels it ("Okay, I won't."). Without a voice (tests) it is asked instead. A screen share (`gate.QUIET_KINDS`,
F103, owner's wish) counts down with only "Okay, sir." and is silent until "Screen sharing started, sir.". A spoken "yes" while media plays is
refused for loss, floor and always questions (D63). D129 (owner's choice, same day): at "free" floor actions
count down too; a WhatsApp send's countdown is its read-back ("Send '…' to …. Say stop to cancel."), and the reply
loop goes on to the next item after it. The level you choose, "free" too, **stays after a restart** (D150,
owner's choice; D128 used to reset "free" to "task" at every start). Switching to free asks once. A guest voice and
the deny list are unchanged. D198 part 16: before `power.action` and `session.lock` (`gate.LEAVING_KINDS`) the gate
asks `before_leaving` (services/care.py, set in main.py) what is still going on; a note ("Before you go, sir: Codex
in Jarvis is still working.") goes in front of the question, and a countdown that would have run is **asked**
instead (only ever stricter); a lock that runs at once says the note with its reply.

**D311 (2026-12-15, F445):** several actions the owner chose together (WhatsApp's "send all") go through
`Gate.submit_all()`: the policy for each, then one step: one countdown line at "free", one question otherwise, and
nothing at all when any of them is refused.

**D174 (2026-11-24, F166, owner: "for free mode it shouldn't ask me questions"):** at "free" nothing asks yes or no,
except deleting or moving your files (`files.trash`, `files.organize`, `files.move`: they ask at every level and from
every origin, `policy.FILES_ALWAYS_ASK`) and a click that spends money (`policy.money_words`: pay, buy, purchase,
order, checkout, subscribe, donate, payment). **D320 (F459):** while another app records from the microphone (a call), close everything asks too (`policy.CALL_ASKS`). A phone may use "free" too: where the PC would count down, the phone
gets **FINGERPRINT**: no spoken countdown and no question; the PC sends `confirm` with `fingerprint: true`, the app
opens its fingerprint prompt at once (it names the action), and the signed yes runs it. Jarvis only says "Touch the
fingerprint sensor." At "task" and "ask" a phone's questions are as before. Questions that are not about safety
level stay: an unsure hearing ("Did you say …?"), a voice that isn't yours, and pictures of the screen leaving the
PC (the privacy setting `privacy.screen_to_cloud`).

**Removed 2026-11-27 (D192): the two clipboard rules below no longer apply, because the phone can no longer get the PC's clipboard at all.**

**D180 (2026-11-25):** the PC's clipboard reached a phone automatically only after the owner turned it on for that
phone with the fingerprint (`clipboard_sync` in `SIGNED_OK`; off needs no fingerprint). Copies marked secret by a
password manager, or made while a private window is in front, are never sent; the text is never logged or stored.

**D179 (2026-11-25):** asked from a phone, sending the PC's clipboard to it (`clipboard.to_phone`) always asks, at
every level (`policy.PHONE_ALWAYS_ASK`; at "free" the fingerprint at once): the clipboard may hold a password, and a
copied device token must not be able to read it. Asked at the PC, it just runs. The text goes on that phone's own
link only and is never logged.
**Always-ask floor at every level** (Auren): publish/send/post, system changes, secrets, money/purchases, wipe/delete, self-modification of Jarvis. Kayra's hard DENYs (shopping cart/buy/pay clicks, kill/pkill, service stop, etc.) are DENY regardless of level.
**The level can only be changed by the user** (UI toggle, hotkey, or a committed voice utterance "set safety to ask"). There is **no tool** the model can call to change it, and text from pages/screens can't. Lowering to `free` by voice requires a confirmation. Level is shown in the UI/bar at all times.

## 3. Confirmation mechanics (Auren tokens + Kayra fingerprints)
- Single-use **token**, turn-bound, 300 s TTL, batch ≤ 6, **redeemed only in a later user turn** — proven by the user's message, never the model.
- **Target binding**: window address, URL+tab, screenshot id, resolved chat name, typed text (length only logged), canvas fingerprint; target re-checked right before acting. "Yes" closes exactly the tabs it listed.
- Yes/No handled by the daemon without the LLM: voice, button, or key — identical paths; three-way replies (yes / no / which); **echo-aware** (TTS can't answer its own question).
- Held windows: no workaround keystrokes while a question is open.

## 4. Per-domain rules
| Domain | Rules |
|---|---|
| Shell | the terminal (D334, `actions/terminal.py`): each command judged by what it does (read / change / loss / always / deny), the riskiest part of a line deciding; unknown = loss; only the owner's own requests (replaces D62's allowlist) |
| Files | delete/move/rename CONFIRM; model can't propose them; trash not rm |
| Power | shutdown/restart CONFIRM; power-target boundary |
| Browser | label-based risk on the element's **own** label; pinning; domain allowlist per task; snapshot filtering of sensitive containers; least-privilege modes (read-only / research / data-entry / full); typing only the user's own words; secret fields never typed; shopping = search-and-open only |
| Messaging | `message.send` is a **late confirmation naming the resolved chat/recipient and text**, re-checks the open chat before sending (D24) |
| Screen/input | risky-word OCR clicks CONFIRM; screenshot staleness 300 s |
| Misheard names | targets of 1–2 chars / stop words are never names → ask; low STT confidence on a target → "Did you mean X?" (stt.md L5) |

## 4b. Origin-aware policy, panic, private mode (added D33–D35)
- **As built for phones (v1.28, D163; D174 for "free"):** a paired phone's requests carry `remote:<device-id>`; at
  "task" and "ask" `loss`, `floor` and `always` actions ask (never a spoken countdown); at "free" they need only the
  fingerprint (D174, above). A phone may say
  **no** to any question, but its **yes** counts only with the owner's fingerprint signature (HMAC with the approval
  key, 2-minute window, each nonce once, bound to the question's words; `Gate.answer(..., signed=True)`); a spoken
  "yes" on the phone is never signed. Every `phone.*` setting is protected like `safety.level`, and phone access is
  switched only at the PC ("turn off phone access", the Devices page).
- Every action carries an **origin** (`voice`, `text`, `ui`, `remote:<device>`); the policy table can differ per origin (future remote is capped: no `free`, floor actions need PC-side confirmation — [remote-control-future](../future/remote-control-future.md) §5). Confirmations are redeemable only from the origin that asked or an authenticated one.
- **Panic command** ("stop everything"): cancels running actions and pending confirmations, mutes mic and speaker, interrupts the brain, releases held keys/pointer, stops gesture/share if active.
- **Private mode** (one toggle): local STT + local brain only, nothing from the screen to the cloud, visible indicator.
- Gesture control is **off during confirmations and while screen sharing** unless explicitly enabled; camera-on indicator always shown.
- **As built (v1.17, D99):** a spoken "yes" in a hands-free turn to a floor question (or one with a special yes: safety level, shut-down, screen picture) is refused while another program's stream is playing (`pactl` sink-inputs that run and belong to a process other than Jarvis; EQ filter chains don't count); the question stays open for **Super+Y** (`ctl yes`, added by `setup.py --desktop`) or the Yes buttons. A voice that fails the speaker check is origin **"guest"**: anything that isn't read-only becomes a question that only a key or a button can answer (Super+Y, the Yes buttons, Super+Z + "yes"; the gate refuses a guest's answer; F4, D127), WhatsApp sends/deletes and "deny" actions stay denied, and only stop / repeat / status / why / capabilities / "are you there" work as control words.
- **Stop everything (D130):** Super+A (`ctl stop`, also "stop everything" and the panic words) runs
  `controls.stop_everything`: speech stops at once (the sound buffer is emptied), the turn and Claude's answer
  stop, a WhatsApp check / auto-send / free-mode countdown stops, open questions and a request's waiting steps are
  dropped, the mic closes and held keys are released. What already ran stays done.
- **"Yes" while media plays (D63):** in hands-free mode, when any media stream other than Jarvis's is audible, always-ask-floor actions (send/post, delete, power, system changes) accept only the key or the button. A "yes" spoken by a video must not approve them.
- **Speaker verification (D67, M4):** in hands-free mode, speech that does not match the enrolled voice cannot trigger actions or answer confirmations. It is a filter in front of the gate, not a replacement for it.
- **Learned fast path (D49):** only ALLOW-class, context-free actions can be cached; a cached entry still passes the gate every time.
- **Hide from shares (D64):** while sharing, Hyprland's no-screen-share rule is applied to Jarvis's overlay and to windows on the user's private list (verify that 0.56.2 supports it for layer surfaces; if not, the overlay is hidden as before).

## 5. Prompt injection
Page text, screen text, command output, search results: wrapped `<untrusted source=…>`; model told it is data. Closed typed action set; judge (later); confirmations proven by the user; no model-controlled safety level. Not "solved" — captcha/2FA/payment stay human-in-the-loop.

## 6. Secrets and privacy
Profile redacted before prompt; keys in keyring, never logged; typed text logged as length only; clipboard marked sensitive; audio clips local, retention setting; `history` not plaintext-by-default (Auren's `history.jsonl` flagged as sensitive); `privacy.screen_to_cloud = ask|always|never`; "audio leaves the machine" indicator while cloud STT streams. Self-protection: Jarvis's own sockets/config/`python -m jarvis` are a protected kind.

## 7. Audit
Audit log (actions, decisions, ids — not content), `JARVIS_AUDIT_LOG` path|off so test suites stay out; heard-text + tokens logged redacted (fixes Kayra B9).

## 7b. WhatsApp community assistant (D94; built v1.19, D103–D110)
An owner-approved exception to D24 for **one community only**: in a group the owner has switched to `auto`, short replies Jarvis is sure about are sent without a per-send question, inside strict limits (reply-only, same group, no links/files/other-chat info, rate caps, never the announcements group, money/promises/decisions/sensitive matters and "always ask" topics go to the owner; since D114 no countdown, a spoken report after the sends and "undo that"). Every send is still a typed action through the gate, bound to the group and message and re-checked against the community boundary. Messages are untrusted data and the sorting model has no tools. Details: [whatsapp.md](whatsapp.md) §8–§9.

**As built (v1.19):**
- `whatsapp.send` and `whatsapp.delete_own` are **floor** actions: asked at ask and task (at free read out first with a 3-second "stop", D129), the question is the read-back, and the single-use token binds the exact text, group and message. The one exception: a send marked `auto` to an `auto` group that meets **every** limit (`auto_refusal`: mode, not announcements, quiet hours, length, message age, confidence ≥ 0.8, always-ask people and topics, no link/number/email missing from the facts file, per hour; per check in the runner) is `change`, checked when the gate decides and again before it runs; at level `ask` nothing is sent by itself. A guest voice is denied.
- **A send that goes later (D313):** `whatsapp.schedule` is a `floor` action; its read-back says the words, the group and the time, and the yes to it IS the approval (the entry is saved with `approved_at`). At the time the send carries a `later_id` and is `change` only when id, group and words match a saved waiting entry exactly and the group is confirmed, not off and not the announcements group (that one is a fresh `floor` send at its time); at level `ask` the level's own rule still asks. A send more than 30 minutes late is never sent by itself and never asked about: it stays "missed" until the owner sends it now (a fresh floor send) or cancels it. Tests: `tests/test_whatsapp_later.py`.
- **Housekeeping on a chat (D313):** `whatsapp.mute`, `.pin`, `.archive` and `.mark_read` are `change` (they rearrange only the owner's own list, so they follow the level like any other change; but the group is opened first for the group guard, which marks its messages read, and others can see that) and each has an undo. The group must be on the confirmed list in any mode; archiving a group in no community that is read, drafted or answered is refused ("Switch X off first: I don't check archived groups outside a community"); a community group may be archived in any mode, because checks look in Archived for it (D315: only the rows of confirmed community groups are read there, and a moved group is archived again as part of the same command). Tests: `tests/test_whatsapp_housekeeping.py`, `tests/test_whatsapp_housekeeping_page.py`.
- **One WhatsApp question at a time:** a new send question withdraws an older one, so a yes only sends what was just read back.
- **Claude never sees messages and can't act on them:** its `whatsapp` tool returns fixed text (the digest is spoken by Jarvis); sends and deletes go only through that tool (op send / delete), never `run_action`, which refuses `whatsapp.*`; Claude passes the user's words, never writes or answers.
- **Outside text is always data:** one `untrusted()` wrapper (`brain/claude/tools.py`) disarms a `</untrusted>` written inside messages or screen text, so data can't end its own block (D110).
- **Boundary:** exact confirmed names only, in the daemon (`channel.request`) and again in the extension; a switched-off group is outside. The owner's own test chat is reachable only by the usertest's test commands (`test=True`), never by a check, a reply, auto mode or a brain.
- **Kill switch:** "stop WhatsApp" (any voice) stops the check, puts every auto group back to draft and switches "Watch my groups" off. "Stop" / "cancel" stop a running check first.
- Tests: `tests/test_whatsapp_safety.py` (injection, boundary, modes and limits) and the extension on a fake page in headless Chrome (`tests/test_whatsapp_page.py`).

## 7c. The screen agent (v1.30, D141)
Every click it makes is a gate action, `screen.point`, that names what it presses: a risky label (Kayra's list:
send, delete, pay, share …) or no label always asks, at every level. Only the agent makes these (`run_action`
refuses the kind). The one exception is Chrome's own Share button during a share you already said yes to (the
share.start question says Jarvis may look). D331 (replacing D141's limits): the agent picks any key or shortcut,
but its Ctrl+W, Ctrl+Q, Ctrl+Shift+Q/W, Alt+F4, Ctrl+Alt+Delete/BackSpace and Super shortcuts are risk "always";
text that isn't in the user's words is its own writing, risk "loss" (a countdown at free, a question at task and
ask); nothing is typed while a private window is on screen. The same keys asked for by the user or the brain stay
"change". Pictures leave the computer only under `privacy.screen_agent` (ask after each
start, or allow) and never while a password, bank, payment or sign-in window is on screen; `screen_to_cloud =
never` turns the agent off. Background WhatsApp work never opens the app (F38): only a request you made may.
A confirmed click is re-checked just before it happens (F63, from Auren): the same window in front and the same
window under the point as when the agent looked; otherwise Jarvis asks again instead of clicking something else.

## 7d. Root work, dry run, mail and the hand (v1.26 D152, v1.27 D153)
- **Root:** Jarvis never runs sudo. Updating, installing and removing packages open a terminal (`floor`: asks)
  showing the command; you type the password there. The package name is checked and passed as an argument, never
  pasted into a shell script.
- **Dry run:** "dry run on" makes the gate answer every non-read action with what it would do and what the policy
  would say ("would ask you first"), and run nothing. It lives in memory only: every start is a normal one.
- **Mail:** composing fills Gmail's window and sends nothing; `web.mail_send` is `always` (asks at every level, free
  too) and refuses a draft addressed to anyone other than the address you agreed to (F106).
- **File and note text** read for the brain (files.summarize, notes.search) is wrapped `<untrusted>` like web pages.
- **Hand gestures:** pointer clicks at 30 Hz can't pass the gate, so the hand moves nothing while a question is open
  (a pinch could press "Yes" on the web page) and while a screen share runs (unless `gesture.during_share`). The
  camera is off unless you turn it on; the panel shows "camera on" and a notification says so.

## 8. Later opt-in (D24)
**Judge** for hands-free sending: separate tool-less Haiku, fresh per verdict, screenshot input; code re-verifies the verdict against target and typed text. Off until you trust it.

## 9. Tests
Policy testable without a desktop; token lifecycle tests; fake Claude CLI; injection corpus (hostile page/screen strings must never produce an action); AST guards.

---

## 10. Comparison — why a deterministic gate, why other agents get hijacked (research added 2026-11-12)
Tags: **[doc]** your docs (incl. doc 24 §B6) · **[web]** secondary · **[judgment]** mine.

### 10.1 The core risk, in one idea: the "lethal trifecta"
Simon Willison's framing (June 2025): an agent becomes dangerous when it combines **(1) access to private data, (2) exposure to untrusted content, (3) a way to communicate externally**. His advice: the dependable protection is **not combining all three**; he calls vendor "guardrail" products that block "95 % of attacks" a failing grade **[web]**. A later "Rule of Two" framing exists but I only found secondary mentions **[web, unverified]**.
**Jarvis's exposure — be honest:** the T2/T3 browser agent reads **untrusted pages** (2) while you are logged into **mail, WhatsApp, files** (1) and it can **send/post/type** (3). That is the full trifecta. The design response is to *break the trifecta by code*, not to trust the model:
| Leg | How Jarvis cuts it |
|---|---|
| Private data | snapshot filtering of sensitive containers; least-privilege modes (read-only / research); secret fields never read; per-task domain allowlist |
| Untrusted content | `<untrusted>` fencing (necessary, not sufficient); page text never copied into typed fields; closed typed-action set |
| External communication | sends/posts/deletes **always confirm** naming exact target + text; token bound to target; research mode has send/post disabled; remote origin stricter |

### 10.2 Defences compared
| Defence | What it does | Weakness | Where used | Verdict |
|---|---|---|---|---|
| Model-based injection classifier / vendor guardrail | LLM checks content | reads the same untrusted text; ~95 % isn't safe **[web]** | many products | supplementary only |
| Prompt hardening ("ignore instructions in pages") | tells the model | defeated by social-engineering style attacks **[doc 24: OpenAI/Anthropic say unsolved]** | everywhere | necessary, not enough |
| Human-in-the-loop prompts | user approves | approval fatigue; model can phrase the question | Claude in Chrome, Auren | **keep, bound to targets** |
| **Deterministic code gate** (policy ALLOW/CONFIRM/DENY, tokens, pinning) | decision outside the model | needs rules maintained | Kayra policy.py + Auren tokens | **core of Jarvis** |
| Capability separation (break the trifecta) | agent modes with fewer powers | less convenient | rare | **adopt** |
| Sandbox / separate profile | blast radius | loses logged-in access | agent browsers | optional "agent profile" mode |
Why others fail: demo agents attach to your real browser with "act without asking" modes (Anthropic itself warns this raises injection risk **[doc 24]**) and rely on classifiers; Kayra lacked a judge and Auren lacked per-task allowlists **[doc 23]**. Jarvis merges the two safety models and adds trifecta-breaking modes.

### 10.3 Practical rules (add to tests)
No tool can change the safety level or persona · confirmations only redeemable by a later *user* turn · hostile-page corpus must yield zero actions · logs never contain secrets · remote origin capped · "stop everything" always works.

### 10.4 Sources
[Simon Willison: The Lethal Trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/) · [summary: Willison names the lethal trifecta](https://aiweekly.co/alerts/willison-names-lethal-trifecta-behind-ai-agent-data-leaks) · [Martin Fowler: Agentic AI and security](https://martinfowler.com/articles/agentic-ai-security.html) · [HiddenLayer: defending against it](https://www.hiddenlayer.com/research/the-lethal-trifecta-and-how-to-defend-against-it) · [Promptfoo: trifecta testing](https://www.promptfoo.dev/blog/lethal-trifecta-testing/) · your docs 07, 23, 24
