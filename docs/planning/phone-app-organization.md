# Phone app: organizing every screen (after the Settings regroup, D184)

Owner's request (2026-11-26): the whole phone app should be organized the way Settings now is: each place holds one
kind of thing, nothing is shown twice, and it is easy to find. **The look stays exactly the same** (the
skeuomorphic surfaces, the character colours, the reactor, the controls in `widgets.dart` / `controls.dart`). Only
what goes where changes. Status: **built 2026-11-26 (option A, D185).**

## 1. What is badly organized today

| Problem | Where |
|---|---|
| Settings can be opened from the gear in the top bar **and** from the menu | `frame.dart` TopBar, `menu.dart` |
| Light or dark, the PC's addresses and "Forget this PC" are in the menu **and** in Settings → This phone | `menu.dart`, `settings_pages.dart` |
| Jarvis's state is written in the top bar **and** under the reactor | `frame.dart`, `pages.dart` HomePage |
| Files, a main feature, is only in the menu under your initial | `menu.dart` |
| Home is one long list of four different jobs: talking (reactor, questions, last reply), quick buttons (with the two clipboard buttons added at the end), the PC's numbers (battery, CPU, music, today's work) and the coding agents | `pages.dart`, `home_cards.dart` |
| "Jarvis answers on Phone / PC / Both" is pinned under Home for good, though it is changed rarely | `pages.dart` `_SayOn` |
| Home and Chat have different talk controls: a wide talk bar on Home, a text box and round knob on Chat; you can only type on Chat | `frame.dart` Dock |
| The readout line ("first words 1.2 s") is a developer number on the main screen | `frame.dart` Readout |
| A question waiting for your yes sits halfway down Home, under the quick buttons | `pages.dart` |

## 2. What every option shares

- **One top bar:** the link light and how the phone reaches the PC (Wi-Fi / Tailscale), the bell (inbox), the gear
  (Settings). The menu under your initial goes: its parts already live in Settings → This phone, and Files gets its
  own place.
- **One dock on every page:** the "Ask Jarvis anything…" box and the talk knob, the same on every tab, so you can
  always type or talk. Left of the box a small button shows where replies play (phone / PC / both); a tap changes
  it. The pinned switch under Home goes.
- **The state said once:** in the top bar, on every page (as built: the words under the reactor went instead).
- **A question waiting for you is always first** on Home (the bell keeps the history).
- **No readout line:** how fast a reply came is a small note on Home's last turn (as built).
- **Quick buttons:** one row of your most used, then "More" opens all of them in a sheet. The clipboard buttons and
  "show my screen" move to where the PC's tools are.

## 3. The options

### A. Four tabs: Home · Chat · PC · Files (recommended; the owner's pick, built)
- **Home** (talk and answer): greeting, reactor, state, questions waiting, the last reply, quick buttons.
- **Chat**: the whole conversation and screenshots, unchanged.
- **PC** (new): Your PC now (battery, CPU, memory, music), Today (work and study against the limit), Coding agents
  (only while one runs), Screen ("show my screen"), Clipboard (send / get).
- **Files**: today's Files screen, moved out of the menu into a tab.
- Each tab has one job; Home becomes short and calm. The tab bar grows from two tabs to four (still one row, the
  same sliding light).

### B. Three tabs: Home · Chat · Files
- Home keeps the PC's cards, but under headings like Settings: **Now** (reactor, questions, last reply), **Quick**
  (buttons, clipboard, screen), **Your PC** (status, today, agents).
- Fewer tabs, but Home still scrolls a long way.

### C. Two tabs and a pull-up panel
- Home and Chat stay; pulling up from the dock opens a **PC panel** (status, today, agents, clipboard, screen, Files).
- The least change, but the panel is easy to miss.

## 4. Build order once picked
1. Top bar and the menu removed (Settings → This phone already holds its parts).
2. One dock on every page with the "replies play on" button.
3. The pages (A: the PC tab from `home_cards.dart`'s cards, Files as a tab; Home trimmed).
4. Quick buttons: one row and the "More" sheet.
5. Tests (`flutter analyze`, `flutter test`), install, a decision D-number, the v1.32 log and USER-MANUAL.

The web UI can get the same pass afterwards, if the owner wants it.
