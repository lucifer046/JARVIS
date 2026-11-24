# Hearing upgrade — two ears, a referee, and Hinglish (D132)

| | |
|---|---|
| **Date** | 2026-11-21 |
| **Milestone** | M5 (not numbered: built between v1.19 and v1.20, so the later steps keep their numbers) |
| **Status** | done; measuring on your own recorded phrases still to do |
| **Plan** | [hearing-upgrade.md](../../docs/planning/hearing-upgrade.md), [BUILD-ORDER.md](../../docs/overview/BUILD-ORDER.md) → "Next, before v1.20" |

## Summary
Every push-to-talk turn is now heard by two engines: AssemblyAI streaming (as before) and Groq Whisper large-v3 on
the whole recording. A referee waits for Groq only when AssemblyAI is empty, unsure, the clip is tiny or the
language isn't English. Hindi and Hinglish are heard as words, common Hinglish commands are instant, and two
commands in one sentence run in order. Claude always answers in English.

## What was built
- **Second ear** (`stt/whisper.py`): WAV upload to Groq at key release, verbose JSON, language detected, a
  prompt with a Hinglish example (Roman letters) and the word hints (extra terms, then vocab.txt).
- **Junk filter**: silence segments, made-up subtitle endings, repetition loops, other scripts, text addressed
  to a model, the prompt read back.
- **Referee**: rules (only one heard / non-English / agree / missing words / disagree), and a small Groq model
  (`llama-3.1-8b-instant`) merges a real disagreement using only heard words (refused if it adds one).
- **Listener** (`stt/listen.py`): 0.3 s tail after key release; Groq started at release; the referee; the
  cloud stops waiting 0.25 s after Groq has words if it has none (`CloudSession.finish(enough=…)`); one
  measurement line per turn in `~/.jarvis/data/hearing.jsonl`.
- **Hinglish for the instant rules** (`brain/fastpath/hinglish.py`): Devanagari → Roman, Hinglish verbs →
  English, sentence split on aur / phir / and / then (at most 3 parts). `orchestrator.decide()` uses it only
  when every part is a rule.
- **Parts in order** (`services/conversation.py act_in_order`, `brain_turn.ACTION_STEP`): the parts of a rule
  request (and the classifier's actions) run one by one; one that asks keeps the rest for after the yes.
- **Claude**: "Always answer in English … never translate words the user asks you to send" (`agent.py`).
- **Settings**: `stt.second_engine` (on), `stt.second_timeout_s` (3.0), `stt.tail_s` (0.3), `stt.trust_above` (0.75).
- **Groq key**: copied, on your instruction, from Voisu's keyring entry into `~/.jarvis/config/secrets.env`
  (0600). Checked: Groq answers (HTTP 200).
- **Usertest** `usertests/stt.py`: the "ears:" line on every turn, `--record` (your phrases, saved to
  `~/.jarvis/data/phrases/`), `--phrases [FOLDER]` (counts empty / wrong for AssemblyAI alone vs two ears).

## Files added or changed
| File | Lines | What it does |
|---|---|---|
| `jarvis/stt/whisper.py` | 259 (new) | Groq Whisper request, junk filter, referee, merge |
| `jarvis/stt/listen.py` | 370 | tail, second ear, referee, early stop, measurement log |
| `jarvis/stt/cloud.py` | 207 | `finish(enough=…)`: stop waiting when the other ear has the words |
| `jarvis/brain/fastpath/hinglish.py` | 141 (new) | romanise, Hinglish → English commands, sentence parts |
| `jarvis/brain/orchestrator.py` | | `_hinglish_or_parts()` in `decide()` |
| `jarvis/services/conversation.py`, `brain_turn.py` | | `act_in_order`, `ACTION_STEP` in `run_later` |
| `jarvis/brain/claude/agent.py` | | always answer in English |
| `jarvis/core/config.py` | | four `stt.*` settings |
| `usertests/stt.py` | 273 | `--record`, `--phrases`, ears line |
| `tests/test_hearing.py` | new | 56 tests |
| `tests/conftest.py` | | tests never read the real keyring |
| docs | | stt.md, USER-MANUAL, FEATURES, decisions D132, hearing-upgrade.md, BUILD-ORDER |

## Decisions made
- D132 marked built. Added while building (recorded in D132): the cloud's early stop once Groq has words, the
  `stt.trust_above` setting (0.75 kept, see timings), and English "X and Y" also running as rules when every
  part is one.

## Tests
| Check | Command | Result |
|---|---|---|
| Automated | `uv run pytest` | 573 passed |
| Lint | `uv run ruff check .` | clean |
| Usertest | `python usertests/stt.py --phrases <synthetic clips>` | see below |
| Live check by you | `python usertests/stt.py --record`, then `--phrases`; and a few Hinglish commands by Super+Z | not yet run |

**Measured on synthetic clips** (Supertonic voice M2, 6 English + 5 Hindi phrases, 16 kHz; then the same with
noise at 3 dB SNR). Real engines, real network, real-time playback with the 0.3 s tail:

| Set | AssemblyAI alone (empty / wrong / right) | Two ears + referee | Median / slowest text after release |
|---|---|---|---|
| Clean (11) | 0 / 5 / 6 | 0 / 1 / 10 | 251 / 477 ms |
| Noisy (11) | 5 / 2 / 4 | 0 / 3 / 8 | 409 / 745 ms |

All five Hindi commands were wrong or empty from AssemblyAI ("hat sep kol" for "WhatsApp kholo"); Groq got them
(Roman letters, or Devanagari that the rules romanise). The remaining misses are AssemblyAI being confident and
wrong ("ghana bantgar" at 0.757, "open" for "open WhatsApp" in noise), which the fast path accepts by design.
Synthetic speech is not your voice: the numbers that decide "is it better?" come from `--record` / `--phrases`.

## Timings and resources
- Groq Whisper: 345–480 ms per clip (1.6–4.2 s of audio), measured 2026-11-21.
- Confident English turns: unchanged (80–250 ms after release; Groq is only logged).
- Unsure turns: ~380–480 ms after release. Empty cloud turns: ~620–745 ms (were ~1.8 s before the early stop).
- `trust_above` 0.8 would have caught "ghana bantgar" (0.757) but also delayed right English
  ("switch to workspace 5", 0.783): 0.75 kept; tune it from `hearing.jsonl`.

## Fixed in this step
- An empty AssemblyAI turn no longer waits 1.8 s before another engine is tried.
- Classifier actions after one that asks now wait for the yes (were run straight away).

## Fixes to earlier steps
- v1.19 (F25) — marked deferred: you don't remember what crashed; the crash-animation log line stays.

## Known issues (not fixed yet)
- Not measured on your own voice yet (run `--record` then `--phrases`).
- A confident but wrong AssemblyAI result is acted on (by design, for speed).
- Groq sometimes writes Hindi in Devanagari; fine for the rules (romanised) and for Claude, but a dictated
  WhatsApp text is sent in the script Groq wrote.
- Hands-free turns use the same listener, but their audio comes from the Tap, so they get no 0.3 s tail
  (their end is found by silence anyway).

## Later fixes
- 2026-11-21 — fixed in [v1.30](v1.30.md) — F43: free words heard below 0.80 are read back before use.
- 2026-11-21 — fixed in [v1.30](v1.30.md) — F96: Groq first, AssemblyAI second (D146); one Devanagari converter; read-back filter narrowed.
- 2026-11-21 — fixed in [v1.30](v1.30.md) — F85: a slow Groq is waited for at most 1.5 s when AssemblyAI has text.
- 2026-11-22: F123 (Hindi from Groq wins), F124 (longer wait when the cloud is unsure), F125 (spelling) — see [v1.27](v1.27.md).
- 2026-11-22: F129 (Hindi names from a Hindi-script transcript; merge model fixed) — see [v1.27](v1.27.md).
