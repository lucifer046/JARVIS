# phone-app-part2.md — the rest of v1.32: the phone app's remaining features (design, 2026-11-25)

> **Note (2026-11-27, D192):** the clipboard both ways (§6.5) was removed; the rest of this plan stands.

Status: **built 2026-11-25** (approved the same day; build plan [phone-app-part2-build.md](phone-app-part2-build.md); log in [v1.32.md](../../updates/v1/v1.32.md)). Follows [phone-control.md](phone-control.md) §6.8–§6.11, §7 and
§8. Parts 1 and 2 of v1.32 (Settings, D175; screen peek, D177) are done. Decision to record when built: **D179**.

## 1. Intent: what and why
The owner wants the phone app to finish what [phone-control.md](phone-control.md) set out: using Jarvis from the phone
as fully as at the PC, at home and away. The owner said **yes to every remaining part** (2026-11-25), after reading
what each gives and what is lost without it:
files from the PC, one-tap buttons, sharing from any app into Jarvis, the clipboard both ways, a one-tap way to start
talking from the home screen, the PC's state at a glance, a clearer "PC unreachable", and alerts.

**Alerts, the owner's change:** notifications with the app closed need a second app on the phone (ntfy, as the push
delivery service), so the owner skipped them for now. Instead, **what happened while the app was closed is shown in
the app itself, under the bell**, as soon as it is opened.

## 2. Goals, non-goals, anti-goals
**Goals**
1. **Offline banner:** when the PC can't be reached, one clear banner on every page: since when, Try again, and the
   Tailscale hint away from home.
2. **PC status card** on Home: battery (and charging), CPU load, memory, what's playing, running tasks, safety level.
3. **Quick buttons** on Home: the PC's `phone.quick_buttons` list (12 by default), one tap each, through the gate.
4. **Files:** browse the chosen PC folders, download a file into the phone's `Download/Jarvis` folder (resumable),
   open or share it from there, send a phone file to the PC (`Downloads/From phone/`), and move a PC file to the
   trash (asks; at "free" the fingerprint, D174).
5. **Clipboard both ways (text):** phone → PC from a button; PC → phone from a button or by voice ("send my
   clipboard to my phone").
6. **Share to Jarvis:** Share → Jarvis in any Android app: a link or text goes to Jarvis with what to do with it; a
   photo or file is sent to the PC and Jarvis is told about it.
7. **Widget and quick-settings tile:** one tap opens Jarvis already listening.
8. **Inbox under the bell:** questions waiting (as now, the red dot) plus what happened while the app was closed:
   reminders that came due, background tasks finished or failed, a phone pairing. A count on the bell; tapping it
   opens the list.

**Non-goals (this step)**
- Notifications with the app closed (needs the ntfy app; the owner's choice). The existing ntfy push code stays as it
  is, unused while no topic is set.
- The slow live view of the screen (the owner has other plans for it, D177 §11.5).
- Images on the clipboard; folders as downloads; editing files on the phone.

**Anti-goals (a failure even if it works)**
- A copied device token, or an unlocked phone in someone else's hand, reading the PC's clipboard (it may hold a
  password) or trashing files without the owner's finger.
- File names, message text or clipboard text in any log or alert title.
- Anything that keeps the phone awake or the mic open in the background; a widget or tile that starts listening
  without showing it.
- A second way to run actions: every change still goes through the one gate.

## 3. Constraints
- AGENTS.md: plain code, docstrings and comments, files 150–400 lines and never over 600, a usertest per feature, an
  update log, a decision for the design. `jarvis/ipc/phone.py` is at 507 lines and `mobile/lib/pages.dart` at 483:
  new code goes in new files, by feature.
- The phone talks to the PC only through `jarvis/ipc/phone.py`'s API (AGENTS §3); the app holds no logic.
- Android 11+ (minSdk 30): saving into the shared Downloads folder needs no storage permission (MediaStore). Reading
  the clipboard works only while the app is in front (Android 10+), which is fine: every clipboard use starts with a
  tap or a request in the app.
- The phone is a POCO X6 Neo (MediaTek, Mali GPU): new screens follow F151/F152 (one shadow per surface, no rounded
  clips at rest, only what changes redraws).

## 4. Approaches considered [owner picked A, 2026-11-25]
The Android-only pieces (save to Downloads and pick a file, receive a share, the widget, the tile) can be built two
ways.

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | **The app's own small Kotlin code** in the existing Android side (as the reply player and the fingerprint signer already are, D166) | ~30–60 lines per piece to write; no new libraries | **picked** (my recommendation) |
| B | A ready-made Flutter plugin per piece (`receive_sharing_intent`, `home_widget`, `file_picker`, a downloads plugin) | less code now; four or more new libraries, each able to break the build on a Flutter update (an audio plugin already did, D166) | no |

With alerts moved into the app (§1), no push library is needed at all. **No new dependency** in this step.

## 5. How it fits together
```
phone app                                   PC (jarvis/ipc/)
─────────                                   ───────────────
frame.dart   offline banner (every page)    phone.py     (unchanged: link, auth, the gate)
home cards   status card, quick buttons ──► commands.py  pc_status (new)          ask (exists)
files.dart   Files screen ────────────────► phone_files.py  list / download / upload (exist), trash via "do"
share.dart   "Shared with Jarvis" sheet ──► ask / upload (exist)
clipboard    buttons ─────────────────────► do clipboard.copy (exists) │ clipboard (new message on the link)
inbox.dart   bell → Inbox sheet ──────────► phone_inbox.py  inbox (new): what happened while no phone was connected
Kotlin       save / pick file, share intent, widget, tile (MainActivity.kt + 2 small classes)
```

## 6. The design, part by part

### 6.1 Offline banner [built first]
- Today "PC unreachable" is a note inside Home's card only. It becomes a banner **under the top bar on every page**
  (Home, Chat, Files, Settings): an amber light, "PC unreachable · last seen 17:45", **Try again**, and the Tailscale
  hint when away from the home Wi-Fi. "Connecting…" shows the same way, lighter. It slides down when the link drops
  and away when it is back (reduced motion: it simply appears).
- Nothing is queued while offline (phone-control §8): the talk bar and text box say "PC unreachable" instead of
  taking a command.

### 6.2 PC status card
- New command `pc_status` (in `PHONE_OK` and the web UI's commands): `{battery: 80, charging: true, cpu: 23,
  memory: 61, playing: "Song – Artist" | "", tasks: 1, level: "task"}`. Numbers come from new small numeric readers
  in `hands/system.py` (it has text versions today); `null` for anything the PC doesn't have (no battery).
- A compact card on Home under "Last turn": four small gauges in a row (battery, CPU, memory, tasks) in the web UI's
  instrument look, and one line for what's playing. Fetched when Home is shown and every 30 s while it stays shown;
  never in the background **[my call: 30 s; battery]**.

### 6.3 Quick buttons
- From `phone.quick_buttons` (sent in `/api/hello`, already). Drawn on Home as a **row of small raised buttons under
  the state chips**, two rows that scroll sideways, each with an icon from its words (volume, play, lock …) and its
  label **[my call: on Home, not a page of their own; Home already scrolls above the pinned switch, F174]**.
- A tap runs the button's words as `ask` (exactly like typing them), with a light buzz; the result shows in the
  note bubble (F172). The list is changed on the PC (web UI Settings), not on the phone.

### 6.4 Files
- A **Files screen** opened from the menu (like Settings) **[my call: Home and Chat stay the only tabs]**:
  - folder chips at the top (Documents, Downloads, Pictures, Desktop = `phone.file_folders`), a path bar, rows with an
    icon, name, size and date; folders first; tap a folder to go in, back to go up.
  - **Download:** tap a file → progress on its row → saved to the phone's `Download/Jarvis/` (Kotlin, MediaStore,
    no permission) → "Open" and "Share" in the note bubble's place. A broken download continues where it stopped
    (HTTP ranges, already on the PC).
  - **Send to PC:** a button opens Android's file picker (Kotlin, `ACTION_OPEN_DOCUMENT`) → upload with progress →
    lands in `~/Downloads/From phone/` through the gate (`files.receive`, exists).
  - **Trash:** long-press a row → Move to trash → the gate's `files.trash` (risk loss: it asks; a yes from the phone
    needs the fingerprint). Nothing is ever deleted for good.
- Paths, folders and the "never outside, never hidden, never ~/.jarvis" checks stay on the PC (`phone_files.py`,
  exists). The app only shows what the PC lists.

### 6.5 Clipboard both ways (text only)
- **Phone → PC:** a "Send clipboard to PC" quick button (built into the app, after the PC's list) reads the phone's
  clipboard and runs `do clipboard.copy {text}` (the existing gate action). Bubble: "Copied to your PC (42 characters)".
- **PC → phone:** a "Get PC clipboard" button, and by voice "send my clipboard to my phone" (a rule). The PC reads
  its clipboard (`keymouse.clipboard()`) and sends a `clipboard` message on **that phone's link only** (like a
  screen-peek picture, never the bus, never logged); the app puts it on the phone's clipboard and says "Copied from
  your PC". A new gate action `clipboard.to_phone` **[my call]**: from a phone it always needs the owner's
  fingerprint (a question card at every safety level; at "free" the fingerprint at once, D174), because the PC's
  clipboard may hold a password (anti-goal). Asked at the PC itself, it just runs. The builder picks how the policy
  says this (a risk class that always asks a phone, or a per-action rule in `actions/policy.py`).
- Size limit 100 000 characters each way.

### 6.6 Share to Jarvis
- Android: the app appears in the share sheet for text, links, images and any file (`ACTION_SEND`, and
  `ACTION_SEND_MULTIPLE` for several photos). Kotlin hands what was shared to Flutter ("jarvis/share" channel), also
  when the app was closed.
- A **"Shared with Jarvis" sheet** opens: a preview (the link or the first lines, a thumbnail for a photo, the file
  name), and choices:
  - a link or text: **Summarise**, **Open on PC**, **Save as note**, or a text box "or tell Jarvis…". Sent as an
    `ask`: "summarise this: <link>" (Jarvis's brain and browser do the rest, as when typed).
  - a photo or file: **Send to PC** (upload, as Files), then optionally "and tell Jarvis…", which becomes an `ask`
    naming the saved file ("what's in the photo I just sent, Downloads/From phone/IMG_2041.jpg").
- Not paired or offline: the sheet says so and keeps nothing.

### 6.7 Widget and quick-settings tile
- **Widget:** one small home-screen widget (2×1): a dark pill with the reactor mark and "Talk to Jarvis", in the
  app's look (a fixed picture: widgets can't run Flutter). **Tile:** "Jarvis" in the swipe-down panel. Both are
  small Kotlin classes that open the app with a `talk` flag.
- With the flag, the app opens on Home and starts listening **in tap mode** as soon as the link is up (the mic light
  shows; tap to send, as now). Offline: it opens and shows the banner instead.

### 6.8 Inbox under the bell (instead of push alerts)
- PC: a small inbox (`jarvis/ipc/phone_inbox.py`): the last 50 items `{id, at, kind, title}`, kept in
  `~/.jarvis/data/phone-inbox.json` so a restart doesn't lose them. Fed by the same hooks the ntfy alerts use today
  (`confirm`, reminders `timer_due`, `task_finished`, `phone_pairing`), **titles only** ("Reminder", "Task finished:
  research", "A new phone is pairing") — never message text or file names. Command `inbox {after}` returns newer items.
- App: on every connect it fetches items newer than the last one it showed (kept on the phone). The bell gets a
  **count** for unseen items (the red dot for a waiting question stays). Tapping the bell opens an **Inbox sheet**:
  questions first (as their cards, with No / fingerprint Yes), then the items, newest first, with their times;
  opening the sheet marks them seen.

## 7. Where the code goes
| Where | What |
|---|---|
| `jarvis/ipc/commands.py` | `pc_status` |
| `jarvis/hands/system.py` | numeric battery, CPU and memory readers |
| `jarvis/ipc/phone_inbox.py` (new, ~150 lines) | the inbox: hooks, the file, `inbox` command |
| `jarvis/ipc/phone.py` | `PHONE_OK` additions; `send_clipboard()` beside `send_picture()` |
| `jarvis/actions/desktop.py` | `clipboard.to_phone` |
| `jarvis/brain/fastpath/rules.py` | "send my clipboard to my phone" |
| `main.py` | wire the inbox hooks and the clipboard sender (as `screen_peek.PHONE`) |
| `mobile/lib/frame.dart` | the offline banner, the bell's count |
| `mobile/lib/home_cards.dart` (new) | status card, quick buttons (+ the two clipboard buttons) |
| `mobile/lib/files.dart` (new) | the Files screen |
| `mobile/lib/share.dart` (new) | the "Shared with Jarvis" sheet, clipboard in and out |
| `mobile/lib/inbox.dart` (new) | the Inbox sheet |
| `MainActivity.kt` | save to Downloads, pick a file, the share intent, the `talk` flag |
| `JarvisWidget.kt`, `TalkTile.kt` (new) + manifest, widget layout | the widget and the tile |
| tests | `tests/test_phone_part2.py` (status, inbox, clipboard, rules); `mobile/test/` per screen |
| usertests | `usertests/phone.py` (status, inbox, clipboard over the real listener); `usertests/phone_app.py` |

## 8. Build order [my call; the owner may reorder]
1. Offline banner, PC status card, quick buttons (small; all on Home).
2. Files.
3. Clipboard both ways.
4. Share to Jarvis.
5. Widget and tile.
6. Inbox under the bell.
Each is its own part of v1.32 with its tests, installed on the phone and checked there before the next starts.
At the end: battery and RAM measured on the phone (phone-control §7).

## 9. Tests
- PC (`uv run pytest`): `pc_status` with and without a battery; the inbox keeps 50, survives a restart, titles only,
  `after` returns only newer items; `clipboard.to_phone` goes only to that phone's link, asks from a phone and runs
  at the PC, never logs the text; the clipboard rule; files trash from a phone asks.
- App (`flutter test`): the banner on every page and its Try again; the status card with missing values; quick
  buttons send their words; Files lists, enters, goes up, shows progress, trash asks; the share sheet builds the
  right `ask` for a link, text and a photo; the bell's count and the Inbox sheet marking items seen.
- On the phone (the owner's checks): a download lands in Downloads/Jarvis and opens; a phone file reaches the PC;
  Share from Chrome and from Gallery; the widget and the tile start listening; clipboard both ways; the inbox after
  the app was closed during a reminder.

## 10. Left to the builder
The exact gauge drawing, the widget's picture, icons for quick buttons, the progress UI, the MediaStore and picker
details, how the `talk` flag waits for the link, the inbox file's format.

## 11. Calls I made (the owner may change any)
- Alerts live in the app under the bell; no push library (the owner skipped the ntfy app).
- Files is opened from the menu; Home and Chat stay the only tabs.
- Quick buttons are a row on Home, not their own page; the two clipboard buttons sit at the end of that row.
- The PC's clipboard reaches a phone only after a yes (the fingerprint at "free"), because it may hold a password.
- Status refresh every 30 s, only while Home is shown.
- Downloads go to the phone's `Download/Jarvis/`.
