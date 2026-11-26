# v1 — First full build (M0–M7)

Steps come from [BUILD-ORDER.md](../../docs/overview/BUILD-ORDER.md). When a step is finished, create `v1.N.md` here from [the template](../TEMPLATE.md), link it below and set the status.

| Update | Step | Milestone | Status | Date |
|---|---|---|---|---|
| [v1.1](v1.1.md) | Project skeleton | M0 | **done** | 2026-11-15 |
| [v1.2](v1.2.md) | Eval harness and bake-offs | M0 | **partly done** (your recordings pending) | 2026-11-15 |
| [v1.3](v1.3.md) | Daemon and IPC | M0 | **done** | 2026-11-15 |
| [v1.4](v1.4.md) | Web UI base | M0 | **done** | 2026-11-16 |
| [v1.5](v1.5.md) | Voice out (TTS) | M1 | **done** | 2026-11-16 |
| [v1.6](v1.6.md) | Voice in (STT) | M1 | **done** (your mic test pending) | 2026-11-16 |
| [v1.7](v1.7.md) | Voice loop and minimal UI | M1 | **done** (your voice test pending) | 2026-11-16 |
| [v1.8](v1.8.md) | Web UI core pages | M1 | **done** (after v1.9, your design) | 2026-11-16 |
| [v1.9](v1.9.md) | Actions and safety gate | M2 | **done** (before v1.8) | 2026-11-16 |
| [v1.10](v1.10.md) | Desktop control, families A–G | M2 | **done** (your voice test pending) | 2026-11-16 |
| [v1.11](v1.11.md) | Screen understanding, undo, presence (L, M, N) | M2 | **done** (your voice test pending; OCR bake-off waits for your screenshots) | 2026-11-16 |
| [v1.12](v1.12.md) | Minimal Haiku brain (T2) | M2 | **done** (your voice test pending; API-key provider later, your choice) | 2026-11-16 |
| [v1.13](v1.13.md) | Learning and conversation | M2 | **done** (your voice test pending) | 2026-11-16 |
| [v1.14](v1.14.md) | Brain router and failover | M3 | **done** (Groq waits for your key; your voice test pending) | 2026-11-16 |
| [v1.15](v1.15.md) | Local classifier (T1a) | M3 | **done** (your voice test pending; the D46 smaller-model test not run) | 2026-11-16 |
| [v1.16](v1.16.md) | Hands-free core | M4 | **done** (your spoken test pending: wake word on your voice, music, sleep) | 2026-11-16 |
| [v1.17](v1.17.md) | Hands-free safety and comfort | M4 | **done** (your enrolment and spoken test pending) | 2026-11-16 |
| [v1.18](v1.18.md) | Desktop companion: Jarvis character + bar panel | M4 | **done**, installed (your live look pending; awake-idle CPU 1.2 % vs 1 %); characters now Jarvis, Panda, Owl, Penguin (D111, see v1.19) | 2026-11-16 |
| [v1.19](v1.19.md) | WhatsApp community assistant | M5 | **done** (bug sessions 2026-11-20 and 2026-11-21: 34 bugs fixed (F36 for front tabs); F25 dropped by you 2026-11-26, see "Later fixes" at the end of v1.19.md; D103–D110; all 8 parts; reading, sorting, sending and deleting checked live; draft/auto modes, written replies, reminders, learning and checks by themselves pending your live try); web UI fixes, light/dark and self-reloading builds (D117), level cards, pages and instrument look (D118), smooth motion (D119), arc reactor (D120), Overview gauges (D121), graphite dark theme (D122), character themes (D123) | 2026-11-16 |
| [hearing](hearing.md) | Hearing upgrade: two ears, referee, Hinglish (D132) | M5 | **done** (measuring on your own phrases pending: `usertests/stt.py --record`, `--phrases`) | 2026-11-21 |
| [v1.20](v1.20.md) | Browser transport and profiles | M5 | **done** (Chrome via Open Browser Use; your live try pending) | 2026-11-21 |
| [v1.21](v1.21.md) | Screen-share state machine | M5 | **done** in code and tests (live test in a real call and `share setup` pending) | 2026-11-21 |
| [v1.22](v1.22.md) | Browser agent L2 and L3 | M5 | **done** (live: search → first result → click by ref → look → click by box; your live try pending) | 2026-11-21 |
| [v1.23](v1.23.md) | Site skills and recipes | M5 | **done** (benchmark 8/8 live; Google API lane needs your OAuth; your live try pending) | 2026-11-21 |
| [v1.24](v1.24.md) | Long-term memory | M6 | **done** (memory model downloads with `python setup.py`; your live try pending) | 2026-11-21 |
| [v1.25](v1.25.md) | Proactive, research, scenes | M6 | **done** (research's report writing not tried live: it uses your Claude plan; your live try pending) | 2026-11-21 |
| [v1.26](v1.26.md) | System services | M6 | **done** (KDE Connect dropped, D186): diagnosis, tasks, backups, status (D139); file tools (D151); file changes, sysadmin, security check, dry run, notes, phone push (D152); part 4 (2026-11-24, D161): study tools, one inbox, local-model control; known issues of v1.26 / v1.27 fixed (D162) | 2026-11-24 |
| [v1.30](v1.30.md) | Screen agent: see, move the pointer, click (built before v1.27–v1.29, D140) | M7 | **done** in code and tests (bugs F38–F59 fixed, several found in live tests; Jarvis restarted on it 11:04; your live try pending: Meet join, share through Chrome's dialog, YouTube search, the faster hearing) | 2026-11-21 |
| [v1.27](v1.27.md) | Hand gesture | M6 | **done** (Kayra's suites pass on Jarvis's copy; your live camera try pending) | 2026-11-21 |
| [gesture accuracy](gesture-accuracy.md) | Gesture accuracy upgrade: camera input, palm centre, tuned on your hand, 3D pinch, no clicks at the picture's edge ([plan](../../docs/planning/gesture-accuracy.md)) | M6 | **done** (D164; the optional GPU model not recommended now; a fixed exposure for 30 fps at night still to try) | 2026-11-24 |
| [v1.28](v1.28.md) | Phone access, PC side (D163, D165) | M7 | **done** (proven with a fake phone over the real listener; the app is v1.31 / v1.32) | 2026-11-24 |
| [v1.31](v1.31.md) | Phone app, part 1 (D166) | M7 | **done**: on your phone over Wi-Fi, pairing, voice and the fingerprint yes work (F146, F147 fixed on the way); mobile data via Tailscale not yet tried | 2026-11-24 |
| [v1.33](v1.33.md) | Phone app redesign and app icon (D168, built before v1.32; [plan](../../docs/planning/phone-app-redesign.md)) | M7 | **done** (the web's look in all 8 character looks, the full reactor, Chat page, arc-reactor icon; installed on your phone; then F150 pill overshoot and F151 lag fixed (D169), arm64 APK 36 MB; then F152 mid-slide freezes and F153 detail faults fixed (D170, D172: drawing measured on your phone, 19.9 -> 2.4 ms a frame, 122 fps), Home dock one talk bar (D171); your feel-test pending) | 2026-11-24 |
| [v1.32](v1.32.md) | Phone app, part 2 | M7 | **part 1 done** (Settings on the phone, D175; installed; your look at it pending); **part 2 done** (Screen: screen peek, D177; installed and tried live on your phone; then F169–F175 from your try fixed: screenshots inside longer sentences, a phone's yes taken as echo, no sound with a Bluetooth headset, note bubbles, Home's switch and the swipe inside the card's corners; 1136 PC and 43 app tests); **part 3 built** (D179: offline banner, status card, quick buttons, Files, clipboard both ways, Share to Jarvis, widget and tile, an inbox under the bell instead of push alerts; 1158 PC and 78 app tests; installed, your try pending); **part 4 built** (D180: the PC's clipboard on the phone automatically, even with the app closed); the rest of v1.32 to do; D176: local speech engine removed, hands-free paused; D178: Phonon replaces Supertonic as the voice; D181: Claude is the only brain (local brain removed, Groq paused); D184: the phone's Settings regrouped under four headings (96 app tests, installed); D185: four tabs (Home, Chat, PC, Files), one dock, no menu (97 app tests, installed) | 2026-11-26 |
| [v1.34](v1.34.md) | Coding agents and Claude Desktop (moved from v2, D182; [status and handoff](../../docs/planning/coding-agents.md)) | M7 | **parts 1 and 2 built** (see: list, read, show, Claude Code in any terminal (F185); act: start jobs, prompts with your read-back, stop, close, talk mode, "it's done" spoken; tried live); **part 3 built** (the coding desk: its own Claude process and context; "waiting for you" read exactly; Agents page on the web, Agents card on the phone; 1223 PC and 91 app tests); D186: Codex reader, phone prompts counted down at free; part 4 (Claude Desktop) to do | 2026-11-26 |
| [v1.35](v1.35.md) | Work limit and a proactive Jarvis (D183, built before v1.34 part 4; [plan](../../docs/planning/work-time-and-proactive.md)) | M7 | **built** (the day watcher; the daily work limit on your Work Chrome profile with the no-cheat rule; greeting, welcome back, breaks, late nights, failures, system warnings; Settings → Day, the phone's Work and study and Speaking up; 1260 PC and 94 app tests; phone app installed; habit learning added, D186); your live try pending | 2026-11-26 |
| v1.29 | Ship it | M7 | not started | — |

v1 is complete when v1.29 is done. Then v2 starts.
