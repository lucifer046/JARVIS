# Voice trial: Phonon for a few days, Supertonic 3 again if needed (plan, 2026-11-25)

The owner (2026-11-25): "I am using Phonon for some days, the next 4-5 days, let's see how it is working. Then we'll
jump to Supertonic again if needed." This page holds everything needed for that decision and, if it goes back, the
exact steps, so the switch is quick.

**Status:** Phonon 31M is Jarvis's voice since 2026-11-25 (D178). **Check-in: around 2026-11-30.**
**Decided 2026-12-02 (the owner): back to Supertonic 3** (Hindi words said badly, English sometimes garbled: F285, F286).
**Closed 2026-12-02 (D227):** switched, with §4.1 (one call per clause, with no language set: the owner picked sample
C), §4.2 (8 steps) and §4.3 (a fixed seed) kept.
**2026-12-05 (D237):** Phonon is back as the voice of weak computers only; `python setup.py` checks the CPU and
installs one of the two (see tts.md).

## 1. Why there is a choice

| | Phonon 31M (now) | Supertonic 3 (before) |
|---|---|---|
| Hindi | **none**: English only; Hindi words are read with English pronunciation | **yes**: the owner found its Hindi good |
| Steadiness | not judged yet (this trial) | the voice **changed from word to word**; sometimes repeated or skipped words |
| Speed (Ryzen 9, 4 threads) | a clause in 0.2-0.9 s (~6 % of real time) | 0.3-1.6 s at 4 steps |
| RAM | ~210 MB | ~490 MB |
| Model on disk | 65 MB | 383 MB |
| Voices | 10 slots (Imogen … Preston) | 10 (F1-F5, M1-M5) |
| Upstream | maintained (gradium, Apache-2.0 weights) | **archived 2026-07-23**: no Supertonic 4, no fixes coming; v3 is the last open model |

Other engines were tried and dropped the same day: Kokoro (2026-11-23, English worse), NVIDIA Magpie 357M on the
RTX 4060 (0.4-0.5x real time, ~6x slower than Phonon on the CPU, 2.75 GB of GPU memory). Translating Hindi to English
before speaking was considered and skipped (the owner: not if anything gets worse than today).

## 2. What to watch during the trial

- **Steadiness:** does Phonon's voice stay the same across a long answer (no change in tone or speaker)?
- **Mistakes:** repeated, skipped or invented words; odd pauses between clauses.
- **Hindi:** how bad are WhatsApp messages, song names and "Did you say …?" in Hindi? This is the main reason to go back.
- **Speed and feel:** first words after a question; long answers.
- Note any bad line with the time it happened: `~/.jarvis/logs/jarvis.log` has each spoken clause's timing (`[jarvis.tts]`).

## 3. Why Supertonic's voice changed from word to word (likely Jarvis's own doing)

Read from the old code (`tts/supertonic.py` `_render`, `tts/hindi.py`, F120/F126):
1. **A mixed sentence was cut into language pieces, each recorded separately.** "ठीक है, WhatsApp खोल दिया" was three
   Supertonic calls (hi / en / hi) glued with 40 ms gaps (`JOIN_GAP_S`). Each call has its own pitch and tone, so the
   voice audibly changed between words. This matches what the owner heard.
2. **Low quality setting:** `voice.steps` was 4 ("Balanced"). More steps is usually steadier.
3. **Every clause is its own call** (`tts/streamer.py`, kept for fast first words), so long answers vary a little per clause.
4. The model's own faults (repeats/skips) are separate; v3 claims fewer of them than v2.

## 4. If Supertonic comes back: the fixes to try first

Test these in a throwaway folder before touching Jarvis (old way vs fixed way, same Hinglish sentences, by ear):
1. **One call per clause, even when it mixes Hindi and English.** Write the Hindi words in Devanagari (`hindi.for_speech`
   still does that) and render the whole clause once with `lang="hi"` (and try `lang="en"`). Check that English words
   in a Hindi-mode call are still clear. If they are, drop `hindi.pieces()` and the glue: this is the main fix.
2. **8 steps** instead of 4 (costs speed: measure it; expected ~0.5-1.5 s a clause).
3. **A fixed random seed** for every call, if `TTS.synthesize` takes one (check the installed `supertonic` package),
   so the same voice doesn't drift between clauses.
4. Keep clause streaming (fast first words), but check whether two-clause chunks sound steadier.

## 5. If Supertonic comes back: how to switch (step by step)

The last commit with Supertonic is **b745837**; Phonon (D178) came in with **2eeb239** (2026-11-25, which also holds
other work, so don't revert the whole commit). `git show b745837:<path>` gives each old file.

1. **Restore the files:** `jarvis/tts/supertonic.py` and `jarvis/tts/hindi.py` from b745837. Bump `CACHE_VERSION`
   (Phonon used 6; use 7) so no Phonon clip is ever replayed. Apply the fixes from §4 that worked.
2. **Dependencies (`pyproject.toml`, eval group):** add `supertonic>=1.3.1`; remove `ptts`; **keep**
   `huggingface-hub` and `onnxruntime` (memory search needs them). `uv lock && uv sync`.
3. **Model:** `supertonic.ensure_model()` downloads `supertone-oss-archive/supertonic-3` at revision
   `aafc6e32416a594460b32413efc49d7fe4ce6d46` (~380 MB) into `~/.jarvis/models/supertonic-3`, or copies Auren's copy
   (`~/.local/share/auren/models/supertonic-3`) if it is there. Then delete `~/.jarvis/models/phonon-31m-en` and
   `~/.jarvis/cache/tts`.
4. **Code that D178 changed, to put back** (compare with b745837):
   - `jarvis/tts/streamer.py`: import `Voice` from `jarvis.tts.supertonic`.
   - `jarvis/services/speaking.py`: `load_voice` makes `Voice(name, steps, speed)`; give the voice the original text
     again (not `shown(text)`), and bring back `_learn_hindi()` before each reply.
   - `jarvis/stt/whisper.py`: `HEARD`, `HEARD_MAX`, `remember_hindi()` and its three calls (F126: Hindi words the
     user said, so a reply quoting them is spoken in Hindi).
   - `jarvis/audio/output.py` `RATE` and `jarvis/audio/network.py` `PC_RATE`: back to 44100 (Supertonic's rate).
   - `jarvis/core/config.py`: `voice.steps` (default 4, or 8 if §4.2 wins); speed range back to 0.8-1.4.
   - `jarvis/ipc/settings_schema.py`, `jarvis/ipc/commands.py`: import `VOICES` from `tts.supertonic`, the
     `voice.steps` row, speed max 1.4; `voice_names` can stay (map each slot to its own name, e.g. "Female 1").
   - Quality control (Fast / Balanced / Best) back in `ui/web/src/pages/Settings.vue`,
     `mobile/lib/settings_pages.dart`, `ui/quickshell/PageVoice.qml` and `Panel.qml` (`qualities`, page rows).
   - `eval/engines.py`, `eval/run.py` (fetch, tts timing, synthetic clips), `usertests/tts.py` (`--steps`),
     `usertests/handsfree.py` (44.1 kHz resample).
   - Tests: `tests/test_tts.py` (Hindi-voice tests), `tests/test_hearing.py` (`HEARD`), `tests/conftest.py`
     (clearing `HEARD` / `hindi.LEARNED`), `tests/test_phone.py` (44.1 kHz), `mobile/test/settings_test.dart`.
5. **Record it:** a new decision (replaces D178; says which §4 fixes were kept), update `docs/subsystems/tts.md`,
   FEATURES, USER-MANUAL, README diagram, the current step's update log, and the voice memory note.
6. **Check:** `uv run pytest`, `uv run ruff check .`, `flutter analyze` + `flutter test`, `npm run build` in `ui/web`,
   `python usertests/tts.py --all-voices`, then `python run.py restart` and rebuild the phone app.

## 6. If Phonon stays

Mark this plan closed in this file and in the update log. The open item from D178 remains: Phonon can start sound
~30-80 ms into a clause (it streams), but Jarvis still renders a clause whole before playing it.

Sources (research 2026-11-25): [Supertonic repository, archived](https://github.com/supertone-inc/supertonic),
[Supertone: introducing Supertonic 3](https://www.supertone.ai/en/work/faster-and-more-accurate-across-31-languages----introducing-supertonic-3).
