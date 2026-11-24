# phone-app-redesign.md — The phone app in the web UI's design, and its own app icon

**Status: built 2026-11-24 as step v1.33 (D168), before v1.32; the owner picked icon A from the mockup. As built: [v1.33.md](../../updates/v1/v1.33.md).** Written 2026-11-24 after the
owner tested the v1.31 app on the phone and was not happy with its look. Only the look changes: talking,
fingerprint approvals and the connection (`pc.dart`, `voice.dart`, `signer.dart`, `MainActivity.kt`) stay as they
are. The owner's answers to §4 are in §4; the app icon is §5. Order of work: a mockup of Home and Chat and three
icon ideas first (`phone-app-redesign-mockup.html` next to this file), the owner picks, then the app is built.

## 1. What is wrong with the v1.31 look
- **The orb is a cheap copy.** The web's orb (`ui/web/src/components/Orb.vue`, D120) is a full arc reactor:
  a machined housing with 8 bolts, a turning tick ring, 10 copper coils with light strips, a segmented light ring
  turning the other way, and a glowing core with a bloom; every state has its own colour and motion. The phone's
  `mobile/lib/orb.dart` draws a few dashed circles.
- **Plain default Android look.** Flat black with standard Material widgets. The web's feel (D118, D123) is
  missing: lit top edges, soft tinted shadows, buttons that sink when pressed, amber status LEDs, monospace
  readouts, corner brackets on panels and the faint dot grid.
- **Colours fixed to one dark look** (hard-coded in `main.dart` and `home.dart`). The web follows your character
  (Jarvis, Owl, Panda, Penguin) in light and dark.
- **An empty screen.** A big empty middle, and no record of what you said or what Jarvis answered.

## 2. The design: the web's, laid out for a phone
**2.1 Same tokens.** One `theme.dart` holds the web's colours, shadows, radii (sheet 34, card 22, pill) and
motion (160 / 320 / 620 ms, one ease curve plus the small spring), copied from `ui/web/src/theme.css` and
`skins.css`: all 4 character themes in light and dark. The app switches theme when the character changes on the
PC (it is in the snapshot's `companion` section, which the phone already gets). The Inter font (the web's) is
packed into the APK (no font downloads, like the web's CSP).

**2.2 Same frame as the web at phone width** (`App.vue`):
- **Top bar:** the web's dark bar: your initial on a knob, Jarvis's state ("Ready", "Listening…") with a small
  light, and a bell knob with a dot when a question waits.
- **The sheet:** the web's big rounded panel with the dot grid, holding the current page.
- **Bottom dock:** the "Ask Jarvis anything…" pill with a small reactor in it (the web's command pill), and next
  to it a round talk knob that sinks while held, with a light ring that grows with your voice. At the bottom, not
  the top as on the web, because the thumb reaches it there. Hold-to-talk and tap-to-start stay as they are.
- **Tab bar:** the web's dark tab bar with the sliding knob highlight: Home and Chat, room for v1.32's Screen,
  Files and Quick buttons.
- **Readout line:** monospace with an LED: "link ok · Tailscale · first words 640 ms · level task".

**2.3 Home page,** like the web's Home status card (`pages/Home.vue`):
- "Good afternoon, <name>".
- The full arc reactor, a port of `Orb.vue` with every state: idle cyan breathing; listening mint, coils lit by
  your loudness; thinking / working blue, rings spinning, a scanner arc; speaking cyan, core swelling with the
  voice; confirm coral; error red; off dark. It powers up when the app opens.
- A big state word, chips ("Phone · Tailscale", "Haiku").
- A sunken well with what you last said and what Jarvis answered.
- Phone / PC / Both as the web's `Seg` (sunken track, the chosen one lit in the strong colour).

**2.4 Chat page:** bubbles like `pages/Chat.vue` (yours in the strong colour, Jarvis's on cards; spoken turns
show how they were heard). The phone may already call `history` and `turns` (`PHONE_OK` in `ipc/phone.py`), so
the PC needs no change.

**2.5 Questions:** the web's question card: a blinking coral LED, what Jarvis wants to do, **No** (plain button)
and **Yes** (strong button with a fingerprint icon). The fingerprint rule (D163) is unchanged.

**2.6 Offline and pairing:** "PC unreachable" becomes a note inside the sheet with the LED off and the reactor
dark (the F149 Tailscale hint stays). The pairing camera view gets the web's corner brackets.

**2.7 Motion:** cards rise in one after another, pages slide, as on the web. *(As changed after the owner's try, D169: no spring and no overshoot on the phone; the rise only when the app opens; Home and Chat swipe.)* Everything holds still when
Android's "Remove animations" is on (the web's `prefers-reduced-motion` rule).

## 3. Files (AGENTS.md: small files, no file over 600 lines)
- `mobile/lib/theme.dart` (new): the tokens and the 8 character looks.
- `mobile/lib/orb.dart`: redrawn as the full reactor.
- `mobile/lib/widgets.dart` (new): card, knob, inset well, LED, chip, segmented control, tab bar.
- `mobile/lib/home.dart`: the screen's work (talk, type, stop, answer); `frame.dart` (new): top bar, readout, dock,
  talk knob; `state.dart` (new): the state from the PC's events (as built: home.dart reached 630 lines, so it was split).
- `mobile/lib/pages.dart` (new; planned as `chat.dart`): Home, Chat, the question card, notes and the menu.
- `mobile/android/app/src/main/res/`: the adaptive icon (§5) and the splash colour.
- `mobile/fonts/`: Inter and its licence (OFL-1.1).
- Checks: `flutter analyze`, `flutter test`, and screenshots from the phone over USB (`adb exec-out screencap`).

## 4. The owner's choices (2026-11-24: "start with defaults", the recommended answer to each)
1. **Light or dark:** follows the phone's own setting; a switch in the ⋮ menu pins light or dark.
2. **Colours:** follow the desktop character (`companion.character`, from the `settings` the phone already may
   read, live through setting events), as the web does; an old or unknown character shows Jarvis.
3. **Chat page:** built in this step.
4. **Font:** Inter, packed into the APK. The web's own copy (`@fontsource-variable/inter` 5.3.0, OFL-1.1) is
   `.woff2`, which Flutter can't read; it is converted once to `.ttf` with fontTools (a one-off
   `uv run --with fonttools --with brotli`, not a project dependency). The licence goes in with the font.
5. **Step number:** v1.33, built before v1.32 (like v1.30 before v1.27), so part 2's screens use the new look.
6. **Mockup first:** Home and Chat at phone size in light and dark, plus three app icon ideas, shown to the owner
   before any app code.

## 5. The app icon
v1.31 still has Flutter's default icon. The new one is an Android **adaptive icon** made only of vector drawables
(the app needs Android 11+, and every Android since 8 reads `mipmap-anydpi-v26`, so no PNG sizes are needed):
- `res/mipmap-anydpi-v26/ic_launcher.xml`: background layer, foreground layer, and a **monochrome** layer so
  Android 13+ "themed icons" show it in the wallpaper's colours.
- `res/drawable/ic_launcher_foreground.xml`, `ic_launcher_monochrome.xml`, and the background colour in
  `res/values/colors.xml`. Flutter's default `mipmap-*/ic_launcher.png` files are deleted.
- The design keeps to the adaptive icon's safe circle (the middle 66 of 108 dp), so round, squircle and
  rounded-square masks all show it whole.
- The splash screen (`launch_background.xml`, `styles.xml`) takes the icon's background colour, so the app
  opens on the same graphite as the icon instead of white.
- No icon-making package (`flutter_launcher_icons`): the vectors are written by hand from the chosen SVG idea.
- Three ideas are in the mockup: **A** the arc reactor (housing, coils, glowing core on graphite),
  **B** a "J" inside the reactor's light ring, **C** the reactor core in a brass ring on Jarvis navy.
