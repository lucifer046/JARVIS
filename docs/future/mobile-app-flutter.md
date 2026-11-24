# mobile-app-flutter.md — A Flutter phone app for Jarvis (FUTURE — planned, not scheduled)

> **Update 2026-11-24 (D163):** the owner approved the full design in [phone-control.md](../planning/phone-control.md); it is now v1.28 (PC side), v1.31 and v1.32 (the app). Where this sketch and that file disagree, phone-control.md wins.

> **Update 2026-11-24:** v1.31 built the app; a later redesign of its look in the web UI's design is planned in [phone-app-redesign.md](../planning/phone-app-redesign.md).

**Status: future work. Nothing here is built.** Written 2026-11-24 from the owner's idea: "a mobile app in Flutter that
connects to Jarvis over the local network and from anywhere, with Tailscale; I speak or type on the phone, and the
answer plays on the phone or on the PC; a good-looking, light UI; a live drive." The owner will refine this later.

This doc **builds on** [remote-control-future.md](remote-control-future.md) (the safety model and the options
compared) and on [ui.md](../subsystems/ui.md) §9–§11 (the Web UI's `/ws`, `/api`, pairing and tokens). It does not
replace them. Where this doc and those disagree, the decision is recorded in
[decisions.md](../overview/decisions.md) D160.

## 1. What the app does
| Feature | What it means |
|---|---|
| **Talk or type from the phone** | Push-to-talk button and a text bar. Handled like any other turn, with `origin = remote:<device-id>`. |
| **Choose where the answer plays** | A switch: **Phone**, **PC** or **Both**. Phone = the reply audio is streamed to the phone. PC = Jarvis speaks on the PC speaker and the phone shows the text. |
| **Live state** | The orb shows idle, listening, thinking, working, speaking, waiting for your yes. Same events as the companion and the Web UI. |
| **Live transcript and reply** | What it heard (partial, then final) and the reply as it is written. |
| **Confirmations** | Yes / No cards for actions that ask. The riskiest ones still need the PC or a trusted device (see §5). |
| **Quick actions** | A grid of safe, pre-approved actions (volume, mute, media, timers, scenes). |
| **Live drive** *(meaning to confirm with the owner)* | Read-only browsing of allowed folders on the PC, with download, and upload from the phone. Every file change goes through the safety gate. |
| **Anywhere** | LAN address first, Tailscale address second. The same pairing works on both. |

## 2. Decisions taken in this plan (all changeable)
1. **Flutter**, one codebase, Android first. iPhone is possible later (the owner has not said which phone).
2. **Tailscale** for off-network access (first choice in remote-control-future §9.2). Headscale if the owner wants no
   third-party coordination server. No port forwarding, no public tunnel.
3. **No new server.** The phone talks to the daemon's existing web server (`jarvis/ipc/web.py`, aiohttp). It gets the
   v1.28 work (`ui.remote = lan | tailscale`, QR pairing, hashed device tokens, revoke, HTTPS) and the additions in §4.
   *(An earlier chat sketch used FastAPI; that would be a second server and a second auth path, so it is dropped.)*
4. **Heavy work stays on the PC.** Wake word, STT, the brain and TTS run on Jarvis. The phone only captures audio and
   plays audio.
5. **Same brain, same gate.** Every phone request becomes the same typed Action through `Gate.submit()`, with a stricter
   policy for the remote origin (remote-control-future §5).

## 3. Architecture
```
Phone (Flutter) ──WSS /ws (JSON + binary audio)──► daemon web server (web.py, v1.28 remote mode)
  mic ─► Opus/PCM frames                              ├─► audio source "network" ─► VAD ─► STT router ─► brain ─► gate
  ◄─ state / transcript / reply events                └─◄ TTS sink "network" (phone) or "speaker" (PC) or both
  ◄─► REST /api/* (commands, files)                         files API (allowlisted roots) ─► actions/ (gate)
         over LAN address, else Tailscale address
```
- The audio input is an abstract source and TTS output is an abstract sink (remote-control-future §3), so the phone
  is one more source and one more sink. **Check when starting** how much of this is already built in `audio/` and
  `tts/`; build only the missing part.
- `/ws` today sends events and ignores what the browser sends (commands use `POST /api/<command>`). The phone adds
  one thing: **binary audio frames from the phone** and **binary TTS frames to the phone**. Keep commands on `/api`.

## 4. Server work (in the daemon)
Order: v1.28 first (pairing, tokens, HTTPS, remote bind). Then:

1. **Output routing.** A turn carries `output = phone | pc | both` (default from the device's setting). `speaking.py`
   sends audio to the speaker, to the phone's socket, or both; the text always goes to the phone.
2. **Phone audio in.** `audio_start{format, rate}`, binary frames, `audio_end`, `cancel`. Opus decode to 16 kHz PCM, then
   the normal VAD and the two-ear STT. The phone may instead send final text (typed, or phone-side dictation).
3. **Reply audio out.** TTS per sentence, so playback starts early; Opus frames to the phone; a `stop` message cuts it
   (same barge-in rule as the PC: it only silences).
4. **Files API** (`/api/files/list`, `/download`, `/upload`). Allowlisted roots in config, real-path check against the
   roots (no `..`, no symlink escape), downloads with range support. Reads are free; upload, move, trash and rename
   use the existing `files.*` actions through the gate.
5. **Quick actions list.** The daemon publishes the remotely-allowed actions (read-only status, scenes, media,
   timers, notifications by default); the app only draws what the daemon sends.
6. **Presence.** A heartbeat every 15 s and a "phone connected" state, so Jarvis knows where the output may go.
   If the phone disappears while output is `phone`, the answer falls back to the PC speaker.

## 5. Safety (see remote-control-future §5 for the full model)
- Bind only to the Tailscale and LAN addresses, never to a public interface. Off by default (`ui.remote = off`).
- Pair once with a QR shown **on the PC**, with a 6-digit code to compare. Per-device token stored hashed; revoke from
  the Devices page or `jarvis devices revoke`.
- A remote origin **cannot use `free`**. Shell, file delete, screen share, camera and secrets are off remotely by
  default. Floor actions need confirmation on the PC or on a trusted device with biometrics.
- The app locks with the phone's biometrics. The token lives in the Android Keystore (`flutter_secure_storage`).
- Per-origin rate limits, replay protection, audit log with `origin`, and an away-mode kill switch ("disable remote").
- Files: allowlist roots only; the API never reveals paths outside them or any key file under `~/.jarvis/config`.

## 6. The Flutter app
**Packages (keep few, AGENTS §1):** `web_socket_channel`, `record` (mic), an Opus codec or raw PCM, `just_audio` or
`flutter_soloud` (playback), `flutter_riverpod` (state), `flutter_secure_storage`, `mobile_scanner` (QR),
`local_auth` (biometrics), `permission_handler`. Each one is justified in the update log when added.

**Structure (a separate repository or a top-level `mobile/` folder; the folder needs a decisions.md entry, AGENTS §3):**
```
lib/
  core/    jarvis_client.dart (connect, LAN-then-Tailscale, backoff, heartbeat), audio_in.dart, audio_out.dart, store.dart
  state/   session.dart, settings.dart
  ui/      home_screen.dart, files_screen.dart, actions_screen.dart, settings_screen.dart, orb.dart
```
**Screens:** Home (orb, push-to-talk, text bar, transcript and reply, output switch, stop button, confirmation cards) ·
Files (breadcrumbs, list, download, upload, search) · Quick actions · Settings (addresses, device name, default output,
voice, theme, "forget this PC").

**Connection rule.** Try the LAN address with a 1.5 s timeout, then the Tailscale address. Reconnect with exponential
backoff. Show a status dot. On background: stop the mic at once, close the socket after a short grace period, reconnect
on resume.

**Look and feel.** Dark theme with one accent colour (follow the Jarvis character skin colours), a central orb drawn
by one `CustomPainter`, a waveform while listening and speaking, bottom sheets for settings, large touch targets,
haptics on listen / send. Respect the phone's reduced-motion setting.

**Light on RAM and battery.**
- Release build (`--split-debug-info`, `--obfuscate`); target roughly 100–150 MB. **Not measured; measure on the real
  phone before promising it.**
- No Lottie, video or heavy image packages. `const` widgets, `ListView.builder`, `RepaintBoundary` around the orb.
- Audio in small frames (20–40 ms); no whole-file buffering. The mic is open only while the button is held.
- All heavy models stay on the PC.

## 7. Milestones
| # | Deliverable | Needs |
|---|---|---|
| M-F1 | v1.28 done: remote bind, QR pairing, tokens, HTTPS, Devices page | the existing build plan |
| M-F2 | Flutter skeleton: pair, connect (LAN then Tailscale), status, text chat, confirmations | M-F1 |
| M-F3 | Output routing (`phone / pc / both`) and the reply audio stream to the phone | M-F2 |
| M-F4 | Phone voice in (push-to-talk, Opus), partial transcript, barge-in | M-F3 |
| M-F5 | Orb and polish, quick actions, settings, biometrics | M-F2 |
| M-F6 | Files screen and files API (allowlist, gate) | M-F2 |
| M-F7 | Hardening review, RAM and battery measurement, a usertest, the update log | all |
| M-F8+ | The optional features in §7b, each one switched on separately, in the order the owner picks | M-F7 |

## 7b. Optional features (added 2026-11-24; owner asked for them in the build, all off by default)
Each one is its own small step after M-F7, with a setting to turn it on, so none of them can make the core app heavier
or less safe. Effort: S = 1–2 days, M = about a week. All are **not measured or tested**.

| # | Feature | What it does | Effort | Notes and cost |
|---|---|---|---|---|
| O1 | **Quick "Ask Jarvis" notification** | A persistent notification with a mic button and a text reply box, using an Android foreground service. | S | Android shows a permanent icon; the mic is still opened only when you press the button. |
| O2 | **Home-screen widget and quick-settings tile** | One tap from the home screen or the pull-down panel opens the app already listening. | S | Android first. On iPhone this would be a Shortcut or widget instead. |
| O3 | **Push notifications** | Jarvis tells the phone about "task done", "your yes is needed", timers and alerts, even when the app is closed. Tapping opens the confirmation card. | M | Use **ntfy** (self-hostable) first; FCM only if the owner accepts Google in the path. **Title only**, never message text, page content or file names (as in D67). Push cannot send commands back. |
| O4 | **On-device wake word** | Say "Jarvis" to the phone without touching it (Porcupine or openWakeWord). | M | Costs battery and needs a foreground service. Off by default; "listen only on the home Wi-Fi" is an option. The PC's own wake word is unchanged. |
| O5 | **Biometric lock** | Fingerprint or face to open the app and to approve a floor confirmation. | S | Already in §5 as the minimum; this makes it a setting with a timeout. |
| O6 | **PWA fallback** | The same Web UI served by the daemon, installable from the browser, for a phone or a tablet without the app. | S | It is the v1.28 PWA; just document the install steps. Microphone needs HTTPS (`tailscale serve`). |
| O7 | **Wake the PC** | A "wake my PC" button using Wake-on-LAN through a small always-on helper (router, Pi) or Tailscale. | M | Only useful if the PC sleeps; needs BIOS and network support. |
| O8 | **Share to Jarvis** | In any app, "Share → Jarvis" sends a link, text or file to the PC (a note, a download, "summarise this"). | S | The request goes through the gate like any other. Files land in a fixed inbox folder. |
| O9 | **Offline and queue** | When the PC is unreachable, the app shows "PC offline" and can queue text requests for when it returns. | S | Queue only safe, read-only requests; never queue an action that changes things. |
| O10 | **Voice and look choices** | Choose the voice (F1–F5, M1–M5), the Jarvis character skin and the accent colour from the phone. | S | Reads and writes the same settings the Web UI uses. |

Rules for all of them: no new dependency unless it clearly saves a lot of code (AGENTS §1), each one has a usertest
line and an update-log entry, none of them is allowed to widen what the remote origin may do (§5), and a feature that
keeps the mic or a service running must show that clearly on screen.

A **PWA first** (the Web UI on the phone over Tailscale, installable) is the cheapest way to try the idea. Go native
only for what a PWA cannot do well: reliable background mic, widgets and push.

## 8. Tests (when built)
- `tests/`: output routing, the files allowlist and path-escape cases, the audio frame protocol, auth and origin
  negative tests, "daemon restarts, app reconnects".
- `usertests/`: a script that connects as a fake phone, sends audio and text, and checks the events.
- On the phone: a manual checklist (pair, LAN, Tailscale, airplane-mode reconnect, revoke).
- Record timings: phone push-to-talk to first reply audio (remote-control-future §7 expects about 0.2–0.5 s more than
  the PC; not measured).

## 9. Open questions for the owner
1. **Android or iPhone?** It changes background behaviour, how it is built and installed.
2. **What is "live drive"?** Assumed: browse, download and upload files. Could also mean live screen view, live
   location or a synced folder.
3. Start with a **PWA** or go straight to Flutter?
4. Should the phone be able to approve the **riskiest** actions, or only the PC?
5. LAN-only first, or Tailscale from day one?

## 10. Sources
Tailscale (WireGuard mesh, peer-to-peer where possible): [TidBITS](https://tidbits.com/2025/02/24/tailscale-gives-you-remote-access-to-your-lan-from-anywhere/) ·
Tailscale vs Cloudflare Tunnel: [hometechops](https://hometechops.com/guides/home-remote-access-tailscale-vs-cloudflare-tunnel) ·
Flutter WebSockets: [docs.flutter.dev](https://docs.flutter.dev/cookbook/networking/web-sockets.html) ·
Flutter voice over WebSocket and reconnects: [DEV](https://dev.to/abphaiboon/building-real-time-voice-chat-in-flutter-a-websocket-streaming-architecture-3iak).
These are vendor and community pages, not tested by us.
