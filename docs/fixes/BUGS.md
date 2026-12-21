# BUGS.md — open and fixed bugs

> **Public copy (D247):** names, WhatsApp groups, quotes, courses, places and ids here are made up (Rekha Verma,
> Rahul, Tech Wing, Design Team, Press Relations …); the bugs, causes, fixes and tests are the real ones. The owner's
> full record with the real details is `BUGS.private.md`, which stays on their computer and is never committed.

Found by reading `~/.jarvis/logs/jarvis.log`, `audit.jsonl` and `data/turns.jsonl` for 2026-11-17 17:00 to 2026-11-18 14:26 and for 2026-11-19 (F11 to F16 and the "seen again" notes) and 2026-11-20 evening (F26 to F35, from the log of 20:36 to 23:03) (no ERROR lines; all problems were warnings or failed actions logged at INFO). "Likely cause" is a first guess: confirm it in the code before changing anything. Status values: `open`, `fixed`, `deferred`. How to work this file: see [README.md](README.md).

## FROM CI 2026-12-21 (the 0.1.49 merge; F527)

### F527 — The Mac test run failed 6 tests of the terminal and the memory report · fixed 2026-12-21
- **Seen:** GitHub's macOS job for pull request #33 and for main: 6 failed ("…/home: no such program or file", and
  an empty memory line). The Linux jobs were not affected by it.
- **Cause:** on a Mac every test gets a home folder of its own that was never created; the terminal (D334) runs its
  commands in the home folder, so each one failed before it started. The memory line reads Linux's /proc/meminfo.
- **Fix:** the test's home folder is created (tests/conftest.py); the memory-line test is Linux-only. No change to
  Jarvis itself. (`test_mic_in_use_ignores_jarvis` failed once on main's Mac run and passed on the pull request's:
  not caused by this release; watched.) **Test:** reproduced here with a missing HOME, then passing.

## FROM THE OWNER AND THE LOG 2026-12-21 19:08 (replying in a Meet call's chat; F526)

### F526 — Replies in a Meet chat were weak and were not sent until asked twice · fixed 2026-12-21
- **Seen:** in a Meet call, "in the Meet chat write …" was typed word for word with its fillers; "check the Meet chat
  and reply" read the chat and wrote a reply that promised a class for the owner (Ravi had joked "I want to take
  your class", made-up name), then said it couldn't type in a tab it hadn't opened; only "just send that message"
  sent it (by the screen agent).
- **Cause:** the page steps acted only on tabs Jarvis opened; the brain gave up instead of trying the screen agent;
  nothing told it how to write for the owner in a chat.
- **Fix:** D338. browser.use works in the owner's open tab for the request (given back after); the brain tries the
  other way before giving up, writes as the owner without promising anything, and sends when asked to reply; the
  Meet-only chat reader is removed. **Tests:** tests/test_browser_agent.py
  `test_jarvis_works_in_your_meet_tab_and_gives_it_back`, `test_the_brain_can_name_your_tab_and_the_old_call_chat_reader_is_gone`.

## FROM THE OWNER AND THE LOG 2026-12-21 18:41 (a bare "close" and a request cut short; F524, F525)

### F524 — A bare "close" closed the window in front instead of asking what · fixed 2026-12-21
- **Seen:** right after "send me a screenshot" from the phone, the owner said "Close" on the phone. Jarvis set out to
  close the PC's front window (an app the owner was working in); the phone's fingerprint question stopped it.
- **Cause:** a bare "close" matched no rule and went to Claude, which guessed the window in front.
- **Fix:** "close" or "quit" alone (also "close please") is a rule that asks: "Close what? Say the app's name, or
  close this window." **Test:** tests/test_close_apps.py `test_a_bare_close_asks_what_to_close`.

### F525 — A long spoken request lost half its words and gained one never said · fixed 2026-12-21
- **Seen:** a 60-second request from the phone reached Claude as about half of what was said, with "nothing else"
  turned into "Conecting", so the request asked about a "connecting" command that was never said.
- **Cause:** with Groq as the main ear the referee acts on Groq's text whenever the two engines disagree; Groq had
  dropped the second half of the recording, and nothing compared the lengths.
- **Fix:** in English, when AssemblyAI heard 12 words or more and Groq has fewer than 60 % of them, AssemblyAI's
  fuller text is used (Hindi still goes to Groq). **Test:** tests/test_hearing.py
  `test_groq_first_keeps_the_cloud_when_groq_cut_a_long_request_short`.

## FROM THE OWNER AND THE LOG 2026-12-21 17:30 (still too few WhatsApp replies; F523)

### F523 — WhatsApp read groups lower in the list late and left most new messages undecided · fixed 2026-12-21
- **Seen:** "it replies one message in 10-15 minutes". From 12:00 to 17:20, 405 new messages came in 52 reads, the
  sorter decided 86 of them and 9 replies were chosen.
- **Cause:** the 30-second look reads only the chat rows drawn at the top of the list, so a group lower down waited
  for the 5-minute check; the sorter's answer listed only the messages it wanted to act on, and nothing checked that
  every new message was decided.
- **Fix:** D337. The quick look reads news out of sight through WhatsApp's Unread filter (not while you use the tab);
  what an answer leaves out is asked once more; the request gives the group's rhythm and the brief asks for replies in
  threads, reactions where they fit and nothing invented. **Tests:** tests/test_whatsapp_chats_page.py
  `test_the_quick_look_finds_news_lower_in_the_list_through_the_unread_filter`, tests/test_whatsapp_involvement.py.

## FROM THE OWNER 2026-12-21 17:20 (a stray "Working on it"; F522)

### F522 — "Working on it" stayed on screen with no request running · fixed 2026-12-21
- **Seen:** during a call the screens said "Working on it." for minutes; nothing had been asked and no brain was
  running.
- **Cause:** at 17:12 auto mode sent a WhatsApp reply by itself and the send took 8 s. The gate says "Working on it"
  for any action still running after 2.5 s (F49), also for background work nobody waits for, and in a call nothing
  else was said after it, so the line stayed.
- **Fix:** actions from the WhatsApp assistant and from Jarvis's own ideas (`BACKGROUND_ORIGINS`) never say it.
  **Test:** tests/test_conversation_live.py `test_a_slow_action_says_working_on_it_once`.

## FROM THE OWNER AND THE LOG 2026-12-20 to 12-21 (how much WhatsApp takes part, D336; F521)

Found in two days of logs at the owner's request ("it holds back too much"). Fixed in v1.49 the same day.

### F521 — WhatsApp auto mode stayed out of chats it should have answered, and replied minutes late · fixed 2026-12-21
- **Seen:** in group chats in Auto, Rahul's "anyone coming to the Tech Wing meet?" (made-up) and other messages to the
  whole group got nothing; general chat in Join in groups got nothing; replies that did go went 5 to 6 minutes after
  the message. Of the messages the sorter decided in two days, 216 were left as "just information" and 37 answered.
- **Cause:** the sorter's brief told it a reply where none was due is worse than none and that chat between others
  needs nothing, so it leaned to silence; the name rule (F484) held 33 replies by matching words, some again at every
  check; the "you're in that chat" wait was 5 minutes, the quiet wait 60 s and a busy chat 2 minutes.
- **Fix:** D336. Per group Quiet, Normal or Active replaces Join in; the brief asks a reason for every message and
  counts silence where a reply was due as a mistake too; the owner's own answers to what Jarvis left, and the
  replies they deleted, teach it; a second Claude request reads a written reply before it goes by itself instead of
  the name and link rules; 20 s, 1 minute and a 1-minute backstop; "why didn't you reply?" is answered from a record
  of each decision. **Test:** tests/test_whatsapp_involvement.py.

## FROM THE OWNER AND THE LOG 2026-12-21 noon (the WhatsApp answer, D335; F520)

Found in the log of 12-21 12:41 to 12:45 at the owner's request ("what I am trying to say and what it is doing are
two different things"). Fixed in v1.48 the same day.

### F520 — Answers to a WhatsApp message were taken word for word, and a hidden tidy-up changed them · fixed 2026-12-21
- **Seen:** 12-21 12:41 the round-up asked about Asha's question (made-up name) "Shall I write a reply? Say yes, tell
  me what to send, or skip." Then: "frame something according to your own style" was read back as the message
  itself; "No, no, no, don't send this." became the message "Got it, I won't send anything."; a long reply with
  "just reframe it" came back as "Ok sir, … dono ways works" (to a woman, with Hindi the owner hadn't said, grammar
  not fixed); asked "why are you typing ok sir?", Claude said it never wrote that; "frame this yourself and send"
  was cut to one line and read back as "the exact message".
- **Cause:** while the reply loop waited, fixed word lists (`WRITE_IT`, `style_asked`, the skip and stop words)
  decided what the owner's words meant, before Claude saw them; anything they didn't know was "the reply". Every
  reply then went through a second Haiku request ("polish") that rewrote it in the owner's habits from the style
  summary ("greets with sir") and was told to keep the length, so a rewrite was impossible. Claude's own tool was told
  "send exactly their words, never write the message yourself", and never got back the text that was read out.
- **What changed (D335):** in the loop, every answer that isn't a plain yes, no, skip or stop goes to ONE Claude
  request with the message, the chat, what Jarvis proposed, the facts and how the owner texts; Claude answers send
  (the message exactly as it will go: the dictated words, or the owner's content rewritten properly), write (a reply
  from the chat, by compose()), cancel, skip, end or other (the full turn answers it). The polish step and the word
  lists are gone. Claude's op send sends Claude's text as it is (Claude writes a rewrite itself, no title or greeting
  nobody said); the tool result and the snapshot always carry the exact message read out.
- **Test:** `tests/test_whatsapp_meaning.py` (the five live sentences, with made-up names);
  `test_a_request_to_write_it_is_claudes_call_and_compose_writes_it`,
  `test_claude_s_own_text_is_sent_as_it_is_and_its_language_field_is_for_a_written_reply`.

## FROM THE OWNER AND THE LOG 2026-12-21 night (the terminal loop, v1.48, D334; F516 to F519)

Fixed in v1.48 (2026-12-21), before anything else; F516 waits for the owner's answer about the key. The plan:
[terminal-loop.md](../planning/terminal-loop.md). Nothing else changed: every other feature works as before (the
plan's first rule). F517 to F519 were found in the log of 12-21 04:09 and 12:30 while doing it.

### F517 — "What did you say about WhatsApp?" started a new check instead of answering · fixed 2026-12-21
- **Seen:** 12-21 12:28 the round-up offered a deadline ("1 deadline I can remind you about. Shall we go through
  them?"); at 12:31 "what was that WhatsApp thing you just told me?" (made-up words) got "I'm checking WhatsApp now …
  Jarvis will tell you the result by itself".
- **Cause:** what the check said was kept in the brain's snapshot under the check's state, and two quiet checks a
  minute later replaced it with "a check (op check) says it", so the brain started a check.
- **What changed:** what a check said is kept apart for 15 minutes (`whatsapp_said`), with "answer from this, no new
  check"; only a newer spoken result replaces it.
- **Test:** `test_what_a_check_said_outlives_a_quiet_check_after_it`.

### F518 — "Open the control panel on workspace 3" left it where it was · fixed 2026-12-21
- **Seen:** 12-21 04:09: the panel opened on workspace 1; asked to move it, the AI said a web window can't be moved
  between workspaces.
- **Cause:** `ui.open` had no workspace, and Jarvis's own windows are left out of the window tool's list.
- **What changed:** `ui.open` takes `workspace` (a number, or "here" for the one shown): the panel's window is moved
  there once it appears, and that workspace is shown.
- **Test:** `test_the_control_panel_opens_on_the_workspace_asked`.

### F519 — "Click Pair phone in the control panel" blamed an overlay · fixed 2026-12-21
- **Seen:** 12-21 04:10: "the control panel's on-screen overlay blocked the pointer, so I stopped there".
- **Cause:** the screen agent never clicks Jarvis's own windows (on purpose: they include the safety settings), but
  its refusal said only "Jarvis's own overlay", and the Phone section's page name (devices) wasn't known.
- **What changed:** the refusal tells the AI the way that works: open the page with `ui.open` (the phone is
  "devices"; "phone" is accepted too) and ask the user to press the button.
- **Test:** `test_the_control_panel_opens_on_the_workspace_asked`.

### F506 — "Which apps use my memory?" got one process's figure and an offer to check more · fixed 2026-12-21
- **Seen:** 12-21 03:33: "Chrome is using the most memory, at about 4.7 percent", then "Would you like me to run a fuller diagnosis?".
- **Cause:** `hands/system.top_process` reported the single biggest process (one Chrome tab), not each app's total;
  the AI offered a harmless read instead of doing it.
- **What changed (D334):** the `top_memory` and `top_cpu` topics and their instant rule are gone; the question goes
  to the AI, which reads with the terminal (`ps` summed per app, `free -h`, the journal) and says the figures. The AI
  is told to do read-only checks at once, never offer them first.
- **Test:** `test_system_rules` ("what's using my memory" reaches the AI), `test_the_brain_is_taught_the_terminal_loop`.

### F507 — The system check told the AI only two findings · fixed 2026-12-21
- **Seen:** 12-21 03:33, after "yes": "I can't see the per-app breakdown from here".
- **Cause:** `system.diagnose` spoke the two worst findings; the full report stayed on the Diagnostics page.
- **What changed (D334):** `system.diagnose` is no longer an action (nor the routine tool's op diagnose, nor the "why is
  my PC slow" rule); the Diagnostics page keeps `diagnose()`. The AI looks with the terminal instead.
- **Test:** `test_the_diagnosis_puts_the_worst_first_and_survives_a_broken_check` (the action is gone),
  `test_system_rules`.

### F508 — "Except Claude, close the rest" closed nothing · fixed 2026-12-21
- **Seen:** 12-21 03:34: heard as "accept Claude desktop app …"; the reply asked which apps to close and promised to ask again before closing.
- **Cause:** the AI didn't consider the sound-alike, and asked although the safety gate asks when it must.
- **What changed:** the AI's instructions: the words are speech-to-text, take the sound-alike that fits ("accept" ->
  "except"); never ask before a tool (the gate asks); close apps like their X with the apps or window tools (close
  all with Claude kept); force-stop only an app that doesn't respond, never by name.
- **Test:** `test_the_brain_is_taught_the_terminal_loop`.

### F509 — The terminal action is too limited to use · fixed 2026-12-21
- **Seen:** found while tracing F506 to F508: the AI ran `ps` itself and got better data than the tool, but couldn't act on it.
- **Cause:** `shell.run` ran only the read-only list freely; every other command asked even at Free; one command, no
  pipes; 600 characters of output.
- **What changed (D334, actions/terminal.py):** a line may use pipes, && || ; and one > or >>, run as argument lists
  chained by Jarvis (never a shell); each command judged by what it does (read runs, change runs at Free and Task,
  loss is said first at Free, sudo / system folders / downloads always ask, anything unknown is loss); only for the
  owner's own requests (never the mind, WhatsApp, a scheduled send or a guest); 8,000 characters of output, marked
  as data; `cd` holds for the request; no keys in the commands' environment; at most 20 commands or about 3 minutes
  a request, then the AI offers a Claude Code session.
- **Test:** `tests/test_terminal.py`, `test_shell_analysis`, `test_risk_classes`.

### F510 — An app killed for memory, and Jarvis said nothing · fixed 2026-12-21
- **Seen:** 12-21 03:06: systemd-oomd killed the Claude desktop app (14.7 of 15.5 GB used, swap nearly full); the mind's look at 03:07 saw nothing new.
- **Cause:** the mind's report had no memory or swap, and nothing told the mind when an app was killed.
- **What changed:** the report's Machine part has memory, swap and the three heaviest apps (each app's processes
  added up); a new sensor (watch_jobs part 9) reads systemd-oomd's and the kernel's kills from the journal every 30 s
  and notices them as urgent, naming the app; the mind's prompt says what to do with both.
- **Test:** `test_the_report_says_memory_swap_and_the_heaviest_apps`, `test_an_app_killed_for_memory_wakes_the_mind`.

### F511 — No word about the late hour or a long session · fixed 2026-12-21
- **Seen:** 12-21 00:00 to 03:30: 25 looks by the mind, each "late night, nothing new"; the owner was at the PC until 03:30.
- **Cause:** "at the PC" restarted after 5 idle minutes (a video counted as away); today's totals restarted at
  midnight; the mind's prompt leaned to silence; its own note said the owner uses the PC late.
- **What changed:** the report says since when the user has really been on (from the last break of 15 minutes or
  more, across midnight) and their usual time to stop (from the last two weeks' nights); a video playing in a player or
  a browser on an unlocked screen counts as being there; the mind's prompt says health matters (say it once,
  kindly; a no means leave it for the night); the note was removed from the owner's mind notes.
- **Test:** `test_how_long_the_user_has_been_on_crosses_midnight_and_counts_only_real_breaks`,
  `test_a_video_playing_counts_as_being_there`, `test_the_mind_is_told_to_care_and_never_gets_the_terminal`.

### F512 — The PC was locked as if the owner had left with the phone · fixed 2026-12-21
- **Seen:** 12-21 03:25 "left with the phone: locked the PC" while the owner was working; back a minute later.
- **Cause:** one sign was enough: a few still minutes (reading) and a phone that didn't answer the network probe for
  ten minutes (a phone asleep often doesn't), with no check that it had been answering before.
- **What changed:** two signs now: the phone must have really answered a probe within 20 minutes before it went
  quiet; while the owner is at the PC it is probed every 5 minutes, so that is known. A silent phone that wasn't
  answering anyway only leaves a log line ("not locked").
- **Test:** `test_a_phone_that_was_not_answering_anyway_never_locks_the_pc`,
  `test_at_the_pc_or_no_address_known_nothing_is_probed`.

### F513 — A release build's Java process helped trigger a memory kill · fixed 2026-12-21
- **Seen:** 12-21 02:58 to 03:06: the phone-app build's Gradle process (about 3 GB, still 3.2 GB idle afterwards) ran on top of the desktop.
- **Cause:** Flutter's template let Gradle use up to 8 GB (`-Xmx8G`), the Kotlin compiler ran as a second Java, and
  nothing stopped Gradle after the build.
- **What changed:** `mobile/android/gradle.properties` caps Gradle at 3 GB and runs the Kotlin compiler inside it;
  `usertests/phone_app.py --build` stops Gradle when the build ends (failed or not).
- **Test:** `test_release_builds_cap_java_and_sign_with_one_release_key`.

### F514 — One WhatsApp group reads no messages at every check · fixed 2026-12-21
- **Seen:** 12-20 00:34 to 12-21 12:28: "group 13: 0 messages read (0 new)", ten times, each sent to the sorter.
- **Cause:** the group had an unread mark (or a newer list time) but nothing to read (its summaries had expired, and
  the extension found no message); nothing remembered that, so every check read it again and sorted an empty chat.
  Why WhatsApp shows the mark can't be told from the log (a reaction or a deleted message would do it).
- **What changed:** a read that finds no message is not sorted, and the group is not read again until its unread count
  or list time changes (whatsapp_notes.EMPTY); the log says "no message to read".
- **Test:** `test_a_group_that_reads_empty_is_not_sorted_or_read_again_until_it_changes`.

### F515 — The event loop is blocked about 350 ms every 30 s · fixed 2026-12-21
- **Seen:** 12-20 23:58 to 12-21 00:00: "event loop was blocked for 336 to 390 ms" every 30 s (F444 noted shorter stalls).
- **Cause (confirmed):** the mind's 30-second look checked each notification kept (up to a hundred by the evening)
  against the WhatsApp groups, and parsed the WhatsApp settings file (about 3 ms) once per notification.
- **What changed:** the groups are read once per look.
- **Test:** `test_the_whatsapp_settings_are_read_once_per_look`.

### F516 — The phone app's Update button fails with a package conflict · fixed 2026-12-21
- **Seen:** 12-21 after the 0.1.47 release: Update on the app's Home started the install, and Android said the app
  was not installed because the package conflicts with an existing package.
- **Cause:** release APKs were signed with Android's per-computer debug key (`signingConfig = debug`). 0.1.45 was
  signed by the old computer's key (certificate SHA-256 95e9ee59…), 0.1.47 by a new key made during its build
  (b69332ad…); Android only updates an app signed with the same key.
- **What changed so far:** release builds sign with one release key named in the git-ignored
  `mobile/android/key.properties` (a build without it keeps the debug key); `--build` reads the APK's certificate and
  stops when it isn't the recorded release key (`mobile/release-cert.sha256`; `--new-key` records a deliberate
  change); the app checks an update's key before handing it to Android and, when it differs, says what to do
  (uninstall once, install, pair again).
- **Decided at the 0.1.49 release (2026-12-21):** the release key is the one 0.1.47 was signed with (b69332ad…, this
  PC's), recorded in `mobile/release-cert.sha256`, so phones on 0.1.47 update in place; a phone still on 0.1.45
  uninstalls once (the app says so). Was: the owner is asked whether the old computer's
  `~/.android/debug.keystore` survives in a backup (then phones on 0.1.45 update without reinstalling); otherwise a new
  release key is made in `~/.jarvis/config/`.
- **Test:** `test_a_build_signed_with_the_release_key_passes_and_another_key_stops_it`,
  `test_the_certificate_is_read_from_apksigner`, the app's `an update signed with a new key says what to do …`.

## FROM THE OWNER AND THE LOG 2026-12-21 (WhatsApp while busy, and the send limits; D332, D333)

The owner (12-21): Jarvis hadn't told them anything about WhatsApp for two or three hours. The log showed checks ran
the whole time; what failed was telling. The owner: "if I have a meet call … Jarvis will do the things on the back
end, right? So why it stop?" Design change: D332 (being busy changes how Jarvis tells you, not whether it works).
The send limits changed on the owner's request in the same change: D333.

### F502 — During a call, WhatsApp news was held unseen for the whole call · fixed 2026-12-21
- **Seen:** 12-20 22:19 to 00:00: Chrome had the mic with a Meet call tab open ("in a call on Meet"); 23 checks in
  that time found about 20 new messages in three groups, one needing the owner, and every one ended "WhatsApp check
  kept for later (in a call)". Nothing was shown or said, and the round-up would have waited for the hour after.
- **Cause:** the only way a check by itself tells you is speech; in a call it may not speak, so it held everything.
- **What changed:** in a call a check's news is shown in one line on the screens (web UI, the companion's bubble,
  the phone app's chat) in group names and counts only ("WhatsApp: 3 new in Tech Wing; 1 needs you."), nothing on
  screen while Jarvis shares it; something only you can answer sends the phone its fixed title "WhatsApp needs you"
  (title only, D179); the round-up is said by the first check after the call (the periodic loop starts one within
  the minute when the call ends). The web UI's Hud shows "In a call on Meet since 22:19".
- **Test:** `test_news_in_a_call_is_shown_in_names_and_counts_and_said_right_after` and three more
  (test_whatsapp_busy); `test_a_check_held_during_a_call_is_told_to_claude` (test_whatsapp_reply) checks the line.

### F503 — A restart threw away everything held for you · fixed 2026-12-21
- **Seen:** 12-21 00:00, a restart for new code ended the call above; the news held during it was gone, and since
  each group's summary was already saved, "check my WhatsApp" would have said "nothing new". The day's summary held
  during the call (22:30) was lost the same way, and a restart at 01:48 lost one more item.
- **Cause:** WhatsApp's round-up (`HELD`), its lines not said yet (`AWAY`) and the delivery queue lived in memory only.
- **What changed:** all three are saved in `~/.jarvis/data/` (`whatsapp_held.json`, `held-items.json`, private 0600)
  at every change and read again at start (main.py, before anything can check or speak); saved news over a day old
  is not loaded.
- **Test:** `test_held_news_lines_and_send_times_come_back_after_a_restart`,
  `test_a_day_old_or_broken_file_is_not_loaded`, `test_the_delivery_queue_comes_back_after_a_restart`.

### F504 — A restart started the send limits afresh · fixed 2026-12-21
- **Seen:** found while fixing F503: the sends by themselves are counted from today's sends in memory.
- **Cause:** after a restart the hour's count was 0, so a busy hour could send its whole limit twice.
- **What changed:** the last hour's send times are saved with the held news and counted again after a restart.
- **Test:** `test_held_news_lines_and_send_times_come_back_after_a_restart`.

### F505 — Quiet hours stopped the checks, and checks that found nothing left no trace · fixed 2026-12-21
- **Seen:** 12-21 02:00 to 04:00 (the owner's quiet hours) no check ran at all; and the many checks between 00:03 and
  01:48 that found nothing new wrote no line, so the log looked as if Jarvis had stopped checking.
- **Cause:** quiet hours made a check never due; a check with nothing new returned without a word in the log.
- **What changed:** checks run in quiet hours too, in silence: nothing said (a tag included), nothing sent by itself
  (as before), lines kept for later wait until quiet hours end; the round-up after says what came in. A check with
  nothing new logs "check finished (0 groups, N s): nothing new".
- **Test:** `test_a_check_in_quiet_hours_reads_but_says_and_sends_nothing`,
  `test_quiet_hours_no_longer_stop_a_check_from_being_due`, `test_a_check_that_finds_nothing_leaves_a_line_in_the_log`.

## FROM THE OWNER AND THE LOG 2026-12-20 night and 12-21 (browser and screen control; AI-first, D331)

Read from `jarvis.log` and `audit.jsonl` for 2026-12-19 to 12-21 00:45. The owner: "why are the things hard coded?
AI can decide which key should be pressed … I don't want my entire Jarvis to be hard coded." Design change: D331
(the AI decides, code gives abilities, safety and shortcuts). Plan: [ai-first-control.md](../planning/ai-first-control.md).

### F493 — A key its service refused still showed "set" in Settings · fixed 2026-12-21
- **Seen:** 12-19 to 12-21: "Groq Whisper refused (401 … Invalid API Key)" on every voice turn; Settings → API keys
  showed the Groq key as set, and every turn spent a failed request on it.
- **Cause:** the page only learned whether a key was saved, never whether its service took it.
- **What changed:** a 401/403 from Groq or AssemblyAI marks the key not working (`config.key_refused`, kept in
  `~/.jarvis/data/key_health.json`, never the key); a working call or a newly saved key clears it. Saving a key checks
  it with one free request, and each row has a Test button (`check_secret`). The chip says set, not set or not
  working, with the reason under it. Hearing skips Groq for 30 minutes after a refusal (`config.key_resting`).
- **Test:** `test_a_refused_key_shows_as_not_working_rests_and_a_new_key_clears_it`,
  `test_a_key_check_says_not_set_and_refuses_keys_it_cant_check` (test_stt).

### F494 — "Play the first video" tried Chrome's blank New Tab page · fixed 2026-12-21
- **Seen:** 12-21 00:41: "open YouTube in an empty workspace and play the first video" opened YouTube, then failed
  "Chrome internal tab … cannot be claimed"; the same words a few seconds later worked.
- **Cause:** a workspace move makes Chrome open a new window, which showed its New Tab page in front, and "the first
  result" always took the tab in front.
- **What changed:** `browser.result` uses the page Jarvis opened in the last 90 s; else the tab in front, but never
  one of Chrome's own pages (chrome://, about:).
- **Test:** `test_the_first_result_means_the_page_jarvis_just_opened_not_chromes_blank_tab` (test_browser_agent).

### F495 — The Groq key was labelled "backup brain" · fixed 2026-12-21
- **Seen:** Settings → API keys: "Groq (backup brain, v1.14)"; the Groq brain has been paused since D181 and the key
  is used for hearing (Hindi and Hinglish) and WhatsApp voice notes.
- **What changed:** the label says "Groq (hearing: Hindi and Hinglish, WhatsApp voice notes)".
- **Test:** none (a label); seen on the page.

### F496 — "Close the web UI" closed nothing · fixed 2026-12-21
- **Seen:** 12-21 00:42: "the web UI of Jarvis is open on my screen, close it" listed the windows, pressed one key and
  the control panel stayed open.
- **Cause:** Jarvis's own windows are left out of every window list (so nothing closes them by mistake), and there was
  an action to open the control panel but none to close it.
- **What changed:** `ui.close` closes the web UI's windows by their address (never the answer reader) and checks they
  are gone; "close the control panel / web UI / dashboard" is an instant rule; the window list names the control panel
  on its own line.
- **Test:** `test_close_the_control_panel_closes_only_the_web_uis_window_and_checks_it` (test_desktop).

### F497 — "Close YouTube" was said done, and YouTube stayed open · fixed 2026-12-21
- **Seen:** 12-21 00:42: one key press for "close the web UI and YouTube", then "both closed"; YouTube was still
  open. The log showed `input.keys` but not which keys or which window.
- **Cause:** the brain's instructions said to close a tab with Ctrl+W, which reaches whatever window is in front, and a
  key press always comes back "done".
- **What changed:** `browser.close_tab` closes tabs by site or title words in any profile (the user's too; WhatsApp
  Web never), asks which when different pages fit, and checks they are gone. A key press's result and log line name
  the keys and the window in front and say it confirms nothing; the prompt says to report done only from a result
  that shows it. The keyboard and mouse actions moved to actions/screen.py (desktop.py was at its size limit).
- **Test:** `test_close_tab_closes_every_fitting_tab_and_checks_they_are_gone`,
  `test_a_tab_fits_its_site_or_its_title_words_never_a_neighbouring_site` (test_browser_agent).

### F498 — "Search Claude on Twitter" became a Google search of the sentence · fixed 2026-12-21
- **Seen:** 12-21 00:43: Google searched "claude on twitter" instead of X's own search.
- **Cause:** site search knew eleven sites written into the code (and the instant rules twelve); X was not one, so
  the brain fell back to a Google search.
- **What changed (D331):** `web.search` takes any site by its address; it uses a learned search address, or one the
  brain gives (`url` with {q}), or the site's own search box, whose results address it then learns
  (`browser/sites.py`, `~/.jarvis/data/search_patterns.json`); a site with no usable box gets a Google search limited
  to it, and the result says so. The fixed SEARCH and SORT tables and the site-search instant rules are gone. The
  prompt: "search Y on X" means search inside X. The page agent presses any key or shortcut (it knew seven).
- **Test:** `test_a_sites_search_address_is_learned_never_written_by_hand`,
  `test_a_site_named_without_its_address_is_handed_back_to_the_brain`,
  `test_a_search_address_the_brain_gives_is_used_and_remembered` (test_web_skills),
  `test_a_search_on_the_site_in_front_uses_that_tab` (test_screen_agent), `test_a_page_key_can_be_any_key_or_shortcut`
  (test_browser_agent).

### F499 — The screen agent couldn't delete anything · fixed 2026-12-21
- **Seen:** 12-20 22:56: "you wrote the same function twice, fix it": the agent put the cursor on the line, then was
  stuck twice: "I have no way to delete text. The allowed keys are enter, escape, tab, space …".
- **Cause:** D141 let the agent press only eight keys and type only words from the request.
- **What changed (D331):** the agent presses any key or shortcut; its Ctrl+W, Ctrl+Q, Alt+F4, Ctrl+Alt+Delete and
  Super shortcuts always ask (`actions/screen.keys_risk`). Text that isn't in the request is its own writing, marked
  `written`: risk "loss" (a countdown at free, a question at task and ask). Writing tasks get 20 steps and 180 s, and
  the brain may ask for Sonnet from the first look (`hard`). It works the same in any app.
- **Test:** `test_the_agent_presses_any_key_and_a_key_nobody_knows_stops_it_honestly`,
  `test_the_agents_own_writing_and_its_closing_keys_go_through_the_gate` (test_screen_agent).

### F500 — Code typed into an editor went under its starter code · fixed 2026-12-21
- **Seen:** 12-20 22:54: "write the code into the code box": the solution was pasted at line 2 under the editor's
  starter `def`, so the function was there twice.
- **Cause:** typing always went in at the cursor; nothing could select the old text first.
- **What changed:** a `replace` step (select all, then type) for the screen agent, `input.type` with replace=true; the
  agent is told to write the text whole in one step and look once that it is there exactly once.
- **Test:** `test_replace_selects_everything_before_typing` (test_screen_agent).

### F501 — "Submit" not found by its words was the end, and a refused key had the wrong message · fixed 2026-12-21
- **Seen:** 12-20 22:57: "I can't see "Submit" on the screen" from the brain's click by words, though the screen
  agent had clicked the same Submit a minute before.
- **Cause:** the brain's click by words went straight to OCR; the page tree, then the screen agent, were only tried
  for instant-rule clicks. And a key the agent couldn't press was reported as "wanted to type words you didn't say".
- **What changed:** the brain's `screen op click_text` goes page tree → OCR → screen agent (`screen_agent.click`);
  a step the agent can't do is said as it is.
- **Test:** `test_the_agent_presses_any_key_and_a_key_nobody_knows_stops_it_honestly` (test_screen_agent); the
  fallback order is `test_a_click_tries_the_page_then_ocr_then_the_screen_agent`.

## FROM THE OWNER AND THE LOG 2026-12-19 evening (WhatsApp: "it read the chat and skipped it", the wrong name)

Read from `jarvis.log` for 2026-12-15 to 12-19 and the chats Jarvis replied in that day: 369 messages sorted (180
ignore, 99 fyi, 63 needs_you, 4 needs_info, 23 can_answer). The owner: too much waits for them; "Jarvis can reply
till important messages, for the most important one it asks me"; "it had replies already, but didn't send them";
an assistant that acts for them without asking. Design change: D326. The owner is happy with Jarvis's greeting
replies and with a short promise like "we'll cut the text a bit" (looked at, nothing changed).

### F479 — Most messages that needed the owner waited an hour, unsaid, though Jarvis had a reply ready · fixed 2026-12-19
- **Seen:** 12-19 16:34, group 8: a member asked "was that an auto reply?" about Jarvis's reply. It was sorted
  needs_you with a reply written, kept for the hourly round-up and never said (the owner was in full screen, then
  in a call). Reading the chat had marked it read on the phone, so nothing showed as unread. The owner answered it
  themself 17 minutes later. 63 of 369 messages in five days went the same way.
- **Cause (checked):** needs_you covered "a promise, date, time or commitment in the owner's name" as well as money
  and real decisions, so routine council talk waited for the owner; a needs_you item is never sent by itself, even
  with its reply written; and an untagged one is said only in the hourly round-up.
- **What changed (D326):** the sorter rates every item `importance`: most, important or low. Only "most" (money,
  real decisions, discipline and complaints, sensitive or urgent matters, the always-ask topics and people) waits
  for the owner, and it is said at once like a tag (`whatsapp_auto.urgent`). Important and low messages are
  answered by Jarvis: the prompt says a routine yes, an agreed time or a small promise is a reply, and fyi or ignore
  only when no reply makes sense. `parse_sorting` makes a needs_you rated important or low with a reply written a
  can_answer, and a can_answer rated most a needs_you. The auto limits still apply. `decisions_of` moved to
  `whatsapp_notes.py` so `whatsapp_sort.py` stays under 600 lines.
- **Test:** `test_only_the_most_important_waits_for_the_owner`, `test_a_most_important_message_is_said_at_once_and_the_rest_wait`,
  `test_a_needs_you_rated_important_is_sent_by_itself` (test_whatsapp_modes).

### F480 — A reaction that failed in WhatsApp sent nothing, not even the written reply · fixed 2026-12-19
- **Seen:** 12-18 21:28, 12-19 13:51 and 15:24: "I couldn't find that emoji in WhatsApp's reaction picker", and
  no reply went to those messages.
- **Cause (checked):** `whatsapp_auto.run` said the failure and moved on; the item's written reply was only used
  when a limit held the reaction back. Likely cause of the failure itself (not checked on the page): ✅ and 🎉 are
  not in WhatsApp's quick reaction row, and the extension never opens "+". The log didn't say which emoji it was.
- **What changed:** a reaction that fails is followed by the written reply, under the same limits; the log names
  the emoji that failed.
- **Test:** `test_a_failed_reaction_sends_the_written_reply_instead` (test_whatsapp_react).

### F481 — A message Jarvis could answer, with nothing written, was skipped without a log line · fixed 2026-12-19
- **Seen:** 12-19 16:06, group 8: 1 can_answer item, no send, no "kept back" line.
- **Cause (checked):** the sorter leaves the reply empty when unsure, and drops an emoji outside the list;
  `whatsapp_auto.run` skipped such an item without a word.
- **What changed:** it logs "nothing sent to a message Jarvis could answer (no reply was written)".
- **Test:** `test_a_failed_reaction_sends_the_written_reply_instead` (test_whatsapp_react).

### F492 — Busy WhatsApp groups made the proactive mind think every minute or two · fixed 2026-12-20
- **Seen:** 12-19 and 12-20 logs: 82 looks on 12-19 and 19 in the first 35 minutes after midnight; nearly every one
  ended "group messages only, none from priority people; nothing to say". Each look is a Sonnet request on the same
  Claude plan as everything else, and the plan's 5-hour limit ran out at 22:28.
- **Cause:** every desktop notification counts as a new message, and a new message brings a look within 5 minutes.
  WhatsApp's notifications from the busy groups the WhatsApp assistant already reads and answers kept waking it.
- **What changed:** a notification from a WhatsApp group the assistant reads (any mode but off; the name compared the
  way a notification shows it, cut to 40 characters) brings no look of its own (`mind._watched`). The next report
  still shows it. A person's message, or a group set to off, still wakes it. Nothing in the WhatsApp code changed.
- **Test:** `test_a_watched_groups_notification_does_not_wake_it_but_a_persons_does` (test_mind).

### F491 — Claude's new limit message wasn't seen as a limit, so everything retried every minute · fixed 2026-12-20
- **Seen:** 12-19 22:28 to 23:30: the mind failed 7 times and the WhatsApp check 47 times with "You've hit your 5-hour
  limit · resets 11:30pm (Asia/Kolkata)"; each brain was "resting for a minute", then tried again.
- **Cause:** a limit was recognised by the words "usage limit", "rate limit", "limit reached", "quota" or "too many
  requests"; the CLI's newer message has none of them. So it counted as an outage (60 s rest), not a limit.
- **What changed:** `agent.is_limit` also knows the new wording; a limit rests every Claude brain until the reset time
  the message names plus a minute (`router.reset_in`: a time, a date and time, and the zone in brackets; one that only
  just passed, or none readable, is the usual 30 minutes, never a day). The reason stored always says "usage limit",
  which the rest of Jarvis looks for.
- **Test:** `test_the_new_limit_wording_is_a_usage_limit`, `test_a_limit_rests_every_claude_brain_until_the_time_it_names`
  (test_brain).

### F490 — Jarvis could never react to a message · fixed 2026-12-20
- **Seen:** 12-20, the owner: Jarvis never reacts. Every reaction since 12-18 (10) failed with "I couldn't find that
  emoji in WhatsApp's reaction picker"; the kept logs show not one that worked.
- **Cause (checked on the real page in the owner's test chat):** the reaction parts were a guess never checked (R14),
  and four guesses were wrong. The picker draws its emojis as pictures, which were read as text (none matched). Its
  reactions under a message are a `reaction-bubble` button the selectors didn't name (a reaction made was never seen).
  It marks no emoji as chosen, yet every emoji has `aria-pressed="false"`, which was taken as "it marks them". And
  choosing the same emoji again doesn't take a reaction back: that is done from the list the reactions open ("You …
  Click to remove"). Also ✅ and 🎉 are not in WhatsApp's quick picker, so they could never work.
- **What changed (extension 0.1.78):** the picker's emoji is found by its picture; the reactions are read from
  `reaction-bubble`; an emoji that already shows is looked up in the reactions list (the owner's own entry = already
  done, someone else's alone = the owner's is added); a take-back presses the owner's own entry there and nothing else;
  the emoji button gets a pointer-style press. The list is 👍 ❤️ 😂 🙏 (daemon, extension and prompts). The fake page
  now draws reactions the real way, and the reaction tests moved to `tests/test_whatsapp_react_page.py`.
- **Test:** live, `python usertests/whatsapp.py --react-test` passed for 👍 😂 ❤️ 🙏 (react, see it, take it back) in the
  owner's test chat; `test_whatsapp_react_page` (7 tests: add, refuse, take back from the list, join someone else's
  without taking theirs, missing parts, the person guard, the probe).

### F489 — Jarvis never saw an emoji, so its replies had none · fixed 2026-12-19
- **Seen:** 12-19, the owner: "it texts haha, it can use emoji, right?" None of 375 of the owner's own messages kept for
  their style and none of 494 messages saved from 10 busy groups held an emoji; 4 text messages read as empty.
- **Cause (checked):** WhatsApp draws each emoji as a picture (`<img alt="😂">`), and the extension read a message's
  words with innerText, which skips pictures. So Jarvis learned the owner never uses emojis (its replies copy their
  style), and an emoji-only message reached it empty.
- **What changed (extension 0.1.75):** a message's words and its quote are read with each emoji picture put back as its
  emoji (`people.js` withEmoji; a long alt, a photo's description, isn't). Chat names are read as before, so they still
  match the confirmed names; sending was already fine (its check compares letters only). Real page after the fix: 89 of
  508 messages with an emoji (3 of them the owner's), none read as empty.
- **Test:** `test_a_messages_emojis_and_its_quotes_are_read_with_its_line_breaks` (test_whatsapp_page).

### F488 — "I can answer 1 myself", and the owner had to say "go ahead" · fixed 2026-12-19
- **Seen:** 12-19 21:45. Groups added at 21:43 start read only; the digest still counted a ready reply in one as "I can
  answer 1 myself", but a read-only group's replies are neither sent nor offered. The owner: "why do I have to say go
  ahead if it already says it has a reply ready?"
- **What changed:** right after groups are added (the WhatsApp settings page), Jarvis asks once whether to reply in the
  new ones by itself: *Auto* sets them to Auto with the mode command, *Keep read only* leaves them (D328, the owner's
  choice of fix). An announcements group is never asked about. The digest now counts only draft and Auto groups and
  names a read-only group it could answer in ("… but it is set to read only").
- **Test:** `test_new_groups_are_asked_about_once_and_yes_puts_them_in_auto`,
  `test_the_page_asks_after_both_ways_of_adding_groups` (test_whatsapp_chats); the digest part in
  `test_the_digest_says_mentions_first_and_counts_the_rest` (test_whatsapp_flows).

### F487 — "Yeah just go ahead and do reply" didn't send the reply that was offered · fixed 2026-12-19
- **Seen:** 12-19 21:48. After "I have 1 reply ready … Send it, or later?" the owner's answer matched none of the
  exact answers ("yes", "send it", "go ahead"), so it went to Claude, which checked WhatsApp again; nothing was sent.
- **What changed:** a short answer with a yes or a send word in it ("haan bhej do", "go ahead and send it") and no word
  that holds back, asks which, wants a change or names someone else (`whatsapp_words.agrees`) sends the drafts said.
- **Test:** `test_a_natural_go_ahead_sends_the_draft_said`, `test_an_answer_that_holds_back_or_asks_sends_nothing`
  (test_whatsapp_modes).

### F486 — After a check, one group's chat stayed open in WhatsApp · fixed 2026-12-19
- **Seen:** "the chat stayed open" in the log after about 1 read in 5 since 12-17 (8 of 58 reads on 12-17, 27 of 133
  on 12-19). Reproduced on the real page with long reads (100 messages).
- **Cause (checked on the real page):** (1) after a long read WhatsApp puts the cursor in the message box, where Escape
  doesn't close the chat; (2) in one group a bar inside the chat (a line and a Close button) takes every Escape; (3) a
  chat Jarvis couldn't close was open "before" the next read, so it was taken for the owner's and never closed again.
- **What changed (extension 0.1.74, closing.js):** the cursor leaves any typing box before Escape; when Escape doesn't
  close the chat, the chat menu's own "Close chat" does (only that exact item: never Exit group or Clear chat); a chat
  Jarvis left open is closed by its next command. The failure now says what kept it open (structure only), and the
  probe lists windows and the header's buttons (WhatsApp's own short labels, never names). 12 of 12 long reads closed
  on the real page, 4 of 12 stayed open before.
- **Test:** `test_a_chat_closes_with_the_cursor_in_its_box_and_one_left_open_is_closed_next_time`,
  `test_a_chat_escape_cannot_close_is_closed_from_its_menu_and_nothing_else_is_clicked` (test_whatsapp_close_page,
  split from test_whatsapp_page.py for size).

### F485 — A group whose messages you read on the phone is never read by Jarvis · fixed 2026-12-19
- **Seen:** 12-19 21:50, asked by the owner ("is it checking all of my groups?"). All 24 confirmed groups are found by
  every scan, but by their saved summaries one group had a message at 05:06 not read since 12-18 15:39, and another was
  never read at all. (Group numbers are positions: re-confirming a community at 21:43 moved them, so the log's old
  numbers don't match today's.)
- **Cause (checked):** a check reads only groups with an unread badge (`whatsapp.check`: `c["unread"] > 0`). Messages
  that came while the PC was off (no log from 12-18 21:55 to 12-19 morning) and were opened on the phone first show 0
  unread, so Jarvis never reads them: no summary, no reply, no question.
- **What changed:** a check also reads a group with no badge whose last message in the chat list ("05:06",
  "Yesterday", a weekday, a date) is newer than the newest message its saved summaries covered, however old they are
  (`whatsapp_notes.behind`); only the messages after that one count as new (by its id, else its time). Each list time
  is acted on once, so a read that finds nothing new (Jarvis's own reply) isn't repeated every check.
- **Test:** `test_the_chat_lists_time_is_read_in_its_forms`, `test_a_group_opened_on_the_phone_first_is_read_once`
  (test_whatsapp_notes).

### F484 — Jarvis wished the wrong person: "all the best Rahul" to Karan · fixed 2026-12-19
- **Seen:** 12-19 18:39 and 18:55, group 7 (names made up here). Sameer wished Rahul for his exam; Jarvis answered
  Sameer's message with "thanks, all the best rahul". Then Karan wrote "mine is tomorrow too, sir" in reply to Rahul's
  "my exam is tomorrow", and Jarvis answered Karan with "all the best rahul". Rahul: "that's Karan, Jarvis".
- **Cause (checked, from the transcript the model got):** (1) one person, two names: a stranger is a number when they
  write, but WhatsApp's quote shows their name, then their number, then the words; only the first line was taken as
  the author, the number became part of the quoted words, so the line it answered was never found; (2) a linked reply
  said "(replying to [m5]: …)" without m5's author, and an unlinked one put the quoted author's name right after
  another sender's words ("Karan: mine is tomorrow too (replying to Rahul: …)"); (3) nothing said who a message was
  for; (4) one Haiku request at low effort judged it all under a rulebook of about 1,900 words.
- **What changed (D327):** a transcript built by code (`services/whatsapp_transcript.py`): everyone once under a short
  name of their own, a stranger's number joined to their quoted name (kept for the next check), each line "who → to
  whom (the line it answers, with its author) | text"; Sonnet at low effort reads it with a short brief; a reply
  whose "to", or a name of the chat in its words, isn't the author of the message it answers is offered, never sent
  by itself (`whatsapp_sort.misnamed`). Replayed (`usertests/whatsapp_replay.py`): at both moments Sonnet now sends
  no wish to the wrong person.
- **Test:** `test_a_stranger_is_one_person_and_a_reply_to_the_wrong_name_is_held`,
  `test_a_reply_is_linked_to_the_line_it_answers_with_its_author`, `test_sonnet_reads_the_group_and_haiku_steps_in`
  (test_whatsapp_context); `test_a_reply_that_names_the_wrong_person_is_offered_not_sent` (test_whatsapp_modes);
  `test_the_replay_finds_the_moments_and_what_was_answered` (test_whatsapp_usertest).

### F483 — Jarvis said it had a reply ready for an auto group, and didn't send it · fixed 2026-12-19
- **Seen:** 12-19 18:00, the hourly round-up: "WhatsApp: I have 1 reply ready … Send it, or later?" The reply was
  for group 7, an auto group; its send at 18:00:06 had failed ("I can't find that group in WhatsApp", F482).
- **Cause (checked):** a reply that a limit or WhatsApp held back stays in HELD for the round-up, and the round-up
  only offers what it holds: nothing tries the send again, so in an auto group the reply waited for the owner's yes.
- **What changed:** `whatsapp_auto.run` also tries what HELD still has for the auto groups (`with_held`), at every
  check, each item once, and skips a message a reply already went to another way (voice, Claude, the reply loop).
  The auto limits still apply; a reply that still can't go out is offered as before.
- **Test:** `test_a_held_reply_is_tried_again_at_the_next_check` (test_whatsapp_modes).

### F482 — With WhatsApp on another workspace, reads stop at what is drawn and some groups can't be found · partly fixed 2026-12-19, open
- **Seen:** 12-19 17:10, WhatsApp's window on another workspace: asked for 50 messages, groups 6, 8 and 19 gave 10
  to 12; groups 2, 16, 17 and 20 gave "I can't find that group in WhatsApp" on two tries (groups 2 and 16 also
  "no results showed" at 00:02 and not read since). After a reload at 18:00, Jarvis's own check of group 8 and an
  auto send failed the same way.
- **Cause (checked):** with the window on screen, all seven groups read 50 messages each, the four "missing" ones
  too. Hyprland draws nothing for a window that isn't shown, so WhatsApp loads no search results and no older
  messages (F130 knew the list part); the reader takes "nothing new drawn" as the start of the chat.
- **What changed:** a Hyprland window rule keeps the WhatsApp app window drawn when it isn't shown:
  `o.window("^chrome-web\\.whatsapp\\.com.*", { render_unfocused = true })` in `~/.config/hypr/hyprland.lua`
  (the owner's config, not the repository; at most `misc:render_unfocused_fps`, 15 frames a second). README,
  user manual §18 and the website's Help page say how; `whatsapp_window.py`'s note says why.
- **Checked off screen with the rule (18:31, twice, the workspace unchanged during the reads):** finding a group is
  fixed (groups 2 and 20, "can't find" before, read 50 each). Still open: groups 16 and 17 stop at 7 and 11
  messages off screen (50 on screen), so loading older messages still stalls in some chats. Next: see whether the
  rule's frame cap (`misc:render_unfocused_fps`, 15; `hyprctl keyword` doesn't work with the Lua config) or the
  reader's 2.5 s wait for older rows is the limit. No automated test: it is the desktop's drawing.

## FROM THE OWNER AND THE LOG 2026-12-19 night (close everything and shut down)

### F478 — "Close all the apps and shut down my computer" closed the apps but never shut down · fixed 2026-12-19
- **Seen:** the owner: "I asked it to close and shut down, but it didn't shut down". The log, 12-18 15:55 and
  12-19 01:36: the sentence became `windows.close_all`, the countdown ran, the windows closed ("done: ok"), and no
  shutdown followed. On 12-18 it shut down only after the owner said it again and Claude ran `power.action`.
- **Cause (checked):** not a stuck task. The close-all rule (F134) allows up to 8 extra words that end on a word
  like "computer" ("close all apps open on my computer"). "and shut down my computer" also ends on "computer", so
  those words were taken as that tail and the "and shut down" part (`then`) was left empty. "Close all the apps and
  shut down" (no "my computer") worked, which is why it failed only sometimes.
- **What changed:** the extra words may not step over a power word (shut, turn off, power, switch off, restart,
  reboot): `_FILLER` in `brain/fastpath/rules.py`. Test: `test_close_everything_and_shut_down_my_computer_keeps_the_shutdown`.

## FROM THE OWNER AND THE LOG 2026-12-18 evening (WhatsApp: "it's replying, but not to most messages")

Read from `jarvis.log` for 2026-12-18 (about 40 checks): 114 messages sorted (67 ignore, 24 fyi, 17 needs_you,
6 can_answer); Join in looked 22 times and joined 3; 3 messages were sent by themselves all day. Design change: D323.
F474 is from the owner's two screenshots that evening (a poll, and a chat about Jarvis the owner answered).
F475 and F476 are from the owner's next message (ticked groups skipped; let the AI decide). Design change: D324.
F477 is from replaying the messages the owner had answered through the sorter (the owner's request).

### F475 — A group ticked in Settings was never read ("two of your chats are called that") · fixed 2026-12-18
- **Seen:** the owner: "Jarvis is still skipping some of the groups which are already ticked". From the log of
  12-15 to 12-18: 21 of 23 confirmed groups were read; group 22 never was (11 checks: "two of your chats are called
  that", and twice "I can't find that group"). The probe of WhatsApp's search found two chats with exactly its name.
- **Cause (checked):** the owner has two communities, and each has its own group of that name (like "Sports Team"
  in Demo Council and in Core Team). The guard that opens a chat (I3, F447) counted every row with that exact name,
  so the confirmed group was refused at every check. The two groups that were never read in those days (10, 12) read
  fine when tried: they had simply had no new messages.
- **What changed:** Jarvis tells the extension each confirmed group's community (`groupCommunity`). Twin rows
  labelled with ANOTHER community are told apart, in the chat list as drawn and in the search's results: the guard
  counts only the rest, the row clicked is the one with the group's community, and an unread count or time from the
  other community's chat never stands in for the group's. A twin with no community label, or a group whose
  community is not known, is still refused (fail closed). Extension 0.1.73. The search probe now shows, for each row
  with the group's name, how its community labels compare (yes/no and lengths only).
- **Still open (deferred, the owner said to skip this group):** WhatsApp's search finds nothing for this group's name
  (fancy letters with a bullet and a dash; also not by its first two words in plain letters, tried), so it is read
  only while its row is on screen, as it is when it has new messages.
- **Test:** `test_a_twin_in_another_community_no_longer_blocks_the_group` (test_whatsapp_chats_page: both drawn,
  only found by the search, and drawn with a search that finds nothing), the allowed
  list in `test_a_request_goes_out_and_its_answer_comes_back` and `test_find_confirm_and_read_go_through_the_daemon`
  (test_whatsapp, changed).

### F477 — The sorter stayed quiet where the owner would reply ("ok", "haha", a joke back) · fixed 2026-12-18
- **Seen:** after D324, the first live half hour sorted about 20 groups (150+ new messages) with no reply or
  reaction at all. The owner: check where a normal person replies, and tune it from that.
- **Cause (checked):** replayed the 145 messages the owner had answered in a week (their own lines with the message
  they quoted, `mine.jsonl`), one at a time, through the sorter: it answered 23% of those the owner answered lightly.
  Its reasons: a group update or plan ("no reply needed"), a chat someone was having with the owner ("a short
  reaction, ignore"), a shared photo, video or link ("no ask"), health news ("sensitive, needs you"), a bare tag of
  the owner ("needs info"). And in a Join in group, the Join in rule sat among the categories, below the rules about
  who a message is for, so an "@all" hangout invite was "not for the owner" (dry run on one group).
- **What changed:** the sorter is told how the owner really replies (most replies are a few words: ok, okok, haha,
  a joke or a quick question back) and to do the same; a chat with the owner is kept going (only a bare emoji or
  "ok" that closes it is left); an update or plan is acknowledged once; shared media gets a reaction or a short line,
  never fyi; a bare tag gets "haan?"; being ill, busy or away is everyday news, not a sensitive matter; and the Join
  in rule and "a message to everyone is for the owner too" come first under who a message is for. Replayed again:
  32% of the light ones answered (one at a time, without the chat around them, so live it is higher), decisions
  still to the owner (the 6 other new answers are banter), and the dry run joins the invite ("noice, sahi h").
  `people_text` and `apply_person_rules` moved to `whatsapp_notes.py` (whatsapp_sort.py stays under 600 lines).
- **Test:** `test_the_sorter_replies_the_way_the_owner_really_does` (test_whatsapp_join),
  `test_the_sorter_is_told_who_a_message_is_for` (test_whatsapp_context, changed).
- **Also found:** the groups where the owner chats most have Join in off, so chat between others there is left by
  the owner's own choice (told to the owner, nothing changed).

### F476 — Replies were held back by code rules the model had already weighed · fixed 2026-12-18
- **Seen:** the owner, after D323: still "not replying much", "not including in the general convo like a real
  human"; "the hard brakes are still blocking things a lot"; "AI does have its own brain … why are we creating an
  additional thing?"
- **Cause (checked):** two model calls per group (the sorter and Join in) with code rules on top of both: Join in
  only in a chat whose newest message was under 20 minutes old, once per group every 15 minutes, topic lists;
  auto replies held back below a confidence bar, by a plain always-ask topic word anywhere in the chat, while the owner
  had typed there in the last 10 minutes; only messages from the last 6 hours, 5 per check, 50 an hour.
- **What changed (D324):** one decision per group: the sorter alone decides reply, react, ask the owner or nothing,
  and joins general chat itself in a group with Join in on, by its own judgement (any chat, also between others; no
  "one thread at a time" or topic list, only politics, religion and offensive talk stay out), and is told how many
  replies Jarvis already sent there this hour. Its request is in numbered parts (the group's summaries, what waits,
  Jarvis's sends, the chat so far then the new messages) and it works in three steps: overall context, chat
  context, then one choice per new message (reply, react, ask the owner or nothing), with short summaries and reasons. Commented out, not deleted (the owner's choice, to remove later): Join in's own call, the
  confidence bar, the always-ask word check. Softer: the owner's own chat holds replies for 5 minutes (was 10); past
  6 replies in one group in an hour the rest are offered as drafts; a link, number or email not in the facts is
  offered as before. The owner's limits: messages from the last 24 hours, 10 per check, 60 an hour (the most per
  hour is now 60, was 50). Kept hard: the announcements group, quiet hours, safety level "ask", "stop WhatsApp",
  nothing from another chat, people with a rule.
- **Test:** `test_one_decision_per_group_the_sorter_joins_in`, `test_soft_brakes_no_confidence_bar_and_a_cap_per_group`
  (test_whatsapp_join; they replace two tests of the paused Join in call); `test_every_auto_limit_is_checked`,
  `test_auto_sends_without_asking_says_what_it_sent_and_keeps_the_rest_as_drafts` (test_whatsapp_modes),
  `test_an_auto_reaction_follows_every_auto_limit_except_length`, `test_auto_acknowledgement_goes_out_as_a_reaction`
  (test_whatsapp_react) changed: the confidence and topic-word cases now pass.

### F474 — A council poll was told to the owner as "a politics conversation" · fixed 2026-12-18
- **Seen:** 20:41:14 "heads-up, a politics conversation" in group 20: the new messages were a poll about event or
  session plans and "@all kindly vote for it" (the owner's screenshot). Also 19:47 in group 18. The owner: Jarvis
  has "a lot" of such misunderstandings.
- **Cause (checked):** Join in's plain-word check (`_SENSITIVE`) made a heads-up before the model was asked, from
  words alone: "vote for", "election" and "minister" (a student council's own words), "aap" (Hinglish for "you"),
  "temple", "bhagwan" ("oh god").
- **What changed:** words never make a heads-up now; the model names the topic from the whole conversation and is
  told what isn't politics (a council election, a poll, "vote for it", a council post), religion (festival wishes,
  "bhagwan" in passing) or money (planning a budget is a work decision). Only names that are never anything but party
  politics (a party, a national leader) still keep a join-in out, without a word. The sorter is told a poll asks the
  owner's own choice (needs_you, never politics), and that a casual, curious question to the owner ("what is this
  about?") gets a light answer the way the owner answers such questions, with no fact or promise.
- **Test:** `test_a_council_poll_and_everyday_hinglish_are_not_politics`, `test_politics_religion_and_money_are_never_
  joined_but_told` (changed), `test_the_sorter_tells_jarvis_lines_apart_answers_tags_it_can_and_laughs_at_jokes`
  (test_whatsapp_join).
- **Files:** `jarvis/services/whatsapp_join.py`, `jarvis/services/whatsapp_sort.py`.

### F469 — A join-in Jarvis decided on was thrown away as "not sure enough", and still blocked the group · fixed 2026-12-18
- **Seen:** 18:45 and 19:20 "join in (casual / exams, reply)", then "a reply kept as a draft kept back (I wasn't sure
  enough about it)"; at 19:28 and 19:46 the same group was "join in not now (joined lately …)".
- **Cause (checked):** Join in accepted a reply at confidence 0.6 (`whatsapp_join.MIN_CONFIDENCE`), auto mode needed
  0.8 (`AUTO_CONFIDENCE`), so a join-in between the two was always held back. `decide()` counted it as joined anyway,
  so the group waited half an hour for nothing.
- **What changed:** one bar for join-ins in both places (`actions/whatsapp.py JOIN_CONFIDENCE` 0.6, auto_refusal reads
  the item's `join` flag); other auto replies need 0.7 (was 0.8, D323). A join-in counts only once it is offered
  (`services/whatsapp.add_join_in`) or sent (`whatsapp_auto.run`).
- **Test:** `test_a_join_in_has_one_bar_and_counts_only_once_offered_or_sent` (test_whatsapp_join).
- **Files:** `jarvis/actions/whatsapp.py`, `jarvis/services/whatsapp_join.py`, `whatsapp_auto.py`, `whatsapp.py`.

### F470 — Jarvis's own replies counted as the owner's in the sorter, so one reply silenced the rest · fixed 2026-12-18
- **Seen:** groups where Jarvis had just sent a reply came back all "ignore" afterwards.
- **Cause (checked):** the sorter's lines marked every own message ME (`whatsapp_sort.messages_text`), and its rules say
  "if ME has written after a message, the owner is handling it: ignore", and a reply to a ME line is FOR the owner (a
  tag). D322 fixed this only for Join in. Also a join-in and the sorter's reply could both go to one group at once.
- **What changed:** lines Jarvis sent are shown as JARVIS to both the sorter and Join in (`whatsapp_learn.speaker`);
  a JARVIS line doesn't mean the owner is handling it. A join-in is left out when the sorter already replies to that
  message or in that group in the same check (`whatsapp.add_join_in`).
- **Test:** `test_the_sorter_tells_jarvis_lines_apart_answers_tags_it_can_and_laughs_at_jokes`,
  `test_a_join_in_gives_way_to_the_sorters_own_reply` (test_whatsapp_join).
- **Files:** `jarvis/services/whatsapp_learn.py`, `whatsapp_sort.py`, `whatsapp_join.py`, `whatsapp.py`.

### F471 — A sticker or photo at the end of a chat kept Join in out · fixed 2026-12-18
- **Seen:** 18:32, 18:58 and 19:35 "join in not now (the newest message's time can't be read)".
- **Cause (checked):** a sticker, photo or GIF has no time on the page; the sorter already used the time of the message
  before it (F261), Join in didn't.
- **What changed:** `whatsapp_join.time_at` takes the nearest earlier time (a safe bound: that message is older), for
  the live check and for the join-in's own time (auto mode's age limit).
- **Test:** `test_a_sticker_last_takes_the_time_of_the_message_before_it` (test_whatsapp_join).
- **Files:** `jarvis/services/whatsapp_join.py`.

### F472 — Busy chats and checks during a reply question waited too long ("it's very slow") · fixed 2026-12-18
- **Seen:** the owner: replies come late. In the code: a real-time look needs the chat quiet for a minute, and every
  new message started that minute again; both kinds of checks skipped while a reply question waited (up to 5 min).
- **Cause (checked):** `whatsapp_auto.due_groups` reset its wait on every unread change; `periodic_due` and
  `realtime_due` returned False while `whatsapp_reply.active()`.
- **What changed:** a group is due at most `BUSY_MAX_S` (2 min) after its news began. Checks run while a reply question
  waits: what may go out by itself goes (its report waits), the rest, tags too, waits for the first check after the
  question (`whatsapp._by_itself`), and "while you were away" is never said in the middle of a question.
- **Test:** `test_a_busy_chat_is_checked_within_two_minutes_and_a_chat_read_on_the_phone_too`,
  `test_a_waiting_reply_question_no_longer_stops_checks_and_is_never_replaced` (test_whatsapp_addons).
- **Files:** `jarvis/services/whatsapp_auto.py`, `whatsapp_due.py`, `whatsapp.py`.

### F473 — A chat the owner had read on the phone was never checked · fixed 2026-12-18
- **Seen:** found while reading the code for F472 (the log can't show a check that never started).
- **Cause (checked):** checks only open groups with an unread badge; reading a group on the phone clears it, so its
  new messages were never sorted or answered.
- **What changed:** the extension's `fresh` also gives every drawn group row's time (`times`); a row in an auto group
  whose time moves on without a badge is news (read from the group's last summary), except within 3 minutes of
  Jarvis's own send or reaction there. Extension 0.1.72: reload it in chrome://extensions.
- **Test:** `test_a_busy_chat_is_checked_within_two_minutes_and_a_chat_read_on_the_phone_too` (test_whatsapp_addons),
  `test_the_owner_name_and_tags_come_from_the_account` (test_whatsapp_page).
- **Files:** `extension/jarvis-whatsapp/content.js`, `manifest.json`, `jarvis/services/whatsapp_auto.py`,
  `whatsapp_due.py`.

## FROM THE OWNER 2026-12-18 evening

### F468 — The Quickshell reader always opens at the top: closing and opening it again loses your place · fixed 2026-12-18
- **Seen:** the owner: every time the reader is closed and opened again, it is scrolled to the top; it should open
  where it was when it closed.
- **Cause (checked):** `Reader.qml`'s `show()` always loaded the newest answer with `load(0)`, and `load` without
  `keep` jumps the page to the top (`flick.jump(0)`). So the reader key, which only hides and shows the same reader,
  reset the answer and its scroll each time.
- **What changed:** the reader key opens the same answer with `keep`, so the Flickable keeps the place it had when it
  closed (nothing resets it while hidden). A new answer or "show the answer" keeps your place only when the newest is
  the answer you were reading. `load` is told which answer's file it should still be: when newer answers came
  meanwhile, the newest shows from the top.
- **Test:** `test_the_quickshell_reader_opens_again_where_you_left_it` (test_reader), and the D236 toggle test.
- **Files:** `ui/quickshell/Reader.qml`.

## FROM THE LOG, 2026-12-18 14:05 TO 14:14 (the F462 fix loaded)

### F467 — Leaving or ending a Meet call you host still fails after F462: the page's press does nothing · fixed 2026-12-18 (not yet tried on a live call)
- **Seen:** 14:05:53 "end this meeting for everyone" (`end_all`) and 14:06:27 "leave the call" (`leave`, a rule):
  both `web.call` failed with "I pressed Leave, but the call is still on". The F462 log line showed only Meet's normal
  bar (Turn on microphone, Turn off camera, …, Leave call, Host controls): the host's box never opened. F462's
  "press again" never ran (no "pressed … again" line). You left by hand at 14:14.
- **Cause (partly checked):** not the button choice: the bar has exactly one "Leave call" and the exact name was
  pressed. The page's own (CDP) click on Leave call opens Meet's host box sometimes (12-17 22:07, "click the leave
  call button") and often not; why is not known. F462's re-press only fired when the page was exactly the same,
  which it never was.
- **What changed:** the page's press is tried first; when no box shows and the call is still on after 4 s
  (`POPUP_S`), the screen agent takes over, as a person would: the call's window is brought on screen and the real
  pointer clicks Leave call, then "Just leave the call" or "End the call for everyone" (`calls.LEAVE_GOALS`). Its
  Leave / End clicks are part of the leave you approved (`calls.LEAVING`, `screen.point_risk`), so it doesn't ask
  again; in a plain leave, a click that ends the call for everyone always asks. Done is said only when the page
  shows Rejoin, the Leave button is gone, the call tab closed or the call let go of the mic. F462's re-press is gone.
- **Test:** `test_a_leave_press_that_did_nothing_is_finished_by_the_screen_agent` (test_web_skills),
  `test_inside_an_approved_leave_only_the_calls_own_buttons_click_unasked` (test_screen_agent).
- **Files:** `jarvis/actions/calls.py`, `jarvis/actions/screen.py`, `jarvis/services/screen_agent.py`, `main.py`.

## FROM THE LOG, 2026-12-17 15:30 TO 22:19 (after the v1.46 fixes; a fresh system install at 21:39)

Read from `jarvis.log`, `audit.jsonl`, `turns.jsonl` and `data/answers/` for 2026-12-17 after F449 to F461 were
loaded. The system was installed fresh that evening (21:39 boot, `install.sh` at 22:01:35, Jarvis started 22:01:36).
"Likely cause" is checked in the code unless it says otherwise.

### F462 — Leaving or ending a Meet call as the host fails: "I pressed Leave, but the call is still on" · fixed 2026-12-17 (did not work on a live call: see F467)
- **Seen:** 22:05:41 "and this meet for everyone" (`end_all`), 22:06:16 "end this meet and then end this call for
  everyone" (`end_all`), 22:06:46 "Leave this call." (`leave`, a rule): all three `web.call` failed after 14 s with
  "I pressed Leave, but the call is still on". Then 22:07:11 "Click on the leave call button" (`web.click`) worked
  and the screen agent saw Meet's box with "End the call for everyone" (22:07:33). Also once on 12-06 16:05 (F337).
  Ending for everyone last worked on 12-02.
- **Likely cause (not yet confirmed on a live page):** both paths click the same way (`act.click`), but they pick
  different buttons. `web.click` takes the exact name "Leave call"; `web.call` takes the FIRST button whose name
  starts with `leave|end call|disconnect|hang up` (`skills.CALL_BUTTONS["leave"]`, `re.search` in tree order), so a
  hidden or other button earlier in the page can be pressed instead, and the host's box never opens. Or the box opens
  and its two choices are not a `button`/`menuitem`/`switch` with the names `end_all` / `leave_only` expect.
  `_hang_up` logs nothing about the page when it gives up (join does, F351), so the log can't tell which.
- **What changed:** `call_control` takes a button named exactly one of the words ("Leave call") before one that only
  starts with them; a Leave press after which the page is the same 3 s later (`LEAVE_RETRY_S`) is pressed once more;
  a failure logs the page's buttons, menu items, links and options (`_buttons`). The cause is still unconfirmed: the
  next failure's log line shows what the page held. Try it on a Meet you host (leave, and end for everyone).
- **Test:** `test_a_leave_press_that_did_nothing_is_pressed_again_and_a_failure_logs_the_page` (test_web_skills).
- **Files:** `jarvis/actions/calls.py`, `jarvis/browser/skills.py`.

### F463 — After a fresh install, clicks fail "I can't use /dev/uinput (no permission)" until you log in again · fixed 2026-12-17
- **Seen:** 22:07:35 the screen agent found "End the call for everyone" but `screen.point` failed: "I can't use
  /dev/uinput (no permission), so I can't click". Jarvis said "Jarvis has no permission to use the mouse", with no way
  to fix it. Clicks worked up to 12-04 on the old system.
- **Cause (checked):** `install.sh` writes `KERNEL=="uinput", GROUP="input", MODE="0660"` and adds you to `input`
  (22:01:35), but a new group only reaches processes started after the next login; Jarvis (systemd user service) was
  started one second later in the old session, so `/dev/uinput` (root:input 0660) stays closed to it.
- **What changed:** the rule is `KERNEL=="uinput", GROUP="input", MODE="0660", TAG+="uaccess", ...`: the person
  logged in at the screen gets access at once; the group stays for other sessions. `platform.uinput_fix()` says what
  is missing ("log out and back in once" when you are in `input` but this login isn't yet, else "run install.sh"),
  in the click error and in `jarvis doctor`. An existing install gets the new rule when install.sh runs again.
- **Test:** `test_a_closed_uinput_says_how_to_open_it` (test_firstrun).
- **Files:** `install.sh`, `jarvis/core/platform.py`, `jarvis/hands/keymouse.py`, `jarvis/firstrun.py`.

### F464 — Code in a short answer never reaches the reader, yet Jarvis says "The code is on screen" · fixed 2026-12-17
- **Seen:** 15:52:47 "Tell me the code also of this." and 15:58:09 "Tell me again the code." -> "The code is on
  screen. …" followed by a ```python block; no answer file was written (`data/answers/`: last one 15:15) and the
  reader stayed shut. 15:59:03 the owner: "code is not showing in the reader"; Jarvis offered the clipboard instead.
- **Cause (checked):** the reader opens only when the brain writes `===FULL===` (`brain_turn.py`, `split.full`). A
  follow-up like "tell me the code" is not a study question (`is_study`), so no note asks for the mark; Haiku wrote the
  code in the spoken part, and everything before the mark is spoken, never shown.
- **What changed:** `FullAnswer` splits at the first ``` fence as well as at the mark, whichever comes first: the
  words before it are said, the code and the rest go to the reader; a mark written after the code is taken out.
- **Test:** `test_code_written_before_any_mark_goes_to_the_reader` (test_spoken).
- **Files:** `jarvis/services/brain_turn.py`.

### F465 — WhatsApp's new-message popup with a close icon is taken for a window over the chat · fixed 2026-12-17
- **Seen:** 17:41:22 "the chat stayed open: a WhatsApp window is open (its buttons: Rahul : team meet today a); close
  it first", 17:33:52 the same with "Review 2 requests to join". The read worked; the chat Jarvis opened stayed open.
- **Cause (checked in the extension):** `messagePopup` (`closing.js`) wants EVERY button to read "Name : text"; a
  popup that also has an icon button with no words fails that test, so it is judged a real window and the close stops.
  The words list in the error drops wordless buttons, so the log shows only the message.
- **What changed:** `messagePopup` leaves wordless (icon) buttons out, and a lone "Review N requests to join" button
  counts like a message popup. Extension 0.1.71: reload it in chrome://extensions.
- **Test:** `test_a_popup_with_an_icon_or_a_join_requests_bar_does_not_keep_the_chat_open` (test_whatsapp_page).
- **Files:** `extension/jarvis-whatsapp/closing.js`, `manifest.json`.

### F466 — WhatsApp with no host registered is logged as "open" and nothing says why it never connects · fixed 2026-12-17
- **Seen:** 22:01:56 "WhatsApp at start: WhatsApp is open on workspace 5", 22:07:36 "WhatsApp was closed while
  watching: already open"; the extension first connected at 22:17:20, a minute after you clicked "Let Chrome talk to
  Jarvis's WhatsApp extension" (22:16:38). For 16 minutes "watch my groups" was on and no check ran, with no reason.
- **Cause:** after a fresh install the host (`setup.py --whatsapp`) is not registered yet; the start line and the
  every-minute reopen look only at the window, not at whether the host manifest exists.
- **What changed:** `open_at_start` (at start, when watching is switched on, and the every-minute reopen) checks the
  host file first: missing, it says "WhatsApp can't reach Jarvis: its link with Chrome isn't set up (Settings →
  WhatsApp)" in the log and as a UI warning, and opens nothing. An open window whose extension isn't connected is
  "already open, but its extension hasn't connected yet". The reopen's log line reads "WhatsApp gone while
  watching, opened again: …".
- **Test:** `test_whatsapp_opens_at_start_on_the_first_empty_far_workspace` (test_whatsapp_window).
- **Files:** `jarvis/services/whatsapp_window.py`, `jarvis/services/whatsapp_due.py`.

### Also in this log (not bugs)
- 12-15 18:26 "mute <a person> in my Meet call": `web.call` mutes only you; the screen agent looked in the person's
  options menu, which has no mute. Muting someone else is not a Jarvis feature yet (Meet's host does it from the
  People panel's microphone icon). A possible later step, not a fault.
- "event loop was blocked for 50 to 214 ms" (35 times since 12-15): F444, deferred.
- "Groq Whisper slow" (4 times): a slow network; the cloud's text was used (F85).
- 22:18:10 and 22:18:27 "WhatsApp didn't close the chat": while you were clicking Join in on the WhatsApp page of the
  web UI and the WhatsApp tab was busy; the reads worked. Watch for it again.

## FROM THE OWNER, A FRIEND'S MAC AND THE LOG, 2026-12-16 TO 2026-12-17 (second round)

The owner, 2026-12-17: replies only to the last 48 hours; one way of texting learned for all of WhatsApp; "close all
the apps except …" closed everything; on a friend's Mac "close all the apps" found nothing; "close YouTube" and the
YouTube tab. Read from `jarvis.log` and `turns.jsonl` for 2026-12-16 and 2026-12-17.

### F449 — One group still failed "I couldn't make sure …" now and then after F447 · fixed 2026-12-17
- **Seen:** 2026-12-17 15:26, one group (WhatsApp out of sight, no screen frames); read fine twice by hand a minute
  later. Also 14:41 to 14:51: after the fix was loaded, checks by themselves still left 15 groups out for the rest of
  their 15-minute pause.
- **Cause:** the wait trusted its timers to fire on time; Chrome can hold the timers of a window you can't see until
  both the 1.5 s quiet timer and the 12 s limit fire together, and the limit won. The pause outlived a reload.
- **What changed:** every judgement goes by the clock: when the limit fires it first looks whether the results have
  been steady long enough. A refusal says why ("no results showed", "the results kept changing"). A pause ends when
  the extension connects again (`Channel.connections`).
- **Test:** `test_timers_held_back_by_chrome_still_settle` (test_whatsapp_chats_page),
  `test_a_failed_groups_pause_ends_when_the_extension_connects_again` (test_whatsapp_flows).

### F450 — Replies were offered for messages days old · fixed 2026-12-17
- **Seen:** the owner, 12-17: Jarvis should never answer a message older than 48 hours; such a reply is out of place.
  Only automatic replies had an age limit (6 h); drafts, offers and "needs you" came from any unread message, and an
  item held for the round-up could be offered days later.
- **What changed (D317):** `REPLY_WINDOW_HOURS = 48` (`actions/whatsapp.py in_reply_window`): a sorted item whose
  message is older is dropped (no draft, offer, automatic reply or "needs you"), and so is a held one that grew older;
  the message stays in the group's summary.
- **Test:** `test_messages_older_than_48_hours_get_no_reply_of_any_kind` (test_whatsapp_settle). The tests' made-up
  messages are dated today now (they were 16/11/2026).

### F451 — How the owner texts: a written summary, learned in every chat and used in all · fixed 2026-12-17
- **Seen:** the owner, 12-17: Jarvis should keep a summary of how they text and use what it learns in one chat in
  the others. Every group's messages already went into one pool, but a reply's examples came from the same group
  first, and the style was only measured (capitals, dots, emojis), never described.
- **What changed (D317):** examples are picked by language only, from every group; Claude Haiku writes 5 to 8 lines on
  how the owner texts (tone, greetings, how they agree and decline, phrases) from their newest 200 messages once 30
  are kept, again after every 50 new ones, in the background after a check; style only, never facts (the messages go
  in as untrusted data). It goes into every reply's request, shows as *How you text* in Settings › WhatsApp with
  Forget, in `python run.py style show`, and is forgotten with the messages. A failure keeps the old one.
- **Test:** `test_examples_come_from_every_group_not_the_same_one_first`,
  `test_a_written_summary_of_how_the_owner_texts_goes_with_every_reply` (test_whatsapp_compose).

### F452 — "Close all the apps except the app in workspace 2" closed that app too · fixed 2026-12-17
- **Seen:** 2026-12-16 01:11 (rule `windows.close_all`, keep = "the app in workspace 2"): every app closed.
- **Cause:** each exception was looked up as an app's name; one that wasn't was dropped without a word.
- **What changed (D318):** an exception may name an app, a workspace ("workspace 2", "the apps on workspace two") or
  the window in front ("this app"); words that are none of these stop the whole close before anything is asked
  ("I don't know which app … is, so I closed nothing"). The read-back says what stays open.
- **Test:** `test_an_exception_can_be_a_workspace_this_app_or_an_app`, `test_an_exception_that_names_nothing_closes_nothing`,
  `test_the_read_back_says_what_stays_open` (test_close_apps).

### F453 — On a Mac "close all the apps" found nothing to close · fixed 2026-12-17 (checked with a stand-in Mac only)
- **Seen:** a friend's Mac, 12-17: apps closed with their red button keep running in the Dock with no window, and
  Jarvis said there was nothing to close. "Close X" for such an app said it isn't open.
- **Cause:** closing everything looked at windows only; on a Mac a window going is not its app quitting.
- **What changed (D318):** on a Mac, close everything also quits every app open in the Dock (`apps.quit_dock_apps`,
  from `desktop.running_apps`), except one that keeps a window (an exception, a Claude Code terminal), one named in the
  exceptions, Finder (F388) and the Claude app (F133); the read-back names them. "Close X" quits an app that runs
  with no window. Linux is unchanged.
- **Test:** `test_close_everything_on_a_mac_quits_the_apps_left_in_the_dock`,
  `test_except_chrome_on_a_mac_keeps_chrome_running`, `test_close_an_app_with_no_window_on_a_mac_quits_it`,
  `test_linux_has_no_dock_to_quit` (test_close_apps). To check on a real Mac.

### F454 — YouTube: "switch to YouTube tab" failed, "close YouTube" closed YouTube Music too · fixed 2026-12-17
- **Seen:** 2026-12-16 21:15 "Switch to YouTube tab": *"several tabs match: 'YouTube Music'; 'Relaxing music …'. Which
  one?"* (the hover bot's crash animation); 21:16 "Close YouTube" closed every YouTube tab, YouTube Music's too;
  "close the YouTube tab" matched no rule.
- **What changed:** a site is the site itself or its www./m. address, never another part of it (`on_site`); words that
  name a web app pick the tabs on its own site when several match; *"close the YouTube tab(s)"* is a rule that closes
  that web app's tabs in Chrome (`app.close` with `tabs`), even with its app window open.
- **Test:** `test_youtube_means_youtube_not_youtube_music`, `test_close_the_youtube_tab_is_a_rule_for_its_tabs`,
  `test_switch_to_the_youtube_tab_picks_youtube_over_youtube_music` (test_close_apps).

### F455 — "What's the temperature right now in Delhi" opened a search instead of answering · fixed 2026-12-17
- **Seen:** 2026-12-16 21:12: *"I can't read live weather directly, sir, so I've opened a Google search"*.
- **What changed:** a rule (`web_rules._weather`) and the action `weather.now` (`actions/research.py`): Open-Meteo, no
  key, only the city's name is sent; the last city asked is remembered.
- **Test:** `test_the_temperature_is_said_not_searched` (test_close_apps).

### F456 — "Close all the apps" said ok and left every minimized app open · fixed 2026-12-17 (stand-in Mac only)
- **Seen:** a friend's Mac report, 12-17 (B1, B2): after close-all the minimized apps were still in the Dock.
- **Cause:** close everything listed only the windows on screen; a minimized window was never closed or counted.
- **What changed:** close everything also takes minimized windows: on Linux the windows on Jarvis's own minimized
  workspace (Omarchy's scratchpad and a Claude app window hidden on purpose, F133, are left alone); on a Mac Finder's
  minimized windows too (every other app is quit, F453). A minimized Mac window is brought back before its close
  button is pressed. The spoken plan counts them.
- **Test:** `test_close_everything_counts_minimized_windows_but_not_the_scratchpad`,
  `test_on_a_mac_finders_minimized_windows_are_closed_too`,
  `test_a_minimized_mac_window_is_brought_back_before_its_close_button` (test_close_apps).

### F457 — "Quit all the apps on my computer" went to Claude · fixed 2026-12-17
- **Seen:** a friend's Mac report, 12-17: slower, and not the same plan as "close all the apps".
- **What changed:** the close-everything rule also takes "quit" and "exit", and the words may end in "computer",
  "laptop", "mac", "pc", "system" or "desktop".
- **Test:** `test_quit_all_the_apps_is_the_same_instant_rule` (test_close_apps).

### F458 — A few misheard words ran as a request ("Create all apps.") · fixed 2026-12-17
- **Seen:** a friend's Mac report, 12-17 (B4): "Create all apps." heard at 0.61 (meant "quit all the apps") and
  "greet our labs" at 0.69 went to Claude as requests.
- **Cause:** the "Did you say …?" check covered rule words only (F43, F143); words no rule knew went to the brain
  however unsure the hearing was.
- **What changed:** spoken, at most 5 words, no rule knows them, heard under 0.70: Jarvis asks *"Did you say: …?"*
  first and a yes runs them (`controls.short_unsure`). The question drops the end dot ("apps?", not "apps.?").
  Forcing the transcription to English (the report's idea) was not done: the owner speaks Hindi and Hinglish too.
- **Test:** `test_a_few_unsure_words_no_rule_knows_are_asked_about_first` (test_conversation_live).

### F459 — Close everything ran during a Meet call · fixed 2026-12-17 (D320)
- **Seen:** a friend's Mac report, 12-17 (B6): at "free" the countdown ran out during a call and the call's window
  closed.
- **What changed (D320):** while another app records from the microphone (a call, most likely), close everything
  asks yes or no at every safety level instead of counting down (`policy.CALL_ASKS`, `policy.in_call`). When that
  can't be told, nothing changes.
- **Test:** `test_close_everything_during_a_call_asks_instead_of_counting_down` (test_close_apps).

### F460 — The first voice turn blocked the event loop for 100 to 200 ms · fixed 2026-12-17
- **Seen:** a friend's Mac report, 12-17 (B7, 54 to 126 ms) and the owner's log (214 ms at 15:15).
- **Cause:** the memory model (MiniLM) loaded on first use, inside the first voice turn, on the main loop.
- **What changed:** `embed.warm()` loads it in a background thread when Jarvis starts (main.py).
- **Test:** `test_warm_loads_the_model_once_and_never_raises`,
  `test_the_daemon_loads_the_memory_model_off_the_main_loop` (test_memory).

### F461 — GitHub CI: a WhatsApp delete test failed on a slow run · fixed 2026-12-17
- **Seen:** CI for pull request #31, 12-17, on Python 3.13 and 3.14:
  `test_delete_the_last_message_i_sent_finds_yours_whoever_typed_it` was refused as "more than 10 minutes old".
- **Cause:** the test dated the message with `NOW`, read once when the test files were imported. The CI run takes
  17 minutes, so the test started more than 10 minutes later and the delete window refused it. Locally it passed.
- **What changed:** the delete and edit tests read the clock when they run (`now()` in test_whatsapp_editing).
  Jarvis's code was right.
- **Test:** the same three tests in test_whatsapp_editing, now independent of when they run.

### Checked, no change needed
- The rest of the friend's Mac report: "Open Claude Code" failing with "uwsm-app isn't installed" (B3) was fixed by
  F422 and the "Tailscale is not running" line every minute (B8) by F443, both in 0.1.45; that Mac ran 0.1.44 and
  needs to update. Closing one app (B5) is checked on a Mac, minimized windows included.
- A friend's Mac showed the owner's community name on the WhatsApp page: it is in no file of the repository or its
  history (binary files too), and the defaults have no community; that Mac's own settings file held it (its limits were
  the defaults, so it was set there).

## FROM THE OWNER AND THE LOG, 2026-12-14 TO 2026-12-17 (WhatsApp checks stuck on one group)

The owner, 2026-12-17: WhatsApp is not checked by itself, and it only ever searches one group. Read from
`jarvis.log` for 2026-12-14 19:00 to 2026-12-17 14:26 and checked on the real WhatsApp page with the new
`--probe-search` (counts only).

### F447 — Every WhatsApp check stopped at one group with "I couldn't make sure there's only one group named …" · fixed 2026-12-17
- **Seen:** 2026-12-17 14:16 to 14:26, every check by itself (about every 90 s): *"I couldn't check WhatsApp: I
  couldn't make sure there's only one group named Tech Wing • 2026-27."*; from 14:23 the same for Design Team • 2026-27.
  No group was read. The owner saw WhatsApp's search box holding the same group's name again and again. The log line
  held the group's name (logs name groups by number).
- **Cause (three parts):** (1) the twin check (I3, v1.46 part 2) typed the name in WhatsApp's search and waited until
  the results had "taken over", meaning no row of the chat list was left. The probe showed that on the real page the
  results are drawn IN the chat list (it never empties, and its row elements are reused), under section headers
  ("Chats", "Messages"); the messages the search finds are rows titled with their CHAT's name (test id
  `chatlist-message-<id>`), so even a settled count would have seen 6 "twins". The wait never ended and every open
  was refused. The fake test page drew the results outside the list, as had been guessed. (2) `check()` read the
  groups with news one after another and one refusal ended the whole check, so the group at the top of the list
  (the newest news) failed every time and no other group was read. (3) The extension ran commands at the same time:
  the probe and a check by itself typed in the same search box (seen during the probe).
- **What changed (D316):** the search's results are recognised by their section header; message rows and headers are
  never counted or clicked (`isChatRow`, `SELECTORS.chatRowMessageHit`); the count waits until the results' NAMES have
  stayed the same for 1.5 s (a busy list's previews and times may change), driven by page changes like `until()` and
  not by a chain of timers (Chrome slows a hidden window's chained timers to one a minute), up to 12 s. After the
  count the row is found again before the click (reused elements). Mute, pin and archive's "is it in the list"
  check (`listRow`) finds nothing while the search shows, since its rows are results. A group whose read fails no longer stops a check:
  the others are read, the answer says which one couldn't be, and checks by itself leave it out for 15 minutes
  (`whatsapp.FAILED`, memory only); a check where no group could be read still fails with the first reason. The
  extension runs page commands one at a time; a command that would change a chat and waited over 10 s is refused,
  never run late. The periodic failure line names groups by number. New `usertests/whatsapp.py --probe-search N`.
  Checked on the real page after the change: the three groups that failed open and are read in about 4.3 s.
- **Test:** `test_results_in_the_list_with_message_rows_open_the_group_and_never_a_message`,
  `test_a_busy_list_still_settles`, `test_two_commands_sent_at_once_run_one_after_the_other`,
  `test_results_that_never_draw_refuse_on_both_paths` (test_whatsapp_chats_page; the fake page now draws the results
  as the real one does), `test_one_group_that_wont_open_doesnt_stop_the_check_and_is_left_out_for_a_while`,
  `test_a_check_where_no_group_can_be_read_still_fails` (test_whatsapp_flows);
  `test_a_row_not_drawn_in_the_list_is_never_confidently_done` (test_whatsapp_housekeeping_page) failed with the
  real page's results until `listRow` changed.

### F448 — "Find groups" said "WhatsApp's Groups filter isn't there" · fixed 2026-12-17
- **Seen:** 2026-12-16 13:18 (`whatsapp_chats` from the CLI) and again live 2026-12-17: the standalone groups were
  never listed.
- **Cause:** the filter was matched by its exact words, and WhatsApp's chip reads "Groups 3" while three groups have
  unread messages (the probe's new `filters` part: "unread+n", "groups+n", "communities+n").
- **What changed:** a count after the word is taken off before the exact match (`filterWords`); the owner's own list
  "Groups of friends" is still never taken for it. Checked live: `--chats` lists the groups again.
- **Test:** `test_the_groups_filter_is_found_with_its_unread_count_but_never_an_own_list` (test_whatsapp_chats_page).

### Checked, no change needed
- Watch my groups was switched off from the web UI on 2026-12-15 at 18:40, 23 s after a digest was said, and stayed
  off until 2026-12-17 14:13: the switch changes only when it is clicked (no code path turns it off). That is why
  nothing was checked by itself for two days.
- `command whatsapp_probe_kinds from cli failed: unknown command probe_kinds` (12-15 23:36): the extension in Chrome
  was older than the CLI; after its reload a minute later the command exists.
- The extension disconnecting and connecting several times within seconds (12-15 23:36 to 23:51, 12-16 17:45): the
  extension being reloaded while it was worked on; each reload reconnects.
- "WhatsApp read: the chat stayed open: a WhatsApp window is open (its buttons: …)" (12-15 15:14): a file viewer was
  open over the chat; the read worked and the chat was left as found, as designed.
- "WhatsApp isn't drawn now" (12-17 14:14): the first check 25 s after WhatsApp was opened out of sight; the next ones
  got past it.
- "event loop was blocked for 50 to 174 ms" (about 25 times) and "Groq Whisper slow" (4 times): under the thresholds
  that matter (F92) and a slow network; the cloud's text was used.

## FROM THE OWNER AND THE LOG, 2026-12-15 15:08-15:09 (opening the laptop: WhatsApp's ready reply)

### F445 — "Send all" at "free" asked a second yes-or-no, and the offer never said what the reply was · fixed 2026-12-15
- **Seen:** 2026-12-15 15:09. After the laptop was opened, a check found news; one reply in an `auto` group was kept as
  a draft (the sorter's confidence was under 0.8). Jarvis said *"I have 1 reply ready. And 2 messages need you. And 2
  deadlines I can remind you about. Send all, one by one, or later?"* The owner said "send all" and was asked again:
  *"Send all 1? to Design Team: "Ok, thanks"? Say yes or no."*, then answered Yes on the overlay. The safety level
  was "free". The owner: why ask several times for one ready reply; it should say what it is about and send it.
- **Cause:** `whatsapp_reply._send_all` called `gate.ask()` directly, so "send all" was always a yes-or-no question,
  past the policy, which at "free" counts a send down instead of asking (D174). The offer also said only how many
  replies were ready, so the read-back question was the first time the owner heard the reply.
- **What changed (D311):** the offer says up to two drafts itself (*"For Asha in Events Team, who asked: "Is it at
  5?" I'd say: "Yes, at 5." Send it, or later?"*), and then a plain yes or "send it" sends them too. "Send all" goes
  through the new `Gate.submit_all()`: the policy for each send, then ONE step: at "free" one line (*"Sending it. Say
  stop to cancel."*; with three or more drafts the line says each) and they go; at "task" and "ask" one question for
  all, as before. "Said lately" still keeps only Jarvis's words (`whatsapp_reply.plain_offer`). A draft that a limit
  held back is still never sent with no word from the owner.
- **Test:** `test_at_free_send_all_goes_out_after_one_line_not_a_second_question`,
  `test_at_free_a_yes_to_a_quoted_draft_sends_it_and_stop_keeps_it`, `test_at_free_many_drafts_are_said_in_the_one_line`
  (test_whatsapp_modes), `test_submit_all_counts_down_once_at_free_and_asks_once_otherwise` (test_actions).

## FOUND BY THE v1.46 FINAL REVIEW, 2026-12-16

### F446 — Four older test files are over the 600-line limit · deferred 2026-12-16
- **Seen:** `tests/test_browser.py` (916), `tests/test_conversation.py` (679), `tests/test_hands.py` (645) and
  `tests/test_reader.py` (601) are over AGENTS.md §2's limit; `tests/test_layering.py` scans only `jarvis/`, so nothing
  catches test, usertest, extension, phone or web files. They were over before v1.46 and that step did not touch them
  (the WhatsApp test files it grew were split by feature in the final-review fixes). `mobile/lib/settings.dart` (684,
  679 before v1.46) is the same kind.
- **Planned fix:** split each by feature, and extend the layering test's size scan to `tests/` and `usertests/`.
- **Deferred because:** unrelated to WhatsApp, and a size scan would fail until all of them are split.

## FROM THE OWNER AND THE LOG, 2026-12-14 21:36-21:48 (the briefing at night) and the log of 12-01 to 12-14

The owner opened the laptop in the evening and Jarvis read the morning briefing. Checked against the log, the journal
and the code. Names, events and mails below are made up. F436-F443 fixed 2026-12-14 (tests named in each); F444
deferred. Not bugs, from the same read: Claude's sign-in had expired (`claude auth login`), the IDE counted as "other"
(work is the Work profile, D183), Super+A pressed to silence nudges, and the small-capital letters (fixed by F322).

### F436 — The 09:00 briefing was said at 21:38 after a boot with a wrong clock · fixed 2026-12-14
- **Seen:** 2026-12-14. The PC came back from Windows (dual boot); Windows keeps the hardware clock in local time, so
  Linux started at 03:06 on the 15th, 5 h 30 min ahead, and NTP set it back to 21:36 a second after Jarvis started
  (the log says "the system clock moved by -19800 s"). At 21:38 Jarvis said "Good evening… It's Monday 14 December,
  21:37…" with the whole morning briefing. The daily backup also ran twice that day (19:54 and 21:38).
- **Cause:** `services/routines.run` marks a routine whose time has passed as done once, at start, from the clock it
  reads then ("03:06" is before "09:00", so nothing was marked). Once the clock was right, `due()` saw 21:38 ≥ 09:00
  and said it. The done dates (and the backup's) live only in memory, so every restart forgets them.
- **What changed (D310):** a routine is due only within `LATE_S` (2 hours) after its time, judged on every tick by
  the current clock; the day it was said is kept in `~/.jarvis/data/routines-done.json`, so a restart never repeats
  it, and the start-time guess is gone. The backup runs when today's backup folder doesn't exist yet. The clock
  itself is Windows' doing: README and the manual's troubleshooting say how to make Windows keep UTC.
- **Test:** a briefing at 09:00 is due at 09:01 and 10:59, not at 21:38; a restart after it was said doesn't say it
  again; the backup runs once a day across a restart.

### F437 — The briefing read the calendar page aloud, hour grid and all · fixed 2026-12-14
- **Seen:** same briefing: "Your Personal calendar: Monday, December 14, 2026, today, 2 events IST MON 14 1 all day
  event, Rahul Reading hour | Personal All day, … June 10 – December 31, 2026 1 AM 2 AM 3 AM 4 AM 5 AM 6 AM 7".
- **Cause:** `actions/routines._chrome_calendar` read the day page's whole text (the header, the event's screen-reader
  label and the hour labels down the side) and cut it at 240 characters, mid-word.
- **What changed:** read the events themselves (each `[data-eventid]` chip's label, once per event) and say each as
  its time and title ("all day: Reading hour"); an empty day is "nothing on it". When no chip is found, the page text
  is used without the header and the hour grid, cut at a word. The script's selectors are a first guess at Calendar's page: if the next
  briefing still reads the page text, look at a chip in Chrome's inspector.
- **Test:** the made-up page text above gives "all day: Reading hour | Personal"; the fallback has no "1 AM 2 AM".

### F438 — A promotional mail was named as important in the briefing · fixed 2026-12-14
- **Seen:** same briefing: "2 important mails: … ; a link-in-bio service about It's nice to keep more of what you
  earn".
- **Cause:** the briefing reads Gmail's `is:unread` list, which has Promotions and Social too; Gmail had marked the
  offer important, and `mail_rank` trusts that mark.
- **What changed:** the briefing's mail line reads `is:unread -category:promotions -category:social` (the inbox's
  Primary and Updates). Asking for unread mail by voice is unchanged. If the offer was in Updates, "never tell me
  about <sender>" still silences it.
- **Test:** the briefing asks Gmail for that list.

### F439 — "Your usual morning" setup was offered at 19:54 · fixed 2026-12-14
- **Seen:** 2026-12-14 19:54, the first look at the PC that day after a night's rest: "Sir, you usually start with
  … Shall I set that up?" in the evening.
- **Cause:** `suggest.morning_of` makes any first look after a rest a morning, from 05:00 with no end.
- **What changed (D310):** a morning starts before `MORNING_UNTIL` (14:00). A first look later than that is not a morning: no
  steps kept, nothing offered.
- **Test:** a first look at 19:54 after a rest is not a morning; 08:30 still is.

### F440 — WhatsApp "already connected" at start with no WhatsApp open, then a skip logged every 30 s · fixed 2026-12-14
- **Seen:** 2026-12-14 21:37 "WhatsApp at start: already connected", then "real-time WhatsApp look skipped
  (Unavailable)" every 30 s (315 such lines in the log), until F376's reopen opened it at 21:42 ("WhatsApp was
  closed while watching").
- **Cause:** the extension connects from Chrome without a WhatsApp page, and `open_at_start` took the connection
  alone as WhatsApp open. `realtime_checks` logs every skip.
- **What changed:** at start a connected extension is asked once (the read-only `fresh`, never opening anything)
  whether it has a page; no page = open WhatsApp as usual. A skip is logged when its reason changes, not every time.
- **Test:** a connected extension with no page gets WhatsApp opened at start; ten skips in a row log one line.

### F441 — A "stall" was logged right after a wake from sleep, with the loop idle · fixed 2026-12-14
- **Seen:** 12-01 12:00:09 (2794 ms) and 12-02 22:05:10 (2070 ms), both a second before "system woke up"; the
  stack ends in `selectors.poll`, which is the loop waiting, not blocked.
- **Cause:** while the system freezes for sleep, the watcher thread's clock still runs for a moment, so the
  heartbeat looks late.
- **What changed:** `watch_stalls` logs nothing when the loop thread is waiting in `selectors` (idle).
- **Test:** a loop thread waiting in a selector is not reported; a busy one still is.

### F442 — The same USB keyboard was announced as new after every restart · fixed 2026-12-14
- **Seen:** "A new USB device was plugged in, sir: Gaming Keyboard." on 11-30, 12-11 and 12-14 19:54.
- **Cause:** the devices seen are kept in memory only, so a device plugged in after a restart of Jarvis is "new"
  again.
- **What changed:** the devices seen are kept in `~/.jarvis/data/usb-seen.json` (vendor, product and serial ids
  only); only a device never seen on this PC is announced.
- **Test:** a device seen before a restart is not announced after it.

### F443 — "Tailscale is not running" logged again on later binds · fixed 2026-12-14
- **Seen:** 27 times in the log, also when the phone listener bound the Tailscale address a minute later.
- **Cause:** `PhoneServer.bind` (every minute) logs it whenever Tailscale is down, not when that changes.
- **What changed:** said once when Tailscale goes down (or is down at start), with "yet" wording; nothing while
  it stays down.
- **Test:** three binds with Tailscale down log one line.

### F444 — Short event-loop blocks (50-390 ms) are logged hundreds of times · deferred
- **Seen:** 353 "event loop was blocked" lines from 12-01 to 12-14, median 71 ms, at most 387 ms; the lines before
  them show no one source (held messages, WhatsApp checks, settings changes, the study judge).
- **Why deferred:** no single cause is in the log; finding it needs a profile of a normal day (py-spy) first. None is
  near the stall size that was felt (F7, F92).

## FROM THE SECOND MAC RUN, 2026-12-12 22:24-22:53 (v1.45; a MacBook, macOS (Darwin 25.6), `main` at 2fea2c3)

Found by the tester's report (the logs, `audit.jsonl`, `turns.jsonl`, `jarvis doctor`, the test suite) and checked
against the code here. Names and spoken words are made up. Every fix sits behind a Mac check or in the Mac's own
files, except the six marked "shared", which act only where Linux failed before too (the owner's go-ahead,
2026-12-12). All fixed 2026-12-12; tests in `tests/test_macos_run2.py`. Still to try on the Mac:
`usertests/macos.py --live`.

### F416 — The brain was told it is on a Linux laptop · fixed 2026-12-12
- **Seen:** both system prompts said "Linux laptop (Arch, Omarchy, Hyprland)" on the Mac, and to close a tab with
  Ctrl+W (nothing on a Mac). The tester's patch wasn't sent, so it was done again here.
- **What changed:** `prompts._computer()` and `_tab_keys()`: "Mac (macOS)" / "Mac" and cmd+w on a Mac; the tool
  description says the same (`schemas.TAB_KEYS`). The Linux words are unchanged, letter for letter.
- **Test:** "the brain is told it is on a mac and to close tabs with cmd w".

### F417 — An open app can't be brought to the front · fixed 2026-12-12
- **Seen:** 22:25 "open System Settings" with it open: "open, but I couldn't bring it to the front".
- **Cause:** macOS 14+ may ignore `activateWithOptions_` from a background app; `focus` raises nothing then, so the
  `open -b` fallback in `apps._mac_forward` never ran.
- **What changed:** when the app isn't in front 1.5 s after `focus`, `open -b` is run (a Dock click) and checked
  again. If it still fails on the Mac, look next at `NSWorkspace.frontmostApplication`, which a process without a
  Cocoa run loop may read stale.
- **Test:** "a mac app that ignores focus is opened with open b".

### F418 — Minimising is reported as failed · fixed 2026-12-12
- **Cause:** `window.minimize`'s check wanted the window on Hyprland's `special:minimized`; a Mac window has no
  workspace name. Its undo also failed (`move_to_workspace(window, "")` refused).
- **What changed:** `desktop.minimized(window)` (Hyprland: the hidden workspace, as before; a Mac: `AXMinimized`,
  `macos.minimized`); a Mac's `move_to_workspace(window, "")` brings it back from the Dock (the undo).
- **Test:** "a mac minimise is checked by the window state and undone".

### F419 — Closing tabs fails with "browser: EOF" · fixed 2026-12-12 (shared)
- **Seen:** 22:27 "close YouTube and YouTube Music": `browser.close` failed with "browser: EOF".
- **Cause:** the extension's connection ended during the call (Chrome restarts its background worker now and then).
- **What changed:** `obu.command` treats "EOF" as a lost connection (`NotConnected`), so `obu.call` reconnects and
  tries once more, as for a dead socket.
- **Test:** "a browser eof is a lost connection tried again".

### F420 — "Maximize the terminal": its window "isn't there any more" · fixed 2026-12-12
- **Cause:** `macos._element` matched by box or exact title; Terminal's title changes while Claude Code runs, and
  Accessibility lists no window of another desktop or a full-screen app. The message named `com.apple.Terminal`.
- **What changed:** the app's only window is used when nothing else matches; otherwise its app is brought forward
  (macOS switches to its desktop) and the window looked for again (up to 1.5 s); the message says the app's name
  (`macos_apps.name_of`).
- **Test:** "a mac window whose title changed or on another desktop is still found".

### F421 — Claude Code is running, Jarvis says no agent is running · fixed 2026-12-12
- **Seen:** 22:28 "what is my agent doing now?": "No coding agent is running", with a Claude Code session busy.
- **Cause:** `coding_agents.py` read Linux's `/proc` (`processes`, `parent`, `comm`, `cwd`, `started`, `has_tty`);
  `started()` returned "" on a Mac, so `claude_sessions.sessions()` dropped every session.
- **What changed:** on a Mac those helpers ask `ps` and `lsof` (`macos_system.processes`, `started` = `TZ=UTC ps -o
  lstart=`, exactly Claude Code's `procStart`). Terminal draws all its windows from one process, so the window of
  an agent is the Terminal window whose tab has its tty (`macos_apps.terminal_window`, AppleScript, the window id
  is the window server's), and that tab is made the front tab before Jarvis types (when Terminal
  can't be asked, nothing is typed).
- **Test:** "a mac reads processes from ps and lsof", "a mac claude code session is listed by its procstart", "a
  mac finds the terminal window of an agent by its tab", "a mac types nothing when terminal won't pick the agent's
  tab".

### F422 — Jarvis can't start a coding agent on a Mac · fixed 2026-12-12
- **Cause:** `coding_agents._launch` ran `uwsm-app -- xdg-terminal-exec` (Linux only).
- **What changed:** a Mac opens a new Terminal window with `cd <folder> && <command>` (`macos_apps.run_in_terminal`;
  the line is an argument of the script, quoted for the shell). macOS asks once whether Jarvis may control Terminal.
- **Test:** "a mac starts an agent in a new terminal window".

### F423 — Claude Desktop is never found on a Mac · fixed 2026-12-12
- **What changed:** `claude_desktop.CLASSES` holds Linux's class and the Mac's `com.anthropic.claudefordesktop`.
- **Test:** "the mac claude desktop app is found".

### F424 — Opening a file can't work on a Mac · fixed 2026-12-12
- **What changed:** `files.open` and the WhatsApp extension's folder use `open` on a Mac instead of `xdg-open`.
- **Test:** "a mac opens files with open".

### F425 — Health check and port list are always empty on a Mac · fixed 2026-12-12
- **Cause:** `diagnose.py` and `sysadmin.py` read `/proc`, `systemctl`, `ss`, `journalctl`; the port list was empty
  while the web UI listened. A Mac's `ping -W 2` also waits only 2 ms.
- **What changed:** on a Mac: the load from `sysctl vm.loadavg`, memory and swap from `vm_stat` and `sysctl
  vm.swapusage`, the busiest programs from `ps -r`/`-m`, Low Power Mode as a finding, ping with `-t 2`; the ports
  from `lsof` (`macos_system.listening`, with their programs), the firewall from `socketfilterfw`, FileVault from
  `fdesetup`, Remote Login by connecting to port 22. I/O wait, failed services and hypridle are named "not checked
  on a Mac" instead of quietly finding nothing.
- **Test:** "a mac health check reads sysctl and names what it can't check", "a mac lists its listening ports from
  lsof".

### F426 — "Playing YouTube Music" instead of the song · fixed 2026-12-12 (shared)
- **Cause:** `music.title_of` read the tab title before the song's page had set it.
- **What changed:** a title that is only the site's name is waited out for up to 2 s; still only that: the song as
  asked is said.
- **Test:** "the song's title is waited for after the site name".

### F427 — Quitting mid-answer speaks an internal error · fixed 2026-12-12 (shared)
- **Seen:** 22:24 "the brain process stopped: no details; Groq is paused (brain.groq)" while Jarvis quit.
- **What changed:** a brain failure is checked against the shutdown flag, again after 0.5 s (the brain ends at the
  same moment as Jarvis), and nothing is said while Jarvis shuts down (`brain_turn._shutting_down`).
- **Test:** "a brain that ends while jarvis shuts down says nothing".

### F428 — "Pair a phone" fails: `qrencode` isn't installed · fixed 2026-12-12
- **Cause:** nothing installed or checked `qrencode`: not in `install.sh` (Mac or Arch), not in the doctor's tools.
- **What changed:** `qrencode` is in `install.sh` (`MAC_PACKAGES` and Arch's `PACKAGES`), in setup.py's new Homebrew
  step (`setup.install_mac_tools`, run on every update, so a Mac set up before gets it), and in the doctor's tools on
  both systems; the pairing error names the install command. The Mac installer also installs Claude Code with npm
  when it is missing (owner's request: one command installs every tool).
- **Test:** "the pairing error says how to install qrencode", "install sh and setup install the same mac tools and
  doctor checks qrencode", "setup installs only the missing mac tools"; `test_macos_install.py`'s dry run.

### F429 — Tailscale installed as a Mac app would not be found · fixed 2026-12-12
- **What changed:** `devices.tailscale_command()`: the command on the PATH, else on a Mac the one inside
  `Tailscale.app`. Tailscale stays optional on every system (owner, 2026-12-12): the Phone page says "optional, off:
  this Wi-Fi only" without a warning, phone access says "It works on this Wi-Fi", and the README and website mark
  Tailscale optional with the Mac's own steps.
- **Test:** "tailscale inside the mac app is found", "tailscale is optional phone access says wifi without a warning".

### F430 — Jarvis can't report its own memory use on a Mac · fixed 2026-12-12
- **What changed:** `own_memory_kb` on a Mac adds up the RSS of Jarvis and what it started, from one `ps`.
- **Test:** "a mac counts jarvis own memory from ps".

### F431 — "How many apps or windows are open?" gets "none" · fixed 2026-12-12
- **Seen:** 22:50 from the phone: "no open windows right now"; another question got no count (Claude ran `ps`).
- **Cause:** `windows.list` listed `desktop.windows()`, on-screen windows only on a Mac; no action listed apps.
- **What changed:** `macos.running_apps()` (the apps in the Dock from `macos_apps.dock_apps`, asked per app process,
  never NSWorkspace's list, which a process without a run loop never refreshes) counts each app's windows: standard
  windows from Accessibility (minimised marked), and big titled off-screen ones as "on another desktop". On a Mac
  `windows.list` says "8 apps are open, with 6 windows: Google Chrome (3 windows, 1 minimised), …", no "Workspace".
- **Test:** "a mac counts its open apps and their windows"; Linux unchanged: "linux still lists windows by
  workspace".

### F432 — Claude Code can't be asked to look into Jarvis · fixed 2026-12-12 (shared)
- **Cause:** "jarvis" was looked for only in `agents.roots`; the tester's checkout was `~/jarvis-test`.
- **What changed:** when no root has it, "Jarvis" (or the assistant's own name) is the folder Jarvis runs from
  (`agent_jobs.CODE_DIR`). A root that has a Jarvis folder still wins. The 4.5 s freeze while listing `~/Documents`
  stays with F401.
- **Test:** "jarvis is the folder jarvis runs from when no root has it".

### F433 — "Send me a screenshot" from the phone: "Your screen is empty" · fixed 2026-12-12
- **Cause:** `screen.peek` returned no picture when no window was listed on the current workspace; a Mac's list
  leaves out Jarvis's own windows, which were all that showed.
- **What changed:** on a desktop without workspaces (a Mac) the picture is always taken.
- **Test:** "a mac screenshot is taken even with no window listed".

### F434 — A long spoken request is cut off at 60 s and acted on as complete · fixed 2026-12-12
- **What changed:** a recording the mic's limit ended (a Mac only, F392) is kept, Jarvis says "I stopped listening
  after a minute, at "…". Say the rest.", and the next request within 2 minutes is joined on without an "and"
  (`controls.join_cut_off`, `LIMIT["cut"]`). A control word drops the kept words.
- **Test:** "a request cut by the limit waits for the rest", "stop after a cut request drops the kept words".

### F435 — "Turn off the screen share in the Meet" didn't stop the share on a Mac · fixed 2026-12-12 (shared)
- **Seen:** the owner, 2026-12-12: on the Mac, asking Jarvis to turn off the share in Meet got "browser control
  isn't implemented", though the profile has the extension. Arch works.
- **Cause (likely; the Mac's log wasn't sent):** the sentence names the call after it, so the stop rule didn't
  match and it went to Claude, which was also told it was on Arch with Hyprland (F416). A Mac share is finished in
  Chrome's dialog by you, so `share.status` never knew one was running.
- **What changed:** the stop rule accepts "… in the Meet / on this call"; on a Mac "am I sharing?" reads the call
  page ("You are presenting"). If it still fails on the Mac, the log line of that moment says why.
- **Test:** "stopping a share may name the call" (four sentences).

## FROM THE FIRST REAL MAC RUN, 2026-12-12 13:20-14:24 (v1.45; a MacBook Air M4, macOS 26.7.1, `main` at 46b23dc)

Found by the tester's report (the logs, `audit.jsonl`, `turns.jsonl`, `hearing.jsonl`, `jarvis doctor` and
`uv run pytest` on that Mac) and checked against the code here. Profiles below are made up ("Personal" is the one
`browser.profile` names, "Work" the one that has the extension). Order = priority. Settings that changed the
results, not bugs: Low Power Mode was on (most of the slow speech and the 14 s freezes; fine once off), and
Accessibility and Screen Recording were off for Jarvis.app at first.

### F388 — "Close Finder" quits Finder · fixed 2026-12-12
- **Seen:** 13:43:07 "close finder" → `app.close` → 13:43:23 "Closed Finder."; the Finder process started again at
  13:43:53 (macOS restarts it), and its windows were lost meanwhile.
- **Cause:** `apps.close_app` quits every Mac app (`_quit` → `macos_apps.quit_app`, AppleScript `quit`) unless it
  is hide-only; Finder is listed as an app (`macos_apps.EXTRA`) with no exception. Finder must never be quit.
- **Fix:** a short list of Mac apps that are closed by their windows only (Finder; check System Settings too):
  `close_app` skips `_quit` for them and uses `close_windows(targets)`. "Close everything" (and "… and shut
  down") must also never quit Finder.
- **Files:** `jarvis/hands/apps.py`, `jarvis/hands/macos_apps.py`, `jarvis/actions/desktop.py` (close everything).
- **Test:** on a fake Mac, "close Finder" sends no `quit`, only window closes; close everything leaves Finder running.
- **What changed:** `apps.WINDOWS_ONLY` (Finder): on a Mac its windows are closed and it is never quit, waited for or ended, also by close everything.
- **Test:** `test_macos_apps.py` "closing finder closes its windows and never quits it"; live: `usertests/macos.py --live`, step finder.

### F389 — The tests overwrote Chrome's real link to Open Browser Use on a Mac · fixed 2026-12-12
- **Seen:** after `uv run pytest` on the Mac (the second run, 13:52), browser control said "not connected" in every
  profile. Chrome's `NativeMessagingHosts/com.ifuryst.open_browser_use.extension.json` named an empty file in a
  pytest temporary folder; `jarvis doctor` still said "Chrome linked to Open Browser Use: yes".
- **Cause:** `tests/conftest.py` keeps tests off the real Chrome folder with `XDG_CONFIG_HOME`, which only Linux
  reads; on a Mac `paths.browser_dir()` is `~/Library/Application Support/Google/Chrome`, so the `chrome` fixture's
  `link()` (`tests/test_browser.py`) wrote into the owner's real Chrome. Same class as F362 (a link into /tmp).
- **Fix:** (1) the shared test setup pins the platform to Linux (`core.platform.system`) and points `HOME` at the
  test's folder, so no test can reach a Mac path (the Mac tests set "macos" themselves, with their own fakes);
  (2) `obu.link_problem()` also refuses a link to a program inside a temporary folder or not executable, so the
  doctor says so (see F391). Repair on the Mac now: `uv run python setup.py` (rewrites the link, keeps a backup),
  then restart Chrome.
- **Files:** `tests/conftest.py`, `tests/test_browser.py`, `jarvis/browser/obu.py`.
- **Test:** with the platform said to be a Mac, the browser tests write nothing under the real home; `link_problem`
  names a link to an empty file in a temporary folder.
- **What changed:** on a Mac the test setup pins Linux and gives every test its own home folder, so no test reaches `~/Library`; `obu.link_problem` names a real link to a program in a temporary folder.
- **Test:** `test_macos_fixes.py` "a real link to a program in a temporary folder is a problem".

### F390 — YouTube and web actions fail: the default Chrome profile has no extension · fixed 2026-12-12
- **Seen:** 13:48:29 and 14:09:46 `music.play` failed: "I can't control Chrome: Open Browser Use isn't installed
  there". The extension was only in "Work"; `browser.profile` named "Personal" (Chrome's `Default`). 13:47:18 the
  store page had been opened (`browser.setup`) in a third profile.
- **Cause:** `profiles.default()` returns the setting's profile whether or not it has the extension, and
  `obu.ensure` then refuses. Nothing says which profile does have it.
- **Fix:** when a request names no profile and the default has no extension, use the one profile that has it and
  say which once ("using Work: Personal has no browser control"); with none or several, the refusal names them.
  The first run asks which profile Jarvis uses when more than one exists. Now, by hand: install the extension in
  the default profile, or `jarvis set browser.profile <name>`.
- **Files:** `jarvis/browser/profiles.py`, `jarvis/browser/obu.py`, `jarvis/firstrun.py`.
- **Test:** default without the extension and one other profile with it → that profile is used and named.
- **What changed:** `actions/browser.py _one_that_can`: with no profile named and none being worked in, a default without the extension gives way to the one profile that has it (logged); with several, the refusal names them. Reached only where the request was refused before.
- **Test:** `test_macos_fixes.py` (4 tests).

### F391 — `jarvis doctor` says Chrome is linked when browser control can't work · fixed 2026-12-12
- **Seen:** 14:10 doctor: "Chrome linked to Open Browser Use: yes", 0 failures, while F389's link named an empty
  test file and F390's default profile had no extension.
- **Cause:** `firstrun.doctor_checks` checks only that the link names a file that exists (`obu.link_problem`).
- **Fix:** with F389's stricter `link_problem`, also add "default profile has Open Browser Use" (warn, naming the
  profiles that do).
- **Files:** `jarvis/firstrun.py`, `jarvis/browser/obu.py`.
- **Test:** doctor warns for a default profile without the extension, and for a link into a temporary folder.
- **What changed:** doctor's line "Open Browser Use in your default profile" (warn, naming the profiles that have it), and F389's stricter link check.
- **Test:** `test_macos_fixes.py` "the doctor warns when the default profile has no extension".

### F392 — The mic can stay open with no limit (109 s recorded, with Jarvis's own voice in it) · fixed 2026-12-12 (Mac only)
- **Seen:** 13:27:42 one recording of 109.35 s; it held Jarvis's own confirmation question ("say yes or no") and
  went out as a garbled request; Groq gave no answer within 3 s. Later 17.2 s and 11.3 s for short commands: the
  second press of the talk key is easy to miss.
- **Cause:** the talk key is a toggle (press again to send, `hands/shortcuts.py`); `Conversation.talk` opens the
  listener and nothing in `stt/listen.py` ends a recording by length or silence. Not Mac only.
- **Fix:** a longest recording (about 30 s, a setting), then the turn is sent as if the key was pressed again, and
  an end on long silence after speech (the hands-free silence check exists); while Jarvis is speaking a question,
  its own voice is not recorded (the barge-in already stops speech on open). The web UI and the menu-bar icon show
  the mic is open.
- **Files:** `jarvis/services/conversation.py`, `jarvis/stt/listen.py`.
- **Test:** a fake mic that never stops ends after the limit with one turn; silence after speech ends it sooner.
- **What changed:** `controls.limit_listening`: on a Mac a recording ends by itself after 60 s, as a second press; never for dictation or a phone; Linux unchanged. Not done: ending on silence, and keeping Jarvis's own question out of an open mic.
- **Test:** `test_macos_fixes.py` (3 tests).

### F393 — On a Mac, an app on another desktop or minimised counts as not open · fixed 2026-12-12
- **Seen (code):** `apps.windows_of` uses `desktop.windows()`, which on a Mac (`macos._all(hidden=False)`) keeps
  only windows on screen. So "close X" says "X isn't open" for an app on another desktop, in full screen elsewhere
  or minimised, and "open X" launches it again (for a minimised window `open -b` may show nothing: "didn't open a
  window in 10 seconds", suspected). During the report no normal window was on screen from a terminal although
  Terminal, Finder and Chrome had windows.
- **Fix:** `windows_of` asks for every window (`hidden=True`) on a Mac, keeping only real windows of the app
  (layer 0, a title or a real size, not the app's helper windows); `open_app` brings a minimised one back
  (`focus` already un-minimises).
- **Files:** `jarvis/hands/apps.py`, `jarvis/hands/macos.py`.
- **Test:** a minimised Calculator is found by close and by open; open un-minimises it instead of launching.
- **What changed:** on a Mac `apps.windows_of` also counts minimised windows and those on other desktops when none is on screen; a quit waits for every window to go.
- **Test:** `test_macos_apps.py` "a minimised app is open and comes back instead of starting again".

### F394 — On a Mac, opening an app that is already open needs Accessibility · fixed 2026-12-12
- **Seen:** 13:28:59 "open Finder" failed: "I need the Accessibility permission"; the "close" after it never ran.
  Worked once the permission was given (13:42:33, 3.5 s).
- **Cause:** `apps._bring_forward` → `desktop.focus` → `macos._element` → `macos_input.need_access()`; `open -b`,
  which needs no permission and brings an app forward too, is used only for an app with no window.
- **Fix:** on a Mac without Accessibility, bring the app forward with `open -b <bundle id>` and check it is in
  front; the permission is needed only for one window of several.
- **Files:** `jarvis/hands/apps.py`.
- **Test:** with Accessibility refused, opening an open app runs `open -b` and succeeds.
- **What changed:** `apps._mac_forward`: the window is raised with Accessibility, else `open -b` brings the app forward (no permission); done once a window of the app is in front.
- **Test:** `test_macos_apps.py` "without accessibility an open app comes forward with open -b".

### F395 — `jarvis doctor` doesn't check the Mac's permissions · fixed 2026-12-12 (v1.45 part 7)
- **Seen (code):** `firstrun.doctor_checks` treats "mouse control" as always fine on a Mac; Accessibility and Screen
  Recording are never checked although `macos_input.ax_trusted()` and `macos._screen_trusted()` exist. Both were
  off on the first run and only showed as failed actions (F394).
- **Fix:** part 7 (plan 03-macos.md §1.3): doctor lines for Accessibility, Screen Recording, Microphone and
  Automation, read from the Jarvis app (the permissions are the app's, not Terminal's), each with the System
  Settings link. Could be pulled forward alone, small.

- **What changed:** doctor asks the running Jarvis app for its Accessibility and Screen Recording (`firstrun_mac.doctor_lines`, the `permissions` command); the first run opens each missing one's page and restarts the app.
- **Test:** `test_macos_install.py` (doctor and wizard).
### F396 — 210 tests fail on a Mac · fixed 2026-12-12 (CI's Mac: 210 → 27 → 2 → 0 with F415)
- **Seen:** `uv run pytest` on the Mac: 2023 passed, 210 failed, 30 skipped, the same in two runs (CI's Mac job runs
  only `tests/test_macos*.py`, which pass).
- **Causes (from each failure's first lines):**
  - socket path too long (about 63 tests, more after them): `XDG_RUNTIME_DIR` is `tmp_path/run`, and a Mac's
    pytest folder (`/private/var/folders/…/pytest-of-…/…`) makes `jarvis.sock` longer than 104 characters;
  - the platform isn't pinned: tests reach the Mac code (`cmd+w` for `ctrl+w`, `caffeinate`, the Mac Chrome path,
    `osascript`, "test guard: Mac program reached", the real Accessibility check);
  - the real Mac leaks in: real Chrome profiles (F389), real apps (`/Applications` read for the app list, an app
    "didn't open a window"), `/proc` missing.
- **Fix:** in `tests/conftest.py`: pin `core.platform.system` to "linux", point `HOME` at the test's folder, and put
  the runtime folder in a short temporary folder (`tempfile.mkdtemp(dir="/tmp")`); then run the suite on the Mac
  again and treat what still fails as real bugs (look first at `test_share`, `test_handsfree`, `test_day`,
  `test_no_lock`, `test_proactive`, `test_screen_agent`). Then CI's Mac job runs the whole suite.
- **Files:** `tests/conftest.py`, `.github/workflows/tests.yml`.
- **Test:** the whole suite on CI's Mac.
- **What changed:** `tests/conftest.py _off_the_real_mac`: on a Mac, Linux pinned, a home folder and a short socket folder per test (`real_mac` tests left alone). CI's Mac job runs the whole suite as a report (continue-on-error) until it passes; then it becomes required.

- **Seen after the fix (CI's Mac, 12-12 09:50):** 2221 passed, 27 failed. Left: code that reads `sys.platform` or `/proc` directly (`desktop` backend choice, `keymouse` keys, the no-lock and port-owner checks, the phone's PC status), `sd_notify`'s socket under the long pytest folder, a Chrome found on the runner. Next: route those through `core.platform` or fakes, then make the CI step required.
- **What changed (second round):** the desktop backend's Mac detection and the app shortcut key (`rules.py` SHORTCUTS, filled in when a rule matches, not at import) go through `core.platform`; a `linux_only` marker skips on a Mac the tests that check Linux behaviour against `/proc`, sysfs or systemd (GitHub's Linux runs them); the tab-group test fakes Chrome's path. Once CI's Mac passes, its whole-suite step becomes required.
- **Last two (CI's Mac, 12-12 10:58):** the no-Homebrew installer test can't run on a Mac that has Homebrew (now `linux_only`), and F415's timer race. The whole suite is now a required step of CI's Mac job.
### F397 — A test can start the real Jarvis app on a Mac · fixed 2026-12-12
- **Seen (code):** `test_firstrun.py::test_no_service_means_start_it_by_hand` reaches `firstrun._start`'s Mac branch,
  which runs `open Jarvis.app` with a plain `subprocess.run`, outside the test guard (AGENTS.md §4, §6).
- **Fix:** F396's pinned platform keeps the test off it; `_start` also opens the app through a module-level
  `LAUNCH` the test setup blocks, as `reader.LAUNCH` is.
- **Files:** `jarvis/firstrun.py`, `tests/conftest.py`.
- **Test:** the first run on a fake Mac opens the app through the fake only.
- **What changed:** `firstrun.OPEN_APP`, blocked by the test setup.
- **Test:** `test_macos_launcher.py` "doctor and the wizard use the jarvis app on a mac".

### F398 — "Play X on YouTube. Play Y on YouTube." became one search · deferred (not the Mac's own: it would change Arch too; the owner asked for Mac-only fixes this round)
- **Seen:** 14:09:46 three "play … on YouTube" sentences in one turn matched `music.play` with all three as the query.
- **Cause:** `_music` (`brain/fastpath/web_rules.py`) uses `play (.+?) (?:on|in|from) (youtube…)` with `fullmatch`
  on the whole text, so the lazy group still swallows the earlier sentences; `_NOT_A_SONG` never sees "this song"
  inside the longer text. Not Mac only.
- **Fix:** a query holding another "play" or a sentence end is not a song: the rule returns None and Claude reads
  the turn (it asks which one, or plays the first).
- **Files:** `jarvis/brain/fastpath/web_rules.py`.
- **Test:** the three-sentence turn doesn't match the rule; one sentence still does.
- **What changed:** nothing yet.

### F399 — A failed rule action is spoken with a raw web address and the profile name · deferred (partly fixed 2026-12-12)
- **Seen:** 13:48 and 14:09 the rule path said "That didn't work: …" with the whole error: the Chrome Web Store
  address and the profile's name. The Claude path worded the same failure properly.
- **Fix:** the spoken failure drops web addresses and long ids (the full text stays in the log and the chat), and
  says "the setup page is open in Chrome" instead.
- **Files:** where the rule path words a failed action (`jarvis/services/conversation.py` / `actions/gate.py`).
- **Test:** an action failing with an address is spoken without it.
- **What changed:** the browser's refusal no longer carries the store's address (F390's change); other spoken failures still show the raw error, which is shared with Arch.

### F400 — Speech can gap whenever making a sentence is slower than playing it · deferred (partly fixed 2026-12-12)
- **Seen:** with Low Power Mode on, 3.3-7.8 s from reply text to the first sound and pauses between sentences
  (benchmark: 11 s of audio took 17-34 s at 8 steps, 8-10 s at 4 steps with 2 threads). Fine after Low Power Mode
  was turned off.
- **Cause (code):** `tts/streamer.py` makes only one clause ahead; in `say_stream` a clause that arrives while one
  is playing is made only after playback ends. `engine.pick` and `THREADS = 4` were tuned on a Ryzen and never
  measure this machine; no synthesis time is logged.
- **Fix:** keep making clauses while one plays (a small queue); log the time per clause; doctor warns on a Mac in
  Low Power Mode (`pmset -g` `lowpowermode 1`) and suggests 4 steps.
- **Files:** `jarvis/tts/streamer.py`, `jarvis/tts/engine.py`, `jarvis/firstrun.py`.
- **Test:** a slow fake voice: the next clause is being made while the first plays.
- **What changed:** doctor warns about Low Power Mode on a Mac (`firstrun._low_power_check`; test: `test_macos_fixes.py`). The voice streamer's one-clause lookahead is shared with Arch: waits for the owner.

### F401 — The event loop still does file and process work · deferred (not the Mac's own: shared with Arch)
- **Seen:** 13:20-13:35 (Low Power Mode on) 512 "loop was blocked" warnings, the longest 14.3 s; after the 14:08
  restart 12, none over 146 ms. Most dumps show no Jarvis code (the process got no CPU), but these are real and in
  the code: `config.get` reads and parses `config.toml` every time (`config.load`); a Keychain lookup runs
  `security` as a process (`config._from_keyring`) from the listener's prewarm and the web settings command; the
  WhatsApp community file is loaded in `realtime_checks`.
- **Fix:** cache the parsed config by the file's change time; look keys up once (cached, cleared when one is set)
  or in a thread; load the community file once per change.
- **Files:** `jarvis/core/config.py`, `jarvis/stt/listen.py`, `jarvis/services/whatsapp.py`.
- **Test:** many `config.get` calls read the file once; a changed file is read again.
- **What changed:** nothing yet.

### F402 — A question about the screen took 40 s · deferred (not the Mac's own: shared with Arch)
- **Seen:** 14:08:46 "what's happening on my screen": acknowledged at 2.5 s, `screen.read` 8 s, `screen.describe` 7 s,
  first reply text at 21.7 s, 40.5 s in all; reasoning was raised from low to medium for the turn. The answer was
  right.
- **Fix (to look at):** read and describe at once instead of one after the other, a smaller picture on a Retina
  screen (it is 2x), and keep reasoning low for "what's on my screen".
- **Files:** `jarvis/hands/screen.py`, `jarvis/brain/requests.py`, `jarvis/actions/` (screen actions).
- **Test:** timing in `usertests/macos.py --live`; a unit test that read and describe run together.
- **What changed:** nothing yet.

### F403 — An English command was heard as Hindi · deferred (not the Mac's own: shared with Arch)
- **Seen:** 13:29:08 the cloud heard "open finder close finder", Groq heard Hindi words before it and was preferred
  ("Groq heard hindi; the cloud only knows English"); the same choice at 13:43:08 and 13:48:26.
- **Fix:** when the cloud's English text is a full known command (a rule matches it) and Groq's adds only a few
  words around it, prefer the cloud.
- **Files:** `jarvis/stt/` (the referee).
- **Test:** the two texts above pick the cloud's.
- **What changed:** nothing yet.

### F404 — The web UI's Chrome and your Chrome have the same bundle id · deferred (suspected; needs a check on the tester's Mac, owner's call 2026-12-12)
- **Seen (code):** the web UI and the reader run as a second Chrome (`com.google.Chrome`, its own profile folder).
  "Open Chrome" (`open -b`) or "close Chrome" (AppleScript quit by bundle id) may reach that one instead of yours.
- **Check:** with only the web UI open, say "open Chrome" and "close Chrome"; the web UI must stay.
- **Fix if seen:** on a Mac, never quit by bundle id while Jarvis's own Chrome runs (close your Chrome's windows
  instead), and open your Chrome by its app path.
- **Files:** `jarvis/hands/apps.py`, `jarvis/hands/macos_apps.py`.

### F405 — "notification log unavailable: dbus-monitor isn't installed" at every start on a Mac · fixed 2026-12-12
- **Seen:** every start. Reading notifications is a Linux feature (`actions/inbox.py`, `dbus-monitor`); the Mac plan
  says nothing about it.
- **Fix:** on a Mac say once that reading notifications isn't available there (no warning at every start), and add
  it to the plan's limits (§9).
- **Files:** `jarvis/actions/inbox.py`, `docs/planning/platforms/03-macos.md`.
- **Test:** on a fake Mac the notification log isn't started and logs no warning.
- **What changed:** `inbox.start` on a Mac logs once that reading notifications isn't possible there (macOS allows no app to) and starts nothing; added to the plan's limits.
- **Test:** `test_macos_fixes.py` "the notification log isnt started on a mac".

### F415 — Two timers whose notifications fail together both log the failure · fixed 2026-12-12
- **Seen:** CI's Mac, 12-12 10:58: `test_a_failing_notification_is_logged_once_and_the_timer_still_fires` counted 2
  warnings (the slower runner fired the two timers at the same moment).
- **Cause:** each timer fires on its own thread (`threading.Timer`); `_fire` read `NOTIFY["ok"]` and set it to
  False in two steps, so two threads could both read True and both log. Harmless (one log line too many), on Linux too.
- **What changed:** the read and the set happen together under `timers._NOTIFY_LOCK`; only the first logs.
- **Test:** `test_hands.py` "two timers failing at once log it once" (holds both threads inside the failing command
  and slows the flag's read: fails every time without the lock).

### F414 — The hover bot never showed on a Mac · fixed 2026-12-12
- **Seen:** the owner, 12-12: no character on the Mac's desktop.
- **Cause:** the hover bot is a Quickshell program, which needs Wayland; `main.py` starts it only where
  `desktop.can("overlay")`.
- **What changed (D306):** `macos/companion/` runs the same character files with PySide6 (Mac only) in two floating
  windows; `main.mac_companion` starts it, and its windows are Jarvis's own (`macos.OWN_PIDS`).
- **Test:** `test_macos_fixes.py` (its place, its start, and the real QML offscreen where PySide6 is installed);
  live: `usertests/macos.py --live`, step hover bot.

## FROM THE OWNER, 2026-12-12 morning (the first Mac run's setup, fixed the same day)

### F406 — `uv` picked Python 3.15, which has no onnxruntime · fixed 2026-12-12
- **What changed:** `requires-python = ">=3.13,<3.15"` in `pyproject.toml`, and `uv.lock` again.

### F407 — The daemon crashed on a Mac: `time.CLOCK_BOOTTIME` is Linux only · fixed 2026-12-12
- **What changed:** `main.BOOT_CLOCK` falls back to `CLOCK_MONOTONIC`; CI's Mac job starts and stops the daemon and
  checks exit code 0 and no traceback. Test: `test_macos_launcher.py` "the boot clock".

### F408 — The testers' report failed: "'macos' is not a package" · fixed 2026-12-12
- **Cause:** `usertests/macos.py` hid the `macos/` folder. **What changed:** `macos/__init__.py` and
  `macos/launcher/__init__.py`.

### F409 — The Jarvis app had no icon · fixed 2026-12-12
- **What changed:** `macos/launcher/icon.png` (the arc reactor) becomes `AppIcon.icns` when the app is built.

### F410 — No Jarvis icon in the menu bar · fixed 2026-12-12
- **Cause:** the icon was made (launcher.log) but hidden beside the notch / by macOS 26's menu bar settings.
  **What changed:** opening Jarvis again shows its menu at the pointer (`applicationShouldHandleReopen`).

### F411 — The first run said `jarvis ui` and Super+Z, and doctor failed "Linux" on a Mac · fixed 2026-12-12
- **What changed:** Mac wording in the first run (Cmd+Option+Z, the menu's Open the web UI, `run.py ui`); doctor
  skips the Wayland, Hyprland and PipeWire lines and says "system kind".

### F412 — The web UI showed Hyprland's shortcut names on a Mac · fixed 2026-12-12
- **What changed:** shortcuts are shown and recorded the Mac's way (`shortcuts.shown`, `talk_key`), and the Mac's
  default is Cmd+Option (D305).

### F413 — The web UI didn't open from the Jarvis menu · fixed 2026-12-12 (works in the later run; cause not confirmed)
- **What changed:** the open is logged and Chrome's errors go to `~/Library/Logs/Jarvis/ui-chrome.log`. If it comes
  back, that log says why.

## FROM THE OWNER, 2026-12-12 00:06 (WhatsApp replies that miss the conversation)

### F385 — Replies by themselves miss what the conversation is about · fixed 2026-12-12
- **Seen:** Design Team (group 2). 23:53 Asha: "@Neha good work, everyone liked it, keep going"; 23:54 Jarvis replied
  by itself "thanks Asha, glad everyone liked it" (the praise was for Neha). 00:01 the owner wrote twice in a joke
  thread; 00:01 Neha: "Waah" to the owner's line; 00:03 Jarvis replied "haha thanks, it was decided yesterday" (a
  made-up fact, to a reaction, while the owner was in the chat). The owner: it doesn't get the context; it should
  read the earlier messages, the message it replies to and the replies around it.
- **Cause:** each check reads only the messages after the newest saved summary (2 and 5 messages here); everything
  before reaches the sorter only as summaries, and D125 keeps the last 3, which with checks every 1-5 minutes is
  about 15 minutes, not the hours planned. A reply shows 100 characters of its quote and no link to the message it
  answers. The rules call any reply to a ME line "for you", say nothing of a message tagging someone else, and no
  auto limit holds back while the owner is writing in that chat.
- **What changed (D304):** every check also reads up to 40 messages before the new ones as the conversation so far
  (the extension's `read` takes `context`; `read_new` marks old and new); summaries are kept for `summary_hours`
  (default 6, replacing `summary_keep`) and only those older than the messages read go to the sorter, and they stay
  when the summarised message is missing; each reply is linked to the line it answers, with its thread; new rules
  (context lines never sorted, a message to someone else is theirs, a reaction to the owner's line needs no reply,
  no new facts or stories); no auto reply while the owner typed in that chat in the last 10 minutes. With WhatsApp
  out of sight Chrome draws only the newest 10-20 messages (F130), so the context is often that many.
- **Files:** `extension/jarvis-whatsapp/content.js` (0.1.47), `jarvis/services/whatsapp_sort.py`,
  `whatsapp_notes.py`, `whatsapp.py`, `whatsapp_auto.py`, `whatsapp_learn.py`, `jarvis/actions/whatsapp.py`,
  `jarvis/whatsapp/community.py`, `jarvis/ipc/whatsapp_commands.py`.
- **Test:** `test_whatsapp_context.py` (6 new), `test_whatsapp_page.py` "a read with context gives the messages
  before the summary too", `test_whatsapp_notes.py` "rolling summaries sort what is new with the conversation
  before it".

### F386 — A message that tags someone else got a reply as if it were for the owner · fixed 2026-12-12
- **Seen:** 23:54 above. **Cause:** the sorting rules never said a message to someone else is for that person.
- **What changed:** the rule "a message that @mentions or replies to someone else is for that person: never answer,
  thank or agree in their place", with F385's thread links so the sorter sees who it is for.
- **Test:** `test_whatsapp_context.py` "the sorter is told who a message is for".

### F387 — A group read picked up messages from another chat · fixed 2026-12-12
- **Seen:** 12-12 00:09, `usertests/whatsapp.py --read 2`: the first 13 of 53 messages (00:03-00:08, a private
  conversation) came before the group's own messages of the day before, out of time order.
- **Cause (likely):** `content.js read()` takes every message row on the page and checks the open chat's name only
  when it opens it; when the chat on screen changes during the read (the owner using WhatsApp Web), the other
  chat's rows are read as the group's.
- **Found:** the window was being used at the time (frames drawn; out of sight it draws none), so the read switched
  the chat under the owner, who switched back.
- **What changed:** rows only from the open chat's own message panel; the chat's name checked before and after every
  scroll; a read whose chat changed fails with "WhatsApp is in use" and the check tries again later. Tried live
  12-12 00:30 (extension 0.1.47): the same read gave only the group's own messages, in time order.
- **Files:** `extension/jarvis-whatsapp/content.js`.
- **Test:** `test_whatsapp_page.py` "a read whose chat changes on screen is thrown away".

## FROM THE TESTS, 2026-12-11 23:00 (a test that read the real clock)

### F384 — The "WhatsApp closed while watching" test fails after 23:00 · fixed 2026-12-11
- **Seen:** `test_whatsapp_closed_while_watching_is_opened_again_after_a_while` failed in the full run at 23:17, with
  and without the change being made; it passed earlier the same day.
- **Cause:** `reopen_if_closed` (F376) rightly does nothing in quiet hours (from 23:00 by default), and the test used
  the real clock for that check.
- **What changed:** the test fixes quiet hours off, as the other WhatsApp tests already do. The code was right.
- **Files:** `tests/test_whatsapp_flows.py`.
- **Test:** the same test, now at any hour.

## FROM THE OWNER AND THE LOGS, 2026-12-11 and 2026-12-02/03 (WhatsApp asks again about what was answered)

### F381 — The hourly round-up asks about a message that was already answered · fixed 2026-12-11
- **Seen:** 12-11 21:17 a check of Design Team (group 6) found a question for the owner ("needs info"); Jarvis was
  quiet (full screen), so it was kept for the round-up. 21:41 Jarvis replied in that group by itself; 21:47 the group
  was read again and nothing needed the owner. 21:58 the round-up still asked: "WhatsApp: Shall we go through them?"
  with the 21:17 question as its only item. 17:23-18:13 (in a call) the same group was sorted six times and every
  "needs you" item was kept, most of them the same conversation; only a restart cleared them. The owner: it replied
  and still asks what to do, again and again.
- **Cause:** `whatsapp_auto.hold` and `merge` only ever add items; nothing takes out what a later check, a send or
  the owner's own reply (typed on the phone, which makes no unread count, so the group isn't even read again) has
  answered. Each saved summary's "Open" list is given back to the sorter on every later check too.
- **What changed:** each sort is shown what still waits for the owner in that group (round-up items, reply-loop
  items not yet asked, the summaries' open items) as `[w1]` lines and answers `settled`; settled items leave the
  round-up, the loop (the item being asked stays) and every summary's open list. Before a round-up, and before a
  check the owner asks for, each held group with something waiting is read again from its last summary and sorted
  under "--- nothing new ---", which only settles (D302).
- **Files:** `jarvis/services/whatsapp.py`, `whatsapp_sort.py`, `whatsapp_auto.py`, `whatsapp_reply.py`,
  `whatsapp_notes.py`.
- **Test:** `test_whatsapp_settle.py` "the round-up does not ask about a question answered since", "a later check
  settles what waits in the round-up and the loop", "answered questions leave the summaries' open lists", "the
  reply loop keeps the item it is asking about".

### F382 — A reply sent through Claude or the reply loop doesn't clear the same message waiting elsewhere · fixed 2026-12-11
- **Seen:** 12-11 15:07 a ready reply for Tech Wing (group 4) was kept for the round-up; 15:19 the group had moved
  on (3 newer messages); 15:59 the round-up offered the 15:07 draft and "go ahead" sent it, 52 minutes late.
  10:42-10:47 Events Team (group 2) was answered three times by voice and through Claude, while checks kept sorting
  it again and keeping more drafts.
- **Cause:** only the check's own item is marked `sent`; the same message kept by an earlier check, and a draft
  written before the chat moved on, are still offered. The send record (`SENT`) doesn't keep which message a reply
  answered.
- **What changed:** `SENT` keeps `reply_to`; a message a reply went to today (any way) is left out of the round-up,
  the offer and what the sorter is shown. A newer sort of a group keeps one item per message (the newest) and drops
  its older unsent drafts.
- **Files:** `jarvis/actions/whatsapp.py`, `jarvis/services/whatsapp_auto.py`, `whatsapp_reply.py`.
- **Test:** `test_whatsapp_settle.py` "a message replied to is not offered or said again", "a newer sort keeps one
  item per message and drops old drafts", "a made-up settled id is dropped".

### F383 — After "summarised message gone", the day's old tags are said again as new · fixed 2026-12-11
- **Seen:** 12-03 group 11 "tagged you" said at once at 12:21, 16:09, 16:13, 16:18 and 16:30; 16:13 and 16:30 came
  right after "summarised message gone; reading the day fresh". Still happening 12-11 16:34 and 21:35 (F307's
  find-by-words didn't catch these).
- **Cause:** `read_new` drops the summaries and gives the whole day back; with a hidden window the chat stays unread
  (F247), so the old messages land after "--- new ---" and are sorted as news.
- **What changed:** before the summaries are dropped, messages older than the newest summarised one are marked seen
  (`whatsapp_sort.mark_seen`) and go to the sorter before "--- new ---"; one in the same minute stays new, so a new
  message is never lost. Why the message isn't found (F307) is still unknown.
- **Files:** `jarvis/services/whatsapp_sort.py`.
- **Test:** `test_whatsapp_settle.py` "a day read again keeps what was summarised as background".

## FROM THE OWNER AND THE LOG, 2026-12-11 17:08-17:10 (a job for Claude Code: install an ISO into a VM)

### F377 — "Ask Claude Code to do what I asked you" sent only those words, and Jarvis gave up on the job · fixed 2026-12-11
- **Seen (made-up words, the same shape):** 17:08 "the Debian ISO is in Downloads, put it in a VM": Jarvis found the
  file, tried to read the `.iso` as a document (files.summarize: "I can't read .iso files") and answered that it
  couldn't. 17:10 "open Claude Code and ask Claude Code to do this, what I asked you, setting up the VM": Claude
  Code got exactly "do this what i asked you setting up the vm" and began with "I don't have the earlier
  conversation".
- **Cause:** F213 sent a pointing-back prompt to the coding desk only when the pointer was the WHOLE prompt ("check
  this issue"); "do this, what I asked you …" has more words, so the rule sent them as they were. Jarvis's own
  prompt had no word on work no tool covers, so it tried a file tool and stopped.
- **What changed:** `agent_rules._needs_the_desk`: "do this / that", "what I asked / told / said (you)", "as I said",
  "the above", "my last request" anywhere in a prompt send it to the coding desk, which writes it with the request
  they mean (it hears Jarvis's last answers, F366). Jarvis's prompt: work no tool covers (install software, set up a
  virtual machine) is offered to Claude Code with what Jarvis found, instead of trying to read files for it.
- **Files:** `jarvis/brain/fastpath/agent_rules.py`, `jarvis/brain/claude/prompts.py`.
- **Test:** `test_agent_questions.py` "a prompt that points back or holds a second request goes to the coding desk",
  "jarvis hands work no tool covers to claude code".

### F378 — "Ask Claude Code to do this and open Claude Code in an empty window" failed: "No Claude Code is running" · fixed 2026-12-11
- **Seen:** 17:09:27, rule agent.prompt with text "do this and open Claude code in some empty window"; no session ran.
- **Cause:** the prompt rule took everything after "ask Claude Code to" as the words to type, a second request too.
- **What changed:** a prompt holding another request ("and open / start / launch / close / switch …") goes to the
  coding desk, which starts the session where you said, with the task.
- **Files:** `jarvis/brain/fastpath/agent_rules.py`.
- **Test:** the same parametrized test as F377.

### F379 — "Open Claude Code and ask Claude Code to Y" was a start plus a typed prompt, not one start with a task · fixed 2026-12-11
- **Seen:** 17:10:10, agent.start, then agent.prompt typed into the new window 10 s later.
- **Cause:** D196's one-start rule knew only "… and ask IT to Y"; with the agent's name again, the sentence was split
  into two commands (D132), and a prompt typed into a fresh window was lost once before (D196).
- **What changed:** `_AND_TASK` takes the agent's name as well as "it".
- **Files:** `jarvis/brain/fastpath/agent_rules.py`.
- **Test:** `test_agent_questions.py` "open and ask the agent by name is one start and an empty window is an empty
  workspace".

### F380 — "In some empty window" was not an empty workspace · fixed 2026-12-11
- **Seen:** 17:09:27, "open Claude Code in some empty window": the words were not a place Jarvis knew.
- **Cause:** F210 knew "an empty workspace", "a free one", not "some empty window".
- **What changed:** `agent_jobs._EMPTY` takes "some" and "window(s)"; the coding desk's tool says "workspace or
  window".
- **Files:** `jarvis/actions/agent_jobs.py`, `jarvis/brain/claude/schemas.py`.
- **Test:** the same test as F379.

## FROM THE OWNER, 2026-12-11 (Watch my groups on, WhatsApp closed later)

### F376 — With WhatsApp closed, "Watch my groups" stopped checking without a word · fixed 2026-12-11
- **Seen:** 12:31 in `jarvis.log`: "periodic WhatsApp check: I couldn't check WhatsApp: WhatsApp isn't open (not
  opened for background work)". WhatsApp had been opened out of sight at start (D204), then closed. The owner
  asked how the checks work with WhatsApp closed, and chose that Jarvis open it again.
- **Cause:** a check nobody asked for never opens WhatsApp (F38), and WhatsApp was opened only at start or when
  "Watch my groups" is switched on (F244). Closed later, it stayed closed and every check was skipped, logged only.
- **What changed:** `services/whatsapp_window.py reopen_if_closed`, called once a minute by the periodic loop: while
  "Watch my groups" is on, WhatsApp that is gone (the extension isn't connected, or it is but the last command found
  no WhatsApp page, `channel.no_page`) is opened again out of sight, the same way as at start (through the gate, on
  the first empty workspace from 5, never focused). F38 is kept: only after it has been gone 5 minutes, at most one
  try in 10 minutes, never in standby or quiet hours, and `whatsapp.open_at_start` = false turns it off. The check
  then runs as soon as WhatsApp has connected. D300.
- **Files:** `jarvis/services/whatsapp_window.py`, `jarvis/services/whatsapp.py`, `jarvis/whatsapp/channel.py`.
- **Test:** `test_whatsapp_flows.py` "whatsapp closed while watching is opened again after a while", "whatsapp
  opens at start …" (a connected link with no page); `test_whatsapp.py` "connected but no whatsapp window …"
  (`no_page` set and cleared).

## FROM THE OWNER AND THE LOGS, 2026-12-10 afternoon (a voice session, 13:56 to 13:57)

### F373 — Deleting three files asked three times, once per file · fixed 2026-12-10
- **Seen:** 13:56 three episodes of a web series ("Gram Sabha" seasons 3 to 5) were found in Downloads. The owner
  said yes to the Trash, and Jarvis then asked "Move file 1 to the trash? Say yes or no.", then file 2, then file 3:
  three more questions, about 16 s apart. The owner: once I confirm the files, it should just remove them.
- **Cause:** `files.trash` took one file, so Claude made one call per file and the gate asked for each one (D174:
  your files always ask).
- **What changed:** `files.trash` (and the new `files.delete`, F374) take several files in one action: `all` (every
  file of the last find) or `pick` ("1, 3"). One action is one question. The gate's check freezes the exact paths
  before the question, so the yes acts on the files it named even if another find runs first. Claude's tool says to
  put several files in one call, and not to ask first when the owner already said to delete.
- **Files:** `jarvis/actions/file_edit.py`, `jarvis/actions/policy.py`, `jarvis/brain/claude/schemas.py`,
  `jarvis/brain/claude/tools.py`, `tests/test_files.py`.
- **Test:** `test_files.py` "several files are one trash action one question and one short line", "pick and undo
  bring every trashed file back", "the question names the files and the yes acts on exactly those".

### F374 — "Permanently delete them" was refused: Jarvis could only use the Trash · fixed 2026-12-10
- **Seen:** 13:56:37 the owner asked to delete the files for good; Claude answered that its file tool only moves
  files to the Trash and asked again whether to use the Trash.
- **Cause:** there was no permanent delete action (D152 chose the Trash only).
- **What changed:** `files.delete` deletes files or folders for good (a link is removed, never what it points to).
  It is "loss" and in `FILES_ALWAYS_ASK`: one yes or no at every level, and the question ends "(it can't be
  undone)". No undo. Never a main folder, the home folder or a hidden path. Claude uses it only when the owner says
  delete for good or permanently; otherwise the Trash (D297).
- **Files:** `jarvis/actions/file_edit.py`, `jarvis/actions/policy.py`, `jarvis/brain/claude/schemas.py`,
  `jarvis/brain/claude/tools.py`, `tests/test_files.py`.
- **Test:** `test_files.py` "delete is for good always asks and says it cannot be undone".

### F375 — Jarvis talked too much while deleting: long file names and its own words around each question · fixed 2026-12-10
- **Seen:** "Moving file 1, the Gram Sabha Season 5 episodes, to the trash needs your confirmation. Say yes or no.",
  then "Moved Gram Sabha S03 2024 Hindi DD5.1 224Kbps Completed Web Series HEVC 1080p ESub.mkv to the trash." read
  out in full.
- **Cause:** each result named the whole file name, and Claude was told to "ask briefly", so it wrapped the gate's
  question in words of its own.
- **What changed:** names are said short (the first 3 words of a long name: "Gram Sabha S03"); several files are
  "3 files" in the result ("Moved 3 files to the trash."). Claude is told to say the gate's question word for word,
  with nothing before or after it.
- **Files:** `jarvis/actions/file_edit.py`, `jarvis/brain/claude/tools.py`, `tests/test_files.py`.
- **Test:** the F373 test checks the question names "Gram Sabha S0…" without the release details and the one-line
  result.

## FROM THE OWNER AND THE LOGS, 2026-12-09 evening (from the phone, 20:03 to 20:05)

### F370 — "Close YouTube" said "YouTube isn't open" while the song played on in Chrome · fixed 2026-12-09
- **Seen:** 20:03 "open YouTube on workspace 2 in my personal profile and play Kesariya" played the song in a Chrome
  tab. "Close YouTube" (twice, 20:03:41 and 20:03:52) ran `app.close` and answered "YouTube isn't open."; the song
  kept playing.
- **Cause:** "YouTube" is also Omarchy's YouTube web app (its own window). `app.close` looked only for that window;
  the song Jarvis plays is in an ordinary Chrome tab (`music.play`), so nothing was found.
- **What changed:** when a web app has no window of its own, `app.close` closes its site's tabs (and subdomains, so
  YouTube Music too) in every connected Chrome profile, through `Page.close` as F367 does. WhatsApp Web is never
  closed this way (D204). With no such tab either, it still says "isn't open".
- **Files:** `jarvis/actions/desktop.py`, `jarvis/actions/browser.py`, `tests/test_music.py`.
- **Test:** `test_music.py` "close youtube closes its chrome tabs when the web app isn't open".

### F371 — "Switch to workspace 2 and close Claude Code" left the Claude Code job running · fixed 2026-12-09
- **Seen:** 20:04 Jarvis started Claude Code in the Jarvis folder on workspace 2. 20:05 "switch to workspace 2 and
  close claude code" switched, then asked and ran `app.close` "Claude Code", which did nothing; the job stayed in
  `agents.json`.
- **Cause:** the agent rule for closing needed "job", "session" or "agent tab" after the name. "close claude code"
  fell through to the app rule, which found Omarchy's own Claude Code launcher (not open) instead of Jarvis's job.
- **What changed:** "close claude code" / "close codex" (the name alone, or with "window" / "tab") is `agent.close`.
  It still closes only a job Jarvis started; the owner's own session is left open with a reason. Plain "close
  claude" stays the Claude desktop app.
- **Files:** `jarvis/brain/fastpath/agent_rules.py`, `tests/test_agent_jobs.py`.
- **Test:** `test_agent_jobs.py` two new rule rows, "switch and close claude code closes the job not an app".

### F372 — A song started by a turn that was cut off was saved in the next turn · fixed 2026-12-09
- **Seen:** the "play Kesariya" turn was saved with "On it." and only the workspace switch; its `music.play` (done at
  20:03:42) was saved in the next turn, "close YouTube", which never played anything. The log line said
  `tool web (None)`.
- **Cause:** a new press on the phone at 20:03:38 cut off the play turn (as it should). But Claude's tool calls run
  outside the turn's task, so the play went on, and when it finished `learning.acted` wrote it into whatever turn
  was current: the next one.
- **What changed:** a brain's tool step remembers the turn it began in. An action that finishes after that turn has
  ended is logged ("… finished after its turn ended") and still counts for "close it", but is not added to the turn
  now running.
- **Files:** `jarvis/services/brain_turn.py`, `jarvis/services/learning.py`, `tests/test_learning.py`.
- **Test:** `test_learning.py` "an action finishing after its turn is not written into the next turn".

## FROM THE OWNER AND THE LOGS, 2026-12-09 afternoon (a voice session, 14:03 to 14:38, and the shutdown after it)

### F364 — "Close all the apps and shut down my computer" took 28 s · fixed 2026-12-09
- **Seen:** 14:38:21 the close-all countdown; the windows were gone in about a second, yet the action finished only at
  14:38:46 and the PC shut down after that.
- **Cause:** after the windows close, F209 waits for each app to quit by itself before the shutdown, up to 15 s.
  Chrome never does: it keeps running for its background apps. So every close-all with Chrome open waited the full
  15 s, then (F335) asked Chrome to quit and waited again.
- **What changed:** the wait for an app to quit by itself is 1 s (`QUIT_ALONE_S`); then it is asked to quit
  (SIGTERM, as at a logout: Chrome still saves its tabs, so F209 stays fixed) and given up to 10 s. The shutdown
  follows as soon as it has quit, a few seconds in all.
- **Files:** `jarvis/actions/desktop.py`, `tests/test_hands_windows.py`.
- **Test:** `test_hands_windows.py` "close all then shutdown asks a lingering app to quit within seconds" (real waits).

### F365 — At the shutdown Jarvis did not stop within the system's 2 s and was killed · fixed 2026-12-09
- **Seen:** the system journal: 14:38:47 "Stopping Jarvis voice assistant", 14:38:49 "State 'stop-sigterm' timed
  out. Killing." Jarvis's own log has no line at all from the stop (normally "jarvis stopped in 0.0 s").
- **Cause:** the sound server (PipeWire) stops at the same moment as Jarvis. The stop closes the speaker's stream
  on the event loop; a close that hangs on a sound server going away blocks the loop, so no time limit
  (`stop_step`) can fire and nothing more is logged.
- **What changed:** the speaker's stream is closed in its own thread and given 1 s (`CLOSE_WAIT_S`); a stuck close is
  left behind with a warning. The signal is logged at once ("stop asked (SIGTERM)"), so a stop the system has to
  kill still shows that it began.
- **Files:** `jarvis/audio/output.py`, `main.py`, `tests/test_tts.py`.
- **Test:** `test_tts.py` "a sound server that hangs cannot hold up the stop".

### F366 — The coding desk did not know what Jarvis had said just before ("I don't have that earlier message") · fixed 2026-12-09
- **Seen:** 14:34 "open the control panel" was answered by Haiku: "I can't find a web control panel among my
  actions". 14:35 "ask Claude Code to check the problem you just found" went to the coding desk, which answered
  "I don't have that earlier message about the web UI command, could you repeat it?"
- **Cause:** the coding desk is its own Claude process (D182) and sees only its own conversation. D226 tells Haiku
  and Sonnet what the other answered, but the coding desk was left out of it.
- **What changed:** the coding desk is part of D226's handover both ways: on its next request it is told, once, the
  last answers of Haiku and Sonnet, and they are told its answers.
- **Files:** `jarvis/brain/orchestrator.py`, `tests/test_failover.py`.
- **Test:** `test_failover.py` "the coding desk hears what the other models answered and tells them".

### F367 — "Close my work profile" closed only the one tab Jarvis had opened · fixed 2026-12-09
- **Seen:** 14:32 Jarvis opened Gmail in the Work profile; 14:33 "close my work profile" answered "I've closed the
  work profile tab": the Gmail tab only. The other tabs and the window stayed.
- **Cause:** `browser.close` closes only the tabs Jarvis opened (browser control never touches your own tabs).
  There was no way to close a whole profile.
- **What changed (D295):** `browser.close` with `all` closes every tab of the named profile one by one (CDP
  `Page.close`), so Chrome closes that profile's window when the last one goes; WhatsApp Web stays open, because the
  WhatsApp assistant reads through it. "close my work profile", "close Chrome in my work profile" and "close all
  the tabs in my work profile" reach it without a model; Claude's browser tool has `all` too. Checked live: a test
  tab opened and closed through `Page.close`.
- **Files:** `jarvis/actions/browser.py`, `jarvis/brain/fastpath/web_rules.py`, `jarvis/brain/claude/schemas.py`,
  `jarvis/brain/claude/tools.py`, `tests/test_browser.py`.
- **Test:** `test_browser.py` "closing a whole profile closes every tab one by one but WhatsApp", three new rule rows.

### F368 — No voice command opened the web UI ("I can't find a web control panel") · fixed 2026-12-09
- **Seen:** 14:34 "open web UI control panel of Jarvis" got "I can't find a web control panel for Jarvis among my
  actions"; `find_action` found nothing.
- **Cause:** the web UI opened only from Super+Shift+J, `python run.py ui` and the bar panel's button; there was no
  action for it.
- **What changed (D295):** a `ui.open` action (`view`, an optional page) that the daemon connects to the same opener
  as `run.py ui`; fast-path words "open the control panel / web UI / dashboard (of Jarvis) (on settings)".
- **Files:** `jarvis/actions/builtin.py`, `jarvis/brain/fastpath/system_rules.py`, `main.py`, `tests/test_actions.py`.
- **Test:** `test_actions.py` "the control panel opens by voice".

### F369 — The history said "close nothing (no windows open)" for a close-all that closed two windows · fixed 2026-12-09
- **Seen:** the 14:38 turn's action was saved as "close nothing (no windows open) and then shut down the computer";
  Jarvis had said "Close 2 windows on 2 workspaces (Claude, Chrome) and then shut down".
- **Cause:** the turn's history described the action again after it ran, when the windows were already gone.
- **What changed:** the gate keeps the words it said or asked (`Action.said`), and the history saves those.
- **Files:** `jarvis/actions/registry.py`, `jarvis/actions/gate.py`, `jarvis/services/learning.py`,
  `tests/test_hands_windows.py`.
- **Test:** `test_hands_windows.py` "the history keeps the close-all words said before it ran".

## FROM THE OWNER AND THE LOGS, 2026-12-09 (browser control: "the extension isn't connected")

### F362 — Every browser task failed after a restart: a test run had pointed Chrome at a program in /tmp · fixed 2026-12-09
- **Seen:** 2026-12-09 14:03 "play some lo-fi on YouTube" failed with "the extension in profile Default didn't
  connect within 25 s", and 14:11 "check my mail in the work profile" failed the same way in another profile. The Open Browser Use extension had not connected once since the PC was restarted at 04:51 (the WhatsApp
  extension in the same Chrome connected at 11:14); `/tmp/open-browser-use` (its sockets) did not exist.
- **Cause:** Chrome's link file for the extension (`~/.config/google-chrome/NativeMessagingHosts/
  com.ifuryst.open_browser_use.extension.json`) named `/tmp/pytest-of-…/test_kayras_own_gesture_suites0/jarvis-home/
  bin/open-browser-use`. On 2026-12-08 14:31 a test imported `usertests/gesture.py`, whose first line is
  `setup.ensure_venv()`, while `.venv` was being rebuilt; that ran the whole `setup()` inside pytest, with the test's
  temporary `JARVIS_HOME` but the real home folder, and `install_browser()` pointed the real Chrome at the test's
  copy of the program (the good link was kept as a `.bak`). It kept working until the restart emptied /tmp; after it,
  Chrome had no program to start, so the extension never connected in any profile.
- **What changed:** (1) `setup.ensure_venv()` does nothing inside a test run (`PYTEST_CURRENT_TEST`, inherited by
  programs a test starts), so a test can never install anything. (2) `install_browser()` never links the real Chrome
  folder to a program inside the temporary folder. (3) The owner's link was repaired with `install_browser()` (the
  broken one kept as a `.bak`); the extension connected seconds later, without restarting Chrome, and
  `python usertests/browser.py` passed.
- **Files:** `setup.py`, `tests/test_setup.py`.
- **Test:** `test_setup.py` "a usertest imported by a test never runs setup", "the real Chrome is never linked to a
  program in a temporary folder".

### F363 — The setup checklist said "linked" for a link to a missing program, and Jarvis waited 25 s for nothing · fixed 2026-12-09
- **Seen:** with F362's broken link, the Browser setup checklist showed browser control as installed and linked, and
  each browser task opened a Chrome window and waited 25 s before failing with no reason.
- **Cause:** the checklist (`setup_status`) checked only that the link file existed, not that its program was
  there; `obu.ensure()` never looked at the link at all.
- **What changed:** `obu.link_problem()` reads Chrome's link and says plainly what is wrong (missing, unreadable,
  or naming a program that is gone; each ends "run python setup.py"). `ensure()` says it at once instead of opening
  a window and waiting 25 s; the checklist shows "linked" only for a working link; `jarvis doctor` has a "Chrome
  linked to Open Browser Use" line.
- **Files:** `jarvis/browser/obu.py`, `jarvis/services/browser.py`, `jarvis/firstrun.py`, `tests/test_browser.py`.
- **Test:** `test_browser.py` "a broken Chrome link is said at once without opening a window", "the setup checklist
  says what is missing".

## FROM THE OWNER, 2026-12-09 (the website's deploy)

### F361 — The website's deploy failed: "No artifacts named github-pages were found" · fixed 2026-12-09
- **Seen:** the Website workflow after merging v1 (run 48256092938): the upload step finished ("Artifact github-pages
  has been successfully uploaded"), then `deploy-pages` found 0 artifacts. Re-running it failed the other way:
  "Multiple artifacts named github-pages", because the first attempt's artifact had appeared by then.
- **Cause:** the deploy asked for the artifact a second after the upload, in the same job, and GitHub's artifact list
  hadn't caught up yet. Not the site or the build: the same workflow had passed four times before.
- **What changed:** a fresh run by hand published the site (run 48256683123). The workflow is now two jobs, as
  GitHub's own Pages workflow has them: `build` uploads, `deploy` (`needs: build`) starts once the upload is
  finalized. A failed deploy is fixed with a new run (Actions → Website → Run workflow), never a re-run of the
  same one.
- **Files:** `.github/workflows/pages.yml`.
- **Test:** `test_site.py` checks the workflow builds and publishes; the next push to main checks the two jobs.

## FROM THE OWNER, 2026-12-09 (the website's demo videos)

### F358 — The desktop demo: Jarvis said OpenCode had finished while OpenCode was still working · fixed 2026-12-09
- **Seen:** in the desktop demo video, OpenCode starts its task and Jarvis says "OpenCode finished. It added tests
  for the parser, and they all pass" while OpenCode still shows its spinner and "esc interrupt", with no answer on
  screen.
- **Cause:** the recorder (`usertests/videos/scenes.py`) took OpenCode as done once its new test file had been quiet
  for 12 seconds. OpenCode was then still running the tests and writing its answer, and the cut ended 3 s before
  that guess. "On it" was also said 1.2 s after the launch, before OpenCode showed the task.
- **What changed:** the recorder waits for OpenCode's own end of turn, the `idle` message in its session database
  in the sandbox home (`opencode_done`, read-only, at most 3 minutes); its answer stays on screen 3 s before Jarvis
  speaks, and "on it" waits 3 s until OpenCode shows the task. Checked in the new video: "8 tests ran successfully"
  is on screen before Jarvis says it finished.
- **Files:** `usertests/videos/scenes.py`.
- **Test:** `test_site.py` "video waits for OpenCode to finish".

### F359 — The phone video: a teal line along the screen's edge, and the phone too low · fixed 2026-12-09
- **Seen:** in the phone app video, a thin teal line ran down the right edge of the phone's screen and showed at its
  bottom corners; the phone's bottom nearly touched the frame while it had room above; a black band sat between the
  status bar and the app.
- **Cause:** the app's window kept Hyprland's border (Omarchy's teal), which the drawn bezel did not fully cover; the
  phone was placed at y 64 for a height of 812, so 21 px above and 11 px below on the 900 px logical screen; the
  status bar was drawn black over an app whose top is #161616.
- **What changed:** the window rule turns off the border, rounding and shadow; the phone is 790 tall at y 70,
  centred (27 px above and below); the status bar takes the app's top colour and the camera hole is dark.
- **Files:** `usertests/videos/scenes.py`, `usertests/videos/phone.qml`.
- **Test:** checked in the new video's frames (a stage drawing has no automated test).

### F360 — The desktop demo said "Good evening" over a deck that said "Good morning" · fixed 2026-12-09
- **Seen:** found while checking the new videos: filmed at 11 in the morning, the deck showed "Good morning" and the
  voice said "Good evening".
- **Cause:** the spoken greeting was fixed text; the deck and the phone greet by the clock.
- **What changed:** the line is "{greeting}, {name}", the greeting picked by the deck's own rule when the voices are
  made (`voices.greeting`), just before filming.
- **Files:** `usertests/videos/voices.py`.
- **Test:** `test_site.py` "video greeting matches the deck".

## FOUND WHILE COMMITTING THE WEBSITE, 2026-12-08

### F357 — The privacy hook crashed on a staged video or font, so the commit could not be made · fixed 2026-12-08
- **Seen:** committing the website (v1.43) stopped in the pre-commit hook with `UnicodeDecodeError: 'utf-8' codec
  can't decode byte 0xe4`; nothing was committed.
- **Cause:** `privacy_check.py`'s staged check read every staged file as UTF-8 text (`git show :<file>` with
  `text=True`). The website's videos and fonts were the first binary files staged; `--all` already skipped such files.
- **What changed:** staged files that aren't UTF-8 text are skipped like `--all` skips them, and git's output is
  decoded with stray bytes replaced, so no file or log can crash a hook again. Text files beside them are still
  checked.
- **Files:** `privacy_check.py`.
- **Test:** `test_privacy_check.py` "a staged video or font is skipped, not a crash".

## FROM THE OWNER, 2026-12-08

### F356 — Restart in the web UI closed the web UI's window and it never came back · fixed 2026-12-08
- **Seen:** Restart from the web UI: Jarvis restarted, but its web UI window closed instead of reconnecting. It had
  to be opened again by hand.
- **Cause:** the window is a Chrome app window that the daemon itself starts (`open_ui` from the bar panel, the
  reader). Started by the daemon, that Chrome lived inside `jarvis.service`, and `systemctl restart jarvis.service`
  stops every process in the service, the window too. The page itself was ready to come back: the login token is
  kept across restarts and the port is waited for (F324).
- **What changed:** `web.open_command()` starts the window in a systemd scope of its own (`systemd-run --user
  --scope`) when Jarvis runs as the service (INVOCATION_ID set), so a restart leaves it open on the same address and
  it reconnects by itself. From a terminal (`python run.py ui`) nothing changes. Checked live: a process started
  this way kept running after its parent service was stopped. (A window opened before this fix still lives in the
  service and closes at the first restart; after that it stays.)
- **Files:** `jarvis/ipc/web.py`.
- **Test:** `test_companion.py` "the window outlives a restart of the service".

## FROM THE OWNER'S LOG, 2026-12-06 13:19 to 20:00 (songs, Meet, close all then shut down)

### F333 — "Open YouTube Music and play <song>" was taken for a file · fixed 2026-12-06
- **Seen:** 13:19:45 "Open YouTube Music and Play Kesariya Song" -> rule `files.open` -> "I didn't find a file
  called 'youtube music and play kesariya'". Then "Play Kesariya song" went to Claude, which tried the player
  of a video that wasn't open (`web.youtube` failed: "no YouTube video is open in Chrome") and asked instead of
  searching.
- **Cause:** "song" and "music" are file types for `files.open`, so "open <anything> song" was a file. And no
  action played a song by name: it took a search, a click and the player, in three tool calls.
- **What changed:** a new action `music.play` {query, site} finds the song on YouTube Music (or YouTube), opens it
  and starts it, done only when the player says it is playing. Rules: "open YouTube Music" opens the site; "open
  YouTube Music and play X", "play X on YouTube Music", "play X song" are `music.play`; "play the music" stays the
  player. `files.open` no longer takes a name with youtube, spotify, "and" or "play" in it. Claude's web tool has
  op play.
- **Files:** `jarvis/actions/music.py` (new), `jarvis/brain/fastpath/web_rules.py`,
  `jarvis/brain/fastpath/system_rules.py`, `jarvis/brain/claude/schemas.py`, `jarvis/brain/claude/tools.py`,
  `jarvis/services/conversation.py`.
- **Test:** `test_music.py` (all four).

### F334 — The song was loaded but never played; later "play the music" found no video · fixed 2026-12-06
- **Seen:** 13:20 the search and the click opened the song and Claude said "Playing", but it sat paused. 13:33
  "switch to the workspace where the music was playing and play the music": `web.youtube` failed "no YouTube video
  is open in Chrome" and `window.focus_title` found no tab named after the song. The phone's play button worked.
- **Cause:** Chrome doesn't start a video in a tab nobody clicked, and `video.play()` from Jarvis had no click's
  permission. And the player controls looked only for youtube.com watch pages, not music.youtube.com.
- **What changed:** play runs with a click's permission (`obu.evaluate(gesture=True)`, CDP `userGesture`);
  `music.play` presses play until the player says it is playing; YouTube Music watch pages count as the player.
- **Files:** `jarvis/browser/obu.py`, `jarvis/browser/skills.py`, `jarvis/actions/music.py`.
- **Test:** `test_music.py` "a song is found, opened and really playing", "youtube music tabs count as the
  player". Checked live: the first result's link is found on the real YouTube Music and YouTube search pages.

### F335 — "Close all the apps and then shut down" refused: "google, com__ are still quitting" · fixed 2026-12-06
- **Seen:** 14:09:20, after the fingerprint: "Closed 3 windows. google, com__ are still quitting, so I didn't shut
  down". A plain "shut down" right after worked.
- **Cause:** Chrome keeps running for its background apps when its last window closes, so F209's wait for it to quit
  ran out after 15 s every time. And the names were cut from the window class badly (google-chrome -> "google",
  chrome-web.whatsapp.com__-Default -> "com__").
- **What changed:** an app still running after the wait is asked to quit by its own process id (SIGTERM, the way a
  logout asks), then gets 5 s more; only one that still won't quit stops the shutdown. Names are spoken plainly
  ("Chrome", "Whatsapp"), one per app.
- **Files:** `jarvis/actions/desktop.py`, `jarvis/hands/apps.py`.
- **Test:** `test_hands_windows.py` "an app that keeps running after its windows close is asked to quit", "window app
  names are said plainly", "an app still quitting stops the shutdown" (now one that ignores the request).

### F336 — "Join this meet" said it failed, but the call was joined · fixed 2026-12-06
- **Seen:** 15:04:41 "Join this meet and turn off my camera" -> 15:05:07 "I pressed Join, but I don't see the call
  yet". At 15:05:02 the log already had "mic in use by Google Chrome input" and "in a call on Meet".
- **Cause:** joining took about 20 s, and Meet hides its bar (and the Leave button Jarvis looks for) while the mouse
  is still; the page check ran out first.
- **What changed:** Chrome starting to record after the click (it wasn't before) counts as being in the call.
- **Files:** `jarvis/actions/web_skills.py`.
- **Test:** `test_web_skills.py` "a join counts when chrome takes the mic even if meet hides its bar".

### F337 — "End this meet for everyone" said the call was still on · fixed 2026-12-06
- **Seen:** 16:05:30 (heard as "sent this meet for everyone") -> 16:05:49 "I pressed Leave, but the call is still
  on"; the call ended 13 s later.
- **Cause:** after "End the call for everyone" Meet can ask once more in a box with its own "End call" button, and
  the 5 s wait ran out while it was open.
- **What changed:** that box's End button is pressed too; the wait is 8 s; the call letting go of the mic counts
  as ended.
- **Files:** `jarvis/actions/web_skills.py`.
- **Test:** `test_web_skills.py` "ending for everyone answers meets last question".

### F338 — "Tell me the last few chats of that group" can't be answered word for word · deferred
- **Seen:** 13:32:18 "tell me what's going on in the Design Team group, the last few chats" -> Claude gave the summary and said "I can't read out the individual messages".
- **Cause:** the WhatsApp tool has summaries, links and sends, but no op that gives the last messages as written.
- **Why deferred:** `jarvis/services/whatsapp.py` is at 599 lines (the limit is 600); it has to be split before a new
  op goes in. The extension's `read` command already returns the messages.

### Also in this log
- 12-05 23:00:44 "and more." from a 1.1 s clip, heard by Groq alone, went to Claude: F329 now asks about it.

## FROM THE OWNER, 2026-12-08 (copying commands; the bot in screen shares)

### F354 — Commands shown to be copied had no Copy button · fixed 2026-12-08
- **Seen:** the Devices page's firewall commands ("sudo ufw allow from 192.168.1.0/24 …") had to be selected by hand;
  the same everywhere a command or code was shown.
- **Cause:** commands were plain `<code>` text; only the browser setup steps had Copy buttons, and code blocks in the
  answer readers had none.
- **What changed:** a shared `CopyCode` component (a command with its own Copy button, boxed or inline in a sentence)
  for every command the web UI shows (Devices, the offline banner, the login hint, Safety's `ctl level`); one
  `copyText()` helper with a fallback when the clipboard API refuses; a Copy button on every code block in the web
  answer reader and in the bar's reader.
- **Files:** `ui/web/src/components/CopyCode.vue` (new), `ui/web/src/jarvis.js`, `ui/web/src/pages/Devices.vue`,
  `ui/web/src/pages/Safety.vue`, `ui/web/src/App.vue`, `ui/web/src/components/BrowserSetup.vue`,
  `ui/web/src/Reader.vue`, `ui/quickshell/ReaderBlock.qml`.
- **Test:** `test_web_ui.py` "every shown command has a copy button" (and the build).

### F355 — In a screen share people saw a big black dot instead of the hover bot · fixed 2026-12-08
- **Seen:** while sharing the whole screen on Meet, the others saw a black dot where the hover bot was.
- **Cause:** the bot was hidden from shares by default (`companion.show_in_shares` off), and Hyprland hides a surface
  by painting it black; the login rule in bindings.lua also hid it whenever config.toml didn't say "true".
  (Checked 12-08: with the setting on, a screen capture shows the character.)
- **What changed (D270, the owner's choice):** shown in shares by default; the login rule hides it only when the
  file says `show_in_shares = false`.
- **Files:** `jarvis/core/config.py`, `setup.py`, `ui/quickshell/Panel.qml`, `docs/subsystems/companion.md`.
- **Test:** `test_companion.py` "the character is shown in screen shares by default", "the share rule is
  switchable and reads the setting".

## FROM THE OWNER'S LOG, 2026-12-07 22:01 (times said after a call)

### F353 — Clock times were said as odd sounds ("22:00 to 22:01") · fixed 2026-12-07
- **Seen:** 22:01:01 "released 1 held (in a call)": the summary "While you were in the call on Meet, 22:00 to
  22:01 …" was spoken with garbled sounds where the times were.
- **Cause:** the summary (and focus, study and other lines, and Claude's answers) write times as "HH:MM", and the
  voice model can't read a colon time; nothing turned it into words before speaking.
- **What changed:** `tts/spoken.py` says every clock time as people do, on a twelve-hour clock: "21:47" -> "nine
  forty-seven PM", "22:00" -> "ten PM", "9:05 am" -> "nine oh five AM". Durations like 00:12:34 and ratios stay as
  written. Only the sound changes; captions, the Chat page and the reader keep "22:00".
- **Files:** `jarvis/tts/spoken.py`.
- **Test:** `test_spoken.py` "clock times are said as people say them", "things that only look like times are left
  alone".

## FROM THE OWNER'S LOG, 2026-12-07 21:26 (leaving with the phone)

### F352 — "You've left with your phone. Shall I lock the PC?" was asked on the PC nobody was at · fixed 2026-12-07
- **Seen:** 21:26:41 and 21:47:32 "left with the phone: asked about the lock" -> a gate question
  `session.lock` (proactive), shown on the PC, where nobody was to answer it.
- **Cause:** D199 made leaving a question. It shows on the PC, and reaches the phone only when its app is open or
  ntfy is set up, so the one person who could answer had just left.
- **What changed (D267):** leaving locks the PC through the gate (`session.lock`, origin proactive) and the phone's
  bell gets "Jarvis locked your PC". No-lock and an already locked PC still skip it; a safety level that asks for a
  lock still asks, on the bell.
- **Files:** `jarvis/services/presence.py`, `jarvis/services/delivery.py`, `docs/overview/decisions.md`,
  `docs/planning/proactive-jarvis.md`.
- **Test:** `test_presence.py` "leaving with the phone locks the pc once and tells the phone", "when the gate asks
  about the lock the phone is not told it was locked".

## FROM THE OWNER'S LOG, 2026-12-07 19:00 (joining a Meet opened by hand)

### F351 — "Join this meet" pressed Join three times and never got into the call · fixed 2026-12-07
- **Seen:** 19:00:12 "join this meet and turn off my camera" (the owner had typed the Meet link into the address bar
  and was on the join page) -> `web.call` join failed after 25 s, "I pressed Join, but I don't see the call yet";
  19:00:51 and 19:01:26 the same through Claude. Then Claude opened the Meet home page and no call tab was left to
  join; at 19:03 the code was opened by Jarvis in a fresh tab and the same join worked in about a second.
- **Cause:** the join page still showed its Join button 25 s later, so the one press had done nothing, and each try
  repeated that same single press. The log said only "pressed Join", not what was pressed, how, or what the page
  showed, so why the click did nothing can't be read back (no live repro yet).
- **What changed:** Join still on the page 4 s after a press is pressed again: a click, then Enter on the focused
  button (a real key event), three presses at most. Each press is logged (button, try, click point or key), and a
  failure logs the page's buttons. The call controls moved from `web_skills.py` (595 lines) to `calls.py`; the
  shared "act on your tab" helper is `browser/act.OnTab`.
- **Files:** `jarvis/actions/calls.py` (new), `jarvis/actions/web_skills.py`, `jarvis/browser/act.py`,
  `docs/subsystems/browser.md`.
- **Test:** `test_web_skills.py` "a join press that did nothing is pressed again" (and the call tests, now on
  `calls`).

## FROM THE OWNER'S LOG, 2026-12-07 14:23 ("restart yourself" restarted the computer)

### F350 — "Restart yourself" with extra words restarted the whole computer · fixed 2026-12-07
- **Seen:** 14:23:53 from the phone, "Just do restart yourself once." -> agent (Claude) -> tool `power` op restart -> `power.action`
  asked on the phone, fingerprint yes at 14:23:57, and the computer rebooted. The owner meant Jarvis.
- **Cause:** "restart yourself" is a control word, but control words match only the exact phrase, so the extra
  words sent it to Claude. Claude has no tool to restart Jarvis, and its power tool said only "restart the
  computer", so it picked that.
- **What changed:** a short request with restart / reboot / reload right before "yourself" or "Jarvis" (and no
  computer word) is the "restart" control word, whatever words are around it; "shut yourself down" and the like
  are "quit". If such words still reach a model, `orchestrator.tool_actions` refuses its power restart or shut
  down and tells it to give the user the words. The power tool and Claude's prompt say it is the computer's only.
- **Files:** `jarvis/brain/fastpath/control.py`, `jarvis/brain/orchestrator.py`, `jarvis/brain/claude/schemas.py`,
  `jarvis/brain/claude/prompts.py`.
- **Test:** `test_brain.py` "restarting jarvis itself is a control word", "restart words that are not about
  jarvis", "claude can not restart the computer for restart yourself".

## FROM THE OWNER'S LOG, 2026-12-07 13:48 to 13:52 (phone: the screen, a bug report for the coding agent)

### F344 — A phone turn's reply played half on the phone, half on the laptop · fixed 2026-12-07
- **Seen:** the owner: replies to the phone sometimes play on the phone, sometimes half there and half on the
  laptop, sometimes all on the laptop.
- **Cause:** every phone request claimed the voice for the phone and gave it back to the laptop when its turn
  ended. The phone's PC tab cards (status, agents) ask every few seconds; such a request starts no turn, so it
  gave the voice back at once, in the middle of the reply.
- **What changed:** a request that starts no turn puts the voice back exactly as it found it (`unclaim`); only
  the turn that speaks releases it.
- **Files:** `jarvis/ipc/phone.py`.
- **Test:** `test_phone_server.py` "the pc tabs cards asking mid reply leave the voice on the phone".

### F345 — "What's happening on my screen?" from the phone sent no screenshot · fixed 2026-12-07
- **Seen:** 13:48:47 "Could you tell me what's happening on my screen?" (phone) -> Claude, `screen.read`:
  the words came, the picture never did.
- **Cause:** the screen-peek rule took only the bare question, so the polite one went to Claude, which read the
  window's text (OCR) and has no picture to send. A phone can't see the screen it is asking about.
- **What changed:** the rule takes "can you tell me / tell me …"; a look asked on the phone (also "what's on my
  screen") is send and tell: the picture goes to that phone and is described; when Claude reads the screen for a
  phone's turn, that phone gets the picture too, once a turn.
- **Files:** `jarvis/services/screen_peek.py`, `jarvis/services/brain_turn.py`, `jarvis/services/conversation.py`,
  `jarvis/brain/fastpath/rules.py`.
- **Test:** `test_screen_peek.py` "whats happening asked on the phone sends the picture and tells", "claude reading
  the screen for a phone sends it the picture once", the rule list.

### F346 — The coding desk sent the bug report to a Claude Code that wasn't running · fixed 2026-12-07
- **Seen:** 13:50 from the phone, "send these two bugs to the coding agent that's open on my screen" -> `agent.prompt` failed "No Claude Code matching <home> is running"; Jarvis offered a new
  Claude Code session. Then "copy the prompt to the clipboard, I'll do it myself" -> "I can't reach the clipboard".
- **Cause:** the coding desk's snapshot listed only Claude Code and Codex sessions, never Claude Desktop, so "the
  agent open on my screen" became a guess at the home folder's name (`rekha`); and its one tool had no copy.
- **What changed:** the snapshot says whether Claude Desktop is open and in front; the coding desk is told it is
  "the agent on my screen" when in front or when no session fits; `coding_agent` op copy puts text on the PC's
  clipboard (`clipboard.copy`, through the gate).
- **Files:** `jarvis/brain/orchestrator.py`, `jarvis/brain/claude/prompts.py`, `jarvis/brain/claude/schemas.py`,
  `jarvis/brain/claude/tools.py`.
- **Test:** `test_claude_desktop.py` "the coding desk is told whether claude desktop is open and in front", the copy
  op in "claude reaches it through the coding agent tool".

### F347 — "On it." was written in front of a failure · fixed 2026-12-07
- **Seen:** the saved and shown replies began "On it. I couldn't send the bug report…".
- **Cause:** the filler said after 1.5 s of silence was kept in the written reply.
- **What changed:** it is still said while you wait, but the written reply starts with the answer.
- **Files:** `jarvis/services/brain_turn.py`.
- **Test:** `test_conversation_live.py` "the on it filler is said but not written into the reply".

### F348 — Claude Desktop's Code tab box was never found · fixed 2026-12-07
- **Seen:** 13:51:19 `claudedesktop.prompt` failed "I can't find Claude Desktop's message box".
- **Cause:** (besides F349) the box was found only by the chat tab's empty-box words; the Code tab says "Ctrl+Enter
  to queue" while Claude works and hides its hint while the box has the cursor.
- **What changed:** with no known words, the box is found by the model line under it ("Opus 5.5 Medium") and
  checked empty by select-all (`keymouse.selection`, the clipboard put back): a draft or a missed click refuses.
  "Ctrl+Enter to queue" seen (in the window, or in a strip read across the box) queues with Ctrl+Enter.
- **Files:** `jarvis/hands/claude_desktop.py`, `jarvis/hands/keymouse.py`, `jarvis/hands/screen.py`.
- **Test:** `test_claude_desktop.py` the four Code tab tests; `test_hands_windows.py` "the selection is read and the
  clipboard put back". Live (read only, nothing clicked): on the real Code tab the box was found at a point inside it.

### F349 — Jarvis's web UI on another workspace hid every word of the window under its place · fixed 2026-12-07
- **Seen:** the same 13:51 failure; read again live: 350 words read in Claude Desktop, 0 kept.
- **Cause:** words under Jarvis's own windows are dropped (a click there would land on Jarvis), and the web UI's
  app window counted though it was on workspace 2: Hyprland marks only minimized windows hidden. It had the same
  place and size as Claude Desktop on workspace 1. Clicking or reading by text in any window lined up with it failed.
- **What changed:** only Jarvis's windows on a workspace that is showing (a monitor's, or an open scratchpad) count.
- **Files:** `jarvis/hands/screen.py`.
- **Test:** `test_screen.py` "jarvis on another workspace hides nothing here". Live: 369 words kept.

## FROM THE OWNER, 2026-12-07

### F339 — Changing the character no longer changed the voice · fixed 2026-12-07
- **Seen:** the owner picked another character and Jarvis kept speaking with the old voice; changing the voice by
  hand worked.
- **Cause:** "voice follows character" (D111) was done only by the bar panel (`Panel.qml` set `voice.name` itself,
  and only when Jarvis was idle). The web deck's character picker (D253) and the phone set only
  `companion.character`, so the voice stayed.
- **What changed:** the daemon's `set` command switches the voice: a new `companion.character` also sets
  `voice.name` to that character's voice (`CHARACTER_VOICES`) while `companion.voice_follows` is on, from any
  screen. A voice picked by hand stays until the next character change. The bar panel only says the hello now.
- **Files:** `jarvis/ipc/commands.py`, `ui/quickshell/Panel.qml`.
- **Test:** `test_companion.py` "picking a character switches to its voice from any screen".

### F340 — The core's line under the number was hard to read · fixed 2026-12-07
- **Seen:** "READY · 2 TURNS TODAY" under the Systems number ran past the dark disc onto the lit rings, and in Ember
  it was teal on orange, in Ice grey on silver (owner's screenshots of all four palettes).
- **Cause:** the line was 38% of the core wide while the dark disc's inner ring is 33%, and it used each palette's
  second colour.
- **What changed:** the turns of today left the line (the greeting just above says them), so it reads "READY" or
  "READY · 1 NEEDS YOU"; it is at most 28% wide and two lines, in the palette's text colour with a dark halo. The
  words circling the outer ring are a little larger (8 instead of 7).
- **Files:** `ui/web/src/pages/Home.vue`, `ui/web/src/components/Core.vue`.
- **Test:** checked in the browser: the longest state line stays inside the disc in Ember.

### F341 — A character's hello came seconds after the switch · fixed 2026-12-07
- **Seen:** after picking another character (bar panel or web deck) its "Hi, I'm Panda" came late.
- **Cause:** a voice change threw away the voice's fixed phrases and rendered all 8 again on the one voice thread,
  and the hello waited behind them (3.9 s measured on Supertonic); reading the voice's style file also blocked the
  daemon ~100 ms at each change (the log's "event loop was blocked").
- **What changed:** the phrases in memory are kept per voice (keyed by voice, quality and speed) and warmed one at
  a time, from the disk cache when the voice was used before; Supertonic's voice styles are read once. The daemon
  says the hello right after the switch (D263). Measured: 0 ms for a voice used before, about 1 s the first time a
  voice is ever used (the hello itself is rendered then, and kept).
- **Files:** `jarvis/tts/supertonic.py`, `jarvis/tts/phonon.py`, `jarvis/services/speaking.py`,
  `jarvis/services/conversation.py`, `jarvis/ipc/commands.py`, `ui/quickshell/Panel.qml`.
- **Test:** `test_tts.py` "switching back to a voice renders nothing again"; `test_companion.py` "picking a
  character switches to its voice from any screen" (the hello).

### F342 — An API key was saved without asking, and could break secrets.env · fixed 2026-12-07
- **Seen:** the owner asked for a "are you sure?" before a pasted key is saved.
- **Cause:** only replacing a key that was set asked first; a failed save still said "Key saved"; and a value with
  a line break inside would have written a second line (another key) into secrets.env.
- **What changed:** every key asks first and shows the pasted key masked ("gsk_…9xyz (56 characters)") so a wrong
  paste is caught; a refused save says why and keeps the key in the box. `config.set_secret` refuses a value with
  spaces, line breaks or control letters inside, or longer than 2048 (the first-run wizard says "not saved").
- **Files:** `ui/web/src/pages/Settings.vue`, `jarvis/core/config.py`, `jarvis/firstrun.py`.
- **Test:** `test_core.py` "a key with a line break inside is refused".

### F343 — Theme extensions repainted the web UI · fixed 2026-12-07
- **Seen:** the owner asked that dark-mode extensions (Dark Reader and the like) can't change the deck's colours.
- **Cause:** the page said `color-scheme: light dark` and had nothing to keep extensions out.
- **What changed:** D264: `only dark`, the Dark Reader lock, and a guard that removes foreign stylesheets and filters.
- **Files:** `ui/web/index.html`, `ui/web/reader.html`, `ui/web/src/theme.css`, `ui/web/src/jarvis.js`.
- **Test:** checked in the browser: an injected stylesheet and an `invert` filter on `<html>` were removed at once,
  the deck's own sheets and zoom stayed.

## FROM AN INSTALL REPORT, ANOTHER COMPUTER, 2026-12-06 (Omarchy, Hyprland, Chrome; Jarvis 0.1.29)

Someone installed Jarvis on a fresh Omarchy laptop and wrote down every problem, with log lines. The report's group
names and spoken words are replaced here by made-up ones (D247).

### F326 — Web tasks failed: "Grouping is not supported by tabs in this window." · fixed 2026-12-06
- **Seen:** `RAN web.search (claude) failed: browser: Grouping is not supported by tabs in this window.`, and the same
  from `browser.open` 11 minutes later. Each failure also left an empty tab hidden in an app window.
- **Cause:** Open Browser Use puts a new tab in the profile's focused Chrome window, or else the first one, and Chrome
  lists installed web app windows there too (the Jarvis web UI opened with `--app` in the same profile, and the
  WhatsApp app). Chrome refuses tab groups in app windows; F118's recovery (`claim-tab`) then failed the same way.
  The extension is from the Chrome Web Store, so its window choice can't be changed here.
- **What changed:** (1) the web UI opens in Jarvis's own small Chrome (`--user-data-dir` under `~/.jarvis/cache`,
  D250), so the extension never sees it. (2) Before a new tab, `hyprctl` is asked: when an app window of that profile
  is open and you are not in a normal Chrome window, a normal one is focused for the moment the tab opens (one is
  opened if none exists), then focus goes back. No flash otherwise. (3) If Chrome still refuses the group, Chrome
  itself opens the address (always in a normal window) and the tab is claimed into the Jarvis group; if that fails
  too, Jarvis says "please open a normal Chrome window" instead of a raw error.
- **Files:** `jarvis/browser/obu.py`, `jarvis/ipc/web.py`, `jarvis/core/config.py` (`ui.chrome_profile` removed),
  `jarvis/ipc/settings_schema.py`, `tests/conftest.py`.
- **Test:** `test_browser.py` "a normal Chrome window is put in front while a tab opens and focus comes back", "no
  window moves when nothing is in the way", "a refused tab group opens the tab through Chrome and takes it";
  `test_companion.py` "open command prefers a chrome app window" (Jarvis's own Chrome).

### F327 — "WhatsApp at start: the WhatsApp assistant isn't set up" while WhatsApp worked · fixed 2026-12-06
- **Seen:** logged 12 s after `WhatsApp extension connected`; a minute later group checks and sends worked.
- **Cause:** the message meant "no group is switched on yet" (`whatsapp_window.open_at_start`), not that setup was
  missing, and sent people to a setup they had done.
- **What changed:** it says "no WhatsApp groups are switched on yet (Settings → WhatsApp)".
- **Files:** `jarvis/services/whatsapp_window.py`.
- **Test:** `test_whatsapp_flows.py` (the start check's words).

### F328 — Groq Whisper too slow for its 1.5 s wait, five turns in a row · fixed 2026-12-06
- **Seen:** `Groq Whisper slow: no answer 1.5 s after release; the cloud's text is used`, five times in 3 minutes;
  every turn paid the full 1.5 s.
- **Cause:** with `stt.primary = groq` each turn waits for Groq even when it is slow all the time.
- **What changed:** after 3 slow turns in a row Groq rests for 5 minutes: a confident cloud answer is used at once
  (as with `stt.primary = cloud`); unsure answers still wait for Groq. An answer in time ends the streak.
- **Files:** `jarvis/stt/listen.py`.
- **Test:** `test_hearing.py` "groq rests after three slow turns in a row".

### F329 — A short noise clip became a request for the brain · fixed 2026-12-06
- **Seen:** `heard 'Windows Excel listening' via groq (conf None, 1.5 s audio …)` then `turn from voice … -> agent`.
- **Cause:** Whisper sometimes turns noise into words; a Groq-only answer was never "unsure".
- **What changed:** 1 to 3 words that only Groq found in a clip under 2 s, where the cloud listened and heard
  nothing, are unsure: Jarvis asks "Did you say …?" instead of acting. A command Jarvis knows ("skip") still acts.
- **Files:** `jarvis/stt/listen.py`.
- **Test:** `test_hearing.py` "a few words only groq heard in a short clip are asked, not obeyed".

### F330 — Jarvis heard nothing on every turn, with no reason given · fixed 2026-12-06
- **Seen:** `heard '' via nothing (conf None, 5.8 s audio, None ms after release)` on every turn of the first run.
- **Cause:** three things. The AssemblyAI key was missing. The mic input was very hot (a peak of 0.0 dB), and
  `(peak_db or -99) > -30` read a peak of exactly 0.0 as -99 (0.0 is falsy), so the loudest recordings counted as
  silence and Groq was never asked. And the log and the reply never said why.
- **What changed:** `loud_enough()` checks the peak properly. An empty turn gets a `reason` (no internet, no speech
  key, too quiet, clipping, speech service failed), logged and spoken with what to do. The first-run key step asks
  again until a key is set, or you skip it on purpose.
- **Files:** `jarvis/stt/listen.py`, `jarvis/services/conversation.py`, `jarvis/firstrun.py`.
- **Test:** `test_stt.py` "a full scale peak counts as sound, not silence", "an empty turn says why nothing was
  heard"; `test_handsfree_safety.py` "a turn heard with no speech key says so"; `test_firstrun.py` "the key step
  does not go on without any key".

### F331 — WhatsApp setup needed a terminal and a file picker that didn't open · fixed 2026-12-06
- **Seen:** Chrome's "Load unpacked" picker didn't open (the portal settings named a file manager that had been
  removed), and the extension folder is inside a hidden folder (`~/.local/share/jarvis`) the picker doesn't show.
  The host had to be registered with `python setup.py --whatsapp`.
- **What changed:** Browser setup's WhatsApp step (web UI and bar panel): an **Allow** button registers the host
  (the new action `browser.whatsapp_host`, through the gate, with undo); **Show folder** opens the extension folder
  in the file manager to drag onto `chrome://extensions` (no picker), and the path is copied for Load unpacked +
  Ctrl+L. The checklist checks again every 4 s while a step is open. `setup.py --whatsapp` says the same. Doctor
  has a "file picker" check that names a removed backend, or the GNOME picker with `GDK_BACKEND` set, with the fix.
  The code stays where it is.
- **Files:** `jarvis/actions/browser.py`, `jarvis/services/browser.py`, `jarvis/firstrun.py`, `setup.py`,
  `ui/web/src/components/BrowserSetup.vue`, `ui/web/src/components/Icon.vue`, `ui/quickshell/PageBrowser.qml`.
- **Test:** `test_browser.py` "the whatsapp host is registered from the web ui and can be undone", "the whatsapp
  folder opens to be dragged in"; `test_firstrun.py` "a file picker that points at a removed program is found".

### F332 — The event loop was blocked for up to 159 ms, 87 times in one session · deferred
- **Seen:** `event loop was blocked for N ms` (this computer has it too, about 50 to 150 ms now and then).
- **Why deferred:** which call blocks is not known yet; it needs a measuring run (asyncio's slow-callback report)
  before anything is moved to a worker thread. Actions already run in worker threads, so F326's wait is not one.

### Checked, no change needed
- `command ram from overlay failed: Jarvis is shutting down`: the overlay asked during a restart; it is logged at
  info and the overlay asks again on its next poll.
- "The send countdown gave no preview": the countdown reads the exact text aloud and shows it as captions; the
  cancelled send in the report was the countdown working.
- Mixed Hindi and English goes to Groq only: AssemblyAI knows only English. Now written in the user manual.

## FOUND WHILE BUILDING THE CONTAINER IMAGE, 2026-12-06 (D249)

### F325 — install.sh stops where $USER isn't set · fixed 2026-12-06
- **Seen:** the first `podman build -f Containerfile`: `install.sh: line 107: USER: unbound variable`, then the build
  failed. A container's build step has no login, so `$USER` is unset, and `set -u` stops at the input-group step. The
  same happens from cron or a bare script; the earlier container check ran through `su -`, a login, so it never showed.
- **What changed:** the name is `${USER:-$(id -un)}`. The Containerfile also sets `USER=jarvis`.
- **Files:** `install.sh`, `Containerfile`.
- **Test:** `test_firstrun.py` "install.sh works without the user variable" (its dry run with `USER` removed; fails
  without the fix).

## FROM THE OWNER, 2026-12-06 02:22 ("it was not able to restart")

### F324 — After Restart, the web UI never came back: Jarvis was on another port · fixed 2026-12-06
- **Seen:** 12-06 02:21:36 "restart asked", Jarvis up again at 02:21:38, then `port 28653 is busy; using a free one`
  (the first time in the log). Jarvis listened on 37745; the open web UI (on 28653) kept saying it was reconnecting,
  so the restart looked failed.
- **Cause:** the full test run was going at the same time. `tests/conftest.py` gave every test its own data folder
  but left `ui.port` at 28653, so tests that start the whole daemon tried 28653 too. Normally the real Jarvis holds it
  and they quietly took another port; in the 2 s of the restart a test got it first. And the web server took any
  free port at the first refusal.
- **What changed:** tests always use a free port (`ui.port = 0` in conftest). The web server tries its own port for
  5 s (20 × 0.25 s) before taking another one, so a port held for a moment after a restart is waited for.
- **Files:** `jarvis/ipc/web.py`, `tests/conftest.py`.
- **Test:** `test_web.py` "the port is waited for after a restart" (another program lets go after 0.2 s; fails
  without the fix) and "tests never use the real web UI port".

## FROM THE OWNER, 2026-12-04 18:10 (a desktop crash)

### F320 — Omarchy's shell (the bar) crashed twice; not Jarvis's code · deferred
- **Seen:** `quickshell -n -p /usr/share/omarchy/shell` died with SIGSEGV on 12-01 13:28:32 and 12-04 17:59:41
  (`coredumpctl list /usr/bin/quickshell`); its guardian restarted it within a second each time (the bar flickered;
  nothing lost). Same stack both times: `QtWaylandClient::QWaylandWindow::setScale` -> `QQuickWindow::physicalDpiChanged`
  -> Qt Quick walking a window's items 9 levels deep -> SEGV.
- **Cause (from the core):** the compositor gave one of the shell's windows its scale (2.25, the laptop screen), and
  Qt, updating each item's pixel ratio, reached a child item that had already been freed (its private pointer read
  `0x37`); a sibling was a `QQuickShaderEffectSource` (a QML `layer`). A use-after-free in Qt 6.12.0 / Quickshell
  0.3.2 while a window is shown. Which window could not be named: no debug symbols are published for this Qt build.
- **Not Jarvis:** the only Jarvis file in that shell is the bar widget `ui/quickshell/Panel.qml`, which has no
  layers or effects; Jarvis's own Quickshell (`qs -p ui/quickshell`, the hover bot and reader) did not crash; Jarvis
  did nothing at either time. The layers in that shell are Omarchy's (tray icons, notification toasts, background).
- **Why deferred:** the bug is in Qt / Quickshell (packaged by Omarchy, files under `/usr/share`, not ours to edit),
  and no newer qt6 or quickshell package is out yet (checked 12-04). Next: update when qt6 6.12.x or a new quickshell
  arrives; if it keeps happening after that, report it to Quickshell with the stack above.

## FROM THE LOG, 2026-12-04 16:00 to 2026-12-05 22:33 (read 12-05 with the D237 voice work)

Read: `jarvis.log` (592 lines: 1 voice warning, 9 "event loop was blocked" warnings of 54-94 ms, already known as
F319's kind), the turns in `turns.jsonl` and `audit.jsonl` for both days.

### F323 — The evening wrap-up shows as the "next deadline" · fixed 2026-12-05
- **Seen:** 12-05 23:07 on the new HUD (and the same data feeds the bar panel's Today block, the morning plan and
  the deadline radar): "Next deadline: On Saturday 05 December 2026 we did 18 requests, mostly screen (4) …".
- **Cause:** a deadline is any dated memory due in the next days (`study.upcoming`); the evening wrap-up saves the
  day's record as a memory, and its date gives it a "valid until" like a deadline's. One showed every evening.
- **What changed:** memory rows carry their source; `study.upcoming` leaves out the wrap-up's records.
- **Files:** `jarvis/actions/memory.py`, `jarvis/actions/study.py`.
- **Test:** `test_inbox_study.py` "the evening wrap-up is never a deadline" (fails without the fix).
- **Still:** a note dated today (F321's note "no study reminders … for the rest of that day") is listed until
  midnight: it can't be told apart from a real deadline due today.

### F321 — "I'm not studying today" is agreed to, but the study push comes back · fixed 2026-12-05
- **Seen:** 12-05 ~20:40 "No, today I am not going to study anything": Sonnet said
  "Understood, sir: no studying tonight". 21:52:42 the study push came anyway ("No more putting it off: shall I start
  a focus session now?"); you said no, then at 21:53 "Don't remind me today again for study … I don't want to study
  today. Now I want to relax." Claude saved a memory and started a 126-minute focus session
  (notifications held until 23:59), because a focus session is the only thing that quiets the push.
- **Cause:** the study push has no "not today": "not now" only waits for the next push by design (D200, like the
  work limit's no-cheat rule), and Claude had no action for it, so its words were not kept.
- **What changed:** a new action `study.today_off` (actions/day.py: `study_off` in today's file, undo puts it back)
  keeps every study push and the end-of-day line quiet until midnight. Rules: "no study today", "I'm not studying
  today", "don't remind me (today) about study (today)", "no study reminders today", "turn off the study reminders
  for today". Claude's run_action list names it and says never to start a focus session to quiet the push. "Not now"
  to a study push now adds: say "no study today" to stop for the day.
- **Files:** `jarvis/actions/day.py`, `jarvis/services/study_push.py`, `jarvis/brain/fastpath/day_rules.py`,
  `jarvis/brain/claude/schemas.py`.
- **Test:** `test_study_push.py` "no study today stops every push until midnight", the ways of saying it, and
  words that are not it.

### F322 — A line with decorative letters is never spoken · fixed 2026-12-05
- **Seen:** 12-04 19:29:18 the welcome-back nudge named two WhatsApp groups written in decorative letters
  ("𝑷𝒓𝒆𝒔𝒔 𝑹𝒆𝒍𝒂𝒕𝒊𝒐𝒏𝒔 𝑪𝒐𝒓𝒆 𝑻𝒆𝒂𝒎", "ɴᴏʀᴛʜᴡɪɴᴅ ʜᴏᴜꜱᴇ"); 19:29:31 "Found 12 unsupported character(s)": Supertonic
  refused the clause and the line was not heard. Tried with Phonon (D237): no error, but 45 s of babble for one line.
- **Cause:** Supertonic checks every letter against its alphabet and refuses the whole clause for one it lacks;
  maths-style and small-capital letters are separate Unicode letters, not styles of a, b, c.
- **What changed:** `tts/spoken.py` turns them into plain letters first (NFKC for the maths and full-width letters,
  a table for small capitals; Hindi and accents untouched), for both voices; `tts/supertonic.py` leaves out any other
  letter its model can't say (logged) instead of refusing the clause. The line is now said in 8.3 s (Supertonic) and
  6.5 s (Phonon).
- **Files:** `jarvis/tts/spoken.py`, `jarvis/tts/supertonic.py`.
- **Test:** `test_spoken.py` "decorative letters are said as plain ones", "letters the voice cannot say are left out".

## FROM THE LOG, 2026-12-03 and 2026-12-04 (read 12-04 16:00 at the owner's request)

Read: `jarvis.log` (1478 lines, 52 warnings), the 89 turns in `turns.jsonl` and `audit.jsonl` for both days.

### F304 — "No for both" to two open questions is not understood · fixed 2026-12-04
- **Seen:** 12-04 13:13:35 and 13:13:43: the morning setup and the study push were asked together at start; the owner
  said "no for both", heard right both times, and Jarvis said "Sorry, was that a yes or a no?" then "I'll keep the
  question open"; the owner used the buttons. The turns were saved with no text. Also 12-03 20:55: a voice "yes" 13 s
  after the same question was answered with a button got "There's nothing waiting for an answer."
- **Likely cause:** the yes/no reader takes only a plain yes or no for ONE question; "for both", "no to both", "both
  no" are not words it knows. The answered-by-button case has no memory of the question just answered.
- **What changed:** `control.py` knows "yes to both / no for both / both no / neither …" (yes_all, no_all) and answers
  every open question; an answer up to 30 s after a question was answered (by a button) gets "That one's already
  answered, sir" (`gate.answered_at`); the re-ask after unclear words keeps the heard text in the turn record.
- **Files:** `jarvis/brain/fastpath/control.py`, `jarvis/services/controls.py`, `jarvis/services/conversation.py`,
  `jarvis/actions/gate.py`.
- **Test:** `test_conversation_live.py` "no for both answers every open question …".

### F305 — Technical words and long study questions are misheard · fixed 2026-12-04
- **Seen:** 12-03 00:51 "Tell me the limitations of Parashat API" (REST API; both engines agreed), then "Terminal
  Limitations of REST API" ("Tell me"); 01:36 "Bye, the question is long" (answered "I may have caught that wrong");
  13:02 "training a loss converges at 005 and validation loss conversion" (a 30 s question; Groq slow 1.5 s, at 13:14
  too); 21:21 the cloud's speech timed out (Groq's text used). 12-04 13:13 Groq guessed Romanian for "no for both".
- **Likely cause:** the speech hints have no study words (REST, API, GraphQL, RNN, BLEU …); long questions are said
  in one breath with restarts, which neither engine handles well.
- **What changed:** Both speech engines now get study words after your own names: `worktime.study_words` (your
  courses) and `repair.STUDY_TERMS` (REST API, GraphQL, RNN, BLEU, validation loss …). They come last, so they are the
  first cut when the list is full. Long one-breath questions are still hard for both engines (not fixable in code).
- **Files:** `jarvis/stt/repair.py`, `jarvis/stt/listen.py`.
- **Test:** `test_stt.py` "study words reach both engines after your names".

### F306 — WhatsApp leaves a chat open right after Jarvis starts: a new-message popup blocks the close · fixed 2026-12-04
- **Seen:** 12-03 12:03:45, 12-04 13:14:44, 13:15:13, 13:15:15: "the chat stayed open: a WhatsApp window is open (its
  buttons: Rohan Team : https://example.); close it first" (and "Rekha : Design_Notes_Draft"), each within two
  minutes of a start. 12-03 17:10:10: after the assistant's own send, "WhatsApp didn't close the chat".
- **Likely cause:** the "window" is a new message's preview popup (its only button is the message), which F239 meant
  to leave alone; `closing.js coversChat` still says it covers the chat while the page is freshly laid out.
- **What changed:** `closing.js` knows a new-message popup by its button ("Name : text") and never lets it stop a
  close, wherever it is drawn; if one Escape doesn't close the chat (a popup took it), a second is pressed, again only
  with no window over the chat. Extension 0.1.46.
- **Files:** `extension/jarvis-whatsapp/closing.js`, `manifest.json`.
- **Test:** `test_whatsapp_page.py` "a message popup over the title is known by its button".

### F307 — Group 11's summaries are thrown away again and again, so its day is read fresh each time · fixed 2026-12-04
- **Seen:** "whatsapp group 11: summarised message gone; reading the day fresh" 12-02 19:20, 19:38, 19:44, 19:50,
  20:04; 12-03 12:03, 16:13, 16:30; 12-04 13:14 (group 7 three times). Each time the day is re-read and re-sorted;
  items already said can come back in the round-up.
- **Likely cause:** the newest summarised message of group 11 is not found by its id (an edited or deleted message,
  or a message id that changes after a reload), so `read_new` treats it as gone.
- **What changed:** Each summary also keeps its newest message's sender, time and words (`last_words`). When the id
  isn't found, the message is looked for by those; found = the summaries stay and only newer messages are read (logged
  "found again by its words"). The real cause (why the id changes) is still unknown.
- **Files:** `jarvis/services/whatsapp_notes.py`, `jarvis/services/whatsapp.py`.
- **Test:** `test_whatsapp_notes.py` "a summarised message whose id changed is found by its words".

### F308 — Just after a start, a still-loading WhatsApp is called "changed its page" · fixed 2026-12-04
- **Seen:** 12-03 20:54:51 "WhatsApp is still loading", 20:55:03 and 20:55:33 "real-time WhatsApp look skipped
  (RuntimeError)", 20:56:23 "I couldn't check WhatsApp: WhatsApp changed its page: reading is paused." Reading worked
  again by 21:02 (the owner rebooted at 21:03).
- **Likely cause:** the page check runs before the chat list has loaded and reads the loading screen as a new page.
- **What changed:** The extension tells a page with none of its main parts drawn ("WhatsApp is still loading") from a
  changed page; Jarvis waits LOADING_S from that answer (not only after a connect), and the worker tries the next tab
  on it.
- **Files:** `extension/jarvis-whatsapp/content.js`, `worker.js`, `jarvis/whatsapp/channel.py`.
- **Test:** `test_whatsapp_page.py` "a page with none of its parts drawn is loading", `test_whatsapp_safety.py` "a
  page that says it is still loading is waited for".

### F309 — Super+A during a send's read-back cancels the reply the owner asked for · fixed 2026-12-04
- **Seen:** 12-03 16:31:19 "reply to that message, okay" -> read back with "Say stop to cancel"; 16:31:35 Super+A
  ("stopped everything (cli)") cancelled it; at 16:32 Jarvis said "Your WhatsApp reply to Rohan is also still unsent".
  Super+A was pressed 30 times in the two days, mostly to cut speech short.
- **Likely cause:** by design one key stops everything, the countdown included. The owner most likely meant only to
  cut the read-back short. Needs the owner's choice: a key that only silences, or the send kept when stopped late.
- **What changed:** The owner's choice (12-04: "keep it as is"): Super+A still stops a countdown (the escape), but
  Jarvis now says "Stopped. That wasn't sent or done; ask again if you still want it." and Claude is told what was not
  done (`controls.COUNTING`). A key that only silences is not added.
- **Files:** `jarvis/services/controls.py`.
- **Test:** `test_conversation_live.py` "super a during a countdown says it was not done".

### F310 — Claude forgets the conversation after 10 quiet minutes · fixed 2026-12-04
- **Seen:** "claude stopped (pid …): unused for 10 minutes" 32 times in the two days, often in the middle of
  a study session (questions minutes apart). The next question starts a fresh process.
- **Cause (confirmed in code):** `agent.py` carries the last 3 exchanges into a fresh process only after a rollover
  (a long conversation); an idle close (`orchestrator.housekeeping`) carries nothing, so "and what about this
  one?", "is that right?" after a pause reach a Claude that never saw the earlier talk.
- **What changed:** The idle close (`orchestrator.housekeeping`) keeps the last 3 exchanges (`Claude.keep_recent`), as
  a rollover does; they lead the next question if it comes within an hour (`CARRY_WITHIN_S`).
- **Files:** `jarvis/brain/claude/agent.py`, `jarvis/brain/orchestrator.py`.
- **Test:** `test_cloud.py` "an idle close carries the last exchanges for an hour".

### F311 — "The full answer is on your screen" replaces the spoken answer as the turn's reply · fixed 2026-12-04
- **Seen:** 42 Sonnet turns since 11-28 are saved with only that line as the reply (31 on 12-03), though a short
  answer was spoken first (12-03 15:17 shows one that was kept).
- **Cause (confirmed in code):** `brain_turn._show_full` speaks the line after the streamed answer, and `speaking.say`
  makes it the last reply: "say that again" repeats only "The full answer is on your screen", and turns.jsonl and the
  Timeline lose what was said.
- **What changed:** When a short answer was spoken first, "The full answer is on your screen." is a progress line: the
  spoken answer stays the turn's reply and what "say that again" repeats.
- **Files:** `jarvis/services/brain_turn.py`.
- **Test:** `test_failover.py` "haiku escalates to sonnet and the full answer is shown" (reply kept).

### F312 — Follow-ups about the screen and "this same thing" are misread · fixed 2026-12-04
- **Seen:** 12-03 13:34 "Don't tell me the solution, just tell me how to solve these type of questions" was answered
  in general without looking; the owner: "I'm talking about the current question on my screen." 14:26 "This is
  actually a solution of a question which I asked to ChatGPT" was taken as "this is for study" (studymode.allow) and
  the screen described, not explained. 12-04 14:27 "Throw this same thing into the text box" (the example just
  given) -> "the example or the full definition?", "Yes." -> asked again.
- **Likely cause:** "these type of questions" and "this" are not tied to the screen or the last answer during study
  questions; telling the brain about the window in front isn't enough for it to read it.
- **What changed:** "These/this type of questions" counts as about the screen (`requests.POINTING`); the prompt says
  pointing words mean the last answer (take A when "A or B?" gets a yes), "the current question" means read the
  screen, and a remark about the screen is not studymode.allow (also in the tool text).
- **Files:** `jarvis/brain/requests.py`, `jarvis/brain/claude/prompts.py`, `jarvis/brain/claude/schemas.py`.
- **Test:** `test_failover.py` "hard requests and screen words".

### F313 — A wrong tool name blocked the right call: the dinner break never happened · fixed 2026-12-04
- **Seen:** 12-03 16:32:27 "pause the study mode for half hours because I'm going to have my dinner": Claude called
  the scene tool with the name 'studymode.break' (LookupError), and its next, right call was not run ("the
  follow-up calls were blocked by that failure"); the owner had to end study mode instead.
- **Likely cause:** the "later steps are not run after a failed step" rule (D220) also stops steps after a tool call
  that never ran (a lookup error changes nothing); and the scene tool accepts an action's name as a scene name.
- **What changed:** A tool call that can't be turned into actions did nothing, so it no longer stops the later steps
  (`brain_turn.NOT_RUN`); an action's kind given to the scene tool as a name runs as that action.
- **Files:** `jarvis/services/brain_turn.py`, `jarvis/brain/claude/tools.py`.
- **Test:** `test_conversation_live.py` "a call that could not run does not block the right call after it".

### F314 — Habit nudges fire at midnight · fixed 2026-12-04
- **Seen:** "nudge habit" at 12-02 00:00 ("you usually open Claude around this time"), 12-03 00:02 and 00:17, 12-04
  00:00 ("… and it isn't open yet").
- **Likely cause:** working past midnight puts hour 0 as the first hour each app was in front on the new day (D186
  `first_seen`), so the habit learned is "Claude at midnight", and a new day's empty file looks like "not open yet".
- **What changed:** First-seen hours are kept only from 05:00 (`suggest.MORNING_FROM`), older files' small-hours
  entries are ignored when habits are learnt, and no habit nudge is said before 05:00.
- **Files:** `jarvis/services/proactive.py`.
- **Test:** `test_proactive.py` "no habit is learnt or nudged before five".

### F315 — The morning setup is offered every day though always declined, together with the study push · fixed 2026-12-04
- **Seen:** offered 12-02 12:38, 12-03 12:03, 12-04 13:13 (declined on 12-03 and 12-04), each time in the same
  minute as the study push's question (two questions at once: F304).
- **Likely cause:** `suggest.py` (D198 part 17) remembers a yes (`answered`) but never a no.
- **What changed:** A no to the morning setup is counted (`suggest.answered(token, yes)`); two in a row rest the offer
  for 7 days, a yes resets it; it is never asked while another question is open.
- **Files:** `jarvis/services/suggest.py`, `jarvis/services/proactive.py`.
- **Test:** `test_suggest.py` "two noes in a row rest the offer for a week …".

### F316 — "Open Chrome" asked four times in 15 minutes, each reported done · fixed 2026-12-04
- **Seen:** 12-03 01:44:45, 01:45:01, 01:47:44, 01:58:56: browser.open / app.open "done" in 0.5 s each; then "Close
  Chrome and open YouTube". Not confirmed what the owner saw.
- **Likely cause:** Chrome was already running on another workspace, so "open" focused nothing on this one; done is
  said without checking that a window is in front.
- **What changed:** An app already open is done only when its window is really active (checked for 1.5 s); the answer
  names the workspace when Jarvis had to go there, and a focus that doesn't take is said as a failure.
- **Files:** `jarvis/hands/apps.py`.
- **Test:** `test_hands_windows.py` "an open app is done only when its window is really in front".

### F317 — Rejoining a Meet (F289's first real try) reported failed · fixed 2026-12-04
- **Seen:** 12-03 01:27:04-01:27:19 web.call join: "I pressed Join, but I don't see the call yet" after 15 s; Super+A
  at 01:27:36. Not known whether the call was joined.
- **Likely cause:** the wait for the Leave button is too short for a late-night rejoin, or the button's name differs.
- **What changed:** The join wait is 25 s (was 12), Meet's bar is brought back every 3 s while waiting, and when the
  Join button is gone but no Leave button shows, Jarvis says it can't be sure instead of "failed".
- **Files:** `jarvis/actions/web_skills.py`.
- **Test:** `test_web_skills.py` "joining a call is checked".

### F318 — Typed text "done" but not seen on the screen · fixed 2026-12-04
- **Seen:** 12-04 14:28:09 input.type done ("typed … into the box"); 14:28:27 "Show me what you typed!": the screen
  read did not show it; Jarvis asked the owner to check.
- **Likely cause:** the box in front had no focus when Jarvis typed (the owner had just used the talk key); input.type
  never checks where the text went.
- **What changed:** input.type names the window that got the text ("Pasted 40 characters into Notes."), and refuses
  with no window in front or only Jarvis's own. Whether a text box inside the window had focus still can't be told
  (Wayland).
- **Files:** `jarvis/hands/keymouse.py`.
- **Test:** `test_hands_windows.py` "nothing is typed with no window or only jarvis in front".

### F319 — The event loop is blocked 50-180 ms every 30 s during study mode · fixed 2026-12-04
- **Seen:** 43 "event loop was blocked" warnings, most every 30 s on 12-03 13:43-14:16 and 20:54-20:59 (study mode or
  focus on).
- **Likely cause:** the watcher's study-mode step does blocking work (files, Hyprland, Chrome's tabs) on the loop;
  it can delay speech and hearing by that much.
- **What changed:** Study mode's look runs its file reads and writes in a worker thread, and the session file is
  written only when the look changed something.
- **Files:** `jarvis/services/study_push.py`.
- **Test:** the study-mode tests (`test_study_mode.py`, `test_study_push.py`) still pass; the log will show whether
  the warnings stop.

## FROM THE OWNER, 2026-12-04 (study time)

### F303 — "Turn off study mode" ends it at once, without asking why · fixed 2026-12-04
- **Seen:** the owner (12-04): "if I simply say turn off study mode, it turned it off. It won't ask why … It's not
  that much strict."
- **Cause:** by design (D203, 11-29: "don't make it too strict that I can't control it"): `studymode.stop` ended the
  session at once.
- **What changed:** D233. Without a reason it asks why and says what is left (and offers a break); the next words
  go to Claude with a note (`brain_turn.STOP_WHY`): a real reason ends it with the reason kept, a distraction gets
  one push-back. A second "stop study mode" within 3 minutes, or one in the last 5 minutes, ends it at once (never
  locked). "Stop study mode because …" goes to Claude with its reason. `study_mode.py` was split: "this is for
  study" and "this isn't study" are now `actions/study_counts.py` (129 lines; study_mode.py 439).
- **Files:** `jarvis/actions/study_mode.py`, `jarvis/actions/study_counts.py` (new), `jarvis/services/brain_turn.py`,
  `jarvis/brain/claude/schemas.py`, `docs/planning/study-mode.md`, `docs/overview/decisions.md`.
- **Test:** `test_study_mode.py` "stopping study mode asks why first but never locks it", "the answer to why goes to
  Claude with how to judge it".

### F302 — A window wrongly counted as study can't be corrected · fixed 2026-12-04
- **Seen:** the owner (12-04, after F301): "yes, add it" to a way to say a window isn't study.
- **Cause:** F301's study judge, a study word in a title and a study site can each call a window study, and nothing
  could say otherwise: "this is for study" only went one way.
- **What changed:** "this isn't study" ("this is not for study", "that's not a lecture", "this doesn't count as
  study", "I'm not studying") runs `studymode.not_study`: the window's title is not study for good, kept as your own
  verdict ("you:other" in `study_judged.json`), which wins over the rules and Claude's verdict, never over Work. In
  study mode it is a drift again, even a PDF or an app allowed earlier. "This is for study" keeps its verdict as
  yours too ("you:study"). Undo puts the old verdict back. The rule is checked before "this is for study", so "this
  is not for study" is never read as it.
- **Files:** `jarvis/actions/study_mode.py`, `jarvis/actions/day_look.py`, `jarvis/actions/day.py`,
  `jarvis/brain/fastpath/day_rules.py`, `jarvis/brain/claude/schemas.py`, `docs/planning/study-mode.md`.
- **Test:** `test_study_mode.py` "this isn't study wins over the rules and the judge but never over work" and five
  phrases in "the voice rules".
- **Also:** today's study time was corrected by hand, as the owner asked: from study mode's start (13:15) everything
  counted is study (see v1.38).

### F301 — Study is told only in Chrome and by fixed words; other apps are never study · fixed 2026-12-04
- **Seen:** the owner (12-04, after F300): "it should analyze system wide what I am doing and count it accordingly
  … the study count should be done system wide". The last days' files: VLC (up to 42 min), the Claude app (up to
  2 h 8 min) and the answer windows mostly in "other".
- **Cause:** outside Chrome, a window was study only when its title had a study word (lecture, course …) or, during
  study mode, when it was a document or an allowed app. A lecture file, a question in the Claude app, a PDF or a
  forum page whose title has no such word was "other".
- **What changed:** D232. The rules decide first; a window they leave as "other", in any app, is judged by Claude
  Haiku from its app, title and site (`services/study_judge.py`, in the background, once per title, kept in
  `~/.jarvis/data/study_judged.json`), and `day.look()` counts the verdict from the next look. One question at a
  time, at most 60 an hour, a 5-minute pause after a failure (the voice brain shares the channel). "This is for
  study" now remembers any window's title as study for good, in study mode or not (undo gives the judge's verdict
  back). `worktime.study_judge` turns it off (web and phone Settings → Day).
- **Files:** `jarvis/services/study_judge.py` (new, 89 lines), `jarvis/actions/day_look.py`, `jarvis/actions/day.py`,
  `jarvis/actions/study_mode.py`, `jarvis/services/proactive.py`, `jarvis/core/config.py`,
  `jarvis/ipc/settings_schema.py`, `ui/web/src/pages/SettingsDay.vue`, `mobile/lib/settings_day.dart`,
  `tests/conftest.py`, `docs/planning/work-time-and-proactive.md`, `docs/planning/study-mode.md`,
  `docs/overview/decisions.md`.
- **Test:** `test_study_mode.py` "any window the rules leave as other is judged once by its title", "the judge stays
  rare and pauses after a failure", "this is for study overrides the judge's verdict for an app". Checked live with
  Claude Haiku (a throwaway Jarvis folder): a VLC lecture file and an RNN question in the Claude app -> study; a
  music video on YouTube and the Downloads folder -> other; about 5 s each, in the background.

### F300 — A day of PYQ practice in Personal counts as no study, though the owner said it was study · fixed 2026-12-04
- **Seen:** the owner (12-04): at 16:59 in study mode "these are the PYQ websites where I am doing PYQs. So these count
  under study", about quizhub.example and ChatGPT in the Personal profile. Jarvis: "counted … but only until this
  session ends". The day file at 18:11: study 0, other 4 h 20 min. The saved allowed name was "َquizhub".
- **Cause:** three gaps. (1) The day's study is only a Study profile, a study word in the title (lecture, course …)
  or a lecture playing; "Practice OSConcepts questions" has none, and a ChatGPT chat is named after its question.
  (2) "This is for study" on a site only added it to the session's allowed list, which only study mode's warnings
  read: the day watcher never did, so it stayed "other", and the list was forgotten at the session's end. (3) The
  spoken name kept the site's leading Arabic vowel sign (U+064E), part of QuizHub's own title.
- **What changed:** new study words (practice, PYQ, question, quiz, assignment, exam) and a `worktime.study_sites`
  setting (Settings → Day on the web and the phone): every page of a study site is study outside Work. "This is for
  study" on a site adds it there for good, in study mode or not (never all of YouTube: F242 stays); undo removes it.
  While study mode runs, what it counts as study (an allowed app, a PDF in front) is study in the day's time too.
  Marks that are no letter of their own are dropped from the spoken name. D231. The owner's own config got the new
  words and the sites quizhub.example and chatgpt.com (as said at 16:59).
- **Files:** `jarvis/actions/day_look.py`, `jarvis/actions/study_mode.py`, `jarvis/services/proactive.py`,
  `jarvis/core/config.py`, `jarvis/ipc/settings_schema.py`, `jarvis/brain/claude/schemas.py`,
  `ui/web/src/pages/SettingsDay.vue`, `mobile/lib/settings_day.dart`, `docs/planning/study-mode.md`,
  `docs/planning/work-time-and-proactive.md`, `docs/overview/decisions.md`.
- **Test:** `test_study_mode.py` "practice questions and study sites count as study but never in work", "this is for
  study remembers a site for good even outside study mode", "what study mode counts as study counts in the day's
  study time". Checked live: the open practice tab (Personal, quizhub.example) is now study. Today's 0 is not
  counted back: the time already passed was saved as other.

## FROM THE OWNER, 2026-12-03 13:00 (the answer reader)

### F299 — A table of short words still comes one block per row in a narrow Quickshell reader · fixed 2026-12-04
- **Seen:** the owner (12-04, two screenshots of one BLEU answer): in a ~367 px reader the 4-column table "Word / In
  candidate / In reference / Clipped count" came one block per row with the right half of the reader empty; in a
  ~600 px reader the same table was a real table. "Tune it up for better responsiveness."
- **Cause:** `reader_qt._table` wanted 120 px a column whatever was in it (`COLUMN_PX`), so 4 columns needed 480 px,
  and the reader's 331 px of text stacked a table whose longest word is "candidate".
- **What changed:** a table is measured by its words (`_fits`): each column needs its longest word (a column name
  may wrap at its spaces) and, for a column of sentences, about 12 characters a line; a formula's picture counts at
  its own width. `Reader.qml` sends the width of a character of its real text (`charWidth`, 7.0 px; not Qt's
  `averageCharacterWidth`, 9.6 px, which is weighted towards capitals). The owner's table is a real table from
  ~250 px of text; a table of sentences still stacks at 331 px.
- **Files:** `jarvis/ipc/reader_qt.py`, `jarvis/ipc/reader.py`, `ui/quickshell/Reader.qml`, `docs/subsystems/ui.md`,
  `docs/planning/quickshell-reader.md`.
- **Test:** `test_reader.py` "a table of short words stays a table in a narrow reader". Checked: Qt drew the owner's
  table offscreen at 331 px (a real table, the names on two lines) and a table of sentences (stacked).

### F298 — Tables in the Quickshell reader come one block per row even when they fit · fixed 2026-12-04
- **Seen:** the owner (12-04, a screenshot of a three-column "Shape trace" table in a ~500 px reader): every cell was a
  grey name on one line and its value on the next, with a white line between rows: "tune it up".
- **Cause:** the reader asked for its page with the width of its laid-out text, and a just-opened reader isn't laid
  out yet, so the width sent could be 0 minus the margins (most likely; seen as the stacked table, not measured).
  `reader_qt._table` read any width below 3 x 120 px as narrow. The stacked layout itself was loose too: name and
  value on lines of their own, every line at least 26 px.
- **What changed:** `Reader.qml` sends the width from its own size (`textWidth`) and asks again once its saved size
  arrives; `_table` treats a width of 0 or below as unknown (a real table). A real table now has faint lines (Qt draws
  them only on every side of every cell) and small grey column names. A table that really is too wide comes as one
  block per row: the first cell as a bold title, the other cells beside their column's names, lined up.
- **Files:** `jarvis/ipc/reader_qt.py`, `ui/quickshell/Reader.qml`, `docs/subsystems/ui.md`.
- **Test:** `test_reader.py` "the qt page sizes its headings and stacks a table too wide for the reader". Checked:
  Reader.qml's answer column drawn offscreen with the owner's table at 503 px (a real table) and 330 px (stacked).

### F297 — Code in the Quickshell reader wraps onto the left edge, with no colours, corners or room · fixed 2026-12-03
- **Seen:** the owner (23:36, a screenshot of an LSTM question): "the code part is written in a very odd way … the
  code is not colored … the box is not rounded corners … no spacing between the code box border and the code".
- **Cause:** the Quickshell reader (D229) shows the whole answer as one Qt rich-text document. Qt's rich text has no
  rounded corners and ignores padding on a block, and its `pre` was `pre-wrap`, so a long line continued at the box's
  left edge and lost its indentation. Nothing coloured the code. (The web reader, D214, was fine all along.)
- **What changed:** `reader_qt` gives the answer as blocks: text, and each top-level code block apart, coloured by
  Pygments (D230) with one `<span class>` per kind of word. `Reader.qml` draws each code block as a rounded box (12 px
  corners, 12 px inside) whose lines never wrap: a wide one scrolls sideways (touchpad or tilted wheel; the up-down
  part of a move still scrolls the page). A code block inside a list stays in its text, coloured.
- **Files:** `jarvis/ipc/reader_qt.py`, `jarvis/ipc/reader.py`, `ui/quickshell/Reader.qml`, `pyproject.toml`,
  `uv.lock`, `docs/subsystems/ui.md`, `docs/overview/decisions.md`.
- **Test:** `test_reader.py` "a code block is a coloured box of its own". Checked: Reader.qml's answer column drawn
  offscreen with the 23:36 answer (rounded, padded, coloured, no wrapping); the live reader needs Jarvis restarted.

### F296 — The Quickshell reader's touchpad scrolling feels accelerated, not natural · fixed 2026-12-03
- **Seen:** the owner: the reader "have accelerated scrolling. It should be natural scrolling … smooth and natural".
- **Cause:** `Reader.qml` added a Chrome-style fling to the touchpad: after the fingers stopped, the page glided on at
  their last speed (from the last 100 ms), so a fast swipe went much further than a slow one of the same length. A
  50 ms pause in the moves counted as "fingers lifted" (Qt on Wayland gives no lift phase), so slowing down mid-swipe
  also set a glide going.
- **What changed:** no glide and no lift timer: the page moves 7 px for each finger px at any speed and stops with
  the fingers. The per-frame easing (63 % every 45 ms) that makes it smooth stays; the mouse wheel is unchanged.
- **Files:** `ui/quickshell/Reader.qml`, `docs/subsystems/ui.md`, `docs/USER-MANUAL.md`,
  `docs/planning/quickshell-reader.md`,
  `usertests/reader.py`.
- **Test:** `test_reader.py` "the quickshell reader scrolls naturally without a glide". Checked: Quickshell reloaded
  it without errors; the feel by hand is the owner's to try.

### F295 — The answer reader "freezes" when scrolled after it has been left alone for a while · fixed 2026-12-03
- **Seen:** the owner: left on screen for a minute or two, then scrolling "freezes"; after several tries it works again.
- **Cause:** the course page is a fullscreen Chrome window, and the reader floats over it. While you work in the page,
  the page has the focus, and Hyprland then keeps the unfocused reader from redrawing: a scroll reached it but showed
  ~1 s late, in one jump. Hyprland's hover-to-focus (`follow_mouse = 1`) is skipped while a window is fullscreen, so
  moving the pointer onto the reader didn't give it the focus as it does for other windows. "1-2 minutes" was the time
  spent in the page, not the time itself.
- **How it was found (live, a virtual touchpad and mouse through /dev/uinput, grim frames every ~50 ms):** reader
  focused: it redraws all through the swipe; course page focused: no frame during the swipe, three ~1 s after. Ruled
  out first: the follow loop (~2 % CPU), the bot moving, Hyprland events (none in 2 idle minutes), traffic over /ws
  (none while idle), Chrome hiding the page (its 3 s check kept running), GPU crashes (none), sideways scroll boxes
  (one code block on a long answer), `render_unfocused` (already on for every Chrome window) and pinning (no change).
- **What changed:** `reader.follow` gives the reader focus when the pointer moves onto it while a fullscreen or
  maximized window on its workspace has the focus (`hover_focus`, once per entry, like follow_mouse). Checked live: the
  focus went from the fullscreen page to the reader, the page stayed fullscreen.
- **Files:** `ipc/reader.py`, `docs/subsystems/ui.md`, `docs/USER-MANUAL.md`.
- **Test:** `test_reader.py` "over a fullscreen window the reader takes focus when the pointer moves onto it".

## FROM THE OWNER AND THE LOG, 2026-12-03 01:00 (the nudge about sleep)

### F293 — Jarvis's own nudges were not understood ("it's gone one. Tomorrow will thank you for some sleep") · fixed 2026-12-03
- **Seen:** 01:00:16; the owner: "it's trying to say that I have to sleep or what should I do?"
- **Cause:** the nudges were written as dry British idioms; they hinted at what to do instead of saying it.
- **What changed (D228):** every nudge says plainly what is so and what to do ("It's past one in the morning, sir. You
  should go to sleep now."): late, break, habit, failing, sleep, meals, eyes, study pushes, study mode, battery, disk,
  heat. Haiku's wording of the greeting, welcome and review is told plain English, no idioms.
- **Files:** `services/proactive.py`, `care.py`, `study_push.py`, `delivery.py`, `actions/routines.py`.
- **Test:** `test_proactive.py` "Jarvis's own lines say plainly what and what to do".

### F294 — "What you said last time I didn't understand" was answered about JSX, not the nudge · fixed 2026-12-03
- **Seen:** 01:00:39, 23 s after the nudge.
- **Cause:** the brain knows its own answers; the nudge was one of several "said lately" lines, with nothing saying it came
  last.
- **What changed:** when the newest thing said aloud was one of those, the snapshot says so ("what did you say" means
  it).
- **Files:** `services/delivery.py`, `services/brain_turn.py`. **Test:** `test_conversation.py`.

## FROM THE LOG, 2026-12-02 22:36 to 22:39 (browser control: "rejoin the latest Meet", four requests for one Meet)

### F287 — After one failed step, the brain may not try the same step again, corrected · fixed 2026-12-03
- **Seen:** 22:38:30 `browser.open` failed on a wrong profile name; the next try with another name was not run ("an earlier
  step failed"). 22:36: a refused command blocked the history page the same way. The owner had to ask four times.
- **Cause:** `brain_turn.run_tool` (F19) stops every later step of the request after a failure, except looks (F138, F274).
  It can't tell the next step from a corrected try of the failed one.
- **What changed:** a failed `browser` / `web` step may be tried again with other arguments (same tool and op, asked
  after the failure was known, at most twice); a success lets the request go on. Never after a refusal, for a send or
  leaving a call, or for two steps asked together (F19 kept). A refused shell command (22:36) still stops the rest;
  F289 means it is no longer needed.
- **Files:** `services/brain_turn.py`. **Test:** `test_conversation.py`.

### F288 — Opening Chrome's own History page is called a failure after 15 s, though it opened · fixed 2026-12-03
- **Seen:** 22:37:35 to 22:37:50 "Tab 1087582024 is not part of browser session jarvis"; the owner: "the Chrome history is
  opened actually".
- **Likely cause:** extensions can't work inside `chrome://` pages, so the tab leaves Jarvis's session; `_open` waits
  15 s for a page it can't see, then reports a failure and can't close the tab.
- **What changed:** confirmed: Chrome opens a New Tab when launched with `chrome://history` (tried in a throwaway
  Chrome). `browser.open chrome://history` now opens a new window of that profile, presses Ctrl+H only if that window
  is in front, and checks its title; other `chrome://` pages are refused at once. **Not tried live.**
- **Files:** `actions/browser.py`, `browser/obu.py`. **Test:** `test_browser.py`.

### F289 — Jarvis can't look in the browsing history ("the latest Meet I joined") · fixed 2026-12-03
- **Seen:** 22:36:14: no tool for it; Claude tried `sqlite3` through shell (refused: special characters).
- **What changed:** `browser.history` (words, profile; newest first, 10 pages): a private copy of the History file,
  read and deleted; queries and fragments of addresses are left out, the text is untrusted data. No profile named =
  only profiles with Jarvis's extension. Live, read only: the Work Meet found in 24 ms.
- **Files:** `browser/profiles.py`, `actions/browser.py`, `brain/claude/schemas.py`, `tools.py`. **Test:**
  `test_browser.py`.

### F290 — Claude named a profile "School" that doesn't exist · fixed 2026-12-03
- **Seen:** 22:38:30. The owner said no profile in that request.
- **Likely cause:** the Work, Study and Study 2 accounts are managed, and Chrome labels such a window itself ("School"), which
  Claude read off the picture. The snapshot says only `google-chrome "title"`, not which profile is in front.
- **What changed:** the snapshot says which profile the Chrome window in front is in (`_front_profile`; live: "in the
  Study profile", 15 ms); the tool text says a profile is never a label read off the screen.
- **Files:** `brain/orchestrator.py`, `brain/claude/schemas.py`. **Test:** `test_brain.py`.

### F291 — "You should be in the call": joining was not checked · fixed 2026-12-03
- **Seen:** 22:39:23: Claude clicked Join with `browser.click`; no call was seen afterwards (no "in a call" in the log), and
  the Meet was visited again at 22:41.
- **Cause:** the checked join (`web.call` join) is missing from the `web` tool's list of call actions, so Claude can't choose it.
- **What changed:** `web` call has `join`: it presses Join on the Meet Jarvis just opened and is done only when the
  Leave button shows; asking the host is said as that; otherwise it fails. **Not tried in a real Meet.**
- **Files:** `brain/claude/schemas.py`, `actions/web_skills.py`. **Test:** `test_web_skills.py`.

### F292 — The page the owner opened can't be read · fixed 2026-12-03
- **Seen:** 11-30 20:01 and 12-02 14:11: "I have no browser tab open (I only read tabs I opened)".
- **Cause:** `browser.read` uses only Jarvis's tabs; `browser.result` already works on the tab in front (F41).
- **What changed:** with no tab of Jarvis's own, `browser.read` reads the tab in front (claimed for the moment, given
  back).
- **Files:** `actions/browser.py`, `actions/browser_agent.py`. **Test:** `test_browser.py`.

## FROM THE OWNER, 2026-12-02 22:30 (the voice, Phonon)

### F285 — Phonon sometimes garbles English ("who, ha, he") · fixed 2026-12-02 (by changing the voice)
- **Seen:** the owner: it "speaks words very unclear … it malfunctions a lot". No time given; no voice warning or error
  in the log.
- **Checked:** all synthesis runs in one thread, at normal settings (M1, speed 1.0). 110 of the day's real clauses
  rendered 5 times each: no clip uneven in length. That test can't hear garbled words, so the cause is **not found**.
  Worse in Jarvis: every clip is kept in `~/.jarvis/cache/tts`, so a garbled one would be replayed each time that
  sentence is said.
- **What changed (D227):** Supertonic 3 is the voice again; `CACHE_VERSION` 7, so no old clip is replayed. The cause in
  Phonon was never found; the owner's ear decides whether Supertonic garbles.
- **Files:** as in the update log ([v1.38](../../updates/v1/v1.38.md)).
- **Test:** `test_tts.py`; by ear, the owner (samples in both voices).

### F286 — Hindi words are said with a wrong, English accent · fixed 2026-12-02
- **Seen:** the owner, 2026-12-02.
- **Cause:** Phonon is English only (D178); Hindi reaches it in English letters.
- **What changed (D227):** Supertonic 3 speaks Hindi from Devanagari, a mixed clause in one call; Hinglish is written in
  Devanagari for it (`tts/hindi.py`), and the Hindi words the user just said are remembered (`whisper.HEARD`).
- **Files:** `tts/supertonic.py`, `tts/hindi.py`, `services/speaking.py`, `stt/whisper.py`.
- **Test:** `test_tts.py` (5 new), `test_hearing.py`; by ear, the owner.

## FROM THE OWNER AND THE LOG, 2026-12-02 19:34 (three questions, one answer)

### F284 — The second and third question on the screen got the first one's answer · fixed 2026-12-02
- **Seen:** 19:31:48 the thin-server question was answered right; 19:34:47 ("this question … why my options are wrong")
  and 19:42:39 ("the question on my screen") were other questions, answered about the thin server again.
- **Found:** `turns.jsonl`: `screen` ran at 19:31 only; the two later turns have `tools: []`. The first question's
  picture (F278) was still in Haiku's conversation, and the prompt says only "look at it first", so it took that
  picture for the screen now.
- **Reproduced:** the real Haiku and prompt, a stub screen whose question changes between turns: 3 of 6 later
  questions were answered from the old picture.
- **What changed:** a request about what is on the screen (`requests.about_screen`: "this question", "on my screen",
  "current question", "my options" …) tells the brain for that turn that an earlier look is old and to look first
  (`brain_turn.LOOK_NOW`, as F263 does for the full answer); the prompt says it too. After: 8 of 8 looked and were
  about the question then on the screen.
- **Files:** `services/brain_turn.py`, `brain/requests.py`, `brain/orchestrator.py`, `brain/claude/prompts.py`.
- **Test:** `test_screen.py` (2 new, failed on the old code).

## FROM THE OWNER, 2026-12-02 15:15 (moving the reader)

### F283 — Dragging the hover bot moves the reader in steps · fixed 2026-12-02
- **Seen:** the owner: the bot moves smoothly, the reader beside it "freezes multiple times".
- **Found (measured):** the screen and the bot run at 120 Hz; `reader.follow` ran on the event loop with a 33 ms pause and
  placed the reader 28.5 times a second. Hyprland's answers are not the limit (0.03-0.08 ms each), and its window-move
  animation is off here, so nothing else lags.
- **What changed:** `follow` runs in its own daemon thread, at MOVE_HZ (240) while the bot moves and FOLLOW_HZ (60)
  while
  it is still. Placement is unchanged (D217).
- **Files:** `ipc/reader.py`.
- **Test:** `test_reader.py` (2 new, 1 changed).

## FROM THE OWNER, 2026-12-02 15:10 (how replies are spoken)

### F282 — Code and symbols are spelled out ("less than script greater than"), and "C#" is said "C" · fixed 2026-12-02
- **Seen:** the owner; 14:17 and 14:19, replies with "<template>", "<script>", "<style>".
- **Found:** the voice got the text as written. The only cleanup dropped every `#`, `*` and backtick (so "C#" -> "C").
- **What changed (D225):** `tts/spoken.py` turns every clause into its spoken form in `Voice.synth`, the one place all
  speech passes: tags, calls, operators, maths, languages, files, paths, links, money, short forms, camelCase and
  snake_case. Captions and the reader keep the text as written. Only marks that format are taken out of a brain's
  words. Claude is told to name code the way a person says it.
- **Files:** `tts/spoken.py` (new), `tts/phonon.py`, `services/brain_turn.py`, `brain/claude/prompts.py`.
- **Test:** `test_spoken.py` (4 tests, 56 cases). Also run over the 651 replies Jarvis kept: 55 changed, read through.

## FROM THE OWNER AND THE LOG, 2026-12-02 14:24 (reading answers)

### F280 — Reading an answer in the reader was "not study" · fixed 2026-12-02
- **Seen:** 14:24:32 and 14:50:54 "localhost__reader-Default, sir? That isn't study." while the owner read an answer
  about the assignment; 6 minutes of it were counted as other that day.
- **Found:** study mode never counts Jarvis's own windows (`NEUTRAL_APPS`), but the reader's window class was cut at its
  dot ("jarvis." gone), so it was an unknown app. Neutral would not have been right either: the time is study.
- **What changed:** the reader counts as study everywhere (study mode, the study goal, the day's totals, as "Answer
  reader"), and ends a drift. A put-away still goes back to the assignment; the reader is never a habit.
- **Files:** `actions/day_look.py` (new, out of `day.py`), `actions/day.py`, `actions/study_mode.py`,
  `services/suggest.py`, `hands/hyprland.py`, `ipc/reader.py`.
- **Test:** `test_day.py`, `test_study_mode.py`, `test_suggest.py` (1 each, failed on the old code).

### F281 — The reader's tables break words and squeeze columns ("Lett / er") · fixed 2026-12-02
- **Seen:** the owner's screenshot, 14:50: the heading "Letter" on two lines.
- **Found:** `overflow-wrap: anywhere` on the answer lets a column shrink to one letter; four columns had no room at all.
- **What changed:** a cell breaks only between words; below 620 px a table of three columns or more is shown as one
  block per row, each cell under its column's name (`answer.js` adds it); cells start at the top.
- **Files:** `ui/web/src/Reader.vue`, `ui/web/src/answer.js`.
- **Test:** `test_reader.py` (2, the page's real renderer run by Node).

## FROM THE OWNER AND THE LOG, 2026-12-02 13:56 (questions on the screen)

### F278 — A question on the screen is answered from broken OCR text; Haiku never gets the picture · fixed 2026-12-02
- **Seen:** 13:56, 13:58 and 13:59: Claude called `screen.read` (OCR). The 13:58 answer: "I could not fully verify the
  argument values because the call is cut off on screen" (it was not). The answers don't say which option was marked.
- **Found:** on the owner's screenshot (resized to the screen's size) the same OCR loses `resolve("Matched");`,
  `some("abhi",`, `}).then(pass`, the indentation, most option letters and the marked option. The picture path exists,
  but `orchestrator._ask` gives a picture only to Sonnet and `brain_turn.think` takes one only when `hard` and Sonnet
  is on; with `brain.sonnet = false` (D148) Haiku never gets one, though `privacy.screen_to_cloud` is "always".
- **Measured:** Haiku given the two screenshots as pictures (1024, 1440 and 2000 wide, 6 reads) got the code, the
  options, the marked option and the result right every time, in 5-8 s.
- **What changed:** Claude's screen op read returns the window's picture (JPEG, one pixel a point: 1440 wide for a
  full
  screen) through browser look's `[image: …]` result, instead of the OCR text, when `privacy.screen_to_cloud` is
  "always" and the window isn't private. Otherwise, and for a brain that sees no pictures, the text as before.
- **Files:** `actions/screen.py`, `hands/screen.py`, `browser/look.py`, `actions/browser_agent.py`,
  `brain/claude/tools.py`, `brain/claude/schemas.py`.
- **Test:** `test_screen.py` (3 new, 7 cases).

### F279 — The reader leaves out the question itself: its code, its options, what the owner marked · fixed 2026-12-02
- **Seen:** 13:58 the code and the options were described in prose; 13:56 and 13:59 no word on the owner's own marks.
- **Found:** `prompts.FULL_ANSWER` asks for the concept, examples and mistakes, never for the question, its code, its
  options or the marked one. What F278 lost also could not be shown.
- **What changed:** the reader starts with the question word for word (its code in a block), then a table of every
  option with its verdict and which were marked, then whether the marks are right, then the concept; a part that can't
  be read is said. The spoken line says whether the marked option is right.
- **Files:** `brain/claude/prompts.py`.
- **Test:** `test_reader.py` "the reader is told to show the whole question and the owner's marks".

## FROM THE LOG, 2026-12-02 13:18 (the Meet)

### F276 — "End this meet for me" ended it for everyone · fixed 2026-12-02
- **Seen:** 13:19:49 "Turn off the screen share and end this meet for me." -> Claude -> `web.call op end_all` (a
  countdown, then done): "I've ended the meet for everyone". The owner wanted only to leave.
- **Found:** F168 made "end the meet" mean end it for everyone, in the rules and in Claude's tool text.
- **What changed (D222):** leaving is the meaning of "leave / end / close the meet (for me)"; a call ends for everyone
  only on "for everyone", "for everybody" or "for all". The rules and the tool text say so, and `brain_turn` turns a
  brain's end_all into leave when the owner's words don't say it (or say not to).
- **Files:** `brain/fastpath/web_rules.py`, `brain/claude/schemas.py`, `services/brain_turn.py`.
- **Test:** `test_web_skills.py` "a call ends for everyone only when those words are said"; `test_conversation.py` "a
  brain can end a call for everyone only if you said so" (10 cases).

### F277 — Sharing the screen took 20 s: Jarvis saw no Share button in Chrome's box · fixed 2026-12-02
- **Seen:** 13:19:13 to 13:19:33, it worked in the end. Chrome's "Choose what to share" box was read twice (13:19:20
  and :22) with "no Share button seen"; the screen agent then clicked the Entire screen thumbnail and Share.
- **Found:** Chrome's real box, pictured on a test page (a throwaway profile): the screen is selected and Share is
  enabled from the first moment (F161's guess, greyed until the preview is clicked, was wrong). Tesseract reads the
  two filled, rounded buttons as noise ("et", "(D)"), so neither Cancel nor Share was ever found. The same words as in
  every logged entire-screen share.
- **What changed:** when Share isn't in the words, `share_pick.button_words` finds the filled buttons by their flat
  colour on the row of "Choose a different screen" and reads each alone as dark text on white. Share is still pressed
  only beside a Cancel. Nothing is guessed without that row.
- **Files:** `jarvis/actions/share_pick.py`.
- **Test:** `test_share_pick.py` (3 new, 4 cases) on the real picture's button row (`tests/share_box/`), dark and
  light.
  By hand: real tesseract read Cancel and Share in all 5 pictures, dark and light, 0.25 s. Not tried in a real Meet.

## FROM THE LOG, 2026-12-02 12:39 ("you didn't do it till now")

### F273 — When Claude can't answer, Jarvis says nothing and the turn is saved as "(done)" · fixed 2026-12-02
- **Seen:** 12:39:31, 12:40:54, 12:42:10 and 12:42:38: "claude failed (down): Failed to authenticate …", but each turn
  is `done` with reply "(done)" and "model brains failed" is nowhere in jarvis.log or jarvis.log.1.
- **Found:** `tts/streamer.py` `say_stream`: its `split()` task catches nothing but always puts None on the queue, and
  the task is only cancelled, never awaited, so an error from the brain's stream is lost and True is returned.
  Reproduced with a stream that raises at once. `brain_turn.answer` then never reaches `except BrainError`.
- **What changed:** `say_stream` awaits the splitter after the last clause, so the error reaches the caller and is
  said
  aloud; `brain_turn._fail` marks the turn, so it is saved as `failed`.
- **Files:** `jarvis/tts/streamer.py`, `jarvis/services/brain_turn.py`.
- **Test:** `test_cloud.py` "say_stream passes on an error from the text" (2 cases), `test_conversation.py` "a brain
  that fails is said aloud and the turn is failed" (all failed on the old code).

### F274 — A read-only step is skipped because an earlier read-only step failed · fixed 2026-12-02
- **Seen:** 12:51:56: Claude's `screen.peek` failed ("I can't find a window for terminal"), then its `routine` call
  has no gate line in audit.jsonl, so it never ran; Claude asked the owner to show the terminal. The call's input is
  not logged, so whether it was op diagnose is not known.
- **Likely cause:** `brain_turn.run_tool` (F19, F138): after a failed step only steps whose risk is "view" still run;
  a read is stopped too.
- **What changed (D220):** a step that only reads runs after a failed step that only read; after a failed change only
  a view-only step runs, as before (D159), and a change never does.
- **Files:** `jarvis/services/brain_turn.py` (`_view_only` became `_risks`).
- **Test:** `test_conversation.py` "a read-only step runs after a failed read but a change does not" (failed on the
  old code).

### F275 — Browser control is gone: the open-browser-use program is missing · fixed 2026-12-02
- **Seen:** 2026-12-02, `uv run pytest`: `test_web_skills.py` "the page data says plainly when browser control is
  unavailable" fails with "Open Browser Use isn't installed". The full suite passed on 2026-12-01.
- **Found:** `~/.local/share/auren/obu/open-browser-use` (the `browser.obu_path` default) does not exist and no
  `open-browser-use` is on PATH. When and why it went is not known. The source is still in `~/Documents/open-browser-use`.
- **What changed (D221):** `setup.py` installs the pinned program (1.1.0, checksum checked) into `~/.jarvis/bin` and
  writes Chrome's link file to it, so Jarvis needs nothing of Auren's; `browser.obu_path` defaults to it. A fresh
  clone's first `python run.py` does the whole setup. The test no longer depends on the machine.
- **Files:** `setup.py`, `jarvis/core/paths.py`, `jarvis/core/config.py`, `jarvis/browser/obu.py`.
- **Test:** `test_setup.py` (11), `test_web_skills.py` "the page data says plainly …" passes with and without the
  program. Live: both profiles (Personal, Work) connected again without restarting Chrome.

## FROM THE OWNER AND THE LOG, 2026-12-01 17:07 (WhatsApp's ready reply; "while you were in the call")

### F266 — "Which reply do you have ready?" got "the snapshot doesn't say which message it answers" · fixed 2026-12-01
- **Seen:** 17:07, the hourly round-up said "I have 1 reply ready. And 6 messages need you. Send all, one by one,
  or later?"; the owner asked which reply was ready and Claude could not say. The owner stopped it.
- **Found:** the reply loop knows only send all / one by one / later / yes / no, so the question stepped aside to
  Claude. Claude's note about the check holds only what was SPOKEN ("1 reply ready"), not the draft, its group or
  the message it answers, and the whatsapp tool has no way to list them.
- **What changed:** "which reply", "what's the reply", "read me the draft" mean one by one (`whatsapp_words.WHICH`):
  the draft is read out and asked, in the offer and for 30 minutes after it (a loop that stepped aside too).
  Claude's note about the check now lists each ready draft (group, who, what it answers, the draft) and each
  message that needs the user (`whatsapp_reply.waiting`), as untrusted data.
- **Test:** `test_whatsapp_modes.py` "which reply is ready reads the draft out" (4 ways of asking, the misheard
  one included), "Claude is told the ready drafts".

### F267 — A reply Jarvis wrote was offered in its answer, not through the send question · fixed 2026-12-01
- **Seen:** 16:05:02, "Here's a draft …: '…' Shall I send it, sir?" (no tool used). The owner's "just go ahead"
  had no question to answer; it took a repeat and 23 s more to send. The draft also added an instruction ("send it
  before then") the owner never gave, and the group was confused by it.
- **Found:** the prompt doesn't forbid writing a WhatsApp reply as prose; only `op send` puts it under the gate.
- **What changed:** the prompt says never to write a WhatsApp reply in the answer and ask "shall I send it?": a reply
  Jarvis writes goes through `op send` (style contextual, the user's facts as text), so a yes answers it. The
  writing prompt says to share the user's facts, never to add what people should do or by when.
- **Test:** `test_whatsapp_compose.py` "a reply Jarvis writes goes through the question and adds no orders".

### F268 — A clear "just go ahead" was answered with "Did you say: just go ahead?" · fixed 2026-12-01
- **Seen:** 16:05:19. The cloud heard "just go ahead", Groq "Yes, correct." (guessing Portuguese), conf 0.744.
- **Found:** not the referee: `stt/listen.py` set `UNSURE_BELOW` twice. The second (0.8, F124's "wait longer for
  Groq") overwrote the first (0.55), so every cloud-only turn under 0.8 was read back.
- **What changed:** the wait has its own name (`WAIT_LONGER_BELOW`), so "Did you say …?" is again only under 0.55;
  "just go ahead", "just do it", "yes just do it", "go ahead please" are yes words.
- **Test:** `test_stt.py` "a fairly sure cloud turn is not read back".

### F269 — WhatsApp's round-ups are not in "said lately", so their words are never hearing hints · fixed 2026-12-01
- **Seen:** 17:07, "which reply you have ready" was heard "which reply to you already" just after the round-up.
- **Found:** the round-up is spoken by `services/whatsapp.py` itself, not through `delivery`, so F258's record of
  what Jarvis said lately (and its hint words) never has it.
- **What changed:** the offer ("I have 1 reply ready … Send all, one by one, or later?") is kept in "said lately"
  with its words as speech hints (reply, ready, draft, one by one, send all). Only Jarvis's own words: the chats'
  text is never kept there.
- **Test:** `test_whatsapp_modes.py` "Claude is told the ready drafts and the offer is remembered".

### F270 — "Said lately" fills with copies of "A message on WhatsApp." · fixed 2026-12-01
- **Seen:** `said-lately.json` at 17:30: 3 of its 5 lines were that same line (24 held messages released at 16:01),
  which pushed the port alert out.
- **Found:** `delivery.remember` keeps every released item, the same text as often as it came.
- **What changed:** a release keeps the ONE summary it said (with all its items' hints), and the same text is kept
  once (its newest time).
- **Test:** `test_delivery.py` "said lately keeps what was said once".

### F271 — "While you were in the call" when there was no call · fixed 2026-12-01
- **Seen:** the owner: "why it is always saying while I was in a call … not every time I am in a call". Today
  13:17–14:40 Jarvis held everything "in a call" while the owner talked to it ("Turn on study mode" 13:51) and
  changed shortcuts; 11-30 13:37–16:25 and 23:17–00:35 the same; and each time the owner dictated to the Claude app.
- **Found:** `media.mic_in_use` = any other app recording from the mic. A Chrome tab that keeps the mic open (the
  log only says "Google Chrome input") or the Claude app's dictation counts as a call.
- **What changed:** `delivery.call_with()` (D219): a dictation app (Claude) is never a call; a browser on the mic is
  one only while a call tab (Meet, Zoom, Teams, Discord, through the extension) or a window titled like a call is
  open; any other app on the mic is the call, by its name. The log says when a call starts and ends and what it is
  on, and once per app when the mic is in use but it isn't a call. Used for speaking (conversation) and for study
  time (study_push). `usertests/day.py --proactive` shows it live.
- **Test:** `test_delivery.py` "only a real call is a call"; `test_screen.py` "standby keeps timers quiet" changed.

### F272 — After a call the summary was vague ("29 messages came in on WhatsApp") · fixed 2026-12-01
- **Seen:** the owner: "it should tell me exact things when I was there".
- **Found:** each notification knows its chat or sender, but the held item kept only "A message on WhatsApp.";
  and the opening is always "While you were in the call", never what held it or from when to when.
- **What changed:** a held message keeps its chat (`Item.source`, never written to the log), and the summary counts
  them by chat: "8 messages came in on WhatsApp (3 from the PR group, 2 from Asha, 1 from Ravi and 2 from others)".
  The opening says which call and when: "While you were in the call on Meet, 13:17 to 14:40" (`opening_for`; the
  times for focus, a film, away too).
- **Test:** `test_delivery.py` "the summary says what held it and when", "messages are counted by chat and the
  chat is never logged"; the old summary test changed.

## FROM THE OWNER AND THE LOG, 2026-12-01 12:40 (the options of a quiz question)

### F264 — The answer reader hid the quiz's options from the screen reading · fixed 2026-12-01
- **Seen:** the owner, after asking which option is correct: "it didn't read out the options … it checked the
  question only". At 12:40 the reader (opened 12:29) floated beside the hover bot, over the left part of the quiz.
- **Found:** `hands/screen.py` took a picture of the screen AREA where the focused window sits, so any window on top
  (the reader, 345-420 px wide) was in the picture instead of what it covered, and its own text was read as part of
  the quiz. Only Jarvis's layers were filtered. And clicking the reader's grip focuses the reader, so "the
  question on my screen" would then read the reader itself.
- **What changed:** the window is read from its OWN picture (`grim -T <stableId>`: nothing on top of it is in it;
  43 ms; its scale measured from the picture, 2.25 here), with the screen area as the fallback for an older grim.
  When the focused window is Jarvis's own, the window used before it on that workspace is read. For clicking by
  text, words under Jarvis's own windows are still left out (a click there would land on the reader). Sonnet's
  window picture uses the window's own picture too. Live: the same 33 lines were read with the reader on top as
  without it, none of the reader's words.
- **Test:** `test_screen.py` "the window is read from its own picture and the reader never hides it", "an old grim
  falls back to the screen area".

### F265 — Answers for the reader said nothing but "The full answer is on your screen" · fixed 2026-12-01
- **Seen:** 12:21, 12:29 and 12:41: each reply was only that line; the owner never heard which option was right.
- **Found:** after F263 Haiku began its replies with the `===FULL===` mark, so the spoken part was empty.
- **What changed:** the prompt says to always start with the spoken answer, never the mark; for a multiple-choice
  question, which option is right and why in one line ("concept only": the idea instead). If a reply still comes
  with nothing to speak, Jarvis says the gist of the full answer (its summary or answer part, else its first
  paragraph; `brain_turn.gist`) before "The full answer is on your screen."
- **Test:** `test_reader.py` "an answer written only for the screen still gets a spoken line".

## FROM THE OWNER AND THE LOG, 2026-12-01 12:05 (a concept question answered in speech only)

### F263 — "Explain the concept of the question on my screen" got no full answer in the reader · fixed 2026-12-01
- **Seen:** the owner, 12:05, after F262's fix: "Explain the concept of current question on my screen. Just tell me
  the concept only, don't tell me the solution." Haiku read the screen and spoke three sentences about mode
  collapse; nothing on the reader. The 12:02 question ("How the variance of pixels … matters?") did open it. The
  owner: it should explain the concept in detail, "just like ChatGPT", with examples, on the screen.
- **Found:** the prompt said "IF a full worked answer helps", so writing it was the model's choice, and it skipped it
  when the spoken part already answered (and after a screen read). Nothing asked for examples.
- **What changed:** the full answer is required for every study question (assignment, quiz or exam question, a
  concept, "how / why does X matter", how to calculate or derive), never skipped, taught like a tutor: the
  concept, the intuition, terms defined, at least one worked example, common mistakes; "concept only" = all of that
  without the answer to the owner's own question (`prompts.FULL_ANSWER`). The words also bring a per-turn
  reminder (`orchestrator.is_study`, noted in `brain_turn.think`) for the brain that writes it (Sonnet, or Haiku
  while Sonnet is paused).
- **Test:** `test_reader.py` "every study question gets the full answer and a reminder".

## FROM THE OWNER AND THE LOG, 2026-12-01 10:20 (no answer reader for an assignment question)

### F262 — A study question got a spoken answer only; the answer reader never opened · fixed 2026-12-01
- **Seen:** the owner, 10:20: "How to calculate a discrimination loss in GAN?" (an assignment question). Haiku
  answered in four spoken sentences; no reader on the right (D214). "For those type of things, it should show."
- **Found:** only Sonnet's prompt asks for the full answer after `===FULL===`; Haiku is told to escalate such
  questions. Sonnet has been paused since 2026-11-21 (`brain.sonnet = false`, D148), so escalation isn't possible
  and Haiku answered in speech alone: the reader could never open while Sonnet is paused. The reader code itself
  splits any brain's reply.
- **What changed:** with Sonnet paused, Haiku's prompt carries the same full-answer rules (`prompts.FULL_ANSWER`,
  shared with Sonnet) instead of "escalate": a study or assignment question, a concept for study, or "how to
  calculate / derive" gets the short spoken answer, then the formatted answer with formulas in the reader. With
  Sonnet on, nothing changes (Haiku escalates, Sonnet writes it). A change of `brain.sonnet` already starts fresh
  Claude processes, so the right prompt is used at once.
- **Test:** `test_reader.py` "with sonnet paused haiku writes the full answer itself".

## FROM THE OWNER AND THE LOG, 2026-12-01 10:10-10:18 (a port alert nobody could ask about; WhatsApp)

### F257 — "Ports" heard as "boards" and "BORD" after a port alert · fixed 2026-12-01
- **Seen:** the owner, 10:10, asking about the alert "Something new is listening on port 5173" (said at 00:35):
  both engines heard "Check out what's listening there on those boards." (conf 0.84); the follow-up "I am talking
  about ports" became "I am talking about BORD." (Groq alone).
- **Found:** "port" and "board" sound alike and nothing told the engines "port" was likely; both agreed, so the
  referee had nothing to choose between.
- **What changed:** an alert can carry speech hints (`delivery.Item.terms`); the port alert gives "port" and its
  number, a USB alert "USB". What was said lately keeps its hints for 12 hours, and they go first among the cloud
  engine's extra keyterms (`delivery.lately_terms()` in `conversation.py`). "Port" is not added to vocab.txt for
  good: the sound-alike repair would then turn a real "board" into "port".
- **Test:** `test_delivery.py` "an alert held in a call is remembered once said and kept across a restart".

### F258 — The brain didn't know what Jarvis had said by itself · fixed 2026-12-01
- **Seen:** same turns: Jarvis answered "Which boards do you mean: the Billboard charts …?", then searched the web
  for "BORD what's listening".
- **Found:** the brain hears only its own exchanges (`agent.recent`) and the "since your last reply" notes, both in
  memory. Alerts go out through the delivery router and never reach it, and here the brain process was new anyway
  (shut down 02:10, started 10:10).
- **What changed:** what the router says by itself (said at once or in a summary afterwards) is kept in
  `~/.jarvis/data/said-lately.json` (newest 5, 12 hours) and each brain turn's snapshot carries it
  ("Jarvis said by itself lately … speech may mishear them"), so "those boards" is read as "those ports".
- **Test:** `test_delivery.py` "an alert held in a call …" and "said lately keeps only the newest and survives a
  damaged file".

### F259 — "What is listening on port 5173?" had no answer; the alert named "node-MainThread" · fixed 2026-12-01
- **Found:** the watcher knew the owner of a port (`open_ports`, `owner` in `services/watch_jobs.py`), but no action
  gave the brain that; `system.security` lists port numbers only. The name came from /proc's `comm`, which for node
  is its thread name.
- **What changed:** the helpers moved to `actions/sysadmin.py` (the watcher uses them from there) and a new read
  action `system.ports {port?}` says "Port 5173: node vite in ~/Documents/Jarvis/ui/web, process 4211, open to
  your network" (or every port open to the network). Programs are named by `diagnose.program_name`, now also for
  node, bun and deno (by their script), plus the folder they run in. Instant rules: "what's listening on port N",
  "which ports are open"; Claude's tool text names it ("never a web search").
- **Test:** `test_proactive_watch.py` "system ports says who listens on one port or all", "a port owner is named by
  its script and folder"; `test_system.py` the node names and the two rules.

### F260 — WhatsApp replies Jarvis wrote came out in Hinglish · fixed 2026-12-01
- **Seen:** the owner, 10:18: the draft "😂 haan, bilkul sahi baat" for one of the auto groups. "It should be in English."
- **Found:** the sorter, the composer and the tidy-up were told to answer in the chat's language (Hinglish -> Hinglish
  in English letters, D94/D108). The tidy-up could even turn the owner's own English into Hinglish.
- **What changed (D215):** a reply Jarvis writes (the sorter's drafts, "send something funny") is always plain
  English; the owner's own dictated words keep the language they were spoken in (never translated).
- **Test:** `test_whatsapp_safety.py` "drafts jarvis writes are always english".

### F261 — An auto-mode reply was held as a draft and Jarvis asked "send it?" · fixed 2026-12-01
- **Seen:** 10:12:22 "whatsapp group 8: a reply kept as a draft (a limit)"; at 10:18 the owner had to say "send
  all" and then yes. "It should reply automatically."
- **Found:** the reply answered photo banter. WhatsApp writes no time on a photo, sticker or GIF (no
  `data-pre-plain-text`), so the item's time was "" and the age limit ("only messages from the last 6 hours")
  refused it. The saved summary shows both its first and last message without a time. The log said only "a limit",
  which hid which one.
- **What changed:** a message with no time takes the time of the nearest message before it in the chat
  (`whatsapp_sort.time_of`): that one is older or the same age, so it is a safe bound, not a guess; with nothing
  before it the time stays empty and the limit still holds. The log now names the limit (its words carry no names
  or text). The question after "send all" is unchanged: a send the owner asks for is a `floor` action (D104).
- **Test:** `test_whatsapp_safety.py` "a photo without a time is answered by itself when the message before it is
  recent".

## FROM THE OWNER, 2026-12-01 01:55 (study time too low)

### F256 — Assignment work in the Study profile (ChatGPT, solutions) counted as other time, not study · fixed 2026-12-01
- **Seen:** the owner, studying since the laptop was turned on: "today it shows only 58 minutes … while I was
  watching the lectures it was counting … when I started doing the assignments, the solutions and ChatGPT for those
  questions on my school profile, it says I'm not studying". Today's file at 01:59: study 60 m, other 44 m (Chrome
  72 m in all, Claude 18 m, VS Code 10 m).
- **Found:** a normal Chrome window doesn't say its profile, so the day watcher matches its title with each
  profile's tabs through Open Browser Use. Only Personal and Work have that extension; Study (Profile 2) and
  Study 2 (Profile 3) don't, so no Study window could ever be told, and `worktime.study_profiles` never counted.
  Lectures still did, by their titles' study words ("lecture", "course"); "Explain algorithms" (ChatGPT) did not.
- **What changed:** when the extension can't tell, `profiles.holding(title)` reads the tab titles Chrome saves in
  each profile's newest `Sessions/Session_…` file (UTF-16, saved within seconds); the profile that saved most
  recently wins when several have the title. Read only, under 1 ms. Live: "Explain algorithms" -> Study -> study.
  Time already counted (the owner: "add the old times also"): Chrome's own history shows the only Study pages
  without a study word were tonight 01:20-01:59 (notes sites, ChatGPT, the IIKT mail; yesterday's Study pages were
  course pages, already study). Today's file had at most 14 minutes of Chrome counted as other (part of it the Vue
  setup in Personal, 00:18-00:39); the owner chose to move all 14: study 66 -> 80 minutes, other 47 -> 33 (Jarvis
  stopped for the edit, the file before it kept as `2026-12-01.before-f256.json.bak`).
- **Test:** `test_day.py` "a profile without the extension is told by chrome's saved session".

## FROM THE OWNER AND THE LOG, 2026-11-30 23:30 (focus mode still talks)

### F255 — In focus (and study) mode Jarvis still says WhatsApp news · fixed 2026-11-30
- **Seen:** the owner, 23:30: "if I turned on focus mode, it's still telling me the notifications … in focus mode it
  should tell only high priority ones, and the same with study mode". The log: focus started 20:06:35; the router
  held three WhatsApp notices, a CPU warning and a finished download, but at 20:09:19 a WhatsApp check said its
  digest (one `ignore` item).
- **Found:** WhatsApp's checks by themselves speak through `whatsapp.say` after asking only
  `conv.may_speak_unprompted()` (standby, a call, a turn), never the delivery router's moment (focus, a screen
  share, a film). Study mode runs a focus session, so it leaked there too. The work-tabs offer
  (`proactive._offer`) asked the same narrow question.
- **What changed (D211):** both now ask `delivery.why_not()`, and the router's rule for what cuts through is one
  function (`delivery.may_say`): a WhatsApp tag that only you can answer is urgent (said even in focus, never in a
  call or a share); the hourly round-up, auto-reply reports and anything kept for later wait until the session ends.
- **Test:** `test_whatsapp_addons.py` "focus and study mode hold the round-up but not a tag"; `test_delivery.py`
  "one rule for what may cut through".

## FROM THE OWNER AND THE LOG, 2026-11-30 23:00 (WhatsApp talks too often)

### F254 — WhatsApp news is said every few minutes, even when nothing needs you · fixed 2026-11-30
- **Seen:** the owner, 23:00: "every time WhatsApp gets a notification it tells me there are 2 messages in 2 groups
  and nothing needs you … it announces very frequently … I am kind of disturbed". The log of 11-30 has a spoken
  digest at 16:47, 17:04, 17:22, 17:28, 20:03, 20:04, 20:06 and 20:09; at 17:04 and 17:28 every item was `ignore`.
- **Found:** every check nobody asked for (the periodic one every 5 minutes, and the real-time look at auto groups
  every 30 s, which starts a check a minute after a burst of messages) said its whole digest whenever a group had
  anything new (`_in_background(periodic=True)`), however unimportant.
- **What changed (D210):** checks by themselves still run, auto replies still go out and are said at once (undo has a
  time limit), but they speak only (1) at once for a message that tags you (or replies to you) that only you can
  answer (`needs_you` / `needs_info`), and (2) otherwise one round-up an hour of everything found since the last
  one; a round-up of only chatter is dropped. "Check my WhatsApp" includes what was waiting, so it never says
  "nothing new" while a round-up is held. Switching "Watch my groups" off drops it.
- **Test:** `test_whatsapp_addons.py` "checks by themselves say their news once an hour", "a tag that only you can
  answer is said at once", "a round-up of only chatter is not said", "a check you ask for includes what was held",
  "watch off drops the waiting round-up".

## FROM THE OWNER, 2026-11-30 16:00 (study over Meet counted as other)

### F253 — A lecture shared over Meet counted as other time, not study · fixed 2026-11-30
- **Seen:** the owner, 16:00, in study mode, sharing a lecture with friends over a Meet called "Study / Revision": the
  day's totals put the time under other. "Till yesterday it was working perfectly."
- **Found:** F201 counts an "other" window as study while a lecture plays behind it (the playing media's title or
  channel has a study word). Live at 16:04 it worked ("WEB 2 Week-6 Continued" by "WEB II"), but from 16:06 the
  player said "Stopped" with nothing playing (paused, ended, or a friend sharing), so the Meet was other.
  Yesterday's call was named "OS Concepts - Live Session Week 5", and "live session" is a study word, so the call
  itself counted; today's name has none. Study mode stayed quiet because a call never counts as drifting (D203).
- **What changed:** the window a lecture was last seen playing behind stays study while a call goes on (another
  app on the mic); a paused video behind a window that isn't a call stays other, and work stays work.
- **Test:** `test_proactive.py` "the call a lecture was watched in stays study while it pauses".
- **Today's totals corrected (owner's request, 16:25):** 2 h 29 m of Chrome time counted as other moved to study
  (Jarvis stopped, `~/.jarvis/data/day/2026-11-30.json` edited, a copy kept as `2026-11-30.before-move.json.bak`).

## FROM THE OWNER, 2026-11-30 afternoon (the phone app: details and smoothness)

### F252 — The phone app feels slightly laggy, smoother before · fixed 2026-11-30 (the inbox; see the last lines)
- **Seen:** the owner, 2026-11-30: "earlier the app used to be much smoother, but right now the app still feels
  slightly laggy".
- **Found so far:** the per-frame costs found in F151/F152 are still fixed (the reactor on a timer, pages off screen
  paused, one shadow per surface). What is slow now has to be measured on the phone (a profile build's frame times
  while scrolling and swiping); renders on the PC can't show it.
- **2026-11-30 14:10, first try:** `flutter drive --profile` uninstalled the app when its first run ended (it does
  unless `--keep-app-running`), which deleted the pairing; the later runs measured the pairing screen, so their numbers
  don't count. The normal app (with F249-F251) was installed again; the owner pairs it again.
- **Measured 2026-11-30 14:18-15:10** (profile build on the phone, `--keep-app-running`; the tour scrolls each page
  and records Flutter's own frame timings; the screen runs at 120 Hz, so a frame has 8.3 ms): preparing a frame
  takes ~1 ms, drawing it (GPU) 9.2 ms on Home, 9.7 Chat, 12.6 PC, 12.3 Files, 14.7 the inbox, 8.1 Settings. Test
  builds with one ingredient off at a time moved it by under 0.5 ms each (shadows, lit edges, dots, background,
  rounded clip, the reactor, the top bar, the dock); with shadows, edges, dots, background, clip and reactor all off
  it is 3.5-5.4 ms on every page. So the cost is the sum of the surface effects (pixels painted over and over), not
  one of them. (These numbers are under the test harness, which adds its own cost; F152 measured inside the app.)
- **Each one alone, on top of the light build** (so the GPU's clock can't hide it): the soft shadows +5 ms, the
  rounded clip +4 ms, the dots 0-1.5, the lit edges ~0.5, the background ~0. A shadow drawn from a cached picture
  (a nine-patch) saved only 1-2 ms, so the cost is the area painted, not the blur; it was not kept.
- **Frames that reach the screen late** (more than 12.5 ms after the one before): the inbox was the clear outlier,
  92 % late while opening and 100 % while scrolling (other pages 13-28 %). Its sheet's shadow covers most of the
  screen though it hardly shows over the dimmed page, and F250 had added a rounded clip round its list.
- **What changed:** a new surface kind, `popup`, is the sheet without its shadow, for what slides up over the dimmed
  page (the inbox, the keypad, the share sheet, the trash question); the inbox list has no rounded clip (its top and
  bottom stay inside the sheet's padding, so the list's own straight edge cuts a card before the round corners).
  Inbox after: 23 % late while opening, 52 % while scrolling, 74-75 fps (was 64-68).
- **Then (the owner chose "try lighter shadows"):** every surface's shadow is drawn from a small cached picture of
  it, as its four corners and four edges only, never the middle the opaque surface covers (a BoxShadow filled the
  whole area again on every frame). Same look. Measured old/new/old/new back to back (the phone was warm,
  thermal status 2, the same for all four): inbox scrolling 72-73 fps and 54-56 % late -> 80 fps and 15 % late;
  Files 65-68 -> 70-71 fps; Home, Chat and PC the same (68-86 fps). A first try tinted the picture with a colour
  filter, which cost a pass of its own; the picture is now made in the shadow's colour.
- **Left:** Home, Chat, PC and Files at 68-86 fps under the test tool, which itself reaches only ~82 fps with every
  effect off, so these pages are at what it can show; softer or smaller shadows would not show in it.
- **Test:** `inbox_test.dart` "the inbox sheet has no shadow and no rounded clip"; `screens_test.dart` "a card's
  shadow is drawn by the edge-only painter". On the phone: the throwaway tour (deleted) measured before and after;
  the release app was installed again with `adb install -r` (pairing kept).

### F251 — Files cut the folder names ("Docume…", "Downloa…"), a dimmed back chevron at a folder's top, keypad rows uneven · fixed 2026-11-30
- **Seen:** renders of every page at the owner's phone size (1080 × 2400): four folders in the switch were cut with
  "…"; at the top of a folder a greyed "‹" showed with nothing to go back to, and the folder's name sat at the right;
  in the More keypad a two-line name ("What's running") lifted its icon above its neighbours'.
- **What changed:** a switch label shrinks a little to fit its slot instead of being cut; no chevron at a folder's
  top (its space kept, so nothing jumps) and a short path starts at the left; a keypad tile puts its icon and the
  first line of its name at the same height in every tile.
- **Also (seen on the phone):** the icon of an inbox item of no special kind ("A new phone is pairing") and of an
  unknown file was drawn in the faintest text colour, nearly invisible on its dark tile; now the second one.
- **Test:** `files_test.dart` "at a folder's top there is no Up chevron, and the folder names are whole";
  `icons_test.dart` (the muted tint).

### F250 — The inbox cards' shadows were cut off in a straight line at both sides · fixed 2026-11-30
- **Seen:** the owner's phone, Inbox: each card's shadow stopped dead at the card's left and right edges.
- **Found:** the list sat inside the sheet's 16 px padding, so the list's own edges were the cards' edges and it cut
  everything outside them, shadows too. The More keypad had the same layout.
- **What changed:** the margin is inside the list (and the keypad's scrolling part), and the inbox list is cut to the
  sheet's rounded shape instead, so the shadows show and the last card hides behind the sheet's round bottom.
- **Test:** `inbox_test.dart` "the list reaches the sheet's sides, so the cards' shadows are not cut off".

### F249 — Home's remote sat in the middle of the card, not at its bottom · fixed 2026-11-30
- **Seen:** the owner: "the buttons are on the mid of the card … it should always stuck there on the bottom".
- **Found:** the page was one list, so the remote came right after the last reply; and each key's column took all
  the height it was given, so even a bottom-aligned remote would have kept its keys at the top of that space.
- **What changed:** the page is a scroll view whose last part fills what is left of the card, with the remote at its
  bottom; a key is only as tall as its button and name. A long reply still scrolls, the remote under it.
- **Test:** `screens_test.dart` "the remote sits at the bottom of the card under a short reply, and scrolls under a
  long one".

## FROM THE OWNER AND THE LOG OF 2026-11-30 01:00-13:05 (study mode at night, WhatsApp at noon)

### F248 — A daemon test failed every time: the shutdown command was sent before start-up had finished · fixed 2026-11-30
- **Seen:** `uv run pytest` 2026-11-30: `test_a_command_during_shutdown_gets_a_plain_refusal` "DID NOT RAISE
  RuntimeError", three runs out of three.
- **Found:** the test waited for the socket, set stop and gave `run()` two event-loop ticks. Since F236 (11-28)
  start-up still awaits the sound library's import in a thread after the socket is up, so two ticks no longer reach
  the shutdown path and the command ran normally. Jarvis itself was right; the test's timing was not.
- **What changed:** the test waits (up to 5 s) for the commands to be swapped for the refusal before sending one.
- **Test:** the same test, passing again (three runs).

### F247 — The same WhatsApp messages were read, sorted and said twice · fixed 2026-11-30
- **Seen:** jarvis.log 12:57:42 and 13:03:16 "whatsapp group 11: 3 messages read"; both summaries end at the same
  message (12:16), and "digest said" twice. The owner: it keeps telling me I have 2 or 3 messages.
- **Found:** a group read in the hidden WhatsApp window stays unread, so the real-time watcher saw "3 unread" and
  checked it again, and the extension returns never fewer than the unread count, even when all of them are older
  than the newest summary.
- **What changed:** a check skips a group whose newest message is the last one of its newest summary (logged
  "nothing after the last summary"); with no group left it says "Nothing new", which a check by itself keeps quiet.
- **Test:** `test_whatsapp_notes.py` "a chat still unread after its summary is not said again".

### F246 — The log never said why a WhatsApp check sent no reply · fixed 2026-11-30
- **Seen:** 13:03 "group 11: 3 messages read, 3 items" (an auto-mode group), then nothing: no send, no "kept".
- **Found:** auto mode only answers `can_answer` items; the items here were `needs_you` (a request to write the
  event's PR text) and `fyi`, and only drafts that a limit stopped were logged.
- **What changed:** the sort line gives the kinds, counts only: "3 items (2 fyi, 1 needs_you)".
- **Test:** `test_whatsapp_flows.py` "check reads only groups with news and never sends" (the log line).

### F245 — A message that needs you was only reported, never answered: "What should I send?" · fixed 2026-11-30
- **Seen:** 12:57 group 11 asked everyone to write the PR text for an event; Jarvis summarised it and said it
  needs you. The owner: it tells me about messages but doesn't reply to them.
- **Found:** by design auto mode never sends a `needs_you` reply by itself (D114). The reply loop asked "What should
  I send?" and only took dictated words; "write it" worked only in phrasings nobody would guess.
- **What changed:** without a suggested reply the loop asks "Shall I write a reply? Say yes, tell me what to send,
  or skip."; a yes or "write it" has Jarvis write it from the chat (the same writer as "you decide"), read back by
  the gate before anything is sent.
- **Test:** `test_whatsapp_reply.py` "a message that needs you is written on yes", "yes or write it asks for a
  reply to be written".

### F244 — WhatsApp opened at start with "Watch my groups" off, and didn't open when it was switched on · fixed 2026-11-30
- **Seen:** the owner: with the auto check off, WhatsApp still opens in a workspace by itself. jarvis.log 12:56:55
  "WhatsApp at start: WhatsApp is open on workspace 5".
- **Found:** D204's open at start looked only at `whatsapp.open_at_start` and whether groups were set up, not at the
  watch switch. The other way round, switching the watch on opened nothing, and a check by itself never opens
  WhatsApp (F38), so with no window it would never check.
- **What changed (D208):** open at start only while "Watch my groups" is on; switching it on opens WhatsApp out of
  sight the same way (in the background, logged "WhatsApp for watching: …").
- **Test:** `test_whatsapp_flows.py` "whatsapp opens at start on the first empty far workspace" (now "watch my
  groups is off" first), "switching watch my groups on opens whatsapp out of sight".

### F243 — Study mode's warning didn't say how to correct it · fixed 2026-11-30
- **Seen:** 01:23 "Sir, that's YouTube, not study. Back to it, please." during a lecture.
- **Found:** the warning names only the site, so it wasn't clear what Jarvis saw or what to say.
- **What changed:** the first warning names the video and adds "If OS Concepts Week 7 is a lecture, say: this is a
  lecture." (the log line keeps no page title).
- **Test:** `test_study_mode.py` "the first warning names the video and how to correct it".

### F242 — A lecture on YouTube counted as a distraction, and "this is for study" would allow all of YouTube for one session only · fixed 2026-11-30
- **Seen:** 01:23 and 01:28 warnings about YouTube while "OS Concepts … Week 7" played. Study is found by
  `worktime.study_words` in the title or channel; none was in this one (last week's had "Live Session").
- **Found:** `studymode.allow` added the label "YouTube" to the session's allowed list: every YouTube video counted
  until the session ended, and the next session warned about the same course again.
- **What changed (D208):** for a video playing in the browser it adds the course (the title without "Week 7",
  "Lec 3", "#5" …; else the channel) to `worktime.study_words` for good, and the window is looked at again;
  "undo that" takes it back. Anything else is allowed for the session, as before.
- **Test:** `test_study_mode.py` "the course is the title without its number", "a playing lecture's course is
  remembered for good".

### F241 — "This is lecture which I am playing right now" went to Claude, which offered to pause the lecture · fixed 2026-11-30
- **Seen:** turns.jsonl 01:23:24, in study mode: Claude answered "Do you want me to pause it, or is there something
  you need from it?" and the second warning came at 01:28.
- **Found:** the rule took only "this is for study" / "it's study"; Claude's tool list didn't say when to use
  `studymode.allow`.
- **What changed:** the rule also takes "this is (a / my) lecture / class / lesson / tutorial / course (video)",
  "… which I am playing / watching" and "I am studying this"; Claude is told to use studymode.allow for these and
  never to offer a pause.
- **Test:** `test_study_mode.py` "the voice rules" (four new phrasings).

## FROM THE OLD LOGS (2026-11-15 to 11-29) AND THE OWNER, read 2026-11-29

### F240 — "Turn on study mode for next 2 hours" failed: Claude's routine call broke, and the log didn't say why · fixed 2026-11-30
- **Seen:** turns.jsonl 2026-11-29 23:50: "Turn on study mode for next 2 hours." -> "Study mode did not start, sir.
  The routine call failed, and the study mode step was not run after it." The owner said it again at 23:51
  ("for 2 hours", the fast rule) and it worked. jarvis.log has no line about the failure.
- **Found:** (1) the focus and study-mode rules took "for 2 hours" but not "for next 2 hours" / "for the next hour",
  so the request went to Claude. (2) Claude called `routine` with an op it doesn't have (most likely run_action's
  kind, "studymode.start"): `_routine` ended in a bare dict lookup, a KeyError, so the turn failed and the
  run_action step after it was skipped. (3) `brain_turn._run_step` told such an error only to the brain, never the
  log, so the cause can't be read afterwards.
- **What changed:** the rules drop "the next" / "next" / "coming" before the length, and "the next hour" is one
  hour. `routine` with an op that is an action's kind runs that action, through the gate as run_action does; any
  other unknown op is a clear error naming run_action. A tool call that can't run is logged as a warning with the
  tool, the op and the argument names (never the values).
- **Test:** `test_study_mode.py` "for the next hours is understood", "Claude sending an action as the routine op
  still runs it", "a tool call that cannot run is logged".

### F239 — A new message's popup kept a read's chat open: "a WhatsApp window is open (its buttons: Rekha : …)" · fixed 2026-11-30
- **Seen:** jarvis.log 2026-11-29 22:34:42, 22:53:39, 22:59:39 "WhatsApp read: the chat stayed open: a WhatsApp
  window is open (its buttons: Rekha : Girls_Community_Core_T); close it first". Each came seconds before a new
  message was read in that group, while Jarvis was reading another one.
- **Found:** F237's close step (`closeChat`) refuses to press Escape while any visible popup with a button is on
  the page, since Escape would close that window instead. The small popup a new message brings up counts as such a
  window, so the chat Jarvis had opened stayed open: the very thing F237 was for.
- **What changed:** `coversChat()`: a popup stops the close only when it is drawn over the open chat (what is on
  top of the chat title's middle is not the chat), as WhatsApp's real windows are; a popup in a corner is left
  alone and the chat closes. Unsure = it covers (the old, safe way). The closing code moved to the new
  `extension/jarvis-whatsapp/closing.js` (`content.js` had reached 611 lines). Extension 0.1.45, reloaded live
  (`--health`: version 0.1.45). The fake page's windows are now drawn over the whole page, as WhatsApp's are.
- **Test:** `test_whatsapp_page.py` "a new message popup does not keep the chat open" (fails on the old code); the
  "Got it" window still stops the close.

### F238 — A care test fails on Sunday evenings: the weekly review speaks in it · fixed 2026-11-29
- **Seen:** `uv run pytest` 2026-11-29 23:56 (a Sunday): `test_a_lock_jarvis_made_or_an_idle_away_says_nothing_at_the_next_look`
  heard "This week, sir: under an hour of work and under an hour of study." and expected silence.
- **Found:** the test runs `care.check` on the real clock (`time.time()`), so from 18:00 on a Sunday part 15's
  weekly review is due and speaks. A test-only fault: Jarvis itself is right to say the review then.
- **What changed:** the test marks today's review as said before it starts, so only the lock notes are checked.
- **Test:** the same test, now passing at any day and hour.

### F235 — Two Claude Code sessions in one folder can't be told apart: "Which one? X or X" · fixed 2026-11-29
- **Seen:** 2026-11-28 14:53:44 `agent.read failed: Which one? Claude Code in alex or Claude Code in alex.`;
  14:58:21 "Running: Claude Code in alex, Claude Code in alex, Codex in alex".
- **Found:** `coding_agents.find` asks "which one?" with `Agent.label`, which adds Claude Code's title or the job's
  name only when there is one. Two untitled sessions in the same folder (the two `claude --resume` panes of F230)
  get the same label, so no answer can pick one.
- **What changed:** `coding_agents.find` lists the agents oldest first; when labels repeat it numbers them ("Which
  one? 1: Claude Code in alex or 2: Claude Code in alex. Say the number."), and a hint that is a number or
  an ordinal ("2", "the second one", "number 2", "last") picks that one. Claude's `coding_agent` hint says so.
- **Test:** `test_agents.py` "two sessions in one folder are numbered and picked by number".

### F236 — Starting Jarvis blocks the event loop for 2 s while it imports sounddevice · fixed 2026-11-29
- **Seen:** 2026-11-28 15:59:46 and 17:37:42 "event loop stalled ... in `audio/output.py` line 38, `import
  sounddevice`", then "blocked for 2013 ms" / "2267 ms". Not on the 11-29 restarts (a warm disk cache).
- **Found:** `Output.start` imports sounddevice on the loop, at start-up only. Nothing is lost, but the phone
  listener and the web UI wait meanwhile.
- **What changed:** `main.Daemon.run` imports sounddevice in a thread before the conversation (and its speaker)
  starts; the socket and the web UI answer meanwhile ("starting").
- **Test:** `test_daemon.py` "the sound library is loaded off the event loop"; "commands and events" now waits for
  the start to finish.

### F237 — Reading a WhatsApp group leaves its chat open, so later messages in it are seen at once · fixed 2026-11-29
- **Seen:** the owner, 2026-11-29: "it opens the chat, but it didn't close the chat". Confirmed in
  `extension/jarvis-whatsapp/content.js`: `read()` (and send, delete_own, edit_own, last_own, poll) call
  `openChat()` and never close it; only the owner's "close this chat" does.
- **Why it matters:** with that group still open, a new message in it can be marked read (blue ticks) the moment
  WhatsApp is in view, without the owner opening it. An open chat may show no unread badge, and the real-time
  check (`fresh`) reads only badges, so auto mode can miss the group just read. The owner's own open chat is
  also swapped for the group.
- **What changed (D204):** `content.js handle()` notes the open chat before a command that opens one (read, send,
  poll, delete_own, edit_own, probe_send, last_own, clear_box) and closes the chat afterwards, done or failed,
  unless the owner already had that chat open. Another chat the owner had open is not opened again. "Open X"
  stays open. The cursor is first taken out of the search box, where Escape only clears the search. A chat that
  won't close is reported (`chat_left_open`, logged), never turned into a failure. Extension 0.1.44: reload it
  (`python usertests/whatsapp.py --test-reload`).
- **Test:** `test_whatsapp_page.py` "a read closes the chat it opened but not the owner's"; the send, delete and
  edit tests check one Escape after each command and the chat closed; a failed delete closes it too.

## FROM THE LIVE LOG 2026-11-29 afternoon, v1.37 study mode (owner: "text says 3 hours 8 minutes, spoken 40 minutes")

### F232 — Study mode's end line gives the session's study with nothing saying so · fixed 2026-11-29
- **Seen:** 16:00:58 "Study mode's over, sir: 40 minutes of study, not one warning", heard at 16:30, while the
  panel showed 3 hours 8 minutes for the day.
- **Found:** both numbers are right. The day had 2 h 9.5 min (`studied_from` 7770 s) when study mode started at
  14:51; 40 minutes came during the 69-minute session; 19 more came after it. The line doesn't say "this session",
  the day's total or the session's length. It was also held 30 minutes (in a call), so it came when the panel was
  already 19 minutes further.
- **What changed:** `study_mode.summary` says both: "40 minutes of study out of 1 hour 9 minutes, 2 hours 49
  minutes today by 16:00, not one warning." The day's total carries the time it was counted, for a held line.
- **Test:** `test_study_mode.py` "the end line says the session and the day apart".

### F233 — The Clean Mic filter counts as a call, so Jarvis's own listening looks like one · fixed 2026-11-29
- **Seen:** checked 2026-11-29 16:40: with anything recording from the default mic (`clean_mic`), PipeWire shows
  `clean_mic_capture` running, with no process id.
- **Found:** `media.mic_in_use` skips only streams whose `application.process.id` is Jarvis's. The filter's own
  capture stream (passive, no process id) runs whenever anything records, Jarvis's push-to-talk included, so
  for that time Jarvis thinks it's in a call. In study mode a call means nothing is counted.
- **Also:** from 14:19 to 16:16 everything was held "in a call", and the 29 non-study minutes of the session got
  no warning. That is right if a call was on (Meet); the log didn't say which app had the mic.
- **What changed:** `media.mic_in_use` skips passive streams and streams with no process id. The new
  `media.mic_user` names the app, and the log says "mic in use by …" / "mic free again" once per change.
- **Test:** `test_screen.py` "a mic filter is not a call".

### F234 — "Study mode till 4 pm" from Claude failed first: `until` must be epoch seconds · fixed 2026-11-29
- **Seen:** 14:51:42 "command tool from claude failed: could not convert string to float: '16:00'"; Claude then
  ran start, stop, start, and the session ended at 16:00:45, not 16:00.
- **Found:** `study_mode._check_start` does `float(args["until"])`; Claude sent "16:00". The fast rule didn't
  catch "turn on study mode for till 4 pm only" either.
- **What changed:** `focus.end_time` reads `until` as epoch seconds or a clock time ("16:00", "4 pm", "4:30pm");
  focus and study mode both use it, and `run_action`'s description tells Claude so. The focus and study-mode
  rules take "for till 4 pm" and a trailing "only". The full sentence ("no no I need you to …") still goes to
  Claude, which now succeeds the first time.
- **Test:** `test_study_mode.py` "a clock time is taken for until", "study mode till a time from Claude starts",
  "for till and only are understood".

## FROM THE FINAL CROSS-CHECK 2026-11-29, v1.36 (logged in updates/v1/v1.36.md)

### F231 — A night still at the PC at 05:00 would have been kept as "the morning" · fixed 2026-11-29
- **Seen:** reading part 17 against your days (at the PC past midnight most nights): the morning began at the first
  look from 05:00, whatever came before.
- **What changed:** `suggest.morning_of` needs a fresh start: first at the PC today from 05:00, or back after a
  night's rest (2 h+) that ended from 05:00.
- **Test:** `test_suggest.py` "before five or after an all-nighter is not a morning".

### F230 — "Claude Code in alex has been waiting for whether you trust its folder", said twice · fixed 2026-11-29
- **Seen:** live log 2026-11-29 00:44, right after the restart: the same held line twice in one second.
- **Found:** the sentence was built as "waiting for {what}", which doesn't work for the trust question; and two
  sessions in one folder (two `claude --resume` panes of a herdr server started at login) read the same.
- **What changed:** `watch_jobs.agents_check`: "has been waiting three minutes for you to trust its folder"; a line
  already said at that look is not said again.
- **Test:** `test_proactive_watch.py` "two sessions waiting to be trusted say one plain line".

## FROM THE TESTS 2026-11-29, v1.36 part 20 (logged in updates/v1/v1.36.md)

### F229 — Two proactive tests depended on the real clock and failed after midnight and on a Sunday · fixed 2026-11-29
- **Seen:** full run at 00:14 on Sunday 2026-11-29: `test_the_welcome_back_says_what_was_held_while_you_were_away`
  and `test_not_before_the_greeting_nor_in_the_evening` failed; both had passed in the afternoon.
- **Found:** the first held its items at the REAL time but looked at "today 11:00": after midnight that is more than
  `proactive.hold_max_hours` later, so the items were dropped as stale. The second looked at 19:00 with every kind
  on: on a Sunday evening the weekly review (part 15) spoke.
- **What changed:** the first puts its held items on the test's own clock; the second switches on only the kinds it
  is about (greeting, sleep).
- **Test:** both tests, run at any hour on any day.

## FROM THE TESTS 2026-11-28, v1.36 part 17 (logged in updates/v1/v1.36.md)

### F228 — A test that left a screen share on made later tests' spoken lines be held · fixed 2026-11-28
- **Seen:** full run during v1.36 part 17: three new `test_suggest.py` tests failed after `test_share.py`, and
  passed alone.
- **Found:** a share test ends with `share.STATE["sharing"]` or `["starting"]` still set; the delivery router then
  says "sharing your screen" and holds everything for the rest of the run.
- **What changed:** `tests/conftest.py` resets `share.STATE` before every test, next to the held queue.
- **Test:** `uv run pytest` (the whole run, `test_share.py` before `test_suggest.py`).

### F227 — The battery alert test read this PC's real CPU temperature and disk · fixed 2026-11-28
- **Seen:** full run during v1.36 part 17: `test_the_percent_alert_stays_only_where_no_rate_is_known` failed with
  "The CPU is running at 93 degrees, sir." (the PC was hot from the run). Probably the unnamed one-off failure
  during part 6.
- **What changed:** the test fakes `routines.cpu_hot` and `shutil.disk_usage`.
- **Test:** the same test, now the same on any machine.

## FROM THE OWNER 2026-11-28, coding agents (logged in updates/v1/v1.34.md)

### F226 — Antigravity's answers were never found ("hasn't said anything yet") · fixed 2026-11-28
- **Seen:** live test of D197, 2026-11-28 16:00: the job answered "ready", but Jarvis said "Antigravity in alex
  hasn't said anything yet".
- **Found:** two things: each open file's path was built twice (`/proc/<pid>/fd//proc/<pid>/fd/3`), and an idle
  `agy` closes its conversation database, keeping only `presence/<id>.lock` open.
- **What changed:** `antigravity_sessions.conversation_of()` reads each open file once and also takes the
  conversation its presence lock names.
- **Test:** `test_agents.py` "antigravity conversation is found from the files its process has open" (a real open
  file of the test's own process).

### F224 — A quick agent answer was spoken in the middle of Jarvis's own sentence · fixed 2026-11-28
- **Seen:** live test 2026-11-28 15:15: "Started Claude Code in fresh-folder … with" / "Claude Code in fresh-folder
  finished: ready" / "your task. I'll tell you when it's done." Speech has no queue, and the answer came in 4 s.
- **What changed:** `services/coding.py` `_quiet()`: the follower waits (up to 30 s) for Jarvis's turn to end
  before it speaks the answer.
- **Test:** `test_agent_jobs.py` "an answer waits until jarvis has finished speaking".

### F225 — "Open Claude Code and ask it to …" started it empty and typed the task afterwards; once it was lost · fixed 2026-11-28
- **Seen:** live test 2026-11-28 15:17: the sentence was split into "open claude code" + "ask it to …"; the typed
  prompt never reached the session (no transcript was written). Not reproduced afterwards.
- **What changed:** `fastpath/agent_rules.py` `_AND_TASK`: "open/start <agent> (in X) and ask/tell it to Y" is one
  `agent.start` with Y as its task, on the agent's command line (D196). "… and ask it to check this issue" still
  goes to the coding desk (F213).
- **Test:** `test_agent_jobs.py` part 2 rules ("open claude code in jarvis and tell it to add a readme").

### F222 — "Show me Claude Code in Jarvis" lost the word "jarvis" and went to the coding desk · fixed 2026-11-28
- **Seen:** live test of D195, 2026-11-28 14:55: the turn went to the coding desk (about 1 s) instead of the rule.
- **Found:** the words are normalised before the rules, and a last "jarvis" is dropped as the wake word ("…,
  Jarvis"), so "show me claude code in" matched nothing. The start rule already tried the words as said; show, stop,
  close, read and list did not.
- **What changed:** `fastpath/agent_rules.py` tries those rules on the words as said too.
- **Test:** `test_agents.py` "a project called jarvis at the end is kept".

### F223 — A passing `codex` run with no terminal was listed as "Codex in alex" · fixed 2026-11-28
- **Seen:** live test of D195, 2026-11-28 14:58: "Running: …, Codex in alex", gone a moment later; no Codex was
  open (another program ran `codex` briefly, with no terminal).
- **What changed:** `coding_agents.has_tty()`: a Codex, or a Claude Code found only from its process (the trust
  question), must have a terminal to be an agent.
- **Test:** `test_agents.py` "only interactive codex is an agent" (a run with no terminal is left out).

### F221 — Coding agents in herdr were slow and lost prompts; the owner wants each one in its own terminal · fixed 2026-11-28
- **Seen:** owner 2026-11-28: "herdr agent is not working that much efficiently … it should open in a terminal, just
  like I normally open Claude Code CLI." Log: each start took ~7 s after the countdown (2026-11-28 02:15, 10:09).
- **Found:** a start waited for herdr's pane shell, the agent start, "ready for input" and a 1 s settle, then typed
  the task and confirmed it arrived (resending once): many waits, and a prompt typed too early was lost (live test
  2026-11-26). A question was read from herdr's copy of the screen.
- **What changed (D195):** herdr is gone (`hands/herdr.py` deleted). `hands/coding_agents.py` opens a new terminal
  window running `claude --session-id <id> --name <job> "<task>"` (or `codex "<task>"`) in the project, so the task
  goes in with the command and nothing is typed or waited for. Agents are found from their own files and processes;
  follow-ups, Escape and answers are typed into the agent's own window, only when it is in front and never inside a
  multiplexer. A question's choices come from Claude Code's files (checked live: a session asking "trust this
  folder?" has no status file yet, so it is found from its process and `~/.claude.json`'s trust flag).
- **Test:** `test_agent_jobs.py` "starting a job opens a terminal with the task on its command line", "a trust
  question at start is said with its choices and the task waits"; `test_agents.py` "a new session asking for trust
  has no status file but is listed", "keys never go into a terminal multiplexer"; `test_agent_questions.py` "an
  answer is pressed in the agent's own window".

## FOUND IN THE LOG 2026-11-28 (second read of 2026-11-26 10:00 to 2026-11-28 10:37; logged in updates/v1/v1.34.md)

### F220 — Phone: during a call (Meet, WhatsApp, a phone call) the Jarvis app hears nothing · fixed 2026-11-28 (as far as Android allows)
- **Seen:** owner 2026-11-28: with the phone's mic in use by a call, speaking to the Jarvis app gets no words. The log
  fits: phone turns 2026-11-26 20:43 and 2026-11-27 18:18-18:21 were "heard '' via nothing" with no cloud error,
  and Groq was not even asked (the audio was below the speech level), so it was silence, not quiet speech.
- **Likely cause:** Android (10 and later) lets the app in a call keep the mic; any other app that records meanwhile
  gets silence (all zeros) with no error. `mobile/lib/voice.dart` streams that silence, and the PC answers "Sorry,
  I didn't catch that."
- **Can't be fixed by recording harder:** it is Android's rule; a normal app can't take the mic from a call. Faking
  a call mode to grab it would cut into the real call, so it is not done.
- **What changed:** `MainActivity.kt` `micBusy` (on "jarvis/audio") is true while the phone is in a call mode (phone
  call, or a VoIP app in communication mode) or Android is silencing the app's own recording
  (`isClientSilenced`). `home.dart` asks before Talk opens the mic and again 0.5 s after; when busy, the talk is
  cancelled, the bubble says "A call is using your mic, so I can't hear you. Type here instead." and the text box
  gets the cursor (`Dock.textFocus`). If Android can't answer, talking goes on as before.
- **Test:** `screens_test.dart` "a call holding the mic is asked of Android, and the text box can take the cursor".
  Not tried on the phone yet (needs the app built and installed, and a call going).

### F215 — With no internet, seven turns got "Sorry, I didn't catch that" · fixed 2026-11-28
- **Seen:** log 2026-11-28 03:45-03:47: DNS was down (`gaierror: Temporary failure in name resolution` for
  AssemblyAI and Groq); each of seven turns was answered "Sorry, I didn't catch that", so the owner kept repeating.
- **Found:** speech is cloud only (D176). An empty turn never said why it was empty (AGENTS.md §5: say "unavailable").
- **What changed:** `stt/listen.py` `no_network()` tells a network failure (DNS, unreachable) from a timeout or a
  service's refusal; `Heard.offline` is set when nothing was heard and no engine could be reached. The turn then
  says "Speech is unavailable: no internet."
- **Test:** `test_stt.py` "no internet is said as unavailable, not unheard"; `test_handsfree_safety.py` "a turn with
  no internet says speech is unavailable".

### F216 — "Open chrome on study profile" failed: Open Browser Use isn't installed there · fixed 2026-11-28
- **Seen:** log 2026-11-27 18:21 and 18:22 (from the phone), twice: "That didn't work: I can't control Chrome (Study)".
- **Found:** `browser.profile_for` refused every profile without Open Browser Use, even for a plain window (F155),
  which is only a Chrome launch and needs no control of the profile.
- **What changed:** `profile_for(words, control)`; `browser.open` with no address or search passes `control=False`,
  so the window opens in any profile. A page in such a profile is still refused, as before. The speech engine now
  expects every profile's name (it listed only those with Open Browser Use).
- **Test:** `test_browser.py` "a plain window opens in a profile without Open Browser Use"; the spoken-terms test.

### F217 — `ctl set key=worktime.study_words value=[…]` was refused as an unknown setting · fixed 2026-11-28
- **Seen:** log 2026-11-26 23:49 (and 2026-11-21 16:31 with `key=brain.sonnet`): `unknown setting 'key=…'`.
- **Found:** `ctl set` takes `<key> <value>`; `ctl do` takes `name=value`, and the two styles were mixed up.
- **What changed:** `cli.ctl_args("set")` drops a leading `key=` / `value=`, so both styles work.
- **Test:** `test_core.py` "ctl set takes both styles".

### F218 — "What's my today's work time?" went to Claude · fixed 2026-11-28
- **Seen:** log 2026-11-27 13:51: `-> agent` (answered right, but through Claude) while "what's my current work
  time" was the rule (F196).
- **What changed:** `day_rules` takes "today's" before "work time" and "study time".
- **Test:** `test_day.py` "the day rules" (2 new cases).

### F219 — "Turn on my mic" / "turn on my microphone" went to Claude · fixed 2026-11-28
- **Seen:** log 2026-11-26 22:47 (twice) and 2026-11-27 00:03: `-> agent`; only "mute / unmute my mic" was a rule.
- **What changed:** "turn / switch on|off (my) mic|microphone" and "turn my mic on|off" are `mic.mute` rules (on =
  not muted). The Meet call's own mute is unchanged (Claude still handles "unmute me in the call").
- **Test:** `test_hands.py` "rules" (3 new cases).

## FROM THE OWNER AND THE LOG 2026-11-28: shutdown, workspaces and agents' questions (logged in updates/v1/v1.34.md)

### F209 — "Close all the apps and shut down" killed Chrome while it was quitting, so its tabs came back · fixed 2026-11-28
- **Seen:** owner: "it didn't close the tabs, it directly switched off the computer". Log 2026-11-26 02:40 and
  17:57: `windows.close_all` (then shutdown) was done 120 ms after the yes; the journal shows systemd still stopping
  Chrome's scope during the poweroff.
- **Found:** `_close_and_wait` waits for the windows to go, not for their apps to quit. Chrome hides its window at
  once and saves its session after; the shutdown killed it, and Chrome restored every tab at the next start.
- **What changed:** `hyprland.Window` has the app's `pid`; `apps.wait_exited()` waits up to 15 s for the closed
  apps' processes to end before `system.power`. An app still quitting stops the shutdown, said plainly.
- **Test:** `test_hands_windows.py` "a shutdown waits until the closed apps have really quit", "an app still
  quitting stops the shutdown" (real processes).

### F210 — "Open an agent in an empty workspace" had no workspace at all · fixed 2026-11-28
- **Seen:** log 2026-11-28 02:14: "open any agent in any of the empty workspace …" -> `agent.start` with only `task`.
- **Found:** `agent.start` took only a workspace number; the coding desk had no way to say "an empty one".
- **What changed:** `workspace = "empty"` (also found in the project words: "in an empty / free workspace") is the
  lowest-numbered workspace with no windows (`hyprland.empty_workspace`), looked up at the start; the tool text says so.
- **Test:** `test_agent_questions.py` "an empty workspace is the lowest one with no windows".

### F211 — "Switch to workspace 2 and open an agent" left it on the current workspace · fixed 2026-11-28
- **Seen:** log 2026-11-28 10:09: `agent.start` got `workspace: 2`, but Claude Code first asked "do you trust this
  folder?" (it never keeps that answer for the home folder); the window stayed where the owner was.
- **Found:** `_start` moved herdr's window last, and the start-up question returned before that line.
- **What changed:** the window is moved first (`herdr.move_to` opens herdr's window when needed), then the agent
  starts; the reply names the workspace.
- **Test:** `test_agent_questions.py` "the window moves before the agent starts so a trust question lands there".

### F212 — An agent's question was never told with its choices, and couldn't be answered except at the PC · fixed 2026-11-28
- **Seen:** owner: "it asked me to allow the folder", "it is not … asking me to select; it can ask me the options
  directly". Log 10:14: "Claude Code in alex is waiting for you: look at its window to see what it asks".
- **Found:** `agent.read` had no way to read a question's choices off the screen, and nothing could send a choice.
- **What changed (D194):** `herdr.question_of()` reads the question and choices from Claude Code's screens (the trust
  prompt, permissions, its options question; read live 2026-11-28); Jarvis says them numbered and the next words
  ("option 2", "yes, trust it") answer it: a rule for "option N", the coding desk for other words. New
  `agent.answer` (shown 3 s like a prompt) presses the arrows and Enter, as live-tested. Jarvis never picks by itself.
- **Test:** `test_agent_questions.py` (13 tests on the three real screens, the choice words, keys sent, the rule).

### F213 — "Ask the agent to check this issue" sent only "check this issue" · fixed 2026-11-28
- **Seen:** log 2026-11-28 10:14:07: the prompt rule sent the words "check this issue"; the issue was the owner's
  message just before, so the agent had to ask "which issue?".
- **What changed:** a prompt that only points back ("this issue", "these problems", "this one too") is not the
  instant rule; the coding desk sends the earlier message with it (its prompt and tool text say so).
- **Test:** `test_agent_questions.py` "a prompt that only points back goes to the coding desk" (3 cases).

### F214 — A reported problem with an agent running got "I can't change Jarvis from here", and "pass now" was lost · fixed 2026-11-28
- **Seen:** log 2026-11-28 10:13: the coding desk answered the owner's three issues "I can't change Jarvis's
  behaviour from here"; "pass now" then went to the everyday brain ("I'm not sure what pass now means").
- **What changed:** the coding desk asks whether to send such a report to the running agent (a question, so the
  answer comes back to it by F205) and never says it can't help.
- **Test:** `test_agent_questions.py` "the coding desk knows how to answer and what pointing back means".

## FOUND IN THE LOG 2026-11-27: coding agents and app names (turns of 2026-11-26/27; logged in updates/v1/v1.34.md)

### F203 — "Open Claude Code" with no project, or for a job that has none, cannot start · fixed 2026-11-27
- **Seen:** turns.jsonl 2026-11-27 01:23: "In WP2 open Claude Code and ask it to check the logs of my system why
  Antigravity IDE is crashing" -> "I couldn't find a project called WP2". A system job has no project folder.
- **Found:** `agent_jobs.project()` always needs a folder name ("Which project should it work in?" when there is
  none); "home" / "my home folder" is no project either; plain "open Claude Code" matches no rule. Folders are only
  looked for one level inside `agents.roots`, so a project on another drive (web-2-handbook) can only be a full path.
- **What changed:** no project words, or "home" / "my home folder", -> `agent_jobs.home()`: the new setting
  `agents.home` (default `~`). The start rule's folder is optional, so plain "open Claude Code" is instant; "open my
  agent" with neither kind nor folder is still left to Claude. The coding desk's tool text says to leave the project
  out for a job that has none. (Projects on other drives by name: not in this fix, still a full path.)
- **Test:** `test_agent_jobs.py` "a job with no project works in the home folder".

### F204 — "In WP2 / on workspace 2" was taken as the project's name · fixed 2026-11-27
- **Seen:** same turn: speech gave "WP2" for "workspace 2"; the coding desk passed `project = "WP2"`.
- **Found:** the start rule only steps aside for "workspace"; nothing turns "workspace N / WP N / WS N / workspace
  two" into the `workspace` argument, and the tool text does not say a workspace is never a project.
- **What changed:** `agent_jobs.placed()` moves "workspace N", "WP N", "WS N", "workspace two" out of the project
  words into `workspace`, in the start rule, the gate's check, the read-back and the start itself (so the coding
  desk's `project = "WP2"` works too); `_workspace()` takes number words. The tool text says these mean a workspace.
- **Test:** `test_agent_jobs.py` "a workspace said with the project is never its name" (4 cases).

### F205 — The answer to the coding desk's question went to the everyday brain · fixed 2026-11-27
- **Seen:** 01:23:53 "It's workspace 2" (the answer to the failed start) went to Jarvis's everyday Claude, which
  knew nothing of the start: "Noted on workspace 2; shall I peek at it?" The job never started.
- **Found:** `orchestrator.is_coding()` looks only at the words of each turn; a reply without an agent word leaves
  the coding desk.
- **What changed:** when the coding desk's answer asks something ("?"), the next brain turn within 90 s
  (`orchestrator.DESK_ANSWER_S`) goes to the coding desk too, once (`orchestrator._to_desk`).
- **Test:** `test_agent_jobs.py` "the answer to the coding desk's question goes back to it".

### F206 — "Close Antigravity", "Open Claude Desktop app" found no app · fixed 2026-11-27
- **Seen:** 2026-11-26 02:16 "Close Anti-Gravity" and "… Anti-Gravity IDE" failed; 2026-11-27 01:27 "Open Claude
  Desktop App" failed, then "Open Claude" worked.
- **Found:** `hands/apps.find()` takes only an exact launcher name, entry id or alias. The launcher names are
  "Antigravity IDE" and "Claude"; "anti-gravity" (hyphen), "antigravity" (no "IDE"), "claude desktop app" all miss.
- **What changed:** `apps.find()` tries, after the exact name: the name without spaces, hyphens, a leading "the" and
  a trailing "app"; then the first whole words of exactly one launcher name ("antigravity" -> "Antigravity IDE").
  Never part of a word or a misspelling (the Kayra "GitHub -> Git GUI" lesson); two equal matches are still none.
  Alias "claude desktop" -> `com.anthropic.Claude`.
- **Test:** `test_hands_windows.py` "an app is found without its hyphens, app word or last words".

### F207 — A job start when herdr's server is not running tells you to open herdr yourself · fixed 2026-11-27
- **Seen:** in the code, not yet in the log (herdr was running).
- **Found:** `_start` calls `herdr.tab_ids()` first, which says "herdr isn't running (open it with Super+Ctrl+Return,
  then type herdr)", though `herdr.show()` already knows how to open herdr in a terminal.
- **What changed:** `herdr.ensure_running()` (called first by `agent.start`) opens herdr in a terminal, as
  `show()` already did (now the shared `_open_window()`), and waits up to 8 s for its server. herdr not installed is
  still said as "unavailable".
- **Test:** `test_agent_jobs.py` "herdr is opened when its server is not running".
- **Later:** herdr was removed on 2026-11-28 (D195, F221); this test went with it.

### F208 — A crash check asked for the fingerprint, and its answer came in the next, unrelated turn · fixed 2026-11-27
- **Seen:** 01:22 "check why Antigravity IDE is crashing" -> "Touch the fingerprint sensor." (`coredumpctl list`);
  after the yes nothing was said; the crash summary came at 01:23:53 as the reply to "It's workspace 2".
- **Found:** (1) `coredumpctl` is not in `policy.SHELL_ALLOW`. (2) `brain_turn.run_later` runs the confirmed step
  but the brain is not asked to explain its result; the output waits in `orchestrator.note` for the next turn.
- **What changed:** (1) `policy.shell_risk`: `coredumpctl list` / `info` and `journalctl` are read-only, except with
  options that write (`-o`, `--vacuum…`, `--rotate`, `--flush` …); `coredumpctl debug` / `dump` still ask. (2) After
  your yes to a command Claude asked for, a long output is shown on the Chat page and Claude explains it at once
  (`controls.answer`), instead of "ask me if you want a summary" and the summary landing in the next turn.
- **Test:** `test_actions.py` shell analysis (9 new cases); `test_conversation_live.py` "a command run on your yes
  is explained at once".

## FROM THE OWNER 2026-11-27 (logged in updates/v1/v1.34.md)

### F202 — Three watcher tests failed after midnight · fixed 2026-11-27
- **Seen:** `uv run pytest` at 00:05: `test_the_morning_greeting_once_a_day`, `test_late_at_night_once` and
  `test_system_warnings_are_the_system_kind` each heard an extra "… without a pause, sir" break nudge.
- **Found:** a test-only problem. The tests look at "today 09:00" (`at(9)`), but the watcher's "at the PC since"
  was the real time of the run; before midnight that is later than 09:00 (no break), after midnight it is 9 hours
  earlier (a break is due). Jarvis itself was fine.
- **What changed:** the `chatty` fixture starts with no break due; the break test sets the start itself, as before.
- **Test:** the three tests pass at 00:10; the whole suite passes.

### F201 — A lecture watched together over Meet was not counted as study · fixed 2026-11-27
- **Seen:** the owner watched a YouTube lecture with a friend over Meet (a tab shared): study time did not grow.
- **Found (live):** the window in front was the Meet call ("Meet - Study / Revision", Personal profile), so it counted
  as "other"; the lecture played in another tab. Its title ("WEB 2 fetch API ( Frontend - Backend )") has no study
  word; its channel (the media's artist, "WEB II") neither. The watcher only looked at the window in front.
- **What changed:** `day.lecture_playing()` asks what is playing (`media.playing_track()`: title and channel of the
  playing player, any window or tab); when the window in front would count as "other" and the playing video's title
  or channel has one of `worktime.study_words`, the time is study (`services/proactive.tick`). Work stays work. The
  owner's study words got "WEB II" (the course channel) with `jarvis ctl set`; the help text in Settings says a
  channel name works too.
- **Test:** `test_day.py` "a lecture playing is found by its title or its channel", "the playing track is read from
  the player that plays"; `test_proactive.py` "a lecture playing behind a call counts as study but work stays
  work". **Live:** with Meet in front and the lecture playing, `lecture_playing()` was True; after the restart the
  lecture was paused, so that minute rightly counted as other.

## FOUND WHILE RESTARTING FOR D188-D190 2026-11-26

### F200 — Phone: what scrolls past the bottom of a page was cut inside the card's rounded corners · fixed 2026-11-26
- **Seen:** the owner's Chat tab (adb screenshot 21:28): the last bubble ran past the card's rounded bottom edge, cut
  by a straight line at the card's bottom instead of staying inside the card. The owner: on all four tabs.
- **Found:** F175 turned the rounded clip off at rest (1.2 ms a frame, F152), counting on the content keeping 16 px
  clear of the edges. That holds at the sides, but a scrolling list's area runs to the card's top and bottom edges,
  and those edges curve in at the corners.
- **What changed:** first try (21:31): the pages sat 8 px inside the card's top and bottom, so the straight cut stayed
  inside the corners. The owner did not want the gap: the card should be a window frame, content hiding exactly at
  its border, corners included. So `SheetClip` (home.dart, was `SlideClip`) cuts the pages to the card's rounded
  shape **always**, at rest too, and the 8 px inset is gone (the pages' padding is as before). This undoes F175's
  "no rounded clip at rest" saving (F152), by the owner's choice.
- **Cost, measured on the phone** (`usertests/phone_frames.py`, Home idle, 10 s): before, frame gap median 33.1 ms,
  90 % 33.5 ms, worst 41.5 ms, CPU 32 %; with the clip always on, median 33.1 ms, 90 % 41.1 / 41.4 ms, worst 41.8 /
  49.7 ms (two runs), CPU 30-32 %. About one reactor frame in ten now lands one screen refresh late; the median and
  the CPU are unchanged.
- **Test:** `screens_test.dart` "the pages are always cut to the sheet's rounded shape, at rest too" (anti-aliased
  clip of `rSheet`, the list filling the card to its edge). **Live:** adb screenshot 21:35, Home: the third row of
  buttons is cut exactly along the card's bottom edge and rounded corners; the other tabs share the same frame.

### F199 — "jarvis restart" timed out: Jarvis took 36 s to stop · fixed 2026-11-26
- **Seen:** `jarvis restart` at 21:12:44 said "Couldn't restart Jarvis: … timed out after 30 seconds"; systemd's
  journal: Stopping 21:12:44, Stopped 21:13:20 (36 s). The restart before, at 21:02:55, took 12 s to stop. Nothing
  is logged between the stop request and "jarvis stopped", and Jarvis did come back up.
- **Likely cause:** something in the shutdown path waits without a time limit (a brain process, the browser link,
  the gesture host or a background task); confirm which part waits before changing anything.
- **Found:** the phone listener. At a stop it closed each phone's connection one after another, and aiohttp waits up
  to 10 s per close for the phone to answer (an asleep or backgrounded phone never does), then up to 60 s for open
  requests. The first timed stop (below) named it: "stop: phone listener took 6.0 s".
- **What changed:** the phone connections close all at once and wait at most 2 s (`CLOSE_WAIT_S`), open requests
  1 s (`SHUTDOWN_WAIT_S`); the web UI's closes 2 s and requests 3 s. `main.stop_step` gives every slow shutdown step
  a 10 s limit and logs any step over 0.5 s with its time, and the stop's total ("jarvis stopped in 2.0 s").
  `jarvis restart` waits 120 s, longer than systemd's own stop limit.
- **Test:** `test_daemon.py` "a stuck shutdown step is cut at its limit and logged", "the servers wait only seconds".
  **Live:** restart with the phone app open: 36 s, then 6.0 s (one close at a time), then **2.0 s** (restart 2.7 s).

## FROM THE FIRST LIVE DAY OF THE WORK LIMIT 2026-11-26 (logged in updates/v1/v1.35.md)

### F198 — The screensaver was counted as time at the PC · fixed 2026-11-26
- **Seen:** `data/day/2026-11-26.json`: "screensaver" 330 s under other.
- **Found:** Omarchy's screensaver is a window (class `org.omarchy.screensaver`). It came to the front after the owner
  left, so the watcher took it as "something changed" and counted 5 more minutes (and the break timer kept running).
- **What changed:** `proactive._present` returns away for the screensaver, before the change check, so the away
  begins at the last real change.
- **Test:** `test_proactive.py` "the screensaver is away, not time at the PC".

### F197 — Claude said "I don't have a work-time tracker" and gave the uptime · fixed 2026-11-26
- **Seen:** `turns.jsonl` 16:52:04: "I need to know how long I was working today." → Claude, tools memory and
  computer_info, reply "I don't have a work-time tracker, sir. The laptop has been on for 3 hours 53 minutes …".
- **Found:** Claude's tools had no way to `day.status`; only `find_action` could have found it, and it didn't look.
- **What changed:** the `routine` tool has `op day` (what = study) → `day.status`, its text says Jarvis tracks work
  and
  study time itself ("never guess from uptime"), and the work-limit actions are named under run_action.
- **Test:** `test_day.py` "Claude can read the day itself".

### F196 — "Tell me what's my current work time?" was not a rule · fixed 2026-11-26
- **Seen:** log 16:51:50 and 16:52:04: both questions went to Claude (`-> agent`); the first got the clock time back
  ("It's 4:51 in the afternoon, sir. Do you want to know how long you've been working …").
- **Found:** the status rule wanted the question alone: no "tell me" / "i need to know" lead-in, no "current", no
  "how long i was working" (the word order after a lead-in), no "how many hours", no "how much work time is left".
- **What changed:** `day_rules` drops a "tell me / let me know / i need to know / do you know" lead-in, takes both
  word orders, "current / total", "so far", "how many hours / minutes" and the "left" questions; study the same.
- **Test:** `test_day.py` the owner's two sentences and three more in the rule table; "tell me a joke" stays no rule.

### F195 — A YouTube lecture in the Personal profile counted as "other", not study · fixed 2026-11-26
- **Seen:** `usertests/day.py` 15:23: "(803) OS Concepts - Live Session Week 5 - YouTube" in Personal read as other.
  The owner watches most lectures in Personal, so study time stayed near zero.
- **Found:** study was decided by the profile alone (`worktime.study_profiles`).
- **What changed:** `day.kind_of` also takes the window title: a title with one of `worktime.study_words` (or its
  plural) is study in any profile except Work. Editable in Settings → Day and the phone's Work limit group.
- **Test:** `test_day.py` "a lecture counts as study by its title but never in Work".

### F194 — The no-cheat rule missed taking Work off the work-profile list · fixed 2026-11-26
- **Seen:** reading `day.loosens` while adding F195: only `worktime.enabled` and `worktime.limit_minutes` were
  checked, so after the limit a phone or a spoken set could empty `worktime.profiles` or exclude a work site freely.
- **What changed:** `day.loosens` counts a work profile removed or a site added to `worktime.exclude` as loosening,
  so it asks (fingerprint on the phone) like switching the limit off.
- **Test:** `test_day.py` "the no-cheat rule once the limit is used up".

## FROM THE OWNER 2026-11-26, the first try of coding agents (logged in updates/v1/v1.34.md)

### F193 — "Open Claude Code in … folder" became a job with a task Claude made up · fixed 2026-11-26
- **Seen:** `agents.json` 02:09: the task "Open the Northwend E-mail template in the Documents folder" was sent to
  the new Claude Code, though the owner only asked to open Claude Code in that folder.
- **Found:** the tool text said "task = the first prompt in their words" but not that opening a project is no task.
- **What changed:** the `coding_agent` text: "task ONLY when they said what the agent should do; opening a project
  is not a task: leave it out".
- **Test:** `test_agents.py` locks the sentence.

### F192 — Claude searched files three times before starting a job (≈5 s more) · fixed 2026-11-26
- **Seen:** log 02:09:03-02:09:19: three `files.find` before `agent.start`; 15 s for the whole request.
- **Found:** the tool text didn't say Jarvis finds the project folder itself, so Claude looked for it first.
- **What changed:** the `coding_agent` text: "project = the name as they said it; Jarvis finds the folder itself:
  never search for it first".
- **Test:** `test_agents.py` locks the sentence.

### F191 — "Close my agents": a close of the owner's own session was counted down before being refused · fixed 2026-11-26
- **Seen:** log 02:12:22: a second `agent.close` was counted down (spoken, 7 s) and the owner said stop.
- **Found:** `agent.close` refuses a session Jarvis didn't start only when it runs, after the countdown.
- **What changed:** `agent.close` has a `check` (F190): only a job Jarvis started passes; the others are refused
  at once ("… is yours, so I left it open").
- **Test:** `test_agents.py` "closing your own session is refused before any countdown".

### F190 — A start that could never run was counted down (or asked) first · fixed 2026-11-26
- **Seen:** log 01:49:07 and 01:58:30: the 3 s countdown ran, then "I can't find a project called …".
- **Found:** the gate asks or counts down before running, and only running finds the project missing.
- **What changed:** `Spec.check` (can it run at all?); the gate runs it before a question, a countdown or a
  fingerprint and fails at once when it can't. `agent.start` checks its project and workspace, `agent.prompt` its
  agent (running, not waiting for your own answer).
- **Test:** `test_agents.py` "a start that cannot run fails before the countdown".

### F189 — "Open Claude Code in workspace 4 and in Claude Code open my Northwend email template folder …" · fixed 2026-11-26
- **Seen:** log 01:58:30: the instant rule took "workspace 4 and in claude code open northwend email template" as the
  project's name.
- **Found:** the start rule's project words were everything after "in"; two requests in one sentence (the window on
  workspace 4, the project) can't be one project name. `agent.start` also had no way to place the agent's window.
- **What changed:** the start rule leaves project words with "and", "then", "workspace", "open" … to Claude;
  `agent.start` takes `workspace` (herdr's window is moved there and shown, `herdr.move_to`); the read-back says it
  ("start Claude Code in ~/Documents/northwind_email_template on workspace 4"); Claude's tool has `workspace`.
- **Test:** `test_agents.py` "two requests in one sentence go to Claude with a workspace".

### F188 — "Open Claude Code in Northwend email folder which is in documents folder" found no project · fixed 2026-11-26
- **Seen:** log 01:49:10: "I can't find a project called northwend email folder which is in documents …", after
  the 3 s countdown. The folder is `~/Documents/northwind_email_template`.
- **Found:** the spoken words were compared whole: "folder which is in documents" stayed in the name, and
  "Northwend" is one letter off "northwind". The read-back also showed the words, not the folder.
- **What changed:** `agents.project` drops "folder", "which is in <place>" …; a named place ("in documents") picks
  the root; each spoken word may match a word of the folder's name closely (ratio ≥ 0.8). The read-back names the
  folder found ("start Claude Code in ~/Documents/northwind_email_template").
- **Test:** `test_agents.py` "a spoken project name with where it is and a small misspelling". **Live:** the
  sentence from the log now finds `~/Documents/northwind_email_template`.

### F187 — The warm Claude process was stopped as "unused for 10 minutes" 14 s after it started · fixed 2026-11-26
- **Seen:** log 01:48:52 started at key-down, 01:49:06 "claude stopped: unused for 10 minutes", while the owner
  was still talking (14.6 s of audio). 82 such stops in the log, many of them right after a start.
- **Found:** `Claude.warm()` starts the process but `last_used` stays 0 until a request, so the next once-a-minute
  check sees it as idle since boot. A request after a long sentence then waits for a cold start (~5 s).
- **What changed:** `Claude._start` sets `last_used` (brain/claude/agent.py).
- **Test:** `test_failover.py` "a warmed process is not idle at once".

### F186 — "What my agents are doing?" was not an instant rule · fixed 2026-11-26
- **Seen:** log 01:14 and 01:15: the words went to Claude (tier agent), which then called `coding_agent`.
- **Found:** the rule wanted "what are my agents doing"; speech often drops or moves "are".
- **What changed:** `agent_rules._LIST` accepts "what (are / 're) my agents (are) doing".
- **Test:** `test_agents.py` "rule for spoken word orders".

### F185 — "Your agents are doing nothing" while Claude Code was busy in a terminal · fixed 2026-11-26
- **Seen:** the owner, 01:15: Jarvis said no coding agents run, while a Claude Code session was working in
  `~/Documents/Jarvis`.
- **Found:** part 1 only asked herdr; that session runs in an ordinary terminal, so herdr had no agents.
- **What changed:** new `hands/claude_sessions.py` finds every interactive Claude Code session from its own files
  (`~/.claude/sessions/<pid>.json`: folder, status busy/idle; `~/.claude/projects/…/<session>.jsonl`: the last
  prompt and answer, read from its end only). Jarvis's own brain processes (entrypoint `sdk-cli`) are left out;
  sessions inside herdr are listed once.
- **Test:** `test_agents.py` (5 new, a fake `~/.claude`; conftest keeps every test away from the real one).
  **Live:** "Claude Code in Jarvis is working, on Delegating work to Jarvis and ClawDuckstop." (4.6 ms).

## FROM THE OWNER 2026-11-25 night, using the phone app (logged in updates/v1/v1.32.md)

### F184 — Files: the phone's Back closed Files instead of going up a folder · fixed 2026-11-25
- **Seen:** the owner: going back a folder needed the small Up arrow; the phone's Back should step back like a file
  manager does, and leave only from the top.
- **What changed:** `files.dart` wraps the screen in `PopScope`: inside a folder Back goes up one; at a folder's top
  it leaves Files.
- **Test:** `files_test.dart` "the phone's Back goes up a folder, and leaves Files only at the top".

### F183 — Files: the folder pills' names sat at the top of the pills · fixed 2026-11-25
- **Seen:** the owner: "the text on the buttons are not centered" on the Files page.
- **Found:** the pill (a `Surface` with a fixed height) held a bare `Text`, which was stretched to the pill's height
  and drew its words at the top. (The other fixed-height surfaces hold a Row or a Center: checked.)
- **What changed:** the name is in a `Center`.
- **Test:** `files_test.dart` "the folder pills' names are centred in them" (the line's own height, then its centre).

### F182 — Volume and mute from Jarvis went to the speaker filter, not the speaker the bar and keys use · fixed 2026-11-25
- **Seen:** the owner: the phone's volume buttons changed the loudness, but the top bar's speaker showed another
  number; a mute from the phone could not be undone with the keyboard's mute key, and the bar didn't show it.
- **Found:** the default sink here is a DSP filter in front of the speakers (`effect_input.laptop_speaker_studio`).
  Jarvis set the default sink's volume and mute (`wpctl … @DEFAULT_AUDIO_SINK@`), i.e. the filter's own level, while
  Omarchy's keys, bar and popup resolve through the filter to the real output (`omarchy-audio-output-sink`) and
  change that with `pactl`. So two volumes and two mutes existed. The filter was left at 40 % by earlier requests.
- **What changed:** `hands/media.py` asks `omarchy-audio-output-sink` for the real speaker and uses `pactl` on it
  (volume, mute, reading both); without Omarchy, the default speaker through `wpctl` as before. A step up never pulls a
  level above 100 % (the keys go to 150 %) down to 100. The microphone is unchanged.
- **Test:** `test_hands.py` "volume and mute change the real speaker the keys and bar use", "volume up never lowers a
  speaker above 100". **Live:** 21:0x, Jarvis volume -10 / +10 moved the real speaker 52 -> 42 -> 52 %; a Jarvis mute
  was undone by `omarchy-audio-output-volume-xl mute-toggle` (the keyboard's key).

## FROM THE LIVE TEST ON THE PHONE 2026-11-25, 20:07-20:45 (v1.32 part 3; logged in updates/v1/v1.32.md)

### F181 — The status card's music line said "something" (and showed paused music) · fixed 2026-11-25
- **Seen:** the on-phone live test, 20:42: "♪ something" on the Your PC card.
- **Found:** `cmd_pc_status` kept whatever followed the colon in `media.now_playing()`, which says "something" when
  the player gives no title, and also for "Paused in …".
- **What changed:** only "Playing in …" shows; with no title, the player's name ("Chrome").
- **Test:** `test_phone_part2.py` "the music line" (a title, no title, paused).

### F180 — TalkBack read every button's label twice · fixed 2026-11-25
- **Seen:** the screen's accessibility tree on the phone (uiautomator, 20:21): "Volume up, Volume up", "Phone, Phone",
  "Home, Home", "Hold to talk, Hold or tap to talk".
- **Found:** `PressButton`, the segmented control / tab bar and the talk bar set a `Semantics` label, and the words
  drawn inside were read as well.
- **What changed:** the drawn content sits in `ExcludeSemantics`; the label is said once. **Live:** 20:25, each
  label once.
- **Test:** `screens_test.dart` "a button says its label once to TalkBack".

### F179 — Two note bubbles at once, on top of each other · fixed 2026-11-25
- **Seen:** adb screenshot 20:22 during the clipboard test: "Sent your clipboard to your phone (41 …)" and "Copied
  from your PC" overlapping.
- **Found:** both notes came in the same frame; `hideBubble` removed the older one only if it had been drawn
  (`mounted`), and it hadn't been yet.
- **What changed:** the older bubble is always removed when a newer one comes.
- **Test:** `notes_test.dart` "two notes in the same frame: only the newer shows".

### F178 — The note bubble's text was in the phone's own font · fixed 2026-11-25
- **Seen:** adb screenshot 20:17: the "Reminder" bubble in Xiaomi's handwriting-like system font, not Inter.
- **Found:** `widgets.dart _NoteBubble` set `DefaultTextStyle(style: TextStyle(...))`, which replaces the inherited
  style; on the top overlay (outside every page) that left no font family, so Android's default was used.
- **What changed:** the bubble's style is the theme's `bodyMedium` with its own size and colour on top.
- **Test:** `notes_test.dart` "the bubble uses the app's font, not the phone's".

### F177 — A reminder while the app was open never reached the bell · fixed 2026-11-25
- **Seen:** reading the inbox code during the live test: the app read the inbox only when it connected, so anything
  that happened while it stayed connected (open, or in the background with the link up) waited for a reconnect; and
  a question answered live showed again in the inbox.
- **What changed:** each alert is sent at once to every connected app (an "inbox" message, `PhoneServer.send` with
  device None, any thread). An app in front shows it in the note bubble and counts it seen (a question has its card
  already, so no bubble); in the background it adds to the bell's count. The alert code moved from `ipc/phone.py`
  into `ipc/phone_inbox.py` (`Alerts`), and one thread-safe `send()` replaces the two copies in `send_picture` /
  `send_clipboard` (`phone.py` 527 -> 474 lines).
- **Test:** `test_phone_part2.py` "a new inbox item reaches an open app live"; `inbox_test.dart` "an item that
  arrives while the app is in front counts as seen", "an inbox event from the PC reaches the state". **Live:** a
  15 s timer at 20:17 showed "Reminder" in the bubble on the open app.

### F176 — Home's quick buttons sat in a pale band with hard edges · fixed 2026-11-25
- **Seen:** adb screenshot 20:07: a flat, dot-less rectangle around the quick buttons, cut straight at its right and
  bottom edges.
- **Found:** the sideways scroller clips what it holds to its own rectangle, so the buttons' soft shadows (7 px at the
  sides, 11 below) were cut off along it.
- **What changed:** `QuickButtons` makes the scroller 10 px wider on each side (an `OverflowBox`) and 14 px taller,
  with matching padding, so the shadows fit inside while the buttons still line up with the cards.
- **Test:** `home_cards_test.dart` "the buttons' shadows have room inside their scroller". **Live:** 20:17, no band.

## FROM THE OWNER AND THE LOGS 2026-11-25 evening, trying screen peek on the phone (logged in updates/v1/v1.32.md)

### F175 — Phone: mid-swipe, Home and Chat poked past the sheet's rounded corners · fixed 2026-11-25
- **Seen:** the owner held a swipe between Home and Chat (adb screenshot 17:49): both pages were cut by straight
  lines at the sheet's left and right edges, and their content (the Both switch, a Chat bubble, the titles) showed
  inside the four rounded corners. It should feel like only the card's content changes.
- **Found:** `home.dart` put the pages in a plain `ClipRect` (F152: a rounded clip measured 1.2 ms a frame on this
  GPU), so the clip's square corners reached past the sheet's round ones. At rest the 16 px margins hide this; in a
  swipe the content moves across the corners.
- **What changed:** `SlideClip` cuts the pages to the sheet's rounded shape (`rSheet`) while they slide and turns
  the clip off at rest (the PageView's own rectangle is enough then). It is the same `ClipRRect` both ways, only its
  clip changes, so the pages are never rebuilt; only the clip redraws with the swipe.
- **Test:** `screens_test.dart` "mid-swipe the pages are cut to the sheet's rounded corners; at rest, no clip".
  **Live check by the owner:** hold a swipe halfway.

### F174 — Phone Home: the Phone / PC / Both switch poked past the sheet's corners and scrolled out of sight · fixed 2026-11-25
- **Seen:** the owner's Home screen (adb screenshot 17:45): the switch at the end of the page sat over the sheet's
  rounded bottom corners, cut by a straight line there; while scrolling (a long reply) it slid down under the sheet's
  edge and hid.
- **Found:** Home was one `ListView` with the switch as its last item, inside the sheet's plain rectangular clip
  (kept on purpose for speed, F152). Anything scrolled to the bottom was cut by that rectangle, which reaches into
  the rounded corners, and a long last turn pushed the switch below the fold.
- **What changed:** `pages.dart HomePage`: only the part above the switch scrolls (greeting, reactor, state, a
  question, the last turn); "Jarvis answers on" and the switch (`_SayOn`) are fixed at the sheet's bottom, 16 px in
  from its edges (inside the corners). The list ends in an 18 px fade to the sheet's colour, not a hard cut. The
  switch no longer redraws with every event (it listens to its own value only).
- **Test:** `screens_test.dart` "a long reply scrolls above the switch, which stays put" (16 px clear of the
  bottom, unmoved after a scroll).

### F173 — Phone Settings: "Fingerprint cancelled" was plain text at the very bottom · fixed 2026-11-25
- **Seen:** the owner: pressing back at a fingerprint prompt (a Settings change) shows "Fingerprint cancelled,
  nothing was approved." as text at the very bottom of the screen: "looking so unprofessional"; it should be a
  bubble in the app's skeuomorphic look, like F172's.
- **Found:** `settings.dart SettingsScreen` drew `SettingsData.note` ("Saved" or the error) as a plain centred line
  under the list; F172 had only moved Home's notes. A cancelled fingerprint was also shown red, as a fault.
- **What changed:** `SettingsData.notice` replaces the note and its timer; `SettingsScreen` shows it in the note
  bubble (the screen on top only). The bubble itself is now the app's dark bar surface (`Surface` `Kind.choc`: lit
  top edge, one soft shadow) with a small sunken lamp holding the light. `SignerError.cancelled`: your own back press
  is a plain bubble (no red light), on Home and in Settings. The pairing screen's failure text stays (it explains a
  failed step next to "Try again").
- **Test:** `notes_test.dart` (the bubble in every character, light and dark, each lamp; Settings' cancelled
  fingerprint is a bubble that hides itself); `settings_test.dart` (a cancel is plain, not failed).

### F172 — Phone: results and errors were plain text that stayed on Home · fixed 2026-11-25
- **Seen:** the owner: a decline ("Okay, I won't."), an error or any other result "used to show as text only" at
  the bottom; they want a bubble that hides by itself.
- **Found:** `pages.dart _LastTurn` drew the last action's result as a plain line under "Last turn", always with a
  green tick (even for "Okay, I won't." and failures), and it stayed until the next action; the phone's own errors
  (`home.dart _error`) were a red note on Home that stayed until the next success.
- **What changed:** one note bubble (`widgets.dart showBubble`): a dark rounded pill above the dock with a green
  light (done), a red one (failed) or none (your own no), rising in and fading out after 2.5-6 s (longer text
  stays longer), replaced by a newer note, hidden sooner by a tap, read by TalkBack, still with reduced motion.
  Action results (`JarvisState.notice`), the phone's errors, "Copied" and the picture viewer's Save note all use
  it; the result line and the red Home note are gone. A question gets no bubble (it has its card).
- **Test:** `mobile/test/notes_test.dart` (the notice per status; shows, is replaced, hides by itself);
  `picture_test.dart` (the Save note hides by itself).

### F171 — Phone: no reply sound while a Bluetooth headset is connected · fixed 2026-11-25
- **Seen:** the owner: with a Bluetooth headset connected the app's replies are silent; only after disconnecting
  it do they play (on the phone).
- **Found (adb, the phone's audio policy):** at 15:43 the app's recording used a Bluetooth input (a dynamic device
  id), at 17:10 without the headset the built-in mic. The `record` plugin's default `manageBluetooth: true` starts
  the headset's call link (SCO) while Talk is held; Android suspends the headset's music link (A2DP shows as
  SUPPRESSED) meanwhile, and the reply track (usage "assistant", made once at start) is routed there, so the reply
  right after the release played into a suspended link.
- **What changed:** `voice.dart micConfig` sets `manageBluetooth: false` (the phone's own mic listens; the headset
  stays on its music link), and `MainActivity.kt` plays the reply as media (speech), which always follows the
  phone's current output: the headset when it is connected, the speaker after it goes.
- **Test:** `notes_test.dart` "the mic never takes over a Bluetooth headset". **Live check by the owner:** with
  the headset on, a reply plays in it.

### F170 — A phone's "Yes, and with a screenshot." was dropped as Jarvis's own echo · fixed 2026-11-25
- **Seen:** 17:11:05 heard "Yes, and with a screenshot." from the phone; no turn followed (turns.jsonl: tier
  `echo`, no reply).
- **Found:** `conversation._voice_turn` ran hands-free's loose echo check (`is_echo`: 60 % of the words in a reply
  of the last 15 s) on every voice turn while hands-free was on, the phone's too. The long reply just before held
  "yes", "and", "with", "a", "screenshot". The check is about the PC's own mic hearing its speakers; the phone's mic
  is another device.
- **What changed:** the loose check is skipped for a phone (`remote:`) turn; the strict one (F23) still runs.
- **Test:** `test_screen_peek.py` "a phone answer is not dropped as echo" (the PC's voice still is).

### F169 — "Give me the screenshot of my screen, what's happening there" answered in words, no picture · fixed 2026-11-25
- **Seen:** 17:10:27 from the phone "Give me the screenshot of my screen what's happening there I want to see" ->
  agent -> Claude used `screen` op peek with send false: a long spoken description, no picture. "Show me the
  screenshot of workspace 4." (a rule) worked at 17:13. The owner: "what's on my screen … just give me the
  screenshot and tell me" type requests only tell.
- **Found:** the peek rules matched whole sentences only, so a longer sentence went to Claude; Claude's tool text
  didn't say a screenshot request must send, and a peek could not both send and describe.
- **What changed:** (1) `rules._loose_peek`: "send/give/share/show me a screenshot" or "screenshot of my screen"
  anywhere in a sentence sends the picture (with the workspace if one is named); "what's happening", "what's on",
  "tell me", "describe", "explain" in it also describes it (`tell`). Left to Claude when the sentence asks for more
  (paste, email, save …). (2) `screen_peek.send` with `tell`: one picture (one switch), sent, then described as
  "look" is (private window / "never" = titles; at "ask" the picture is sent first, then Jarvis asks). (3) Claude's
  screen tool: `tell`, and "whenever the user asks for a screenshot, a picture, or to see the screen, send must
  be true".
- **Test:** `test_screen_peek.py` (the owner's two sentences and a workspace one as rules; paste / a cat picture not;
  send and tell: one grab, sent and described; at "ask"; a private window).

## FROM THE OWNER 2026-11-25 (F166 logged in updates/v1/v1.33.md, F167 and F168 in v1.32.md)

### F168 — "End this meet" said "Left the call", but nothing was pressed · fixed 2026-11-25
- **Seen:** 00:47:28 "End this meet." -> Claude -> `web.call op leave` -> `RAN web.call done: ok`, reply "I've left
  the Meet call". The owner: the call didn't end, not for them and not for everyone; Meet's two choices (just leave
  / end for everyone) were never pressed.
- **Found:** (1) `actions/web_skills.py _call`: for "leave" Jarvis pressed Leave, waited 0.6 s and said "Left the
  call" without any check. As the host, Leave only opens Meet's choice box ("Just leave the call" / "End the call
  for everyone"), so nothing happened. (2) "end this meet" was no rule ("end the call" was, as leave), so Claude
  picked plain leave. (3) Meet's bar may be hidden while the mouse is still (as F160).
- **What changed:** the pointer is moved over the call first (`act.hover_page`); after Leave, `_hang_up` presses
  "Just leave the call" (leave) or "End the call for everyone" (end_all) and the action is done only when the
  Leave button is gone or Rejoin / "Return to home screen" shows, else it fails ("the call is still on"). A
  guest's end_all leaves and says "only the host can end it for everyone" (it used to fail). The rules: "end
  this / the / my meet, meeting or call" = end_all; "leave the meet" = leave. Claude's tool text says the same.
  Files: `actions/web_skills.py`, `browser/skills.py`, `brain/fastpath/web_rules.py`, `brain/claude/schemas.py`.
- **Test:** `test_web_skills.py` "leaving as the host answers Meet's choice and checks the call is gone"; the
  end-for-everyone test updated (a guest leaves with a note).

### F167 — Phone Settings: ragged voice tiles and other detail faults · fixed 2026-11-25
- **Seen:** the owner's look at the Voice screen on the phone: "the alignments and arrangement is literally so bad".
  A screenshot from the phone (adb) and renders of all nine screens at the phone's width (light and dark, the
  real Inter font) found the rest.
- **Found and changed (logged in updates/v1/v1.32.md):** (1) the 10 voices wrapped into rows of different widths:
  now two equal columns, Female and Male, one 52 px tile per voice with a play button, the voice in use ticked;
  (2) the speed slider had 12 tick dots and the value in the label: now a plain track, the value on the right,
  "Slower / Faster" under it; (3) "Fingerprint cancelled" stayed on screen for good and followed you to the next
  screen: notes now clear after 2 s (6 s for an error) and when a section opens; (4) numbers and times were
  full-width boxes under a big gap: now a small field on the label's line (Routines, WhatsApp limits, Advanced);
  (5) Advanced labels were lowercase ("idle minutes") with help repeating them ("speed / speed"): capitalised, the
  repeat dropped, a protected switch reads On / Off; (6) "1 groups" and "1.0×" in the list; (7) the Announcements
  hint repeated its name; (8) an empty word list left a gap above its field; (9) the voice hint used "▶", which
  Inter doesn't have. Files: `mobile/lib/settings.dart`, `settings_pages.dart`, `settings_more.dart`.
- **Test:** `settings_test.dart` updated (10 voices, 3 groups, the new labels); `python usertests/phone_app.py
  --build --install`: analyze clean, 33 app tests pass, installed. Checked on renders of every screen.

### F166 — At "free" Jarvis still asked yes or no, on the phone and on the PC · fixed 2026-11-25
- **Seen:** the owner: on "free", "turn on my screen share" from the phone asked "Share the screen in a call? Say
  yes or no"; message sends and other things asked too, also on the PC. "For free mode it shouldn't ask me
  questions … only for deleting or moving files." The audit log: `CONFIRM share.start (remote:…)`,
  `CONFIRM whatsapp.send … always asks`, `CONFIRM app.close (remote:…)`.
- **Found:** `actions/policy.py`: a phone's "free" counted as "task" (D163), so every `loss` / `floor` action from
  the phone asked; and `always` actions (sends, risky clicks) asked at every level, "free" too (D24). File moves
  (`files.move`, risk `change`) did not ask at all.
- **What changed (D174):** at "free" `always` actions count down like the others, except a click that spends money;
  `files.trash`, `files.organize` and `files.move` ask at every level. From a phone at "free", what would count down
  is a FINGERPRINT: the gate publishes `confirm` with `fingerprint: true`, Jarvis says only "Touch the fingerprint
  sensor.", and the app (`mobile/lib/home.dart _fingerprintAsk`) opens the fingerprint prompt by itself for its own
  requests; the signed yes runs the action (an unsigned yes is still refused). Files: `actions/policy.py`,
  `actions/gate.py`, `services/speaking.py`, `brain/claude/tools.py`, `mobile/lib/home.dart`.
- **Test:** `test_phone.py` "free asks only for your files and money and a phone uses its fingerprint", "a
  fingerprint ask tells the phone and asks no question"; the policy table, risky words and mail tests updated for
  D174. `python usertests/phone_app.py`: analyze clean, 25 app tests pass. The app's auto prompt has no widget test
  (it needs the Android fingerprint channel); the APK is not rebuilt or installed yet.

## FROM THE OWNER AND THE LOGS 2026-11-24 evening (logged in updates/v1/v1.33.md)

### F165 — The rail jumped a little, stopped, then opened · fixed 2026-11-25
- **Seen:** the owner: on hover the rail moves a tiny bit, freezes, then opens all the way.
- **Found (measured frame by frame on the built UI):** a 4 px right padding on the names switched on without a
  transition, so the rail went 56 -> 60 px on the first frame; then the ease-in-out curve barely moved for ~70 ms
  (still 60 px at 56 ms). And with the names' widths staggered, the rail (as wide as its longest name, the last
  one) jumped 13 px in one frame at ~220 ms.
- **What changed:** no padding jump (the padding is gone); the names widen together on an ease-out curve that
  starts moving at once, cubic-bezier(0.2, 0.8, 0.2, 1) over 380 ms, so the rail grows in one motion; only the
  names' fade-in and small slide run as a wave, 25 ms apart. Closing: 220 ms. File: `ui/web/src/App.vue`.
- **Test (measured):** closed 56 px, then 77, 96, 115, 128, 137 … 167 px by ~400 ms, every frame larger than the
  last, no jump and no pause. The test browser starts any transition ~40-50 ms after the change (a plain
  test fade did the same), so that first moment is not the rail's.

### F164 — The tab bar's pill sat 3 px above its tab; the rail now opened far too slowly · fixed 2026-11-24
- **Seen:** the owner after F163: the active tab's pill and its focus ring don't line up, the pill is above its
  words; the rail's opening is "literally too slow".
- **Found:** (1) the pill was pinned at `top: 6px; height: 38px`, but the bar is as tall as the 44 px talk button,
  so the 38 px tabs are centred 3 px lower (measured: pill top 752 px, tab top 755 px); F163's text trimming was
  right, the pill was not. (2) F163 put the rail on the shared 520 ms timing with 35 ms steps: about 0.7 s.
- **What changed:** `App.vue placePill()` sets the pill's top and height from the active tab as well (not only
  left and width). The rail has its own shorter timing: 320 ms per name, 18 ms apart (about 0.4 s in all).
- **Test (measured on the built UI):** pill and tab tops both 755 px, both 38 px high; the rail's names are full
  width by ~450 ms (150 ms earlier than with F163's 0.7 s, about twice as long as the first, instant-looking try).

### F163 — Dock words sat lower than their icons; slides felt instant; page changes lost their glide · fixed 2026-11-24
- **Seen:** the owner after F162: in the tab bar each word sits slightly below its icon; the rail opens so fast it
  looks instant; the pill switches instantly; page changes lost the motion they had. "Sync everything, slightly
  slower, fluid and premium."
- **Found:** (1) Inter's line box has more room below the letters than above, so flex centring put the words'
  middle below the icon's; (2) F162 set the pills to 240 ms with a curve that covers 60 % of the way in the first
  100 ms (measured: 785 -> 412 px at 100 ms); (3) the rail showed its names with `display`, which cannot animate,
  and a first fix that grew `max-width` to 160 px reached the names' widths after ~150 ms; (4) F162 made a page
  change a 150 ms fade.
- **What changed (D173 amended):** one shared timing in `theme.css`: `--glide` 520 ms, `--glide-ease`
  cubic-bezier(0.4, 0, 0.2, 1) (a gentle start, a long soft stop, never past the target); `--slide` uses it for the
  tab pill, segmented thumbs and the pager. A page change: the old page fades in 160 ms, the new one glides 28 px in
  from its tab's side on `--glide` (lands with the pill). `PageSlide` cross-fades on it. The rail's names grow to
  their own width (`interpolate-size: allow-keywords`, width 0 -> auto) and fade in, 35 ms apart top to bottom (a
  wave); closing is quicker. Tab and rail labels use `text-box: trim-both cap alphabetic`, so words and icons share
  one centre line. Files: `ui/web/src/theme.css`, `App.vue`, `components/PageSlide.vue`.
- **Test (measured in a browser on the built UI):** icon and word centres equal (774.0 / 774.0 px); the pill
  785 -> 725 -> 428 -> 265 -> 188 -> 167 px at 0/100/200/300/400/600 ms (target 167); the new page fades in by
  600 ms while sliding 98 -> 124 px; the rail's names widen in a wave and are full width by ~650 ms.

### F162 — Web UI: over-animated, springy pills, unclear dock and rail, and detail faults · fixed 2026-11-24
- **Seen:** the owner's screenshots of the dock and the rail: icons say nothing; every card pops up; the pills are
  elastic (the phone app was fixed for this in F150). An audit with screenshots of every page (1300 px and 1100 px
  wide) found the rest below.
- **Found and changed (D173), files under `ui/web/src/`:**
  - A1 pills overshoot: `--spring` (about 10-15 % past the button) in the tab bar, `.seg`, `Pager`. Now `--slide`,
    240 ms ease-out that stops on the button; `--spring` removed.
  - A2 cards pop: 48 `rise` cards with a stagger, rows arriving one after another, pages sliding sideways. Now
    none; a page change is a 150 ms fade, `PageSlide` a cross-fade.
  - A3 bounces: list rows and notes sprang in; cards, tiles, buttons and pager keys lifted on hover; the chart drew
    itself in over 1.1 s. Now fades only; no lifts (a button's press-in stays).
  - A4 the bell dot pulsed forever while a question was open: now 3 pulses.
  - B1 the tab bar dropped every label below 1360 px (the names fit from about 1240 px). Now the open page keeps its
    name in the pill; the others show their name at once on hover.
  - B2 Research used the same "T" as the rail's Text only; Memory and Tasks icons unclear. New icons: page with
    magnifier, bookmark, checklist, crossed speech bubble.
  - B3 the rail: 8 bare icons, switches never showed whether they were on. Now three groups, switches lit while
    on, all names shown while the rail is hovered or focused; the pencil (a copy of the top bar's box) is gone.
  - B4 four talk buttons (tab bar, rail, Overview, Chat): only the tab bar's is left.
  - B5 cards showed half-hidden around the floating tab bar: a fade under it.
  - C1 Chat opened at the oldest message (scrollTop 0 of 4244 px): it now opens at the newest.
  - C2 raw names: "remote:1a2b3c4d", "share.status", "agent". Now the phone's name, the gate's action titles and
    brain names in words (`jarvis.js` `originName`, `actionTitle`, `tierName`).
  - C3 the page jumped sideways between long and short pages (the scrollbar came and went): `scrollbar-gutter`.
  - C4 charts had no times along the bottom and no unit: now 5 time labels and "ms". (The audit also said the curve
    invented bumps; wrong: the smoothing already never passes a real value.)
  - C5 Settings: "Speed" sat lower than "Quality" and "Speak replies": labels now on one line.
  - C6 no favicon (a 404 on every load): an arc-reactor `favicon.svg`.
  - D1 corner brackets on some cards only: removed everywhere. D2 voice tiles "F1".."M5": now "Female 1" … with
    "In use" / "Press ▶ to hear" (no descriptions: nobody has compared the voices yet, tts.md). D3 Tasks listed
    "python · python" and a 3-day-old check as current: Python programs are named by what they run
    (`actions/diagnose.py program_name`, "Jarvis" for Jarvis), and a check older than a day says so. D4 Memory's
    bars now read "2 of 3 times". D5 the readout strip under each page is 12 px in the second ink (was 11 px,
    faintest). D6 Timeline's last tile says "vs earlier turns" like the others.
  - Also found while checking: the "Restart to update" button wrapped into a three-line circle; now one line.
- **Test:** `test_system.py` "python programs are named by what they run"; the UI was rebuilt (`npm run build`) and
  checked on screenshots at 1300 px and 1100 px (Overview with the rail hovered, Chat scrolled to the newest,
  narrow tab bar with "Chat" in its pill). Not tried on the owner's own screen yet.

### F158 — Jarvis's tab group in Chrome is titled "Task - OBU" instead of "jarvis" · fixed 2026-11-24
- **Seen:** the owner's screenshot 23:05: the Meet tab sits in a group "Task - OBU".
- **Found:** `browser/share.py claim()` sends `claim-tab` without `name-session` first. After a restart the OBU
  session has no title yet, so the extension uses its default `DEFAULT_SESSION_GROUP_TITLE = "Task - OBU"`. Only
  `obu.open_tab` names the session ("jarvis"), so the name is right only after Jarvis has opened a tab itself.
- **Planned fix:** one `obu.claim(directory, tab)` that sends `name-session --name jarvis` before `claim-tab`;
  `share.claim` and the stray-tab claim in `obu.open_tab` both use it.
- **What changed:** `browser/share.py claim()` (every claim of an owner's tab: share, page clicks, the browser
  agent) sends `name-session --name jarvis` before `claim-tab`; `obu.open_tab` already named it first.
- **Test:** `test_browser.py` "claiming an owner's tab names the group jarvis first".

### F159 — "Click on the Restore button" never tried OCR or the screen agent · fixed 2026-11-24
- **Seen:** 22:53:27 `RAN web.click failed: browser: Chrome internal tab 1087564297 cannot be claimed`, then the turn
  ended. Chrome's "Restore pages?" bubble is Chrome's own UI, not part of any page.
- **Found:** `services/screen_agent.py click()` moves to the next way (OCR, then the screen agent) only when the
  failure text is in `NOT_FOUND`; "cannot be claimed" isn't, so the chain stopped at the first way.
- **Planned fix:** skip the page way when the tab in front is a Chrome internal page (`chrome://…`, the new-tab
  page), and add "cannot be claimed" to `NOT_FOUND`, so OCR or the screen agent clicks Chrome's own buttons.
- **What changed:** "cannot be claimed" is in `NOT_FOUND` (`services/screen_agent.py`): that failure now hands over
  to OCR, then the screen agent, like "nothing called X". Checking the tab's address first was not needed.
- **Test:** `test_screen_agent.py` "a chrome page that can't be claimed hands over to OCR".

### F160 — Meet's share button missing or the first press lost while Meet hides its bottom bar · fixed 2026-11-24
- **Seen:** 23:03:23 in the call (other people's tiles and a presentation listed), `no share button in the page`;
  40 s later the same request found "Share screen". 13:05 and 23:04: the first press opened nothing; only a second
  press (after a 6-9 s screen-agent look) opened the picker.
- **Likely cause:** Meet hides its bottom control bar when the mouse is still, most of all while someone presents.
  Hidden, the bar is left out of the accessibility tree (no button), or the first click only shows it again.
- **Planned fix:** before looking for the button, move the pointer over the call page through CDP
  (`Input.dispatchMouseEvent mouseMoved`, the real pointer stays put), wait ~0.5 s, then look and press; keep the
  second press as the fallback. Write every button name to the trace file (the log line keeps the first 12).
- **What changed:** `browser/act.py hover_page()` moves Chrome's pointer to the page's middle and near its bottom
  (CDP `mouseMoved`; the real pointer stays put). `actions/share.py` calls it (`World.wake`) before looking for
  Share, once a second while waiting for it, and before the second press; then waits `WAKE_S` (0.4 s). A missing
  button's trace keeps the first 4 and the last 20 buttons (the call's own controls come last in page order).
  The cause is still "likely": the next live share shows whether the bar was the reason.
- **Test:** `test_share.py` "meet's hidden bottom bar is woken before share is looked for", "the trace keeps the
  call's own buttons at the end".

### F161 — Jarvis's own step never presses Share in Chrome's box for an entire-screen share · fixed 2026-11-24 (the wait; see below)
- **Seen:** every successful share today (13:05, 17:00, 23:04): `Chrome's box: no Share button seen` twice, then the
  screen agent clicked "Entire screen thumbnail" and then Share (about 10-15 s and two model calls each time).
- **Found:** `actions/share_pick.py answer_box()` picks the item first only for a tab share; for a screen share it
  looks for Share straight away. Chrome's box keeps Share greyed until the screen preview is clicked, and OCR does
  not read the greyed word.
- **Planned fix:** for a screen or window share, click the box's single preview first (found by OCR words "Entire
  screen" / the preview's area; to be measured on one real screenshot), then read again and press Share, as the tab
  share already does.
- **What changed:** the planned preview click was not built: there is no picture of Chrome's real box, and a
  guessed click would land on the owner's live call. Instead (1) after OCR misses Share twice, the screen agent is
  called at once instead of after `STUCK_S` (about 4-5 s saved per share); (2) a missed box writes the box's own
  words and their positions to the trace (`share_pick.box_words`: only words like share, cancel, entire, screen,
  window; never names or chat from the call). After the next real share, that trace gives the layout for a press
  with no model. Files: `actions/share.py`, `actions/share_pick.py`.
- **Test:** `test_share.py` "two unread boxes call the screen agent at once"; `test_share_pick.py` "a missed box
  writes only the box's own words to the trace" (the OCR-only box tests moved there from test_share.py, size limit).

### F157 — "Turn on my screen share" failed twice with only "are you in the call?" · fixed 2026-11-24
- **Seen:** 22:54:26 and 22:55:24 `share PRESS: no share button in the page`, then `failed: I can't find the share
  button on the call page (are you in the call?)`. The Meet tab (Profile 1) was found and brought forward each time.
  At 22:53 the owner had asked Jarvis to click Chrome's "Restore" button after the 17:08 shutdown.
- **Found:** a Meet tab that Chrome restores after a restart comes back on Meet's "Ready to join?" page, where there
  is no share button. The trace recorded nothing about what the page did show, so the log could not prove it, and
  the spoken answer did not say what to do. (Most likely cause; the page itself could not be read afterwards
  without taking over the live tab.)
- **What changed:** when the share button is missing, `browser/share.py no_button_reason` looks at the page's
  buttons: on the join screen ("Join now", "Ask to join", "Rejoin", "Switch here") Jarvis says "You're not in the
  call yet … say 'join the meet', then ask me to share again"; otherwise the trace lists the first 12 buttons
  seen, so the next failure shows what Meet drew instead. Files: `browser/share.py`, `actions/share.py`.
- **Test:** `test_share.py` "on meet's join screen it says join first"; "no share button ends at once" now checks
  the buttons in the trace.

### F155 — "Open Chrome with my work profile" also opened a Google tab · fixed 2026-11-24
- **Seen:** 22:21:59 `browser.open` with `url https://www.google.com`; the owner: "why is it opening Google if I
  am not saying to open Google?". 22:21:28 Claude did the same ("open google.com in the Work profile").
- **Found:** the rule for "open Chrome (in X profile / on workspace N)" filled in `url=https://www.google.com`
  (F59's fix for an empty search), and `browser.open` always opens a tab, so Chrome showed its own window and a
  Google tab on top. Claude's tool text did not say how to open a plain window.
- **What changed:** the rule gives no url; `browser.open` with no url and no query opens just a new Chrome window
  in that profile (`obu.launch`, Chrome's own new-tab page), waits for it to appear, and moves it to the asked
  workspace (F44). The Claude tool text says "open Chrome" = op open with no url and no query.
  Files: `brain/fastpath/web_rules.py`, `actions/browser.py`, `browser/obu.py`, `brain/claude/schemas.py`.
- **Test:** `test_screen_agent.py` "open chrome with no site opens only a window, never a google tab";
  `test_conversation_live.py` / `test_screen_agent.py` rule checks updated.

### F154 — "Close Chrome, then shut down" shut down without closing Chrome · fixed 2026-11-24
- **Seen:** 17:08:19 the phone sent only "close chrome and" (the turn ended mid-sentence). Claude replied "Close
  Chrome and what, sir? Shall I also shut down or restart?" and did nothing. 17:08:30 "Shut down my laptop." came
  as a new turn, was confirmed, and shut down with Chrome still open.
- **Found:** said in one turn, "close chrome and shut down my laptop" already runs both in order (D132). A turn
  that ends on "and" was sent to Claude on its own, and its first half was lost.
- **What changed:** a request that ends on "and" / "then" / "and then" / "after that" / "aur" / "phir" is kept,
  Jarvis says "And then?", and the next request from the same origin within 30 s is joined to it, so the two turns
  become one request ("close chrome and shut down my laptop") run in order. A control word ("stop", "no") drops
  the kept part instead. Files: `services/controls.py` (`join_cut_off`), `services/conversation.py`.
- **Test:** `test_conversation_live.py` "a request cut off after and is joined to the next one".

## FROM THE OWNER 2026-11-24, after trying v1.33 (logged in updates/v1/v1.33.md)

### F153 — Small detail faults in the phone app's look · fixed 2026-11-24
- **Seen:** the owner: "the arrow button's card overlaps the chat bar's border", and more such details. Checked
  on a screenshot from the phone (15:56) and in the code.
- **Found:** (1) the ask pill takes the height of its tallest child, so it is only as tall as the 38 px arrow
  button, which then touches its top, bottom and right edges (`frame.dart` Dock: no height on the well);
  (2) a thin bar shows at the sheet's right edge, over its border (found after installing: not the app's; it is
  Xiaomi's sidebar handle, `DockAssistantView`, drawn over every app; Flutter shows no scrollbars on Android); (3) "Tailscale" appears three times (top bar,
  chip, readout) and the readout is shrunk to fit; (4) the brain chip shows raw names ("groq"); (5) Home is half
  empty after a restart (the last turn comes only from live events, not from the history); (6) the reactor jumps
  from 150 to 112 px when a question arrives, and the tab bar vanishes in one frame when the keyboard opens;
  (7) the top bar's knobs (40 px) and the arrow (38 px) are under Android's 48 px touch size; (8) the menu sheet
  has no drag handle; (9) the "Copied" note can cover the dock.
- **Planned fix:** each of these; screenshots of every screen before and after.
- **What changed (D170):** (1) the pill is 52 px high with round ends of the same radius, and the arrow is a
  40 px circle centred in the right end, 6 px from the edge all round; (2) nothing to fix in the app (Xiaomi's
  sidebar handle, which the phone's own settings can turn off); (3) "Tailscale" / "Wi-Fi" only in the top bar; the readout says "link ok" and "first words 2.8 s";
  (4) the chip shows the brain from the turn's tier in words ("Claude", "Fast rule"; it showed the speech
  engine before, "groq", which was not the brain at all); (5) "Last turn" falls back to the newest turn in the
  history, with its time; (6) the reactor shrinks smoothly (drawn at 150 and scaled, so its picture is not
  redrawn), the tab bar slides away and back with the keyboard; (7) 48 px touch areas for the top bar's knobs and
  the arrow (the look unchanged); (8) a drag handle on the menu, the character's name capitalised; (9) "Copied"
  floats above the dock; also the "Last turn" card's corner bracket no longer touches the box inside it.
  Files: `mobile/lib/frame.dart`, `pages.dart`, `state.dart`, `home.dart`.
- **Test:** `screens_test.dart` "the arrow sits inside the ask pill with room all round", "Home shows the newest
  turn from the history after a restart", "brains are named in words"; renders of Home (Jarvis dark, Panda light),
  a question, Chat (Owl), offline (Penguin), the menu and pairing checked on the PC.

### F152 — Page changes and pill slides stop for a moment in the middle · fixed 2026-11-24 (measured on the phone)
- **Seen:** the owner after the F151 fix: faster, but Home ⇄ Chat, button taps and the sliding pill run, then
  freeze for a moment, then go on.
- **Likely cause (from the code):** (1) the whole main screen rebuilds in the middle of a page change
  (`onPageChanged` -> `setState` at the halfway point) and at the start of a pill slide (`_setSayOn` ->
  `setState`), rebuilding both pages, the bars and the dock in one frame: the visible stop; (2) the reactor's
  Ticker asks for a frame on every vsync (120 a second) even when it draws only 30, so the whole screen is redrawn
  120 times a second while idle, keeping the GPU busy (and the phone warm, which slows it further); (3) every
  frame redraws ~4 full-screen layers (two page gradients, the sheet, the dots): heavy at 1080 x 2400 on a
  Mali-G57 MC2; (4) not yet known which renderer the phone uses (Impeller Vulkan, or a fallback that compiles
  shaders on first use: a first-time stutter).
- **Planned fix:** no screen-wide rebuild during any animation; the reactor driven by a 30 fps timer, not a
  per-vsync Ticker; the page background drawn once; confirm Impeller Vulkan on the phone; measure frame times on
  the phone with a profile build before and after.
- **What changed (D170):** the open page, where the reply plays, talking and the last error are small notifiers;
  a page change touches only the tab labels and the Back rule, a pill tap only the pill (the main screen's build
  now runs only when the link changes). The reactor and the blinking question light run on timers (30 or 60
  steps a second, or a 550 ms blink), never a per-refresh Ticker, and stop in the background and while their page
  is off screen (TickerMode). Every `MediaQuery.of` became the one-aspect form (`disableAnimationsOf`,
  `viewInsetsOf`), so the keyboard's slide rebuilds only the tab bar. The page background is one painter with
  the glow over the top half only (was two full-screen layers). Impeller is set explicitly in the manifest.
  Files: `mobile/lib/home.dart`, `orb.dart`, `widgets.dart`, `frame.dart`, `pages.dart`, `theme.dart`,
  `android/app/src/main/AndroidManifest.xml`.
- **Test:** `screens_test.dart` "a reactor whose page is not shown stops asking for frames (F152)", "the reactor
  holds still…", the F150 pill test. On the phone: not yet (see the next line).
- **Measured on the phone, and the real cause (16:20-16:50):** diagnostic builds logging Flutter's own frame
  timings (build = CPU, raster = GPU) showed the first fixes did not reach the stops: while the owner swiped and
  tapped, every frame took ~20 ms to draw (about 45 fps), at 120 Hz and also at 60 Hz (so not the refresh rate);
  preparing a frame took under 1 ms. The renderer is Impeller on Vulkan (logcat). Drawing the reactor's rings as
  cached pictures changed nothing. A test build that redrew without pause and switched one ingredient off at a
  time from the PC found it: the surfaces' lit edges (each a clipped band: 4.6 ms) and two soft shadows per
  surface (3.6 ms), then the page background (1.8 ms), the rounded clip round the pages (1.2 ms) and the dots
  (1.1 ms); the reactor cost nothing; all off: 4.3 ms. Then: one thin gradient outline per surface for its edges
  (no clipping), one gradient fill for a well's sunk-in top, one shadow per surface, the sheet's colour and dots
  as one tile, the page background as one gradient, a rectangular clip round the pages. Measured again the same
  way: **2.4 ms a frame (90 % under 4.4 ms), a full 122 fps** (was 19.9 ms). The look is unchanged in renders.
  The talk ring's lights became small rounded rectangles and the reactor's rings cached pictures on the way
  (cheaper, though not the cause).
- **Measuring went wrong (2026-11-24 16:05):** a profile test run with `flutter drive` met Xiaomi's "install
  via USB" prompt, nobody tapped it, and `flutter drive` then uninstalled the app before retrying, which also
  erased the phone's pairing. The fixed build waits for the owner to approve its install and pair again. Lesson:
  install only with `adb install -r` (never uninstalls), and only with the owner at the phone.


### F151 — The phone app feels laggy on the owner's POCO X6 Neo · fixed 2026-11-24
- **Seen:** the owner: "the UI looks good, but it feels so laggy". Phone: POCO X6 Neo 5G (MediaTek MT6833,
  Mali-G57 MC2), screen at 120 Hz.
- **Likely cause (from the code):** the whole screen is rebuilt 20 times a second while Jarvis speaks (each
  `level` event from `services/speaking.py` notifies the one JarvisState the whole frame listens to); three arc
  reactors are each redrawn from scratch every frame with about 30 blurred shapes; every surface cuts paths and
  blurs for its lit edge and wells, with large soft shadows; the dot grid is ~800 separate dots; every typed
  letter rebuilds the screen; tab switches replay a 620 ms staggered rise; Chat builds every bubble at once.
- **Planned fix:** measure frame times on the phone, then: the loudness goes only to the reactor and the talk
  ring; the reactor's still parts drawn once and its rings turned as cached layers, gradients instead of blurs,
  30 fps when idle; narrower rebuilds; cheaper surfaces and shadows; a lazy Chat list; measure again.
- **What changed (D169):** the loudness is its own notifier that only the reactor and the talk ring listen to
  (a voice no longer rebuilds the screen); the state word has its own notifier for the bars; each part of the
  frame rebuilds on its own; typing redraws only the Send/Stop button. The reactor's still parts are one picture
  made once per look and size; its rings are paths made once and turned; no blur anywhere per frame (wider faint
  strokes and gradients instead); idle motion at 30 fps, fast motion at 60; the small reactors in the bars move
  only while Jarvis is busy. Surfaces: the lit edge is one drawDRRect (no path cutting), wells a gradient (no
  blur), shadows shorter; the dot grid one repeated tile. Pages: a swipeable PageView (both kept built), no
  staggered rise on page switches; Chat builds only the bubbles on screen. The APK is arm64 only (68.5 -> 36.2 MB).
  Files: `mobile/lib/{orb,widgets,controls,frame,home,pages,state,theme}.dart`, `usertests/phone_app.py`.
- **Test:** `screens_test.dart` "loudness reaches only the reactor; typed words show at once", "the reactor holds
  still…"; `python usertests/phone_frames.py` measures frame times and CPU on the phone (new). The before/after
  measurement on the phone waits for the owner to unlock it: the build is installed.

### F150 — The sliding pill overshoots into the next button · fixed 2026-11-24
- **Seen:** the owner: tapping Phone / PC / Both or Home / Chat, the pill slides fast and goes past the button
  it is going to, then comes back ("over-elastic").
- **Cause (from the code):** `widgets.dart` `_Slider` moves the thumb with the web's `--spring` curve
  (cubic-bezier(.34, 1.56, .64, 1), about 10-15 % overshoot) over 420 ms.
- **Planned fix:** a plain slide that stops exactly on the chosen button (an ease-out curve with no overshoot);
  the owner wants no stretch or bounce at all.
- **What changed (D169):** the thumb slides with `Curves.easeOutCubic` over 240 ms (theme.dart `slide`, `mid`);
  the spring curve is gone from the app. The tab bar's knob follows a swipe between Home and Chat exactly.
  Files: `mobile/lib/controls.dart`, `theme.dart`.
- **Test:** `screens_test.dart` "the pill slides straight to the chosen button and never past it (F150)" (samples
  the thumb every frame: only forward, never beyond the target) and "the tab knob follows a swipe exactly".

## FROM THE OWNER 2026-11-24 (logged in updates/v1/v1.31.md)

### F149 — The phone connected on the home Wi-Fi but not on mobile data or another Wi-Fi · fixed 2026-11-24
- **Seen:** the owner: the app works on the same Wi-Fi as the PC, and never connects on mobile data or a
  different Wi-Fi. `jarvis.log` shows the listener up on both 192.168.1.124:8766 and 100.101.102.103:8766.
- **Cause (from the machine):** the PC side is right: Jarvis listens on the Tailscale address, ufw lets
  `tailscale0` in on 8766, and the app tries the Tailscale address first. But `tailscale status` lists no other
  device: the phone is not on this Tailscale account, and a 100.x address answers only devices signed in to the
  same account. Off the home Wi-Fi the phone had no way to reach the PC, and nothing said why. Checked on the
  phone over USB (adb): Tailscale was not installed, and the phone's mobile data was stuck with no internet
  (DNS failed) until data was switched off and on.
- **What changed:** the fix itself is on the phone: install Tailscale there and sign in with the same account as
  the PC. Jarvis now says so: `devices.tailscale_note()` reads `tailscale status --json` and, when no Android or
  iOS device is on it, the Devices page shows "Only the home Wi-Fi works" with the steps, and `python run.py phone
  list` prints them. The app's "PC unreachable" banner adds "Not on your home Wi-Fi? Turn on Tailscale on this
  phone." Test: `test_the_tailscale_check_speaks_up_only_when_no_phone_is_on_tailscale`. Tried live 14:01 with
  Tailscale on the phone (same account) and Wi-Fi off: the app connected over mobile data (5G, through
  a Tailscale relay, ~115 ms ping) and showed Ready; `phone list` shows it connected.

### F148 — The desktop companion was far too big on screen · fixed 2026-11-24
- **Seen:** the owner's screenshot while testing v1.31: the character about 120 px tall, covering part of
  another window, where it should be a small character.
- **Cause (from the code and `~/.jarvis/data/companion.json`):** two things. The character's unit was a fixed
  6 px per pixel-art unit (a 16 x 13 character = 96 x 78 px plus room around it), sized for a 1080p screen;
  this laptop's screen is 2880 x 1800 at 2.25x scaling, only 1280 x 800 logical, so the character took a tenth
  of the screen's height. And the scroll wheel over the character resized it without asking:
  companion.json had `"size": 1.21`, a few accidental scroll ticks, which made the unit 7.5.
- **What changed (D167):** the size is now the setting `companion.size` (small | medium | large = 3 | 4 | 6 px
  per unit; medium, the default, is two thirds of the old size; large is the old size). It changes live, like
  every `companion.*` setting (snapshot + setting event -> `JarvisLink.prefs`). The scroll-wheel resize, the
  overlay's `size` IPC call and the `size` in companion.json are gone (the old saved value is ignored). The
  web UI's Settings (You & keys > Desktop character) and the bar panel's Character page both offer Small /
  Medium / Large. Test: `test_companion_size_is_a_live_setting_with_the_same_three_sizes_everywhere`.

## FROM THE TESTS 2026-11-24 (found while building v1.28; logged in updates/v1/v1.28.md)

### F147 — A phone request answered by the brain skipped the phone's safety rules · fixed 2026-11-24
- **Seen:** the first real phone session, 13:01:39: "Turn on my screen share." from the phone (`remote:1a2b3c4d`)
  went to Claude; `audit.jsonl` shows `share.start claude COUNTDOWN said`: the PC's spoken countdown at level
  "free", where D163 says a phone's risky action always asks on the phone and needs the fingerprint. The four
  requests were all the owner's own, so nothing unwanted happened.
- **Cause (from the code):** only the turn kept the phone's origin (v1.28). A brain's tool calls build their
  actions with the brain's name as origin (`orchestrator.tool_actions`, `whatsapp.tool`, `screen_agent.tool`:
  "claude", "sonnet", "groq", "local"; the share helper's clicks "share"), so the gate saw "claude".
- **What changed:** the gate knows whose turn is running (`Gate.turn_origin`, set by the conversation); during a
  phone's turn an action from a brain (`BRAIN_ORIGINS`) is relabelled with the phone's origin in `Gate.submit`,
  the one place every action passes. So: no "free", no countdown on the PC, `loss` / `floor` / `always` ask, and
  only a fingerprint-signed yes (or the PC) answers. The audit log now shows `remote:<id>` for them. Test:
  `test_a_brains_actions_in_a_phone_turn_are_the_phones`. `apply_share_setting` moved to `hands/hyprland.py`
  (conversation.py size limit).

### F146 — Pairing failed: "Phone access is on", but the firewall dropped every phone connection · fixed 2026-11-24
- **Seen:** the first try with the real phone (Redmi, Android 15, on the same Wi-Fi as 192.168.1.79): the app
  scanned the QR and nothing reached the PC; `jarvis.log` shows the listener on 192.168.1.124:8766 and
  100.101.102.103:8766 and no pairing request. From the phone, `nc` to both addresses timed out.
- **Cause (from the machine):** ufw is on (`ENABLED=yes`, incoming policy DROP) with no rule for port 8766, so the
  kernel dropped the phone's connections before Jarvis saw them. v1.28 never checked, and said "Phone access is on."
- **What changed:** `devices.firewall_note()` reads ufw's own files (readable without root): when ufw is on, drops
  by default and has no allow rule for the port, it returns the two commands that let phones in (`sudo ufw allow
  from <your Wi-Fi network> to any port 8766 proto tcp` and the same on `tailscale0`). "Turn on phone access" says
  the firewall blocks it, `python run.py phone list` prints the note, and the Devices page shows both commands.
  Jarvis never changes the firewall itself (it needs your password). Test:
  `test_the_firewall_check_names_the_commands_only_when_ufw_blocks_the_port`. The address helpers moved from
  `ipc/phone.py` to `ipc/devices.py` with it (size limit).

### F145 — A test failed only in the full run: one test's Hindi words reached another test's voice · fixed 2026-11-24
- **Seen:** `test_tts.py::test_a_hindi_song_name_in_an_english_reply_is_spoken_in_hindi` passed alone and failed in
  `uv run pytest` ("in" was spoken as "इन") once the v1.28 voice tests ran before it.
- **Cause (from the code):** F126's `whisper.HEARD` (Hindi words heard lately) is module state; a hearing test left
  words in it, and any later reply through `services/speaking.py` copied them into the voice's `hindi.LEARNED`.
  Tests only, never seen in Jarvis itself.
- **What changed:** `tests/conftest.py` clears `whisper.HEARD` and `hindi.LEARNED` before every test. Test: the
  full suite passes in order (1076 passed).

## FROM THE OWNER AND THE LOGS 2026-11-23 (WhatsApp session 15:49–15:54, F143 from 16:49; all fixed 2026-11-23, logged in updates/v1/v1.27.md)

The session, from `jarvis.log`, `audit.jsonl` and `turns.jsonl`: 15:49:00 "Open WhatsApp in Workspace 4" (ok) ->
15:49:59 a dictated message for "Photographers and Editors team" (send failed: group not found) -> 15:50:47 "check my
groups … photo related group" (sent to "Photographers and editors core team", 140 chars, addressed to "Hush") ->
15:51:33 "Edit the last send message. It's Rahool. Not H-U-S-H." -> `whatsapp.delete_own` failed (menu) -> 15:52:12
"try to delete it again and send the corrected message" -> deleted for everyone, re-sent (144 chars, "Rahool") ->
15:53:29 "Close the chat and switch to workspace 1." -> `whatsapp.close` failed, no switch.

### F135 — "Edit the last sent message" deleted the message and sent a new one instead of editing it · fixed 2026-11-23
- **Seen:** 15:51:33 "Edit the last send message. It's Rahool. Not H-U-S-H." -> Claude called the `whatsapp` tool op
  delete (`COUNTDOWN whatsapp.delete_own`); the reply began "On it." and then said the delete failed. On the
  owner's "try to delete it again" it deleted for everyone and re-sent, so the group now shows "This message was
  deleted" plus a second message. The owner: it should have edited the message, not deleted it.
- **Cause (from the code):** there is no edit at all. The `whatsapp` tool's ops are check, summary, refresh, sent,
  send, delete, open, close, stop, links (`brain/claude/tools.py:132`); the extension knows only the menu items
  Reply and Delete (`MENU_WORDS`, `extension/jarvis-whatsapp/selectors.js:63`). With no edit, Claude rebuilt
  "edit" as delete + resend without saying so first.
- **Planned fix:** build the edit (F141). Until then, and for a message too old to edit, the tool text says: an edit
  is never done as delete + resend unless the user agrees to that after being told.
- **Files:** `jarvis/brain/claude/tools.py`; with F141 the extension, `actions/whatsapp.py`,
  `services/whatsapp_direct.py`.
- **What changed:** the edit exists (F141). The `whatsapp` tool and Claude's prompt (`brain/claude/agent.py`) say an
  edit is op edit and is NEVER done as delete + send unless the user agrees after hearing an edit isn't possible.
  Test: `test_claude_is_told_to_edit_in_place_to_tag_and_not_to_offer_closing_whatsapp` (test_whatsapp_safety).

### F136 — Opening the menu of a message sent 25 s earlier failed; the same delete worked 37 s later · fixed 2026-11-23
- **Seen:** 15:51:54 `RAN whatsapp.delete_own failed: I couldn't open the message's menu`; 15:52:31 the retry
  deleted it.
- **Likely cause (confirm live):** `openMenu` (`extension/jarvis-whatsapp/sending.js:256`) hovers the bubble and
  waits 1.5 s for the arrow, then right-clicks and waits 1.5 s more. A message sent seconds ago may still be
  redrawn by WhatsApp (its row replaced when the tick arrives), so the element found first is no longer on the
  page, or the arrow is not drawn yet. One try only, no re-find of the row.
- **Planned fix:** when the menu doesn't open, find the message again by its id/words and try once more with a
  longer wait. The edit (F141) uses the same menu, so this goes first.
- **Files:** `extension/jarvis-whatsapp/sending.js`. **Test:** fake page where the first row is replaced after the
  hover.
- **What changed:** `pick(message, name, refind)`: when the menu doesn't open, the message is found again
  (`findOwn`, editing.js) and its menu tried once more with 3 s waits. Test:
  `test_a_menu_that_didnt_open_is_tried_again_on_the_redrawn_message` (test_whatsapp_page). **Not tried live.**

### F137 — "Close the chat" refused: "a WhatsApp window is open; close it first" · fixed 2026-11-23
- **Seen:** 15:53:30 `RAN whatsapp.close failed: a WhatsApp window is open; close it first`, one minute after the
  delete + resend.
- **Likely cause (confirm live with `--test-probe`):** `closeChat` refuses whenever `openWindow()` sees a visible
  dialog (`extension/jarvis-whatsapp/content.js:333-353`). Something from the delete flow seems to stay on the page
  (the "Delete for everyone" window, its "OK" step, or a popup layer WhatsApp keeps after it); F3 was the same
  kind of false "window is open". The error doesn't say which window, so the owner can't check.
- **Planned fix:** when the window is one Jarvis's own flow leaves (a delete/edit window with a Cancel button), close
  it with its Cancel (`cancelDialog`, never Escape) and then close the chat; otherwise name the window's button
  words in the error. Also make delete_own check that its window is gone before it answers.
- **Files:** `extension/jarvis-whatsapp/content.js`, `sending.js`. **Test:** fake page with a leftover delete window.
- **What changed:** `closeChat` first closes a leftover menu and select mode, then a visible window with its own
  Cancel button; a window with no Cancel is named in the error ("its buttons: …"); never Escape on a window.
  delete_own and edit_own wait for their window to go (else Cancel it) before answering. Tests:
  `test_a_window_left_by_a_delete_is_cancelled_before_the_chat_closes`, the F3 test now checks the named buttons.
  **Not tried live** (which window was really on the page at 15:53 is unknown: the new error names it).

### F138 — After the chat close failed, "switch to workspace 1" was never run · fixed 2026-11-23
- **Seen:** 15:53:30, same request. Claude asked for both steps (`tools: ["whatsapp", "workspace"]`), but no
  `workspace.go` ran; the reply was "I haven't switched to Workspace 1 either. Shall I close WhatsApp itself and then
  switch?" (closing WhatsApp was never asked).
- **Cause (from the code):** F19's rule in `run_tool` (`services/brain_turn.py:226`): after any failed step every
  later step answers "NOT DONE", even a step that doesn't depend on it. Right for "close the chat and then close
  WhatsApp" (F19), wrong for a workspace switch, which changes nothing and needs nothing from the chat.
- **Planned fix (owner to choose):** a failed step still stops later steps that change things, but a view-only
  step (`workspace.go`, focus, the risk class "view" in the gate) still runs. The `whatsapp` tool text also says:
  when the chat close fails, don't offer to close WhatsApp unless asked.
- **What changed:** `run_tool` lets a step run after a failure when every action it makes has risk "view"
  (`_view_only`); WhatsApp, screen-agent and escalation steps never count. The `whatsapp` tool says: if op close
  fails, say so; never offer to close WhatsApp unless asked. Test:
  `test_a_view_only_step_still_runs_after_a_failed_step` (test_conversation).
- **Files:** `jarvis/services/brain_turn.py`, `jarvis/brain/claude/tools.py`. **Test:** a failing step followed by
  a workspace step: the workspace step runs; a failing step followed by a change step: still stopped.

### F139 — The first send right after WhatsApp opened said "I can't find that group (was it renamed?)" · fixed 2026-11-23
- **Seen:** 15:49:04 WhatsApp opened; 15:50:23 `whatsapp.send failed: I can't find that group in WhatsApp (was it
  renamed?)`; 15:51:09 a send to the same group ("Photographers and editors core team", `whatsapp.toml`) worked.
- **Likely cause (confirm live):** `openChat` (`content.js:311`) types the name in WhatsApp's search and waits 4 s
  for the row. A minute after WhatsApp Web loads, its chat list and search are often still syncing, so the row
  came late. The message wrongly suggests a rename.
- **Planned fix:** wait longer (and search a second time) when WhatsApp loaded in the last few minutes; say
  "WhatsApp is still loading its chats" instead of "renamed".
- **Files:** `extension/jarvis-whatsapp/content.js`.
- **What changed:** `openChat` clears and types the search again and waits 8 s more before giving up; the error
  says "it may still be loading its chats, or it was renamed". Covered by the fake-page open/send tests.
  **Not tried live.**

### F140 — A spoken name is spelled the way speech heard it ("Hush", then "Rahool" instead of "Rahul") · fixed 2026-11-23
- **Seen:** the dictated message addressed "Hush"; the correction was heard as "It's Rahool. Not H-U-S-H." and
  "Rahool" went into the group. The owner meant Rahul.
- **Cause:** speech gets no help with the names of people in the owner's groups (the keyterms hold group names,
  `services/whatsapp.py:309 group_keyterms`), and nothing checks a name in a message against the group's members.
- **Planned fix:** comes with tagging (F142): a name to tag is matched against the group's member list (close
  spellings allowed, read back before sending); member names the owner uses often join the speech keyterms.
- **What changed:** a tagged name is picked from WhatsApp's own members list, so it is spelled as WhatsApp has
  it (F142); the names of the people in the last check join the speech keyterms after the group names (at most
  30, no phone numbers; `services/whatsapp.py group_keyterms`). A name only in the text is still as heard.
  Test: `test_people_from_the_last_check_help_speech_hear_their_names` (test_whatsapp_modes).

### F141 — New: edit your own WhatsApp message · fixed 2026-11-23 (feature, the owner asked 2026-11-23)
- **What the owner wants:** "edit the last message, it's Rahul not Hush" edits the message in place, the way
  WhatsApp's own Edit does, instead of deleting and re-sending (F135).
- **How it would work:** the `whatsapp` tool gets op edit (group, text = the new words or the change asked for). The
  daemon finds the owner's own last message there (as delete does), Jarvis reads back "change '…Hush…' to
  '…Rahul…'?" and on yes the extension opens that message's menu (F136) -> Edit -> replaces the text in the edit
  box -> checks the box -> saves -> checks the bubble now shows the new words and "Edited". A new gate action
  `whatsapp.edit` (risk class like send; undo = edit back to the old words while still allowed). WhatsApp allows
  edits only for about 15 minutes: after that Jarvis says so and asks whether to delete and re-send.
- **Confirm live first:** the Edit menu item's words (English + Hindi) and how the edit box is drawn (`--test-probe`).
- **Files:** `extension/jarvis-whatsapp/sending.js` (edit), `selectors.js` (`menuEdit` words), `content.js`,
  `jarvis/whatsapp/channel.py` (command list), `actions/whatsapp.py`, `services/whatsapp_direct.py`,
  `brain/claude/tools.py`, `docs/subsystems/whatsapp.md` §6, tests, `usertests/`.
- **What changed:** op edit (old -> new words, or text = the whole new message) -> `whatsapp_direct.edit_last`
  finds your newest message there, checks the 15 minutes, works out the new words (whole words, any capitals) and
  submits `whatsapp.edit` (floor: read back "change your message in X from … to …", asked; undo = edit back).
  The extension's `edit_own` (new `editing.js`, with delete_own moved there) opens the message's menu -> Edit,
  replaces the words, reads them back, saves, and checks the bubble. Usertest: `--test-edit "TEXT"`. Tests: 2
  fake-page, 3 in test_whatsapp_modes. **Not tried live:** WhatsApp's real Edit item and edit window were built
  from the fake page; check with `python usertests/whatsapp.py --test-probe` and `--test-edit` first.

### F142 — New: tag a person (@Rahul) and everyone (@all) in a WhatsApp message · fixed 2026-11-23 (feature, the owner asked 2026-11-23)
- **What the owner wants:** "tag Rahul and say …" sends the message with a real WhatsApp mention of Rahul (the blue
  @Rahul that notifies him), the way WhatsApp tags people. "Tag everyone" / "@all" uses WhatsApp's own @all in
  groups where the owner (an admin) has it; in a group without @all it simply types the words "@all" and then the
  message.
- **How it would work:** the send gets the people to tag (from the owner's words, e.g. a `tag` list on op send).
  In the text box the extension types "@", then the name, waits for WhatsApp's member list, and picks the row whose
  name matches (never a guess: no match or two matches -> Jarvis asks which); then types the rest. For everyone it
  picks WhatsApp's "@all"/"Everyone" row when offered, else leaves "@all" as plain text. The read-back says who is
  tagged ("tagging Rahul: …"). The text check before Send must accept the mention chip, which reads as "@Rahul".
- **Confirm live first:** how WhatsApp Web draws the mention list and the @all row in the owner's groups, and that
  a typed "@name" via the extension's typing opens the list (typing text alone does not make a real mention).
- **Files:** `extension/jarvis-whatsapp/sending.js` (typing with mentions), `selectors.js`, `actions/whatsapp.py`,
  `services/whatsapp_compose.py` / `whatsapp_direct.py`, `brain/claude/tools.py`, `docs/subsystems/whatsapp.md`,
  tests, `usertests/`.
- **What changed:** op send takes `tag` ("Rahul, Riya" or all); `whatsapp.send` carries `tags` and the read-back
  says "tagging Rahul". The extension types "@name" for each, picks the one row from WhatsApp's members list
  (same name, then a whole word of the name, then the start: "Rahul" -> Rahul Kumar, not Rahulika); none or two
  -> the box is cleared, nothing sent, and the names are given to ask about. "all" picks WhatsApp's @all row,
  else the words "@all" stay as plain text. The text check and the sent check include the mentions; SENT keeps
  the shown text so a later delete or edit finds it. Usertest: `--test-dry "TEXT" --tag NAME`. Tests: 3
  fake-page, 2 in test_whatsapp_modes. **Not tried live:** how WhatsApp Web draws its members list and @all row
  must be checked in a real group; mentions are not kept when a tagged message is edited (retyped as words).

### F144 — "Tag everyone" typed "@all" but never clicked WhatsApp's @all row; the send said done · fixed 2026-11-23
- **Seen:** 17:28:29 "Just do a all tag in CQT group and ask everyone to join the meet." -> `whatsapp.send` with
  `tags` (audit), 17:28:43 "sent 20 characters (sent)"; Claude: "I've sent an all-tag". The owner: the message
  began with the words "@all", but WhatsApp's @all option on the screen was never clicked, so nobody was tagged.
- **Cause (from the code, F142's first version):** the people list's rows were looked for only with the roles
  option/listitem/button/row and only inside the open chat, and a row without a `title` was named by its whole
  text ("@all Notify everyone …" never equals "all"). Finding no row, the code took it as "this group has no @all"
  and left the plain words, silently.
- **What changed:** `typeMentions` (`sending.js`) types "@" first and waits for the list (anything clickable that
  appeared on the page, any of several marks, not only inside the chat): no list = nothing sent and the box
  emptied. Then it types the name and CLICKS the row (pointer moves on, down, up, click); the @all row is found by
  its words ("all", "everyone", Hindi). A row still there after the click = "it didn't take", nothing sent. Only
  when the list shows but has no @all row do the words "@all" stay, and the answer says so: "This group has no @all
  for you, so "@all" went as plain words" (`plain_tags`); the log counts the mentions picked. Extension 0.1.43.
- **Tests:** `test_tag_all_uses_whatsapps_all_or_plain_words` now checks a real @all chip on a fake list built like
  the real one (no roles, no titles, outside the chat, two lines); `test_no_list_or_a_click_that_does_not_take_sends_
  nothing`; `test_an_all_tag_left_as_plain_words_is_said_never_passed_off_as_done`. **Not tried live:** reload the
  extension (`python usertests/whatsapp.py --test-reload`) and restart Jarvis, then try "tag everyone" in a group.
  If it now says "didn't show its list" or "didn't take", the error tells which step to fix.

### F143 — "Open anti-gravity ide": Jarvis asked "Did you say …?", the owner said yes, and nothing happened · fixed 2026-11-23
- **Seen:** 16:49:21 heard 'open anti-gravity ide' (cloud only, conf 0.751, marked unsure) -> Jarvis said "Did you
  say: open anti-gravity ide?"; 16:49:28 "Yes" -> `control yes` -> "There's nothing waiting for an answer."
- **Cause (from the code):** `respond()` only spoke "Did you say: …?" (`services/conversation.py`, the unsure
  branch and `_unclear_words`); nothing remembered the question, and a yes looks only at the gate's questions and
  the brain's own question (`controls.answer`).
- **What changed:** `conv.ask_heard(text)` speaks the question and remembers the words (`conv.unsure_heard`); a
  yes within 60 s runs them as if heard clearly, a no says "Okay, I won't.", and anything else said meanwhile
  forgets them. Files: `jarvis/services/conversation.py`, `jarvis/services/controls.py`. Tests:
  `test_a_yes_to_did_you_say_runs_the_words_that_were_asked_about`, `test_did_you_say_then_yes_runs_the_request`
  (test_conversation). **Not tried live.**

## FROM THE OWNER 2026-11-22

### F116 — The hand-gesture pointer wobbles · fixed 2026-11-22
- **Seen:** the owner: "my mouse cursor is wobbling"; asked for better smoothness with no wobble.
- **Cause (from the code, then measured):** the pointer followed the index fingertip (the noisiest landmark, and it
  moves when pinching), moved only at the camera's 30 frames a second on a 120 Hz screen (the webcam can't do more),
  a hard 2 px dead-zone turned slow moves into stop-then-jump, and frames were timed by processing, not capture.
- **What changed:** D154, `services/gesture/motion.py` (Glide): palm anchor, capture times, 2-D One Euro, a soft
  dead-zone, and a 120 Hz glide thread with a critically damped spring; tuned on `usertests/gesture_bench.py`.
  Rest jitter 3.1 -> 0.6 px, wobble 2.9 -> 0.7, overshoot 5.5 -> 2.3 px (simulated hands). Kayra's motion stays as
  `motion = "kayra"`. Also found: a pointer disabled during a question would not catch up afterwards (fixed in the
  glide before release). Tests: 9 new in test_gesture.py. **Not yet felt live** (needs the camera and you).

### F117 — "Close WhatsApp and open my mail …" closed only the open chat, not WhatsApp · fixed 2026-11-22
- **Seen:** 2026-11-22 01:51:39 "Close WhatsApp and open my mail on my work profile and check out if there is
  something." -> agent; 01:51:41 `ALLOW whatsapp.close (claude)` / `RAN whatsapp.close done: ok`. The chat closed;
  the WhatsApp window stayed open.
- **Cause (from the code):** Claude picked the `whatsapp` tool's `op close`, which is `whatsapp.close` = "Close the
  open WhatsApp chat" (`actions/whatsapp.py:324`). Closing the app is `apps op close name=whatsapp` -> `app.close`.
  The `whatsapp` tool's text (`brain/claude/tools.py`) says "op close = close the chat that is open" without saying
  WhatsApp stays open, and ends with "Never use screen, keyboard, mouse or run_action for WhatsApp", which reads as
  "for anything WhatsApp, use this tool". The hint "For a web app installed as an app (WhatsApp), use apps" is only
  in the `browser` tool's text.
- **Planned fix:** `whatsapp` tool: "op close = close only the open CHAT; WhatsApp stays open. To close WhatsApp
  itself ('close WhatsApp', 'quit WhatsApp') use apps op close, name whatsapp." Same pointer in the `apps` tool.
- **Files:** `jarvis/brain/claude/tools.py`.
- **Test:** the tool texts keep that wording; `usertests/brain.py` line for "close WhatsApp and open …".
- **What changed:** the `whatsapp` tool says op close closes only the CHAT and that closing WhatsApp itself is
  `apps op close name whatsapp`; the `apps` tool says "Close WhatsApp" = op close, name whatsapp. Test:
  `test_claude_is_told_whatsapps_op_close_closes_only_the_chat` (test_whatsapp_safety). **Not tried live.**

### F118 — An empty `about:blank` tab is left next to Jarvis's Gmail tab (F94 seen again) · fixed 2026-11-22
- **Seen:** 2026-11-22 01:51:43 (same request as F117): `web.page` -> "Chrome gave no tab id for the new tab in
  Profile 1; trying once more". The retry opened Gmail; the first try's `about:blank` tab stayed. Checked live
  (read only, `obu.user_tabs('Profile 1')`): tab 1087559686 `about:blank` with NO tab group (opened 01:51:43), tab
  1087559699 Gmail in group `jarvis`.
- **Cause (from OBU's code):** `createTab` (`background.js:348`) makes an `about:blank` tab, then puts it in the
  session group, then the CLI navigates. When a step fails, the reply has no id and the tab may never have joined
  the group. F94's cleanup in `obu.open_tab` (`browser/obu.py:205`) looks only at `session_tabs` (the jarvis group),
  so it never sees that tab.
- **Planned fix:** in `open_tab`, note every tab id (`user_tabs`) before the first try. When a try gives no tab id,
  look for a NEW `about:blank` tab not in that list; if found, `claim-tab --tab-id` it into the session and
  `navigate` it to the url instead of opening another tab. Only an `about:blank` tab that appeared during this call
  is touched, never the owner's tabs. Retry only when no such tab is found.
- **Files:** `jarvis/browser/obu.py`.
- **Test:** a fake OBU where `open-tab` answers with no id and `user-tabs` shows a new ungrouped `about:blank`: it is
  claimed and navigated, no second tab is opened.
- **What changed:** `obu.open_tab` notes every tab of the profile (`user_tabs`) before opening. When createTab gives
  no id and an `about:blank` tab appeared during the call, that tab is claimed into the session and sent to the url
  instead of opening a second one; tabs that were there before (the owner's blank tabs too) are never touched.
  Test: `test_a_stray_blank_tab_outside_the_jarvis_group_is_taken_instead_of_opening_another` (test_browser).

### F119 — Chrome's "started debugging this browser" bar flashes on every Jarvis browser command · fixed 2026-11-22
- **Seen:** the owner, 2026-11-22: the debugging bar pops up every time the extension starts using the browser, on
  screen, every time; the owner finds it irritating.
- **Cause:** Chrome itself draws the bar whenever an extension attaches its debugger, and no extension can hide it.
  OBU attaches on every page command (`background.js:550` `chrome.debugger.attach`), opening a page included (the url
  is loaded with `Page.navigate`). F75/F76/F93 only detach at the end of the turn (`turn-ended`), so the bar no
  longer stays but appears and disappears with every command.
- **Planned fix:** Chrome's own switch `--silent-debugger-extension-api` in `~/.config/chrome-flags.conf` (the
  `google-chrome-stable` launcher reads it; Jarvis launches Chrome through it), then quit Chrome fully and start it
  again. This reverses F75's "no Chrome setting is changed": record a D-number in decisions.md. Cost: Chrome no
  longer warns when ANY extension uses the debugger, so `jarvis doctor` should show whether the flag is on and list
  every installed extension with the `debugger` permission. The flag is the owner's machine setting: add it only
  with the owner's OK.
- **Files:** `~/.config/chrome-flags.conf` (owner), `jarvis/cli.py` / doctor checks, `docs/overview/decisions.md`.
- **Test:** doctor reads the flag from the flags file and lists debugger extensions (fake profile folder); live: open
  the mail, no bar.
- **What changed (D155):** `jarvis doctor` has a check "Chrome debugger bar hidden": off (WARN) until
  `--silent-debugger-extension-api` is a line in `~/.config/chrome-flags.conf`; when on, it lists every extension
  whose manifest asks for `debugger`. **The flag itself is left to the owner** (it silences the warning for every
  extension): add the line, quit Chrome fully, start it again. Test:
  `test_the_doctor_reads_the_silent_debugger_flag_and_lists_debugger_extensions` (test_browser).

### F120 — Hindi replies are spoken by the English voice; the owner wants Hindi speech with English-letter captions · fixed 2026-11-22
- **Seen:** the owner, 2026-11-22: when the reply text is Hindi, speaking "crashes" (breaks up), often. The log has no
  TTS error, no traceback and not one Devanagari line, so it is not a crash of the model: it is wrong input.
- **Cause (from the code):** Supertonic 3 speaks Hindi, and `tts/supertonic.language_of` picks `lang="hi"` only when
  the text has Devanagari letters. But speech-to-text turns Hindi into Hinglish in English letters (`stt/whisper.roman`,
  D146: "तुम ही हो" -> "tum hi ho"), so the brain answers in Hinglish too ("theek hai, WhatsApp khol diya"). That has
  no Devanagari, so it goes to the English voice, which reads "khol diya" as English words: garbled speech. Also the
  language is chosen per whole clause: one Devanagari letter makes the English words in it Hindi too.
- **What the owner wants:** (1) Hindi replies are SPOKEN in Hindi (the Hindi voice); (2) the text typed live on the
  screen (the captions, `services/speaking.py` publishes `caption` at lines 34, 42, 73, and the `answer` text) stays
  in English letters (Hinglish), never Devanagari; (3) no extra wait and no extra resources on the voice path: all
  conversion runs in the background, clause by clause, while the previous clause is playing.
  *Owner to confirm:* "English" on screen = English letters (Hinglish, "theek hai"), not a translation into English.
- **Planned fix (keep Supertonic 3: lightest that speaks both with one voice, ~66M on the CPU; no new model):**
  1. The brain's voice replies write Hindi words in Devanagari and English words (app names, "WhatsApp", "mail") in
     English letters (one line in the Claude / Groq / LM Studio system prompts). One reply stream, no second call.
  2. Captions and the `answer` text go through `whisper.roman` (Devanagari -> Hinglish) before they are published,
     so the screen always shows English letters. `roman` is a plain table lookup (well under 1 ms a clause).
  3. The streamer picks the language per piece, not per clause: a clause is split into Devanagari runs (`hi`) and
     English runs (`en`), each rendered in the synth worker thread (D59) and joined, so "Done. अब mail खोल रहा हूँ"
     says "mail" in English. Rendering stays one clause ahead of playback, as now.
  4. Fallback when a reply still arrives in Hinglish (a rule's fixed reply, a learned answer): a small new
     Hinglish -> Devanagari word table, next to the existing Hindi word list in `brain/fastpath/hinglish.py`,
     turns known Hinglish words into Devanagari for speech only;
     unknown words stay English. Never guessed for ambiguous words ("main", "kar" only next to other Hindi words).
  5. The fixed phrases and the disk cache keep working: the cache key is the spoken text, so the Hindi form is
     cached on its own; `CACHE_VERSION` bumped.
- **Files:** `jarvis/tts/streamer.py`, `jarvis/tts/supertonic.py`, `jarvis/services/speaking.py`,
  `jarvis/brain/claude/` and `jarvis/brain/chat_api.py` prompts, `jarvis/brain/fastpath/hinglish.py`; D-number in
  `docs/overview/decisions.md`; `docs/subsystems/tts.md`.
- **Test:** a reply "ठीक है, WhatsApp खोल दिया" is published as "theek hai, WhatsApp khol diya" and synthesised as
  a `hi` piece plus an `en` piece ("WhatsApp"); a Hinglish rule reply is spoken with `lang="hi"`; first-audio time
  unchanged (record it, AGENTS.md §6). Live: `python usertests/tts.py` with a Hindi line.
- **What changed (D156):** (1) the brain's prompt (`brain/claude/agent.py`, shared by Groq / LM Studio) answers Hindi in
  Devanagari with English words in English letters (replaces "always answer in English"); (2) new `tts/hindi.py`:
  `for_speech` turns known Hinglish words into Devanagari for the voice only, `pieces` cuts a clause into Hindi /
  English parts; `Voice._render` renders each part in its language and joins them (40 ms gap); `language_of` is
  gone; `CACHE_VERSION` 5; (3) `speaking.shown` romanises every caption, the saved reply and the Chat page answer.
  **Timing (measured, steps 4):** English clause ~200 ms (unchanged); mixed Hindi/English clause ~560 ms (one
  Supertonic call per part, ~180 ms fixed cost each) against ~280 ms in one call; only the first clause of a mixed
  reply starts later, the rest render while the one before plays. Tests: 4 new in test_tts.py, the prompt test in
  test_hearing.py. **Not heard live:** `python usertests/tts.py` with a Hindi line.

### F121 — "Paste the text on my clipboard into <group> and send it" opens the group and sends nothing · fixed 2026-11-22
- **Seen:** 2026-11-22 20:10:14 "JARVIS OPEN MY WHATSAPP AND PASTE THE TEXT PICTURES ON MY CLIPBOARD INTO CREATIVE
  CORE TEAM ROOP AND SEND IT" (STT: "text present" -> "TEXT PICTURES", "group" -> "ROOP") -> agent;
  `whatsapp.open` ran, no send. Reply: "I can't send pictures from your clipboard … I can only send typed text.
  You'll need to paste and send them yourself." 32 s.
- **Cause (from the code):** (1) no brain tool reads the clipboard: `keymouse.clipboard()` (`hands/keymouse.py:140`)
  exists but only `clipboard.copy` / `screen copy_text` (writes) are exposed; (2) the `whatsapp` tool's op send says
  "text: their words only, never yours" (`brain/claude/tools.py:112`), so clipboard text has no allowed path;
  (3) screen/keyboard for WhatsApp are forbidden by design, so Ctrl+V isn't a fallback; (4) `whatsapp.send`
  (`actions/whatsapp.py:202`) is text only: an image on the clipboard can't be sent; (5) no fast-path rule for
  "send / paste my clipboard to <group>", so it always waits for Claude.
- **Planned fix:** `whatsapp.send` takes `from_clipboard: true`: the text is read with `keymouse.clipboard()` when
  the action is built (before the read-back), so the confirmation / countdown reads the real text and the yes token
  is bound to it; empty clipboard or an image -> "your clipboard has no text" (say unavailable, never guess). The
  `whatsapp` tool gets `from_clipboard` and its text says "the user's words, or their clipboard when they say so".
  A fast-path rule in `fastpath/rules.py` for "send/paste (the text on) my clipboard (in|to|into) <group>" (and
  "… and send it"), with "roop/grup" tolerated as "group". Images on the clipboard: out of scope here (needs an
  extension change); say so clearly.
- **Files:** `jarvis/actions/whatsapp.py`, `jarvis/brain/claude/tools.py`, `jarvis/brain/fastpath/rules.py`,
  `docs/subsystems/safety.md` (the read-back covers clipboard text).
- **Test:** with a fake clipboard "Meet at 6", "send my clipboard to Example group" builds a `whatsapp.send` whose
  read-back says "Meet at 6"; empty clipboard -> refused with "no text"; the clipboard changing after the read-back
  doesn't change what is sent. Live: `python usertests/whatsapp.py` on the test chat.
- **What changed:** Claude's `whatsapp` op send takes `from_clipboard`; `whatsapp_direct.direct` reads the clipboard
  when the send is built, sends it unchanged (no polish), so the read-back and its yes carry exactly that text. An
  empty clipboard or an image: "your clipboard has no text (an image can't be sent yet)". No fast-path rule: WhatsApp
  sends stay a Claude-only feature by design (services/whatsapp.py). Images: still not possible (extension sends text
  only). Tests: `test_the_text_on_the_clipboard_is_sent_as_it_is`, `test_an_empty_clipboard_is_said_and_nothing_is_sent`
  (test_whatsapp_reply). **Not tried live.**

### F122 — "Read the Meet chat box" reads half of it and says the rest is cut off · fixed 2026-11-22
- **Seen:** 2026-11-22 19:50:08 "check out my chat box … just read it out" -> `screen.read` (1.2 s) -> "The text
  is cut off and partly jumbled". 19:52:06 "read … both of the paragraphs" -> `screen.copy_text` + `screen.read`
  -> again "the text is still cut off"; the second paragraph stopped mid-sentence.
- **Cause (from the code):** (1) `screen.read` hard-stops at `SPOKEN_WORDS = 80` (`actions/screen.py:22`) and adds
  "… and more."; Claude gets only those 80 words, and they are words of the WHOLE Chrome window (tabs, Meet buttons,
  names, then the chat), so the chat itself gets maybe 50 of them. (2) Tesseract runs with `--psm 11` (sparse
  text, `hands/screen.py:100`), which breaks a chat panel's wrapped lines apart; `lines()` re-sorts by y then x, so
  lines of the video area and the chat side panel interleave -> "jumbled". (3) `screen.copy_text` puts all the text
  on the clipboard but only returns "Copied N lines."; Claude can't read the clipboard (F121), so the retry gained
  nothing. (4) The Meet tab is Chrome: the chat is real page text, but `browser op read` reads only tabs Jarvis
  opened (`actions/browser.py:203`) and `web.call` has no chat op, so OCR was the only route.
- **Planned fix (best first):** a `web.call` op `chat` that reads the Meet chat panel's messages from the page
  (sender, time, full text; opens the panel if closed) through the extension, as untrusted data: exact text, no
  OCR. Then for every other app: `screen.read` returns the full text to Claude (keep the 80-word limit only for
  what is spoken when no brain is involved), a `what=region`/`focus` option or column split so a side panel is read
  as one block (group words by Tesseract's `block_num` before sorting, and try `--psm 3`/`4` for paragraphs), and
  the `screen` tool text: "for a Meet/Zoom chat use web op call chat, not OCR".
- **Files:** `jarvis/browser/skills.py` + `jarvis/actions/web_skills.py` (chat op), `jarvis/actions/screen.py`,
  `jarvis/hands/screen.py`, `jarvis/brain/claude/tools.py`.
- **Test:** `web.call chat` on a saved Meet chat page returns both messages whole; `screen.read` of a 300-word
  window gives Claude all 300 words; `lines()` with a two-column fixture keeps the right column's paragraph
  together. Live: in a Meet, "read the chat box" reads every message.
- **What changed:** (1) new `web.call_chat` (risk view): reads the call's chat panel text from the page
  (`skills.CHAT_SCRIPT`: Meet's `data-message-id` messages, or the element labelled as the chat), opening the panel
  with its "Chat with everyone" button when closed; the brain gets it as untrusted data (`web op call action chat`).
  (2) `screen.read full=true` (what the screen tool now asks): up to 1500 words, one line per line, read with
  `--psm 3` in Tesseract's reading order so a side panel stays one block; the spoken rule keeps 80 words. (3) The
  screen tool text points a call's chat to the web tool. Tests: 3 in test_web_skills.py, 3 in test_screen.py.
  **Not tried live** (needs a Meet with a chat; Meet's page layout can change: if the chat isn't found, the error
  says so and screen OCR still works).

### F123 — A Hindi question loses to the English-only engine when its one word is a command · fixed 2026-11-22
- **Seen:** 2026-11-22 22:47:08 "battery kitni hai?": Groq heard "batari kitani hai?" (language Hindi), AssemblyAI
  heard "battery"; the referee took "battery" ("only the cloud's words are a known command").
- **Cause:** `whisper.choose_groq_first` checked "is only the cloud's text a rule" before looking at Groq's language.
- **What changed:** when Groq says the speech was Hindi, Groq wins (AssemblyAI knows only English). Test:
  `test_hindi_heard_by_groq_wins_even_over_a_known_command` (test_hearing).

### F124 — A slow Groq drops a Hindi sentence for the cloud's broken English · fixed 2026-11-22
- **Seen:** 2026-11-21 20:39:35 "In ZCs TeamHeads group send Maths ki class kal subah hai" (9.8 s): Groq
  answered after 1.5 s, so the cloud's "in zc team group send a maths" (0.72) was used and Jarvis asked what to send.
- **Cause:** with the cloud's text in hand Groq was waited for 1.5 s at most (F85), however unsure the cloud was.
- **What changed:** `stt/listen.py`: 3 s when the cloud's confidence is below 0.8 (Hindi it can't hear scores low),
  1.5 s otherwise. Test: `test_groq_is_waited_for_longer_when_the_cloud_is_unsure` (test_hearing).

### F125 — Hindi in English letters is misspelled ("kitani", "batari") · fixed 2026-11-22
- **Seen:** 22:47:08 Groq's "बैटरी कितनी है" became "batari kitani hai"; the owner: song names typed wrong.
- **Cause:** `whisper.roman` dropped only a word's last unspoken "a", not the one inside a word.
- **What changed:** `roman` drops the "a" between a vowel and a consonant with its own vowel ("kitni", "karna",
  "tu shayar hai main teri shayri"); the first syllable keeps it. Test:
  `test_the_unspoken_a_inside_a_hindi_word_is_dropped` (test_hearing).

### F126 — Hindi song names are said in an English accent; replies needn't be Hindi · fixed 2026-11-22
- **Seen:** the owner, 2026-11-22: replies in English are fine, but a Hindi song name ("तू शायर है मैं तेरी
  शायरी", "Saiyaara") must be spoken in Hindi and written in English letters.
- **Cause:** D156 made the brain answer in Hindi; the voice knew only common Hindi words, not song names.
- **What changed (D157):** the brain answers in English and writes the Hindi words it quotes in Devanagari (tool
  arguments in English letters); `tts/hindi.py` also knows words common in song names and the Hindi words the user
  just said (`whisper.HEARD`, filled from Groq's Devanagari, memory only); a single 4+ letter song/heard word is
  spoken in Hindi. Tests: 2 in test_tts.py, the prompt test in test_hearing.py. **Not heard live.**

### F127 — A Hindi song could be searched in Devanagari · fixed 2026-11-22
- **Seen:** the owner wants searches typed in English letters ("Tu Shayar Hai Main Teri Shayari").
- **What changed:** `web.search` romanises the query (`whisper.roman`). Test: in
  `test_in_youtube_search_uses_the_youtube_tab_in_front` (test_screen_agent).

### F128 — WhatsApp summaries translate Hindi messages, so they are never read out in Hindi · fixed 2026-11-22
- **Seen:** the owner: when a check finds Hindi chats, say those Hindi words in Hindi.
- **Cause:** the sorting prompt asked for summaries "in short, plain English" only.
- **What changed:** the summary stays English but quotes a Hindi or Hinglish message's key words as said, in
  Devanagari (Hindi voice; English letters on screen). Test:
  `test_hindi_messages_are_quoted_as_said_so_they_are_read_out_in_hindi` (test_whatsapp_flows). **Not tried live.**

### F129 — A Hindi song name is heard as English words, so it is said in an English accent · fixed 2026-11-22
- **Seen:** 2026-11-22 23:24:11 "play tu hi aashiqui song on YouTube Music": Groq (language Urdu) wrote "Play To He
  Is Aashiq's Song …"; AssemblyAI "play tuhi ashiki song …". F123 made Groq win; Claude searched and quoted "To He
  Is Aashiq's Song", plain English, so the voice could only say it in English. Also: Claude called `web op result`
  -> "unknown action web.result".
- **Cause:** asked for Roman letters (the prompt's example), Whisper turns Hindi names into English look-alikes. The
  transcript merge (`whisper.merge`) never worked: its model `llama-3.1-8b-instant` is gone from Groq (404).
- **What changed:** a Hindi / Urdu turn also asks Groq for the same recording as Hindi, in the background
  (`whisper.HINDI_TASK`); before Claude answers, `brain_turn.think` waits up to 1.2 s for it and gives Claude the
  Devanagari as a note ("use it for song names; search in English letters; quote in Devanagari"); its words also go
  to the voice (`whisper.HEARD`). Merge model -> `openai/gpt-oss-20b`, and a refused merge is logged. A merge of
  Hindi turns with AssemblyAI was tried on 5 real turns and dropped (it threw away Hindi words 3 times). `web op
  result` -> `browser.result`. The log now says which parts were spoken in Hindi ("spoken in parts: hi:… | en:…").
  Tests: 2 in test_hearing.py, 1 in test_web_skills.py. **Not tried live.**

### F130 — A WhatsApp check on a hidden workspace stalls until the owner looks at WhatsApp · fixed 2026-11-23
- **Seen:** 2026-11-22 23:57:57 "check the latest update in Design Team group" with WhatsApp on a workspace the
  owner wasn't on: `check finished (1 groups, 77 s)`, ending the moment the owner switched to it. At 23:54:43 the same
  check took 12 s: `app.open` had brought WhatsApp to the front first.
- **Cause (measured 2026-11-23, WhatsApp hidden on workspace 5):** Chrome gives a window on a hidden workspace no
  animation frames (0 a second, with or without Hyprland's `render_unfocused`, at 15 or 60 fps), so WhatsApp draws
  no new chat rows when the list is scrolled. Every check first scanned the whole chat list for unread counts: the
  list is 28,793 px for a 679 px view, so 53 steps, and all 53 waits (1.5 s each) ran out = 80 s, seeing only the 20
  rows drawn at the top. A one-group check did the same full scan for one count. Tried and dropped: keeping the
  window drawn (`render_unfocused`), firing the scroll event by hand, the Unread filter (140 chats), one search per
  group (27 s, 5 of 11 found).
- **What changed:** extension `unread` (manifest 0.1.41) answers `{groups, partial}`: with `only` (one group) it
  reads that group's row from the drawn rows, or with one search; otherwise it scans the list when the page gets
  frames, and when it gets none (hidden) it reads only the drawn rows (the most recent chats) and says `partial`.
  `services/whatsapp.py`: a one-group summary asks `only`; a partial check says "WhatsApp is on another workspace,
  so I only checked your most recent chats." The probe reports `frames_per_s`. Also found: after an extension
  reload the worker re-injected its scripts without `people.js` ("whoAmI is not defined" until WhatsApp was
  reloaded); it now injects exactly manifest.json's list. **Live, WhatsApp hidden:** Design Team check 82 s ->
  2.1 s; full dry check 80 s -> 0.26 s. Tests: 2 in test_whatsapp_flows.py, the page test in test_whatsapp_page.py.
- **Still limited while hidden:** a group with more new messages than WhatsApp has drawn can't scroll up for the
  older ones either (the read stops after one 2.5 s wait and sorts what is drawn).

### F131 — A WhatsApp check right after a Jarvis restart switches the owner to WhatsApp's workspace · fixed 2026-11-23
- **Seen:** 2026-11-23 01:10:00 "check out the last messages in Steering Board" 10 s after Jarvis restarted
  (01:09:50): `RAN app.open (whatsapp)` at 01:10:01, the owner was switched to workspace 5; the extension connected
  at 01:10:16. Same at 00:55:21 after the 00:55:06 restart.
- **Cause:** after a restart the extension needs 15-25 s to connect again. A request in that gap went to
  `channel._open_then_send`, whose opener (`services/whatsapp.open_app`) always ran `app.open`, and opening an app
  that is already running means focusing it (`hands/apps.open_app`), which switches workspace.
- **What changed:** `open_app` does nothing when the WhatsApp window is already open on any workspace
  (`whatsapp_window_open`); the channel then just waits for the extension, now up to 45 s (`OPEN_WAIT_S`, was 30).
  Without a window the app is started as before. Test: `test_an_open_whatsapp_window_is_never_brought_forward`.
  **Live:** restart, then a Design Team check 4 s later: workspace stayed 2, no `app.open`, answered in 9.2 s.

### F132 — "PR Team group" doesn't find Press Relations Core Team · fixed 2026-11-23
- **Seen:** 2026-11-23 01:22:46 "Check out the recent chats of PR Team Group" -> `check finished (0 groups, 0 s)`;
  the owner had to say "Press Relation Core Team" (01:23:06), which worked.
- **Cause:** `community.find_groups` knew whole words, word starts, run-together words (F111) and misheard words,
  but not initials: "pr" fits no word of "Press Relations Core Team".
- **What changed:** `community._unjoin`: a spoken word of 2-4 letters that is the first letters of that many of the
  name's words in a row (and isn't one of its words) counts as those words ("PR" = press relation). Initials that
  fit two groups still get "which one?". Checked on the real groups: "PR team", "PR core team" -> Press Relations,
  "PE team" -> Projects & Events, "all ZC" -> All Zonal Coordinators, "CCT" -> asks. Test:
  `test_a_group_is_found_by_its_initials` (test_whatsapp_addons).

### F133 — "Close claude" and "close everything" never close the Claude desktop app · fixed 2026-11-23
- **Seen:** 2026-11-23 01:57:43 "close claude" -> `app.close failed: it's your Claude session, so I never close it`;
  the close-everything requests at 01:56–01:57 also left the Claude window open.
- **Cause:** F26 (11-20) protected every window of class "anthropic"/"claude" as well as terminals running Claude
  Code (`hands/apps.protected`).
- **What changed:** the owner: "close" for the Claude desktop app means taking it off the screen, while its
  background process keeps running. Its window is now hidden (moved to `special:minimized`, `apps.HIDE_ONLY`), never
  closed or quit, by "close claude", a workspace close or close-everything. Only a terminal running Claude Code stays
  protected; Jarvis's own Claude (the brain) has no window. Test:
  `test_a_claude_code_terminal_is_never_closed_but_the_claude_app_is` (test_hands).

### F134 — "Close everything and shut down" is one countdown per workspace plus one for the shutdown · fixed 2026-11-23
- **Seen:** 2026-11-23 01:56:48 and 01:57:23: Claude listed the windows, then ran `windows.close_workspace` once per
  workspace (a countdown each, ~8 s) and then `power.action` with its own countdown (~40 s of countdowns for 4
  workspaces).
- **What changed (the owner approved the plan):** new `windows.close_all {keep, then}`: one read-back for the whole
  plan ("close 9 windows on 4 workspaces (Chrome ×3, Code …) and then shut down the computer"), every window asked to
  close at once, one wait; an app still open (asking to save) stops the shutdown and is named, never forced; "except
  X" keeps apps. Instant rule for the owner's phrasings; Claude's `apps` tool op close_all. Tests: 4 in test_hands.py.
  **Not run live** (it would close everything); the read-back was checked on the real desktop.

## FOUND IN THE LOGS 2026-11-22 (jarvis.log, turns.jsonl of 11-21; WhatsApp, the call, gestures)

Read: every WARNING / ERROR of 11-21 (no ERROR, no traceback, no crash in the journal; the event-loop stalls over
100 ms were all during share attempts before F92's fix), every turn of 11-21 that failed or went to Claude for a
plain command, and the first turn after the v1.27 restart.

### F110 — "Turn on hand gesture" went to Claude, which said there is no gesture control · fixed 2026-11-22
- **Seen:** 23:37:53 right after the restart into v1.27: "Turn on hand gesture" -> agent; Claude called find_action
  twice and said "I couldn't find a hand gesture control on this system". Gestures never started.
- **Cause:** the control words were fixed phrases, all with "gestures" (plural) or "hand gestures on"; and Claude
  can't switch gestures (a control word on purpose), and find_action found nothing to tell it so.
- **What changed:** `control.match`: any short request (at most 7 words) with "gesture(s)" and an on or off word is
  the switch, off winning when both appear; find_action answers a gesture query with "tell them to say 'turn on
  hand gestures'". Test: `test_any_short_gesture_request_with_on_or_off_is_the_switch` (test_gesture).

### F111 — "Open ZCx TeamHeads Group" didn't find ZCs × Team Heads · fixed 2026-11-22
- **Seen:** 20:33:13 "I couldn't find a group called 'ZCx TeamHeads Group'. Did you mean 'ZCs × Team Heads'?"; the
  owner had to say the name again.
- **Cause:** "TeamHeads" was heard as ONE word, which fits neither "team" nor "head"; and "ZCx" vs "ZCs" is one
  misheard word, allowed only when at least 3 words are said.
- **What changed:** `community._unjoin`: a spoken word that is two of a name's words run together counts as both,
  so the request has 3 words and the one-misheard-word rule finds the only group that fits. Test:
  `test_a_group_name_said_as_one_word_is_still_found` (test_whatsapp_addons).

### F112 — "Open that Canva link in Chrome" from a WhatsApp group was impossible · fixed 2026-11-22
- **Seen:** 20:33:55 / 20:34:37: Claude tried a screen click (denied: WhatsApp is in front, by design) and said "I
  have no way to get the link's address".
- **Cause:** nothing gave Claude the links of a group's messages.
- **What changed:** the extension reads each message's link addresses (`links`, real hrefs; manifest 0.1.39); the
  `whatsapp` tool has op links (group, or the group in focus): today's links, newest first, with sender and time,
  as untrusted data; Claude opens one with the browser tool (through the gate). Without the reloaded extension the
  addresses written in the text are still found. Test: `test_the_links_shared_in_a_group_reach_claude_newest_first`.

### F113 — "Turn off my camera" in Meet: "the call didn't change" · fixed 2026-11-22
- **Seen:** 17:20:49 web.call camera_off failed right after joining.
- **Cause (likely):** the button was looked at once, 0.6 s after the click; just after joining Meet can take longer
  to redraw (or ignore the first click).
- **What changed:** the new button name is waited for (up to 2.5 s); on Meet, if the click changed nothing, Ctrl+E /
  Ctrl+D is pressed once and checked again. Test: `test_a_slow_camera_button_is_waited_for_…` (test_web_skills).
  **Not tried live.**

### F114 — "End the call for everyone" couldn't be done · fixed 2026-11-22
- **Seen:** 17:21:48 "the call can't 'end for everyone'"; the owner had only left.
- **What changed:** web.call op end_all (risk `loss`: asks): press leave, then the host's "End the call for
  everyone"; when there is none, "only the host has it". Rule "end the call for everyone". Test:
  `test_end_the_call_for_everyone_leaves_then_ends_it_and_asks_first`. **Not tried live.**

### F115 — "Reboot my laptop" took 8.6 s through Claude · fixed 2026-11-22
- **Seen:** 19:06:35; "reboot the computer" was a rule, "my laptop" wasn't.
- **What changed:** the power rules accept "my" and "this" ("shut down my laptop", "put my laptop to sleep"). Test:
  `test_admin_rules` (test_system).

## FOUND BY THE TEST SUITE 2026-11-21 (during v1.26 / v1.27)

### F109 — A WhatsApp test fails every night between 23:00 and 08:00 · fixed 2026-11-21
- **Seen:** 23:17 full `uv run pytest`: `test_watch_my_groups_switches_the_real_time_checks_too` failed
  (`realtime_due` False); it passes in the daytime.
- **Cause:** the test turned quiet hours off with a `quiet_hours` key that the code never reads; quiet hours are
  `limits.quiet_from` / `quiet_to` (`whatsapp/community.py in_quiet_hours`). Jarvis itself was right; the test wasn't.
- **What changed:** the test sets `quiet_from` = `quiet_to` ("never quiet"), so it passes at any hour. Test: the same
  test, run at 23:17.

## GMAIL — FOUND 2026-11-21 EVENING (owner's order: at the top; F104 first, the rest later)

From the turns of 12:51–12:56 and 20:57–21:00 (`jarvis.log`, `data/turns.jsonl`) and the owner's report. The mail
features asked for at the same time are listed in [browser.md §11a](../subsystems/browser.md).

### F104 — "Check out all mail section" opens Gmail in a NEW tab instead of the same one · fixed 2026-11-21
- **What changed:** `browser.open` (and so `web.page` and `web.search`) first looks for a Jarvis tab of that profile
  already on the same site (`browser.same_site_tab`: the current tab first, else the newest) and sends it to the new
  address, brought forward ("Opened … in the same tab."); a new tab only when there is none, when `new_tab` is true
  (Claude passes it only when you ask for a new tab) or when a workspace move is asked (F44 needs the new window).
  `web.page` for Gmail waits for the new list, not the old one still drawn after the switch. Claude's browser tool
  says tabs are re-used. Tests: `test_a_jarvis_tab_already_on_the_site_is_reused_instead_of_a_new_tab`,
  `test_check_my_email_twice_reads_the_new_view_in_the_same_tab` (test_browser). Live: example.com then
  example.com/?second in Personal used the same tab (same id). Not tried on Gmail itself yet.
- **Seen:** 20:58:41 `browser.open` (claude) `https://mail.google.com/mail/u/0/#all` in Work: a second Gmail tab next
  to the one "check my email" had just opened (20:58:08 `web.page`). Owner: "why is it opening a new tab? It can
  check out the mails in All Mail on the same tab."
- **Cause (from the code):** `actions/browser._open` always calls `obu.open_tab`; `web.page` (`web_skills._page`)
  and `web.search` call `_open` too, so every Gmail view, every "check my email" and every search makes a new tab.
  Nothing re-uses the Jarvis tab already on that site.
- **Planned fix:** when a Jarvis tab of the same profile is already on the same site (same host), send THAT tab to
  the new address (`obu.navigate`) and bring it forward; open a new tab only when there is none (or the owner says
  "in a new tab"). Applies to `browser.open`, `web.page` and `web.search`.
- **Files:** `jarvis/actions/browser.py`, `jarvis/actions/web_skills.py`, `jarvis/brain/claude/tools.py`.
- **Test:** Gmail inbox open in a Jarvis tab + "check out all mail" -> the same tab goes to `#all`, no new tab; a
  different site still opens a new tab; "in a new tab" opens one.

### F105 — "Open the Coding Club mail" can't open a mail and read it · fixed 2026-11-21
- **What changed:** new action `web.mail {query | n, profile?}` (Claude: web tool op mail). It uses Jarvis's Gmail tab
  (opens the inbox if there is none), finds the newest mail whose sender, subject or preview holds the words (or the
  n-th row), and if none is on screen runs Gmail's own search in the same tab. The mail is opened with a real click
  and Claude gets sender, address, date, subject and the newest message's text (secrets hidden, at most 3000
  characters, wrapped as untrusted data: words in a mail are never orders); `web.page` results are now wrapped too.
  Only the rows you can see count (Gmail keeps hidden earlier lists in the page). No voice rule: Claude reads the
  mail and tells you what it says and asks. Found while testing live: F104's same-tab check failed when that
  profile's Chrome wasn't open yet; now it opens a new tab as before. Tests:
  `test_open_the_jarvis_society_mail_opens_it_in_the_same_tab_and_reads_it`,
  `test_a_mail_not_in_the_list_is_searched_in_gmail_in_the_same_tab`, `test_claude_opens_a_mail_through_the_web_tool`
  (test_browser). Live (Work profile, an already-read mail found by its sender): opened in 0.97 s in the one Jarvis
  tab; subject, date and 748 characters of text read. The Gmail search path is unit-tested only.
- **Seen:** 12:55:15 `browser.click` on the row's whole link text failed ("that element changed since the page was
  read"); 12:55:57 "yes, open it again" -> `browser.result` failed ("can't tell the results apart"). Claude said
  "I can't open and check it". Owner: opening and reading a mail should just happen when asked.
- **Cause:** there is no "open this mail" skill: Claude must read the whole page, pick a row by its long label and
  click it. The 12:55 error came from the pinning check removed later that day (D145) and "open the first result"
  on Gmail rows was F81 (fixed 11-21), but the path is still fragile and nothing reads the opened mail back.
- **Planned fix:** a Gmail skill "open the mail from / about X" (`web.mail`): find the row by sender or subject in
  the list Gmail shows, open it in the same tab, and return sender, date, subject and the body (cleaned of secrets,
  wrapped as untrusted data so words in a mail are never followed). "Read the second one" by number.
- **Files:** `jarvis/browser/skills.py`, `jarvis/actions/web_skills.py`, `jarvis/brain/claude/tools.py`,
  `jarvis/brain/fastpath/web_rules.py`.
- **Test:** a fake Gmail list with a "Coding Club" row: "open the Coding Club mail" opens it in the same tab
  and reads back its sender, subject and body.

### F106 — "Compose a mail" fails: there is no compose skill · fixed 2026-11-21
- **What changed:** `web.mail_compose` opens Gmail's own compose window filled in by URL (`skills.compose_url`), in
  the Jarvis Gmail tab, and reads the draft back ("NOT sent"); `web.mail_send` (risk `always`: asks at every level,
  free too) checks the draft is still open and goes to the agreed address, clicks Send for real and checks the window
  closed. A change = compose again with every field; "keep it as a draft" sends nothing. Claude: `web` ops compose,
  send_mail. Tests: `test_a_mail_is_composed_and_read_back_but_never_sent_by_itself`,
  `test_sending_asks_at_every_level_and_checks_the_recipient` (test_web_skills). **Not tried live** (Gmail's
  compose selectors are from its current page and may need a touch-up on your first try).
- **Seen:** 20:59:20 "Compose mail, I am going to resign" -> `browser.click` failed ("I haven't read a page yet:
  read it first"): Claude clicked Compose on the new tab (F104) before reading it. Nothing was drafted.
- **Cause:** composing is left to step-by-step clicks; there is no skill.
- **Planned fix:** `web.mail_compose` opens Gmail's own compose window filled in (to, subject, body, by URL), reads
  the draft back and asks before sending (risk `always`: asks at every level, free too); corrections like the
  WhatsApp drafts ("change the subject to …"); "save it as a draft" never sends.
- **Files:** `jarvis/browser/skills.py`, `jarvis/actions/web_skills.py`, `jarvis/brain/claude/tools.py`.
- **Test:** "write a mail to x@example.com saying …" -> the compose window holds those words; nothing is sent
  without a yes; a no keeps the draft.

### F107 — Every mail is read out, the unimportant ones too (Meet records, newsletters) · fixed 2026-11-21
- **What changed:** `skills.mail_rank` / `gmail_summary` sort before Claude sees the list: routine mail (meeting
  records, invitation answers, newsletters, digests, no-reply and notification senders, shops) is only counted ("Plus
  4 routine mails"); your always-words, Gmail's important mark, deadline / money words and replies come first, then
  people. Tunable by voice through `web.mail_rule` (never / always / forget), kept in `~/.jarvis/data/mail_rules.json`
  (a small file, not the memory database: it is a setting, not a fact). Tests:
  `test_routine_mail_is_counted_and_the_mails_that_matter_come_first`,
  `test_never_and_always_words_change_what_is_read_out` (test_web_skills).
- **Seen:** 12:54:19 and 20:58:45: the answer led with "a batch of Google Meet meeting-record notifications". Owner:
  "Google Meet records are not necessary to tell; only the prioritised mails".
- **Cause:** `skills.gmail_summary` hands Claude the first 15 rows as they are; nothing sorts them.
- **Planned fix:** sort before Claude sees them: routine mail (Meet records, "accepted your invitation",
  newsletters, promotions, no-reply senders) is counted, not read ("plus 9 routine mails"); people writing to you,
  deadline / money words, replies to you, Gmail's "important" mark and senders you name come first. Tunable by
  voice ("never tell me about Meet records", "always tell me mails from Coding Club"), kept in memory.
- **Files:** `jarvis/browser/skills.py`, `jarvis/actions/web_skills.py`, `jarvis/actions/memory.py`.
- **Test:** a list with 3 Meet records, a newsletter and 2 mails from people: the summary names the 2 and counts 4.

### F108 — Small Gmail findings: lost reply in the history, an 11 s check, no "scheduled" view · fixed 2026-11-21
- **What changed:** (1) the real cause: the answer was cut off by your next words before `say_stream` recorded it,
  so the earlier "Working on it." stayed. Now progress lines are never the turn's reply (`speaking.say(progress=
  True)`) and the streamed answer is recorded as it arrives. (2) fixed by F104 (same tab). (3) every Gmail view
  (sent, starred, drafts, scheduled, spam, trash, important, snoozed, all) and `label <name>` in `PAGES`, plus the
  rule "check my scheduled mails". Tests: `test_the_saved_reply_is_the_brains_words_never_a_progress_line`
  (test_conversation), `test_every_gmail_view_and_label_has_a_page_and_a_rule` (test_web_skills).
- **Seen:** (1) 20:58 the saved reply for the inbox check is only "Working on it." (`turns.jsonl`): the slow-action
  line replaced the real answer in the turn record. (2) That check took 11 s (`web.page` 20:58:08.9 -> 20:58:20.1),
  mostly a new tab and waiting for the list. (3) Only "inbox" and "unread" are known Gmail pages
  (`skills.PAGES`): "scheduled", "sent", "starred", "drafts", "spam", labels are not.
- **Planned fix:** (1) the turn's reply is the brain's words, never a progress line; (2) mostly fixed by F104 (no new
  tab); (3) add the Gmail views and labels to `PAGES` (with F104 they open in the same tab).
- **Files:** `jarvis/services/conversation.py`, `jarvis/browser/skills.py`.
- **Test:** a slow action during a brain turn: the saved reply is the brain's answer; "check my scheduled mails"
  opens `#scheduled`.

## FIRST TO FIX ON THE NEXT START (owner's order, 2026-11-21)

### F103 — Jarvis talks too much during a screen share · fixed 2026-11-21
- **What changed (2026-11-21 evening session):** the working-tree edits below were checked and finished: at safety level "free" a share's countdown says only "Okay, sir." (still cancelled by "stop", `controls.countdown(quiet)`, `gate.QUIET_KINDS`); no step lines from `share.py` or the screen agent during a share; no "Working on it."; the result is "Screen sharing started, sir.". One stale test fake (`countdown(words)`) and three long lines fixed; full suite 866 passed. Tests: `test_a_share_speaks_nothing_until_it_has_started` (test_share), `test_a_free_share_starts_with_okay_sir_only…` (test_conversation). **Not tried live** (a real share puts your screen into a call). (c) answered by the owner 2026-11-21: the spoken lines of other long actions (`browser.open`'s "Opening Chrome in …", the generic "Working on it.") stay as they are; only a share is quiet.
- **Owner's report:** a share should sound like this and nothing more: "Okay, sir." → the share runs silently → "Screen sharing started, sir." Instead Jarvis narrates every step ("Pressing share", "Clicking Share", "Working on it", a long countdown sentence).
- **Cause (found in `~/.jarvis/logs/jarvis.log` + code):** bug F49 ("26 s of silence after yes", fixed earlier today) added spoken progress lines for ALL long actions, and a share is the longest. Everything spoken during one share: (1) the free-level countdown `services/controls.py countdown`: "Share your entire screen (I may look at the screen to press Chrome's share buttons). Say stop to cancel." (2) `actions/share.py progress(...)`: "Pressing share.", "Picking the screen.", "Picking the screen again.", "Answering Chrome's share dialog." (3) `services/screen_agent.py`: "Clicking <label>." before each pointer click. (4) `actions/gate.py _slow_notice`: "Working on it." after 2.5 s for any action. (5) the share's result text "You're sharing your entire screen (eDP-2)…", which Claude re-words in its own long way.
- **Edits already made in the working tree, NOT yet verified or approved by the owner (owner then said "don't code"):** progress lines removed from `share.py` (kept only "Click Share in Chrome's box." when the screen agent is off: the owner must act then); `screen_agent.py` says no "Clicking X." during a share; `gate.QUIET_KINDS = ("share.start",)` mutes "Working on it."; the "I may look at the screen…" suffix removed from `_describe_start`; `share.start` returns "Screen sharing started."; Claude's `screen_share` tool text says to say only "Screen sharing started, sir." / "Screen sharing stopped, sir."; tests in `tests/test_share.py` updated + new `test_a_share_speaks_nothing_until_it_has_started`. The last full `pytest` run had 10 failures that were old assertions on the previous text; they were updated but the re-run never finished, so run `uv run pytest` and `uv run ruff check .` first and check the edits.
- **Still to do / owner decision:** (a) the 3 s countdown at safety level "free" (D128/D129, owner's own choice) is still a spoken line: ask whether to replace it with "Okay, sir." (still cancellable by "stop") or keep it short. (b) The spoken "Okay, sir." at the start is not built. (c) Do the same check for other long actions that now narrate (`browser.open` "Opening Chrome in …", the generic "Working on it.") and ask the owner which should stay.
- **Test:** a full share (rule and Claude paths) speaks only the start line and "Screen sharing started, sir.";
  nothing else; a failed share still says why; progress still shows in the bubble/captions and the share trace.
- **Files:** `jarvis/actions/share.py`, `jarvis/actions/gate.py`, `jarvis/services/screen_agent.py`,
  `jarvis/services/controls.py`, `jarvis/brain/claude/tools.py`, `tests/test_share.py`.

## Priority 1 — wrong actions and repeated commands

### F1 — Voice mis-hears names and commands · fixed 2026-11-20
- **What changed:** (1) the confirmed WhatsApp groups' spoken names are added to the cloud keyterms after your
  vocab.txt (`stt/repair.py keyterms(extra=…)`, `stt/listen.py Listener.extra_terms`, set by the conversation to
  `services/whatsapp.py group_keyterms`). (2) `whatsapp/community.py find_groups` step 4: one misheard word is allowed
  when at least two others fit and only ONE group is like that ("all personal coordinators" -> All Regional
  Coordinators); two such groups are still asked about. (3) Confirmations: an unsure "yes" already answered only an
  open question ("nothing waiting" otherwise); now locked by a test. The reply loop still re-asks an unsure yes before
  a send (on purpose: a send can't be taken back). Tests: `test_known_group_names_are_added_to_the_keyterms`
  (test_stt), `test_one_misheard_word_still_finds_the_only_group_that_fits` (test_whatsapp_flows),
  `test_an_unsure_yes_counts_only_while_a_question_is_open` (test_conversation).
- **Seen:** 17:48 to 17:49 on 11-17: "zonal coordinators" heard as "personal coordinators"; "open whatsapp" heard as "opened my whatsapp"; "hey mary voice", "recognize skip", "ific" (conf 0.39). Short "yes" answers at conf 0.51 to 0.55.
- **Likely cause:** the cloud speech model has no vocabulary for the owner's group and contact names.
- **Planned fix:**
  1. Give the cloud STT a keyword/vocabulary boost built from the known WhatsApp group and contact names.
  2. Fuzzy-match a heard group or contact name against the real list before acting. Below a safe score, ask "did you mean X?" instead of acting.
  3. Confirmations ("yes"/"no"): accept low-confidence short answers only while a confirmation is waiting.
- **Files:** `jarvis/stt/cloud.py`, `jarvis/stt/listen.py`, `jarvis/services/whatsapp_*.py`,
  `jarvis/brain/fastpath/control.py`.
- **Test:** unit test that "all personal coordinators group" resolves to the real group; "yes" at conf 0.5 is accepted
  only while a confirmation is open.
- **More sightings 2026-11-19:** "hands-free" heard as "hands pre mode", "hands to remove", "handspring" (see F15); "switch to works" for "workspace"; "yes" at conf 0.603 and 0.701 worked, so keep that path.

### F2 — The assistant forgets the current chat and last message (context loss) · fixed 2026-11-20
- **What changed:** the chat last read, opened, sent to or deleted in is "that group" for 10 minutes
  (`services/whatsapp_reply.py set_focus/focus_group`); Claude is told it in every snapshot (`orchestrator.focus`, the
  name only). A delete or send naming no group goes there; closing the chat forgets it. A declined message outside the
  reply loop gets "Okay, not sent. What should I change?" and Claude is told it may send changed words
  (`services/conversation.py answer`). Tests: `test_that_group_means_the_chat_just_read` (test_whatsapp_reply),
  `test_a_declined_whatsapp_message_asks_what_to_change` (test_conversation). The last-read message text is not kept
  for Claude (other people's words); "reply to it" still uses the last check's items.
- **Seen:** 17:49 to 17:55: deleting the last message in "All Zonal Coordinators" took 4 turns, and the group name had to be repeated. "that group" / "that message" turns (14:24, 17:53, 17:55) rely on context that is not kept. Many `whatsapp.send` drafts were declined (22:09, 22:43, 22:44, seven at 02:06 to 02:08).
- **Likely cause:** the current chat and the last-read message are not held in the conversation state, so each turn starts from the words alone.
- **Planned fix:** keep "current chat", "last read messages" and "last draft" in the conversation state, clear them after a timeout or when the owner changes chat, and let the brain use them for "that group", "that message", "reply to it". When a draft is declined, ask what to change instead of dropping it.
- **Files:** `jarvis/services/conversation.py`, `jarvis/services/brain_turn.py`,
  `jarvis/services/whatsapp_compose.py`, `jarvis/services/whatsapp_reply.py`, `jarvis/brain/claude/tools.py`.
- **Test:** a two-turn test: "check group X" then "delete my last message there" must target group X with no second
  group name.

### F3 — Actions fail because of order or the wrong rule · fixed 2026-11-20
- **What changed:** (1) `content.js closeChat` counts only a WINDOW YOU CAN SEE (`openWindow()`: drawn, not hidden,
  with a button), so WhatsApp's empty hidden popup layer no longer blocks "close this chat". Found on the way: after a
  close the chat title lingered, so opening the same group again did nothing; `openChatName()` now needs the chat
  panel. Extension 0.1.37. (2) A bare "skip" / "next" is a media command only while a media player is open
  (`brain/fastpath/rules.py _ONLY_WITH_PLAYER`); otherwise it goes on to the brain. (3) Multi-line typing was already
  fixed in v1.19 (paste in one go, test `test_lines_are_kept_…`). The order of "close the chat, then close WhatsApp"
  is F19. Tests: `test_an_invisible_popup_layer_does_not_stop_close_chat` (test_whatsapp_page),
  `test_a_bare_skip_is_a_media_command_only_while_a_player_is_open` (test_hands). **Not tried live yet** (reload the
  extension).
- **Seen:** `whatsapp.close` failed "a WhatsApp window is open; close it first" (11-17 22:09) after "close this chat and then close whatsapp". `media.control` failed "no media player is open" on "skip" (17:32), which the owner meant for WhatsApp. `whatsapp_test` failed three times (00:41, 00:59, 01:01): not connected; box text did not match (10 letters vs 24, 1 line vs 2); unsent text left in the chat.
- **Likely cause:** "close chat then close app" runs as separate steps in the wrong order; the "skip" rule ignores what is open; multi-line text is typed wrongly into WhatsApp's box.
- **Planned fix:**
  1. Make "close chat, then close WhatsApp" one ordered action.
  2. The media "skip" rule applies only when a media player is open; otherwise "skip" goes to the WhatsApp flow.
  3. Fix typing of multi-line messages (Shift+Enter between lines) and compare text with newlines normalised.
- **Files:** `jarvis/actions/whatsapp.py`, `jarvis/brain/fastpath/control.py`, `extension/jarvis-whatsapp/content.js`,
  `jarvis/whatsapp/channel.py`.
- **Test:** tests for the close order, for "skip" with and without a player, and for a 2-line message typed and
  verified.
- **Seen again 2026-11-19 23:09:** "close the chat and then close the whatsapp" again failed `whatsapp.close` with "a WhatsApp window is open; close it first" (`content.js` `closeChat`: `$(SELECTORS.dialog)`), although the owner saw no window. The `dialog` selector in `selectors.js` (`[role='dialog'], [role='alertdialog'], [data-animate-modal-popup='true']`) may match something that is always on the page. Check with `--test-probe` what matches while no window is open. The order problem is F19.

### F9 — A check reads old days' messages, not just today's · fixed 2026-11-20
- **What changed:** `services/whatsapp.py read_window()` gives `since`/`today` (before `day_start_hour`, default 6,
  from yesterday); `read` gets `since`, `today`, `unread`. `content.js read` stops scrolling at the first message
  older than `since` once every unread one is drawn, and returns only the window (never fewer than `unread`).
  Ambiguous dates (05/11) count as old only if both readings are before `since`; a reading after `today` is ignored.
  "What did I miss in X" with nothing today and nothing unread says "nothing new today" without asking Claude. Setting
  `day_start_hour` (0-12) in `community.py`. Tests: `test_a_read_keeps_to_the_day_window_but_always_gives_the_unread`
  (test_whatsapp_page), `test_a_check_reads_only_the_day_window_and_every_unread_message` (test_whatsapp_flows),
  limits test. **Not tried live yet** (reload the extension; the "group 1 / group 2" question from 11-19 is not
  answered).
- **Seen:** owner's report 2026-11-18: every check reads up to 70 to 80 earlier messages (`context_messages` = 70, `services/whatsapp.py` `count = min(100, max(context_messages, unread + 10))`) even when they are days old. Wasteful and it mixes old topics into today's.
- **Decided rule (D125, owner said "do as per the best"):**
  1. Reading starts at **00:00 today** and stops at the newest message. Hard cap stays `context_messages` (70).
  2. **Early-morning rule:** before the cutoff hour (default **06:00**, setting `day_start_hour`) the window also reaches back to **yesterday 00:00**, so a 1 AM check still has context. Still capped at 70.
  3. **Unread messages are always read**, even if older than the window. Nothing the owner has not seen is dropped.
  4. A chat with nothing today reads only its unread messages (none if there are none).
- **Planned fix:** `extension/jarvis-whatsapp/content.js` `read(group, count)` gets an optional `since` (a date-time): it scrolls up until a message is older than `since` or `count` is reached, whichever comes first (the message `time` is already parsed from `data-pre-plain-text`; handle both `HH:MM, DD/MM/YYYY` and `HH:MM, MM/DD/YYYY` by trusting the page's order and testing both). `jarvis/services/whatsapp.py` works out `since` from the clock and the setting; `jarvis/whatsapp/community.py` adds `day_start_hour` (0 to 12, default 6) to the settings and its validation.
- **Files:** `content.js`, `jarvis/whatsapp/channel.py` (pass `since`), `jarvis/services/whatsapp.py`,
  `jarvis/whatsapp/community.py`, `jarvis/ipc/commands.py` (the `read` command).
- **Test:** with a fake clock at 14:00 only today's messages are asked for; at 01:00 yesterday's are included; unread
  older than the window are still read; the 70 cap holds; a time-format test for both date orders.
- **Seen again 2026-11-19:** each check read 70 messages and took 62 s (16:59), 15 s (17:00) and 46 s (17:45) to give a first answer, with only "Checking now" spoken. At 17:00:49 a second request got "Still checking, sir". Confirm whether `group 1` and `group 2` at 17:00 to 17:01 were the same chat (the owner asked for the advisory group both times).

### F10 — Rolling chat summaries (last 3 per chat) so old messages are not re-read · fixed 2026-11-20
- **What changed:** new `services/whatsapp_notes.py` (one hashed-name JSON file per chat in
  `~/.jarvis/data/whatsapp-notes/`, 0600, last `summary_keep` (2-5, default 3), none older than 3 days). A check /
  summary reads only the messages after the newest summary (`read` arg `after`, answer `after_found`), sends the
  summaries along inside `<untrusted>`, then saves a new one. Nothing new = the answer comes from the newest summary.
  Rebuild: Claude op `refresh`, a gone summarised message, or `ctl whatsapp_forget`. A dry check saves nothing. Tests:
  `test_rolling_summaries_read_only_what_is_new_and_keep_the_last_three`,
  `test_refresh_that_group_forgets_its_summaries_and_reads_again` (test_whatsapp_flows),
  `test_a_read_after_a_summarised_message_gives_only_the_newer_ones` (test_whatsapp_page). **Not tried live yet.**
Improvement tied to F2 and F9 (less to read, more context kept). Design in [whatsapp.md §18](../subsystems/whatsapp.md). Short form:
- Each chat keeps its **last N summaries** (default **N = 3**, setting `summary_keep` 2 to 5). A new check reads only the messages after the newest summary, plus the saved summaries, and saves a new summary. When there are more than N, the **oldest is dropped**. Each summary covers only its own slice, never a summary of a summary.
- Stored in `~/.jarvis/` (never the project folder), one small file per chat. Summaries are untrusted data when fed back to Claude. Logs name groups by number only.
- **Rebuild** (clear the queue, read today's messages fresh): the owner says "refresh that group"; the last summarised message cannot be found; or `jarvis whatsapp forget` (clears all). Summaries older than 3 days are deleted automatically.
- **Files:** `jarvis/services/whatsapp.py` (or a new `jarvis/services/whatsapp_notes.py` if the file nears 500 lines),
  `jarvis/whatsapp/community.py` (setting), `jarvis/core/paths.py` (the folder), `jarvis/ipc/commands.py` and
  `jarvis/cli.py` (forget/refresh), `jarvis/brain/claude/tools.py` (the "refresh" op).
- **Test:** three paths (no new messages; some new messages; rebuild), queue drops the oldest at N+1, day rule
  respected, stale-day summaries skipped, a prompt-injection line in a summary stays inert.
- **Do F9 first, then F2, then F10.**

### F11 — Garbled local-STT text is treated as a real answer or command · fixed 2026-11-20
- **What changed:** `services/conversation.py _unclear_words` (spoken turns that no rule knows): while a yes/no
  question is open, an answer of up to 5 words is re-asked once ("Sorry, was that a yes or a no? …"), then "I'll keep
  the question open…"; it never reaches the brain and the question stays open. A local-only result of 1 to 3 words
  gets "Did you say: …?" instead of a brain turn. Typed text is unchanged. Test:
  `test_unclear_short_words_never_reach_the_brain` (test_conversation).
- **Seen:** 2026-11-19 17:42:45 "I can be able to" (local, no confidence) went to the agent while a WhatsApp send confirmation was waiting. 17:53:16 "Uh definitely." (local) became an agent turn that asked to close a window. 17:06:58 "Switch the fuck space, man." (local) went to the agent. 17:13:52 and 17:14:25 "Yes." / "It's good." (local) the same.
- **Likely cause:** when cloud returns nothing, the local text has no confidence and is used as is. While a confirmation is waiting, a non-yes/no answer is sent to the agent instead of being handled by the confirm flow.
- **Planned fix:** (1) while a confirmation is open, a short answer goes only to the yes/no matcher; if it is neither, re-ask once, never to the agent. (2) A local-only result of 1 to 3 words that matches no rule is not sent to the agent; ask "did you say X?" instead.
- **Files:** `jarvis/services/conversation.py`, `jarvis/services/brain_turn.py`, `jarvis/stt/listen.py`,
  `jarvis/brain/fastpath/control.py`.
- **Test:** a pending confirmation + "I can be able to" never reaches the agent and keeps the confirmation open; a
  2-word local result with no rule match asks instead of acting.

### F12 — A confirmation answered on the overlay races a voice turn; failures are told late and wrongly · fixed 2026-11-20
- **What changed:** the log showed why: the voice turn began while the send was asked, the overlay's yes ran and
  failed 1 s later, and Claude's stale reply (then the next key press, which stops all speech) talked over the
  failure. Each turn now remembers the question open when it began; an answer from a screen (overlay, web) to THAT
  question stops the still-running turn first, so the real result is said at once (`conversation.py begin/answer`).
  With F11 the short answer would not have reached Claude at all. Test:
  `test_a_screen_answer_stops_a_voice_turn_that_began_during_the_question` (test_conversation).
- **Seen:** 2026-11-19 17:42:32 to 17:43:00. The send was confirmed on the overlay (17:42:47) and failed ("WhatsApp isn't open in this Chrome profile"), but the voice turn running at the same moment said "That wasn't a clear yes or no, so I haven't sent anything" and re-asked. The failure was spoken only at 17:45 in an unrelated turn. A later "yes" got "There's nothing waiting for an answer."
- **Likely cause:** the agent turn started before the overlay answer and does not re-check the pending action; a failed action is not spoken at once.
- **Planned fix:** when an action fails, say so right away in plain words (what failed, why). A turn that was started while a confirmation was pending re-reads the state before it replies.
- **Files:** `jarvis/services/conversation.py`, `jarvis/services/brain_turn.py`, `jarvis/actions/whatsapp.py`.
- **Test:** confirm on the overlay while a voice turn is in flight; the spoken reply matches the real result, and a
  failed send is announced in that turn.

### F13 — Confirmed shell output is read aloud raw · fixed 2026-11-20
- **What changed:** `conversation.py report`: a `shell.run` result longer than 160 characters or several lines is
  shown on the Chat page (the `answer` event), Claude gets it as untrusted data in its next snapshot, and only "Done.
  The output is on the Chat page; ask me if you want a summary." is spoken. Short output is still spoken. `journalctl`
  was not added to the read-only list (it has options that change things). Test:
  `test_long_command_output_is_shown_not_read_aloud` (test_conversation).
- **Seen:** 2026-11-19 17:13:52. After "yes" to `journalctl -p err -b -n 50`, the control turn's reply was the raw log text ("Nov 19 10:16:54 omarchy kernel: ..."), spoken for 31 s until the owner interrupted. The agent only summarised it on the next turn, and said the output was cut short.
- **Likely cause:** the "yes" control path returns the action's raw result as the reply instead of handing it back to the brain.
- **Planned fix:** after a confirmed `shell.run`, give the output to the brain to summarise, or say "done" and show the text on screen. Never speak raw output longer than a sentence. `journalctl -p err` could also go on the read-only list.
- **Files:** `jarvis/services/conversation.py`, `jarvis/actions/` (shell spec), `jarvis/brain/claude/tools.py`.
- **Test:** a confirmed command with 50 lines of output produces a short spoken reply.

### F14 — "Close this tab" closes the whole window, and a remark is taken as a request · fixed 2026-11-20
- **What changed:** "close this tab" was already the rule ctrl+w; "close the tab / that tab / the current tab" now are
  too (`rules.py SHORTCUTS`). The 17:53 sentence was a remark that reached Claude: its instructions now say a remark
  about a habit is not a request, and a tab is not a window (ctrl+w with the keyboard tool); the window tool's
  description says close shuts every tab. Tests: `test_closing_a_tab_presses_ctrl_w_never_closes_the_window`,
  `test_claude_is_told_a_tab_is_not_a_window_and_a_remark_is_not_a_request` (test_hands). **Not done:** naming the tab
  count in the question (Hyprland does not know a window's tabs).
- **Seen:** 2026-11-19 17:53:02 "so I always close this tab and then close youtube" (a remark). The agent asked to close the window "Meet - abc-defg-hij - Google Chrome"; after the confirmation the whole window closed, which also disconnected the WhatsApp extension (17:53:19).
- **Likely cause:** there is no tab-level close, only `window.close`, and the brain treats a habit remark as a command.
- **Planned fix:** a "tab" request must not close the window (use ctrl+w on the focused tab, or say it cannot). Name how many tabs the window has in the confirmation question.
- **Files:** `jarvis/brain/claude/tools.py`, `jarvis/actions/` (window spec).
- **Test:** "close this tab" with a 3-tab window closes one tab; the confirmation names the window and tab count.

### F17 — Jarvis asks you to open WhatsApp instead of opening it · fixed 2026-11-19
- **Seen:** owner's report 2026-11-19, and the log at 17:42:47 (`whatsapp.send failed: WhatsApp isn't open in this Chrome profile`). With Chrome closed, or open without a WhatsApp window, every WhatsApp request failed and the owner had to open WhatsApp by hand first.
- **What changed:** `jarvis/whatsapp/channel.py` now starts the owner's WhatsApp web app through the safety gate
  (`app.open`, via `services/whatsapp.open_app`, wired in `main.py`), waits up to 30 s for Chrome, the extension and
  the chat list, and then sends the request once. Only "not open" and "still loading" retry; real errors never launch
  anything. `actions/whatsapp.py` `_ask` no longer refuses when not connected. D126.
- **Second part (2026-11-19 23:01, found when the owner tried it):** the first fix did nothing for "check my WhatsApp", because `services/whatsapp.py` `_ready()` refused with "WhatsApp isn't connected" before the channel was reached. It now only checks that the link exists; the background periodic check still needs a connected extension (it never starts WhatsApp by itself). Test: `test_a_check_with_the_extension_not_connected_still_reaches_the_channel` in `tests/test_whatsapp_flows.py`.
- **Test:** `tests/test_whatsapp.py`: `test_a_closed_whatsapp_app_is_opened_and_the_request_then_goes_through`,
  `test_connected_but_no_whatsapp_window_opens_the_app_and_retries`,
  `test_a_refused_launch_says_why_and_a_real_error_never_launches`.
- **Not tried live yet:** needs the extension installed in the same Chrome profile the WhatsApp app uses (Profile 1). Confirm the app window class with `hyprctl clients`.

### F18 — A reminder test failed when run late in the evening · fixed 2026-11-19
- **Seen:** 2026-11-19 22:47, `tests/test_whatsapp_addons.py::test_a_due_time_days_away_is_said_with_its_day` (26 h from 22:47 is the day after tomorrow, so "tomorrow" was wrong in the test, not in `describe_due`).
- **What changed:** the test counts from today's noon, so it passes at any hour.

### F19 — A request with two parts does only one of them (or does them in the wrong order) · fixed 2026-11-20
- **What changed:** `services/brain_turn.py run_tool`: every tool call is one step of the turn; steps run one after
  another under a per-turn lock, in the order they arrive, and after a step that failed, was refused or waits for a
  yes (NOT DONE YET / NOT SENT) the later steps are not run; the brain is told which step stopped them. A turn with a
  failed step is recorded `failed`, not `done`. Claude's instructions: several steps = one tool at a time, in order;
  stop at a failure; do the clear part and ask about the unclear one. WhatsApp open/close now report an asked question
  as NOT DONE YET. Test: `test_the_steps_of_one_request_run_in_order_and_stop_at_a_failure` (test_conversation). **Not
  tried live yet.**
Marked by the owner on 2026-11-19 as a bug to fix.
- **Seen:** (1) 23:09:27 "close the chat and then close the whatsapp". Claude called both tools at once: `whatsapp.close` failed ("a WhatsApp window is open; close it first") at 23:09:28, and `app.close` was asked anyway at 23:09:30. The first step failed, the second still ran, so WhatsApp closed with the chat still open and the owner got only part of what they asked. The turn is recorded `cancelled`. (2) 23:07:41 "tell me what's new in that group and the red line also": only the first part was done ("Checking that group now"); the second was dropped with "I'm not sure what you mean by the red line". The earlier 11-17 22:09 failure of the same phrase (F3) is the same bug.
- **Likely cause:** the brain's tools run side by side, not in order, and a failed step does not stop the later ones. Nothing splits a spoken "A and then B" into an ordered list of steps; the unclear half is asked about but the clear half is not done first.
- **Planned fix:** (1) run a request's steps in the order spoken, one after the other; if a step fails or is refused, stop and say which step failed and that the rest was not done. (2) For "A and B" where only B is unclear, do A and ask only about B. (3) Tell Claude in its instructions to call tools one at a time, in order, for "then". (4) Record the turn as done or failed from its steps, not `cancelled`.
- **Files:** `jarvis/brain/claude/tools.py`, `jarvis/brain/claude/agent.py` (the instructions and tool loop),
  `jarvis/services/brain_turn.py`, `jarvis/actions/whatsapp.py`.
- **Test:** a fake brain that calls close-chat then close-app: when close-chat fails, close-app is not run and the
  reply names the failed step; "do A and B" with B unclear still runs A.

### F20 — A speech repair drops a command word · fixed 2026-11-20
- **What changed:** `stt/repair.py`: a phrase that already contains the vocabulary name is never repaired ("Jarvis
  check" stays), and contractions of everyday words count as everyday words ("what's" had become WhatsApp with the
  local engine: found while reproducing). Test: `test_a_repair_never_drops_words_after_a_name_already_said`
  (test_stt).
- **Seen:** 2026-11-19 23:06:57 the owner said "Jarvis check out what's happening on my whatsapp"; the repair rule turned `'jarvis check'` into `'Jarvis'`, so the text became "Jarvis out what's happening on my whatsapp" (the word "check" was lost). It still worked only because the agent guessed.
- **Likely cause:** a repair for the wake word "Jarvis check" (a mis-hearing of "Jarvis, check" or of the wake phrase) removes the word after Jarvis.
- **Planned fix:** a repair may replace only the wake word itself and must keep the words after it. Find the rule in the repair table and keep "check".
- **Files:** `jarvis/stt/` (the repair list; search for `repaired`), `jarvis/services/conversation.py`.
- **Test:** "jarvis check out my whatsapp" stays "Jarvis check out my whatsapp" after repair.

### F21 — After a check, "skip the deadlines, what's next" loses the item still waiting · fixed 2026-11-21
- **What changed:** (1) `whatsapp_reply.py`: in the offer and reminder stages "skip/no … deadlines/reminders" drops
  the reminder items and goes on (`NO_REMINDERS`, `_drop_reminders`); "what's next", "go on", "tell me the deadline"
  go on (`WHATS_NEXT`, `YES_REMIND`). (2) `services/whatsapp.py summary`: the "nothing new since the summary" answer
  adds "Still open: …" from the saved summary. (3) is covered by F31's check state. Tests:
  `test_skip_the_deadlines_goes_on_to_what_still_needs_you` (test_whatsapp_addons),
  `test_nothing_new_since_the_summary_still_says_what_needs_you` (test_whatsapp_flows).
Found 2026-11-20 20:36 to 20:38 (first live try after the F1–F20 fixes; owner's report).
- **Seen:** 20:36 check: group 7 (5 messages, 1 item) and group 2 (33 messages, 7 items); the digest ended with an offer about two deadlines Jarvis could remind about. 20:37:12 "no just skip the deadlines and tell me what's next in the group" went to Claude, which started op summary ("Reading that group now…"). The one item that still needed the owner was never said.
- **Cause (from the code):** (1) the reply loop's offer/remind answers only know exact words (`whatsapp_reply.py` SKIP / END / ONE_BY_ONE); a longer mixed answer makes the loop step aside (stage idle), so its items are left unsaid. (2) Claude then re-read the group, and **F10's "nothing new since the summary" answer (`services/whatsapp.py summary`) says only the summary text, not the open items** (a regression from F10).
- **Planned fix:** (1) "skip the deadlines / reminders", "no reminders", "what's next", "next one" in the offer/remind stages = drop the reminder offers and go on to the next item. (2) The no-new-messages answer also says the saved open items. (3) While the loop still has unsaid items, Claude's op summary/check result says so ("2 items still waiting; say reply to them") instead of a re-read.
- **Files:** `jarvis/services/whatsapp_reply.py`, `jarvis/services/whatsapp.py`, `jarvis/services/whatsapp_notes.py`.
- **Test:** offer with reminders + "no just skip the deadlines and tell me what's next" goes to the next needs-you
  item; a no-new-messages summary with an open item says it.

### F22 — A spoken "skip" is mis-heard and then asked about instead of skipping · fixed 2026-11-21
- **What changed:** `whatsapp_reply.skip_like`: a short answer with "skip" in it ("The skip", "no it skipped") and any
  local result starting with "sk" or on LOCAL_SKIP count as skip; when the loop stepped aside, a skip / what's next
  within 3 min (`ASIDE_S`) goes back to it (`_step_aside` remembers the stage). Test:
  `test_yes_remind_me_and_a_misheard_skip_stay_in_the_loop` (test_whatsapp_addons). F16's part is under F16.
- **Seen:** 2026-11-20 20:37:33 "The skip" and 20:37:41 "Es que" (both local, after "cloud returned nothing"). Jarvis answered "Did you say: The skip?" / "Did you say: Es que?" (the F11 rule), so the owner had to say it a third time ("no it skipped", 20:37:48, which went to Claude).
- **Cause:** the reply loop had stepped aside (F21), so its local-mishearing list (LOCAL_SKIP has "es que") was not used; "the skip" is in no list; F11 then asked instead. Root cause of the bad words is F16 (cloud gives nothing for short words).
- **Planned fix:** while the loop's items are fresh (not only while it is waiting), "skip", "the skip", "skip it", "es que", "escape" (local) etc. mean skip; a 1-3 word local result that sounds like skip (fuzzy, first sound "sk") counts as skip instead of "Did you say". Fix F16 too.
- **Files:** `jarvis/services/whatsapp_reply.py`, `jarvis/services/conversation.py` (`_unclear_words`).
- **Test:** loop stepped aside with items left; local "The skip" moves to the next item and is not asked about.

### F23 — Jarvis hears its own voice as a command (push-to-talk) · fixed 2026-11-21
- **What changed:** `services/handsfree.py without_echo` runs on every voice turn (not only hands-free): a text of 4+
  words of which 80 % are Jarvis's words of the last 15 s, in its order, is dropped; a text that starts with 4+ of its
  words keeps only the owner's part. Short answers that repeat its words ("yes remind me") still count. Test:
  `test_push_to_talk_drops_jarvis_own_voice` (test_conversation).
- **Seen:** 2026-11-20 20:37:57 "only in communities groups two deadlines i can remind you about shall we go" and 20:38:05 "through them" (cloud, conf 0.86 / 0.81): these are Jarvis's own words from the offer, recorded while it was speaking. Both went to Claude (then cancelled by the next key press).
- **Cause:** the key was pressed while Jarvis spoke on the speakers; the mic picked up its voice. The echo check (`handsfree.is_echo`, "words mostly what Jarvis said in the last 15 s") only runs in hands-free mode (`conversation.py _voice_turn`).
- **Planned fix:** run the echo check for every voice turn, not only hands-free; when the whole text is an echo, drop it; when it starts with an echo, keep only the owner's part.
- **Files:** `jarvis/services/conversation.py`, `jarvis/services/handsfree.py`.
- **Test:** a push-to-talk turn whose text is the last reply is ignored.

### F24 — Voice turns are saved with origin "cli" · fixed 2026-11-21
- **What changed:** `conversation.talk`: the voice turn is begun with origin "voice" (it used the key press's origin,
  "cli"). Test: `test_a_voice_turn_is_saved_as_voice_whoever_pressed_the_key` (test_conversation).
- **Seen:** `data/turns.jsonl` 2026-11-20 20:36 to 20:38: every turn has origin "cli", while the log says "turn from voice". The Timeline/History then show the wrong source.
- **Likely cause:** the turn record is begun with the default origin (`conversation.py begin(..., origin="cli")`) somewhere on the voice path.
- **Files:** `jarvis/services/conversation.py`. **Test:** a voice turn is saved with origin "voice".

### F26 — "Close the app in workspace 5" has no idea what runs in workspace 5, and offers to close the owner's own Claude Code session · fixed 2026-11-21
- **What changed (2026-11-21, second pass):** the owner asked for it after all. (1) `hands/apps.py protected`: the Claude app (class "anthropic"/"claude": workspace 5 runs `com.anthropic.Claude`) and a terminal whose title says claude are never closed; `close_windows` refuses them, whatever asked; moving/focusing them still works. (2) `app.close` takes `workspace` (only that app's windows there) and a new `windows.close_workspace` (floor, asks) closes everything on a workspace except protected windows and `keep` apps. (3) Questions name the windows and the workspace. (4) `windows.list` shows titles and marks protected windows, and Claude is told to look first and ask which when several fit. Test: `test_the_claude_session_is_never_closed_and_a_workspace_close_names_what_goes` (test_hands). **Not tried live yet.**
- **Deferred 2026-11-21:** the owner said to skip this one for now.
- **Seen:** 2026-11-20 22:52:42 "close whatsapp and close claude which is running on workspace 5" and 22:53:13 "close the app running in workspace 5" (`turns.jsonl`). The owner runs **Claude Code in a terminal on workspace 5**. Jarvis asked "Close an app: always asks" for **Claude** and ran `app.close` (22:53:18, confirmed on the overlay). Nothing in the confirmation says which window or which workspace; it only says "close Claude". Closing that terminal ends the owner's working session (and a Claude process Jarvis itself may be using).
- **Likely cause:** (1) the `apps` tool takes only a launcher name (`brain/claude/tools.py` `_app`, `apps.find`), so the brain cannot ask "what is on workspace N?" and guesses from the words. (2) "Claude" resolves to the terminal/app whose title or class contains Claude, which is the coding session. (3) No protected list: a window hosting Claude Code or Jarvis's own brain is closed like any other.
- **Planned fix:** (1) a read-only window list per workspace (Hyprland `hyprctl clients -j`: class, title, workspace) the brain can call, and `apps close` accepting `workspace` (close every window there, or ask which). (2) The confirmation names the app, its window title and the workspace ("Close Ghostty 'claude' on workspace 5?"). (3) Protect the terminal that hosts a Claude Code session (and Jarvis's own processes): never close it from an agent turn unless the owner names it exactly and confirms twice. (4) When several apps match, ask "which one" instead of choosing.
- **Files:** `jarvis/brain/claude/tools.py`, `jarvis/actions/apps.py` / `desktop.py`, `jarvis/brain/orchestrator.py`
  (line 340, the close confirmation text), `jarvis/brain/fastpath/rules.py`.
- **Test:** with fake windows (WhatsApp on 5, a Claude Code terminal on 5) "close the app in workspace 5" asks which,
  names the workspace, and never offers the protected terminal as the default; "close everything on workspace 5 except
  Claude" skips it.

### F27 — A close request with two parts asks about only the first and drops the rest · fixed 2026-11-21
- **What changed:** fixed by F34 (the second close is kept and asked/run after the first one's yes).
- **Seen:** 2026-11-20 22:52:42 "close whatsapp and close claude which is running on workspace 5": only `app.close` for WhatsApp was asked (22:52:43); the Claude part was never mentioned, the turn was saved `cancelled` with `reply: null`. The owner had to say it again at 22:53:13, and then WhatsApp was reported as closed again ("WhatsApp is closed. Shall I close Claude…"). Same pattern as F19 (two-part requests) but through the confirmation path: the first confirmation consumes the turn.
- **Related:** the confirming "yes" was accepted at cloud confidence 0.489 (22:52:50). That is fine only while one close is waiting; with two closes queued a single "yes" must not confirm both.
- **Likely cause:** the agent calls `apps` once per turn; a CONFIRM result ("asked") ends the tool loop before the second call is made, and the pending second action is not remembered.
- **Planned fix:** when an action is "asked", keep the rest of the request as a queue in the conversation state; after the answer, run or ask the next one ("Now Claude on workspace 5, sir?"). Say the queue out loud when it is longer than one.
- **Files:** `jarvis/services/conversation.py`, `jarvis/brain/claude/agent.py`, `jarvis/actions/` (confirm flow).
- **Test:** two closes in one request produce two separate confirmations, each answered on its own; "no" to the first
  still asks about the second.

### F28 — Fixing a drafted WhatsApp message by voice takes many turns and ends with a different message · fixed 2026-11-21
- **What changed:** (1) `whatsapp_direct.direct`: while a dictated send is asked, Claude's snapshot carries the draft
  and "a correction = op send again with the WHOLE corrected message" (cleared when answered). (2) `stt/repair.py
  join_spelled`: 3+ letters spelled out become the word ("d o n t" -> "dont", "d o n apostrophe t" -> "don't"). Tests:
  `test_spelled_letters_become_the_word` (test_stt), `test_claude_is_told_which_draft_a_spoken_correction_changes`
  (test_whatsapp_reply). **Not tried live yet.**
- **Seen:** 2026-11-20 22:46:37 to 22:47:38: "reply that tron to stop it let them share this" (heard wrong), then three correction turns that are spelled-out words ("not drawn it's dot d o and", "t it's not drawn it's dot d o and", "t it's dont not drawn"), then the draft was declined (22:47:17), then "imply that let them share this in group" ("reply" heard as "imply") and a 19-character message was confirmed on the overlay (22:47:38). About 60 s and 5 turns for one short reply. Each turn went to Claude (`-> agent`).
- **Likely cause:** short dictated message text has no vocabulary help (see F1), and spelled-out corrections ("it's don't, d o n apostrophe t") are not understood as an edit of the draft; the low-confidence texts (0.64 to 0.73) were accepted as instructions.
- **Planned fix:** (1) while a draft is open, a turn is treated as an edit of the draft (replace / append / "don't send"), and the new draft is read back whole. (2) Accept spelled letters as a word. (3) For text that will be SENT, always read the final text back before the yes (already done) and show it on the overlay.
- **Files:** `jarvis/services/whatsapp_compose.py`, `jarvis/services/whatsapp_reply.py`, `jarvis/stt/repair.py`.
- **Test:** open draft + "change X to Y" / "it's d o n t" gives one new draft, not a new send.

### F29 — The desktop notification for a timer fails: no notification daemon · fixed 2026-11-21
- **What changed:** `hands/timers.py`: the notify-send failure is logged once while it keeps failing (`NOTIFY`); the
  timer is still spoken, and when it can't be spoken (standby, a call) and no notification worked, the overlay's
  caption shows it. `jarvis doctor` checks for a notification service (busctl). Test:
  `test_a_failing_notification_is_logged_once_and_the_timer_still_fires` (test_hands).
- **Seen:** 2026-11-20 12:01:37 `[jarvis.hands] timer notification failed: notify-send failed: ... GDBus.Error:org.freedesktop.DBus.Error.ServiceUnknown: The name is not activatable`.
- **Likely cause:** no notification service (mako/dunst/swaync) was running or reachable on the session bus when the timer fired.
- **Planned fix:** when `notify-send` fails, fall back to the spoken line and the overlay toast so the timer is never silent; log once, not on each failure; check the notification daemon in `jarvis doctor`.
- **Files:** `jarvis/services/timers.py` / `jarvis/actions/` (the timer notification), `jarvis/cli.py` (doctor).
- **Test:** a fake `notify-send` that fails: the timer still speaks and shows on the overlay.

### F30 — A new Claude process is started for almost every burst of use · fixed 2026-11-21
- **What changed (2026-11-21, second pass):** **cause found and reproduced** with the real claude CLI: when a turn was cut off (barge-in, the next key press) while its answer was being spoken, the answer stream stayed paused and kept holding the process's lock; 2 s later the interrupt fallback killed the process and the next request started a new one (4.9 s instead of ~1 s; the log's bursts at 01:35:13→17 and 21:12:35→40 fit). Now the stream is closed with the turn (`contextlib.aclosing` in `orchestrator.think/_ask` and `brain_turn.answer`), so the lock is free at once. Measured after the fix: same process, next answer 1.6 s. The idle start-ups after 10 min (`brain.idle_minutes`) are by design (D47). Diagnosis lines from the first pass stay. Test: `test_a_cut_off_answer_frees_the_claude_process_at_once` (test_brain).
- **What changed:** the log shows no kill and no idle timeout before the 21:12 restarts: the process from 21:12:01 had
  ended by itself within 6 s. Nothing logged why, so now: `agent.py _note_exit` logs a process that ended by itself
  (exit code, stderr), and `close(why)` logs each deliberate stop (idle, rollover, setting changed, unfinished
  answer). **Next:** read the next `claude … exited by itself` line in the log. Test:
  `test_a_claude_process_that_ended_by_itself_is_logged` (test_brain).
- **Seen:** `claude started (pid …, haiku)` 57 times in the log; on 2026-11-20 at 13:45, 13:59, 20:18, 20:36, 21:12:01, 21:12:07, 21:12:40 and 22:44:57. Three starts in 40 s at 21:12 (hands-free on, wake word, first workspace command). A start adds delay to the first answer of a turn.
- **Likely cause:** the brain process is closed after a short idle time or after a cancelled turn, and a cancel (barge-in, the next key press) kills it.
- **Planned fix:** keep the brain process warm while a voice session or hands-free mode is on; on cancel stop the turn, not the process; log why a process was stopped.
- **Files:** `jarvis/brain/claude/agent.py`, `jarvis/services/brain_turn.py`.
- **Test:** two turns within the idle window use one pid; a cancelled turn leaves the process alive.

### F31 — Talking while a WhatsApp check is running or being read out: a stale "still running", then silence · fixed 2026-11-21
- **What changed:** (1) `services/whatsapp.py check_state`: Claude's snapshot carries the check's state for 15 min:
  running (with start time) or finished, with what Jarvis said and whether it was cut off. (2) offer answers like "yes
  tell me the deadline" / "remind me" are taken by the loop (F21's patterns). (3) If the digest was cut off, Claude is
  told so and has its text, so "tell me the deadline" gets an answer. (4) Log lines `check finished (N groups, s)` and
  `digest said / interrupted`. Tests: `test_claude_is_told_when_the_check_has_finished` (test_whatsapp_flows),
  `test_yes_remind_me_and_a_misheard_skip_stay_in_the_loop`.
Owner's report 2026-11-20 night ("asked to check the design team, it offered to remind me of a deadline, I said remind me, it said the check is still running and then said nothing").
- **Seen (log + `turns.jsonl`):** 22:59:41 "what's about design team" → "Checking the Design Team group now"; the read finished at **22:59:54** (`group 2: 1 messages read, 1 items`, summary saved). 23:00:22 "and yes tell me the deadline" went to Claude (`-> agent`, no tools) which answered **"The Design Team summary is still being read, sir. Jarvis will tell you the deadline when it's ready."** 28 s after the read was done. Nothing more was spoken. Same at 22:56:13: "what are those new messages just tell me" → "The check is still running" 8 s after `group 1: 2 messages read` (22:56:05).
- **Cause (from the code):** (1) the answer to the offer ("yes tell me the deadline", "remind me") is a longer mixed sentence, so the reply loop (`whatsapp_reply.py`, exact words only) does not take it and it goes to Claude (the same hole as F21). (2) Claude only knows what its own `whatsapp` tool said ("being read now; Jarvis says the result by itself", `services/whatsapp.py tool()`); it is never told that the check has FINISHED and the digest/offer was said or cut off, so it repeats "still running". (3) Nothing speaks afterwards: the digest and the offer are said once by `_in_background`; if the owner presses the key while they are being read (push-to-talk interrupts speech) the rest is lost and nothing re-says it.
- **Planned fix:** (1) the snapshot Claude gets each turn carries the check state: `none / running / finished (N groups, items waiting, reminders offered)` from `whatsapp.running()`, `LAST` and the reply loop, so it cannot claim "still running" when `running()` is False. (2) While the reply loop has an open offer, a longer answer containing remind / yes / deadline / skip / next is handled by the loop (extends F21's fix), not Claude. (3) If the digest or the offer was interrupted, keep the unsaid part and say it after the owner's turn ("Back to the Design Team: …"), or say "say 'read it again'". (4) Log lines: `digest said`, `offer said`, `digest interrupted` and `check finished (N groups, s)`: today the log has none, so what was spoken cannot be checked.
- **Files:** `jarvis/services/whatsapp.py` (`tool`, `_in_background`), `jarvis/services/whatsapp_reply.py`,
  `jarvis/brain/orchestrator.py` (the snapshot), `jarvis/services/conversation.py`.
- **Test:** (a) a finished check + "tell me the deadline" never gets "still running"; (b) an offer + "yes remind me"
  is answered by the loop; (c) a digest cut off by a key press is offered again after the next turn.

### F32 — "Skip the check" says "Skipped" but the check keeps running · fixed 2026-11-21
- **What changed:** new control word `stop_check` ("skip/stop/cancel the check", "skip checking whatsapp", "don't
  check" …) really stops it and says "Stopped the WhatsApp check." or "No WhatsApp check is running."; Claude's
  `whatsapp` tool has `op stop` and is told never to say a check was skipped unless it says done. Test:
  `test_skip_the_check_really_stops_it_and_says_so` (test_whatsapp_flows).
- **Seen:** 22:52:16 "check out what's happening on my whatsapp and switch to workspace 5 and open whatsapp in workspace 5" started a check; 22:52:29 "skip checking whatsapp" → Claude answered **"Skipped the check. I've switched to workspace 5 and opened WhatsApp there."** but the log shows the check going on: `group 12: 38 messages read` and `group 1: 49 messages read` at 22:52:35, six seconds after the "skip" (summaries saved too).
- **Cause (from the code):** `conversation.cancel()` ends only the turn; "A background WhatsApp check keeps going … only an explicit stop ends it" (`stop_all`). A spoken "skip checking" goes to Claude, which has no tool to stop the check and says what the owner wanted to hear.
- **Planned fix:** "skip / stop / never mind the check" (also "skip checking whatsapp", "don't check") is a control rule that calls `stop_all`; and Claude's `whatsapp` tool gets an op `stop` so it never says "skipped" unless it ran. The reply tells what really happened ("Stopped the check").
- **Files:** `jarvis/brain/fastpath/control.py`, `jarvis/brain/claude/tools.py`, `jarvis/services/whatsapp.py`.
- **Test:** "skip checking whatsapp" during a running check ends the task (`running()` is False) and the answer says
  so.

### F33 — A new request in the middle of a task replaces the old one, and old context leaks into the answer · fixed 2026-11-21
- **What changed:** (1) `conversation._turn`: a turn cut off after it asked or acted is saved `done` (marked
  `interrupted`), not `cancelled`. (2) Claude's instructions: every message is a new request; never mention earlier
  ones unless asked. (3) A WhatsApp check runs in the background: Claude is told not to wait for it and do the other
  steps now. Found on the way: a `cancelled` turn does NOT make the character crash (only `mishap` events do), so F25
  is still unexplained. Tests: `test_a_turn_cut_off_after_its_question_is_saved_done` (test_conversation). **Not tried
  live yet.**
Owner's report: "if I ask something in the middle of a thing it stops the old working thing". Mostly in WhatsApp.
- **Seen:** (1) `ipc/commands.py:77` every new request calls `conv.cancel()` ("a new request replaces the one still running"). Turns that ended `cancelled` with no reply but did their job: 22:52:42 (close WhatsApp and Claude, see F27), 22:57:09 (reply in Steering Board), 22:57:33 (delete my message), 22:58:03 (text in Steering Board), 22:58:50 (delete the recent message). In each the confirmation question was cut off by the owner's next words ("yes", a correction) and the turn is marked cancelled; a cancelled turn makes the desktop character play its crash animation (D111), which is probably what the owner saw as "it crashed" (**F25**). (2) The first reply to 22:55:52 "check out what's happening on my whatsapp" was **"Checking your WhatsApp now, sir. Claude wasn't open, so nothing was closed there."**: that is the previous, unrelated request (close Claude, 22:53), added to a new turn: Claude's session keeps the old conversation and mixes tasks. (3) 22:52:16: one sentence with three parts ("check whatsapp, switch to workspace 5, open whatsapp there") was answered "Once that's done, I'll switch…" (the later parts waited for the check), and the next sentence replaced the turn before they ran (they ran only after "skip checking", 22:52:29).
- **Likely cause:** one shared turn slot; cancel does not tell "the owner interrupted my speech" from "the owner replaced the task"; the Claude session is long-lived with no marker between tasks.
- **Planned fix:** (1) a turn that already asked a confirmation, or whose action finished, ends `done` when the owner speaks during its speech (only the speech is cut). (2) The snapshot lists "open tasks: none / WhatsApp check running / waiting for yes" so a new request can run next to a background one instead of replacing it, and Claude is told that earlier requests are finished and must not be mentioned. (3) Parts of one request run in order without waiting for a long background check (see F19, F27).
- **Files:** `jarvis/services/conversation.py` (`cancel`, `answer`), `jarvis/ipc/commands.py`,
  `jarvis/brain/claude/agent.py`, `jarvis/brain/orchestrator.py`.
- **Test:** an answer to a question that was cut off by "yes" is saved `done`; a new unrelated request never mentions
  the previous one; "check whatsapp and then switch to workspace 5" does both while the check runs.

### F34 — The second part of a two-part request is never run after the first part's "yes" (root cause of F27) · fixed 2026-11-21
- **What changed:** `services/brain_turn.py run_tool`: a step called after a step that asked a question is kept
  (`conv.later[token]`, result `QUEUED`) instead of dropped; after the yes, `run_later` runs the kept steps in order
  through the gate (each still asks if it must; a later question keeps the rest waiting for its own answer); a no
  drops them and says "So I didn't do the rest of that request either." Claude is told to call the later steps' tools
  even when a step is NOT DONE YET (`agent.py`, `tools.py result_text`). Serial order kept (Kayra rule). Tests:
  `test_steps_after_a_question_run_after_the_yes`, `test_a_later_step_that_asks_waits_for_its_own_answer`
  (test_conversation). **Not tried live yet.**
Owner's report 2026-11-20 night: "when I give two tasks at the same time it doesn't do them; is async not working?"
- **Seen (log + `turns.jsonl`):** 23:03:04 "close whatsapp and then switch to workspace one" → `CONFIRM app.close` (23:03:05); the owner said yes; `RAN app.close` (23:03:13, "Closed WhatsApp."). **No `workspace.go` ever ran**, so "switch to workspace one" was dropped. The turn is saved `cancelled` with no reply. Same on 22:52:42 ("close whatsapp and close claude…": the Claude part never ran, F27). For comparison, 21:12:35 "switch to workspace 5 and open whatsapp in workspace 5" ran BOTH steps (`workspace.go`, then `app.open`), so two-part requests work whenever the first step needs no question.
- **Cause (from the code):** it is not a missing async. Steps are run one after another **on purpose** (`services/brain_turn.py run_tool`: "never side by side", after a Kayra concurrent batch typed into the wrong window; F19). When step 1 needs the owner's yes ("Close an app: always asks"), the result starts with `NOT DONE YET`, so `turn["stopped"]` is set and every later step returns "NOT DONE: … do the rest after their yes". The turn then ends (saved `cancelled`). But the owner's "yes" is handled by the control tier (`turn … -> control yes`, `conversation.py answer`), which only runs the stored action; **nothing goes back to Claude or to a queue to do "the rest"**. The promise "do the rest after their yes" is never kept. The same happens when step 1 is a WhatsApp check that runs in the background (22:52:16: "Once that's done I'll switch…").
- **Planned fix:** a per-turn **step queue** kept in the conversation state: when a step is "asked" (or a background check starts), store the remaining requested steps (tool name + arguments, as Claude gave them, or the original sentence); after the yes runs the action, run the queue in order through the same gate (each step still asks if it must), and say one line ("Closed WhatsApp. Now switching to workspace 1."). A "no" drops the queue and says so. The turn is saved `done`, not `cancelled`, when the question was asked (see F33). Do NOT run steps in parallel (the Kayra rule stays); the bug is the missing resume, not the serial order.
- **Files:** `jarvis/services/brain_turn.py` (`run_tool`), `jarvis/services/conversation.py` (`answer`, `current`),
  `jarvis/actions/` (the confirm path), `jarvis/brain/claude/agent.py` (how Claude is told about the rest).
- **Test:** (a) "close whatsapp and then switch to workspace one": after "yes" both ran, in that order, one spoken
  summary; (b) after "no" the workspace step is not run and Jarvis says so; (c) step 2 that needs its own question
  asks it after step 1; (d) two safe steps still run in order with no queue.

### F35 — "What's on my screen" takes 12 s and reads Jarvis's own overlay text · fixed 2026-11-21
- **What changed:** `hands/screen.py`: every layer whose name starts with `jarvis-` is left out of the OCR (only
  `jarvis-overlay` was; the speech bubble `jarvis-bubble` with Jarvis's own words was read). The action itself takes
  ~1.2 s; most of the 12 s total was speaking the answer. Test: `test_every_jarvis_layer_is_left_out_of_the_reading`
  (test_screen).
- **Seen:** 2026-11-20 23:01:54 `rule screen.describe`: total 12.0 s (action itself 1.2 s); the spoken text included the OCR of Jarvis's own just-said sentence: "arvis what's on ny screen lachine-Le … Study / Revision". At 23:02:44 "check out what's happening on workspace 6" took 13.5 s (workspace switch 1 s, then describe).
- **Likely cause:** the screen text is sent to the brain as one long OCR dump (garbled, with the overlay's live transcript in it); the answer waits for it. The overlay is in the picture being read.
- **Planned fix:** exclude Jarvis's overlay windows from the screenshot (grab only the active window or the chosen workspace's windows, `hyprctl clients`), and keep the spoken answer to the window title plus one summarised sentence; time each stage in the log.
- **Files:** `jarvis/actions/screen.py`, `jarvis/brain/fastpath/rules.py` (screen.describe),
  `jarvis/services/brain_turn.py`.
- **Test:** a screenshot with the overlay open does not contain its text; the answer is spoken within a stated time.

### F36 — "Switch to the Meet tab" was refused because WhatsApp was in front · fixed 2026-11-21 (tabs behind others too, since the v1.24 session)
- **What changed (2026-11-21, v1.24 session, the deferred part):** `window.focus_title` now also searches the Chrome tabs of every connected profile through Open Browser Use when no window shows the words in front (`actions/browser.py bring_tab`): exactly one tab → claimed, brought to the front (CDP Page.bringToFront), given back (ungrouped, never closed), then its window is focused; several → "Which one?". Rule "switch to the X tab". Claude's instructions updated. Test: `test_a_tab_behind_other_tabs_is_found_brought_forward_and_given_back` (test_browser). **Not tried live yet** (it would change your own tabs).
- **What changed (2026-11-21, second pass):** `window.focus_title` (Claude's window tool, op focus_title) focuses the one window whose title holds the words, which is the tab in front of a browser window ("switch to the Meet tab"). None or several matches are said, never guessed. A tab hidden behind others still needs the browser part (v1.20, on hold). Test: `test_a_window_is_found_by_words_from_its_title` (test_hands).
- **Seen:** 2026-11-20 13:46:29 "switch to meet tab": Claude tried `screen.click`, which the gate refuses while WhatsApp is in front ("WhatsApp is in front").
- **Cause:** there is no tool to pick a browser tab by name; that is the browser part (v1.20), on hold.
- **Done now:** Claude is told there is no such tool yet: focus the browser window and ask the user to pick the tab; never click to find a tab (`agent.py`). **Deferred** to v1.20 for a real tab switch.

### F38 — A background WhatsApp check re-opens WhatsApp after the owner closed it · fixed 2026-11-21
- **What changed:** `whatsapp/channel.py request(open_if_needed=…)`: only a request the owner made may open the app
  (F17). The real-time look passes `open_if_needed=False`, and a periodic check runs with `channel.BACKGROUND` set in
  its own task (`services/whatsapp.py _in_background`), so with no WhatsApp page they get Unavailable and skip the
  round quietly (the loop already logs "real-time WhatsApp look skipped"). The extra 10-minute pause was not needed: a
  closed WhatsApp now simply stays closed. Test:
  `test_background_work_never_opens_whatsapp_but_a_request_you_made_does` (test_whatsapp). Done in v1.30.
- **Seen:** 2026-11-21 09:43:30, 09:47:41 and 09:50:12 in `audit.jsonl`: `app.open` with `origin=whatsapp`, seconds after the owner closed WhatsApp or switched profile. The owner never asked. (Owner report: "I close WhatsApp and it opens again, many times".)
- **Likely cause:** `realtime_checks()` (`services/whatsapp.py`, every `REALTIME_EVERY_S` = 30 s) sends the `fresh` command; `channel.request()` finds no WhatsApp page and runs `_open_then_send()`, which calls the opener (F17) = `app.open WhatsApp`.
- **Planned fix:** only commands the owner asked for may open the app. Background work (`realtime_checks`, periodic checks) passes `open_if_needed=False`; if WhatsApp is not open, it skips that round quietly. Also stop the loop for 10 minutes after the owner closes WhatsApp by voice.
- **Files:** `jarvis/whatsapp/channel.py`, `jarvis/services/whatsapp.py`.
- **Test:** with no WhatsApp page, a real-time round sends no `app.open`; a voice "check my WhatsApp" still opens it.

### F39 — "Click join" on a Meet page fails: the screen-click is used where the page's own click should be · fixed 2026-11-21
- **What changed:** (1) "click X" (rule) now tries, in order: the page's accessibility tree on the tab in front, yours
  too (`web.click`, claimed for the click and given back), then OCR (`screen.click`), then the screen agent (v1.30); a
  way that can't find X hands over quietly, so a click never ends with only "I can't see" (`services/screen_agent.py
  click`). (2) "join this meet / join now" is the call's own Join button (`web.call op join`, `skills.CALL_BUTTONS`).
  Tests: `test_a_click_tries_the_page_then_ocr_then_the_screen_agent`,
  `test_click_join_now_presses_the_button_on_your_own_meet_tab`, `test_join_this_meet_is_the_calls_join_button`
  (test_screen_agent). **Not tried live yet.**
- **Seen:** 2026-11-21 09:48:34 to 09:48:52: "turn off my camera and click on the join button" ran `web.call camera_off` (ok) then `screen.click "join"` failed "I can't see 'join' on the screen"; "click on join now button" failed the same way; "join this meet" only ran `screen.describe` / `screen.read` and stopped.
- **Likely cause:** (1) `rules._screen` turns every "click X" into an OCR `screen.click`, even when a browser page is in front. (2) The Meet tab was opened by the owner, not by Jarvis, so OBU (Jarvis tabs only) cannot reach it. (3) After a failed click nothing tries another way.
- **Planned fix:** a "click X" turn first tries the page's accessibility tree (`browser` L2 click) on the tab in front; if that tab is not a Jarvis tab, say so and use the screen agent (F47 / v1.30); never end a failed click with only a description. Meet has named skills: `join`, `ask_to_join`, `camera_off`, `mic_off`.
- **Files:** `jarvis/brain/fastpath/rules.py`, `jarvis/brain/fastpath/web_rules.py`,
  `jarvis/actions/browser_agent.py`, `jarvis/browser/skills.py`.
- **Test:** "click join now" on a fake Meet tree clicks the "Join now" node; with no browser tab it falls back, not a
  bare failure.

### F40 — Screen share presses "Share screen" but never answers Chrome's chooser or the final Share button · fixed 2026-11-21
- **What changed:** Chrome's "Choose what to share" is drawn INSIDE the Chrome window (no new window, so the Enter
  path never ran and no page click reaches it). (1) No picker helper and no screen agent: said at once with the fix
  ("say 'set up screen sharing'", new asked action `share.setup`, undo puts the old picker back). (2) When stuck,
  ESCALATE hands Chrome's dialog (and a portal picker window) to the screen agent with an exact goal (pick the option,
  select the item, press Share); its click on Chrome's Share button is part of the share you said yes to
  (`screen.point` risk, only while `share.STATE["starting"]`). (3) The share button is never pressed twice. After the
  budget, presenting is checked once more. Tests: `test_chromes_in_window_dialog_is_answered_by_the_screen_agent`,
  `test_no_picker_helper_and_no_screen_agent_is_said_at_once`,
  `test_inside_a_share_only_chromes_share_button_is_pressed_unasked`,
  `test_nothing_happening_escalates_then_reports_within_the_budget_never_hangs` (test_share). **Not tried live yet**
  (needs a real call).
- **Seen:** 2026-11-21 09:49:22 to 09:49:52, `share-trace.json`: `PRECHECK picker not-installed`, `ARM request none (picker helper not set)`, `PRESS clicked "Share screen"`, `ESCALATE` pressed it again, then "nothing to press on the page"; failed after 25 s.
- **Likely cause:** Jarvis's xdph picker helper (`browser/share.py setup()`) is not installed, and Chrome's "Choose what to share" dialog is browser UI, not page content, so a page click cannot reach it.
- **Planned fix:** (1) at the start of a share, if `picker_status()` is `not-installed`, say so at once and offer `setup()` (asked, reversible) instead of failing after 25 s. (2) When no helper is set, use the screen agent (v1.30) to pick the tab / window / entire screen in Chrome's chooser and press its rounded Share button. (3) Do not press "Share screen" twice.
- **Files:** `jarvis/browser/share.py`, `jarvis/actions/share.py` (or where `share.start` lives), later the screen
  agent.
- **Test:** the not-installed state is reported in under 1 s with the fix offered; ESCALATE never repeats the same
  button.

### F41 — "Click on the search bar / search button" on YouTube fails; the sentence is read as one target · fixed 2026-11-21
- **What changed:** (1) a click target with " and " is never one OCR target; "click on the search bar/button and
  search X" = `web.search {query, here}` in the tab in front. (2) "search bar / box / field" means the page's search
  field and "search button" a button named Search (`skills.named`). (3) "click on the first result": web rules now
  come before the screen rules, so it is `browser.result`, which also works on the tab in front when it is yours.
  Tests: `test_click_the_search_button_and_search_is_one_search_not_one_click_target`,
  `test_elements_are_found_by_the_words_people_use` (test_screen_agent). **Not tried live yet.**
- **Seen:** 2026-11-21 09:45:06 "Click on the search button and search Singara Song" -> `screen.click` target "search button and search Singara Song"; 09:45:22 "click on the search bar" -> "I can't see 'search bar'"; 09:46:21 "Click on the first result" -> "I can't see 'result'".
- **Likely cause:** OCR only finds visible words; the search box has no text and the button is an icon. The rule has no split on "and".
- **Planned fix:** split "A and B" into two steps; "search bar / search box / search button" map to the page's `searchbox` / `button name=Search` in the accessibility tree; "first result" maps to `browser.result`. On a non-Jarvis tab use the screen agent.
- **Files:** `jarvis/brain/fastpath/rules.py`, `jarvis/browser/skills.py` (YouTube),
  `jarvis/actions/browser_agent.py`.
- **Test:** "click on the search bar and search X" types X into the YouTube search box and submits.

### F42 — "In YouTube search X" runs `web.search`, which may not search inside YouTube · fixed 2026-11-21
- **What changed:** `web.search` searches in the tab in front when it is that site (your own YouTube tab too: claimed,
  sent to the results page, given back), else in a new Jarvis tab, and the answer says which ("…in the tab in front" /
  "…in a new tab"). Rules: "in YouTube search X", "search X in YouTube". Any other site in front with here=true: typed
  into its search box. Test: `test_in_youtube_search_uses_the_youtube_tab_in_front` (test_screen_agent). **Not tried
  live yet.**
- **Seen:** 2026-11-21 09:45:52 to 09:45:56: `web.search (claude) done: ok`; the owner saw no search on YouTube.
- **Likely cause:** `web.search` opens a Google search (v1.23); there is no "search inside this site" in it, or the YouTube tab was not Jarvis's.
- **Planned fix:** "search X on / in YouTube" opens `youtube.com/results?search_query=X` in the front tab, or types into the page's search box; say which tab was used.
- **Files:** `jarvis/browser/skills.py`, `jarvis/actions/web.py` (or its current file).
- **Test:** the URL / typed text is checked; the result says "searched YouTube for X".

### F43 — A low-confidence speech result is acted on as a click or a search term · fixed 2026-11-21
- **What changed (owner's choice: below 0.80):** `services/conversation.py`: a rule request whose free words (a click target, search words, a Google query) were heard below `CHECK_WORDS_BELOW` = 0.80 asks "I heard \"X\". Is that right?"; yes runs it as heard, no drops it. Adding song words to the keyterms on request was not built (vocab.txt already takes them). Test: `test_a_search_heard_unsurely_is_checked_first_and_a_sure_one_runs` (test_screen_agent).
- **Seen:** 2026-11-21 09:45:06 conf 0.729 "Singara Song"; 09:45:52 conf 0.742 "tom he who song" -> `web.search` ran with the wrong words.
- **Planned fix:** for actions that use a free-text name (song, search, click target), below conf 0.8 say "I heard X, is that right?" first. Add the owner's song/artist words to the keyterms when asked.
- **Files:** `jarvis/services/conversation.py`, `jarvis/stt/repair.py`.
- **Test:** a search at conf 0.74 asks first; at 0.9 it runs.

### F44 — "Open Chrome in workspace 4 with my work profile" opens it on the wrong workspace, twice · fixed 2026-11-21
- **What changed:** rule "open chrome (in workspace N) (with my X profile)" -> `browser.open {url google.com, profile,
  workspace}`; after the page opens, the Chrome window showing it is moved to the workspace, Jarvis goes there, and
  the move is checked (`actions/browser.py _place`; a move that didn't happen is said). Tests:
  `test_open_chrome_in_workspace_4_moves_its_window_there` (test_screen_agent), routing tests updated. **Not tried
  live yet.**
- **Seen:** 2026-11-21 09:46:48 to 09:47:12: `workspace.go`, `browser.open`, then the owner had to say "chrome isn't open in workspace so open with my work profile" -> `app.open` and `browser.open` again.
- **Likely cause:** `browser.open` starts Chrome in the current workspace without waiting for the window, and the window rule for the target workspace is not applied.
- **Planned fix:** `browser.open` with a workspace opens the window there (Hyprland `exec [workspace N]` or a move after the window appears) and checks it.
- **Files:** `jarvis/actions/browser.py`, `jarvis/browser/obu.py`, `jarvis/hands/hyprland.py`.
- **Test:** the window ends in the asked workspace (fake Hyprland).

### F45 — Profile names look mixed up: "open work profile" connected Personal and Work together · fixed 2026-11-21
- **What changed (owner confirmed Default = Personal, Profile 1 = Work):** names already come from Chrome's `Local State`, and only the asked profile is launched (`--profile-directory=Profile 1`). Chrome itself brought up Personal too (a running app or restored window there). The log now names the folder with the name ("Work (Profile 1) connected") and says which profile was asked and what else Chrome has open (`obu.ensure`, `obu.heartbeat`). Tests: `test_opening_work_launches_only_work_and_the_log_says_which_was_asked`, heartbeat test (test_browser).
- **Seen:** 2026-11-21 09:42:58 "opening a chrome window in profile Profile 1" followed by "Personal connected" and "Work connected" in the same second; 09:47:58 the same profile was called "Work" by the owner and "Profile 1".
- **Planned fix:** check `profiles.py` names against Chrome's `Local State`; open only the asked profile; log which one connected. Confirm with the owner first whether Default = Personal and Profile 1 = Work.
- **Files:** `jarvis/browser/profiles.py`, `jarvis/browser/obu.py`.
- **Test:** "open my work profile" connects only Profile 1.

### F46 — Open Browser Use can only touch Jarvis's own tabs, so a Meet / YouTube tab the owner opened cannot be clicked or read · fixed 2026-11-21 (design)
- **What changed:** a tab you opened is now used for the one step you ask (`web.click`, `web.search`,
  `browser.result`: claimed through OBU, given back at once, never closed), and the screen agent (v1.30) moves the
  real pointer for anything else (Chrome's dialogs, other apps). No standing "use this tab" hand-over was needed.
- **Seen:** 2026-11-21 09:48 (Meet opened by the owner by hand): OBU route unusable, OCR route failed (F39).
- **Why:** by design (`browser/obu.py`: "never closes or reuses your tabs"). OBU controls Chrome through its extension and CDP (`Input.dispatchMouseEvent`); it never moves the real pointer, and it cannot reach Chrome's own dialogs (the share chooser, permission prompts) or other apps.
- **Planned fix:** an ASKED, per-tab hand-over ("use this tab"); the visible screen agent (v1.30) for anything else.

### F47 — OCR reads nothing anywhere: Jarvis's see-through input layer hides every word · fixed 2026-11-21
- **What changed:** `hands/screen.py SEE_THROUGH = {"jarvis-input"}`: the transparent full-screen layer (only the
  character's box takes clicks) is no longer counted as "Jarvis's overlay". Tests:
  `test_the_full_screen_input_layer_does_not_hide_the_words`, F35's test updated (test_screen). Live after the fix:
  378 words read from the same window, "Claude" found 3 times.
- **Seen (live test, 2026-11-21 ~10:20):** `usertests/screen.py` read the Claude window: Tesseract found 405 words (381 confident), and 0 were kept. Hyprland's layers: `jarvis-input 0 0 1440 900` (full screen) and `jarvis-overlay 1292 329 144 114`.
- **Cause:** F35's fix (11-20) skipped every layer whose name starts with `jarvis-`, which includes the full-screen `jarvis-input`, so every word on screen looked "on the overlay". Since then every OCR click ("click join now", "click on the search bar") and every "what's on my screen" read nothing, which is part of why F39 and F41 failed. It would also have refused every screen-agent click ("that point is on Jarvis's own overlay").

### F48 — Every turn waits a fixed 0.3 s after the key comes up · fixed 2026-11-21
- **What changed:** `stt/listen.py _tail()`: no tail when the last 0.25 s before release were already quiet; otherwise
  listening stops at the first 0.15 s of quiet (at most `stt.tail_s`). The tail is logged in the turn's timings
  (`tail`). Test: `test_the_tail_ends_at_once_when_you_had_finished_and_waits_while_you_speak` (test_stt). **Measure
  on your next session:** `final_after_release` should drop from ~540 ms toward ~250 ms.
- **Seen (log + turns.jsonl):** text arrives 514-570 ms after release when the cloud is confident (09:42 to 09:49, 20 turns); before the hearing upgrade it was 56-185 ms (04:07: 56 ms). `stt.tail_s` = 0.3 s is slept on every turn, even when the owner had already stopped speaking.
- **Planned fix:** an adaptive tail in `stt/listen.py stop()`: if the last 250 ms before release were already quiet (peak under `SPEECH_PEAK_DB`), no tail; otherwise keep listening until 150 ms of quiet, at most `tail_s`. Log `tail_ms` in the timings.
- **Files:** `jarvis/stt/listen.py`, `jarvis/audio/` (level of the last chunks).
- **Test:** a recording that ends in silence stops at once; one that ends mid-word waits for the quiet (fake source);
  the measured `final_after_release` median on the owner's next session drops from ~540 ms toward ~250 ms.

### F49 — Long silences while a brain turn or a long action works · fixed 2026-11-21
- **What changed:** (1) `brain_turn.with_ack`: a Haiku turn silent for 1.5 s says "On it." once, inside the same voice
  stream (never over the answer; Sonnet already says "Let me think about that."). (2) `Gate.on_slow`: an action still
  running after 2.5 s says "Working on it." once, unless Jarvis is already speaking. (3) Progress lines from long
  actions (`registry.progress`, wired in main.py): "Opening Chrome in Work.", "Pressing share.", "Answering Chrome's
  share dialog.", and the screen agent's "Clicking Join now.". Not done: Claude's stream milestones in the log (the 44
  s gap stays unexplained; reopen if it is seen again). Tests:
  `test_a_silent_brain_says_on_it_once_and_a_quick_one_does_not`, `test_a_slow_action_says_working_on_it_once`
  (test_conversation).
- **Seen:** 09:42:13 "open my work profile chrome": 44 s from the turn to Claude's first tool call, 49.5 s before the first word (a cold Claude answers in 3.6 s, measured live; the tool server imports in 47 ms, measured live; the log has nothing in between). 09:49:26 "yes" to the share: 26.9 s of silence, then the failure. Brain turns with tools: 6-16 s before the first word (median 2.9 s, p90 6.6 s over the last 117 brain turns).
- **Planned fix:** (1) if a turn has said nothing after 1.5 s, say a short "On it." once (earcon + 2 words; never twice; not for a question being asked). (2) Long actions report progress through a small `progress(text)` hook spoken at most every 5 s: the share states ("Pressing share…", "Answering Chrome's dialog…"), the screen agent's steps ("Clicking Join now…"), browser.open waiting for Chrome ("Opening Chrome…"). (3) Log Claude's stream milestones per turn (first token, each tool_use arriving, each MCP relay) so a 44 s gap can be explained next time.
- **Files:** `jarvis/services/brain_turn.py`, `jarvis/services/speaking.py`, `jarvis/brain/claude/agent.py`
  (milestones), `jarvis/actions/share.py`, `jarvis/services/screen_agent.py`.
- **Test:** a fake brain that is silent for 2 s gets exactly one "On it."; a fake share reports its states; the turn
  record has the milestone times.

### F50 — A "yes" waits for the second ear: 0.9-1.2 s for one word · fixed 2026-11-21
- **What changed:** `Listener.is_answer` (set by the conversation): with a question open, a cloud text that the
  control words read as yes or no is used at once (referee "an answer to the open question"); Groq's answer is still
  logged. Test: `test_a_plain_yes_to_an_open_question_does_not_wait_for_the_second_ear` (test_stt).
- **Seen:** 09:43:46 "Yes." 898 ms, 09:45:06 1141 ms, 09:46:21 755 ms, 09:49:27 "Yes." 1209 ms after release, each "[referee: both agree; the cloud was unsure]". Short words always score low with the cloud, so Groq is waited for, then they agree.
- **Planned fix:** while a yes/no question is open, a cloud text that is clearly a yes or no word (the control matcher's list) is used at once: the referee is skipped (Groq's answer is still logged for measurement). Anything else still waits for the referee (F1's safety: an unsure send stays asked again).
- **Files:** `jarvis/stt/listen.py` (`_referee`, a hook for "a question is open"), `jarvis/services/conversation.py`.
- **Test:** question open + cloud "Yes." at 0.6 returns without waiting for a slow fake Groq; no question open =
  unchanged.

### F51 — The screen agent's look takes 6.7 s (a cold Claude process every step) · fixed 2026-11-21
- **What changed:** (1) `agent.Vision`: one warm look-only process per model for the whole task
  (`orchestrator.vision/look`); measured live: 2nd look 3.3 s against 6.9 s cold. (2) A "click X" starts that process
  while the page and OCR ways are tried, so the first look rarely pays the CLI start (~3.5 s). (3) The picture is a
  JPEG (quality 75): 150 KB against 454 KB. Not done: OCR words as hints (OCR costs ~1.2 s per look; not worth it
  yet). Tests: the screen-agent tests (fake look); live timings in v1.30.md.
- **Seen (live test, 2026-11-21):** `usertests/screen.py --look`: picture 272 ms, Haiku's look 6667 ms (it answered correctly: it would not press the stop button). With up to 8 steps a task could take a minute.
- **Planned fix:** (1) one warm vision process per task (stream-json, no tools, like the brain's own process) instead of a new `claude -p` per look: saves the CLI start (~2-3 s); (2) send a JPEG (quality ~70) instead of PNG (454 KB): fewer tokens; (3) give the OCR words with their boxes as a hint, so the model can answer with a word's box instead of guessing pixels. Measure each with `--look`.
- **Files:** `jarvis/services/screen_agent.py`, `jarvis/brain/orchestrator.py`, `jarvis/brain/claude/agent.py`,
  `jarvis/hands/screen.py`.
- **Test:** two looks in one task start one process (fake CLI); the JPEG path keeps the click point exact; `--look`
  timing recorded (target ≤ 3 s).

### F52 — A brain turn that only acted says nothing · fixed 2026-11-21
- **What changed:** `brain_turn.answer`: a turn whose tools finished and that said nothing says "Done: <what each
  did>." (at most three); a turn that asked a question stays quiet (the question was said). Test:
  `test_a_brain_turn_that_only_acted_says_what_it_did` (test_conversation).
- **Seen:** 09:46:08 "close the current youtube tab and switch to next youtube app": both tools ran (`input.keys` ctrl+w, `window.focus_title`), the reply was empty, so the owner heard nothing. 09:49:20 the share question was asked but the turn's own reply was empty too.
- **Planned fix:** when a brain turn ran tools that finished and produced no words, Jarvis says a short line from the tool results ("Done: closed the tab, switched to YouTube."), and the done sound plays. A turn that asked a question says nothing more (the question was said).
- **Files:** `jarvis/services/brain_turn.py`, `jarvis/brain/claude/tools.py` (`result_text`).
- **Test:** a fake brain that calls two tools and returns "" gets one spoken "Done: …" line.

### F53 — The hearing session is cold when an answer is expected · fixed 2026-11-21
- **What changed:** `Listener.prewarm()`, called on every gate question (`conversation._gate_event` "confirm"): the
  cloud session opens ahead and is kept for the answer; a turn that starts while it is still opening takes it (never a
  second session, F5). Test: `test_a_question_warms_the_hearing_once_and_a_turn_takes_that_session` (test_stt).
- **Seen:** after 30 s idle (`stt.keep_open_s`), the cloud needs ~1.2 s to connect (median of 70 turns: 1224 ms). A short answer ("yes", 1-2 s of speech) then waits for the connection. Jarvis knows an answer is coming every time it asks a question.
- **Planned fix:** when Jarvis asks a yes/no question (gate "confirm" event) or ends a sentence with "?", open (or keep) the cloud session for the next 30 s, so the owner's answer starts on a warm session.
- **Files:** `jarvis/stt/listen.py` (`warm()`), `jarvis/services/conversation.py` (`_gate_event`).
- **Test:** a confirm event warms the listener (fake session opened once); no question = no extra session (F5 still
  holds: only one at a time).

### F55 — "Send all one by one" to the WhatsApp offer went to Claude · fixed 2026-11-21
- **What changed:** `whatsapp_words.ONE_BY_ONE_ANY / SEND_ALL_ANY` are matched anywhere in the answer; when both are
  said, one by one wins (each reply is read back before it goes). Test:
  `test_send_all_one_by_one_goes_through_them_one_by_one` (test_whatsapp_reply).
- **Seen:** 2026-11-21 10:51:09 "send all one by one" (conf 0.87): the offer's exact word lists had neither, the loop stepped aside, and Claude asked "do you mean the screen share again, or messages to a WhatsApp group?".

### F56 — A WhatsApp check held during a call hides from Claude, and its unheard offer takes the next "yes" · fixed 2026-11-21
- **What changed:** (1) `whatsapp_reply.hold()`: an offer made while Jarvis couldn't speak is kept but not waiting
  (`active()` is False), so a "yes" meant for anything else is never taken by it. (2) It starts when it is said
  (`unhold()` after "While you were away…") or when the owner asks for the replies ("send all", "one by one", "reply
  to them"): Jarvis first says what the check found, then goes on. (3) Claude's snapshot now says a check finished
  while Jarvis couldn't speak, what it found, and which words start the replies (`check_state`, was cleared). Tests:
  `test_a_held_offer_never_takes_a_yes_meant_elsewhere_and_asking_for_it_says_it_first`,
  `test_a_check_held_during_a_call_is_told_to_claude` (test_whatsapp_reply).
- **Seen:** 10:49:56 "WhatsApp check kept for later (in a call)" (1 draft held, 4 items in group 7); 10:51:09 the owner's "send all one by one" reached Claude, which knew nothing of the check (F55 too). The armed offer would also have taken the next bare "yes" for one-by-one.

### F57 — Loading the local speech model ahead froze Jarvis for 3.6 s · fixed 2026-11-21
- **What changed:** `stt/listen.py _preload_if_late`: on a short clip the local model loads only when the cloud still
  has no text 0.7 s after release (an empty cloud answer takes ≥1.2 s, so the load still starts in time when it is
  needed). Tests: `test_the_local_model_is_not_loaded_when_the_cloud_answers_in_time`, F16's test updated (test_stt).
- **Seen:** 10:49:00 "yes" was heard by the cloud in 0.54 s; at 10:49:04 `local speech model loaded in 4686 ms` and `event loop was blocked for 3611 ms`, during the screen share. The load (onnxruntime) holds the CPU even in a worker thread.

### F58 — "Share my entire screen on this meet" went through Claude (12.6 s) · fixed 2026-11-21
- **What changed:** the share rule accepts the call's name ("on / in this meet, meeting, call, zoom, teams, discord")
  and "start sharing my screen". Test: `test_share_on_this_meet_is_a_rule_and_an_empty_search_opens_google`
  (test_conversation).
- **Seen:** 10:48:43: 11.3 s until Claude asked the share question (first words 12.7 s).

### F59 — "Open chrome on my work profile" opened a Google search for nothing · fixed 2026-11-21
- **What changed:** `browser.open` with neither address nor words opens google.com (the question says "open Chrome in
  the work profile"); the sentence itself is now a rule (F44's), so it no longer goes through Claude. Same test as
  F58.
- **Seen:** 10:48:25: Claude called `browser.open {profile: work, query: ""}` -> "open a Google search for \"\" in the Work profile".

### F60 — A share is called "sharing" while the system's picker has opened a second time · fixed 2026-11-21
- **What changed:** `actions/share.py`: (1) after VERIFY, `_no_picker_left` watches Hyprland's window list (exact, no
  picture) for up to 10 s; a picker that opens again is answered (the screen agent, goal `picker_goal`), at most 3
  times; only when none has been open for 2 s is "You're sharing …" said; one that can't be answered is said as such.
  (2) A picker that opens during OBSERVE is answered at once (it waited 4 s for ESCALATE before). (3) The picker
  helper's request answers up to 3 portal requests of one attempt (`REQUEST_USES`, was one-shot) and is withdrawn when
  the attempt ends. (4) The screen agent's share goal says the picker may open twice. Tests:
  `test_a_picker_that_opens_again_after_presenting_is_answered_before_sharing_is_said`,
  `test_a_picker_that_cant_be_answered_is_never_called_sharing`,
  `test_one_request_answers_chromes_two_portal_requests_then_is_used_up` (test_share).
- **Seen (owner's screenshots, 2026-11-21 11:14-11:15):** the screen agent picked Entire Screen, answered the "Windows / Outputs / Region" picker and pressed Share; Meet showed "You, presenting" and Jarvis said "You're sharing your entire screen (eDP-2)", but the picker had opened again (Chrome asks the portal once for its dialog's preview and once for the stream) and was left for the owner.

### F61 — Typing into Chrome / Electron apps may drop letters; a typed newline sends · fixed 2026-11-21
- **What changed:** `keymouse.type_text`: outside a terminal the text is pasted (`wl-copy --sensitive`, Ctrl+V) and
  the owner's clipboard is put back (unless they copied something meanwhile); terminals still get `wtype`. Test:
  `test_text_is_pasted_outside_terminals_and_the_clipboard_is_put_back` (test_hands).
- **Found in Auren** (its live lesson: Discord typed "This is from Aure The permissions"). Jarvis typed with `wtype` up to 2000 characters, so the screen agent's typing into YouTube or Meet was at risk.

### F62 — "Press ctrl+2" (go to tab 2) does nothing in Chrome · fixed 2026-11-21
- **What changed:** `keymouse.press_keys`: a modifier with a digit is pressed by physical key on Jarvis's own uinput
  device (`KEY_CODES`, released in a `finally`, also by `release_all`); other shortcuts stay one `wtype` call; no
  uinput = `wtype` as before. Test: `test_ctrl_and_a_digit_are_pressed_as_real_keys` (test_hands).
- **Found in Auren:** wtype's keys sit on made-up keycodes, and Chromium reads the keycode for Ctrl+1..9.

### F63 — A confirmed screen-agent click isn't re-checked after the yes · fixed 2026-11-21
- **What changed:** the screen agent pins each click to the window in front and the window under the point
  (`hyprland.window_at`); `screen.point` checks both just before it clicks, so a "yes" given after the screen changed
  never clicks something else ("ask me again so I look at the screen again"). Test:
  `test_a_confirmed_screen_click_lands_only_where_it_was_decided`,
  `test_the_window_under_a_point_is_the_topmost_on_a_showing_workspace` (test_hands).
- **Found in Auren** (`_same_screen`): a safety gap in v1.30's first build.

### F64 — "Open X on workspace N" works only for Chrome; a showing scratchpad catches new windows · fixed 2026-11-21
- **What changed:** `app.open {name, workspace}` (and Claude's apps tool op open with workspace): the window is moved
  there, Jarvis goes there, and the move is checked (F44 did this for Chrome only); a showing special workspace (the
  scratchpad) is hidden before an app starts (`hyprland.hide_special`). Tests:
  `test_an_app_opened_on_a_workspace_is_moved_there_and_checked`,
  `test_a_showing_scratchpad_is_hidden_before_an_app_opens` (test_hands).
- **Found in Auren** (`launch_app`, `hide_scratchpad`).

### F65 — After stop-and-start, the share button opened nothing and the screen agent said "done" until time ran out · fixed 2026-11-21
- **What changed:** `actions/share.py _escalate`: when the screen agent clicked nothing ("done" with no step: no
  dialog was open), the share button is pressed once more; while a dialog is open it still isn't pressed twice (F40).
  Test: `test_a_first_press_that_opened_nothing_is_pressed_again` (test_share).
- **Seen:** 11:36:43 PRESS "Share screen" -> 11:36:50 agent stuck (Haiku) -> done (Sonnet, no click) twice -> 11:37:08 failed after 25 s. The share at 11:35:25 had worked (eDP-2 thumbnail, then Share, VERIFY, no picker left).

### F66 — The hands-free mic heard Jarvis's own progress line as a request · fixed 2026-11-21
- **What changed:** `conversation.progress`: in hands-free mode a progress line ("Clicking …") is only shown (bubble,
  captions), never spoken. Test: `test_progress_lines_are_only_shown_in_hands_free_mode` (test_conversation).
- **Seen:** 11:35:38 "Clicking EDP, do screen photo now." (groq, conf 0.52) became a Claude turn that took a screenshot, during the share.

### F67 — "Play the second result" on YouTube opened the first song again · fixed 2026-11-21
- **What changed:** `browser/look.py`: on youtube.com/results the results are the real videos in order
  (`YOUTUBE_RESULTS`: video renderers by video id; Mix/radio lockups, Shorts and ads left out); the generic list
  counted the first song's "Mix" playlist as result 2 (its link differed only in a tracking parameter). Checked live
  in a Jarvis tab: 1 "तुम ही हो …", 2 "Tum Hi Ho 8K Full Song", no Mix. A YouTube result says "Playing …". Test:
  `test_youtube_results_are_real_videos_and_the_second_one_plays` (test_screen_agent).

### F68 — "Play the second result" went to Claude, which asked instead of playing · fixed 2026-11-21
- **What changed:** rule "play / watch / open / click the Nth result / video / song (on YouTube)" -> `browser.result`
  (works on the tab in front, yours too, since F41). Claude's browser tool now says op result works on the tab in
  front, the user's own included (it believed it could only touch its own tabs and answered "I can't see a search
  results list"). Live through the daemon 11:41: rule in ~2.5 s, "Playing आशिकी 2 का गाना तुम ही हो …". Test:
  `test_play_the_second_result_is_a_rule`.
- **Seen:** 11:25:03 "play the second result" -> Claude (cut off); 11:25:21 "play the second result in youtube" -> screen.describe, then "What should I search YouTube for?".

### F69 — A "yes" to a question Claude asked in words got "There's nothing waiting for an answer" · fixed 2026-11-21
- **What changed:** `conv.brain_said` keeps the brain's latest words (even a reply cut off); `controls.answer`: with
  no gate question open, a yes/no within 60 s of the brain asking something ("?") is sent to the brain as the answer
  ("Yes." / "No."), once. Test: `test_a_yes_to_a_question_the_brain_asked_in_words_goes_back_to_the_brain`
  (test_conversation).
- **Seen:** 11:25:13 "yes" (conf 0.95) after Claude's spoken question -> "There's nothing waiting for an answer."

### F70 — "No, skip" heard as "no escape" became a WhatsApp reply "no escape" · fixed 2026-11-21
- **What changed:** `whatsapp_reply._confirm`: after a read-back, "no" + a skip word (skip, next, escape, es que …)
  declines and goes to the next message; "no" + a stop word ends the loop; neither is ever a new reply. Test:
  `test_no_escape_after_a_read_back_is_a_skip_not_a_reply` (test_whatsapp_reply).
- **Seen:** 11:27:19 "no escape" -> DECLINED the draft and asked `Send "no escape" to Alumni Core Team …?`.

### F71 — "Pause the video" failed with "no media player is open"; a search read out a raw address · fixed 2026-11-21
- **What changed:** "pause / play the video" with no system media player pauses the YouTube tab's own player
  (`web.youtube`); a site search answers "Searched YouTube for X in a new tab." (no "Opened https://…" when the title
  isn't drawn yet). Test: `test_pause_the_video_pauses_youtube_when_no_media_player_shows`.
- **Seen (live test 11:41-11:42):** `media.control failed: no media player is open` while the video played; "Opened https://www.youtube.com/results?search_query=tum+hi+ho." was spoken.

### F72 — Asked from another workspace, Chrome's share dialog opened out of sight and the share failed · fixed 2026-11-21
- **What changed:** `actions/share.py` FRONT step: before pressing Share, the call's tab is brought to the front of
  its window and that window onto the screen (`World.bring_forward`: CDP bringToFront, then the Chrome window whose
  title is the tab's); after a verified entire-screen share Jarvis goes back to the workspace you were on (your work
  is what you share). The trace says where it was. Tests:
  `test_the_call_is_brought_on_screen_first_and_a_screen_share_goes_back_to_your_workspace` (test_share).
- **Seen:** 11:34:38 and 11:36:43 (Meet in Personal on workspace 4, the owner on another workspace): PRESS, then the screen agent "stuck" (Haiku) and "done" without a click (Sonnet), twice, then failed at 25 s. 11:35:25, in the same tab while it was on screen, worked. Checked live: Meet's window is on workspace 4 while WhatsApp is on 3; window and tab titles match ("Google Meet - Google Chrome" / "Google Meet").

### F73 — The screen agent called a share "done" when it had done nothing · fixed 2026-11-21
- **What changed:** the share goal now says: done only after pressing Share or when the call shows you are presenting;
  nothing visible = stuck, and say what you see. The agent counts its clicks (`screen_agent.LAST`); the share presses
  its button again when the agent clicked nothing (F65, now also when the agent is stuck), and never more than once.
  Each look's reason is logged (`screen agent step …: click X in 2.1 s (why)`).
- **Seen:** 11:34:49, 11:36:54, 11:37:02 "screen agent step 2 (sonnet): done" with 0 clicks, read by the share as success of the escalation.

### F74 — The share trace kept only the newest attempt, with no result · fixed 2026-11-21
- **What changed:** `Trace.save(result)`: `logs/share-trace.json` (the last attempt) now records the result, and
  `logs/share-traces.jsonl` keeps the last 20 attempts; the screen agent's steps and reasons are in the ESCALATE /
  AFTER notes; `python run.py share trace` shows the last attempt and the recent results. Test:
  `test_every_attempt_is_kept_in_the_trace_history` (test_share).
- **Seen:** the trace file showed only 11:37:08 (a failure); the successes at 11:14, 11:15 and 11:35, and the same failure at 11:34, were only in jarvis.log.

### F75 — "Open Browser Use started debugging this browser" stays on screen for good · fixed 2026-11-21
- **What changed:** Jarvis now ends Open Browser Use's turn (`obu.end_turn`, the extension's own `turn-ended`) at the
  end of every Jarvis turn that drove Chrome (browser / web / share actions, in the background) and before giving a
  tab back. That detaches Chrome's debugger from Jarvis's tabs, which is what removes the bar (the extension's code
  says so); the next command attaches again by itself. No Chrome setting is changed (a flag that silences the bar
  would hide a security warning). Tests: `test_a_turn_that_used_the_browser_ends_open_browser_uses_turn`
  (test_conversation).
- **Seen:** owner's screenshot and report 2026-11-21 ("it always shows when I share any tab or anything"). Cause: Jarvis attached for each step and never ended the turn, and a tab given back was detached only at the very end of a share.
- **Seen again:** 2026-11-22: the bar no longer stays, but it flashes on every command (attach, then detach at the end of the turn). See F119.

### F76 — Open Browser Use's drawn cursor stays on the Meet page after a share · fixed 2026-11-21
- **What changed:** `browser/share.release` ends the turn while the tab is still Jarvis's, then gives it back: the
  extension's `turnEnded` sends "hide the cursor" to the session's tabs, while `finalize-tabs` (what releasing did
  alone) detaches but leaves the last cursor painted on the page. Test:
  `test_giving_a_tab_back_ends_the_turn_first_so_the_drawn_cursor_is_hidden` (test_share). **Not checked live yet**
  (Chrome wasn't running when it was built).
- **Seen:** owner's screenshot 2026-11-21: a white arrow with a dark outline (the extension's `content-cursor.js` overlay, not the system pointer) left on the Meet tiles after the share started.

### F77 — WhatsApp checked and spoke by itself with "Watch my groups" off · fixed 2026-11-21
- **What changed (owner's choice: one switch for both):** `services/whatsapp.py realtime_due` now also needs "Watch my groups" (`periodic.enabled`), so off means no checks by itself at all, periodic or real-time; turning it off also drops what such a check kept to say later (and its held offer), and held words are said only while watching. The web UI text says so. `realtime.enabled` stays as an inner setting (on). Test: `test_watch_my_groups_switches_the_real_time_checks_too` (test_whatsapp_reply).
- **Seen:** checks nobody asked for at 11:26, 11:49 (digest said) and 11:56 (kept for later, in a call), with periodic checks off. They were the real-time checks (D131: every 30 s, 14 of 15 groups in auto), on by their own setting with no switch in the web UI; the owner flipped "Watch my groups" on and off at 11:58 to stop them, which changed nothing.

### F78 — "Open Chrome with my work profile" shows "About" and a blank page, then fails · fixed 2026-11-21 (partly: see note)
- **What changed (ported from Auren's browser code):** `obu.open_tab` tries once more after 1 s when Chrome gives no tab id; `obu.call` re-scans and retries once when a profile's socket is dead (waits up to 3 s for the new socket). Tests: `test_a_missing_tab_id_is_tried_once_more_and_a_second_failure_is_said`, `test_a_dead_socket_is_rescanned_and_the_command_tried_again` (test_browser). **Note:** not checked live; if the Work window still shows a blank page after both tries, `ensure()` must also test the socket (still to do).
- **Seen:** 2026-11-21 12:51:35 and 12:56:35 (`rule browser.open`): `browser: createTab response did not include numeric tab id`, then the "crashes its head" mishap. Work (Profile 1) was listed as connected since 12:46:15 (a Chrome session restore after the reboot), so Chrome was not launched; the owner saw a restored "about" / blank window that Jarvis never loaded a page into. At 12:37 the same request worked because the window was freshly launched.
- **Likely cause:** `obu.ensure()` trusts the "connected" flag and never tests the socket; the Work extension connection is stale (service worker asleep or its window gone), so `open-tab` returns no tab id. `obu.open_tab()` has no retry and no fallback.
- **Planned fix:** (1) when `createTab` gives no id, re-scan fresh, launch Chrome in that profile with the URL, wait for the extension, and try `open-tab` once more; (2) say plainly what failed if it still does; (3) never leave a blank window open after a failure.
- **Files:** `jarvis/browser/obu.py` (`ensure`, `open_tab`), `jarvis/actions/browser.py` (`_open`).
- **Test:** a fake `command` that returns no tab id once: the open retries and succeeds; twice: a clear spoken
  failure.
- **Found in Open Browser Use's code (2026-11-21, `~/Documents/open-browser-use`):** the "About" / blank page is OBU's own `createTab` (`apps/chrome-extension/background.js:348`, `createBackgroundTab` at 1424): it always opens an `about:blank` tab in the focused (or first) window, and if Chrome has no normal window it creates a whole new window with `about:blank`. The CLI's `open-tab` (`cmd/open-browser-use/main.go:1445`) then loads the URL with `Page.navigate`; if anything fails between those two steps the blank tab or window stays. "createTab response did not include numeric tab id" is raised at `main.go:1455` when the extension's reply has no `id`; OBU gives no reason. Auren retries it once after 1 s (`hands/browser.py browser_open`); Jarvis now does too (see F94 for the leftover blank tab).

### F79 — "Open my email" went to the Personal profile when the owner's mail is in Work · fixed 2026-11-21
- **What changed:** with no profile named, `profile_for` keeps to the profile of Jarvis's current tab (`CURRENT`), and
  only with no Jarvis tab uses the default setting (Personal, the owner's choice). A named profile always wins. Test:
  test_with_no_profile_named_jarvis_keeps_to_the_profile_it_is_working_in. The "say so after a failed open in X" part
  is covered by F78's spoken failure.
- **Seen:** 2026-11-21 12:51:59 to 12:52:09: `web.page` launched Personal (Default). The owner then had to say "check my email on my work profile" (12:52:49). Also "open Chrome on my Work Profile" at 12:51:35 had just failed (F78), so Claude took the other profile.
- **Likely cause:** with no profile named, `profile_for` picks the default (Personal); the failure of F78 and the last-used profile are not considered.
- **Planned fix:** when the last browser action was in a profile, use it for the next page request unless a profile is named; after a failed open in profile X, say so instead of switching silently.
- **Files:** `jarvis/actions/browser.py` (`profile_for`), `jarvis/brain/claude/tools.py`.
- **Test:** open in Work, then "open my email": Work is used.

### F80 — `browser.click` fails with "that element changed since the page was read" and the turn ends · fixed 2026-11-21
- **What changed (second pass, owner's choice):** clicks and typing now name an item by its NUMBER from the last read or by WORDS of its label (Auren's way, `page.target`), always against the latest read; the pinned-ref name re-check and `_find_again` were removed, so a re-drawn page can no longer say "changed since the page was read". The risky-word check (Send, Pay, Delete …) still asks first, but it no longer re-checks the element after the yes. Argument `ref` became `target` (`browser.click`, `browser.type`, the brain tool); read output shows `[12] button "Send"`. Tests: number, label words and missing item in test_browser_agent.
- **First pass (replaced):** the real cause was the name check in `browser_agent._click`: the snapshot stores names cleaned and cut to 100 characters, but the live name was compared raw, so any long name (a Gmail row, a Sheets result) always counted as "changed". `page.same_name` compares them the same way; if the name really changed, `_find_again` takes a fresh look and uses the one element with the same role and name (else refuses as before). `act.click` also no longer presses what covers the element (Auren's aim): it uses a script click instead. Tests in test_browser_agent: long name, renamed element found again, two twins refused, covered / uncovered click.
- **Seen:** 2026-11-21 12:38:15 (Google Sheets search) and 12:55:15 (Gmail, opening the Coding Club mail).
- **Likely cause:** the page re-renders between `browser.read` and `browser.click`; the stale-element guard fails the action and Claude does not read again.
- **Planned fix:** on this error the tool re-reads the page, re-finds the element by its role and name, and clicks once; if it is gone, say so. Do not end the turn.
- **Files:** `jarvis/actions/browser.py`, `jarvis/browser/act.py`, `jarvis/brain/claude/tools.py`.
- **Test:** a fake page that changes once between read and click: the click lands on the same element after a re-read.

### F81 — "Click / open the first result" fails on pages that are not YouTube or Google search · fixed 2026-11-21
- **What changed:** when a page has no result links, `look.results` falls back to the page's list rows (`look.ROWS`:
  `[role=row]`, `[role=option]`, `[role=listitem]`, table rows in the main part; header rows skipped).
  `browser.result` scrolls the chosen row into view (`look.row_point`), clicks it, and double-clicks if one click
  opened nothing (Drive, Sheets); still nothing = "I clicked X but nothing opened". Test:
  `test_the_first_row_of_an_app_list_is_opened_by_a_click` (test_browser_agent). Live: the row list read right on a
  real page (GitHub's file list); the click itself not tried on Gmail.
- **Seen:** 2026-11-21 12:38:43 (voice rule), 12:38:52 and 12:55:57 (Claude): `browser.result` says "I can't tell the results apart on this page" on Google Sheets search results and the Gmail list.
- **Likely cause:** `browser.result` (F67/F68) only knows YouTube and Google search layouts, but the fast rule fires on any page.
- **Planned fix:** when the page is not a known results page, fall back to the first link or row in the page's main list (from `browser.read`), or hand the turn to Claude with the element list instead of failing.
- **Files:** `jarvis/brain/fastpath/web_rules.py`, `jarvis/actions/browser.py`.
- **Test:** a Gmail-like list and a Drive-like list: "open the first result" opens the first row.

### F82 — The voice rule "click on X" gives up before the browser tools are tried · fixed 2026-11-21
- **What changed:** the cause was the name, not the order: the rule already tries the page's own elements first
  (`web.click`), but "all mail section" never matched "All Mail". `skills.named` now drops words naming the kind of
  place (`PLACE_WORDS`: section, tab, folder, option, menu, label, icon, page) and, last, accepts a label holding all
  the words in any order. Test: `test_click_on_the_all_mail_section_finds_the_all_mail_link` (test_screen_agent).
- **Seen:** 2026-11-21 12:53:21: "click on the all mail section" ran `web.click` then `screen.click`, both failed ("nothing called 'all mail section'"; "I can't see it on the screen"), then the mishap. About 25 s later Claude's `browser.click` did it from "go to all mails section".
- **Likely cause:** the rule's fallback chain is `web.click` then `screen.click` and never `browser.read` + `browser.click` (OBU) for a profile the owner is working in.
- **Planned fix:** when a Jarvis browser tab is current, the rule tries the OBU page elements first; fuzzy-match "all mail" to the "All Mail" label.
- **Files:** `jarvis/actions/screen.py`, `jarvis/brain/fastpath/rules.py`, `jarvis/actions/browser.py`.
- **Test:** "click on the all mail section" with a page that has an "All Mail" link clicks it.

### F83 — Browser turns lose "it" when Claude restarts mid-task (rollover) · fixed 2026-11-21
- **What changed:** the page Jarvis last opened or changed (title, address, profile) is kept in `actions/browser.py
  PAGE` (`note_page`, called by `browser.open`, a click that changed the page, and `browser.result`) and put in every
  snapshot for 10 minutes (`browser.page_line`, `orchestrator.snapshot`), so a fresh Claude process after a rollover
  knows which page "it" is. The rollover size was not changed (Claude's tool results can't be trimmed from outside its
  process). Test: `test_the_page_jarvis_is_on_is_in_every_snapshot_even_after_a_rollover` (test_browser).
- **Seen:** 2026-11-21 12:54:19 and 12:55:54: "claude stopped: rollover (long conversation)" twice in 95 s. After the second, "Yes, open it again" had no meaning and `browser.result` failed (F81). Same family as F2.
- **Likely cause:** the current page, profile and last opened mail are not in the snapshot given to a new Claude process, and rollover is too early for short browser turns (haiku, each tool read is large).
- **Planned fix:** put the current browser profile, tab title and URL in the snapshot; trim big `browser.read` results in the history so rollover happens later.
- **Files:** `jarvis/brain/claude/agent.py`, `jarvis/brain/orchestrator.py`.
- **Test:** after a rollover, "open it again" resolves to the last page.

### F93 — Open Browser Use still shows in Chrome on every tab the owner opens, after F75/F76 · fixed 2026-11-21 (Jarvis side; owner to confirm)
- **What changed:** Chrome shows its "started debugging this browser" bar on EVERY tab while any tab of that profile
  has a debugger attached, so one attach left behind looks like OBU "on every tab". Now `obu.call` remembers each
  profile sent a page command (`obu.USED`); the turn is ended after ANY turn that used Chrome (rules, failed steps,
  tab searches, not only browser/web/share kinds), in every profile that (re)connects (`services/browser.heartbeat`,
  covers Jarvis restarts and Chrome reopening) and at shutdown (`browser.end_all`). Tests:
  `test_every_profile_jarvis_drove_is_remembered_and_its_turn_ended` (test_browser),
  `test_a_turn_that_used_the_browser_ends_open_browser_uses_turn` (test_conversation). Live: turn ended in the
  connected profile with no error; on restart both profiles got it. If something still shows, a screenshot is needed
  (it would then be OBU's page scripts, F95).
- **Seen:** owner's report 2026-11-21 (after the debugging-bar fix): the Open Browser Use extension still appears in Chrome whenever the owner opens any tab. The owner finds this embarrassing (screen shares, meetings); it must not show on the owner's own tabs.
- **What is known:** F75/F76 only call `turn-ended` after a Jarvis turn that drove Chrome (`conversation.py:200` runs `obu.end_turns`; `share.py:66`). That detaches the debugger from Jarvis's tabs only. It does nothing about what the extension shows on other tabs. Not yet confirmed what exactly shows (the "started debugging this browser" bar, a drawn cursor, the toolbar icon or badge, a tab-group label, or a side panel); the log has no entry for it.
- **Likely causes (to check in this order):** (1) a debugger attach is left on the owner's own tabs (a tab given back, or a `getUserTabs` / user-tab read, F46) and `turn-ended` is never sent for that profile because it ran in a different profile or after a failed step (F78: a profile with a stale socket is skipped by `end_turns`); (2) the content script (`content-cursor.js`) is injected into every tab, so its overlay or badge shows everywhere, not only in Jarvis's tabs; (3) the end-of-turn call runs only after turns that went through the conversation, not after rule actions (`browser.open` by voice) or a daemon restart.
- **Planned fix:** (1) ask the owner for a screenshot or the exact thing shown, and reproduce with a fresh Chrome profile; (2) end the turn in every connected profile after every browser action, including rule-routed ones and failures, and at daemon start and stop; (3) if the content script is the cause, limit it to Jarvis's own tabs or hide it unless a Jarvis turn is running (ask the extension's `turn-ended` to remove it everywhere); (4) as a last resort, show a clear "Jarvis is using this browser" state only while a turn runs, and nothing at other times.
- **Files:** `jarvis/browser/obu.py` (`end_turn`, `end_turns`), `jarvis/services/conversation.py`,
  `jarvis/actions/browser.py`, `jarvis/browser/share.py`.
- **Test:** after a voice-rule `browser.open`, a failed open and a share, `turn-ended` has been sent to every
  connected profile; a fake extension that is "still attached" after a turn fails the test.
- **Found in Open Browser Use's code (2026-11-21):** (1) OBU registers two content scripts in EVERY page (`background.js:20-35`, `matches: ["<all_urls>"]`, `runAt: document_start`, `content-webmcp-main.js` in the page's own world and `content-webmcp-bridge.js` isolated). They are on by default: the switch `OPEN_BROWSER_USE_WEBMCP_ENABLED` in the extension's storage turns them off only when it is `false` (`WebMcpGate`, line 250). So OBU's code runs in every tab the owner opens, whether or not Jarvis is using the browser. (2) `turn-ended` (`background.js:871`) only detaches the debugger and drops the cursor on the SESSION's tabs; it does not touch other tabs or these scripts. (3) Chrome's "started debugging this browser" bar shows only on tabs the extension attached to. (4) Jarvis's tab group carries the session name; a group titled "Open Browser Use xxxxxxxx" is OBU's old default name (`LEGACY_SESSION_GROUP_TITLE_PATTERN`, line 15).
- **Added to the plan:** look in the extension's popup for the WebMCP switch and turn it off (or set it from Jarvis once, through the extension's storage); check the exact thing shown with a screenshot; Auren never calls `turn-ended` or reads user tabs, so it does not show this.

### F94 — A failed or half-done `browser.open` leaves an empty `about:blank` tab or window · fixed 2026-11-21
- **What changed:** `obu.open_tab` closes any Jarvis tab that appeared during a failed try (createTab error or no id),
  keeping the tabs from before; `browser.open` closes its new tab when the page then can't be read. A window Chrome
  opened for a profile that never connected is left alone (it is your profile's own window, not an empty tab). Test:
  `test_a_failed_open_leaves_no_empty_tab_behind` (test_browser). Live: `usertests/browser.py --open example.com` PASS
  (open 1.7 s, read, close).
- **Seen:** 2026-11-21 12:51:35 and 12:56:35: after `createTab failed` / no tab id the owner saw "About" and a blank page in the Work profile (see F78).
- **Likely cause:** OBU opens `about:blank` first and navigates after (F78 note). Jarvis (`browser/obu.py open_tab`, `actions/browser.py _open`) never closes that tab when the later step fails, and `ensure()` may have launched a window that then stays empty.
- **Planned fix:** when `open_tab`, `navigate` or `wait_ready` fails after a tab was made, close that tab (`finalize-tabs` with no keep) and say what failed; after a launch by `ensure()` that ends in failure, leave no empty window we opened (only ours, never the owner's own windows).
- **Files:** `jarvis/browser/obu.py`, `jarvis/actions/browser.py`.
- **Test:** a fake where `open-tab` makes a tab and the navigate fails: the tab is closed and the failure is spoken.
- **Seen again:** 2026-11-22 01:51:43: a no-id try left an `about:blank` tab outside the jarvis group, which this cleanup can't see. See F118.

### F95 — Open Browser Use itself: missing tab id, no window check, and extension code in every tab · fixed 2026-11-21 (Jarvis side; upstream issue needs the owner's OK)
- **What changed:** `jarvis doctor` now shows, per profile, whether OBU's page scripts are switched off
  (`profiles.webmcp_off` reads the extension's own storage files; WARN while on). Live: both profiles report "on" (the
  default). The popup has no switch: to turn them off, open chrome://extensions, Developer mode, Open Browser Use,
  "service worker", and run `chrome.storage.local.set({OPEN_BROWSER_USE_WEBMCP_ENABLED: false})` in its console
  (Jarvis does not use WebMCP). Retry/cleanup on Jarvis's side is F78/F94. Nothing was posted upstream. Test:
  `test_the_doctor_reads_whether_obus_page_scripts_are_switched_off` (test_browser).
- **Seen:** the same events as F78 and F93. Cause is in OBU, not Jarvis: `createTab` returns no `id` in some states (profile just reopened, no normal window, stale host); `chooseWindowId` (`background.js:1442`) takes the focused or first window and does not check it is a visible, usable one; the WebMCP scripts load in all pages by default.
- **Planned fix:** (1) keep Jarvis's retry and cleanup (F78, F94); (2) turn the WebMCP switch off in the owner's extension and have `jarvis setup` / `jarvis doctor` check it; (3) if the owner agrees, write an issue for github.com/iFurySt/open-browser-use with the three findings (nothing is posted without the owner saying so); (4) Jarvis pins version 1.1.0, so any upstream fix needs a version bump and a new checksum.
- **Files:** `jarvis/browser/obu.py`, `jarvis/cli.py` (doctor), docs.
- **Test:** the doctor check reports the switch state.

### F96 — "Play Tum Hi Ho" was typed as English sound-alikes ("tom he who", "tumhel") · fixed 2026-11-21
- **Seen:** 2026-11-21 09:45:39, 09:45:52 and 11:24 (`hearing.jsonl`). AssemblyAI (English only) heard "in youtube search tom he who song" / "search for tumhel song"; Groq heard "Tum Hi Ho" every time.
- **Cause:** (1) a "confident" AssemblyAI (≥ 0.75) was acted on without waiting for Groq; (2) Groq's Hindi came back in Urdu letters and the junk filter dropped it as "letters from another script"; (3) Hindi in Devanagari was passed on unconverted.
- **What changed (owner's choice: Groq first, AssemblyAI second, D146):** `stt.primary = groq` (default): every turn waits for Groq and `whisper.choose_groq_first` acts on its text; AssemblyAI's text is used only when Groq hears nothing, fails, or plainly guesses a wrong language on English (Polish "Jest głód rudy" for "yes go through them"). A yes/no to an open question still goes at once. Urdu letters → asked again as Hindi; every Groq answer goes through `whisper.roman` (Devanagari → typed Hinglish, "तुम ही हो" → "tum hi ho"), now the only converter (the fast path's copy was removed). The prompt read-back filter needs half the prompt copied: "workspace 5 pe jao, WhatsApp kholo" (one of the prompt's examples, said for real) was dropped in the live check. `stt.primary = cloud` restores the old order.
- **Tests:** test_hearing (Groq first: song, wrong language, failure, Urdu retry, Devanagari, read-back). Live with Jarvis's own voice: 5/5 right, Groq 350–650 ms.

### F97 — Share sticks after the picker answers: Chrome's own "Share" dialog is never answered · fixed 2026-11-21
- **What changed (D147):** Chrome's box is read with OCR on this computer (`share_pick.answer_box`): 1 s after the picker's answer (or after the press, for a tab), at most 3 reads 2 s apart; it clicks the tab's title (tab share) and the "Share" word on the line with "Cancel", with the real pointer, only in a focused Chrome window. If nothing can answer it, Jarvis says "Click Share in Chrome's box" at the first escalation and keeps watching; the failure names "screen pictures are set to never". A tab share no longer needs the picker helper. The Enter-on-focus and Chrome-flag ideas were not used (Enter can't pick a tab; the flag changes Chrome for every start). Tests: test_share (box answered without the cloud, owner told to click, Share beside Cancel).
- **Seen:** 2026-11-21 15:51 to 15:57, 6 tries, 5 failed at 25 s (`share-traces.jsonl`): PRESS "Share screen" → the picker helper answered "monitor" in 0.3 s → no new window → ESCALATE twice "nothing to press on the page, and the screen agent is off" → failed. The one success (15:55) went presenting at 19.9 s, most likely the owner clicking Share by hand.
- **Cause:** after the portal pick, Chrome shows its "choose what to share" dialog with a **Share** button *inside the call's own window* (tab-modal). `share._run` only presses Enter on a dialog that opens as a NEW Hyprland window, so it never fires. The fallback (the screen agent) is off because `privacy.screen_to_cloud` was set to `never` from the web UI at 12:41:54; until then the agent clicked that Share button (11:55 trace: "click Share (Entire screen is selected in the Chrome dialog)").
- **Planned fix:** (1) after the helper's ack, if the page isn't presenting within ~1 s and the page has lost focus (`document.hasFocus()` is false while a Chrome dialog is up), press Enter on the call's window through `enter_on` (focus checked, no blind Enter; Share is the dialog's default button); retry once at the first escalation. (2) Optional, owner's choice: Chrome's `--auto-select-desktop-capture-source="Entire screen"` in `~/.config/chrome-flags.conf` skips Chrome's dialog entirely (a system change: `share setup` would offer it). (3) When no step can answer the dialog, say at the first escalation "Click Share in Chrome's dialog" instead of staying silent for 25 s, and keep watching until the budget ends. (4) The failure message names the real reason: "screen pictures to the cloud are set to never".
- **Files:** `jarvis/actions/share.py` (`_run`, `_escalate`, `World`), `jarvis/browser/share.py` (a focus check
  script).
- **Test:** a fake World where the helper acks, no window opens and the page has no focus: Enter is pressed once on
  the call window and VERIFY follows; with the page focused, no Enter.

### F98 — "Stop everything" doesn't stop a running share attempt · fixed 2026-11-21
- **What changed:** `share.cancel()` (called by `controls.stop_everything`) sets `STATE["stop"]`; the OBSERVE loop
  checks it every tick, withdraws the picker request, releases the tab and says "Stopped the share, as you asked".
  Test: test_stop_everything_ends_a_running_share_at_the_next_tick.
- **Seen:** 2026-11-21 15:57:40 to 15:57:56: 16 × "stopped everything (cli)" while `share.start` kept going until its 25 s budget ran out (15:57:55).
- **Cause:** `share.run` loops in a worker thread; `controls.stop_everything` cancels the turn, questions and checks, but nothing tells the share loop to stop.
- **Planned fix:** a stop flag in `share.STATE` that `stop_everything` sets; the OBSERVE loop checks it every tick, then withdraws the picker request, releases the tab and returns "Stopped the share".
- **Files:** `jarvis/actions/share.py`, `jarvis/services/controls.py`.
- **Test:** a share in OBSERVE plus stop_everything: the loop ends within one tick, the request is withdrawn and the
  tab released.

### F99 — The screen agent was told to share "the call's own tab" for a tab share · fixed 2026-11-21
- **Seen:** 16:34:03-16:34:27: for "share my YouTube tab" the agent clicked "the call's own tab", then "Meet window preview in picker" twice; the share may have been the Meet window, not the YouTube tab.
- **Cause:** `share_goal` still had its pre-D147 tab text and also told the agent to expect a separate picker.
- **What changed:** the tab goal names the tab's title, says never the call's own tab, and that a tab share has no
  separate picker (close one if it opens). Goals moved to `share_pick.py`. Test:
  test_the_screen_agent_is_told_the_tab_by_name_never_the_call.

### F100 — Chrome's box: OCR never found Share beside Cancel · fixed 2026-11-21
- **Seen:** every live box read (16:21, 16:32, 16:33:47 "picked the tab; no Share button seen"); the screen agent pressed Share each time.
- **Cause:** tesseract's sparse mode (`--psm 11`) gives separate buttons separate "lines" (checked live: 94 words in 63 lines), so "Cancel" and "Share" never shared a line key.
- **What changed:** `share_point` pairs them by position (same height within 0.8 × text height, at most 400 points
  apart); after picking a tab it waits 0.4 s before reading again (Share is enabled a moment later). Test:
  test_share_beside_cancel_is_found_by_position_when_ocr_puts_them_on_separate_lines.

### F101 — Switching shares ("instead") failed: "I can't find the share button" · fixed 2026-11-21
- **Seen:** 16:33:29: STOP pressed "Stop presenting", then PRESS 0.1 s later found no share button.
- **Cause:** Meet redraws its Share button a moment after the share stops.
- **What changed:** PRESS waits up to 3 s (`BUTTON_WAIT_S`) for the share button. Test:
  test_after_stop_presenting_the_share_button_is_waited_for.

### F102 — "Turn off screen share" was misheard as "Don't open screen share" and nothing stopped · fixed 2026-11-21
- **Seen:** 16:34:41: AssemblyAI "turn off screen share" (0.64), Groq "Don't open screen share.", Groq first kept Groq's; Claude then said it had "stopped" without doing anything.
- **What changed:** (1) "turn off / end / close / stop (my) screen share(ing)" are rules for share.stop; (2) the
  Groq-first referee keeps AssemblyAI's text when they disagree and only AssemblyAI's words are a known command (the
  listener's new `is_command`, from `orchestrator.decide`). Tests: share rules,
  test_groq_first_keeps_the_cloud_when_only_its_words_are_a_known_command.
- **Not fixed:** Claude claiming an action it didn't take ("I've stopped …" with no tool call) is a prompt matter, not addressed here.

## Priority 2 — reliability

### F4 — Voice-owner check denies the owner · fixed 2026-11-21
- **What changed (D127, owner's choice: option c):** the log had 10 speaker checks and the owner never scored "you" (0.25 to 0.52 on three mics), so (a) would never help. (1) `actions/policy.py`: a change asked by an unrecognised voice (guest) is now a question, not a refusal; only a key or a button answers it (`Gate.answer` refuses origin guest; the control words already refuse a guest's yes). Jarvis says "I didn't recognise your voice. … Press Super Y or click Yes." WhatsApp send/delete, "deny" actions and protected settings stay denied for a guest. (2) `audio/voiceprint.py speech_only`: silence is cut out before comparing (enrol and check), which should raise your scores. (3) `run.py enrol` prints which microphone it records from. **Owner to do:** re-enrol (`python run.py enrol`) with the mic and noise filter you use for hands-free (clean_mic), then `python run.py enrol --test`. Tests: `test_an_unrecognised_voice_asks_and_only_a_key_answers`, `test_a_guest_may_read_but_a_change_waits_for_a_key`, `test_silence_is_cut_before_the_voice_is_compared` (test_handsfree_safety).
- **Found 2026-11-20:** the log shows the denial WAS spoken at once (17:16:17, with the Super Z hint), so the remaining problem is the threshold: the owner scored 0.507, between `handsfree.voice_reject` 0.40 and `voice_accept` 0.55 ("unsure" = guest). **Question for the owner before coding:** (a) count "unsure" as you if your voice was recognised ("you") in the last ~2 minutes of the hands-free session ("other" stays denied); or (b) lower `voice_accept` to 0.50; or (c) an unsure voice gets a yes/no question answered only by key or button. Also run `python run.py enrol --test` to see your real scores.
- **Seen:** `app.open` denied "only your own voice can change things; press Super Z" at 11-17 17:43 (just after hands-free mode was turned on) and 11-16 14:17; `workspace.go` denied at 11-17 11:25.
- **Likely cause:** the owner-voice check is too strict in hands-free mode or with quiet speech.
- **Planned fix:** review the threshold and the hands-free path; when it denies, say so out loud and offer the Super Z hint once, instead of staying silent.
- **Files:** `jarvis/audio/handsfree.py`, `jarvis/actions/` (the guest check), `jarvis/core/config.py`.
- **Test:** hands-free test where the owner's voice passes and a different voice is still denied.
- **Seen again 2026-11-19 17:16:17:** hands-free "close youtube" (cloud conf 0.953) → `voice check: unsure (score 0.507): answered as a guest` → `app.close` denied. The owner got the Super Z message only after saying it a first time.
- **Seen again 2026-11-20 21:12 to 21:13 (hands-free, headphones, `clean_mic`):** the owner's own voice scored `other` 0.325, 0.245 and 0.274 and `unsure` 0.424 (`switch to workspace 4` denied twice, "jarvis" and "works" went to the agent as a guest). Four failures in a row suggest the enrolled voice does not match the **clean_mic (RNNoise) chain**, not just a threshold: re-enrol through the same mic chain and re-run `python run.py enrol --test`.

### F5 — Cloud STT "Too many concurrent sessions" · fixed 2026-11-20
- **What changed:** `stt/listen.py`: every session closing in the background (a dropped kept session, a non-kept one
  after `finish`) is tracked in `Listener.closing`; `_connect` waits up to `CLOSE_WAIT_S` (1.5 s) for them before
  opening a new one, and on a "too many / concurrent" refusal waits `RETRY_WAIT_S` (0.6 s) and tries once more before
  local speech. Test: `test_only_one_cloud_session_is_open_and_a_busy_refusal_is_tried_again` (test_stt).
- **Seen:** 11-17 02:07 and 02:08: AssemblyAI refused the session, local speech was used, and the daemon restarted at 02:08.
- **Likely cause:** an old websocket session is still open when a new one starts.
- **Planned fix:** close the previous session before opening a new one; allow only one at a time; on this specific refusal wait a moment and retry once before using local speech.
- **Files:** `jarvis/stt/cloud.py`.
- **Test:** a fake client that refuses when two sessions are open; assert only one is ever open.
- **See also F16** (2026-11-19: cloud returned nothing six times; one blank-reason timeout).

### F6 — Overlay command fails during shutdown · fixed 2026-11-20
- **What changed:** `main.py`: the first thing the shutdown path does is replace every command (socket and web UI
  share the table) with `refuse_while_stopping`, which answers "Jarvis is shutting down"; nothing new starts while the
  parts close. Test: `test_a_command_during_shutdown_gets_a_plain_refusal` (test_daemon).
- **Seen:** 11-17 02:08:12 `command answer from overlay failed: cannot schedule new futures after shutdown`.
- **Likely cause:** the executor is shut down while the IPC socket still accepts commands.
- **Planned fix:** stop accepting commands first, then shut down the executor (one shutdown path, AGENTS.md §5).
- **Files:** `jarvis/ipc/commands.py`, `main.py` / the daemon shutdown code.
- **Test:** send a command during shutdown; expect a clean "shutting down" answer, no traceback.

### F15 — Hands-free mode: self-trigger, apology spam and long empty captures · fixed 2026-11-21
- **What changed:** (1) `services/handsfree.py _chunk`: "Jarvis" is ignored while Jarvis speaks and 1 s after
  (`WAKE_QUIET_S`); only "stop" interrupts it. (2) `conversation._voice_turn`: a wake word / follow-up with nothing
  heard ends with the stop earcon, no "Sorry, I didn't catch that". (3) `audio/handsfree.py Endpointer.MAX_S` 15 -> 10
  s. (4) `control.py`: misheard forms ("hands pre", "handspring", "hands to remove", "hand free" …). (5) Claude is
  told hands-free exists and its words. Tests: `test_its_own_jarvis_while_speaking_is_not_a_wake_word`,
  `test_misheard_hands_free_words_still_switch_it` (test_handsfree),
  `test_a_wake_word_with_nothing_heard_ends_quietly` (test_handsfree_safety).
- **Where it stopped (2026-11-20):** code read, nothing changed yet. Plan: (1) `services/handsfree.py _chunk`: ignore "jarvis" wake hits while `conv.speaker.busy` and for ~1 s after Jarvis stops speaking (only "stop" may barge in), or require a higher keyword score then; (2) `services/conversation.py _voice_turn`: when the command came from the wake word / follow-up window and nothing was heard, end silently (earcon only) instead of "Sorry, I didn't catch that"; (3) `audio/handsfree.py Endpointer`: cap a capture at ~6 s without speech; (4) `brain/fastpath/control.py`: fuzzy hands-free phrases ("hands pre", "handspring", "hands to remove", "hand free") for on/off; (5) `brain/claude/agent.py`: tell Claude hands-free mode exists ("turn it on/off by saying hands free on/off"). Tests per the bug's Test line.
- **Seen:** 2026-11-19 17:15 to 17:19. (1) 17:15:14 "wake word (barge-in)" 2.4 s after "Hands-free on. Say Jarvis when you need me." was spoken, so Jarvis likely heard its own voice. (2) Three times (17:15:19, 17:15:55, 17:16:27) a wake/follow-up heard nothing and Jarvis said "Sorry, I didn't catch that." (3) One empty capture ran 11.3 s. (4) "turn off hands free" took three tries (17:18:46 "turn off hands to remove" was dropped, 17:18:50 "turn off handspring" went to the agent, 17:19:01 worked), and "turn on hands pre mode" got the false answer "I don't have a hands-free mode".
- **Likely cause:** the wake word is not muted while Jarvis speaks; an empty follow-up is treated like a failed command; the end-of-speech timeout is too long in noise; the control phrases for hands-free are exact-match only.
- **Planned fix:** ignore the wake word during our own speech (or use a barge-in threshold higher than echo). A follow-up with no speech ends silently. Cap a follow-up capture (about 6 s of silence). Fuzzy-match "hands free on/off" in the control rules, and tell the agent hands-free exists.
- **Files:** `jarvis/audio/handsfree.py`, `jarvis/stt/listen.py`, `jarvis/brain/fastpath/control.py`,
  `jarvis/brain/claude/tools.py`.
- **Test:** wake word during TTS is ignored; an empty follow-up says nothing; "turn off handspring" / "hands pre mode"
  match the control rules.
- **Seen again 2026-11-20 21:12:07:** "wake word (barge-in)" 2.2 s after "Hands-free on…", and 21:12:12 Jarvis's own words "when you need me" were heard as the owner's turn (the echo check did not catch it); 21:13:35 another barge-in right after the owner spoke. Hands-free ended by the overlay at 21:13:42 after "turn off hands free mode" got `voice can check turn off hands free mode` (agent, not the control rule).

### F16 — Cloud speech returns nothing for short phrases; local fallback is slow and wrong · fixed 2026-11-21
- **What changed:** (1) `stt/cloud.py finish`: when speech was recorded and no word came by `final_timeout_s`, one
  extra `LATE_FINAL_S` (0.6 s) wait before local. (2) `stt/listen.py`: on a clip up to 3 s, the local model starts
  loading at key release while the cloud answers (only if it is on disk; never a download); `local.load` counts as
  use. (3) The warning names the exception type. Tests: `test_a_late_final_after_the_time_limit_is_still_caught`,
  `test_the_local_model_is_loaded_while_the_cloud_answers_a_short_clip` (test_stt). **Not tried live yet;** whether
  the cloud's empty answers drop is to be read in the log.
- **Seen again 2026-11-20:** "cloud returned nothing; tried local" at 20:18:33 (1.9 s), 20:37:33 (1.2 s, local heard "The skip"), 20:37:41 (2.0 s, "Es que") and 20:38:15 (6.9 s, nothing at all), plus 13:45:57 ("Close the chart." for "close the chat"). Local model reloads still cost 2.7-3.3 s (F7). This now causes F22.
- **Seen:** 2026-11-19, six times "cloud returned nothing; tried local" on 1 to 2.5 s audio ("Yes.", "It's good.", "I can be able to", "Uh definitely."). Local added 1.2 to 4.7 s (model reload after the 600 s idle unload: 3974, 2915, 2445 ms). 17:06:44 logged `cloud speech failed, using local: ` with an empty reason (a `TimeoutError` with no text).
- **Likely cause:** the cloud session closes or is not yet open for very short audio (see F5); the error text is lost when the exception has no message.
- **Planned fix:** log the exception type with the reason; retry cloud once for short audio before local; keep the local model warm during a session (F7).
- **Files:** `jarvis/stt/cloud.py`, `jarvis/stt/listen.py`.
- **Test:** a fake cloud that returns nothing once then text: the retry is used; the log line names the exception
  type.
- **Seen again 2026-11-20 evening:** "cloud returned nothing; tried local" at 21:13:25 ("What's can you?", 0.9 s) and 22:48:04 ("Yes.", 1.8 s; it worked as a confirmation). Each time the local model had to load (3229 ms and 3288 ms, `local speech model loaded`). The cloud also gave low-confidence texts for dictation (0.62 to 0.73, see F28).

### F54 — After an update the running Jarvis keeps the old code, silently · fixed 2026-11-21
- **What changed:** `main.py`: every 60 s the code on disk is compared with the code running; newer code logs once and
  shows "Restart to update" in the web UI header (never a restart by itself). New command `python run.py restart`
  (restarts the systemd service). Used live 11:04: restarted cleanly on the new code. Test:
  `test_newer_code_on_disk_is_noticed_once` (test_conversation).
- **Seen:** 2026-11-21: v1.30 and the F38-F47 fixes are on disk, but the daemon started at 09:42 still runs the old code until it is restarted; nothing says so.
- **Planned fix:** at start, note the newest modification time of `jarvis/**/*.py`; the 10-minute housekeeping checks it, and when code changed it shows "Jarvis was updated: restart to use it" in the web UI and bar (never restarts by itself: a turn or a share may be running). `python run.py restart` does the restart.
- **Files:** `main.py`, `jarvis/services/conversation.py` (housekeeping), `jarvis/cli.py`.
- **Test:** touching a code file after start sets the "restart to update" flag once.

## Priority 3 — performance and housekeeping

### F7 — Event loop stalls · fixed 2026-11-21
- **What changed:** the model already loads in a worker thread (no stall at the 11-19/11-20 loads). The ~2 s "stalls"
  at wake-up were the suspend: `main.loop_lag_ms` skips a sleep where the boot clock ran ahead of the monotonic one.
  The short 56-110 ms warnings (8 in two days) are left as they are (known issue in v1.19.md). Test:
  `test_a_suspend_is_not_reported_as_a_stalled_event_loop` (test_daemon).
- **Seen:** about 50 warnings of 50 to 160 ms (clusters 02:00 to 02:45 and 17:30 to 17:50 on 11-17); one of 2359 ms at 11-17 17:49:09, exactly when the local speech model loaded (4011 ms) and unloaded.
- **Likely cause:** the local speech model loads and unloads on the main loop.
- **Planned fix:** load and unload it in a worker thread; keep it warm while a conversation is active (it unloads after 600 s idle now). Then find what causes the short stalls.
- **Files:** `jarvis/stt/listen.py`, `jarvis/stt/` local model code.
- **Test:** timing test that loading the model does not block the loop for more than 50 ms; record the timing in the
  update log (AGENTS.md §6).
- **Seen again 2026-11-19:** the model was reloaded three times after the 600 s idle unload (17:06 3974 ms, 17:42 2915 ms, 17:53 2445 ms), each time delaying a command by 2.4 to 4.7 s. No loop stall was logged for these loads. The 2696 ms stall at 12:07:39 is the resume from sleep (`system going to sleep` 11:33, `woke up` 12:07), so it is a false alarm: skip the stall check across a suspend.
- **Seen again 2026-11-20:** 63 stall warnings in the log in total; a 1934 ms stall at 19:56:38 (not near a model load; check whether it is another suspend/resume). Other stalls today were 56 to 77 ms.

### F8 — A log line is stamped after the current time · fixed 2026-11-21
- **What changed (2026-11-21, second pass):** `main.py clock_jump_s`: a change of the system clock of 30 s or more is logged ("the system clock moved by … s"), so a start line stamped before the clock synced can be explained from the log. timedatectl: synced, NTP on, RTC in UTC. Test: `test_a_clock_change_is_measured_but_normal_time_is_not` (test_daemon).
- **What changed:** not seen on 11-20 (start at 23:48:48 stamped correctly); `timedatectl`: synchronized, NTP active,
  RTC in UTC. Most likely the clock wasn't synced yet at those boots. Reopen if a start line is stamped wrong again.
- **Seen:** a `jarvis 0.1.17 started` line stamped 2026-11-18 17:12 while the machine clock was 14:26 the same day (first start line of that day, pid 1519; a later start at 14:20 has pid 1581).
- **Likely cause:** unknown (clock or timezone change, or a test with a fake clock). Confirm first whether it is a real bug.
- **Planned fix:** find out what wrote it; if it is a bug, make `core/log.py` the only place that stamps times; if it was a one-off clock change, mark this `deferred`.
- **Files:** `jarvis/core/log.py`, `jarvis/daemon` start-up.
- **Test:** none until the cause is known.
- **Seen again 2026-11-19:** the `started (pid 1571)` line is stamped 07:01:21, but the next lines are 01:55 and 02:51, so the real start was before 01:55. A pid this low means a start at boot. **Likely cause now:** the daemon starts at login before the clock is synced, so its first lines carry a wrong time. Check `timedatectl` and the start-up order (wait for time sync, or log a note when the clock jumps).

### F37 — The web UI's Content-Security-Policy blocked inline styles (card stagger, the orb's gradient colours) · fixed 2026-11-21
- **What changed:** `style="--i: N"` on the pages became `data-i="N"` with the step set in `theme.css`; the orb's SVG
  gradient stops got `:style` bindings (set through the DOM, which the CSP allows). Vue turns static template blocks
  into HTML strings, and a `style` attribute inside one is what `style-src 'self'` refuses. Checked in the built-in
  browser: no console errors on Overview, Memory, Screen & browser. Test:
  `test_no_vue_file_has_a_static_style_attribute` (test_web).
- **Seen:** 2026-11-21 06:3x, while checking the new Memory page: "Applying inline style violates the following Content Security Policy directive 'style-src 'self''" (three times on Overview, once on Memory).
- **Cause:** static `style="…"` attributes in templates (present since the pages were built, v1.18/v1.19) end up in Vue's stringified static HTML.

### F84 — Speech mishears "work profile" and "all mail"; the referee keeps Groq over the better text · fixed 2026-11-21
- **What changed:** the cloud's keyterms now include each Chrome profile with Open Browser Use as "<name> profile" and
  Gmail's folders (All Mail, Inbox, Starred, Sent, Drafts, Spam), from `actions/browser.spoken_terms()` next to the
  WhatsApp group names (F1); Groq's prompt gets the same hints. Both texts are already logged in `hearing.jsonl`; F102
  keeps AssemblyAI's words when only they are a known command. Test:
  test_the_speech_engine_expects_profile_names_and_gmail_folders.
- **Seen:** 2026-11-21 12:36:46 "Open Chrome Web Web Profile" (Groq kept, conf 0.675, they disagree); 12:53:34 "Go to all meals section" and 12:53:44 "Go to all mails section" (Groq first, conf 0.73). Cloud text was not logged for comparison.
- **Likely cause:** no keyterms for profile names ("work profile", "personal profile") or Gmail labels ("all mail"); "Groq first (english)" rule wins at low confidence.
- **Planned fix:** add the Chrome profile names from `browser.profiles` to the cloud keyterms (as F1 did for WhatsApp groups) and a few common Gmail words; log both texts when they disagree.
- **Files:** `jarvis/stt/repair.py`, `jarvis/stt/listen.py`.
- **Test:** the keyterms include the profile display names.

### F85 — Groq Whisper timeout made a reply 3.2 s late · fixed 2026-11-21
- **What changed:** when AssemblyAI already has text, the turn waits for Groq at most 1.5 s after the key comes up
  (`listen.SECOND_WAIT_S`), then uses AssemblyAI's text and logs "Groq Whisper slow: no answer N s after release";
  Groq's late answer still goes to `hearing.jsonl` (one row per turn). When AssemblyAI heard nothing, Groq keeps its
  full `stt.second_timeout_s` (3 s): nothing else heard words. 1.5 s from 131 turns: median 0.46 s, 99 % within 0.87
  s, one over 1.5 s. Matters more since D146 (every turn waits for Groq).
- **Seen:** 2026-11-21 12:46:02: `Groq Whisper failed: TimeoutError`; the cloud text was used 3166.8 ms after release.
- **Cause:** the referee awaited the Groq request until its own 3 s timeout before using the other result.
- **Files:** `jarvis/stt/listen.py`, `jarvis/core/config.py` (comment).
- **Test:** test_hearing: a Groq call that hangs 2 s → the cloud's text within the short wait; with no cloud text a
  slow Groq is still waited for.

### F86 — "Open WhatsApp and then open <group>" runs the second step before WhatsApp is ready · fixed 2026-11-21
- **What changed:** for 20 s after the extension connects (`channel.LOADING_S`), "WhatsApp changed its page" means the
  chat list isn't drawn yet: the command is tried again each second (`Channel._send_when_loaded`; the extension
  refuses before doing anything, so nothing is sent twice); after that, one plain "WhatsApp is still loading; ask me
  again in a moment". Long after a connect the same answer is still a real page change. Test:
  `test_a_whatsapp_page_still_loading_after_the_connect_is_waited_for` (test_whatsapp). **Not tried live** (it would
  open your WhatsApp and a group).
- **Seen:** 2026-11-21 12:46:02 "open whatsapp and then open design team group". `app.open` finished at 12:46:06.0 (extension connected 12:46:05.9); `whatsapp.open` ran at 12:46:07.7 and failed "WhatsApp changed its page: reading is paused". Nothing retried and the owner got no next step.
- **Likely cause:** "WhatsApp extension connected" is taken as "ready", but WhatsApp Web is still loading its chat list (worse right after a reboot / restored session). The page-change guard then fires on a page that is only half drawn. Steps of one request run back to back with no wait.
- **Planned fix:** (1) after `app.open` (or any step that starts WhatsApp), wait until the chat list is drawn (a `ready` check in `content.js`, up to about 20 s) before the next WhatsApp step; (2) the guard must not trip while the page is still loading; (3) if it is still not ready, say "WhatsApp is still loading" and retry once, instead of failing; (4) the same wait applies to any "open X and then do Y" where Y needs X to finish.
- **Files:** `jarvis/actions/whatsapp.py`, `jarvis/whatsapp/channel.py`, `extension/jarvis-whatsapp/content.js`.
- **Test:** a fake page whose chat list appears 4 s after the connect: "open WhatsApp and then open group X" waits and
  opens X; a page that never loads gives one clear spoken failure.

### F87 — The overlay's `ram` command fails during a restart: "Jarvis is shutting down" · fixed 2026-11-21
- **What changed:** the socket logs a command refused during shutdown at INFO, not WARNING (`ipc/socket.py`); the
  reply is unchanged, so the overlay simply asks again after the restart. Test:
  test_a_command_during_shutdown_is_logged_quietly.
- **Seen:** 2026-11-21 12:40:00 (WARNING), at the moment of the restart.
- **Likely cause:** the overlay polls while the daemon stops; harmless but noisy.
- **Planned fix:** the overlay stops polling on the shutdown reply; the daemon logs this at INFO, not WARNING.
- **Files:** `jarvis/ipc/commands.py`, `ui/`.
- **Test:** a command sent during shutdown logs no warning.

### F88 — The daemon keeps running old code after it changes on disk (twice today) · fixed 2026-11-21
- **What changed:** the companion's bubble says "I was updated. Say 'restart yourself' to use the new code."; the
  control words "restart yourself / update yourself / apply the update / restart jarvis" ask "Restart myself to use
  the new code?" and on yes queue systemd's restart (`controls.restart`, `systemctl --user --no-block restart`, so
  stopping can't cut it off); the web UI's "Restart to update" is now a button (`restart` command, refused while a
  request runs). Outside the service it says it can't. Test:
  `test_restart_yourself_asks_then_systemd_restarts_jarvis_but_never_mid_request` (test_conversation). Live: `ctl
  restart` restarted the service (pid 54629 -> 55079, about 4 s).
- **Seen:** 2026-11-21 12:27:42 and 12:37:54: "Jarvis's code was updated on disk; restart to use it". Several tests of the browser at 12:37 to 12:39 ran old code.
- **Likely cause:** by design the restart is manual (`python run.py restart`), but the owner is not shown it.
- **Planned fix:** show the notice on the overlay and offer "restart now" by voice or button; never restart while a turn runs.
- **Files:** `main.py`, `jarvis/ipc/commands.py`, `ui/web/`.
- **Test:** the notice shows as an event and a restart command exists.

### F89 — Share start failed four times on 2026-11-21 (09:49, 10:49, 11:35, 11:37) · fixed 2026-11-21 (by F97/F100)
- **What changed:** the traces of these attempts are no longer kept (the history starts at 11:55), but the symptom
  ("nothing to press on the page", 25 s, then the screen agent) is the one root-caused this afternoon: Chrome's Share
  box inside the call window was never answered (F97) and the OCR answer never found Share (F100); switching shares
  (F101). Checked by the live share after those fixes (see v1.30 log).
- **Seen:** `share.start` failed "I couldn't start sharing within 25 seconds" ("nothing to press on the page", then "screen agent: done"). F65, F72 and F73 are marked fixed; the last two failures (11:35 and 11:37) came after those fixes. Traces are in `~/.jarvis/logs/share-trace.json`.
- **Likely cause:** not found yet; check the traces for 11:35 and 11:37 first.
- **Planned fix:** read the trace, find which step stalls, fix it, and note it under F65.
- **Files:** `jarvis/browser/share.py`, `jarvis/actions/screen.py`.
- **Test:** depends on the cause.

### F90 — Timer notifications fail: no notification daemon · fixed 2026-11-21 (duplicate of F29)
- **What changed:** nothing new: this is the same 2026-11-20 12:01:37 sighting as F29, whose fix (log once, speak the
  timer, overlay caption, `jarvis doctor` check) is in `hands/timers.py` (`NOTIFY`). Logged twice by mistake in the
  handoff session.
- **Seen:** 2026-11-20 12:01:37: `notify-send failed: ... ServiceUnknown: The name is not activatable`.
- **Likely cause:** the desktop has no notification service running (or it was not started yet).
- **Planned fix:** when `notify-send` fails, say the timer aloud and show it on the overlay; log once, not on every timer.
- **Files:** `jarvis/hands/timers.py`.
- **Test:** a failing `notify-send` still announces the timer.

### F91 — `media.control` says "no media player is open" when the owner asks from the CLI (11-21 11:42) · fixed 2026-11-21 (duplicate of F71)
- **What changed:** nothing new: 11:42:00 is the very live test F71 fixed ("pause the video" with no system player
  pauses the YouTube tab); the rule decides the same for every origin (rules don't look at the origin), and F71's test
  covers it.
- **Seen:** 11:42:00, origin `cli`. F71 fixed the voice case; check whether the CLI path skips the same fix.
- **Planned fix:** confirm it is the same code path; if so, nothing to change except a test for `origin=cli`.
- **Files:** `jarvis/actions/system.py`, `jarvis/hands/system.py`.
- **Test:** `media.control` with no player says so once, plainly, for any origin.

### F92 — Event loop stalls again: 3611 ms on 2026-11-21 10:49 and 2 to 2.7 s on earlier days · fixed 2026-11-21 (diagnosis in place; watch the log)
- **What changed:** (1) a `stall-watch` thread (`main.watch_stalls`) logs the event loop's stack once a stall passes
  500 ms, so the next one names the blocking call; a suspend is never reported (monotonic clock). (2) A likely cause
  moved off the loop: the brain snapshot (two `hyprctl` calls and a memory search) ran on the loop at every brain
  turn; now in a worker thread. (3) Found on the way: the "event loop blocked" UI message was mis-indented and was
  published only on clock changes; now on stalls over 500 ms. Test: `test_a_stall_logs_where_the_event_loop_is_stuck`
  (test_daemon). Live: the thread runs in the restarted daemon. If a stall shows again, its stack is in jarvis.log.
- **Seen:** 10:49:04 (3611 ms); 11-19 12:07 (2696 ms); 11-20 19:56 (1934 ms). F7 was closed as suspend-related; this one fell at 10:49, in the middle of share attempts (10:49:25 share failed).
- **Likely cause:** check whether the machine suspended, or the screen agent / OBU call blocks the loop (a synchronous `subprocess.run` in `obu.command`).
- **Planned fix:** find the blocking call from the stall log (add a stack dump over 500 ms); move it to a thread.
- **Files:** `main.py`, `jarvis/browser/obu.py`.
- **Test:** no call on the loop blocks over 50 ms.
