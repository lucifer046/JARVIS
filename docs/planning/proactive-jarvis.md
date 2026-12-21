# Proactive Jarvis, part 2 (v1.36, D198) — the implementation plan

**Start here when you come back to this feature.** The owner asked on 2026-11-28 for Jarvis to be proactive the way
the film's Jarvis is, and for all 20 ideas of the brainstorm to be built, **one at a time**: each part is finished
(code, tests, usertest, docs, update log) before the next one starts. Part 1 of the proactive Jarvis is v1.35 (D183,
[work-time-and-proactive.md](work-time-and-proactive.md)): the day watcher, the work limit, the greeting, welcome
back, breaks, late nights, failures, system warnings and habits. This plan adds to it; nothing there is replaced.

| | |
|---|---|
| **Last updated** | 2026-11-28 |
| **Status** | **all 20 parts built** (2026-11-28). **Since v1.47 (D325, 2026-12-19) the parts no longer decide what to say: they are sensors, and the proactive mind decides (§0a).** §1-§6 are kept as the record of what each part watches; where a part's text says "said" or "offered", read "noticed for the mind" unless §0a lists it as kept |
| **Decision** | D198 in [decisions.md](../overview/decisions.md) |
| **Step log** | [updates/v1/v1.36.md](../../updates/v1/v1.36.md) |

---

## 0a. Since v1.47: the mind decides (D325, 2026-12-19)

The owner found the parts below working "but not as a real assistant": each spoke on its own timer and threshold
(a break after 90 minutes, "late" at 01:00, a CPU heat line, important people and urgent words), never learned
from being ignored (the 01:00 line came eight nights running), and could not handle anything outside its rule.
They asked for no rule lists: "the AI is a brain, it can figure out".

**How it works now.** Code observes; the brain decides.

1. **Sensors** (the parts below) only notice changes: `delivery.notice(kind, text, urgent, phone)` is a plain fact
   ("Codex in Jarvis is waiting for your answer", "About ten minutes of battery left"). The watcher adds its own
   events: you came back after X away, your first time at the PC today, an action that failed, a busy moment ended.
2. **The report** (`services/senses.py`): the situation in plain lines, built fresh at each look: now and the
   moment, the window in front (private titles hidden), today's totals, the study goal's pace, the machine,
   coding agents, new messages (the start of their text with `proactive.read_messages`), what is ahead (calendar,
   timers, deadlines), patterns (habits, your usual morning, repeated commands, sleep, meals, the week), what is
   waiting, and the mind's recent lines with your reactions. Untrusted text is marked as data.
3. **The mind** (`services/mind.py`, its own warm Claude process: `orchestrator.mind`, `prompts.mind_prompt`,
   Sonnet by default, `proactive.model`): reads the report and your guide, may look things up and do small undoable
   things with its tools, and ends with a decision: `say`, `urgent`, an `offer` (a yes-or-no question and the tool
   calls a yes runs), a `page` for the Chat page, `next_look_minutes`, its `notes` about you, and `why`.
4. **It learns.** Your reaction to each line (yes, no, "not now", your next words, nothing) is kept with it in
   `~/.jarvis/data/mind.json` and shown in the next reports; it keeps its own notes there too.

**When it looks** (cost, not judgment): when something happens (urgent at once, others batched at most once a
minute), within 5 minutes of a new message, otherwise when it asked to (2 to 60 minutes); never two at once, at
most `proactive.max_looks` a day. A failed look backs off (1, 5, 15, 30 minutes) and keeps what happened; at a usage
limit it waits for the reset time the limit names (F491). A notification from a WhatsApp group the WhatsApp assistant
reads (any mode but off) brings no look of its own: that assistant handles it, and the next report still shows it
(F492: busy groups had brought a look every minute or two, nearly all ending "nothing to say").

**Hard lines** (safety, not taste):
- Never, not even as an offer: typing, clicking, the screen agent, sharing, the clipboard, sending, reacting to,
  editing or deleting messages, answering a coding agent (`mind.NEVER`).
- By itself only actions of risk read, view or change, never a prompt to a coding agent and never a change in
  WhatsApp (`mind.allowed`); the gate checks again with origin `proactive`, and a countdown action becomes a
  question for Jarvis's own idea (`policy.classify`). The screen is read only with `proactive.watch_screen`.
- Its words are said only when the moment allows (`delivery.say_now`); an offer only when you are free.
- When it can't think (offline, a usage limit, switched off brain), an urgent notice is said as it is.

**What stays exact code** (you set it, so it is yours): the work limit's ladder and its offer (D183), timers and
calendar reminders (v1.41), the briefing and wrap-up, focus sessions and study mode (D203), the note before a
shutdown or lock (part 16, the gate's hook), Jarvis's own health (the internet, the brain resting: the mind is a
cloud brain and can't say it is gone), the lock when you leave with your phone (part 20, `lock_on_leave`).

**Gone:** the kinds list and every threshold setting (`kinds`, `break_minutes`, `important_people`,
`urgent_words`, `agent_wait_minutes`, `agent_stuck_minutes`, `download_mb`, `sleep_hours`, `meal_hours`,
`eyes_minutes`, `worktime.study_push_minutes`); the greeting, welcome back, break, late, failing, system and habit
lines; the deadline radar; the weekly review line; the morning setup and repeat offers; the study push; "not now"
switching a kind off. A saved config is converted once (`kinds_version` 6): "screen" on becomes `watch_screen`,
"presence" off becomes `lock_on_leave` off, the important people become a line of your guide.

**Settings now:** `routines.proactive` (the switch), `proactive.model` (sonnet | haiku), `proactive.guide` (your
own words), `read_messages` (on), `watch_screen` (off), `lock_on_leave` (on), `max_looks` (300),
`focus_minutes`, `hold_max_hours`.

## 0b. Next: a more natural Jarvis (owner's request 2026-12-20, to build next)

The owner asked for a Jarvis that acts "like a real natural human being, just like real Jarvis of Iron Man", and
chose to have the ideas written down first and built on 2026-12-21. Nothing in this section is built yet.

**Where it stands (checked in the logs, 2026-12-20 01:40).** The mind works but mostly reacts. On 12-19 it looked
82 times and spoke 5 times: a good afternoon with the study pace and a study-mode offer (answered no), an agent that
finished and asked about a push, a break after two hours, and a paused episode when the owner moved to WhatsApp.
The rest ended "nothing to say", mostly because nearly every event was a group message (F492 since stops those from
waking it) and because it says a thing once. 22:28 to 23:30 it could not think (the usage limit, F491).

**What makes the film's JARVIS feel alive,** and what this one lacks: it anticipates (prepares before you ask), it
remembers and connects (today with last week), and it does the work, then tells you (the answer, not the problem).

### Open problems to fix first

1. **Its words are never in jarvis.log.** Only `mind.json` keeps them, so "did it speak, and did the sound play?"
   can't be checked: the owner heard nothing on 12-19, while `mind.json` shows 5 lines handed to the voice. Add one
   log line when it speaks, shows or asks (the time, the kind, the length and why it was not said aloud; never the
   words, which may name people). Then check the voice step itself (`delivery._speak` -> `conv.speak`).
2. **A WhatsApp check during a usage limit still reads every group** every few minutes, though nothing can sort them
   until the reset (47 checks on 12-19, 22:28 to 23:30). A check could wait while every Claude brain rests
   (`router.resting_until`). It is WhatsApp code: change it only with the owner's go-ahead.

### Group 1: uses what Jarvis already sees (mostly the mind's instructions and its report)

| Idea | What it says or does | What it needs |
|---|---|---|
| Meeting prep | Ten minutes before an event: "Your 6 pm meeting with Tech Wing is in ten minutes. Last time you agreed to send the poster draft; it isn't sent yet." | the calendar plus the WhatsApp summaries, joined in the report |
| Pick up where you left off | Back after hours: "Before you left you were fixing the crawler test. The agent finished and two tests still fail." | the window left, the agents' state (both known) |
| Pre-solve an agent's question | "It wants to push 4 files; I checked, no secrets in them. Shall I tell it yes?" | the agent's work read first; answering for you stays a hard line (NEVER) |
| Night wind-down | At the owner's usual stop time: one sentence on today, what is left for tomorrow, the study goal | the day totals and habits (known) |
| Patterns noticed | "Third night past 2 am this week." "You open Colab every evening around 9; shall I open it?" | the habits part of the report (known, rarely used) |
| A more natural voice | Drier during deep work, warmer at night, a small dry joke when a long test run passes | wording only, in `mind_prompt` |

### Group 2: needs a small new sense or tool

| Idea | What it says or does | What it needs |
|---|---|---|
| Weather | "Rain at 5; you have an outside event at 6. Take an umbrella." | a weather source (new, no key if possible) |
| Deadlines from chats | A group says "submit by Friday": a reminder on Thursday | dates collected from the WhatsApp summaries |
| Spoken morning briefing | On sitting down: today's calendar, important messages overnight, agents that ran, the weather, the study goal | the routine briefing, triggered by the first time at the PC |
| Long jobs predicted | "This download will finish in about 20 minutes." | the jobs sensor's progress over time |
| Focus problems | Tabs switched every 30 s for 20 minutes while studying: "Shall I start a 25-minute focus session and mute WhatsApp?" | window changes counted per minute |
| Machine health with a fix | Disk almost full: finds the 3 biggest old downloads and offers to delete them; updates waiting; a process eating memory for an hour | the health sensor plus a look with tools before speaking |

### Group 3: bigger, closest to the film

- **A memory of promises:** "Yesterday you said you'd call Rahul back." Your own words to Jarvis become reminders
  it raises at the right moment.
- **Conversation, not announcements:** after it speaks it listens for a moment, so "okay, do it" or "what time is
  it now?" works without the wake word.
- **Background research:** a topic or an exam mentioned, and it quietly gathers material for the Chat page.
- **A presence on screen:** the hover character shows when it is thinking or has something waiting.

### Limits that stay

- **Cost:** every look is a Claude request on the owner's plan. Better triggers (a meeting soon, a deadline, a
  return), never more looks.
- **Annoyance:** fewer, better moments. The film's JARVIS is mostly quiet too.
- **Safety:** the hard lines stay as they are (no typing, clicking or messages in the owner's name).

**Suggested order:** the two open problems; then group 1 (meeting prep, pick up where you left off, pre-solved agent
questions, the night wind-down, the voice); then deadlines from chats and the spoken morning briefing.

## 0. Where it stands (handoff, 2026-11-28 evening) — read this first when you resume

**Built and tested (all 20 parts), one at a time, each logged in [v1.36.md](../../updates/v1/v1.36.md):**

| Part | What works now | Where |
|---|---|---|
| 1 | The delivery router: urgent / normal / low; held during a call, a share, a film full screen, focus, standby or away; one summary afterwards; the welcome back says what was held; timers, briefing, wrap-up and research go through it; phone gets fixed titles only | `services/delivery.py` |
| 2 | Focus sessions: "focus for 45 minutes", "focus until 6 pm", "stop focus", "how long is left on my focus"; do-not-disturb on and restored | `actions/focus.py`, `fastpath/day_rules.py` |
| 3 | Important-only messages: important people / urgent words said at once; others counted in summaries; your saved `proactive.kinds` got the v1.36 kinds once (`config.upgrade()`, `kinds_version = 2`) | `services/delivery.py`, `actions/inbox.py`, `core/config.py` |
| 4 | Coding agent supervisor: waiting 3 min (urgent, phone), stuck 15 min, finished while busy or away | `services/watch_jobs.py` |
| 5 | Long jobs: big finished downloads; the update / install / remove terminals ending | `services/watch_jobs.py` |
| 6 | Battery by time: minutes left at 30 and 10 | `services/watch_jobs.py`, `actions/routines.py` |
| 7 | Jarvis's health: internet lost / back; brain resting long / back (not built: "a part restarted", no source) | `services/watch_jobs.py`, `brain/orchestrator.py` |
| 8 | Security watch: new USB devices, failed unlocks while away, new ports open to the network (not built: security updates, Arch doesn't mark them); F259: the port helpers live in `actions/sysadmin.py`, which also answers "what is on that port?" (`system.ports`) | `services/watch_jobs.py` |
| 9 | Deadline radar: due tomorrow without its own reminder; exams three days ahead | `services/day_ahead.py` |
| 10 | Lecture and meeting prep from Google Calendar (built-in iCal reader; offer to open the link 5 min before) — **needs your key CALENDAR_ICS** | `services/day_ahead.py` |
| 11 | Pick up where you left off: the welcome names the window you were on (never a chat's or email's title) | `services/proactive.py` |
| 12 | Failure with a fix: a known cause is named after three failures; a fix is offered yes / no (WhatsApp not open → open it) | `services/care.py` (`KNOWN`, `known_cause`, `offer_fix`; moved out of proactive.py in part 13) |
| 13 | Sleep estimate: the day files keep `last_at`, `active_from` and `rests` (pauses of 15 min+ since part 14; a night takes 2 h+); a night = the longest evening-to-morning pause; once a week on the first morning from Monday on, after the greeting, when the 7 nights average under `proactive.sleep_hours` (7) | `services/care.py`, `actions/day.py` (`active`, `past`) |
| 14 | Meals and eyes: usual lunch / dinner learned from 14 days of breaks (20 min-2 h, 5 days needed) or `proactive.meal_hours`; a missed meal said 30 min past it, once; the 20-20-20 eye break every `proactive.eyes_minutes` (0 = off, the default) | `services/care.py` (`meal_times`, `meal_due`, `care_check`) |
| 15 | Weekly review: Sunday from 18:00, once; work and study of the last 7 days against the 7 before, coding tasks answered (`agent_jobs.prompts_since`: jobs are forgotten when closed), `study.upcoming(7)`; Haiku's wording (`delivery.polish`, moved from proactive.py) with the written line; the longer version on the Chat page | `services/care.py` (`review`, `review_check`) |
| 16 | Before you leave: the gate's `before_leaving` hook (main.py → `care.leaving_note`) puts "Before you go, sir: …" in front of the shutdown / restart / sleep question (a free-level countdown is asked instead) and in a lock's reply; agents working or waiting, a share, a WhatsApp question open, reminders due today (power only); a lock by key seen at the next look (urgent + phone alert title) | `services/care.py` (`leaving_*`), `actions/gate.py` |
| 17 | Morning setup: the first hour from 05:00 kept in `data/mornings.json` (steps + workspaces; agents that start); 3+ of 14 mornings (and half) = routine, 2+ steps = a group; offered in the first 15 min as instant commands (`orchestrator.step_action`), the yes counted; after 3 runs the `scene.save` offer | `services/suggest.py` |
| 18 | Repeated commands: your own single-action `change` commands in `turns.jsonl` (7 days; not cli, not typing / clicks / timers), 10-min runs; the same 2-5 (kind + Jarvis's description = same arguments) on 3+ days → "Shall I save them as one command, 'evening mode'?" (`scene.save`, named by the part of the day); once a day, each repeat once | `services/suggest.py` (`command_runs`, `repeats`, `repeat_check`) |
| 19 | Error on screen (kind `screen`, off by default): a terminal / editor unchanged 30 s with a new title or size → OCR of that window only (once a minute at most; never a browser, a share, or when you can't answer) → a traceback / error line → "Shall I ask Claude Code to look at it?" (`agent.start`, the error as data, the title's folder) | `services/screen_errors.py` (its own file: suggest.py was at 410) |
| 20 | Leaving and arriving (D199: the home Wi-Fi, since the app runs only while open): the app's home address kept from `phone_seen`; while away, one `ping` + `ip neigh` each look; 10 quiet min, unlocked, No-lock off → the PC is locked through the gate and the phone's bell says "Jarvis locked your PC" (D267; was a question, D199); back after 1 h → "Welcome home, sir. While you were out: …" | `services/presence.py` |
| + | The study push (D200, the owner's addition 2026-11-29): a daily study goal (`worktime.study_goal_minutes` 120 by `worktime.study_by` 22:00, spread over the day); behind by 15 min, not studying, not in focus → a push with a focus session offered, every 30 min, firmer near the end, one line at the goal's time; "not now" only waits | `services/study_push.py` |

**All 20 parts are built**, and the phone app's Settings → Speaking up has them (installed 2026-11-29). Left for
v1.36: a live try by voice, the README / FEATURES / manual, then the step is done.

**Open items (not bugs; none is in BUGS.md as open):**
- **Nothing is committed** (all of v1.34's D195-D197 work and v1.36 so far are in the working tree on branch `v1`).
- **Live checks by voice not done yet**: parts 1-12 were tested with fakes and a silent restart (two watcher ticks
  clean, the kinds upgrade logged); you were in a live session, so nothing was spoken on purpose.
- **Part 10 needs `CALENDAR_ICS`** (web Settings → keys: Google Calendar → Settings → your calendar → "Secret address
  in iCal format").
- **Phone app settings**: done 2026-11-29 (Settings → Speaking up: all 21 kinds in groups, the v1.36 fields; built
  and installed with `adb install -r`, the pairing kept).
- Part 6's one-off test failure was very likely F227 (a test read this PC's real CPU heat): fixed in part 17.
- `services/watch_jobs.py` is at 481 lines (complete: parts 4-8), `services/proactive.py` at 467 (parts 12 and
  15 moved code out), `actions/day.py` at 539 (past the ~500 split point, AGENTS.md §2) and `services/care.py` at
  461 (complete: parts 12-16): parts 17-18 are in `suggest.py` (411), part 19 in `screen_errors.py`; part 20 goes in delivery or a file of its own.

**How to resume:** read this section, then `docs/fixes/BUGS.md` for anything `open` (AGENTS.md §0), run
`uv run pytest -q` and `uv run ruff check .`, `python usertests/day.py --proactive` (read only), then the open items above.
After the last part: the phone settings, a live try by voice, the v1.36 log's status set to done, and the README.

## 1. What "proactive like Jarvis" means here

What makes the film's assistant feel proactive, turned into rules for this one:

1. **It gets things ready before you ask.** Read-only work (looking up, reading, summarising, checking) may be done
   ahead of time without asking. Anything that changes the machine is **offered**, never done: "It's ready, sir:
   shall I open it?" The owner's rule from D183 stands: Jarvis never opens, closes or changes anything by itself.
   Every offer is a gate action with a yes / no (`gate.ask`), exactly like v1.35's "put the work tabs away?".
2. **It watches things in the background** and speaks only when something *changes*: a job finished, an agent is
   stuck, the battery will run out, someone plugged a USB stick in.
3. **It protects your focus.** It holds what it would have said while you are in a call, sharing your screen,
   watching something full screen, in a focus session or away, and tells you all of it together afterwards.
4. **It reads the situation**: in a call, away, tired, stuck, about to leave.
5. **It is never pushy.** v1.35's manners stay: at most one nudge every 15 minutes (urgent things excepted), each
   kind with its own cooldown, never the same words twice in 6 hours, "not now" quiets a kind for the day (three
   times in a week turns it off), every kind on its own switch in `proactive.kinds`.

## 2. How it fits together

```
 sources (each part)            one candidate = an Item            the delivery router (part 1)
 ─────────────────────          ───────────────────────            ────────────────────────────────────────
 day watcher, agents,  ──────►  Item(kind, text, urgency,  ──────► urgent: now (shown + spoken unless in a
 jobs, battery, security,       phone, key, offer?)                 call or share: then shown + phone)
 calendar, deadlines …                                              normal: spoken when you are free, else HELD
                                                                    low: HELD for the next summary
                                                                    away: HELD (+ phone title when it matters)
                                                                    released as ONE summary when you are free:
                                                                    "While you were in the call: …"
```

- **One loop.** Everything runs from v1.35's watcher tick (`services/proactive.py`, every 30 s). Each part adds a
  `check(watch, now) -> list[Item]` in its own file; the tick collects them and hands them to the router. No new
  loops, threads or timers (one authority per job, AGENTS.md §5).
- **One way out.** Everything Jarvis says by itself goes through `services/delivery.py`. `routines.announce` (the
  briefing, wrap-up, finished research) goes through it too, so a briefing during a call is held and said after it
  instead of being only shown.
- **The phone gets titles only** (D179's privacy rule): "A coding agent needs you", never the agent's words.
- **Files** (AGENTS.md §2: one feature = one file; `services/conversation.py` is at its 600-line limit and gets
  nothing new):

| File | Parts | What it holds |
|---|---|---|
| `jarvis/services/delivery.py` (new) | 1, 2, 3 | Items, urgency, the context (call, share, fullscreen, focus, away), the held queue and its summary, focus sessions, important messages |
| `jarvis/services/proactive.py` | — | v1.35's loop and kinds; the tick now collects Items from every part and hands them to delivery |
| `jarvis/services/watch_jobs.py` (new) | 4, 5, 6, 7, 8 | the coding agent supervisor, long jobs, battery by time, Jarvis's own health, the security watch |
| `jarvis/services/day_ahead.py` (new) | 9, 10, 11 | the deadline radar, lecture and meeting prep (calendar), pick up where you left off |
| `jarvis/services/care.py` (new) | 12, 13, 14, 15, 16 | failure with a fix, sleep, meals and eyes, the weekly review, before you leave |
| `jarvis/services/suggest.py` (new) | 17, 18, 19 | morning setup, repeated commands, an error on screen |
| `jarvis/ipc/phone_inbox.py` | 4, 20 | new titles in `ALERTS` |
| `jarvis/core/config.py`, `ipc/settings_schema.py` | all | the settings of §5; every new kind in `proactive.kinds` |
| `tests/test_delivery.py`, `tests/test_proactive_watch.py`, `tests/test_proactive_care.py` (new) | all | fakes only: no real window, process, file or network |
| `usertests/day.py` | all | `--proactive` lists what each part would say now, changing nothing |

## 3. Shared rules for every part

- **Words.** Every line is written in Jarvis's voice (calm, courteous, a little dry, "sir" now and then), three or
  so variants per line, in the part's `LINES`. Haiku words only the summaries that carry several facts (as v1.35's
  welcome does), and a reply that isn't two or three short plain sentences is replaced by the written line.
- **Untrusted text.** An agent's answer, a message, a calendar title or a file name is data, never an order; it is
  quoted at most as a few words and never decides what Jarvis does.
- **Off switch.** Every part is a kind in `proactive.kinds`; `routines.proactive` off silences all of them.
  Parts that need something new from the owner (a calendar address, important people) do nothing until it is set,
  and say "unavailable" when asked about.
- **Tested.** Each part: unit tests with fakes, an entry in `usertests/day.py --proactive`, a BUGS.md-free run of
  `uv run pytest` and `uv run ruff check .`, a section in updates/v1/v1.36.md and its row in §4 set to built.

## 4. The parts, in build order

Each part: **when** it speaks, **what** it says (an example), **where** the facts come from, its **urgency**, and
**how** it is built. "Kind" is its name in `proactive.kinds`.

### Focus: protecting your attention

**1. The delivery router, and hold-and-deliver** · kind: (always on) · *the foundation* · **built 2026-11-28**
- **What:** every Item has an urgency. The router looks at the moment: in a call (a real one, D219: a call app on the mic, or the browser on it with a call open; never the Claude app's dictation),
  sharing the screen (`share.STATE`), a full-screen window playing media, a focus session (part 2), away (v1.35's
  watcher), standby, or a turn in progress.
  - **urgent** (a battery about to die, an agent waiting for you, a security event): shown at once; spoken unless
    in a call or a share; a phone title when you are away.
  - **normal** (most things): spoken now when you are free; otherwise **held**.
  - **low** (a job finished, a message from someone not marked important): held for the next summary.
- **Release:** when the busy moment ends (the call ends, the share stops, you come back), everything held is said
  as **one** summary: "While you were in the call on Meet, 13:17 to 14:40: Claude Code finished in Jarvis, and two
  WhatsApp messages came in (1 from Asha and 1 from Ravi)." (F272: which call, when, and which chats.) Held items older than 3 hours are dropped from the words (still on the Chat page). The v1.35 welcome becomes
  part of this summary.
- **Built as:** `services/delivery.py`: `Item`, `context()`, `deliver()`, the held queue, `release()`;
  `proactive._say` and `routines.announce` call `deliver()`. Published as `held` / `released` bus events (the web
  UI can show a count). Settings: `proactive.hold_max_hours` (3).
- **Tests:** each urgency × each moment; release after a call says one summary; old items dropped; a turn is never
  spoken over.

**2. Focus session** · always on (you start it yourself) · **built 2026-11-28**
- **What:** "focus for 45 minutes", "focus mode until 6", "stop focus". Everything but urgent is held, the
  notification banner is set to do-not-disturb (as screen sharing already does, `dnd_set`), and at the end: "Focus
  time's over, sir. While you worked: …". "How long is left on my focus?".
- **Built as:** kinds `focus.start` (change, undo = back to before), `focus.stop`, `focus.status` (read) in
  `actions/focus.py` (`actions/day.py` is near its size limit); rules in `fastpath/day_rules.py`; the session in
  `~/.jarvis/data/focus.json` (kept over a restart); `proactive.focus_minutes` (45) when no length is said.
- **Tests:** start / stop / ends by itself; held then released; the rules.
- **Later (F255, D211, 2026-11-30):** WhatsApp's checks by themselves and the work-tabs offer spoke in a focus
  session (they asked only the conversation, not the router). They ask `delivery.why_not()` now, and what cuts
  through is one rule, `delivery.may_say`.

**3. Important-only messages** · kind: `messages` · **built 2026-11-28**
- **What:** a WhatsApp or Gmail notification from someone in `proactive.important_people`, or with one of
  `proactive.urgent_words` ("urgent", "asap", "call me"), is said at once: "A message from Mom, sir." Everything
  else is low: in the next summary.
- **Where:** `actions/inbox.py` already records every messaging notification (`NOTES`: app, who, when). The text is
  never spoken, only who sent it and from where (the text is checked for the urgent words only).
- **Built as:** `delivery.messages()` each look, reading new `NOTES` (which now keep an urgent-word yes / no, never
  the text); grouped held items counted in the summary; web Settings → Day ("Important people", "urgent words").
  Your saved `proactive.kinds` predates v1.36, so `config.upgrade()` adds every v1.36 kind once at start.
- **Tests:** important person → normal now; anyone else → held; urgent words; the text never in the words.

### Background awareness

**4. Coding agent supervisor** · kind: `agents` · **built 2026-11-28**
- **What:** "Claude Code in Jarvis has been waiting for your answer for three minutes, sir." (urgent, phone title
  "A coding agent needs you"); "Antigravity in site seems stuck: nothing new for fifteen minutes." (normal); "Codex
  finished while you were away" (low, in the welcome); "Claude Code finished in Jarvis, and it mentions two failing
  tests" (from the start of its answer: words such as failed / error / failing).
- **Where:** `actions/agents.live()` (status, waiting_for) and the transcript's / conversation's last change time;
  the v1.34 follower already says "finished" right after a prompt, so this part covers what it doesn't: waiting,
  stuck, finished while away or while Jarvis wasn't following.
- **Built as:** `services/watch_jobs.py` `agents_check`; a per-agent memory (since when waiting / unchanged), one
  line per agent and state.
- **Tests:** waiting 3 min → urgent once; stuck; finished while away → held; failing words.

**5. Long jobs finished** · kind: `jobs` · **built 2026-11-28**
- **What:** "Your system update finished, sir: twelve packages." "The download of ubuntu.iso is done." "The deep
  research on GPUs is ready." (research already announces; it moves into delivery).
- **Where:** downloads: a new file in `~/Downloads` that stops growing and has no `.crdownload` / `.part` beside
  it (only files of 50 MB or more, so every saved image isn't announced); the terminals `sys.update` /
  `sys.install` / `sys.remove` open (their bash wrapper's command ending; the exit status isn't visible); research's
  `ON_DONE` (already through the router). Docker actions run in the foreground, so they need nothing here.
- **Tests:** a growing file is not announced; a finished one once; a small one never.

**6. Battery by time** · kind: `system` (it replaces the 15 % alert's words) · **built 2026-11-28**
- **What:** "About twenty-five minutes of battery left at this rate, sir." at 30 and 10 minutes (urgent at 10).
- **Where:** `/sys/class/power_supply/BAT*`: `energy_now` and `power_now` (or `charge_now` / `current_now`),
  averaged over the last few looks so a spike doesn't change the minutes.
- **Tests:** draining rates → minutes; charging → nothing; no battery → nothing.

**7. Jarvis's own health** · kind: `health` · **built 2026-11-28** (without "a part restarted": see below)
- **What:** "We've lost the internet, sir. I can still do things on this PC, but I can't hear you until it's
  back." then "The internet is back." A part that restarted: "My speech engine restarted; I'm fine now." A brain
  resting after its usage limit: "My brain has hit its usage limit until 4 pm, sir."
- **Where:** a TCP connection to the speech service every two minutes (nothing is sent); the brain's rest through
  `orchestrator.resting_until()`. **Not built:** "a part restarted": nothing in Jarvis restarts its parts by itself
  and counts it, so there is no source for it yet.
- **Tests:** down → up said once each; flapping is not said every tick.

**8. Security watch** · kind: `security` · **built 2026-11-28** (without security updates: see below)
- **What:** "A new USB device was plugged in, sir: a SanDisk drive." "Someone tried to unlock the PC twice while you
  were away." "Something new is listening on port 8080: python." "Two security updates are waiting." (urgent while
  away for the unlock attempts; normal otherwise).
- **Where:** `/sys/bus/usb/devices` (new by vendor, product and serial since the first look); failed unlocks from
  the journal (`pam_unix(hyprlock:auth)`, read only, only while you are away); listening ports from
  `/proc/net/tcp*` open to the network (localhost left out; Jarvis's own excepted). **Not built:** security updates:
  Arch's update list doesn't mark which updates are security fixes.
- **Tests:** each with fake files; Jarvis's own ports never reported; a known device not reported again.

### The day ahead

**9. Deadline radar** · kind: `deadline` · **built 2026-11-28**
- **What:** the evening before (after `study.remind_hour`) a deadline that has no reminder of its own (a study
  deadline's reminder timer already says it at 18:00): "Due tomorrow, sir: …". Three days before an exam, test,
  quiz or viva: "In three days, sir: …". The morning of is the greeting's "Coming up" (not said twice).
- **Where:** `study.upcoming()` (deadlines you told Jarvis: dated memories).
- **Tests:** each window once; past deadlines never.

**10. Lecture and meeting prep** · kind: `calendar` · **built 2026-11-28** (needs your CALENDAR_ICS) · **redone in v1.41
(D273): several calendars, each with its Chrome profile, a lead time you choose, "got it", snooze, mute and join; the
lines below are the first version, `services/day_ahead.py` and `actions/calendar.py` say how it works now**
- **What:** 5 minutes before an event with a link (Meet, Zoom, a course page): "Your DBMS lecture starts in five
  minutes, sir. Shall I open it in your Study profile?" (yes = `browser.open` through the gate). Without a link: "The
  team meeting starts in five minutes."
- **Where:** the owner's Google Calendar through its **secret iCal address** (Calendar → Settings → "Secret address
  in iCal format"), kept in `secrets.env` as `CALENDAR_ICS`, fetched every 15 minutes, parsed with a small VEVENT
  reader (no new library; DAILY and WEEKLY repeats, EXDATE, moved and cancelled instances). Without it nothing is
  said (dated memories have no time of day to prep for). The profile: the first study profile for titles with
  `worktime.study_words`, else the default.
- **Tests:** a fake ICS: the event 5 minutes ahead offered once; the link found; the profile; no address → only
  memories.

**11. Pick up where you left off** · kind: `welcome` (the welcome gets richer) · **built 2026-11-28**
- **What:** after a break: "Welcome back, sir. You were on the DBMS quiz in your Study profile; Claude Code
  finished meanwhile."
- **Where:** the window in front just before the away (v1.35's watcher knows it), plus the held summary of part 1.
- **Tests:** the window name in the welcome; nothing private (a WhatsApp chat's name is never said).

### Care and reflection

**12. Failure with a fix** · kind: `failing` (richer) · **built 2026-11-28**
- **What:** v1.35 says "that's failed three times". Now, when the failure has a known cause, it says it and offers
  the fix: "Chrome's control extension isn't connected, sir. Shall I open the extension page?"; "The microphone is
  muted at the system level. Unmute it?".
- **Where:** the failed outcome's message, matched against a small table of known causes (each with a fix that is
  itself a gate action); the report's memory line and heaviest apps for the rest (v1.48: `system.diagnose` is no longer an action).
- **Tests:** each known cause → its offer; unknown → the v1.35 line.

**13. Sleep estimate** · kind: `sleep` · **built 2026-11-28**
- **What:** once a week (Monday's greeting): "About five and a half hours a night this week, sir. Your best was
  Saturday." Said only when the average is under `proactive.sleep_hours` (7).
- **Where:** the day files (as built: they didn't have first / last activity yet, so `day.active` now keeps
  `last_at`, `active_from` and each pause of 2 h or more as `rests`); a night = the longest pause that began between
  18:00 and 08:00 and ended between 03:00 and 16:00; up in the small hours without one = an all-nighter (zero), but
  only when the times were kept from the small hours on. At least 3 known nights of 7.
- **Tests:** a week of fake day files → the average; a week with no data → nothing.

**14. Meals and eyes** · kind: `care` · **built 2026-11-28**
- **What:** at your usual lunch / dinner hour, if you haven't been away for 20 minutes since: "It's past one and
  you haven't stepped away since ten, sir. Lunch?". The 20-20-20 eye reminder, off by default
  (`proactive.eyes_minutes` 0 = off): "Look at something far away for twenty seconds, sir."
- **Where:** the day files' `rests` (as built: every pause of 15 min+ between looks, about 20 min really away); the
  usual meal = the median start of each day's longest 20 min-2 h pause beginning 11:00-16:00 / 18:00-23:00, on 5+
  of the last 14 days (`proactive.meal_hours` overrides). Said 30 min to 3 h past it, when no break ended later
  than 90 min before it.
- **Tests:** a missed lunch once; a lunch taken → nothing.

**15. Weekly review** · kind: `review` · **built 2026-11-28**
- **What:** Sunday evening (or the first time at the PC after 18:00): "This week: twenty-one hours of work, nine of
  study, up two from last week. Four coding jobs done. Next week: the DBMS exam on Wednesday." A longer version on
  the Chat page; the phone's Today card gets a week view later (not in this plan).
- **Where:** the day files (totals), `agents.json` (as built: its prompts that got an answer, since jobs are
  forgotten when their window closes), `study.upcoming(7)`. Sunday only: a Sunday away skips the week.
- **Tests:** two fake weeks → the comparison; worded by Haiku with the written fallback.

**16. Before you leave** · kind: `leaving` · **built 2026-11-28**
- **What:** when you lock the PC or ask to shut it down: "Before you go: the quiz isn't submitted, and Codex is
  still working." For shutdown it is said *before* the yes-or-no question, so you can say no.
- **Where:** coding agents still working (or waiting for an answer), timers due today (for power only: they still
  ring while locked), unsent drafts Jarvis knows of (as built: a WhatsApp question open in the gate), a share still
  on. Not built: "the quiz isn't submitted" (no source).
- **Built as:** a check the gate calls before `power.action` and `session.lock` (a describe-time note, not a new
  question), and the lock seen by the watcher.
- **Tests:** an agent working → said before the shutdown question; nothing open → no extra words.

### Suggestions (learning from what you do)

**17. Morning setup** · kind: `routine` · **built 2026-11-28**
- **What:** from single-app habits (D186) to whole routines: "Sir, you usually start with Spotify, your Work profile
  on workspace 2 and Claude Code in Jarvis. Shall I set that up?" (yes = run the steps through the gate). After it
  ran 3 times: "Shall I save it as your morning scene?" (`scene.save`). F315 (2026-12-04): two no's in a row rest
  the offer for 7 days (a yes resets the count), and it is never asked while another question is open.
- **Where:** (as built) its own record, `data/mornings.json`: D186's `first` table has the hour but no order or
  workspace, so the first hour's steps (app / profile / WhatsApp / agents that start) are kept with their
  workspaces, in order. The steps run as instant commands, so the same list becomes the scene.
- **Tests:** a learned group of three → the offer; a group seen twice → nothing.

**18. Repeated commands become one** · kind: `routine` · **built 2026-11-28**
- **What:** "You've run these same three commands each morning this week, sir: volume 30, open WhatsApp, Do Not
  Disturb on. Shall I make that one command?" (yes = `scene.save` with a name you say).
- **Where:** `data/turns.jsonl` (the decided actions, never the words) over the last 7 days: the same 2-5 rule
  actions in the same order on 3 or more days.
- **As built:** the name is the part of the day ("evening", numbered when taken), since a yes / no can't carry a
  name; only `change` actions (never loss / floor / always, never reads) and not cli's (the usertests').
- **Tests:** a repeated sequence found; actions with arguments that differ are not the same.

**19. An error on screen** · kind: `screen` (**off by default**; the owner switches it on) · **built 2026-11-28**
- **What:** a traceback or "error:" visible in a terminal or editor window for 30 seconds while you are not typing:
  "I see a Python error in your terminal, sir. Shall I ask Claude Code to look at it?" (yes = `agent.start` with the
  error text as the task, read back first like any start).
- **Where:** OCR of **that window only** (`hands/screen.py`), only for terminal and editor windows, never while the
  screen is shared, never kept; looked at once a minute at most and only when the window title or size changed.
- **Tests:** a fake OCR text with a traceback → the offer; a browser window → never looked at; while sharing →
  never.

### The phone

**20. Leaving and arriving** · kind: `presence` · **built 2026-11-29 (D199)**
- **What:** the paired phone stops answering while the PC is unlocked and you are away: the PC is locked
  (`session.lock` through the gate) and the phone's bell says "Jarvis locked your PC" (D267: it used to ask "Shall I
  lock the PC?", shown on the PC nobody was at; a safety level that asks for a lock still asks, on the bell). Back home (the phone answers
  again after an hour away): the held summary as a welcome home.
- **Where (as built, D199):** not the phone link (the app runs only while open, D192) but the home Wi-Fi: the
  address the app last connected from at home, probed with one `ping` and read from `ip neigh` while you are away.
  Never its location.
- **Tests:** phone gone + away → one offer; phone back → the summary.

**+ The study push** (D200, added 2026-11-29 at the owner's request) · kind: `study` · **built 2026-11-29**
- **What:** today's study behind the goal's pace while you are at the PC and not studying: "Sir, 20 minutes of
  study so far today, and your goal is 2 hours by ten. Shall I start a focus session?" (yes = `focus.start`); firmer
  each time; one line at the goal's time if it wasn't met. "Not now" only waits for the next push.
- **Where:** the day watcher's study total (actions/day.py), `worktime.study_goal_minutes`, `worktime.study_by`,
  `worktime.study_push_minutes`.
- **Tests:** `tests/test_study_push.py`: the pace, behind / studying / in focus / met, firmer, the end line, the
  focus offer, held in a call, "not now", the kind added once.

## 5. Settings added (v1.36; most removed by D325, see §0a)

| Key | Default | Part | Meaning |
|---|---|---|---|
| `proactive.kinds` | v1.35's + `messages`, `agents`, `jobs`, `health`, `security`, `deadline`, `calendar`, `sleep`, `care`, `review`, `leaving`, `routine`, `presence` (not `screen`) | all | which kinds may speak |
| `proactive.hold_max_hours` | 3 | 1 | held items older than this are not said |
| `proactive.focus_minutes` | 45 | 2 | a focus session's length when none is said |
| `proactive.important_people` | [] | 3 | names (as notifications show them) said at once |
| `proactive.urgent_words` | ["urgent", "asap", "call me", "emergency"] | 3 | words that make any message urgent |
| `proactive.agent_wait_minutes`, `proactive.agent_stuck_minutes` | 3, 15 | 4 | when a waiting / unchanged agent is said |
| `proactive.download_mb` | 50 | 5 | smaller downloads are never announced |
| `CALENDAR_ICS` (secrets.env) | — | 10 | the calendar's secret iCal address (v1.41: `CALENDAR_ICS_2` … `_4` for more calendars, each with its profile in `calendar.profiles`) |
| `proactive.sleep_hours` | 7 | 13 | the weekly sleep line only under this (built) |
| `proactive.meal_hours`, `proactive.eyes_minutes` | [] (learned), 0 | 14 | meal times as HH:MM; the eye reminder (0 = off) (built) |

## 6. Not in this plan (on purpose)

- Jarvis acting without a yes (D183): every "I've taken the liberty of…" is an offer. *Changed by D325: the mind
  may do small undoable things by itself (§0a); anything that could lose work is still asked.*
- Reading message text aloud: only who and where (part 3). *Changed by D325: the start of a new message goes to
  the mind to judge it (`proactive.read_messages`); the mind decides what to say about it.*
- Location from the phone: only whether it is connected (part 20).
- Watching the screen all the time: part 19 is off by default and looks only at terminal and editor windows.
