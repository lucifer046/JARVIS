# Phone app redesign 2 — Implementation Plan (build step v1.38)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the phone app's frame and every page as in the approved v4 mockup: one dock (Dock A), the
light/dark switch, premium line icons, and reorganized Home, Chat, PC, Files and Inbox.

**Architecture:** The Flutter app in `mobile/` keeps its structure (one `HomeScreen` shell, a `PageView` of four
pages, `Surface`/`Look` for every surface and colour, `Orb` for the reactor). The shell's two bottom bars become one
`Dock`; typing moves into the Chat page; icons come from one Lucide family behind an `AppIcons` table. Three small
PC additions (heat, the inbox question's words, a `modes` command) feed the new screens.

**Tech Stack:** Flutter 3.50.1 / Dart ^3.14 (`material_ui`), new dependency `lucide_icons_flutter` 4.0.5 (resolves
cleanly, checked 2026-11-30 with `flutter pub add --dry-run`); Python 3.13/3.14 on the PC side.

**Spec:** [phone-app-redesign-2.md](phone-app-redesign-2.md) (approved 2026-11-30) and its mockup
[phone-app-redesign-2-mockup.html](phone-app-redesign-2-mockup.html). Read both before any task.

## Global Constraints

- Build the **v4** look (floating cards, amber/coral left edges, tinted kind tiles, cyan glow on the open tab, the
  greeting). Not v5.
- **The reactor is today's `Orb` (`orb.dart`) everywhere** (Home, top bar, Chat avatars). Never a new drawing.
- **No emojis. No Material `Icons.*` anywhere in `mobile/lib/`** after Task 2: every icon from `AppIcons`.
- No monospace text (`monoStyle` is no longer used by any page); numbers with tabular figures
  (`FontFeature.tabularFigures()`); sentence-case headings, never uppercase-spaced.
- No developer words on screen: no setting keys, no rule tiers ("FAST RULE"), no action kinds (`media.control`).
- Colours only from `Look` tokens, except the one kind-tint table in `icons.dart` (Task 2).
- Every look: all 8 characters × light and dark must render without missing colours or unreadable text.
- Every animation honours `MediaQuery.disableAnimationsOf(context)` (the existing `motion()` helper).
- Drawing cost: one shadow per surface (F152); keep `RepaintBoundary`/`TickerMode` per page (`_Shown`); never
  rebuild the screen while a page slides or the user types (F151/F152).
- AGENTS.md: every Dart and Python file starts with a docstring, every class/function commented, comments say
  why; **no file over 600 lines** (aim 150–400); phone holds no logic of its own.
- Checks per task: Flutter tasks `cd mobile && flutter analyze` (No issues found) and `flutter test` (all pass);
  PC tasks `uv run pytest` and `uv run ruff check .` clean. Flutter lives at `~/development/flutter/bin`.
- **No commits.** The owner commits (AGENTS.md §7b). Each task ends with its checks passing instead.
- Never run `flutter drive` without `--no-uninstall` (it wipes the phone's pairing). Install only with
  `python usertests/phone_app.py --install` (Task 10).

## Review Focus

1. **Long words**: a long question ("Close all 14 windows on workspace 2 except Chrome and the terminal?"), a long
   file name, a long track title, a long inbox question must wrap or ellipsize, never overflow. Tests in Tasks 6, 7,
   8, 9.
2. **Missing data**: no battery (desktop PC), `heat` null (no sensor), nothing playing, no screenshot yet, empty
   inbox, empty chat, no quick buttons configured: the part is left out cleanly, no "null", no empty box. Tests in
   Tasks 6, 7, 9.
3. **Offline** (PC unreachable): the top bar says off, the remote's keys and the composer are disabled, the knob is
   dim; nothing is queued. Tests in Tasks 4, 5, 6.
4. **Counts at the edges**: 50 inbox items, more than 9 unseen ("9+"), a week of zeros, 0 tasks shown as "none".
   Tests in Tasks 3, 7, 9.
5. **Narrow screen with large text** (360 px wide, `textScaler` 1.3): the dock's labels, the top bar, the meter
   panel and the Files switch don't overflow. Tests in Tasks 4, 7, 8.

---

### Task 1: PC side — heat, the question's words in the inbox, the `modes` command

**Files:**
- Modify: `jarvis/hands/system.py` (`numbers()`), `jarvis/ipc/phone_inbox.py` (`add`, `Alerts.watch`, module docstring),
  `jarvis/ipc/commands.py` (new `cmd_modes`), `jarvis/ipc/phone.py` (allowed commands set, line ~58)
- Modify: `docs/planning/phone-app-redesign-2.md` §6 (add the `modes` row: Home's "Study mode until 01:51" line
  needs it; nothing sent the phone what is running)
- Test: `tests/test_phone_part2.py`

**Interfaces:**
- Produces: `pc_status` gains `"heat": int | None` (whole °C). Inbox items gain `"detail": str` (only on kind
  `confirm`, the question's words; absent otherwise). New phone command `modes` → `{"study_until": int,
  "focus_until": int}` (epoch seconds, 0 when not running).

- [ ] **Step 1: Write the failing tests** in `tests/test_phone_part2.py`:
  - `test_pc_status_has_heat(sysfs)`: a fake hwmon sensor (name `k10temp`) reading 61400 millidegrees →
    `numbers()["heat"] == 61`; reading 61600 → `62` (`round(milli / 1000)`).
  - `test_pc_status_heat_is_none_without_a_sensor(sysfs)`: no hwmon → `numbers()["heat"] is None`.
  - `test_a_question_keeps_its_words_in_the_inbox(inbox)`: `add("confirm", "Jarvis needs your yes",
    detail="Close 3 windows on workspace 2?")` → item `["detail"] == "Close 3 windows on workspace 2?"`, and the
    file on disk has it.
  - `test_only_questions_carry_words(inbox)`: `add("timer", "Reminder")` → `"detail" not in item`.
  - `test_the_push_stays_title_only(inbox, monkeypatch)`: a `confirm` bus event with `question="Close 3 windows?"`
    → `notes.send_push` called with `"Jarvis needs your yes"` only (the question never reaches ntfy).
  - `test_modes_command(monkeypatch)`: study mode running until T and focus until U → `{"study_until": T,
    "focus_until": U}`; nothing running → both 0; `modes` is in the phone's allowed set.
- [ ] **Step 2:** `uv run pytest tests/test_phone_part2.py -q` → the new tests FAIL.
- [ ] **Step 3: Implement.** `numbers()` returns `"heat"`: reuse the sensor search `cpu_temperature()` already does
  (`CPU_SENSORS`), as an int, `None` when not found or unreadable (never raise). `add(kind, title, detail: str = "")`
  stores `detail` only when non-empty; `Alerts.watch` passes `event.get("question", "")` for `confirm` events only;
  `push()` unchanged (title only). Update the module docstring: titles only, **except** a question's own words on
  `confirm` items (D207, the owner 2026-11-30). `cmd_modes`: study end from `study_mode.load()` when
  `study_mode.active()`, focus end from `focus.until()` when `focus.active()`; docstring line for the command list.
- [ ] **Step 4:** `uv run pytest -q` and `uv run ruff check .` → all pass, clean.

### Task 2: One icon family (`AppIcons`) and the kind tints

**Files:**
- Modify: `mobile/pubspec.yaml` (add `lucide_icons_flutter: ^4.0.5`; the reason goes in Task 10's D207 entry)
- Create: `mobile/lib/icons.dart`
- Modify: every `mobile/lib/*.dart` that uses `Icons.` (swap to `AppIcons`)
- Test: create `mobile/test/icons_test.dart`

**Interfaces:**
- Produces: `class AppIcons` with `static const IconData` fields named by meaning, at least: `home, chat, pc, folder,
  mic, micOff, settings, bell, sun, moon, play, pause, playPause, back, next, volume, volumeDown, volumeOff, lock,
  unlock, sleep, more, send, stop, upload, download, share, trash, copy, left, right, screenshot, retry, bolt,
  question, agent, alarm, check, music, file, fileText, fileCode, image, calendar, cpu, x, plus, link, linkOff,
  phone, refresh` (add any other meaning an existing screen needs; one name per meaning).
- Produces: `enum FileKind { folder, document, code, pdf, picture, other }`,
  `FileKind fileKindOf(String name, {required bool folder})`, `IconData fileIcon(FileKind k)`,
  `Color fileTint(FileKind k, Look look)`, and for inbox items `Color kindTint(Map<String, dynamic> item, Look look)`
  and `IconData kindIcon(Map<String, dynamic> item)`. Tints: folder `look.amber`, document `look.blue`, code `look.green`,
  pdf `look.red`, picture `Color(0xFF7C5CD6)`, other `look.ink3`; inbox `confirm` → `look.amber`, a title containing
  "agent" → `look.reactor`, `timer` → `look.led`, `task` "Task finished" → `look.green`, "Task failed" → `look.coral`,
  anything else → `look.ink3`. Tiles draw the tint at 16 % alpha behind the icon in the full tint.

- [ ] **Step 1: Write the failing test** `icons_test.dart`:
  - `test('no Material icons are left in lib/')`: read every `lib/*.dart` with `dart:io`; none contains `Icons.`
    except `icons.dart` may not either (`expect(offenders, isEmpty)`).
  - `test('kind tints')`: `kindTint({'kind':'confirm','title':'Jarvis needs your yes'}, look) == look.amber`;
    `{'kind':'task','title':'Task failed'}` → `look.coral`; `{'kind':'task','title':'Task finished'}` →
    `look.green`; `{'kind':'nudge_phone','title':'A coding agent needs you'}` → `look.reactor`;
    `{'kind':'timer','title':'Reminder'}` → `look.led`; `{'kind':'x','title':'y'}` → `look.ink3`.
  - `test('file kinds')`: `fileKindOf('report.PDF', folder: false) == FileKind.pdf`; `'main.py'` → code;
    `'README.md'` → document; `'a.png'` → picture; `'notes'` with `folder: true` → folder; `'x.bin'` → other.
- [ ] **Step 2:** `flutter test test/icons_test.dart` → FAIL.
- [ ] **Step 3:** `flutter pub add lucide_icons_flutter`; write `icons.dart` (each `AppIcons` field = the Lucide icon
  that matches the mockup's drawing; `FileKind fileKindOf(String name, {required bool folder})` by extension:
  pdf → pdf; png jpg jpeg gif webp heic svg → picture; py dart js ts sh json yaml html css c cpp rs go java kt →
  code; md txt doc docx odt rtf → document); replace every `Icons.` in `lib/` with the matching `AppIcons` field.
- [ ] **Step 4:** `flutter analyze` (No issues found) and `flutter test` → all pass (existing tests that find
  widgets `byIcon(Icons.x)` switch to `byIcon(AppIcons.y)`).

### Task 3: The top bar and the light/dark switch

**Files:**
- Modify: `mobile/lib/theme.dart` (`LookChoice`), `mobile/lib/frame.dart` (`TopBar`)
- Test: `mobile/test/screens_test.dart`

**Interfaces:**
- Consumes: `AppIcons.sun`, `AppIcons.moon`, `AppIcons.settings`, `AppIcons.bell` (Task 2).
- Produces: `LookChoice.flip(bool nowDark)` (pin → `'light'` if `nowDark` else `'dark'`, saved);
  `LookChoice.followPhone()` (pin → `'system'`, saved).
  `TopBar({required String state, required bool waiting, int unseen = 0, required VoidCallback onBell,
  VoidCallback? onSettings, required bool dark, required VoidCallback onTheme, required VoidCallback onThemeHold})`
  — the `via` parameter and the "Wi-Fi/Tailscale" text are removed; a small green status light (a `Led` or a 6 px
  dot) after the state word; knobs in the order theme · settings · bell.

- [ ] **Step 1: Write the failing tests** (screens_test):
  - `'the theme switch shows a moon in light and a sun in dark, tap flips, hold follows the phone'`: pump `TopBar`
    with `dark: false` → `find.byIcon(AppIcons.moon)` found; tap it → `onTheme` called; long-press → `onThemeHold`
    called. With `dark: true` → `byIcon(AppIcons.sun)`.
  - `'LookChoice.flip and followPhone'`: `LookChoice()..flip(false)` → `pin == 'dark'`; `flip(true)` → `'light'`;
    `followPhone()` → `'system'`.
  - `'the top bar says no connection words'`: `find.text('Tailscale')` and `find.text('Wi-Fi')` find nothing.
  - `'the bell shows 9+ above nine'` (Review Focus 4): `unseen: 12` → `find.text('9+')`.
- [ ] **Step 2:** `flutter test test/screens_test.dart` → the new tests FAIL.
- [ ] **Step 3:** implement; the theme knob's TalkBack label: "Switch to dark" / "Switch to light", and on hold
  "Follow the phone's look" (a note bubble says "Following the phone's look").
- [ ] **Step 4:** `flutter analyze`, `flutter test` → pass.

### Task 4: Dock A, the shell, and where replies play

**Files:**
- Modify: `mobile/lib/frame.dart` (replace `Dock`, keep `_TalkControl`), `mobile/lib/home.dart` (wiring; delete
  `_TabsArea`), `mobile/lib/settings_pages.dart` (`PhoneSection`), `mobile/lib/settings.dart` (pass-through)
- Test: `mobile/test/screens_test.dart`

**Interfaces:**
- Consumes: `TopBar` (Task 3), `AppIcons.home/chat/pc/folder/mic` (Task 2).
- Produces: `Dock({required ValueListenable<String> page, required ValueListenable<double> position,
  required void Function(String) onGo, required ValueListenable<String> status, required bool online,
  required ValueListenable<bool> talking, required ValueListenable<double> micLevel, required VoidCallback onTalkDown,
  required VoidCallback onTalkUp})`: Home · Chat · knob · PC · Files; the open tab's icon in `look.reactor` with a
  soft glow and a short glowing line under it; the marker follows `position` during a swipe. The knob: today's
  `_TalkControl` raised over the bar's middle with a dark collar and a thin reactor-coloured ring.
- Produces: `PhoneSection({PcLink? link, Future<void> Function()? onForget, ValueListenable<String>? sayOn,
  void Function(String)? onSayOn})` with a "Where replies play" `ChoiceRow` (This phone / PC / Both → `phone` /
  `pc` / `both`); `SettingsPage(…, sayOn:, onSayOn:)` passes them through.
- Produces (for Task 5): `home.dart` keeps `_text`, `_textFocus`, `_send`, `_stop` and hands them to `ChatPage`.
  `bool focusComposer(String open, String tapped)` (top level in `home.dart`) → true only when both are `'chat'`;
  `_go` calls `_textFocus.requestFocus()` when it is true. F220 (a call holds the mic) now does `_go('chat')`, then
  focuses the box.

- [ ] **Step 1: Write the failing tests** (replace `'one dock on every tab…'`):
  - `'one dock: four tabs around the talk knob'`: pump `Dock` → texts `Home, Chat, PC, Files`; `byType(TextField)`
    finds **nothing**; tapping `PC` calls `onGo('pc')`; `bySemanticsLabel('Hold to talk')` press → `onTalkDown`.
  - `'tapping Chat while on Chat opens the keyboard'`: `focusComposer('chat', 'chat')` is true;
    `focusComposer('home', 'chat')` and `focusComposer('chat', 'pc')` are false.
  - `'offline: the knob is dim and does nothing'` (Review Focus 3): `online: false` → press knob → `onTalkDown`
    not called.
  - `'the dock fits 360 px at text scale 1.3'` (Review Focus 5): `MediaQuery(textScaler: TextScaler.linear(1.3),
    size: Size(360, 780))` → `tester.takeException()` is null.
  - `'Settings, This phone: where replies play'`: pump `PhoneSection(sayOn: ValueNotifier('phone'), onSayOn: …)`,
    tap `PC` → `onSayOn('pc')`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement; delete the old dock's say-on knob, the ask pill and `_TabsArea`; keep the page swipe
  and Back behaviour (`PopScope`) unchanged.
- [ ] **Step 4:** `flutter analyze`, `flutter test` → pass.

### Task 5: Chat (new file `chat.dart`)

**Files:**
- Create: `mobile/lib/chat.dart` (move `ChatPage`, `_ChatPageState`, `_Bubble` out of `pages.dart`)
- Modify: `mobile/lib/pages.dart` (remove them), `mobile/lib/home.dart` (new `ChatPage` arguments)
- Test: create `mobile/test/chat_test.dart` (move the Chat test from screens_test)

**Interfaces:**
- Consumes: `_text`, `_textFocus`, `_send`, `_stop` from Task 4; `Orb`; `AppIcons.mic/send/stop/retry/play`.
- Produces: `ChatPage({required JarvisState jarvis, required Future<void> Function() onReload,
  required TextEditingController text, required FocusNode focus, required ValueListenable<String> status,
  required bool online, required ValueListenable<bool> talking, required VoidCallback onSend,
  required VoidCallback onStop, required Future<void> Function(String words) onRetry})`.
- Produces: `String chatDay(DateTime day, DateTime now)` → "Today", "Yesterday", the weekday name within the last
  6 days ("Friday"), else "27 Nov" (with the year when not this year: "27 Nov 2025").
- Produces: `String? actionLine(Map<String, dynamic> turn)` → plain words when the turn's `text` matches
  `^[a-z_]+\.[a-z_]+$` (an action, not your words), else null. Words for the common kinds: `media.control` →
  "Played music"/"Paused music"/"Skipped" by its `op` when known, else "Music control"; `volume.mute` → "Sound
  muted"; `mic.mute` → "Mic muted"; `session.lock` → "Locked the PC"; `session.no_lock` → "No-lock"; anything else →
  the turn's `title` if present, else "Done". Never the raw kind.

- [ ] **Step 1: Write the failing tests** (`chat_test.dart`):
  - `chatDay`: same day → "Today"; one day back → "Yesterday"; four days back (a Friday) → "Friday"; 20 days back →
    "10 Nov"; last year → "10 Nov 2025".
  - `actionLine({'text': 'media.control'})` → `'Music control'`; `({'text': 'open whatsapp'})` → null;
    `({'text': 'files.trash', 'title': 'Moved to Trash'})` → `'Moved to Trash'`.
  - `'Chat: your words on dark bubbles, an action as one line, a failed reply offers Try again'`: turns
    `[{'text':'open whatsapp','reply':'Opened WhatsApp.','kind':'voice','at':T},
      {'text':'media.control','reply':'Playing.','kind':'text','at':T+60},
      {'text':'what time','reply':"Sorry, I didn't catch that.",'status':'failed','at':T+120}]` →
    `find.text('open whatsapp')` found, `find.text('media.control')` **not** found, `find.text('Music control')`
    found (inside one line with its time), `find.text('Try again')` found; tapping it → `onRetry('what time')`.
  - `'a divider per day, not a time on every bubble'`: turns on two days → `find.text('Yesterday')` and
    `find.text('Today')` each found once.
  - `'the composer: Send, or Stop while Jarvis is busy and the box is empty'`: status `speaking`, empty text →
    `byIcon(AppIcons.stop)`; type "hi" → `byIcon(AppIcons.send)`; tap → `onSend`.
  - `'offline: the composer is disabled'` (Review Focus 3): `online: false` → `TextField.enabled == false`.
  - `'an empty chat says so plainly'` (Review Focus 2): no turns → one short line, no error.
  - Keep: pull down reloads, hold a bubble copies, pictures show, the "Latest" button.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement; Jarvis's avatar is `Orb(state: 'idle', size: 22)` inside `TickerMode(enabled: false)`
  (still, so twenty avatars cost nothing); your bubbles use the dark key surface in light looks and the strong
  colour in dark looks (spec §4.1).
- [ ] **Step 4:** `flutter analyze`, `flutter test` → pass; `pages.dart` and `chat.dart` each under 600 lines.

### Task 6: Home — greeting, reactor, approval slip, last turn, the remote

**Files:**
- Modify: `mobile/lib/pages.dart` (`HomePage`, `_Heading`, `_LastTurn`; `QuestionCard` → `ApprovalSlip`),
  `mobile/lib/home_cards.dart` (`QuickButtons` → `Remote` + the keypad sheet)
- Test: `mobile/test/screens_test.dart`, `mobile/test/home_cards_test.dart`

**Interfaces:**
- Consumes: the `modes` command (Task 1) via `link.post('modes')`; `AppIcons` (Task 2).
- Produces: `ApprovalSlip(Question q, {required Future<void> Function(Question, bool) onAnswer})` (used by Home and
  the Inbox, Task 9): warm card, amber left edge, `AppIcons.question` + "Jarvis needs your yes", the question bold
  (wraps), No (light key) and Yes (dark key; strong colour in dark looks).
- Produces: `Remote({required List<Map<String,dynamic>> buttons, required Future<void> Function(String) onAsk,
  required Future<dynamic> Function() fetchState, required void Function(String kind, Map<String,dynamic> args)
  onDo, required bool online})`: five round keys with labels — Play/pause, Mute, Mute mic (lit when on, D190), the
  first of `buttons`, More. More opens the keypad sheet.
- Produces: `String keypadGroup(Map<String, dynamic> button)` → `'Media'` when its text+label has play, pause, song,
  next, volume, music, mute; `'PC'` for lock, standby, sleep, screenshot, running, workspace, shut, restart;
  else `'Ask'`.
- Produces: `String runningLine(Map modes, DateTime now)` → "Study mode until 01:51" when `study_until` is in the
  future, else "Focus until 16:45" for focus, else "".

- [ ] **Step 1: Write the failing tests**:
  - `'Home: greeting, the date in words, what is running'`: `runningLine({'study_until': T}, now)` →
    `'Study mode until 01:51'`; Home shows `Good morning, Alex` and `Monday 30 November`; no `find.text('MON 30
    NOV')`.
  - `'the last turn has no labels from the inside'`: `find.text('JARVIS · FAST RULE')`, `find.text('YOU ·
    SPOKEN')` find nothing; `find.textContaining('You · ')` found.
  - `'the approval slip answers No and Yes'` (rewrite of `'a question card answers No and Yes'`).
  - `'a long question wraps'` (Review Focus 1): a 120-letter question → no exception at 360 px.
  - `'the remote: play, mute, mic, the first button, More'`: buttons `[Lock the PC, What's due, Volume up]` →
    labels in order `Play, Mute, Mute mic, Lock the PC, More`.
  - `keypadGroup`: `{'label':'Volume up','text':'volume up'}` → Media; `{'label':'Lock the PC','text':'lock the
    screen'}` → PC; `{'label':"What's due",'text':"what's due"}` → Ask.
  - `'the keypad sheet has no developer words'`: open More → `find.textContaining('phone.quick_buttons')` nothing;
    headings `Media`, `PC`, `Ask` found.
  - `'no quick buttons from the PC: the remote shows its own three and nothing else'` (Review Focus 2).
  - `'offline: the remote is disabled'` (Review Focus 3).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement; Home polls `modes` with the existing `Polling` mixin every 60 s, only while the page is
  shown (as the PC cards do); the reactor block and its shrink-for-a-question behaviour stay as today (F153).
- [ ] **Step 4:** `flutter analyze`, `flutter test` → pass.

### Task 7: PC — meter panel, mini player, your day, screen and power

**Files:**
- Create: `mobile/lib/pc_cards.dart` (`MeterPanel`, `MiniPlayer`, `ScreenPowerCard`)
- Modify: `mobile/lib/pc_page.dart` (`StatusCard` uses them; remove `_Gauge`, `_RingPainter`; `AgentsCard` restyle),
  `mobile/lib/day_cards.dart` (`DayCard` with the Today | Week switch wrapping `TodayCard`/`WeekCard`)
- Test: `mobile/test/home_cards_test.dart`

**Interfaces:**
- Consumes: `pc_status` with `heat` (Task 1); `jarvis.pictures` (the last screenshot); `media.control` ops
  `previous`, `toggle`, `next`; Lock = ask "lock the screen", Sleep = ask "standby", No-lock = `session.no_lock`.
- Produces: `MeterPanel(Map<String, dynamic> pc)`: battery cell row (left out when `battery` is null), meters CPU %,
  Memory %, Heat °C (left out when `heat` is null; fill `look.led`, `look.coral` above 85), Tasks ("none" for 0).
  `MiniPlayer({required String playing, required void Function(String op) onMedia})` (nothing when `playing` is
  empty). `DayCard(Map<String, dynamic> day)` (opens on Today, keeps the pick while the app runs).
  `ScreenPowerCard({Picture? last, required VoidCallback onNew, required VoidCallback onLock,
  required VoidCallback onSleep, required double noLockUntil, required void Function(bool) onNoLock})`.

- [ ] **Step 1: Write the failing tests**:
  - `'the meter panel: battery cell, CPU, memory, heat, tasks'`: `{'battery':80,'charging':true,'cpu':6,
    'memory':64,'heat':61,'tasks':0}` → texts `80%`, `6%`, `64%`, `61°`, `none`; `byIcon(AppIcons.bolt)` found.
  - `'no battery, no heat sensor, nothing playing: those rows are left out'` (Review Focus 2).
  - `'heat above 85 is coral'`: the heat meter's fill colour == `look.coral` for 90.
  - `'the mini player sends previous, toggle, next'`.
  - `'your day: Today and Week in one card'`: Today shows the tiles; tap Week → `find.text('7 days: …')`; a week of
    zeros draws stubs without an exception (Review Focus 4).
  - `'screen and power: the last screenshot, New, Lock, Sleep, No-lock'`; with no screenshot only New shows.
  - `'a long track title ellipsizes'` (Review Focus 1); `'the PC page fits 360 px at text scale 1.3'` (Review
    Focus 5).
  - Update the D206 tests that expected two separate cards (`LAST 7 DAYS` heading).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement (order: Your PC card, Your day, Coding agents when running, Screen and power).
- [ ] **Step 4:** `flutter analyze`, `flutter test` → pass; `pc_page.dart`, `pc_cards.dart`, `day_cards.dart` each
  under 600 lines.

### Task 8: Files — folder switch, send key, path bar, kind tiles, plain dates

**Files:**
- Modify: `mobile/lib/files.dart`
- Test: `mobile/test/files_test.dart`

**Interfaces:**
- Consumes: `fileKindOf`, `fileIcon`, `fileTint` (Task 2).
- Produces: `String friendlyDate(num seconds, DateTime now)` replaces `fileDate`: "Today", "Yesterday", "27 Nov",
  other year "27 Nov 2025" (no clock times in the list).

- [ ] **Step 1: Write the failing tests**:
  - `friendlyDate`: today → "Today"; yesterday → "Yesterday"; 27 Nov this year → "27 Nov"; last year → "27 Nov
    2025".
  - `'the folders are one switch, and send-to-PC sits beside it'`: one segmented control with the PC's folders;
    no floating "Send to PC" button; `byIcon(AppIcons.upload)` tap → the picker path (as today's test).
  - `'the path bar replaces the duplicated folder row'`: inside `Documents/Jarvis` → `find.text('Jarvis')` in the
    path bar, `byIcon(AppIcons.left)` goes up.
  - `'each row: a tinted kind tile, the name, date and size'`: `report.pdf` row shows `byIcon(fileIcon(FileKind.pdf))`
    and `1.2 MB`.
  - `'a long file name ellipsizes'` (Review Focus 1); `'the switch fits 360 px at text scale 1.3'` (Review Focus 5).
  - Keep: tap downloads, hold → trash asks first.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement. Pictures as a grid only if the PC already sends thumbnails (it does not today):
  stay a list with the picture icon; note it under "Known issues" in Task 10's update log.
- [ ] **Step 4:** `flutter analyze`, `flutter test` → pass.

### Task 9: Inbox — waiting slip, days, folded repeats, tints, the question's words

**Files:**
- Modify: `mobile/lib/inbox.dart`
- Test: `mobile/test/inbox_test.dart`

**Interfaces:**
- Consumes: `ApprovalSlip` (Task 6), `kindTint` (Task 2), inbox items with `detail` (Task 1).
- Produces: `class InboxRow { String kind; String title; List<Map<String,dynamic>> items; }` (count =
  `items.length`, first/last times from them) and `List<(String day, List<InboxRow> rows)> inboxDays(List<Map<String,
  dynamic>> items, DateTime now)`: grouped by day label (`chatDay` from Task 5), newest day first; inside a day,
  items of the same `kind` fold into one row.

- [ ] **Step 1: Write the failing tests**:
  - `inboxDays`: four `confirm` items yesterday and two `timer` items today → `[('Today', [timer×2]),
    ('Yesterday', [confirm×4])]`.
  - `'a folded row shows the count and the time span, and opens to each question'`: `find.text('4×')`,
    `find.text('13:00 – 17:45')`; tap → each item's `detail` text visible.
  - `'a question shows what was asked'`: an item `{'kind':'confirm','title':'Jarvis needs your yes',
    'detail':'Close 3 windows on workspace 2?'}` → the detail text is shown.
  - `'the header says how many are new'`: 3 unseen → `find.text('3 new')`; none unseen → no count text.
  - `'a waiting question sits on top as a slip'`: `jarvis.questions` non-empty → `ApprovalSlip` above the first
    day heading.
  - `'50 items render; the empty inbox says so plainly'` (Review Focus 4, 2); `'a long question wraps'` (Review
    Focus 1).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement; each row's icon in a round tile tinted by `kindTint`; no monospace times.
- [ ] **Step 4:** `flutter analyze`, `flutter test` → pass.

### Task 10: The look check in every character, install, and the paperwork

**Files:**
- Modify: `docs/overview/decisions.md` (D207), `docs/overview/BUILD-ORDER.md` (v1.38), `updates/v1/v1.38.md`
  (from `updates/TEMPLATE.md`), `updates/v1/README.md` (status row), `updates/v1/v1.33.md` and `v1.35.md` ("Later
  fixes" pointers: D168's look and D206's cards changed), `docs/USER-MANUAL.md` (the phone app's section),
  `docs/FEATURES.md`, `docs/subsystems/companion.md` (or wherever the phone screens are described: grep "PC tab"),
  `docs/planning/phone-app-redesign-2.md` (status: built)
- Test: a throwaway render test (deleted after use)

- [ ] **Step 1: Render every page in 8 characters × light and dark** with a throwaway
  `mobile/test/zz_render_test.dart` (Inter loaded with `FontLoader` from `fonts/`, `matchesGoldenFile` with
  `--update-goldens`, PNGs moved to the scratchpad); look at each: no unreadable text (dark text on dark), no
  missing colour, no overflow. Fix what is wrong in the task's file it belongs to. Delete the test and PNGs.
- [ ] **Step 2:** `cd mobile && flutter analyze && flutter test`; `uv run pytest -q`; `uv run ruff check .` → all
  pass; no file in `mobile/lib/` over 600 lines (`wc -l mobile/lib/*.dart`).
- [ ] **Step 3:** `python usertests/phone_app.py --install` → PASS, "Success"; restart Jarvis
  (`python run.py restart`) so the PC additions are live.
- [ ] **Step 4: Paperwork.** D207 (one dock, the theme switch, the icon family and why the dependency saves ~40
  hand-drawn icons, the inbox question words exception to D179, `modes`, phone no longer copies the web's look);
  the update log v1.38 with what was built, files, decisions, test counts, timings (frame time on the phone if
  measured), fixes, known issues (Pictures grid not built; the web UI still the old look); the docs listed above.
- [ ] **Step 5:** tell the owner it is installed and what to try: the dock, the theme switch, Chat's composer, the
  remote, the PC page, Files, the bell.
