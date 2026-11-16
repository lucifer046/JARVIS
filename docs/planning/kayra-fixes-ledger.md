# kayra-fixes-ledger.md — V19–V22 fixes and open bugs, carried into Jarvis

You reported: **some V19–V22 fixes worked, some bugs still happen.** Kayra's own docs say all of V19–V22 were never verified live (BUGS.md V1) and the unit tests don't prove behaviour on real sites. So nothing below is treated as "working" until you tick it. Tick column = **your live result**: ✅ works · ❌ still broken · — not tried.

How Jarvis uses this file: (1) each fix becomes a **regression test** (the exact utterance + expected action), (2) each still-broken item maps to the design change that removes its cause, (3) M0 includes this checklist as the baseline you run on Kayra today, so we know what Jarvis must beat.

## 1. V19 — hearing names on screen (speech)
| Fix | Kayra mechanism | Jarvis equivalent | Test utterance | Tick |
|---|---|---|---|---|
| `en-IN` recognition language | `.env INPUT_LANGUAGE` | D5; engine locale config; **bake-off on your own voice** decides engine | — | |
| On-screen names as vocabulary (WhatsApp chats, Docs/Sheets/Drive titles, active-tab buttons) | `screen_vocabulary.names()`, 0.35 s, local | feeds STT **keyterms before recognition** (stt.md L2) + repair after (L4); extended with window titles, profiles, apps, contacts | "open make her sharma iikt chat" → Rekha Verma IIKT | |
| Repair misheard NAME SLOT to the single on-screen name it sounds like | `transcript_repair` rule 2a (`sounds_like`) | stt.md L4 + confidence gate L5 | "click sand button" → Send (still asks to send) | |
| Prefer recogniser's own 2nd reading that matches screen | rule 1 | phonetic match against the vocabulary (D54); N-best only if the engine returns alternatives | "open safe house" | |
| Known limits: names scrolled off-screen not corrected; two equal fits left alone; different first letter never corrected | | Jarvis adds **recent/known names memory** (aliases from "which one?" answers) and asks instead of guessing | "open general punchayat" | |

## 2. V20 — audit-log fixes L1–L8
| ID | Bug → fix in Kayra | Jarvis prevention | Tick |
|---|---|---|---|
| L1 | "Chrome isn't connected" when Chrome merely closed → start Chrome (`_wake_chrome`, 12 s) | PRECHECK stage: closed browser is started **in the profile that has control**; named failure otherwise | |
| L2 | "send it" became a chat called "(contact)" → `message.send_draft` (asks, re-checks) | placeholder guard in the parser + `send_draft` as typed action; model can't propose it | |
| L3 | failed WhatsApp open ran twice; search not usable first time → retry inside request; identical command runs once | one-command-once per request; wait-for-condition inside the page (`chat.search`) | |
| L4 | "core team" offered chats sharing only "team"; "P.R." not matched → `semantic_match.GENERIC` | ported (`local/semantic_match.py`) | |
| L5 | model token with two commands → `split_compound` | ported; schema forbids compound tokens | |
| L6 | "close Google Drive"/WhatsApp as tab/group → close the tab | app.close site-tab rule ported (asks above 3) | |
| L7 | Workspace file search: wrong kind, 24 s, lost results → read screen list first, ≤2 loads in a new tab, year ranges, "first result" after failed open stops | Drive/Docs/Sheets skills with postconditions; failed open stops dependents; benchmark case | |
| L8 | steps after `open_url` waited with fixed sleeps → wait for tab to show the site | readiness waits only; **no fixed sleeps** (AST-asserted) | |

## 3. V21 — L9
"open images in Google Drive" → Drive (`type:folder` for folders); "open folder … group" → the group; bare "open folder" → home folder; "Google Chat" site; stray "click share" after share dropped (`merge_share_steps`); "yes yes / yes go ahead / okay sure do it" count as yes; "yes, delete it"/"delete it" answer the pending question; "open the latest email" doesn't wait for full Gmail load (15 s budget). → all ported as rules + tests. Tick: ____

## 4. V22 — L10.1–L10.7
| Fix | Jarvis | Tick |
|---|---|---|
| "open email/Gmail/inbox" = inbox + unread count (not open+read latest) | rule `email_words` | |
| "open the latest email" opens, says sender; "…and read it"/"read my latest email" reads | rule | |
| extension only in Work profile; closed Chrome starts in that profile; otherwise names the profile | **multi-profile registry** (B3) + open-in-right-profile (B1) | |
| "close all tabs" = every tab (asks above 3, pinned stay) not tabs named "all"; "close all other tabs" | rule | |
| "close (app name)" template never executed | `is_placeholder` guard on every action | |
| "close Google Docs" ≠ Sheets (site PATH match) | ported | |
| "search for X" in Sheets/Docs/Drive = that page's search; "email from IIKT BS meet up team" spacing/order-free + Gmail search | ported | |

## 5. Still-open Kayra bugs → Jarvis design response
| Bug | Cause (from BUGS.md) | Jarvis response | Tick (still happens?) |
|---|---|---|---|
| B1 high Gmail opens in wrong profile when extension disconnected | fallback `xdg-open` → default profile | PRECHECK + open in profile with control, else say "can open but not control" | |
| B2 high "work space 5" read as profile/scene | recogniser splits "workspace"; profile shapes before workspace rules | workspace pattern first; scene only on its own words | |
| B3 high extension in ONE profile | single-client bridge | per-profile registry, both backends (browser.md) | |
| B4 medium "close Chrome" with two windows asks forever | answer not one of listed titles | name by profile, accept "both/all/the Gmail one"; repeat = both (CONFIRM if in call) | |
| B5 medium extension disconnects mid-session | unknown (MV3 worker vs window closed) | Native Messaging port keeps the MV3 worker alive (D60); heartbeat 20 s, reconnect, treated as dead after suspend until heartbeat returns (D57); **log connect/disconnect with profile**, show in doctor/UI | |
| B6 medium misheard short words become targets ("on", "well") | no minimum | 1–2 char/stop-word targets never names; profile names join vocabulary | |
| B7 low garbled Gmail sender | no screen names for Gmail rows | Gmail row senders → vocabulary; Gmail search fallback | |
| B8 low "lunch open lunch" ran 4× | unknown, maybe pre-V20 | one-command-once; heard-text logging to diagnose | |
| B9 low what was said isn't logged | `KAYRA_LOG_FILE` off | default-on redacted heard-text + tokens log | |
| Screen share stuck (your report) | see screen-share.md H1–H7 | state machine + vision fallback + trace | |
| "open first result" not opened (your report) | one-shot macro, no recovery | `page.results` then L2 tree agent then L3, step budget | |

## 6. Baseline procedure (M0, ~30 min)
Run each utterance above on Kayra today with `KAYRA_LOG_FILE=True`, tick the column, save the audit log. That list becomes (a) the **personal benchmark** seed (browser.md §8) and (b) the Jarvis acceptance suite. Tell me the ❌ ones and I'll move them to the top of the build order.
