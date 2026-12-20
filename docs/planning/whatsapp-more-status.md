# WhatsApp "more chats, more actions, more control": where the work stands (v1.46)

The status of the plan in [whatsapp-more.md](whatsapp-more.md), last updated 2026-12-17 (fixes F447 to F460 and Join in, D319). Read it
first when the work starts again. It says what is built, what is half done, what is left, and the choices made on
the way that the plan itself does not say.

## 1. Where things are

- **Branch:** `feat/whatsapp-more-chats` (from `main`). 31 commits after the plan (`8d227c0`), last one `6625c8c`.
  Everything is committed and the branch is pushed (2026-12-17), including the Task 14 close-out, the final-review
  fixes (§4), the 12-17 fixes F447 to F460 and Join in (D319). Merged into main through pull request #31 the same
  day, after GitHub CI passed (F461 fixed a CI-only test failure).
- **Earlier fix, on its own branch:** F445 ("send all" asked several times at "free") is commit `bec8db0` on
  `fix/whatsapp-send-all-one-ask`. Also not pushed or merged.
- **Tests on the working tree:** `uv run pytest` 2488 passed, 5 skipped; `uv run ruff check .` clean; `python privacy_check.py --all`
  clean. The website build, the web UI build and the phone checks were not touched by the final-review fixes (website
  built in the close-out; web UI and phone passed at Task 13: `flutter analyze` clean, 172 tests).
- **Extension version on the branch:** 0.1.61 (part 15, archived community groups, D315: built, in the working tree; its
  Archived entry, Back button and heading are unprobed, run `python usertests/whatsapp_more.py --probe-archived`). Your running Chrome has whatever was last reloaded. Restarting
  Jarvis does **not** reload the extension: run `python usertests/whatsapp.py --test-reload`.
- **The old stash** (`v1.46 Task 8 partial`) is no longer needed: Task 8 was rebuilt and committed (`105e19d`).

## 2. How the work is run

Each task: an implementer writes it from a brief, then a separate reviewer checks it. Real problems go back to the
implementer, and a short second review checks the fix. Each task ends in its own commit(s).

- Plan: `docs/planning/whatsapp-more.md` (15 tasks, Part A chats, Part B actions, Part C control).
- Working folder (git-ignored): `.superpowers/sdd/whatsapp-more/`. It holds:
  - `progress.md`, the ledger: every task's commits, every ruling, every deferred finding;
  - `task-N-brief.md` and `task-N-report.md` per task;
  - the review diffs.
- `git clean -fdx` would delete that folder. This file keeps what matters from it (§5 and §6).

## 3. Done (built, reviewed, committed)

| Task | What it does | Commits |
|---|---|---|
| 0 Probe | `--probe-kinds` shows, without names, how WhatsApp marks a group and a person. Run on the real page 2026-12-15; signals recorded in `selectors.js` and whatsapp.md §6 | `ca352cd`, `03a57d7`, `3d80f84` |
| 1 Chats model | Several communities plus standalone groups; every confirmed name unique; old one-community files load unchanged (D312) | `c4a3995`, `6218c5a` |
| 2 Group-only guard | Standalone groups are listed through WhatsApp's own "Groups" filter. Every chat the extension opens is checked to be a group, and anything else is closed and refused. Two chats with one name open nothing | `a805598`, `f22b9c3`, `317bcb7` |
| 3 Choosing chats | Settings card: add/remove communities, add other groups, remove groups (asks first). Phone shows groups under each community. Chat-changing commands are owner-only | `5ec90c8`, `017ed5e` |
| 4 Wording | "your chats" instead of "your community's groups"; the digest covers every source | `5b06ed2` |
| 5 Broadcast | One message to several groups in one step; refusals named | `4207223`, `60c99c5` |
| 6 Scheduled sends | One yes when scheduling; sent at the time; a missed one is said once (send now or cancel) (D313) | `70f006d`, `9781bbf` |
| 7 Reactions | A reaction from a short list (👍 ✅ ❤️ 😂 🙏 🎉), asked like a send; auto mode may react to an acknowledgement within every auto limit | `0375e53`, `171df17` |
| 8 Polls | Poll results and "who hasn't answered", read only; member names only for a confirmed group | `105e19d`, `d2bb5a5` |
| 9 Decisions | "What did we decide about X?" searches 90 days of saved decisions; one draft for the same question asked in several groups | `16eb7e8`, `14e2e6f` |
| 10 Housekeeping | Mute, pin, archive and mark read through a chat's row menu, each checked on the row and undone by its opposite | `943c22c` (prep), `ea28f85`, `5776ebd` |
| 11 Media | Voice notes, pictures and small PDFs read in a check, only when you switch it on | `5ac7fba`, `a487357` |
| 12 Per-person rules | Always ask / draft only / skip for a person, on the PC and the phone; a skipped person's @mention of you still reaches you (D314) | `9b6ab20`, `e1da11c` |
| 13 Phone page | The replies waiting and the sends scheduled for later, with Send, Skip and Cancel signed by your fingerprint, on the phone and the web page | `1ed751d` (prep), `fac8d0d`, `6625c8c` |
| 14 Close-out | `updates/v1/v1.46.md`, the usertest sections (`usertests/whatsapp_more.py`), the docs sweep, the stale `ui.md` line, the CHANGELOGs | working tree, not committed |
| Final review fixes | The whole-branch review's three cross-task gaps (I1-I3), the oversized test files (I4), nine minor findings (M1-M9), the cheap deferred items | working tree, not committed (`updates/v1/v1.46.md` "Final review fixes") |

## 4. What is left

1. **The close-out and the final-review fixes are uncommitted, awaiting you.** They are in the working tree on
   `feat/whatsapp-more-chats`: the Task 14 files (`updates/v1/v1.46.md`, `usertests/whatsapp_more.py`,
   `tests/test_whatsapp_usertest.py`, the docs, website and CHANGELOG edits, this file) and the fixes. Review the
   diff, then commit (one or two commits) and decide what to do with the branch (merge, PR or keep). Nothing is
   pushed without you.
2. **Run the real-page checks below**, then fix `selectors.js` where a guess was wrong.

### Checks only you can do, on the real WhatsApp page

Reload the extension first: `python usertests/whatsapp.py --test-reload`.

- **The guard and the Groups filter (Task 2).** Check with:
  - `--groups` (lists each community's groups);
  - the Settings card's "Add a group" (uses WhatsApp's Groups filter).

  Opening a person's chat that has a group's name must be refused.
- **Reactions (Task 7).** The reaction button and picker selectors are a first guess. Open your test chat and run
  `python usertests/whatsapp.py --test-probe`. Its `react` part describes the button and picker (structure only).
  Until the selectors are confirmed, a reaction will most likely stop with "I couldn't find WhatsApp's reaction
  button" and click nothing.
- **Polls and members (Task 8).** The poll card and the group info panel's member list are guesses too (R17):
  `--test-probe` describes them; `--poll` runs the read.
- **Housekeeping and media (Tasks 10, 11).** The chat row menu (English words only) and the way voice notes, pictures
  and documents give their file are guesses marked "NOT yet checked".
- **The same-name check (final review I3).** The guard now counts chats through WhatsApp's search, waiting for the results to settle (1.5 s steady, 9 s at most, else it refuses "I couldn't make sure …"). Check that a
  confirmed group still opens (it must not be refused as "two of your chats are called that"): if the real search draws
  message hits as chat rows, that would wrongly refuse it (fails closed).
- **Archived community groups (part 15, D315).** Built and tested on the fake page; WhatsApp's Archived entry, its
  Back button and heading are guesses. Run `python usertests/whatsapp_more.py --probe-archived` with WhatsApp open and
  send the output; then: Find groups for a community with an archived group lists it marked archived; "check my
  WhatsApp" with news in an archived group reads it and it is still archived; a reply in one leaves it archived.
- **The Settings chats card (Task 3)** has been built but never opened in a browser.

## 5. Choices made during the work (rulings)

The plan is the spec; these settle what it did not, or where it was wrong.

- **R1** Build order 0, 1, 4, 5, 6, 9, 12 first (none needs the real page), then stop for your probe run. Done.
- **R2** Task 9 ran before Task 8, so Task 9 created `services/whatsapp_track.py`; Task 8 adds to it.
- **R3** Task 1's test helpers in the plan were illustrative; the existing fixtures are used.
- **R4** Per-task commits are approved by your choice of "Fresh check per task"; no push, no merge, never
  `--no-verify`.
- **R5** Task 1 kept the old single-community UI working through a stopgap (the last community); Task 3 removed it.
- **R6** A send to an announcements group follows your safety level like any send. Your D174 wins over the plan's
  "asks even at free": at "free" it counts down, it does not ask. A scheduled send to it is a fresh send at its
  time.
- **R7** Scheduled sends: the store and the `whatsapp.schedule` action live in `actions/whatsapp_later.py`, the loop
  in `services/whatsapp_later.py` (the import order forbids actions using services).
- **R8** A scheduled send whose time passed while the PC was off is not sent: it becomes "missed", is said once
  with group, time and words, and you can send it now or cancel it.
- **R9** `services/whatsapp.py` and `services/whatsapp_sort.py` stay at or under 590 lines; past that, a
  self-contained block moves out first. They are at 587 and 583 now.
- **R10** "What did we decide" searches all 90 kept days, not the 30 in the plan's default.
- **R11** A "skip" person's message that @mentions you is kept as "needs you", with no draft.
- **R12** No chat row shows whether it is a group (found by your probe). So:
  - groups are listed through WhatsApp's own "Groups" filter;
  - every opened chat is checked: header labels say "group" and none says "contact", or the subtitle lists
    members, or a new message shows its sender;
  - anything else is refused.
- **R13** Task 2's privacy-related minor findings were fixed at once, not deferred.
- **R14** The reaction UI was never probed. Its selectors are guesses marked "NOT yet checked", a missing part is a
  clear error, and the probe describes it without names or words. **Closed 2026-12-20 (F490):** probed in the test
  chat; four guesses were wrong and are fixed, and reactions pass live.
- **R15** Auto replies and auto reactions share one hourly limit.
- **R16** An acknowledgement carries both a reaction and a short draft. Auto mode reacts; draft mode offers the
  draft.
- **R17** (Task 8) The poll card and the group-info member list follow the same rule as R14.

## 6. Deferred findings

The final review (`.superpowers/sdd/whatsapp-more/final-review-report.md`) sorted them. **Fixed by the final-review
fixes wave:**
- Task 2: a same-named group not drawn in the list (found by search) is caught as a twin (I3).
- Task 6: a crash mid-send leaves "sending" forever (M1); cancelling an asked entry did not withdraw its question
  (I2); `approved()` ignored the time and the reply target (M5); the race between a yes and the loop (M7); a timeout
  after Send marked the entry "missed" and invited a duplicate (M3).
- Task 5: wrong wording with one surviving group (M9).
- Task 9: `share_drafts` moved a "needs you" item into "I can answer", and defeated the ask/skip rules (I1); the
  decisions log was not atomic and a damaged one stopped every check (M2).
- Task 13: the send-draft log said "was sent" for every outcome (M6); the D314 row's text sat in the wrong column (M8).
- Task 14: `cmd_whatsapp_poll` ran while a check owned the page (M4).
- Test files over 600 lines grown by this branch (I4).

**Still deferred** (small; the review judged them safe or cosmetic):
- Task 0: the usertest timeout message may be empty; `header_words` duplicates `header.kind`.
- Task 1: duplicates inside one confirm call are stored twice; community names are compared exactly in confirm/remove
  and by `key()` in add; `_respell` can list a community twice; a hand-edited group may name a community not in the
  list; the migration test does not assert each group's community; `confirm()` trims the name (untested).
- Task 2: `close_chat` checks only the name; a label line on a standalone group's row hides it; the group list is
  refused when every drawn chat is already a group.
- Task 3: no web-path test refuses an unknown community; "Pick a community" is two calls; the owner-only test does
  not use a signed origin; the Settings chats card was never opened in a browser.
- Task 4: the digest "community" check is absence-only; leftover "community" strings.
- Task 5: one survivor skips `set_focus`; no test for overlapping names ("Tech" and "Tech Wing"); `SendLink.request`
  `args` default None.
- Task 6: `due_now` snapshot, wording by `startswith("Sent to")`, a yes after a short `in_minutes` expired loses the
  words, `due_of` TypeError, `orchestrator.due_time` reaches private `_due`, the read-back does not say "replying to",
  a "no" to send-now repeats the missed line, `_question_open` checks only WhatsApp questions.
- Task 7: no undo test through `undo_send`; no quiet-hours or owner-talking tests for reactions; a redrawn button may
  look new to the picker search.
- Task 8: `panel_left_open` ignored; the `optionOf` fallback may read "Room 101" as a count; index/name unchecked in the
  extension's answer; an open info panel could belong to another chat.
- Task 9: a reused item keeps its own language; top-5; missing tests.
- Task 10: `tidyChat` closes a chat the owner had open; undo after an "already" no-op applies the opposite; "8.0 hours";
  English-only row menu words; archive of an unlisted row throws.
- Task 11: an exactly-8 MB file passes the extension and is dropped by the daemon; media selectors may catch an avatar;
  `_read_one` `int(size)` unguarded; `pdf_pages` None for object-stream PDFs; `stopPlaying` pauses every media element
  in the tab; the not-found cache is keyed on the extension's wording.
- Task 12: `whatsapp_sort.py` is at 587 lines (R9 ceiling 590); held notes with an empty sender skip the person rules;
  phone add-person duplicate returns null.
- Task 13: `cancel_later` does not check the count (tiny race); a failed in-flight send after the loop moved drops out
  of the lists; brief index shift, Vue `:key`, phone `_busy`.
- Pre-existing: older test files over 600 lines (F446 in BUGS.md); the layering test scans only `jarvis/`.

**The two owner's-call rulings stand as documented:** opening a group for housekeeping marks it read (Task 10), and
reading a voice note plays it, so its sender sees it played (Task 11).

## 7. To start again tomorrow

1. `git switch feat/whatsapp-more-chats` (it is the current branch now); `git status` shows the uncommitted work.
2. Read this file, then `.superpowers/sdd/whatsapp-more/final-fix-report.md` if it still exists.
3. Review the diff and commit it, then reload the extension and run the real-page checks in §4.
