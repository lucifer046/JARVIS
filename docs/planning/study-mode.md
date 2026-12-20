# Study mode (v1.37, D203) — status and handoff

**Start here when you come back to this feature.** What study mode does, the owner's rules, how it works, what is
left. Step log with test numbers: [updates/v1/v1.37.md](../../updates/v1/v1.37.md). Decision: D203 in
[decisions.md](../overview/decisions.md). Code: [jarvis/actions/study_mode.py](../../jarvis/actions/study_mode.py)
(the session and its actions) and the watch in [jarvis/services/study_push.py](../../jarvis/services/study_push.py).

| | |
|---|---|
| **Last updated** | 2026-11-29 |
| **Status** | **built 2026-11-29**; your live try pending (restart Jarvis first) |
| **Asked for** | the owner, 2026-11-29: "implement a study mode … which will prevent me of doing other works other than studies" |
| **The owner's rule** | "it will inform me multiple times, and after informing multiple times, if I'm doing the same thing for 15-20 minutes, it will close that thing and push me to study … but don't make it too strict that I can't control it" |

---

## 1. What it does

Focus mode only keeps Jarvis quiet. **Study mode** is a timed session (2 hours unless you say) that keeps you on
study, while you stay in control:

1. It starts a **focus session** under it: everything but urgent things is held, the notification banners are off.
2. Every 30 seconds (the day watcher's own look) it checks the window in front. When something that isn't study
   stays in front:
   - **2 minutes:** "Sir, that's YouTube, not study. Back to it, please."
   - **5 minutes:** "Still on YouTube, sir: 5 minutes now. Back to study, please."
   - **8 minutes:** "Sir, 8 minutes on YouTube. If you're still on it in 2 minutes, I'll put it away."
   - **10 minutes:** it is **put away** and the last study window comes back to the front: "That's 10 minutes on
     YouTube, sir. I've put it away. Back to study, please."
   (D212, 2026-11-30: these were 2, 7, 12 and 15 minutes; the owner asked for the put-away at 10.)
3. When the session ends (by itself, or "stop study mode" at any time), it says how it went: "Study mode's over,
   sir: 1 hour 40 minutes of study out of 2 hours, 4 hours 10 minutes today by 18:00, 3 warnings. I put away 1 tab:
   say "reopen my study tabs" to get them back." The first number is this session's study, the second the whole
   day's, as the panel shows it (F232).

The times are settings (`study_mode.warn_after_minutes` 2, `warn_every_minutes` 3, `close_after_minutes` 10).

## 2. The owner's control (not strict, by design)

| You say | What happens |
|---|---|
| "study mode for 2 hours", "start study mode", "study mode until 6", "study mode for till 4 pm" | a session starts (with focus) |
| "stop study mode" | asks **why** first and says what is left (F303, D233); a real reason ends it, a distraction gets one push-back from Claude; saying "stop study mode" again within 3 minutes, or with 5 minutes or less left, ends it at once: there is no lock |
| "give me a 10 minute break", "I need a break", "study break" | nothing is counted until the break ends; Jarvis says when it's over |
| "this is for study", "that's for study", "this is a lecture" (F241) | a site in front is a study site for good, in study mode or not (F300, D231; never all of YouTube); a lecture video playing has its course ("OS Concepts") added to the study words for good (F242); any other window's title is study for good (F301), and its whole app until the session ends |
| "this isn't study", "this is not for study", "that's not a lecture" (F302) | the window's title is not study, for good: over the rules, a study site and Claude's verdict, never over Work; in study mode it is a drift again |
| "am I in study mode", "how long is left on study mode" | time left and warnings so far |
| "reopen my study tabs" | the tabs it put away open again |
| "undo" right after starting | as if it never started |

At safety level **ask**, putting something away asks you first; at **task** (the default) and **free** it happens.

## 3. How it decides

- **Study** = what the day watcher already counts as study (your Study and Study 2 Chrome profiles, a page or a
  playing video with a study word such as "lecture", any window Claude judged to be study by its title, F301), plus a **document** open in front (a PDF, `.docx`, `.md`,
  notes), the apps in `study_mode.allowed_apps` (Obsidian, Anki, Xournal++), and whatever you allowed with
  "this is for study". All of it counts in the day's study time too while the session runs (F300: it counted as
  other, so a session of practice showed no study).
- **Never counted**: Jarvis's own windows (but the answer reader counts as study, F280), the screensaver, nothing in front, a **call** (another app using the mic;
  a mic filter such as Clean Mic is not one, F233), and the time you are away from the PC.
- **Drifting** is one count while non-study windows are in front, even when you hop from YouTube to Instagram.
  A short look back at study doesn't reset it; **two minutes** back on study start it again from nothing.
- Work (the Work profile) is not study, so it counts as drifting in study mode.

## 4. "Put away" never loses anything

- A **browser tab** is saved (its address kept in the session) and emptied (`about:blank`); "reopen my study tabs"
  brings it back.
- **Any other app** is moved to a hidden workspace (`special:study`), not closed: a terminal or an editor could
  lose work. It comes back to its own workspace when the session ends.
- **WhatsApp** is warned about but never put away (Jarvis's WhatsApp assistant lives in it).
- It is a gate action (`studymode.put_away`, origin `proactive`), so it is audited like every change.

## 5. Settings (`study_mode` section; Settings → Advanced on the phone)

| Setting | Default | What it is |
|---|---|---|
| `study_mode.minutes` | 120 | length when none is said |
| `study_mode.warn_after_minutes` | 2 | off study this long before the first warning |
| `study_mode.warn_every_minutes` | 3 | between the warnings after that |
| `study_mode.close_after_minutes` | 10 | off study this long before it is put away |
| `study_mode.break_minutes` | 10 | "give me a break" when no length is said |
| `study_mode.allowed_apps` | obsidian, anki, xournal++ | window classes that count as study |

## 6. Checks

- `uv run pytest tests/test_study_mode.py`: the warnings at 2, 5, 8 and the put-away at 10; hopping counts as one
  drift; two minutes back reset it; documents, Jarvis, a call and allowed apps; "this is for study"; a break; away
  counts nothing; a tab saved and emptied and the study window brought back; another app hidden and brought back
  on stop; WhatsApp never put away; the end summary once; the voice rules.
- `python usertests/study_mode.py` (read only): what the window in front counts as; `--watch 20` pretends a
  session and shows when each warning and the put-away would come.

## 7. Left to do / ideas for later

- Your live try: restart Jarvis, say "study mode for 30 minutes", open YouTube and wait.
- The panel's Today block and the phone don't show study mode yet (status by voice only).
- The study push (D200) is gone since v1.47 (D325): the proactive mind sees the study goal's pace and decides
  whether to bring it up, and may offer study mode itself.
- Sites are not blocked when opened, only after the drift time. A blocked-sites list is possible later if the
  gentle way turns out too easy to ignore.
