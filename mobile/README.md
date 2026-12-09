# Jarvis for Android (v1.31; redesigned in v1.33; part 2 in v1.32)

Control the Jarvis on your PC from your phone, at home on Wi-Fi and anywhere over Tailscale. Design:
[docs/planning/phone-control.md](../docs/planning/phone-control.md) (D163); the PC side is v1.28.

The app holds no logic of its own: the PC decides, acts through its safety gate and speaks. The phone shows
what Jarvis is doing, sends your voice and typing, plays the reply, and signs a "yes" with your fingerprint.

## What is in part 1
- Pair by QR (Devices page on the PC → "Pair a phone"), with the 6-digit check on both screens.
- Connects to the last address that worked, then the other (Tailscale / Wi-Fi), and reconnects by itself.
- Home: the arc reactor and Jarvis's state, your words and the reply as they come; what an action did shows in a
  note bubble that hides by itself.
- Chat: your recent conversation (the PC's last 60 turns), spoken turns marked; pull down to reload, hold a
  bubble to copy, "Latest" jumps back down. Swipe between Home and Chat; Back on Chat goes to Home.
- Type a request, or hold the talk knob (tap once to start, tap again to send); Stop while Jarvis is busy.
- The reply plays on the phone, the PC or both.
- Question cards: No at once; Yes asks for your fingerprint and sends a signature the PC checks.
- The look (v1.33, D168): the web UI's design in your desktop character's colours, light or dark as the phone
  (pin it in the menu under your initial); Inter packed; its own arc-reactor icon.

## What part 2 (v1.32) adds
- Settings on the phone (D175); screenshots sent to the phone with Save and Share (screen peek, D177).
- D179: a "PC unreachable" banner on every page; the PC status card and the quick buttons on Home; Files (menu →
  Files on your PC); the clipboard both ways; Share to Jarvis from any app; a home-screen widget and a quick-settings
  tile that open Jarvis listening; an inbox under the bell (instead of push alerts, which would need ntfy).
- D180: the PC's clipboard on the phone automatically, even with the app closed (Settings → This phone).

## Files
| File | What it does |
|---|---|
| `lib/main.dart` | the app: pairing screen until paired, then the main screen; the theme follows the pin and the character |
| `lib/theme.dart` | the 8 looks (the web's colour tokens, 4 characters × light/dark), shape and motion, the light/dark pin |
| `lib/widgets.dart` | the web's building blocks: lit surfaces, wells, brackets, lights, chips, rise-in |
| `lib/controls.dart` | the pill button, the segmented control and the tab bar (slides that stop exactly on their button) |
| `lib/orb.dart` | the arc reactor, a port of the web's Orb.vue, with every state |
| `lib/state.dart` | what the screens show, kept up to date from the PC's events |
| `lib/frame.dart` | the top bar, the offline banner, the readout line, the dock (ask pill and talk knob), the page background |
| `lib/menu.dart` | the menu under your initial: this phone, light or dark, Files, Settings, "Forget this PC" |
| `lib/home.dart` | the main screen's work: talking, typing, stopping, answering; puts the frame together |
| `lib/pages.dart` | Home, Chat, the question card, the notes |
| `lib/home_cards.dart` | Home's quick buttons (+ the clipboard buttons) and the PC status card (v1.32) |
| `lib/files.dart` | the Files screen: browse, download into Download/Jarvis, send to the PC, trash (v1.32) |
| `lib/share.dart` | Share to Jarvis: the sheet for a shared link, text, photo or file (v1.32) |
| `lib/inbox.dart` | the inbox under the bell and its count (v1.32) |
| `lib/android.dart` | the app's own Android calls: save / open / share / pick files, the widget's "talk" (v1.32) |
| `lib/picture.dart`, `lib/settings*.dart` | a screenshot's bubble and viewer; Settings (v1.32) |
| `lib/pc.dart` | the link to the PC: the pinned HTTPS client, the WebSocket, reconnecting, commands |
| `lib/pairing.dart` | the QR, the check number, saving the PC, the scan screen |
| `lib/voice.dart` | the mic (16 kHz PCM up) and the reply player (24 kHz PCM down) |
| `lib/signer.dart` | the fingerprint signer (calls MainActivity.kt) and the approval message |
| `lib/updates.dart`, `lib/changelog.dart` | updates from GitHub releases (D279); the changelog sheet, from `CHANGELOG.md` packed in or the release's own copy (D296) |
| `CHANGELOG.md` | what changed in the app in each release; the app shows it (D296). New changes go under Unreleased |
| `android/app/src/main/kotlin/.../MainActivity.kt` | the Keystore HMAC key behind the fingerprint, the reply player, files, shares |
| `android/app/src/main/kotlin/.../JarvisWidget.kt`, `TalkTile.kt` | the home-screen widget and the quick-settings tile (v1.32) |
| `android/app/src/main/kotlin/.../ClipboardSync.kt` | the PC's clipboard on the phone with the app closed: a foreground service, its encrypted details, the boot start (D180) |
| `android/app/src/main/res/` | the adaptive app icon (vector drawables, with a themed-icon layer) and the start screen colours |
| `fonts/` | Inter in 4 weights (made from the web's copy) and its licence, OFL.txt |
| `test/app_test.dart` | must-agree-with-the-PC tests and a fake PC over real TLS |
| `test/screens_test.dart` | the looks, the state, and the screens' controls |

## Build and install
The toolchain (installed in v1.31): Flutter in `~/development/flutter`, Java 21 in `~/development/jdk-21`, the
Android SDK in `~/Android/Sdk`. The usertest sets the paths for you:

```bash
python usertests/phone_app.py              # flutter analyze + flutter test
python usertests/phone_app.py --build      # the APK: mobile/build/app/outputs/flutter-apk/app-release.apk
python usertests/phone_app.py --install    # install on the phone plugged in by USB (USB debugging on)
python usertests/phone_frames.py           # how smoothly it draws on the phone (open the app first)
```

The APK is built for arm64 phones only (every Android 11+ phone this is for), 36 MB.

## Keeping it smooth (F151, F152; D169, D170, D172)
Measured on the POCO X6 Neo (Mali-G57 MC2): a rounded clip and a soft shadow are each a costly GPU pass, and a
full-screen layer costs ~1 ms a frame. So: no clipping inside a surface (edges are one 1 px gradient outline), one
shadow per surface, the sheet's fill and dots in one tile, one background gradient, a rectangular clip round the
pages. A full redraw takes ~2.4 ms (122 fps). Check new drawing the same way before it ships: a build that logs
`FrameTiming` (build and raster ms) and redraws without pause, read with `adb logcat -s flutter:I`.

It runs on a mid-range phone (MediaTek, 120 Hz screen), so: never a blur or path cutting in anything that
repaints; the reactor's still parts are cached as a picture; things that change often (the loudness, the state
word) have their own notifier and only what shows them listens; slides use one ease-out curve with no overshoot
(never a spring); long lists are built lazily. Nothing rebuilds the whole screen while something moves (page,
reply target, talking and errors are small notifiers); slow motion runs on timers, never a per-refresh Ticker,
and stops when its page is hidden or the app is in the background; read MediaQuery one aspect at a time
(`disableAnimationsOf`, `viewInsetsOf`).

Installing: `python usertests/phone_app.py --install` (adb install -r, which never uninstalls). On Xiaomi phones
approve the "Install via USB" prompt on the phone. Don't use `flutter drive` / `flutter run` against your own
phone: when an install is refused they uninstall the app, and that erases its pairing. `python usertests/phone_frames.py --seconds 30` shows the frame
times and CPU while you use the app.

Or by hand in this folder, after `export JAVA_HOME=~/development/jdk-21 ANDROID_HOME=~/Android/Sdk` and adding
`~/development/flutter/bin` to `PATH`: `flutter test`, `flutter build apk --release`, `flutter run`.

Needs Android 11 or newer and a fingerprint set up on the phone. The APK is signed with this PC's debug key and
installed by hand; it is never published to a store.
