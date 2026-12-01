# Phone app redesign 2: one dock, premium and organized (D207)

Status: **approved by the owner 2026-11-30**, with the Inbox question text shown; **built 2026-11-30** as v1.38 ([update log](../../updates/v1/v1.38.md)).
Mockup (the chosen version, "v4"): [phone-app-redesign-2-mockup.html](phone-app-redesign-2-mockup.html), open it in
any browser. It shows Home (light and dark), Chat, PC, Files and the Inbox with the owner's real data.

The first redesign (v1.33, [phone-app-redesign.md](phone-app-redesign.md), D168) gave the app the web's skeuomorphic
look. This second one keeps that look and reorganizes the app around it.

## 1. Why

The owner looked at every page of the installed app (screenshots, 2026-11-30) and found it messy and generic:
"so generous type looking", "it still has a lot of AI slop", "think premium, build premium". What they saw:

- **Two heavy black bars at the bottom** (the ask dock and the tab bar) plus the top bar take about a third of the
  screen; the pages feel cramped.
- **AI-made tells:** bright cyan gradient pills for everything you press (tabs, Send to PC, your chat bubbles);
  monospace, letter-spaced text for decoration ("Tailscale", "MON 30 NOV", timestamps); uppercase tracked section
  headers ("YOUR PC NOW", "RECENT"); HUD corner brackets on the last turn.
- **Developer words in the app:** "They are set on the PC (phone.quick_buttons in the settings file)", "JARVIS ·
  FAST RULE", a raw `media.control` shown as something the owner typed.
- **The Inbox** is twenty identical lines of "Jarvis needs your yes" with nothing to tell them apart.
- **Files** is a plain list with a duplicated "Documents" row and a floating button over the list.
- **PC** shows four identical ring gauges (a "Tasks: 0" ring means nothing).

Success: the owner opens the app and it feels like a well-made instrument for Jarvis, calm and organized, with more
room for content, and nothing on screen that reads as generated filler.

## 2. Goals, non-goals, anti-goals

**Goals**
1. One bottom bar instead of two (the "Dock A" layout), giving each page about 180 px back.
2. Every page reorganized as in the mockup: Home, Chat, PC, Files, the Inbox; the top bar on every page.
3. One premium line-icon family everywhere, no emojis and no mixed icon styles.
4. The skeuomorphic look kept and made to mean something (section 4.1).
5. It works in all 8 character looks (Jarvis, Panda, Owl, Penguin, … in `theme.dart`) in light and in dark.

**Non-goals**
- The web UI (`ui/web/`). The owner: "first redesign the app's UI, then we will think about the web UI." After this
  the phone no longer copies the web's look exactly (D168 said it did); that is expected until the web is redone.
- New features beyond what the mockup shows. No new PC abilities except the two small additions in section 6.
- Settings screens: they keep their structure. They only get the new icons, the new top bar, the theme switch's
  setting and the "where replies play" row (section 4.3).
- The pairing screen and the offline banner keep their behaviour (restyled only).

**Anti-goals (a failure even if it works)**
- Emojis anywhere, or icons from two different families.
- A new reactor. The owner rejected the mockup's drawn reactor: **the reactor stays exactly the one the app has
  today** (`orb.dart` `Orb`), in every place it appears.
- Decoration for its own sake: monospace or uppercase spaced-out labels, gradient pills, glows on things that are
  not Jarvis being alive, explanatory filler text, developer words.
- Slower drawing. The v1.33 lessons stand (F151-F153: one shadow per surface, the reactor's still parts drawn once,
  measured 2.4 ms a frame on the owner's phone). The redesign must not bring that back up.
- The phone holding logic of its own: it still only shows what the PC says and sends what you press (AGENTS.md §3).

## 3. Approaches considered

| Approach | What it is | Trade-off | Chosen? |
|---|---|---|---|
| A. Restyle only | Same layout and pages, new look applied | Smallest job, but keeps the two bottom bars and the cramped pages | no |
| **B. Restructure** | A, plus one dock, pages reorganized | Biggest win for "organized"; the owner has to get used to a new dock | **yes (owner, 2026-11-30)** |

Inside B, two docks were mocked up:

| Dock | What it is | Chosen? |
|---|---|---|
| **A. Four tabs around the talk knob** | Home · Chat · knob · PC · Files; typing lives on the Chat page | **yes (owner)** |
| B. Tabs, knob and a keyboard key | type from any page; Files folded into PC (3 pages) | no |

Three visual versions were compared side by side (v3, v4, v5). The owner chose **v4**: floating cards with soft
shadows, the amber/coral edges, coloured file and inbox tiles, the cyan glow on the open tab, the greeting. v5
(flat plates, no stripes, plain icons, no greeting) was judged less good-looking. Build v4, not v5.

## 4. The design (decided)

### 4.1 Rules for every screen

- **Surfaces:** the dark bars (top bar, dock), the dotted sheet, raised cards, sunken wells and raised keys, from the
  existing `Surface` kinds and `theme.dart` tokens. **Raised** = a card or a key; **sunken** = something you read
  (a meter panel, a text box, the segmented switch's track); **glowing** = Jarvis is alive (the reactor, the open
  tab's icon, the talk knob's ring). Nothing else glows.
- **Your own actions** (Yes, Send, the send-to-PC key, the player's play key) are **dark raised keys** in light
  looks. In dark looks the same keys use the look's strong colour (cyan in Jarvis dark), as in the mockup's dark
  Home. Neutral keys (No, the remote's keys) are light raised keys.
- **Type:** the app's Inter stays (the owner was offered a font change and did not take it). Sentence-case section
  headings in a medium weight, never uppercase-spaced. **No monospace anywhere**; numbers use tabular figures
  (Inter's `tnum`) so times and percentages don't jump.
- **Words:** no developer words on any screen (setting names, rule tiers, action kinds). No filler hints.
- **Motion:** as today, every animation honours the phone's "Remove animations" (`MediaQuery.disableAnimations`).

### 4.2 The frame (every page)

**Top bar** (dark bar, as today's shape): the small reactor (today's mini reactor), Jarvis's state word ("Ready",
"Listening" …), a small green status light, then three round knob buttons: **light/dark switch**, **settings**,
**bell** with a coral count badge. "Tailscale" and other connection words are gone from it (the offline banner
still says what is wrong when the PC can't be reached).

- **Light/dark switch:** a moon in light mode, a sun in dark mode. One tap flips light ↔ dark and stores the choice
  (`LookChoice.pin`). Until the first tap the app follows the phone, as today; **a long press returns to following
  the phone**. Settings → This phone keeps its existing three-way choice, which shows the same value.

**Dock A** (one dark bar at the bottom): **Home · Chat · talk knob · PC · Files**. The talk knob is raised above the
bar's middle with a dark collar and a thin cyan ring. It keeps today's behaviour exactly (press and hold to talk, a
tap for a tapped turn, the mic level ring, Stop while Jarvis is busy). The open tab: icon in the reactor colour with
a soft glow, its label bright, a short glowing line under it. Swiping between pages still moves the tab marker
(today's `_TabsArea` behaviour).

- **Typing** lives on the Chat page (4.5). There is no text box on other pages. Tapping the Chat tab while Chat is
  already open puts the cursor in its box and opens the keyboard. (A long press on the knob is push-to-talk, so it
  can't also open Chat.)
- **Where replies play** (phone / PC / both) leaves the dock, since the dock's left button goes away. It moves to
  Settings → This phone as a three-way choice, same values as today (`say_on`).
- F220 keeps working: when a call holds the phone's mic, a tap on the knob opens Chat with the keyboard up instead
  of the mic.

### 4.3 Settings

Structure unchanged. Changes: the new top bar and icons; This phone gains "Where replies play" (4.2); the look's
three-way choice stays there. The Quick buttons sheet loses its developer sentence.

### 4.4 Home

Top to bottom (mockup screen 1, dark 1b):
1. **Greeting**: "Good morning, Alex" (title) and one line under it: the date in words ("Monday 30 November") and,
   when one runs, what is running ("Study mode until 01:51", "Focus until 16:45"). No monospace date.
2. **The reactor**, today's `Orb`, centred, as today. (The mockup's caption "Listening for you" under it is
   optional: the state is already in the top bar; leave it out unless it adds something.)
3. **Approval slip** (only while a question waits): a warm-tinted card with an amber edge on its left, a small
   question icon and "Jarvis needs your yes", the question in bold, then **No** (light key) and **Yes** (dark key).
   It replaces today's `QuestionCard` look; same answering path.
4. **Last turn card**: a small line "You · 23:51 · <what you said>", then Jarvis's reply as the main text. No HUD
   corner brackets, no "JARVIS · FAST RULE" label, no "YOU · SPOKEN" label.
5. **The remote**: a row of five round raised keys with a short label under each: the **first four quick buttons**
   from the PC's `phone.quick_buttons`, then **More**. More opens the keypad sheet: every quick button, grouped
   under **Media**, **PC** and **Ask** headings, without the developer sentence. Toggle buttons keep their lit state
   (D190: mute, mic, play show on/off).

### 4.5 Chat

(mockup screen 2)
- **Your messages**: dark raised bubbles on the right, tail corner bottom-right, a tiny mic icon for spoken ones and
  the time under the text.
- **Jarvis's replies**: cream cards on the left with today's small reactor as a 22 px avatar beside them.
- **Day dividers** ("Yesterday", "Today", then weekday or date) instead of a full timestamp on every bubble.
- **Button presses and actions** (a turn whose text is an action kind such as `media.control`, i.e. not words the
  owner said or typed) become one small centred line with an icon: "Played music · 14:53". The phone maps the
  common kinds to plain words; an unknown kind shows the action's title from the turn, never the raw kind.
- **Failed replies** (the turn's `status` is failed): a coral edge on the bubble's left and a **Try again** line that
  sends the same words again.
- **Composer** at the bottom of the chat: a sunken pill "Ask Jarvis…" and a round dark send key. Send turns into
  Stop while Jarvis is busy and the box is empty (today's rule, D185).
- Kept: pull down to reload, hold a bubble to copy, the "Latest" jump button, pictures in the chat.

### 4.6 PC

(mockup screen 3), cards in this order:
1. **Your PC** (raised card) containing a **sunken meter panel**: battery drawn as a battery cell with its fill and a
   charging bolt (no battery on the PC: the row is left out); then a 2 × 2 grid of meters: **CPU %**, **Memory %**,
   **Heat °C** (new, section 6) and **Tasks** ("none" or the count). Under the panel, **now playing** as a mini
   player: a dark art tile with a music icon, the title, the app, and three keys: previous, play/pause (dark),
   next. No music playing: the player row is left out.
2. **Your day**: one card with a **Today | Week** segmented switch. Today shows the three tiles (work, study, other)
   and the work-limit bar (as in D206's `TodayCard`); Week shows the 7-day column chart with the picked day's
   numbers under it (D206's `WeekCard`). This replaces the two separate cards of D206.
3. **Coding agents** card, unchanged in behaviour, only while an agent runs (today's `AgentsCard`, restyled).
4. **Screen and power**: a card with the **last screenshot** as a thumbnail (tap opens it full screen, as pictures
   open today) and a dark **New** key ("send me a screenshot"); when there is no screenshot yet, the card shows the
   New key alone. Under it three raised keys: **Lock**, **Sleep**, **No-lock** (No-lock with its on/off switch,
   D188). These three are the same actions the quick buttons send today; they stay available in the More keypad too.

### 4.7 Files

(mockup screen 4)
- Top row: a **segmented switch** (sunken track, raised thumb) with the PC's shared folders (Documents, Downloads,
  Pictures, Desktop: whatever `phone.file_folders` gives), and beside it a round dark **send-to-PC** key (it
  replaces the floating "Send to PC" button; same picking and upload).
- A **path bar**: back chevron, then the path as tappable parts ("Documents › Jarvis"); it replaces the duplicated
  "Documents" row. The phone's Back still goes up first.
- **Rows** in one card: a rounded tile tinted by kind with that kind's icon (folders amber, documents blue, code
  green, PDFs red, pictures violet, anything else neutral), the name, and on the right the date and, for files, the
  size. Dates read "Today", "Yesterday", then "27 Nov" (not "00:00").
- **Pictures** opens as a grid of thumbnails instead of a list, *if* the PC can send thumbnails cheaply; otherwise
  it stays a list with the picture icon (left to the builder to judge; no new PC thumbnail service just for this).
- Kept: tap a file to download and open or share it, hold a file to move it to the PC's Trash (asks first), the
  fingerprint for a yes from the phone.
- The mockup's hint line under the list ("Hold a file to…") is dropped: no filler hints.

### 4.8 Inbox (the bell)

(mockup screen 5), a sheet over the page:
1. Header: "Inbox" and how many are new.
2. **Waiting for you**: a question that is still open shows on top as the same approval slip as Home's, answerable
   there.
3. The rest **grouped by day** ("Today", "Yesterday", weekday, then date), each group in one card.
4. **Repeats fold together**: items of the same kind and title on the same day become one row with a count ("4×")
   and the time span ("13:00 – 17:45"); tapping the row opens it to show each item.
5. Each kind has a **tinted round icon**: a question amber, a coding agent cyan, a reminder orange, a finished task
   or backup green, a failure coral, anything else neutral.
6. **Questions show what was asked** (section 6): "Close 3 windows on workspace 2?" instead of only "Jarvis needs
   your yes". Reminders and messages stay titles only.

The mockup's "answered" under a folded question group needs the PC to know the outcome; show it only if the item
already carries it, otherwise leave it out (no new tracking for it).

## 5. Icons

One line-icon family for the whole app, 24-unit grid, about 1.75 stroke, rounded ends and joins, the look of the
mockup (it was drawn in the Lucide style). In Flutter: **use a maintained Lucide icon package** (for example
`lucide_icons_flutter`) so the app's icons match the mockup. If no Lucide package works with the app's Flutter and
Dart versions, use `phosphor_flutter` (regular weight) instead, all icons from it. Never mix with Material icons.

This is a new dependency. Write the reason in decisions.md (AGENTS.md §1: it saves drawing about 40 icons by hand)
and check the package builds for the release APK (arm64) without growing it noticeably (it is 37 MB today); tree-
shaken icon fonts are expected to add little.

## 6. What the PC must add (small)

| Addition | Where | Why |
|---|---|---|
| `heat` (CPU temperature, whole °C, `null` when there is no sensor) in `pc_status` | `hands/system.numbers()` already reads the sensors for `cpu_temperature()`; return the number too | the PC page's Heat meter |
| The question's words on inbox items of the "Jarvis needs your yes" kind | `ipc/phone_inbox.py` (today titles only, by design, D179) | the Inbox shows what was asked |
| A `modes` command: `{study_until, focus_until}` (epoch seconds, 0 = not running) | `ipc/commands.py`, allowed for phones in `ipc/phone.py` | Home's line under the greeting ("Study mode until 01:51"): nothing told the phone what is running (found while planning, 2026-11-30) |

The second one changes D179's "titles only" rule for one kind: the question text (e.g. "Close 3 windows on
workspace 2?") is kept in the inbox file on the PC and shown on the phone. **The owner chose this on 2026-11-30**
(section 10). Reminder words and message contents stay out, as today.

Everything else the screens need already comes from the PC: battery, charging, CPU, memory, tasks, what's playing
(`pc_status`); the day and the week (`day`); quick buttons and their states (`quick_state`); media control
(`media.control` with op previous / toggle / next); lock, sleep and No-lock (today's quick-button actions); file
lists with size and modified time; turns with `status` (`history`); screenshots arrive as pictures (D177).

## 7. Constraints (from AGENTS.md and earlier lessons)

- Dart files follow the same rules as Python: a docstring at the top of every file, every class and function
  commented, comments that say why, 150-400 lines aimed for, **never more than 600** (split by feature).
- Keep the existing widgets where they serve: `Surface` kinds (`widgets.dart`), `Look` tokens (`theme.dart`),
  `Orb` (`orb.dart`), `PressButton`, `SegmentedControl`/`Choice`. New pieces go in the file of the page that uses
  them, unless shared.
- Every look: test light and dark in all 8 characters. Colours only from `Look` tokens (no new hard-coded colours,
  except the kind tints of 4.7 / 4.8, which become tokens or one small table in one place).
- Accessibility kept: each button says its label once to TalkBack (screens_test "a button says its label once").
- The PC side: Python 3.13 and 3.14, `uv run pytest` and `uv run ruff check .` clean, tests with a temporary
  `JARVIS_HOME`.
- Checks: `flutter analyze` and `flutter test` (`python usertests/phone_app.py`); install with
  `python usertests/phone_app.py --install` (never `flutter drive` without `--no-uninstall`: it wipes the pairing).
- A decision (D207) in decisions.md, and the update log for the build step, in the same change as the code
  (AGENTS.md §7). The docs that describe the phone app (`docs/subsystems/companion.md` or wherever the phone app's
  screens are described, the USER-MANUAL's phone section, FEATURES.md) are updated in the same change.

## 8. Left to the builder

- Exact sizes, spacing, radii and shadow values (follow the mockup; tune on the phone).
- The order of the work and how to split it into steps, and which tests to rewrite or add (the existing widget
  tests for Home, Chat, the dock, the PC cards, Files and the Inbox will change).
- The wording of the action lines in Chat (4.5) for the common kinds.
- Whether Pictures can be a grid (4.7).
- Whether the "Listening for you" caption on Home earns its place (4.4).
- How to render screens for review before installing (the throwaway golden renders used on 2026-11-30 worked:
  Inter loaded with `FontLoader`, `matchesGoldenFile` with `--update-goldens`, the file deleted afterwards).

## 9. Calls made while writing this (the owner can overturn any)

Found by reading this document as its builder would; each is a guess a builder would otherwise have to make.

1. **Home's remote** (4.4): the five keys are **Play/pause, Mute, Mute mic** (today's D190 toggle tiles, lit when
   on), **the first quick button from `phone.quick_buttons`**, then **More**. Lock and No-lock leave Home's front row
   (they are on the PC page and in More). The mockup's fourth key showed Lock; this replaces it with the owner's own
   first button.
2. **The More keypad's groups** (4.4): each quick button is put under Media, PC or Ask by the words of its text and
   label, the same way `quickIcon()` picks an icon today: media words (play, pause, song, volume, music) → Media;
   PC words (lock, standby, sleep, screenshot, running, workspace) → PC; everything else → Ask.
3. **Screen and power keys** (4.6): Lock and Sleep send the same words the quick buttons send today ("lock the
   screen", "standby"); No-lock uses the existing No-lock toggle (`onNoLock`, D188).
4. **Your day** (4.6): opens on **Today**; remembers Today or Week while the app runs (not saved).
5. **Heat meter** (4.6): fill in the LED colour, coral above 85 °C, the same line the PC's heat warning uses.
6. **Inbox folding** (4.8): items fold by **kind and day** (questions differ in their words now); the folded row says
   "Jarvis needed your yes · 4×" with the time span; opening it lists each question's words.
7. **Action lines in Chat** (4.5): a turn whose text is an action kind (it matches `word.word`, e.g.
   `media.control`) is drawn as an action line, not as a message from the owner.

## 10. The owner's answers

1. **Inbox question text** (section 6): **yes** (2026-11-30, "Approve, show text"). "Needs your yes" items carry the
   question's words, stored on the PC with the inbox and shown on the phone. Reminders and messages stay titles only.
