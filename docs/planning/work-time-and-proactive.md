# Work-time limit and a proactive Jarvis (plan, 2026-11-26)

**Status:** **built 2026-11-26** as step v1.35 (D183), before v1.34 part 4; log: [updates/v1/v1.35.md](../../updates/v1/v1.35.md).
**Since v1.47 (D325):** the proactive kinds of §5 (greeting, welcome, break, late, failing, system, habit) are
gone; the proactive mind decides what to say ([proactive-jarvis.md §0a](proactive-jarvis.md)). The day watcher
(§3) and the work limit's ladder (§4) are unchanged.
The owner's answers to §9 changed the plan in four places, marked "As built" below: no hard mode and no study
switch (the owner opens study things themselves; Jarvis only offers to put the work tabs away), one limit every
day, the no-cheat rule on, all the kinds, the greeting at the first time at the PC. The `deadline` kind was dropped
(the study reminders and the limit's "next up" cover it), and study profiles are a list (Study, Study 2).

## 1. What the owner asked (2026-11-26)

1. **A work-time limit.** "Work" = council work, which is done in the Chrome **Work** profile. When the day's work
   time passes the limit (3 hours), Jarvis says "Sir, your time is up. Now you have to study.", and says it again
   **every 10 minutes** while the owner keeps working.
   - **WhatsApp does not count**, even though it runs in the Work profile.
   - It is **one limit per day**, and the day restarts at **midnight (00:00)**.
   - Jarvis **may do more than remind** (see §4, the ladder).
   - The limit and everything about it can be **changed from the phone and the web UI** (and by voice).
2. **A proactive Jarvis that works.** The owner expected a Jarvis that "tracks me, understands me, talks to me" like
   the film's Jarvis, and finds it does not.

## 2. What is there today (checked in the code and the config, 2026-11-26)

**Why the proactive part feels missing: it was never built.** v1.25 (D138) built only system alerts. The design
in [localbrain.md §3](../subsystems/localbrain.md) promised Kayra's proactive agent (habits, time of day, context,
breaks, late night, a welcome back, learning what annoys you). The v1.25 note says plainly: "Not built: the scored
habit/temporal proactive suggestions". So what runs now is:

| Part | Where | What it really does |
|---|---|---|
| `routines.proactive` (on in your config) | `actions/routines.py alerts()` | battery ≤ 15 %, disk ≥ 95 %, CPU ≥ 90 °C, once an hour each, fixed sentences. Nothing about you |
| Morning briefing / evening wrap-up | `services/routines.py` | only at `briefing_at` / `wrapup_at`, and **both are blank in your config**, so they never speak by themselves |
| Tone | `orchestrator.tone()` | a hint to Claude when your words sound frustrated or hurried |
| Persona | `brain/claude/prompts.py` | "calm, courteous, a little dry wit … 'sir' now and then": only in answers, never in anything Jarvis says unasked |

Nothing watches what you do on the PC, so Jarvis cannot notice you working for 3 hours, coming back, or staying up
late. The work-time limit needs exactly that watcher, so **both requests are built on one new part: the day watcher.**

Kayra's version is 2,900 lines in two files (`project-kayra/src/kayra/services/proactive_agent.py`,
`intelligence/proactive_presence.py`). Its ideas are kept (kinds of nudges, cooldowns, learning from "not now",
a safe moment to speak, a model only to word a line); its size and scoring formula are not.

**What the watcher can see, measured on this PC:**
- The window in front: `hands/hyprland.active()` (a few ms).
- **Which Chrome profile a window is:** a plain Chrome window is `google-chrome` for every profile, and its title
  has no profile name. But each profile with a window open has its own Open Browser Use socket, and
  `browser/obu.user_tabs()` lists that profile's tabs, most recently used first (measured: 5 ms to list the
  profiles, 3 ms for the tabs). The window's title minus " - Google Chrome" is matched to the profile whose tab has
  that title. Web-app windows say their profile in the class (`chrome-web.whatsapp.com__-Profile_1`).
- Your profiles: Personal (Default), **Work (Profile 1)**, **Study (Profile 2)**, Study 2, and two others.
  So study time can be counted too, and "go study" can open the Study profile.
- **Away from the PC:** there is no idle tool on this PC (no hypridle or swayidle) and none is added. "Away" =
  the screen is locked, or nothing changed for 5 minutes (window, title, pointer position, no Jarvis turn).
  Limit: reading one page for 5 minutes without touching the mouse counts as away until something changes.

## 3. The day watcher (shared by both features)

`jarvis/services/day.py` (about 250 lines), started in `main.py` next to the routines loop.

- Every **30 s**: which window is in front, its kind (`work`, `study`, `other`) and app name; away or not.
  The Chrome lookup runs only when Chrome is in front.
- `work` = a Chrome window of a profile in `worktime.profiles` (["Work"]), **except** sites in `worktime.exclude`
  (["web.whatsapp.com"]): the WhatsApp web-app window, and a WhatsApp tab in a normal Work window (by its url).
- `study` = a window of a profile in `worktime.study_profiles` (["Study", "Study 2"]), or a window of any other
  profile (not Work) whose title has one of `worktime.study_words`: the owner watches most lectures on YouTube in
  Personal (added 2026-11-26 after the first live day), or on a site in `worktime.study_sites` whatever its title
  (F300, D231: a practice site, ChatGPT; "this is for study" adds the site in front). During study mode, what study
  mode counts as study (an app allowed for the session, a document in front) is study here too (F300). Any window
  still `other`, in any app, is judged study or other by Claude Haiku from its app, title and site, once per title
  (F301, D232, `services/study_judge.py`; `worktime.study_judge` turns it off). Also study: a window that would be `other` while media
  plays whose title or channel (MPRIS artist: a YouTube video's channel) has a study word (F201, 2026-11-27: a
  lecture watched together over Meet keeps the call in front); and that window stays study while a call goes on
  (another app on the mic) after the lecture pauses or ends (F253, 2026-11-30). Work stays work whatever plays.
- Time counts only while you are not away. The totals go to `~/.jarvis/data/day/YYYY-MM-DD.json`
  (`{"work": s, "study": s, "apps": {"Code": s, …}, "snoozed": n, "switched": false}`), written once a minute,
  kept 60 days. A new file starts at 00:00, so the limit restarts at midnight. The last 7 of them go out with
  every status and can be asked for by voice (D205, 2026-11-29).
- It publishes a `day` event (the bus), so the web UI and the phone show "Work today: 2 h 10 m of 3 h" live.

## 4. The work-time limit (the ladder)

Each step speaks through `may_speak_unprompted()` (not over a turn, a call or standby: then shown only), shows in
the character's bubble, and goes to the phone's inbox under the bell (D179).

| When (today's work time) | What Jarvis does |
|---|---|
| limit − 15 min | "Sir, fifteen minutes of work time left today." (once) |
| the limit (3 h) | "Sir, your work time is up. Now you have to study." + what is due next from the study tools ("…and your DBMS quiz is on Friday") |
| every 10 min after, **only while a Work window is in front** | the reminder again, a different wording each time (§5) |
| limit + 30 min (`worktime.offer_after_minutes`) | asks: "Shall I put your work tabs away for today?" On yes: **put away** below |
| ~~limit + 60 min, hard mode~~ | **As built: not built** (the owner's answer): Jarvis never closes or opens anything by itself |
| a Work window reopened after the switch | the reminder at once |

**Putting the work away** (as built: `worktime.put_away`, risk `change`, with snapshot and undo):
1. save the Work profile's open tabs (titles and urls) to `~/.jarvis/data/day/work-tabs.json`;
2. close the Work profile's windows (never WhatsApp, never another profile).
Undo, or "reopen my work tabs" later (`worktime.reopen`), opens the saved tabs again in the Work profile. Study is
never opened for you.

**What you can say** (instant rules, no model, in a new `brain/fastpath/day_rules.py`; `rules.py` is at 551 lines):
"how long have I worked today", "how long did I study today", "give me 20 more minutes" (a snooze: +20 min,
at most 2 a day), "set my work limit to 4 hours" (the existing `jarvis.setting` action), "work limit off for
today", "put my work away" (the study switch now).

## 5. The proactive Jarvis

`jarvis/services/proactive.py` (about 350 lines) replaces the alert part of `routines.alerts()`. It reads the day
watcher, the history, timers, the study deadlines, agents and the inbox, and decides each minute whether one thing
is worth saying. Each kind is one small function returning a line or nothing:

| Kind | When | Example |
|---|---|---|
| `worklimit` | §4 | "Sir, your work time is up. Now you have to study." |
| `greeting` | first activity of the day after 05:00 (replaces a fixed briefing time if `routines.briefing_at` = "arrival") | "Good morning, sir. Two deadlines this week; the first is the DBMS quiz on Friday." |
| `welcome` | back after 20+ min away | "Welcome back, sir. Claude Code finished in Jarvis, and the timer went off." |
| `break` | 90 min at the PC without 5 min away | "You've been at it for an hour and a half, sir. A short break would do you good." |
| `late` | active after 01:00 (once a night) | "It's past one, sir. The quiz will still be there in the morning." |
| ~~`deadline`~~ | **As built: not built** (the study reminders and the limit's "next up" cover it) | |
| `failing` | the same action failed 3 times in 10 min | "That's failed three times, sir. Shall I try it another way?" |
| `system` | today's battery, disk and heat checks | "Battery's at 12 percent, sir. I'd plug in." |

**How it stays pleasant (from Kayra, made small):**
- At most one nudge every 15 minutes (except `worklimit` and `system`); each kind has its own cooldown.
- "Not now", "stop that" or "quiet" right after a nudge quiets that kind for the rest of the day. Three of those in a
  week turn the kind off and Jarvis says so ("I'll stop mentioning breaks, sir."). Kept in `~/.jarvis/data/proactive.json`.
- The same wording is never used twice within 6 hours.

**How it sounds like Jarvis:**
- Every kind has 4–6 written lines in the persona's voice (calm, a little dry, "sir"), with the facts filled in.
- `greeting` and `welcome`, which carry several facts, are worded by Haiku with the persona and those facts only
  (one call, a few times a day, your plan). The answer must be at most two sentences with no markdown; if it is not,
  or the brain is resting, the written line is used. Warnings are never sent to a model.
- The evening wrap-up uses the day's totals ("Three hours ten of council work and forty minutes of study today.").

## 6. Settings (the web UI, the phone and voice)

New keys in `config.DEFAULTS`, each with a row in `ipc/settings_schema.py` (so the phone's Advanced list shows them
by itself). **Not** protected: the phone may change them (see question 4).

| Key | Default | Meaning |
|---|---|---|
| `worktime.enabled` | false (you switch it on) | the work-time limit |
| `worktime.limit_minutes` | 180 | the day's work limit |
| `worktime.repeat_minutes` | 10 | how often the reminder repeats |
| `worktime.profiles` | ["Work"] | Chrome profiles that count as work |
| `worktime.exclude` | ["web.whatsapp.com"] | sites that never count |
| `worktime.study_profiles` | ["Study", "Study 2"] | counted as study |
| `worktime.study_words` | ["lecture", "live session", "tutorial", "course", "lesson", "nptel", "practice", "PYQ", "question", "quiz", "assignment", "exam"] | a title with one (or its plural) is study, outside Work (the last six F300) |
| `worktime.study_sites` | [] | every page of these sites is study, outside Work (F300, D231) |
| `worktime.study_judge` | true | Claude judges any window the rules leave as other, by its app and title (F301, D232) |
| `worktime.offer_after_minutes` | 30 | when Jarvis offers the study switch (0 = never) |
| `worktime.study_goal_minutes`, `worktime.study_by`, `worktime.study_push_minutes` | 120, 22:00, 30 | D200 (2026-11-29): the daily study goal and the push while you are behind it ([proactive-jarvis.md](proactive-jarvis.md), `services/study_push.py`) |
| `routines.proactive` | (kept) | now means the whole proactive Jarvis |
| `proactive.kinds` | all of §5 | which kinds may speak |

- **Web UI:** a new **Day** tab in Settings (`Settings.vue`; today the web has no routines settings at all): work
  limit, briefing and wrap-up, speaking up with a switch per kind. A **Today** card on Overview: work, study and
  other as bars, with the limit line.
- **Phone:** a "Work limit" group in the Routines section (`settings_pages.dart`), the kinds as switches in
  "Speaking up", and a line on Home's status card ("Work 2 h 10 m of 3 h").

## 7. Parts, in build order

| Part | Built | Files |
|---|---|---|
| 1. Day watcher | totals, away, Chrome profile, the `day` event; `day.status` action (read) | `services/day.py`, `actions/day.py` (specs), `main.py`, `core/config.py` |
| 2. Work-time limit | the ladder, snooze, the study switch with undo, the rules | `services/day.py`, `actions/day.py`, `brain/fastpath/day_rules.py`, Claude's tool text |
| 3. Proactive Jarvis | the kinds, cooldowns, "not now", lines, Haiku wording | `services/proactive.py`; `services/routines.py` and `actions/routines.py` (alerts move out) |
| 4. Screens | the web Day tab and Today card; the phone's groups and status line | `Settings.vue`, `Home.vue`, `settings_pages.dart`, `home_cards.dart`, `ipc/settings_schema.py` |

Not touched: `services/conversation.py` (597 of 600 lines).

**Tests** (`tests/test_day.py`, `tests/test_proactive.py`, with a fake clock, a fake Hyprland and a fake OBU):
profile matching (Work, Study, the WhatsApp web app and tab excluded), away by lock and by no change, the midnight
restart, each ladder step at its minute, repeats only while Work is in front, snooze limits, the switch and its undo
(fake windows), each kind's trigger and cooldown, "not now" quieting, no repeated wording, a model line that is
too long falls back to the written one, the settings schema rows. App: `flutter test` for the new rows and status line.

**Usertest:** `usertests/day.py`: `--watch` prints what the watcher sees every 30 s (read only); `--today`;
`--nudge <kind>` says one line; `--switch --dry` shows what the study switch would close and open.

**Timings to record:** one watcher tick (expected under 20 ms, Chrome in front), the line said at the limit (no model:
the voice's first words only), a `welcome` worded by Haiku.

## 8. Safety

- Watching changes nothing; it reads the window list and tab titles. Tab titles are kept only in the work-tabs file
  of the study switch, and the day files hold totals and app names only.
- Putting the work away goes through the gate (`worktime.put_away`), with undo; the offer is the gate's own yes-or-no
  question. Only the user changes the safety level.
- Closing is only the Work profile's own windows, found by the same matching; never by process name (AGENTS.md §5).

## 9. Questions for the owner (answered 2026-11-26)

Answers: 1. no hard mode; 2. the same limit every day; 3. yes, no cheating (built: loosening a used-up limit asks
yes or no at every level, the phone needs the fingerprint, "not now" never hushes the limit, two snoozes a day);
4. all the kinds; 5. the greeting at the first time at the PC.


1. **The study switch by itself** (`worktime.hard`): should it be on, or should Jarvis only offer it? (Plan: only offer.)
2. **Weekends:** the same 3 hours every day, or a different limit on Saturday and Sunday?
3. **No cheating:** once the limit is reached, should raising it or switching it off for the day need your
   fingerprint from the phone (or the PC), so a tired moment can't just switch it off?
4. **Which proactive kinds** to start with (all of §5, or a few first)?
5. **The morning greeting:** at your first activity of the day (recommended), or at a fixed time?

## Added later: habits (D186, 2026-11-26)
The owner asked for habit learning after all. The watcher notes, per day, the hour each app (and each Chrome
profile) was first in front (`first` in the day file). An app first opened in the same hour on at least 4 of the
last 14 days, and on at least half of the days it was used, is a habit; when that hour comes and it isn't open yet,
Jarvis says so once that day ("Sir, you usually open WhatsApp around this time."). It is the `habit` kind in
`proactive.kinds` (on by default; Settings → Day, the phone's Speaking up), and "not now" quiets it like the others.
F314 (2026-12-04): hours before 05:00 are neither learnt nor nudged (working past midnight once taught "Claude at
midnight").

