# phone-control.md — Control Jarvis from your Android phone, at home and anywhere (design, 2026-11-24)

**Status: approved by the owner 2026-11-24 (D163). The PC side (v1.28, D165) and the app's part 1 (v1.31, D166) are
built (2026-11-24); part 2 (v1.32) is not.** As built, where it differs from this design: phones may send only an allowlist of commands; quick
buttons are typed words; every `phone.*` setting is protected; the screen live view is the app polling `/screen`;
a phone that drops while talking has its half-said command dropped, never run (see D165). It turns [mobile-app-flutter.md](../future/mobile-app-flutter.md)
(D160, the first sketch) and v1.28 in [BUILD-ORDER.md](../overview/BUILD-ORDER.md) into one plan, with the owner's answers
of 2026-11-24. Where this file and those disagree, this file wins once approved (a decision D-number is added then).
Marked **[owner]** = the owner decided it; **[my call]** = proposed here, change it if you disagree.

## 1. Intent: what and why
The owner wants to **command Jarvis from the phone exactly as at the PC**: anything said at the PC can be said (or typed)
on the phone, and the phone shows what Jarvis is doing, live. It must work on the home Wi-Fi and over mobile data
anywhere. **[owner]**

Success: away from home, the owner holds the phone, says "open my work Gmail and tell me what's new" or "close
everything and shut down", hears the reply on the phone, sees each step on screen, and approves the risky part with a
fingerprint. At home, the same app works without changing anything.

## 2. Goals, non-goals, anti-goals
**Goals (first version) [owner]**
1. Full command parity: voice and text from the phone become the same turns as at the PC.
2. Voice both ways: speak into the phone; hear the reply on the phone (or on the PC, or both).
3. Live updates: state, what was heard, the reply as it is written, each action's result, task progress, questions.
4. Risky commands ask on the phone and run only after the owner's **fingerprint**.
5. Alerts with the app closed (a question is waiting, a task finished, a timer).
6. Files on the PC: browse chosen folders, download to the phone, upload from the phone.
7. See the PC screen: a screenshot on request, and a slow live view while that screen is open in the app.
8. Quick buttons: one-tap actions.
9. Works on Wi-Fi and mobile data through **Tailscale** **[owner: OK to use it]**.

**Non-goals (first version)**
- iPhone (Flutter keeps it possible later). Play Store publishing (the app is installed as an APK).
- Controlling the phone from Jarvis (the other direction), except "find my phone" in §8.
- A wake word on the phone, Wake-on-LAN, a full remote desktop with mouse control.

**Anti-goals (a failure even if it "works")**
- Jarvis reachable from the internet (an open router port, a public tunnel).
- A stolen or borrowed unlocked phone, or a copied token, able to do something risky without the owner's finger.
- A second brain, a second safety gate or a second server: the phone is one more way in, nothing more.
- Message text, file names or page content in push notifications, or anything secret sent to the phone.
- A phone app that drains the battery or keeps the mic open without showing it.

## 3. Constraints
- AGENTS.md: simple code, few files, 150–600 lines a file, comments, tests, usertest file, update log; no new top-level
  folder without a decision; no new dependency unless it saves a lot of code; Python 3.13 and 3.14.
- The daemon's web server (`jarvis/ipc/web.py`, aiohttp, today loopback only) is the only server. The policy already
  caps `remote:<device>` origins below "free" (`actions/policy.py`).
- No Python crypto library is installed; the design below needs only the standard library (+ `openssl`, installed).
- The PC has no Flutter, Android SDK or Java yet (a few GB to install, with the owner's OK). Tailscale is not installed;
  the owner installs it (sudo + their own sign-in).
- The PC is on Wi-Fi (192.168.1.x); mobile networks block incoming connections, hence Tailscale.

## 4. Approaches considered [owner picked 1]
| | Approach | Trade-off | Verdict |
|---|---|---|---|
| 1 | **Flutter Android app** on the daemon's web server, over Tailscale (direct on the home Wi-Fi) | Everything the owner asked works properly (background voice, fingerprint through Android's own prompt, alerts with the app closed, widget, Share to Jarvis); bigger build, new toolchain | **picked** |
| 2 | Web UI on the phone first (PWA), app later | Fast to start; voice dies when the screen locks, alerts need Google's push; two phone front-ends to keep | no |
| 3 | Native Kotlin app | Slightly better Android fit; more code per screen, Android only forever | no |
Rejected earlier (D160 / remote-control-future §9): a separate gateway process; port forwarding; public tunnels.

## 5. How it fits together
```
Phone app (Flutter) ──HTTPS + WSS, pinned certificate──► daemon: phone listener on LAN IP + Tailscale IP (port 8766)
  mic PCM frames ─────────────────────────────────────────► network audio source ─► same listener / STT / brain / gate
  ◄──── events (state, captions, replies, results, tasks, questions) ── the same Bus events the web UI gets
  ◄──── reply audio frames ──────────────────────────────── network speech sink (and/or the PC speaker)
  ◄──► /api commands, files, screenshots, quick buttons
  fingerprint ─► signed "yes" ────────────────────────────► gate accepts a risky yes only with a valid signature
Jarvis ──title-only push──► ntfy ──► phone (app closed) ─► tap opens the question card
```

## 6. The design, part by part

### 6.1 Network and connection
- **Tailscale everywhere [owner]**, LAN as a fallback **[my call]**: on the home Wi-Fi Tailscale already connects
  directly, so one address works everywhere; the plain LAN address is kept for when Tailscale is off on the phone.
- A **separate HTTPS listener** for phones, `phone.port` (8766), bound only to the PC's Tailscale IP (from `tailscale ip
  -4`, re-checked every minute) and its LAN IP, and only while `phone.enabled` is on (off by default). The loopback web
  UI on 8765 stays exactly as it is. **[my call]**
- **TLS with a self-signed certificate** made once with `openssl` (kept in `~/.jarvis/config/phone-cert.pem`, key 0600);
  its fingerprint goes into the pairing QR and the app **pins** it, so the same rule works on LAN and Tailscale and no
  certificate authority is involved. **[my call]**
- The app remembers both addresses; it tries the last one that worked, then the other (1.5 s timeout each), reconnects
  with backoff, shows a status dot, and learns a changed LAN IP from the server's hello. On going to the background it
  stops the mic at once and keeps the socket a short while (alerts take over after that).
- Tailscale not installed or not running on the PC: the listener binds the LAN IP only, and the Devices page and
  "phone status" say that mobile data won't work until Tailscale is up.

### 6.2 Pairing and devices
- On the PC: Devices page → "Pair a phone" (or `python run.py phone pair`). Jarvis shows a QR with: the addresses, the
  port, the certificate fingerprint and a one-time code (valid 2 minutes, one use). The app scans it, sends the code,
  its name and model; the PC shows a 6-digit check number that the phone also shows, and the owner confirms on the PC.
- The phone receives: a **device token** (random; stored hashed on the PC) and an **approval key** (a random secret).
  The app imports the approval key into the **Android Keystore as an HMAC key that can only be used after a
  fingerprint** and forgets the plain copy. The PC keeps the same secret (0600) to check approvals with `hmac`
  (standard library). **[my call]** Why: a fingerprint check done only inside the app could be skipped by a copied
  token or a modified app; here the PC itself can tell the finger was used.
- Devices live in `~/.jarvis/data/devices.json` (0600): id, name, model, token hash, approval key, paired, last seen,
  revoked. Revoke from the Devices page, by voice ("turn off phone access", "forget my phone") or the CLI; a revoked
  device is refused at once and its live connection is closed.

### 6.3 What the phone sends and gets
- Same commands as the web UI (`POST /api/<command>`), with `Authorization: Bearer <device token>` instead of the
  cookie; every request from the phone gets origin `remote:<device-id>`.
- One WebSocket `/ws`: the same JSON events as the web UI, plus binary frames for audio (both directions) and screen
  frames. Messages: `hello` (device, app version) → `welcome` (snapshot, LAN IP, quick buttons); `audio_start {rate}`,
  binary PCM, `audio_end`, `cancel`; `say_on {phone|pc|both}`; `stop_speaking`; `screen_watch {on}`; `ping` every 15 s.
- Never sent to the phone: keys and secrets, the audit log's argument values, other devices' data.

### 6.4 Voice from the phone
- Push-to-talk on the phone (hold, or tap to start and tap to send) **[my call]**. The phone records 16 kHz mono 16-bit
  PCM in 50 ms frames, the same as the PC mic (32 kB/s, fine on mobile data; Opus later only if data use matters:
  no codec library on either side) **[my call]**.
- On the PC a **network audio source** with the same interface as `audio/capture.py`'s `Mic` (start / chunks / stop)
  feeds the same listener, both ears and the brain; the turn's origin is the phone. Partial words appear on the phone.
- While the phone talks, the PC mic is not opened for that turn (hands-free's wake word keeps its usual rules; it
  barges in like any other turn) **[my call]**. "Stop" on the phone cancels like Super+Z.

### 6.5 Jarvis's voice on the phone
- Each phone turn says where the reply plays: **phone, PC or both** (the app's switch; default phone) **[owner: hear on
  phone]**. Text always goes to the phone.
- A **network speech sink** next to the `Speaker` (`audio/output.py`) receives the same sentence-by-sentence audio,
  converted to 24 kHz 16-bit PCM frames for the phone; playback starts with the first sentence. "Stop" on the phone
  only silences (the barge-in rule). If the phone disconnects mid-reply, the rest is dropped (not moved to the PC).

### 6.6 Live updates
The app shows what the web UI's Home shows: the reactor orb and state, captions, the reply as it streams, action
results ("Opened Chrome on workspace 3"), background tasks with Cancel, and the question cards. It is driven by the
same Bus events; nothing new is computed for the phone.

### 6.7 Safety [owner: fingerprint for risky]
- Phone requests use the PC's safety level, except: "free" counts as "task" (already in `policy.py`), and **every
  `loss`, `floor` and `always` action from the phone asks**, even at "free" (no spoken countdown: nobody at the PC may
  hear it) **[my call]**.
- The question appears as a card on the phone; **Yes** opens Android's fingerprint prompt; the app signs
  (HMAC with the Keystore key) the question's token + a description hash + a nonce; the gate accepts that yes only if
  the signature checks out for that device. No / timeout = nothing happens. A risky question can still be answered at
  the PC as today.
- Questions that started at the PC also show on the phone; answering one from the phone needs the fingerprint too.
- Build on what exists: the gate already has questions that only a key or a button may answer (an unrecognised
  voice, F4 / D127); "only a signed phone yes or the PC" is the same idea with one more kind of answer.
- If the owner adds a new fingerprint to the phone, Android voids the approval key (on purpose): the app says so and
  the phone is paired again.
- Off by default and switchable at the PC: phone access as a whole (`phone.enabled`, voice "turn off phone access").
- Rate limit per device; replayed or stale signatures refused (nonce + 2-minute expiry); the audit log marks
  `remote:<device>`. Prompt injection through phone text is the same risk as typed text: the gate is the defence.
- Honest limit: someone who has the unlocked phone AND the owner's fingerprint can do what the owner can.

### 6.8 Alerts when the app is closed
*As built (v1.32, D179): not built. Push alerts need the ntfy app on the phone, which the owner declined; what
happened while the app was closed is shown under the app's bell instead (an inbox, `ipc/phone_inbox.py`,
[phone-app-part2.md](phone-app-part2.md) §6.8). The title-only ntfy push code stays, unused while no topic is set.*
- Through **ntfy**, which Jarvis already uses for phone push (D67/D152) **[my call]**; no Google push service. The
  app registers with ntfy through **UnifiedPush** (the ntfy app as the distributor), so alerts arrive as the Jarvis
  app's own notifications; the builder may fall back to the plain ntfy app with a link that opens Jarvis.
- Sent for: a question waiting for the owner, a background task finished or failed, a timer or reminder, a new device
  paired. **Title only**, never message text, file names or page content. Push can't send commands back.

### 6.9 Files on the PC
*App side built in v1.32 (D179): the Files screen, from the menu ([phone-app-part2.md](phone-app-part2.md) §6.4).*
- Folders the phone may see: `phone.file_folders` (default Documents, Downloads, Pictures, Desktop) **[my call]**;
  never hidden folders or `~/.jarvis`; every path is resolved and checked to stay inside (no `..`, no symlink out).
- Browse and download (with resume) are reads. Upload is a gate action (`change`) into `Downloads/From phone/`.
  Move, rename and trash use the existing `files.*` actions, so trash asks with the fingerprint. Nothing is deleted
  for good.

### 6.10 See the PC screen
- "Screenshot" = one picture (grim, scaled to the phone, JPEG). "Live view" = one picture every ~2 s **only while that
  screen is open in the app**, stopped when it closes or the app goes to the background **[my call]**.
- While the phone looks, the PC shows it (a notification and "phone viewing" on the companion). The screen agent's rule
  applies: a password manager, bank, payment or sign-in window is never sent. The first view in a session needs the
  fingerprint **[my call]**: the screen can show anything.
- **Screen peek (v1.32, D177; [screen-peek.md](screen-peek.md)):** an asked-for screenshot ("send me a screenshot of
  workspace 2", "take a screenshot" from the phone) needs no fingerprint and no yes; it comes as a `picture` message on
  the asking phone's link only (`PhoneServer.send_picture`, never the bus) and opens full screen with Save / Share.
  A private window is sent too (the owner's answer). The live view above is unchanged.

### 6.11 Quick buttons
*Built in v1.32 (D179): two rows on Home, plus the two clipboard buttons.*
The PC sends the list (config `phone.quick_buttons`), the app only draws it. Defaults **[my call]**: volume up / down /
mute, play-pause and next, "what's running", "who messaged me", "what's due", lock the PC, screenshot, standby. Each
button is just a command, through the same gate.

## 7. The app
- **Screens:** Home (orb, push-to-talk, text bar, captions and reply, the phone/PC/both switch, Stop, question cards),
  Screen, Files, Quick buttons, Settings (addresses, device name, default output, voice, theme, "forget this PC").
  *As built (v1.32 part 1, D175):* Settings holds nine sections, Jarvis's settings like the web UI's plus Advanced
  from the PC's schema; regrouped into twelve sections under four headings in D184; see
  [phone-settings.md](phone-settings.md).
- **Look:** the Jarvis character colours from the web UI (`skins.css`), dark by default, the orb drawn with one
  `CustomPainter`, large touch targets, haptics on talk / send, the phone's reduce-motion setting respected.
- **Packages (each justified in the update log):** `web_socket_channel`, `record` (mic PCM), `flutter_soloud` or
  `just_audio` (PCM playback), `mobile_scanner` (QR), `local_auth` + a Keystore HMAC signer (a small Kotlin platform
  channel if no maintained plugin does it), `flutter_secure_storage`, `unifiedpush`, `receive_sharing_intent` (§8).
  State with plain `ChangeNotifier`s rather than a state library **[my call: fewer packages]**.
- **Where the code lives:** a top-level `mobile/` folder in this repository **[my call]** (needs a decision entry,
  AGENTS §3); Flutter's own folder layout inside it; its files follow the same comment rules.
- **Battery and RAM:** mic open only while talking; live view only while visible; no background service except
  UnifiedPush's; release build. Targets are measured on the real phone, never assumed.

## 8. Extra ideas [owner: "add your ideas"] — proposed, each its own small step after the core
*Built in v1.32 (D179): Share to Jarvis, clipboard both ways, the widget and tile, the PC status card, the offline
banner ([phone-app-part2.md](phone-app-part2.md)). Find my phone and the rest stay for later.*
| Idea | What it does | When |
|---|---|---|
| **Share to Jarvis** | Any app → Share → Jarvis: a link, text, photo or file goes to the PC ("summarise this", saved to `From phone`) | first version |
| **Clipboard both ways** | "Send my clipboard to the phone" / a phone button "send clipboard to PC" | first version |
| **Home-screen widget + quick-settings tile** | One tap opens the app already listening | first version |
| **PC status card** | Battery, CPU, what's running, Jarvis's state; on the app's PC tab since D185 | first version |
| **Find my phone** | "Jarvis, find my phone" on the PC makes the phone ring (a push) | later |
| **Offline banner** | "PC unreachable" with the last-seen time; nothing is queued (a command that changes things is never kept for later) | first version |
| Wake word on the phone, Wake-on-LAN, location-based actions | | later, separately |

## 9. Build order [my call — the owner may reorder]
The gesture accuracy upgrade is next in BUILD-ORDER; this work follows it unless the owner says otherwise.
| Step | What |
|---|---|
| **v1.28 Phone access, PC side** | `phone.enabled`, the HTTPS listener (LAN + Tailscale IPs), certificate, pairing + QR + Devices page, device tokens and approval keys, origin `remote:<id>`, fingerprint-signed approvals in the gate, network audio source and speech sink, screen frames, files API, quick buttons list, ntfy alerts; a fake-phone usertest (`usertests/phone.py`) proves it all before any app exists |
| **v1.31 Phone app, part 1** | Flutter app: pair, connect (last address, then the other), Home with live updates, text, voice in and out, phone/PC/both, question cards with fingerprint |
| **v1.32 Phone app, part 2** | Screen, Files, Quick buttons, alerts when closed, Share to Jarvis, clipboard, widget and tile, PC status card |
| v1.29 Ship it | unchanged, last (v1 complete) |
Numbers stay flat (AGENTS §7); v1.31 and v1.32 are new numbers because v1.30 is taken.

## 10. Tests
- `tests/`: pairing (one-use code, expiry), token checks (missing, wrong, revoked), the approval signature (right,
  wrong device, replay, expired), the risky-from-phone rule at every safety level, file path escapes, the audio frame
  protocol with a fake phone, output phone/PC/both, screen frames stop when the view closes, alerts carry titles only.
- `usertests/phone.py`: a fake phone over the real network listener: pair, text turn, voice turn from a WAV file,
  a risky action approved with a computed signature, files list/download, one screenshot.
- On the phone: a checklist (pair; Wi-Fi; mobile data via Tailscale; airplane mode and back; revoke; fingerprint
  refused; alerts with the app closed). Timings: phone talk → first reply audio, over Wi-Fi and over mobile data.

## 11. Left to the builder
Exact message fields, the frame format details, the ntfy topic for alerts (reuse `NTFY_TOPIC` or a second one), the
Kotlin signer vs a plugin, the Devices page layout (following the web UI's style), how the QR is drawn on the PC
(a small QR encoder: write one or justify a dependency), resampling details for the speech sink.

## 12. Questions for the owner
1. Which phone (model / Android version)? The fingerprint-bound key needs Android 9 or newer.
2. Build this right after the gesture accuracy upgrade (the current order), or before it?
3. OK to install the Flutter SDK, the Android SDK and Java on the PC when the app steps start (a few GB)?
