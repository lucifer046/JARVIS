# backlog-ideas.md — Ease-of-use ideas, ranked and placed in the build

Decision D33: the **Top 6** are adopted into the milestones now. Everything else is a ranked backlog; pull items in only when the core is stable (Kayra's lesson: sprawl hurts). Effort: S = 1–2 days, M = ~1 week, L = a milestone.

## A. Adopted now (Top 6)
| # | Idea | What it is | Effort | Milestone | Touches |
|---|---|---|---|---|---|
| 1 | **"Why did you do that?" / "That was wrong"** | Voice command shows the last turn: heard text, engine+confidence, tier chosen, action, why. "That was wrong" saves it as a regression case + correction | S | M2 | audit log, heard-text log, ledger |
| 2 | **Heard-text correction** | "No, I said Rekha" fixes this turn and writes to `corrections` (learning.db), which feeds keyterms/repair | S | M1/M3 | stt.md L2/L4, data-and-persistence |
| 3 | **Dry-run preview for risky multi-step plans** | Planner speaks/shows the steps before "organize my downloads", "get me ready for the presentation" | M | M6 | planner, safety |
| 4 | **`jarvis first-run` wizard** | doctor → mic test → 10-sentence accent calibration (seeds keyterms + STT bake-off) → voice choice → safety level → import from Kayra | M | M0/M7 | ops, stt, data |
| 5 | **Live timeline panel** | Overlay shows per-turn stage timings and which tier ran | S | M1/M7 | ui, timing log |
| 6 | **Text command bar** | Hotkey opens a bar that takes the same input as voice (quiet places, no-mic testing) | S | M1 | ipc, ui |

## B. Ranked backlog (pull in after M8, in this order unless you say otherwise)
**Voice & conversation:** ~~follow-ups/pronouns~~ (promoted to M2, D65) · "say it again / shorter / read the rest" S · quiet mode (captions only) S · speak-speed by context S · interruptible long answers with "continue" M.
**Accuracy & trust:** confidence indicator on overlay S · "show me what you'd click" (draw target box, 1 s abort window) M · per-skill health score + warn when a site changed M · startup self-test (mic, bridge, local model, Claude login) S.
**Automation:** teach-by-demonstration ("watch me") M–L · plain-language routines ("every weekday at 8 …") M · context scenes (monitor/Meet detected → offer scene) M · clipboard/selection actions (summarise/translate/explain error/reply in my tone) M · per-profile/per-site rules S · notification triage M.
**Study/personal:** study mode (explain stepwise, write solutions to markdown, indexed in memory) M · screen Q&A with highlighted region M · "note this" capture S.
**Dev ease:** ~~`jarvis replay <turn-id>`~~ (promoted to M2, D65) · recorded "fake worlds" (Hyprland/AX/share-state snapshots for unit tests) M · per-component feature flags S · `jarvis where` S.
**Safety/privacy:** panic command ("stop everything": cancel all, mute, stop brain) S · private-mode toggle (local STT+brain, no screen to cloud, visible indicator) S · "what did you do today" S.
**Deliberately held back:** multiple wake words/personas beyond the simple persona setting, voice cloning, fully local agent loops with small models, Windows/mobile (mobile: [remote-control-future](remote-control-future.md)).

## C. Added from the Jarvis review ([jarvis-features](jarvis-features.md))
Persona system S · status report + HUD readout M · evening wrap-up S · background **task manager** (list/progress/cancel) M · defensive **security check** M · "plan my week / compare options" via Sonnet S · HUD overlay mode M · (later) Home Assistant/MQTT tools, local presence/face recognition (opt-in).

## D. Where each lands (milestone view)
M0: first-run wizard (skeleton), harness · M1: command bar, correction capture, timeline panel · M2: "why did you do that", panic command, private-mode toggle · M3: dry-run preview groundwork, persona · M5: skill health score · M6: preview for plans, task manager, status report, security check, evening wrap-up, gesture (archive) · M7: HUD overlay, wizard completion · after M8: Home integration, presence, remote control.

## E. Approved 2026-11-12 (D49, D65, D67) — all free, placed in milestones
| Feature | What it is | Effort | Milestone |
|---|---|---|---|
| Earcons | sound instead of spoken "Done." for instant commands | S | M1 |
| Templated phrase cache | "Workspace 1–10", "Volume 0–100" pre-rendered at idle | S | M1 |
| Mic health check | level / clipping / noise warning in `doctor`, wizard and overlay | S | M1 |
| Follow-ups / pronouns | "close it", "same for the other one" from the last resolved target | M | M2 |
| `jarvis replay` | re-run a saved turn dry | M | M2 |
| Learned fast path | repeated sentence → verified action becomes a T0 rule | M | M2 |
| Dictation mode | "type what I say" into any app | S | M2 |
| Follow-up window | mic stays open 5–8 s after a reply (hands-free) | S | M4 |
| Speaker verification | only your voice triggers actions in hands-free | M | M4 |
| Google API read lane | unread count, calendar, briefing without a browser tab | M | M5 |
| Local notes search | FTS index of your documents and PDFs | M | M6 |
| Study tools | "quiz me on this PDF", deadline tracker (events with expiry in memory) | M | M6 |
| KDE Connect phone link | phone notifications, clipboard, find my phone | S | M6 |
| Phone push | "task done" to your phone via ntfy or a Telegram bot (title only, no content) | S | M6 |
**Marked for later, not scheduled (D45):** power-aware local model (battery → unload after idle, classify in the cloud).
