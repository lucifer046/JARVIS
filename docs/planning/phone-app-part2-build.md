# Phone app part 2, the rest of v1.32 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish v1.32 on the phone: offline banner, PC status card, quick buttons, Files, clipboard both ways,
Share to Jarvis, widget and tile, and an inbox under the bell.

**Architecture:** The PC side gets three small additions (a `pc_status` command, a `clipboard.to_phone` action sent on
the phone's own link, and an inbox kept in `~/.jarvis/data`); everything else is the Flutter app plus the app's own
Kotlin (one new method channel, two small Android classes). No new library on either side.

**Tech Stack:** Python 3.13/3.14 (aiohttp daemon, pytest, ruff); Flutter/Dart (`flutter test`, `flutter analyze`);
Kotlin in `mobile/android/` (MediaStore, `ACTION_OPEN_DOCUMENT`, `ACTION_SEND`, AppWidgetProvider, TileService).

**Spec:** [phone-app-part2.md](phone-app-part2.md) (approved 2026-11-25). Background: [phone-control.md](phone-control.md).

## Global Constraints
- AGENTS.md applies in full: plain code; every file and function has a docstring; comments say why; files 150–400
  lines, **never over 600** (`jarvis/ipc/phone.py` is 507 and `jarvis/services/conversation.py` 598: add nothing to
  conversation.py; new PC code goes in new files); a usertest per feature; Python 3.13 and 3.14.
- **No new dependency** (spec §4, approach A). Android pieces are the app's own Kotlin.
- **No commits.** The owner commits only when asked (AGENTS §7b). Each task ends with its checks, not a commit.
- Every change on the PC goes through the gate (`Gate.submit`); the phone talks only through `jarvis/ipc/phone.py`'s
  API (AGENTS §3). The app holds no logic of its own.
- Never in a log, an inbox title or an alert: file names, clipboard text, message text (spec §2 anti-goals).
- App look: only `theme.dart` tokens and `widgets.dart` surfaces; one shadow per surface; no rounded clip at rest
  (F152); every animation uses `motion(context, …)` (reduced motion); notes use `showBubble` (F172).
- Values from the spec: status refresh **30 s, only while Home is shown**; inbox keeps **50** items in
  `~/.jarvis/data/phone-inbox.json`; clipboard limit **100 000 characters**; downloads to the phone's
  **`Download/Jarvis/`**; uploads to **`~/Downloads/From phone/`** (exists); the widget is **2×1**.
- Checks after every task: `uv run pytest` and `uv run ruff check .` (PC tasks);
  `python usertests/phone_app.py` (analyze + test + build; app tasks). At the end of each part:
  `python usertests/phone_app.py --install` and the owner's look on the phone.
- Bugs first (AGENTS §0): before each part, fix anything `open` in `docs/fixes/BUGS.md`.

## Review Focus
1. **File and folder names with spaces, `#`, `?`, `%` or non-Latin letters** must browse, download and upload
   correctly (URL-encoded on the phone, decoded on the PC). Test in Task 5.
2. **A download cut off midway** (Wi-Fi to mobile data, the PC restarting) must continue from where it stopped
   with an HTTP range and end byte-identical, never restart silently or keep a broken file in Downloads. Test in Task 4.
3. **The PC's clipboard empty, holding only an image, or over 100 000 characters**: a plain answer ("Your PC's
   clipboard is empty."), never an empty paste on the phone. Test in Task 6.
4. **The app opened by a share or the widget while not paired, offline, or still connecting**: the sheet or the
   banner says so; the shared item is not kept or sent later. Test in Tasks 8 and 9.
5. **Inbox ids after a PC restart** must keep growing (taken from the file), or the phone's "last seen" hides new
   items. Test in Task 10.

---

## Part A — Home: offline banner, status card, quick buttons

### Task 1: `pc_status` on the PC

**Files:**
- Modify: `jarvis/hands/system.py` (numeric readers), `jarvis/ipc/commands.py` (`cmd_pc_status`),
  `jarvis/ipc/phone.py` (`PHONE_OK` += `"pc_status"`)
- Test: `tests/test_phone_part2.py` (new)

**Interfaces:**
- Produces: `system.numbers() -> dict` = `{"battery": int|None, "charging": bool|None, "cpu": int, "memory": int}`
  (percent, rounded); `Commands.cmd_pc_status(args, origin) -> dict` = `numbers()` plus
  `{"playing": str, "tasks": int, "level": str}` (`playing` "" when nothing plays; `tasks` = running ones).

- [ ] **Step 1: Write the failing tests** `test_pc_status_numbers`, `test_pc_status_without_a_battery`,
  `test_pc_status_is_allowed_from_a_phone`:
  ```python
  monkeypatch.setattr(system, "_read", fake_sysfs({"capacity": "80", "status": "Charging"}))
  assert system.numbers()["battery"] == 80 and system.numbers()["charging"] is True
  # no /sys/class/power_supply/BAT*: battery and charging are None, cpu and memory still numbers
  assert "pc_status" in phone.PHONE_OK
  status = asyncio.run(commands.cmd_pc_status({}, "remote:abc"))
  assert set(status) == {"battery", "charging", "cpu", "memory", "playing", "tasks", "level"}
  ```
- [ ] **Step 2:** `uv run pytest tests/test_phone_part2.py -q` → FAIL (`numbers` not defined).
- [ ] **Step 3:** Implement `numbers()` in `hands/system.py` from the same sources `battery()`, `memory()` and
  `cpu_load()` read (no new subprocess); `cmd_pc_status` in `commands.py` adds `media.now_playing()` (""
  for "Nothing is playing."), the count of running `tasks.listing()` rows, and `config.get("safety.level")`. Run the
  readers in an executor (they read /proc).
- [ ] **Step 4:** the tests pass; `uv run ruff check .` clean.

### Task 2: Offline banner on every page

**Files:**
- Modify: `mobile/lib/frame.dart` (new `OfflineBanner`), `mobile/lib/home.dart` (place it under `TopBar`),
  `mobile/lib/pages.dart` (remove `_OfflineNote` and its use; keep `Note` for pairing)
- Modify: `mobile/lib/settings.dart` (`SettingsScreen` shows the banner too), the Files screen later reuses it
- Test: `mobile/test/screens_test.dart`

**Interfaces:**
- Produces: `class OfflineBanner extends StatelessWidget { OfflineBanner({required PcLink link}) }`: listens to
  `link` itself; zero height when online.

- [ ] **Step 1: Write the failing tests** `the offline banner shows on Home and Chat with the last-seen time`,
  `Try again reconnects`, `the banner is gone when online`: pump `OfflineBanner(link: fakeLink())` with the link
  offline and `lastSeen` 17:45 → `find.textContaining('PC unreachable')`, `find.textContaining('17:45')`,
  `find.text('Try again')`; tap → the fake link's `connect` was called; online → `findsNothing`.
- [ ] **Step 2:** `python usertests/phone_app.py` → the new tests fail.
- [ ] **Step 3:** Build `OfflineBanner` from `_OfflineNote`'s words (connecting / removed / offline + Tailscale hint)
  on an amber `Surface`, sliding with `AnimatedSize` + `motion(context, mid)`. The talk bar and the ask pill already
  refuse while offline; check their text says "PC unreachable".
- [ ] **Step 4:** checks pass.

### Task 3: Status card and quick buttons on Home

**Files:**
- Create: `mobile/lib/home_cards.dart` (`StatusCard`, `QuickButtons`)
- Modify: `mobile/lib/pages.dart` (`HomePage` shows `QuickButtons` under the chips, `StatusCard` under Last turn)
- Test: `mobile/test/home_cards_test.dart` (new)

**Interfaces:**
- Consumes: `pc_status` (Task 1) through `PcLink.post('pc_status')`; `PcLink.quickButtons` (exists).
- Produces: `QuickButtons({required List<Map<String,dynamic>> buttons, required Future<void> Function(String text) onAsk,
  List<QuickExtra> extras = const []})` with `class QuickExtra { QuickExtra(this.label, this.icon, this.onTap); }`
  (Task 7 adds the two clipboard extras); `StatusCard({required PcLink link, required ValueListenable<String> page})`.

- [ ] **Step 1: Write the failing tests:**
  `quick buttons send their words`: tap "Volume up" → `onAsk('volume up')`;
  `the status card shows numbers and hides what the PC lacks`: fake post returns
  `{'battery': null, 'charging': null, 'cpu': 23, 'memory': 61, 'playing': '', 'tasks': 0, 'level': 'task'}` →
  `find.text('23%')`, no battery gauge, no "playing" line;
  `the status card refreshes every 30 s only while Home is shown`: 2 calls after 31 s on Home; none more after
  `page.value = 'chat'` and 61 s.
- [ ] **Step 2:** checks → FAIL.
- [ ] **Step 3:** `QuickButtons`: two rows, scrolling sideways, small `Kind.btn` surfaces with an icon picked from
  the words (volume/mute/play/pause/next/lock/screenshot, else a dot) and the label; tap = light haptic + `onAsk`
  (the result comes back in the note bubble). `StatusCard`: four small gauges (battery, CPU, memory, tasks) in the
  instrument look of `orb.dart`/`widgets.dart`, one line for `playing`; a `Timer.periodic(30 s)` started when `page`
  is `home`, cancelled otherwise and on dispose; shows nothing until the first answer.
- [ ] **Step 4:** checks pass. **End of part A:** `--install`, the owner looks at Home (light and dark), BUGS/log.

---

## Part B — Files

### Task 4: Downloads and uploads (Dart + Kotlin)

**Files:**
- Modify: `mobile/lib/pc.dart` (`download`, `upload`)
- Modify: `mobile/android/app/src/main/kotlin/local/jarvis/jarvis_phone/MainActivity.kt` (channel `jarvis/android`)
- Create: `mobile/lib/android.dart` (the Dart side of `jarvis/android`, replaceable in tests like `picture.dart`'s hooks)
- Test: `mobile/test/files_test.dart` (new; a local `HttpServer` as in `test/app_test.dart`)

**Interfaces:**
- Produces:
  - `PcLink.download(String folder, String path, File target, {void Function(int got, int total)? onProgress}) -> Future<void>`:
    GET `/files/{folder}/download?path=`; if `target` exists, sends `Range: bytes=<length>-` and appends.
  - `PcLink.upload(File file, String name, {void Function(int sent, int total)? onProgress}) -> Future<String>`
    (POST `/files/upload` multipart `file`; returns the PC's message).
  - `android.dart`: `Future<String> saveToDownloads(String path, String name, String mime)` (returns a content
    URI), `Future<void> openFile(String uri, String mime)`, `Future<PickedFile?> pickFile()` with
    `class PickedFile { String path, name; int size; }` (Kotlin copies the picked document into the app's cache).
  - Kotlin: `jarvis/android` methods `saveToDownloads {path, name, mime}` (MediaStore.Downloads,
    `RELATIVE_PATH = "Download/Jarvis"`, `IS_PENDING` until copied), `openFile {uri, mime}` (ACTION_VIEW, grant read),
    `pickFile` (ACTION_OPEN_DOCUMENT via `registerForActivityResult`).

- [ ] **Step 1: Write the failing tests** `a download writes the file with progress`,
  `a cut-off download resumes with a range and ends identical` (the server closes after half the bytes the first
  time, then must see `Range: bytes=<half>-`; the final file equals the source), `an upload sends multipart with progress`.
- [ ] **Step 2:** checks → FAIL.
- [ ] **Step 3:** Implement in `pc.dart` with the existing `HttpClient` and `info.token`; downloads go to the app's
  temp folder first (`Directory.systemTemp`), and only a complete file is handed to `saveToDownloads`. Kotlin as
  above; nothing written to shared storage until the copy is complete.
- [ ] **Step 4:** checks pass (Kotlin is checked by the build and by Task 5's live step).

### Task 5: The Files screen

**Files:**
- Create: `mobile/lib/files.dart` (`FilesScreen`)
- Modify: `mobile/lib/frame.dart` (`showMenuSheet`: "Files" entry), `mobile/lib/home.dart` (open it)
- Test: `mobile/test/files_test.dart`

**Interfaces:**
- Consumes: Task 4; `GET /files`, `GET /files/{folder}?path=` (exist, `jarvis/ipc/phone_files.py`); trash through
  `PcLink.post('do', {'kind': 'files.trash', 'args': {'path': <absolute PC path from the row>}})` (the gate asks:
  `FILES_ALWAYS_ASK`). Check what path form `files.trash` expects and what the listing row gives; if the row has no
  absolute path, add `"path"` to `phone_files.listing()` rows (PC change, with a test in `tests/test_phone_files.py`).
- Produces: `FilesScreen({required PcLink link})`.

- [ ] **Step 1: Write the failing tests:** `Files lists the folders, goes in and back up`,
  `a name with spaces, # and ? is asked for encoded` (the fake server records the raw request path),
  `tapping a file downloads it and offers Open and Share`, `long-press asks to trash and sends files.trash`,
  `Send to PC uploads the picked file` (with `pickFile` replaced).
- [ ] **Step 2:** checks → FAIL.
- [ ] **Step 3:** Screen in the Settings frame style (back knob, title, `OfflineBanner`): folder chips (`Seg`-like
  pills), a path bar, rows (icon, name, size, date; folders first), progress on the row while downloading, then a
  bubble with Open (`openFile`) and Share (the existing `shareImage`-style hook generalised to any mime); a
  "Send to PC" button at the bottom. Encode every path with `Uri(queryParameters: …)`.
- [ ] **Step 4:** checks pass. **End of part B:** `--install`; the owner downloads a PDF (opens from
  Download/Jarvis), sends a photo to the PC, trashes a test file with the fingerprint.

---

## Part C — Clipboard both ways

### Task 6: `clipboard.to_phone` on the PC

**Files:**
- Modify: `jarvis/actions/desktop.py` (Spec + `PHONE` hook dict), `jarvis/actions/policy.py`
  (`PHONE_ALWAYS_ASK = {"clipboard.to_phone"}`), `jarvis/ipc/phone.py` (`send_clipboard`),
  `jarvis/brain/fastpath/rules.py` (the phrase), `main.py` (wire the hook)
- Test: `tests/test_phone_part2.py`

**Interfaces:**
- Produces: `PhoneServer.send_clipboard(device_id: str, text: str) -> bool` (a `{"event": "clipboard", "text"}`
  message on that phone's links only, as `send_picture`); `desktop.PHONE = {"send": None, "connected": None}`;
  action `clipboard.to_phone {device?: str}`: reads `keymouse.clipboard()`, sends to `device` or, if not given, to
  the one connected phone; messages "Sent your clipboard to your phone (N characters)." / "Your PC's clipboard is
  empty." / "It's over 100 000 characters, too long to send." / "No phone is connected." Rule:
  "send (me) my clipboard to (my) phone" → `("clipboard.to_phone", {})`.

- [ ] **Step 1: Write the failing tests:** `the clipboard goes only to that phone's link`,
  `from a phone it always asks, at every level` (`policy.classify` with origin `remote:abc` at ask/task/free →
  CONFIRM, or FINGERPRINT at free per D174), `at the PC it just runs`, `an empty or huge clipboard is said, not sent`,
  `the text never reaches the log or the audit` (caplog + audit file contain no clipboard text),
  `the rule` (`rules.match("send my clipboard to my phone") == ("clipboard.to_phone", {})`).
- [ ] **Step 2:** `uv run pytest tests/test_phone_part2.py -q` → FAIL.
- [ ] **Step 3:** Implement as listed; `describe` says "send your clipboard to your phone" (never the text); policy:
  in `_classify`, before the risk checks, `if spec.kind in PHONE_ALWAYS_ASK and action.origin.startswith("remote:")`
  → `Verdict("CONFIRM", "the PC's clipboard may hold a password: your fingerprint first")`. Phone→PC needs no PC
  change (`do clipboard.copy`, exists); cap its text at 100 000 in the Spec's run.
- [ ] **Step 4:** checks pass.

### Task 7: Clipboard in the app

**Files:**
- Modify: `mobile/lib/state.dart` (`case 'clipboard'` → `clipboardIn` notifier), `mobile/lib/home.dart` (put it on
  the phone's clipboard + bubble), `mobile/lib/pages.dart` (the two `QuickExtra`s)
- Test: `mobile/test/home_cards_test.dart`

**Interfaces:**
- Consumes: Task 3's `QuickExtra`; Task 6's message and action.
- Produces: `JarvisState.clipboardIn: ValueNotifier<String?>`.

- [ ] **Step 1: Write the failing tests:** `a clipboard event lands on the phone's clipboard with a note`
  (mock `SystemChannels.platform` `Clipboard.setData`), `Send clipboard to PC posts clipboard.copy with the text`,
  `an empty phone clipboard says so and sends nothing`, `Get PC clipboard posts do clipboard.to_phone with this
  phone's id`.
- [ ] **Step 2:** checks → FAIL.
- [ ] **Step 3:** Implement; the bubbles: "Copied to your PC (N characters)", "Copied from your PC",
  "Your phone's clipboard is empty".
- [ ] **Step 4:** checks pass. **End of part C:** `--install`; the owner copies both ways and sees the fingerprint
  card for "Get PC clipboard".

---

## Part D — Share to Jarvis

### Task 8: Receive a share and the "Shared with Jarvis" sheet

**Files:**
- Modify: `AndroidManifest.xml` (intent-filters `SEND` for `text/*`, `image/*`, `*/*`; `SEND_MULTIPLE` for
  `image/*`), `MainActivity.kt` (`onCreate`/`onNewIntent` keep the shared item; `jarvis/android` method
  `takeShared` returns and clears it; files copied into the cache like `pickFile`)
- Create: `mobile/lib/share.dart` (`Shared` data, `SharedSheet`, `askFor(Shared, String choice) -> String`)
- Modify: `mobile/lib/android.dart` (`Future<Shared?> takeShared()`), `mobile/lib/home.dart` (check on start and on resume)
- Test: `mobile/test/share_test.dart` (new)

**Interfaces:**
- Produces: `class Shared { String? text; List<PickedFile> files; }`; `String askFor(Shared s, String choice)`:
  `summarise` → `"summarise this: <text>"`, `open` → `"open this on my PC: <text>"`, `note` → `"save this as a note:
  <text>"`, free words → `"<words>: <text>"`; for files, after upload: `"<words> the file I just sent:
  Downloads/From phone/<name>"`.

- [ ] **Step 1: Write the failing tests:** `askFor builds the request for a link, text and a sent photo`,
  `the sheet offers Summarise, Open on PC, Save as note for a link and Send to PC for a photo`,
  `offline or not paired: the sheet says so and nothing is sent or kept` (Review Focus 4),
  `a share taken once is not shown again after a resume`.
- [ ] **Step 2:** checks → FAIL.
- [ ] **Step 3:** Implement; the sheet is a bottom sheet in the app's card look; a text box "or tell Jarvis…";
  files go through `PcLink.upload` (Task 4) with progress, then the optional `ask`.
- [ ] **Step 4:** checks pass. **End of part D:** `--install`; the owner shares a link from Chrome (Summarise), text
  from WhatsApp, and a photo from Gallery, also with the app closed.

---

## Part E — Widget and quick-settings tile

### Task 9: Widget, tile and "open listening"

**Files:**
- Create: `mobile/android/app/src/main/kotlin/local/jarvis/jarvis_phone/JarvisWidget.kt` (AppWidgetProvider),
  `TalkTile.kt` (TileService), `res/layout/widget_talk.xml`, `res/xml/widget_talk_info.xml` (2×1), widget drawables
- Modify: `AndroidManifest.xml` (receiver + service with `BIND_QUICK_SETTINGS_TILE`), `MainActivity.kt`
  (`jarvis/android` method `takeTalk` returns and clears the `talk` extra), `mobile/lib/android.dart`
  (`Future<bool> takeTalk()`), `mobile/lib/home.dart` (`_openListening()`)
- Test: `mobile/test/screens_test.dart`

**Interfaces:**
- Consumes: `home.dart`'s tap-mode talk (`_pressDown`/`_pressUp` path) and `link.state`.
- Produces: launch extra `"talk" = true` from both the widget and the tile.

- [ ] **Step 1: Write the failing tests:** `a talk launch starts listening once online` (with `takeTalk` replaced:
  the mic opens after the link turns online, tap mode), `a talk launch while offline shows the banner and never
  opens the mic later` (Review Focus 4).
- [ ] **Step 2:** checks → FAIL.
- [ ] **Step 3:** Implement; the widget is a fixed dark pill with the reactor mark and "Talk to Jarvis" (a
  vector drawable from the app icon's layers); the tile's label "Jarvis", subtitle "Talk". Both start
  `MainActivity` with `FLAG_ACTIVITY_NEW_TASK | FLAG_ACTIVITY_SINGLE_TOP` and the extra (the tile through
  `startActivityAndCollapse` with a PendingIntent on Android 14+).
- [ ] **Step 4:** checks pass. **End of part E:** `--install`; the owner adds the widget and the tile and starts
  talking from each, with the app closed and open.

---

## Part F — Inbox under the bell

### Task 10: The inbox on the PC

**Files:**
- Create: `jarvis/ipc/phone_inbox.py`
- Modify: `jarvis/ipc/phone.py` (`alerts`, `timer_due`, `task_finished` also call `phone_inbox.add`; `PHONE_OK` +=
  `"inbox"`), `jarvis/ipc/commands.py` (`cmd_inbox(args, origin) -> list`, `inbox {after}`)
- Test: `tests/test_phone_part2.py`

**Interfaces:**
- Produces: `phone_inbox.add(kind: str, title: str) -> dict` (adds `{id, at, kind, title}`, keeps the newest 50,
  writes `paths.folder("data") / "phone-inbox.json"` atomically); `phone_inbox.after(last_id: int) -> list[dict]`
  (newer items, oldest first); command `inbox {after: int}` → that list.
  Titles: confirm → "Jarvis needs your yes"; timer → "Reminder"; task done/failed → "Task finished" / "Task failed";
  phone_pairing → "A new phone is pairing".

- [ ] **Step 1: Write the failing tests:** `the inbox keeps the newest 50`, `after returns only newer items`,
  `ids keep growing after a restart` (write, reload the module state from the file, add → id larger than all),
  `titles only: a reminder's words never reach the file`, `items are added whether or not a phone is connected`.
- [ ] **Step 2:** checks → FAIL.
- [ ] **Step 3:** Implement with a lock (hooks run on worker threads); file in `~/.jarvis/data` via
  `jarvis/core/paths.py`; tests use the temporary `JARVIS_HOME`.
- [ ] **Step 4:** checks pass.

### Task 11: The bell's count and the Inbox sheet

**Files:**
- Create: `mobile/lib/inbox.dart` (`InboxSheet`, `Inbox` data: items, `unseen`, `lastSeen` kept in
  `FlutterSecureStorage` under `inbox_seen`)
- Modify: `mobile/lib/frame.dart` (`TopBar` takes `unseen`; a count badge beside the red dot),
  `mobile/lib/home.dart` (fetch `inbox` on every connect; the bell opens the sheet instead of going Home)
- Test: `mobile/test/inbox_test.dart` (new)

**Interfaces:**
- Consumes: Task 10's `inbox {after}`; `QuestionCard` (exists) for waiting questions.
- Produces: `Inbox.load(PcLink) -> Future<void>`, `Inbox.markSeen()`, `int Inbox.unseen`.

- [ ] **Step 1: Write the failing tests:** `the bell shows the unseen count`, `the sheet lists questions first, then
  items newest first with their times`, `opening the sheet marks them seen and the count clears`,
  `a reconnect fetches only items after the last seen id`.
- [ ] **Step 2:** checks → FAIL.
- [ ] **Step 3:** Implement; the count badge in the coral of the red dot, `look.onChoc` text; the sheet in the card
  look.
- [ ] **Step 4:** checks pass. **End of part F:** `--install`; the owner closes the app, sets a 1-minute timer by
  voice at the PC, opens the app after it rings: the bell shows 1, the sheet shows "Reminder".

---

## Finish

### Task 12: Usertests, measurements and the update log

**Files:**
- Modify: `usertests/phone.py` (`--status`, `--inbox`, `--clipboard`: over the real listener with the fake phone),
  `docs/overview/decisions.md` (**D179**: the rest of v1.32 as built: own Kotlin, no new library, the inbox instead of
  push, the clipboard rule), `docs/planning/phone-control.md` (§6.8 points to the inbox; §6.9, §6.11, §8 marked
  built), `docs/planning/phone-app-part2.md` (status: built), `docs/overview/BUILD-ORDER.md` (v1.32 done),
  `docs/FEATURES.md`, `docs/USER-MANUAL.md`, `docs/subsystems/*` touched, `updates/v1/v1.32.md`, `updates/v1/README.md`

- [ ] **Step 1:** `python usertests/phone.py --status --inbox --clipboard` → PASS.
- [ ] **Step 2:** On the phone: battery drain over one hour with the app open on Home (status refresh on) and one
  hour in the background; RAM from `adb shell dumpsys meminfo local.jarvis.jarvis_phone`. Record both in v1.32.md.
- [ ] **Step 3:** Docs and logs as listed; every bug found on the way in BUGS.md (next F-number) and v1.32.md.
- [ ] **Step 4:** Final checks: `uv run pytest`, `uv run ruff check .`, `python usertests/phone_app.py --install`,
  no file over 600 lines (`wc -l`). Then ask the owner whether to commit.
