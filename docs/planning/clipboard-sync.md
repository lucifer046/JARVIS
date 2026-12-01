# clipboard-sync.md — the PC's clipboard on the phone, automatically (design, 2026-11-25)

> **Removed 2026-11-27 (D192).** The owner uses another app to connect the phone and the PC; the Jarvis app
> is only for controlling Jarvis and runs nothing in the background. This plan is kept as a record of what was built.

Status: **built 2026-11-25** (the owner: "this is something what I want … plan it and implement it"). Decision
**D180**. Follows [phone-app-part2.md](phone-app-part2.md) §6.5 (the clipboard by button, D179).

## 1. What and why
The owner copies something on the PC and wants it on the phone's clipboard without opening Jarvis, even when the app
is closed or the phone was restarted. Asked first and told the cost (an always-on connection with a permanent
notification, some battery, and every copy going to the phone), they chose it.

## 2. Goals, non-goals, anti-goals
- **Goals:** PC -> phone, automatic, with the app closed, swiped away, or after a phone restart; text only, up to
  100 000 characters; off until the owner turns it on in the phone's Settings with the fingerprint.
- **Non-goals:** phone -> PC automatically (Android 10+ lets no background app read the clipboard; it stays a button);
  pictures; a history of copies.
- **Anti-goals:** a copy from a password manager, or made while a private window is in front, reaching the phone; a
  copied token or a stranger's phone turning it on; clipboard text in any log, file, alert or the bus; a phone app
  that drains the battery with polling.

## 3. How it works
```
PC (daemon)                                              phone (no Flutter needed in the background)
wl-paste --watch  -> a copy -> skip secrets / private  ClipboardSync service (Kotlin, foreground, "specialUse")
                   -> kept in memory only (seq, text)    loop: GET /api/clipboard/next?after=<seq>  (waits ≤ 50 s)
GET /api/clipboard/next  (paired + switched on only) <-   pinned TLS, the device token; then setPrimaryClip(text)
                                                          started by the Settings switch, and again at boot
```
- **The PC** watches the clipboard with `wl-paste --watch` (one long-running child, started only while a phone with
  the switch on is waiting). Each new copy is read with `wl-paste`; it is **skipped** when it is empty, over 100 000
  characters, the same as the last one, marked secret by its app (`x-kde-passwordManagerHint`, which KeePassXC and
  others set), or made while the window in front is private (`hands/screen.PRIVATE_WINDOW`: password managers,
  banks, sign-in). The newest copy lives in memory only and is never logged.
- **Long-poll** (`GET /api/clipboard/next?after=N`): answers at once with a newer copy, else waits up to 50 s and
  answers "nothing new". One open HTTPS request at a time; no polling every few seconds.
- **The switch** is per phone (`Device.clipboard_sync` in `~/.jarvis/data/devices.json`). On: a fingerprint-signed
  change (`clipboard_sync {on: true}` through `/api/signed`, D175); off: any request from that phone (turning it
  off can only make it safer). The route refuses a phone whose switch is off.
- **The phone:** a small Kotlin foreground service (`ClipboardSync.kt`) with its own HTTPS client: the PC's
  certificate pinned by its fingerprint, the device token kept in the app's private storage encrypted with an
  Android Keystore key. It tries the address that worked last, then Wi-Fi, then Tailscale, waiting longer after each
  failure (5 s up to 1 min); a removed phone (401) or a switch turned off (403) stops it. A permanent low-priority
  notification "Jarvis · Copying from your PC" (Android requires one); a boot receiver starts it again after a
  restart. It needs no Flutter engine, so it runs with the app swiped away.
- **Xiaomi:** for it to survive, Jarvis needs **Autostart** on and **Battery saver: No restrictions** (Settings →
  Apps → Jarvis). The app says so when the switch is turned on.

## 4. Approaches considered
| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | **Kotlin service with a long-poll HTTPS request** | ~200 lines of Kotlin; no Flutter in the background; one request per minute when idle | **picked** |
| B | Keep the Flutter engine alive in a service (the app's WebSocket) | all logic in Dart; but the link and its events live in widgets that never build without a screen, so a large rework | no |
| C | Push through ntfy / UnifiedPush | the owner declined installing the ntfy app (D179) | no |

## 5. Tests
PC: the filter (secret hint, private window, empty, too long, unchanged), the long-poll (at once / waits / times out),
the route refuses a phone without the switch, on needs a signature and off doesn't, the text never reaches a log.
App: the Settings switch signs "on" and starts the service, "off" stops it. Live: copy on the PC with the app
swiped away; after a phone restart.
