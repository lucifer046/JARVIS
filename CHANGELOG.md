# Changelog

Notable changes to Jarvis, newest first. Versions follow the build steps: `0.1.N` is the release that finished build
step v1.N. The full log of every step, with tests and timings, is in [updates/v1](updates/v1/README.md).

## [Unreleased]

## [0.1.50] - 2026-12-21

### Changed
- **The web UI's top bar stays still**: what you say and what Jarvis says now show inside the search bar, newest
  words on the right, instead of beside Jarvis's state, where they made the search bar shrink and grow. The search
  bar and the state keep one size.

## [0.1.49] - 2026-12-21

### Added
- **The terminal, like Claude Code**: for anything a terminal can do, the AI runs a command, reads what it printed,
  decides the next step and checks the result: *"which apps are using a lot of memory?"* now adds up each app's
  processes and says the figures, without first offering "a fuller check". Command lines may use pipes, `&&` and one
  redirect. Each command is judged by what it does: reading runs, ordinary changes run at Task and Free, deleting or
  stopping a program is said first at Free and asked at the others, `sudo`, system folders and downloads always ask.
  Only for your own requests; up to 20 commands a request, then it offers a Claude Code session.
- **"Open the control panel on workspace 3"** (or "here") puts it there.
- **The proactive Jarvis sees memory**: memory, swap and the heaviest apps, an app the system closed to free memory
  (said at once), how long you have really been on (across midnight, a video counting as being there) and your usual
  time to stop; it says once, kindly, when it is late or you have been on for hours.
- **How much Jarvis takes part in a WhatsApp group**: Quiet, Normal or Active on each Auto group's tile, in place of
  Join in (on becomes Active, off becomes Normal). *"Why didn't you reply to Asha?"* and *"how many did you answer
  today?"* are answered from what Jarvis decided and why.

### Changed
- *"What's using my memory?"* and *"why is my PC slow?"* are answered by the AI with the terminal, not an instant
  script; the full report stays on the Tasks page.
- "Except Claude, close the rest" heard as "accept Claude …" is understood.
- Leaving with your phone locks the PC only when the phone had answered on the Wi-Fi shortly before it went quiet.
- The phone app's release builds use less memory (Java capped at 3 GB, stopped after the build) and one release key.
- **Answering a WhatsApp message understands you**: whatever you say back goes to Claude with the message and the
  chat, and it works out what you mean. "Just reframe it" gives a clean message from your words, "write something
  yourself" has it written from the chat, "make it shorter" changes the one just read out, and "no, don't send
  this" sends nothing. What is read out is exactly what goes, never re-worded on the way.
- **WhatsApp in Auto answers what a member would**: questions to everyone, thanks and greetings (and general chat
  in Active groups), with a reason for every message, learning from what you answer and delete. Claude reads each
  written reply once more before it goes by itself, in place of the fixed name, link and number rules; a reply it
  stops waits for you as a draft and says why. Chats are checked 20 s after they go quiet (was a minute), busy ones
  within a minute, and your own typing holds replies for a minute (was 5).
- **WhatsApp reads and answers more**: groups with news lower in your chat list are read within seconds (Jarvis looks
  through WhatsApp's Unread filter for a moment when you aren't using the tab), every new message gets a decision
  (one left out is asked about again), active groups get a member's rhythm (about one line in 5 to 8 messages of a
  lively chat), whoever answers you is answered, and replies never make up a plan or an excuse. Reload the WhatsApp
  extension (0.1.79).

### Fixed
- Asked about what it just said on WhatsApp, Jarvis started a new check instead of answering.
- One WhatsApp group with nothing to read was read and sorted at every check.
- The event loop stalled about a third of a second every 30 s by the evening (the WhatsApp settings were read once per
  notification).
- Clicking a button in the control panel failed with "an overlay blocked the pointer"; Jarvis now opens the page and
  asks you to press it (it never presses its own controls).
- Answering a WhatsApp message: "frame something yourself" was sent as the reply itself, "don't send this" became a
  message, a dictated reply got a "sir" you never said, and asked about it Jarvis said it hadn't written it.
- WhatsApp in Auto left most group messages unanswered and replied minutes late.
- "Working on it" stayed on the screen with nothing asked, after a WhatsApp reply Jarvis sent by itself.
- WhatsApp read groups lower in the chat list only every 5 minutes and left most new messages undecided.
- "Close" on its own closed the window in front; Jarvis now asks what to close.
- Asked to reply in a Meet chat, Jarvis wrote a reply that promised things for you and couldn't send it until asked
  again. It now works in your call's tab itself, writes short clean messages as you, and sends when you ask it to
  reply.
- A long spoken request could lose half its words (one speech engine cut it short) and gain a word never said.

## [0.1.47] - 2026-12-21

### Added
- **Search any website**: *"search Claude on Twitter"*, *"find earbuds on Flipkart"*, any site at all. Jarvis searches
  inside that site (never a Google search of your sentence); the first time it uses the site's own search box and
  remembers its search address, so the next search there is one step.
- **Close a tab by its name**: *"close YouTube"*, *"close the Gmail tab"* closes those tabs in any Chrome profile and
  checks they are gone. *"Close the control panel"* closes Jarvis's web UI.
- **The screen agent works in any app and can edit text**: it presses any key it needs (Backspace, Delete, Ctrl+A,
  Ctrl+Z …), can write text itself (code into an editor, a reply), can replace everything in a box, and has up to 20
  steps. Its own writing and its close or quit shortcuts are said first at Free (say "stop") and asked at the other
  levels.
- **API keys show whether they work**: a key its service refuses shows *not working* with the reason; a saved key is
  checked at once, and **Test** checks it again.
- **WhatsApp: Join in** (Settings › WhatsApp, a switch on each Auto group, off until you turn it on): now and then
  Jarvis takes part in a group's live conversation the way you text: a short reply or an emoji on casual talk, banter
  and general gossip, and kind, calming words when the talk is about exams, marks, health or an argument (never
  medical advice, never a side). It stays out of politics, religion, money and anything offensive, and tells you such
  a conversation is going on instead; never gossip about a person; never in a chat you wrote in during the last half
  hour; at most once per group every 3 hours and 6 a day. Join-ins are offered to you first; choose *Send by itself*
  under the limits to let them go out within the auto limits (your always-ask topics still hold them back).
- **WhatsApp on the phone: Waiting and Later** (also on the WhatsApp page of the web UI): the replies Jarvis has ready
  (the group, who asked and the reply, with *Send* and *Skip*) and the sends you scheduled (each with *Cancel*). On the
  phone it is a new WhatsApp page, opened from the PC tab or from Settings › WhatsApp, which now only holds a link to it.
  *Send* goes through the safety gate like any send: on the phone your fingerprint is the yes (and at the free level the
  fingerprint stands in for the countdown); *Skip* and *Cancel* need it too. A reply sent or skipped there is not offered
  again by voice, and if the list changed since you opened it (you sent or skipped that reply by voice) nothing is sent and
  Jarvis says so.
- **WhatsApp: voice notes, pictures and PDFs in a check** (a new switch, off until you turn it on: Settings ›
  WhatsApp › *Read voice notes and pictures*, on the web page and on the phone): a voice note in a group Jarvis reads
  is written out by Groq (its sound file is sent there), and a picture or a PDF under 20 pages is described by Claude
  (the file is sent there); what they say is added to the message, as other people's words, before the check sorts it.
  At most 5 files a group and check, nothing over 8 MB. Off, or in a group that is off, nothing
  leaves your PC and Jarvis only says *"a voice note (not transcribed)"*; with no Groq key voice notes stay on the PC
  but pictures and PDFs still go to Claude. To get a voice note's file Jarvis plays it for a moment, so its sender
  sees it marked played and you may hear it; it stops playback straight away. WhatsApp's pages for these files have not
  been checked yet: if a part can't be found, Jarvis says the file couldn't be read.
- **WhatsApp: one message to several groups** (*"tell Events Team and Tech Wing that we start at 6"*): one question
  (or one line at the "free" level) for all of them. A group that is off, or a name that fits none of your chats, is
  named and left out; Jarvis says which groups it sent to, which failed and which it left out.
- **WhatsApp: scheduled messages** (*"at 6 tell Events Team we start"*, *"in 30 minutes tell Tech Wing …"*): Jarvis reads
  back the words, the group and the time and asks once; at the time it sends without asking and tells you what it
  sent. If the PC was off and the time passed by more than 30 minutes it does not send by itself: it says so once, and
  you can *"send it now"* or cancel it. *"What is scheduled?"* and *"cancel the next one"* work too.
- **WhatsApp: reactions** (*"react with a thumbs up to Asha's message"*): one of 👍 ✅ ❤️ 😂 🙏 🎉, read back and asked
  like a message, and *"undo that"* takes it back. In an auto group a pure thanks or "noted" is answered with a
  reaction instead of a reply, within the same limits. The reaction button on WhatsApp's page has not been checked
  yet: if it can't be found, Jarvis says so and does nothing.
- **WhatsApp: mute, pin, archive and mark read** (*"mute Events Team for a week"*, *"pin Tech Wing"*, *"archive Study
  Circle"*, *"mark Events Team as unread"*): done through the chat's own menu and checked on its row; your own list
  changes (Jarvis opens the group first to check it is a group, which marks its messages read, and others can see that), so it follows your safety level, and *"undo that"* reverses it. A community group may be archived in any
  mode; a group in no community that Jarvis checks is not (*"Switch it off first: I don't check archived groups outside
  a community"*). WhatsApp's chat menu has not been checked yet: if a part
  can't be found Jarvis says so and does nothing.
- **WhatsApp: community groups kept in Archived** are found, checked and replied to there, and stay archived. Jarvis
  opens WhatsApp's Archived folder in the WhatsApp tab by itself (and puts the page back): *Find groups* lists such a
  group marked "archived", a check reads its news, a rising number on the Archived entry starts a check, and a reply
  leaves the group archived (if WhatsApp moved it out, Jarvis archives it again, or says it couldn't). Groups in no
  community are never looked for there. WhatsApp's Archived entry has not been checked yet: if it can't be found Jarvis
  says so and skips it (`python usertests/whatsapp_more.py --probe-archived` describes it).
- **WhatsApp: poll results and who hasn't answered** (*"what are the poll results in Tech Wing?"*, *"who hasn't
  voted?"*, *"who hasn't answered my question?"*): Jarvis reads the group's newest poll (options and vote counts) and
  its member list, and says who hasn't voted, or who wrote nothing since your last question today. Nothing is asked
  or sent. WhatsApp's poll card and member list have not been checked yet: if a part can't be found Jarvis says so
  and guesses nothing; if WhatsApp doesn't name the voters it says it can't tell who hasn't voted.
- **WhatsApp: a decisions log** (*"what did we decide about the fest budget?"*): what your groups decide is noted as new
  messages are sorted (kept 90 days on your PC) and answered from there, never re-read from WhatsApp.
- **WhatsApp: one draft for the same question in several groups**: a reply written for one group is offered in the
  others that asked the same thing, as one draft each (a group's own mode decides), never sent by itself.
- **WhatsApp: a rule for each person** (on the PC and on the phone): *always ask me* (no draft, never answered),
  *draft, never send* or *leave out of summaries* (still read for context, not in the digest). Your old list of
  "always ask" people becomes *always ask me* rules.

### Changed
- **WhatsApp send limits**: no limit per check and none per group any more. The hourly limit stays (120 unless you
  change it, up to 200), and at most a sixth of it goes out in any ten minutes (20 of 120), so a busy group can never
  use the whole hour in one burst. Each reply still waits about as long as typing it takes. *At most per check* is
  gone from Settings › WhatsApp.
- **WhatsApp while you are busy**: in a call Jarvis keeps checking and shows what came in on the screen in group
  names and counts only (never who wrote or what), sends your phone *"WhatsApp needs you"* when only you can answer,
  and says the rest right after the call. In quiet hours it keeps reading in silence and sends nothing by itself.
  The Hud page shows the call Jarvis thinks you are in.
- **WhatsApp auto replies: more of them, at a person's pace.** By default Jarvis may now send up to 120 replies by
  itself an hour in all (was 10), so it keeps up with busy groups (the limits per check and per group are gone, see
  above). Each reply waits about as long as you would take to type it, so your account never sends like a machine.
  In Settings › WhatsApp › Limits it goes up to 200 an hour. A saved setting of yours is kept: change it there.
- **WhatsApp reads a chat like a person who knows who is talking to whom.** Jarvis now hands Claude Sonnet each group
  as a transcript: everyone named once, and for every message who wrote it, who it's for and which message it
  answers. Sonnet decides from a short brief instead of a long list of rules. Haiku steps in if Sonnet can't answer,
  and you can choose Haiku (WhatsApp page, *How you text*) to use less of your Claude plan.
- **WhatsApp asks you only about the most important messages.** In an Auto group Jarvis now sorts every message as
  most important, important or not so important. It answers the important and not-so-important ones for you,
  including a routine yes, a time already agreed in the chat or a small promise you'd make anyway, and replies it
  had ready but used to hold back now go out. Only the most important ones wait for you: money, a real decision only
  you can make, a complaint or conflict, something personal or urgent, your always-ask topics and people. Jarvis
  tells you about those straight away instead of in the hourly round-up. Every auto limit still applies.
- **Speaking up by itself now uses judgement, not a list of rules.** The old reminders on fixed timers (a break
  after 90 minutes, a line after 1 AM, the welcome back, habit nudges, heat and battery lines, the study push, the
  weekly review) are gone. Instead a Claude brain of its own (Sonnet; Haiku in Settings) watches the moment and
  decides what is worth saying, offering or quietly doing, and mostly stays quiet. It learns from how you react
  (*"not now"*, no answer, yes or no) and from what you write in the new **What matters to me** box. By itself it
  only does things that can be undone; anything that could lose work is a question first, at every safety level.
  Settings → Day → **Looking after you by itself** now has: on or off, which brain decides, what matters to you,
  *Read the start of new messages* (on: the first line of a new message goes to Claude so it can judge it), *Read
  errors in my terminal or editor* (off), *Lock when I leave with my phone* and *Most looks a day*. Your old
  choices carry over: your important people become a line in *What matters to me*. The work limit, timers,
  calendar reminders, the briefing and wrap-up, focus and study mode stay exactly as you set them.
- **WhatsApp: choose several communities and other groups** in Settings → WhatsApp: add and remove communities, find
  each one's groups, and add groups that are in no community (listed through WhatsApp's own Groups filter, never a
  private chat). Removing asks first. The phone lists the groups under a heading per community and "Other groups".
  The Chats card lists each community as a row (how many groups, Check name, Find groups) with Other groups last; a
  search's groups open in the same card as a tick list with pages; the chosen groups are removed from their tiles in
  the Groups card, so no name is listed twice.
- **WhatsApp settings** can now hold several communities and standalone groups (a group's name may be confirmed
  only once). An old single-community `whatsapp.toml` loads as it was and is saved in the new form.
- **WhatsApp** says "None of your chats is called …" (not "your community's groups") when no group fits what you said.
- **WhatsApp never touches a person named like one of your groups:** Jarvis checks that the chat it opened is a
  group, and closes it and says *"that chat isn't a group, so I won't touch it"* if not. If two chats in WhatsApp
  have the same name as one of your groups, it opens neither and asks you to rename one.
- **No-lock works on a new system by itself:** on Omarchy it now turns on Omarchy's own *Stay awake* instead of
  needing a line added by hand to your idle plugin. While it is on, the screensaver doesn't start either. A Stay
  awake you turned on yourself is left alone, and Jarvis's turns itself off at the end even if Jarvis has stopped.

- **Choose how often WhatsApp is checked from the web UI:** the *Watch my groups* card has a list beside its switch:
  every 5, 15 or 30 minutes, or every hour (as on the phone). Turning the switch on or off keeps your choice, and
  changing only how often starts no check right away.

- **Join in talks like a member of the group:** with Join in on, Jarvis now takes part in light group chats about as
  often as a friend reading along (up to once every half hour per group), not once every few hours. Replies it sent
  for you no longer count as you being in the chat. With *Join-ins: Suggest first* each one is offered to you; choose
  *Send by itself* to let it chat on its own.

### Fixed
- WhatsApp news held during a call, the day's summary and the sent-message counts are no longer lost when Jarvis
  restarts.
- A WhatsApp check that finds nothing new now leaves a line in the log, so you can see the checks ran.
- "Play the first video" right after opening YouTube on an empty workspace no longer tries Chrome's blank New Tab page.
- "Close YouTube" is said done only when YouTube's tabs are really gone; a key press no longer counts as proof.
- The Groq key is labelled for what it does now (hearing Hindi and Hinglish, WhatsApp voice notes), not "backup brain".
- When a button can't be found by its words, Jarvis tries the page itself and then the screen agent before giving up.
- **Claude's usage limit is recognised again, and Jarvis waits until it resets.** Claude's newer limit message
  wasn't seen as a limit, so every part of Jarvis tried again each minute for an hour. Now everything waits until the
  reset time the message gives.
- **The proactive Jarvis no longer thinks again for every WhatsApp group message.** Busy groups woke it every minute
  or two, spending your Claude plan on "nothing to say". Groups the WhatsApp assistant watches no longer wake it; a
  message from a person still does.
- **WhatsApp reactions never worked.** Every reaction failed ("I couldn't find that emoji"): Jarvis now finds WhatsApp's
  emoji buttons, sees the reaction appear, and takes one back the way you do. It reacts with 👍 ❤️ 😂 🙏, the emojis
  WhatsApp shows at once (✅ and 🎉 aren't there, so they are gone from the list).
- **WhatsApp never saw emojis, so its replies had none.** WhatsApp draws emojis as small pictures, and Jarvis skipped
  them: it learned you never use emojis, and an emoji-only message reached it empty. It now reads them, so its replies
  can use them the way you do.
- **WhatsApp: "I can answer 1 myself", then nothing.** A group you just added starts read only, where Jarvis sends and
  offers nothing; the digest still counted its ready reply. Now, right after you add groups, Jarvis asks once whether
  to reply in them by itself (*Auto* or *Keep read only*), and the digest names a read-only group instead of counting it.
- **WhatsApp: "yeah, just go ahead" didn't send the reply offered.** Natural answers like "haan bhej do" or "go ahead
  and send it" now send it; "later", "no", "change it…" or "send it to someone else" still send nothing.
- **WhatsApp: a group's chat stayed open after a check.** Jarvis now closes it from the chat's menu when Escape doesn't
  work, and closes a chat it left open before.
- **WhatsApp: messages you opened on your phone first were never read.** A group with no unread badge whose last
  message is newer than what Jarvis saw is read too, from where it left off.
- **WhatsApp wished the wrong person.** Someone said they had an exam too, and Jarvis wished the person they were
  replying to instead. A reply that names someone other than the person it answers is now offered to you, never
  sent by itself, and people without a contact name keep one name in every check.
- **WhatsApp: a reply Jarvis had ready for an Auto group waited for your yes.** A reply that couldn't go out at
  first (WhatsApp couldn't open the group, or you were typing there) was only offered in the hourly round-up. Jarvis
  now tries it again at the next check, within the same limits.
- **WhatsApp on another workspace couldn't find some groups and read only a few messages.** Hyprland stops drawing
  a window you can't see; the README's troubleshooting has the one-line window rule that keeps WhatsApp drawn.
- **WhatsApp: a reaction WhatsApp couldn't add sent nothing.** When a reaction fails (WhatsApp's reaction picker
  doesn't show that emoji), Jarvis now sends its written reply instead.
- *"Close all the apps and shut down my computer"* closed the apps but didn't shut down (saying it without "my
  computer" worked). It shuts down now, as it does with "restart my computer".
- **WhatsApp joins the conversation much more:** with Join in on, Jarvis now joins most live chats, everyday council
  chat included (it used to stay out of anything about work), and on exams and marks it is warm and motivating. A
  join-in it has decided on is no longer thrown away for being "not sure enough", a sticker at the end of a chat no
  longer keeps it out, and it may join every 15 minutes per group. In Auto groups it also reacts (😂 on jokes, 🎉 on
  good news, 👍 on done updates), answers general questions and light chat, and answers a message that tags you
  itself when it can, asking you only when the answer needs you. Its own replies no longer make it go quiet.
- **WhatsApp is quicker:** a busy chat is checked within 2 minutes even if it never goes quiet, checks go on while
  Jarvis is asking you about a reply, and a chat you already read on your phone is still seen. Reload the WhatsApp
  extension in `chrome://extensions` (0.1.72).
- **WhatsApp decides like a person, not by rules:** one model reads each group once per check and decides whether
  to reply, react, ask you or stay quiet; the extra rules that held replies back (how sure it was, a word like
  "exam" anywhere in the chat, a 20-minute window for joining in) are paused. With Join in on it joins any chat in the
  group, also between others, when it judges a friend would; only politics, religion and offensive talk stay out. Auto limits: up to 60 replies an hour
  (one a minute); after 6 in one group in an hour the rest are offered to you; a chat you typed in waits 5 minutes.
- **WhatsApp replies the way you do:** mostly a few words ("ok", "haha", a joke back), acknowledging updates once,
  keeping a chat with you going, reacting to photos, videos and links people share, and answering "@all" messages.
- **WhatsApp reads every group you ticked:** a group with the same name as a group in your other community was
  refused at every check ("two of your chats are called that"); Jarvis now tells them apart by their community.
  Reload the WhatsApp extension in `chrome://extensions` (0.1.73).
- **The answer reader opens where you left it:** closing it and opening it again (Super+Shift+R) shows the same
  answer, scrolled to the same place, instead of the top of the newest answer. A new answer still shows from its top.
- **Leaving a Meet call you host:** "leave this call" and "end it for everyone" press the right button (the one named
  exactly *Leave call*). When Meet doesn't open its *Just leave the call / End the call for everyone* box, Jarvis
  brings the call on screen and clicks Leave call and your choice with the real pointer, as you would, and says it
  is done only when the call is really over. It uses the screen agent, so pictures of the screen go to Claude (it
  asks first if your privacy setting says so).
- **Clicking works right after installing:** the mouse permission now applies to you at once, without logging out and
  in again (run `install.sh` once more to get it). When clicking isn't allowed, Jarvis says how to fix it.
- **Code in an answer is shown in the reader:** when Claude wrote code in a short answer, it was neither said nor
  shown, though Jarvis said "the code is on screen".
- **WhatsApp leaves the chat as it found it** when a new-message popup with a close button, or a group's "Review
  requests to join" bar, is on the page. Reload the WhatsApp extension in `chrome://extensions` (0.1.71).
- **WhatsApp says when it can't reach Jarvis:** with its link to Chrome not set up yet (right after a fresh install),
  Jarvis says so and where to set it up, instead of waiting without a word.
- **"Close all the apps" closes minimized windows too**, and *"quit all the apps (on my computer)"* is the same
  instant command. While you are in a call (another app is using the microphone) it always asks yes or no, even at
  the "free" level, instead of counting down.
- **A few misheard words are checked first:** when Jarvis heard a short command unsurely and it matches nothing it
  knows, it asks *"Did you say …?"* instead of sending it to Claude.
- **No short freeze on the first voice command:** the memory model loads in the background when Jarvis starts.
- **WhatsApp never answers a message older than 48 hours:** no draft, no offer, no automatic reply and no "needs you"
  for it; it still goes into the group's summary.
- **WhatsApp learns how you text once, for every chat:** Jarvis writes a few lines on how you text (tone, how you
  agree, ask and decline, your phrases) from your messages in every group it reads, and every reply is written that
  way. See it, or forget it, under *How you text* in Settings › WhatsApp, or with `python run.py style show`.
- **"Close all the apps except …"** now understands a workspace (*"except the app in workspace 2"*) and *"this app"*,
  and an exception it doesn't know stops the whole close (*"I don't know which app … is, so I closed nothing"*). It
  used to close everything. The question says what stays open.
- **On a Mac, "close all the apps"** also quits the apps still running in the Dock with no window (closed with their
  red button); *"close Music"* quits Music even when it has no window. Finder is never quit.
- **YouTube:** *"close the YouTube tab"* closes YouTube's tabs; *"close YouTube"* no longer closes YouTube Music;
  *"switch to the YouTube tab"* picks YouTube when YouTube Music is open too.
- **"What's the temperature in Delhi?"** is answered (*"In Delhi it's 18 degrees and mostly clear."*) instead of
  opening a search. Only the city's name is sent, to Open-Meteo.
- **WhatsApp checks stopped at one group:** every check said *"I couldn't make sure there's only one group named
  …"* about the same group and read nothing. WhatsApp draws its search results inside the chat list, with the
  messages it found listed under them and titled with their group's name; Jarvis now tells those apart and counts
  only chats. A group that can't be read no longer stops a check: the others are read and the answer says which one
  couldn't be; checks by themselves leave it out for 15 minutes. Two WhatsApp tasks at once (a check by itself and one
  you asked for) now wait for each other instead of typing in the same search box. Your groups' names are no longer
  written in the log.
- **"Find groups" said "WhatsApp's Groups filter isn't there":** WhatsApp shows a count on the chip (*Groups 3*); it is
  found now.
- **WhatsApp review fixes (final review of this release):** a person you set to *always ask* (or *skip*), and a topic
  you always answer yourself, never get a draft borrowed from another group, so "send all" cannot send it; cancelling
  a scheduled message whose question is already open now withdraws the question, and a later "yes" sends nothing; a
  group with the same name as one of yours is refused even when it is not drawn in WhatsApp's list (Jarvis counts in
  WhatsApp's search results too); a scheduled message left half-sent by a crash or a timeout is kept and said to be one that
  "may have gone out", so check WhatsApp before sending it again; a damaged decisions file no longer stops every check;
  a scheduled send is pre-approved only near its time and for the message it answers; a message to several groups where
  only one is left names that group alone.
- **WhatsApp's ready replies ask once:** Jarvis now says what a ready reply answers and what it would send (*"For
  Asha in Events Team, who asked: "Is it at 5?" I'd say: "Yes, at 5." Send it, or later?"*). At the "free" safety
  level, *"send it"* or *"send all"* sends it after one line you can stop, instead of asking *"Say yes or no"* again.
- **The morning briefing at night:** a briefing (or wrap-up) is said only within two hours of its time and never
  twice after a restart. A PC that came back from Windows with its clock hours off got the 09:00 briefing at 21:38.
  The daily backup no longer runs twice after a restart.
- **The briefing's calendar** says each event's time and title (*"all day: Reading hour"*) instead of reading the
  Calendar page aloud, hour labels and all. Its mail leaves out Gmail's Promotions and Social tabs.
- **"You usually start with …"** is offered only when your first time at the PC begins before 2 PM, not in the
  evening.
- **WhatsApp at start** is opened when Chrome's extension is connected but no WhatsApp page is open (it waited five
  minutes before). The log no longer repeats the same skipped look every 30 seconds.
- A USB device seen before a restart of Jarvis is no longer announced as new after it.
- The log no longer reports a stall while Jarvis waits idle around a sleep, and says "Tailscale isn't up" once.

## [0.1.45] - 2026-12-13

### Fixed
- **Mac, from the second tester's run:**
  - Jarvis now sees Claude Code, Codex and Antigravity running on a Mac, can read and answer them, and starts a new
    one in a Terminal window (macOS asks once whether Jarvis may control Terminal).
  - *"How many apps are open?"* counts the apps in the Dock and each one's windows, minimised ones too.
  - *"Send me a screenshot"* from the phone sends the screen instead of "your screen is empty".
  - *"Open System Settings"* brings an app that is already open to the front; *"minimize"* is no longer reported as
    failed; *"maximize the terminal"* finds the window even after its title changed or on another desktop.
  - Opening a file, *"why is my computer slow?"* (it also says when Low Power Mode is on), the list of open ports
    and Jarvis's own memory use work on a Mac.
  - The Claude Desktop app is found on a Mac.
  - *"Turn off the screen share in the Meet"* stops the share (the call's name after it used to go unmatched), and
    *"am I sharing?"* reads the call page on a Mac.
  - A request longer than a minute is no longer acted on half-heard: Jarvis says where it stopped and waits for
    the rest.
  - The brain knows it runs on a Mac and closes a tab with Cmd+W.
- **Pairing a phone:** the installer and every update install `qrencode` (it draws the pairing code), and the error
  says how to install it. The Mac installer installs every tool Jarvis uses with Homebrew, and Claude Code when it is
  missing, in the one command.
- **Tailscale is optional** on Arch and on a Mac: without it the phone works on the same Wi-Fi, and the Phone page no
  longer shows that as a warning. A Mac's Tailscale app is found by itself.
- *"Ask Claude Code to look at Jarvis"* finds Jarvis's own folder wherever it was installed.
- *"Play …"* says the song's name instead of "Playing YouTube Music", quitting Jarvis mid-answer no longer speaks an
  error, and a dropped browser connection during a step is retried once.

### Changed
- **Ready for more systems.** Everything Jarvis does with windows, the screen and the keyboard now goes through one
  layer, so Debian, Ubuntu, GNOME and macOS can be added later without changing how it works on Arch. Nothing
  changes for you. `python run.py doctor` now also says which system and desktop Jarvis found.

### Added
- **Jarvis on macOS, in beta.** Jarvis now runs on a Mac (macOS 13 or newer) through its own menu-bar app: it
  starts Jarvis, keeps its permissions, and has Talk, the web UI and the reader in its menu; talk with
  Cmd+Option+Z. Install it with the same one command as on Arch (after Homebrew): it installs every tool, Claude
  Code when it is missing, Jarvis and its app, and the first run opens each permission it needs in System Settings.
  Updates come by themselves and restart the Jarvis app, and `jarvis uninstall` removes it from a Mac too. The
  README and the website's Install page have the Mac steps.
- **The web UI and the phone app speak your computer's language:** on a Mac the web UI shows Mac keys (⌘ K for
  search), the commands a Mac runs, says "Mac" instead of "PC", and leaves out settings a Mac can't use; the phone
  app says "Mac" too when it is paired with one.
- **The website shows where Jarvis runs:** Arch Linux (Omarchy, Hyprland), and macOS in beta with its own install
  guide.
- **The hover bot on a Mac.** Jarvis's character now floats on a Mac too, the same four characters as on Linux:
  click it to talk, right-click to stop, drag it anywhere. It is hidden from screen shares unless you choose
  otherwise.
- **WhatsApp replies sound like you.** Jarvis learns from the messages you type yourself: small or capital letters,
  the dots at the end, which emojis you use, how you spell Hinglish words. Replies come in the language of the
  message they answer (English or Hinglish); say *"in English"* or *"in Hindi"* to choose. Teach it faster from a
  chat you export: `python run.py style import chat.txt`. `python run.py style show` shows what it learned.
- **Jarvis learns your style by itself:** a few minutes after it starts with WhatsApp open, it reads back through
  each of your groups once and keeps the messages you typed, only on your PC. `python run.py style learn` does it
  again now.
- **"Delete them for good"** deletes files permanently instead of putting them in the Trash. It asks once and says
  it can't be undone. Without "for good" or "permanently", files still go to the Trash.

### Fixed
- **On a Mac (from the first real test):** "close Finder" closes Finder's windows instead of quitting Finder; an app
  that is minimised or on another desktop counts as open and comes back; opening an app that is already open works
  without the Accessibility permission; a web request uses the Chrome profile that has browser control when your
  default profile has none, and `doctor` says which profiles have it; the microphone closes by itself after a minute
  if the second key press is missed; `doctor` warns when Low Power Mode will make speech slow; running the tests on
  a Mac no longer touches your Chrome or opens Jarvis.
- **WhatsApp replies follow the conversation.** Before, a reply by itself saw only the newest few messages, so it
  could thank you for praise meant for someone else or answer a "haha" to your own message with something made up.
  Now Jarvis reads the earlier messages and the thread a message belongs to, keeps summaries of the last 6 hours,
  never answers a message meant for someone else, and sends nothing by itself in a chat where you wrote in the
  last 10 minutes. Reading a group also never mixes in another chat that is open in WhatsApp at the time.
- **WhatsApp no longer asks about what was already answered.** Before, a question kept for the hourly round-up was
  still asked after Jarvis had replied to it, after you replied from your phone, or after someone else answered it,
  and a long chat during a call could be asked about again and again. Now Jarvis looks at the group again before
  the round-up and leaves out what is settled. A ready reply is not offered once the chat has moved on, and a
  message already answered (by Jarvis or by you through Jarvis) is never offered again.
- **"Ask Claude Code to do what I asked you" now sends the whole request.** Before, Claude Code got only those words
  and didn't know what you meant. Jarvis also offers Claude Code for jobs it has no action for (installing software,
  setting up a virtual machine), and *"open Claude Code in an empty window and ask Claude Code to …"* opens one
  session on a free workspace with your task.
- **Watch my groups keeps going when you close WhatsApp.** Before, the checks stopped without a word until Jarvis
  restarted. Now Jarvis opens WhatsApp again out of sight after about 5 minutes. Switch Watch my groups off to keep
  it closed.
- **Deleting several files asks once, not once per file.** Three files used to be three questions; now one
  question names them all, and your yes removes them all.
- **Jarvis says less while removing files.** Long file names are cut to their first words, the result is one short
  line ("Moved 3 files to the trash."), and the question is asked without extra words around it.

## [0.1.44] - 2026-12-10

### Added
- **The phone app has a changelog:** the update card's Changelog button shows what the new version changes before
  you install it, and Settings → App → Updates → Changelog shows what changed in the version you have.
- **"Open the control panel"** by voice opens the web UI (also *"open the dashboard on settings"*). Before, only
  Super+Shift+J and `python run.py ui` could.
- **"Close my work profile"** closes every tab of that Chrome profile, one by one, so its window closes. Before,
  only the tabs Jarvis had opened were closed. WhatsApp Web stays open.

### Fixed
- **"Close all the apps and shut down" takes a few seconds, not 25.** Chrome keeps running after its last window
  closes, and Jarvis waited 15 s for it before asking it to quit; it now asks after 1 s.
- **Jarvis stops cleanly when the PC shuts down.** The sound server stops at the same moment, and closing the
  speaker could hang until the system killed Jarvis.
- **Asking Claude Code about "the problem you just found" works.** The coding agents' brain now hears what the
  main brain said just before, and the other way round.
- The history of a close-all said "close nothing" after the windows had closed; it keeps the words said first.
- **"Close YouTube" closes the YouTube tab** a song is playing in. Before, it looked only for the YouTube web-app
  window and said "YouTube isn't open".
- **"Close Claude Code" closes the Claude Code job Jarvis started.** Before, it looked for an app of that name and
  left the job running.
- An action that finished after its request was cut off (a new press on the phone) was saved in the next request's
  history; it is only logged now.

## [0.1.43] - 2026-12-09

### Added
- **A website** at lucifer046.github.io/JARVIS: a home page with the demo videos and the main features, and a page
  each for the features and the safety gate, the whole install guide with copy buttons, every download (the Android
  app, the source code, the container image), everyday use and troubleshooting. The README, the user manual, the
  feature list, the changelog and the community documents can be read on it too. The home page opens with a JARVIS
  wordmark whose letters outline when you point at them and jump when clicked. Every page credits the developer, with
  links to GitHub, LinkedIn and Instagram, and their photo. The demo videos play with sound (Mute turns it off) and
  their bar jumps to any moment.
- **The website can be found by search engines and AI tools:** every page is built as real HTML with its own title,
  description and preview, with a sitemap, structured data and an `llms.txt`; a new link-preview picture (98 KB). Published from `site/` by GitHub
  Actions.

### Changed
- **The Coding agents page** shows a tile for every agent and, beside your prompts, the chosen one's whole answer
  with its headings and lists (answers were cut at 300 characters).
- **The web UI says less:** help notes are one short line; a More link opens the user manual for the detail.
- **SECURITY.md** describes today's protections: updates only from published releases, the phone app's checksum
  check, fingerprint approvals, pairing, uninstall only by you, and the privacy check.

## [0.1.42] - 2026-12-08

### Added
- **Calendars per Chrome profile:** up to four Google Calendars (Settings → Day → Calendars), each tied to a Chrome
  profile (Work, Study) through its secret iCal address, read every five minutes. One reminder before each event at
  the time you choose, once more at the start only if you haven't joined. "Got it" stops that event's reminders,
  "remind me in 5 minutes" snoozes, "stop reminding me about …" mutes it.
- **Join meetings by voice:** "join my DBMS lecture", "join my next meeting": opened in that calendar's profile, the
  mic and camera turned off, Join pressed. "What's next" and "what do I have tomorrow" read your calendars.
- **Important mail in the briefing,** from the Chrome profiles you pick; Meet updates, attendance sheets, recordings
  and newsletters are skipped.
- **Rename the assistant** (You → Profile & look, the phone, or "change your name to Friday"): it answers to the new
  name and still to Jarvis, and says and shows it everywhere; the top-left badge, commands and folders keep Jarvis.
- **The phone app updates itself:** a new release shows on Home and in Settings → App → Updates; Update downloads it,
  checks it and opens Android's installer (Android asks first). From GitHub is the fallback.

### Changed
- **Updates come only from published releases,** on the PC and the phone: pushing code updates nobody, and an install
  updates to exactly the release.
- **The chat's messages redrawn:** a header line with the name, time and speed, cut-corner bubbles, and chips for what
  each reply did (✓ joined, ✕ failed, waiting for your yes).
- **The web UI's own dropdown** everywhere, instead of the browser's.
- **The phone's Settings regrouped** (You, Talking, Your day, Connected, Safety, App), same look; Gender is a dropdown.
- **The phone's dark look is grey-black,** not bluish.

### Fixed
- Browser tasks no longer fail with "the extension didn't connect" after a restart: running the tests could point
  Chrome at a temporary copy of Open Browser Use, emptied at the next start. Tests can no longer change your setup,
  and a broken link is now said at once ("run python setup.py"), in the Browser setup checklist and in
  `jarvis doctor`.
- Restart in the web UI closed its window; the window now stays open on the same address and reconnects.

## [0.1.40] - 2026-12-08

### Added
- **Search** in the web UI's top bar (also Ctrl+K and /): type any words and open the page, the setting or the switch,
  even when they aren't a page's name ("firewall", "gender", "how fast Jarvis speaks").
- **Sir or ma'am:** a gender choice beside your name (You → Profile & look). Jarvis calls a woman "ma'am" and a man
  "sir" in everything it says and shows, and Claude does too.
- **Uninstall:** `jarvis uninstall` removes Jarvis and keeps your data (`~/.jarvis`) and API keys. Only you can run
  it, in your own terminal, with a typed yes and your password; Jarvis itself never can. `jarvis doctor` and the
  README show how to update and uninstall.
- **An angry look** for all four desktop characters, on your behalf (never at you): when Jarvis blocks something
  dangerous or says a security alert.
- **Copy buttons** on every command the web UI shows and on code blocks in both answer readers.

### Changed
- **Install means install:** a click on Install installs the update and restarts Jarvis by itself, with no second
  question.
- **The Panda, Owl and Penguin redrawn** as cute baby animals in vector art: sharp at any size, every pose kept.
- **Leaving with your phone** locks the PC and tells your phone, instead of asking at the PC nobody is at.
- The desktop character is **shown in screen shares** by default; hidden, it was a black dot to people on a call.
- Clock times are said in words ("ten PM", not "22:00").

- The web UI is a command deck, dark only: a living core in the middle of the Overview with its panels left and right,
  joined to it by lines with dots; Ctrl+K to jump anywhere or ask Jarvis; four palettes named by colour (Cyan,
  Bamboo, Ember, Ice) that follow your desktop character. The light/dark switch is gone.
- Every page is in the sidebar as one tree (Deck, Connected, Setup), with no tabs in the top bar, so nothing scrolls
  sideways. Each feature keeps its setup beside it (Browser → Setup, WhatsApp → Setup); Phone, Privacy and API keys
  have their own pages. Check for updates sits at the bottom of the sidebar.
- One layout on every screen: the deck grows on a big monitor or an ultrawide and shrinks on a small laptop instead
  of rearranging. Cards side by side are the same height, input boxes line up, and empty corners hold something useful.
- Easier to read: bigger labels and small text, brighter secondary text, a wider body font; state tags (set,
  connected, failed) stand out a little from plain ones. The footer comes after the end of each page.
- Calmer motion: cards don't tilt with the mouse or lock on a click; every card lights up with corner brackets on
  hover; the sidebar's lists and page changes glide a little slower and smoother. Times are picked with the deck's
  own picker.
- The README is a complete setup guide: Claude Code, the AssemblyAI and Groq keys, the install and wizard, the
  browser, WhatsApp, the phone app with Tailscale (installed, started at boot, kept signed in) and the firewall,
  then starting, updating and troubleshooting.
- Removing a phone, a memory, a learned shortcut or a name, cancelling a task, closing a coding agent or replacing a
  saved key now asks "are you sure?" first; one click used to do it at once.
- The first-run wizard asks about 4 questions instead of about 17: the keys and a mic test (and your name if your
  account has none). The voice and safety level keep their defaults; `jarvis first-run --full` asks about everything.

### Fixed
- Web tasks no longer fail with "Grouping is not supported by tabs in this window": the web UI opens in Jarvis's own
  small Chrome, and new tabs never land in an app window such as WhatsApp's.
- WhatsApp setup needs no terminal and no file picker: **Allow** and **Show folder** (drag it onto the extensions page).
- A very loud microphone was taken for silence; a turn that heard nothing now says why (no key, too quiet, too loud).
- Fewer slow turns when Groq is slow, and short noise is no longer taken as a request.
- The start message no longer says WhatsApp "isn't set up" when it works.
- `jarvis doctor` checks that the desktop can show a file picker.
- "Play <song>" and "open YouTube Music and play <song>" find the song and start it; a loaded song no longer sits
  paused, and YouTube Music tabs answer "pause" and "play".
- "Close all the apps and then shut down" no longer stops because Chrome keeps running in the background.
- Joining a Meet is no longer reported as failed when it worked, and "end the meet for everyone" answers Meet's last
  question.

## [0.1.29] - 2026-12-06

The first public release of version 1: install with one command, keep it up to date from GitHub, and use it from
your phone.

### Added
- **One-command install** (`install.sh`), a **first-run wizard** (`jarvis first-run`) and a full `jarvis doctor`.
- **Updates from GitHub** with an automatic rollback when a new version doesn't start. Check and install from the bar
  panel (**Check for update**), the web UI (**Update**) or by voice ("update Jarvis").
- **Browser setup checklist** in the bar panel and the web UI (Settings, Browser): Chrome, browser control, the
  extension in each profile, the default profile, and connecting WhatsApp.
- **Android app** as a download (`jarvis-android-arm64.apk`): talk or type, files, screenshots, and approvals with
  your fingerprint.
- **Container image** `ghcr.io/lucifer046/jarvis` (the repository's Packages): Jarvis installed in a clean Arch
  Linux, for running the tests and trying the commands.
- **Privacy check** (`privacy_check.py`) that runs before every commit and push, and keeps personal details out of
  the repository.
- HUD and About pages in the web UI.
- Dual licence: MIT or GPL-3.0, your choice.

### Changed
- README, feature list and user manual rewritten, with a step-by-step setup guide.
- The voice model is chosen per computer: Supertonic 3 on a strong CPU, Phonon on a weak one.
- Shell commands are checked more strictly: what a wrapper runs counts, and key files are never read.

### Fixed
- "Restart yourself" said with extra words restarted the whole computer; it now restarts Jarvis, and a model can't
  turn "restart yourself" into a computer restart.
- Joining a Meet you opened yourself: a press of Join that did nothing is pressed again.
- After a restart, Jarvis always comes back on its own web UI port (F324).
- Many fixes from daily use; each one is listed in [docs/fixes/BUGS.md](docs/fixes/BUGS.md).

## Earlier build steps (0.1.1 to 0.1.38)

Built and used day to day before the first public release: the voice loop, the safety gate, desktop control, screen
reading and the screen agent, the Claude brain with learning, the desktop character and bar panel, the web UI, the
browser agent and site skills, the WhatsApp assistant, long-term memory and research, system tools, hand gestures,
phone access and the Android app, coding agents, the work limit, study mode and speaking up by itself. See
[updates/v1](updates/v1/README.md) for each step.

[0.1.40]: https://github.com/lucifer046/JARVIS/releases/tag/v0.1.40
[0.1.29]: https://github.com/lucifer046/JARVIS/releases/tag/v0.1.29
