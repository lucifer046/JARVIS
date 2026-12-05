# tts.md — Text-to-speech (voice)

Decisions: D6 Supertonic 3 only (speed + very low resource use, English output only), D7 CPU by default / GPU opt-in, D8 user-selectable male or female voice.

> **Now (D237, 2026-12-05): one voice model per computer.** `python setup.py` checks the computer
> (`jarvis/tts/engine.py`: CPU threads, RAM, AVX2, a short speed test) and installs only one: **Supertonic 3** on a
> strong CPU (below) or **Phonon 31M** on a weak one (`jarvis/tts/phonon.py`, D178's code: English only, 24 kHz,
> ~300 MB RAM, 66 MB model, about twice as fast as Supertonic at 8 steps on one or two cores). The choice is saved as
> `voice.engine` and kept; `python setup.py --voice supertonic|phonon|auto` changes it. Both files give the same
> `Voice(name, steps, speed)`; Phonon ignores steps (the UIs hide Quality) and gets Hindi in English letters
> (`services/speaking.for_voice`).

> **Supertonic (D227, 2026-12-02): the strong-CPU voice** (Phonon, D178, was the only voice 2026-11-25 to 12-02).
> `jarvis/tts/supertonic.py`: one call per clause with `lang="na"` (no language label), 8 steps by default
> (`voice.steps`: 2 fast, 4 balanced, 8 best), a fixed random seed per call, 44.1 kHz, 4 threads. Measured: ~0.58 s a
> clause at 8 steps, ~0.3 s at 4, ~500 MB RAM. Every clause first gets its spoken form (D225) and its Hinglish written
> in Devanagari (`tts/hindi.py`). Where a section below says a clause is cut into language parts, that is history.

> **As built (v1.5, D86):** `jarvis/audio/output.py` (one `sounddevice` stream kept open, 20 ms blocks, stop = empty the queue; earcons generated as tones), `jarvis/tts/supertonic.py` (model in `~/.jarvis/models/supertonic-3`, copied from Auren or downloaded at the pinned revision; 4 ONNX threads; ~0.5 s padding trimmed; peaks above 0.95 scaled down; fixed phrases in memory, everything else in a 50 MB disk cache), `jarvis/tts/streamer.py` (clauses ≤ 14 words, next clause rendered while the current plays). Measured: first clause audible in ~0.2–0.3 s, stop → silence 6–15 ms, daemon 509 MB with the model loaded. Settings: `voice.enabled`, `voice.name`, `voice.steps` (4), `voice.speed`.

## 1. Why Supertonic 3 (and what it costs you)
Evidence from your docs (doc 25): Supertonic is Auren's pick (decision 0001) over Pocket TTS and Kokoro for CPU/memory. Picovoice's controlled CPU benchmark (vendor-run; tested Supertonic **2**, you'd run **3**): peak memory 450 MB vs Kokoro 2.0 GB; core-hour ratio 0.52x vs 1.28x; first-token-to-speech 2.6 s vs 3.7 s for a *single whole-text synthesis*.
- Honest caveat: Kayra measured Kokoro **fp16 on the RTX 4060** at RTF ~0.04, which is faster than Supertonic on CPU. You chose low resource use + keeping the GPU free, which Supertonic serves better. Jarvis's *perceived* speed comes from clause streaming and a phrase cache (§3), not from the engine alone.
- Risks: English only (fine, D5); **upstream repo archived** → pin `supertonic==1.3.1` and keep a local copy of the 4 ONNX graphs (~383 MB) + the pinned model commit; no published quality metric (judge by ear).
- Escape hatch: the engine sits behind an interface (§5). Kokoro fp16 can be added later as a second backend without touching the rest. Not built now.

## 2. Voices (D8)
Supertonic ships 10 voices: **F1–F5 (female)**, **M1–M5 (male)**. Auren default is F2.
- Setting `voice.gender = female | male` and `voice.id = F1..F5 / M1..M5`; switch is hot (no restart), also by voice: "use a male voice" / "use a female voice" (handled in the local control layer, see localbrain.md).
- Defaults: female → F2 (Auren's tested default); male → pick after audition (M1–M5 haven't been compared in your docs). Ship a `jarvis-ctl voice audition` command that speaks the same sentence in all 10.
- Quality knobs (from Auren): `speed` 0.7–1.6, `steps` 2–12 (more denoise steps = better, more CPU), `volume`, `pause`. Default steps low (e.g. 4–5) for speed; "high quality" mode for long read-aloud. Tune by ear on your CPU.

## 2b. Hindi (F120, D156, D157)
Supertonic 3 speaks Hindi only from Devanagari with `lang="hi"`; Hinglish read by the English voice comes out
garbled. Replies are English (D157); only the Hindi words in them (a song or film name, a quoted WhatsApp
message) are spoken in Hindi. So (`tts/hindi.py`, in the synthesis worker thread, under a millisecond):
- the brain answers in English and writes the Hindi words it quotes in Devanagari ("Here is your song
  तू शायर है मैं तेरी शायरी"); WhatsApp summaries quote Hindi messages the same way;
- Hindi still in English letters (a rule's reply "Searched YouTube for tu shayar hai …") is made Devanagari
  from three word lists: common Hindi words, words common in song and film names, and the words the user just
  said (`whisper.HEARD`); a single song word or heard word of 4+ letters ("Saiyaara") changes on its own;
- a Hinglish reply that still arrives (a fixed reply, a quoted WhatsApp message) has its known Hindi words written
  in Devanagari for the voice only: only runs of 2+ table words with one clearly Hindi word ("hai", "karo");
  words that are also English ("to", "main") change only next to clearly Hindi ones;
- a clause is one call with no language set (D227; until D178 it was cut into language parts and glued, which made the
  voice change between words);
- the screen (captions, the saved reply, the Chat page answer) always shows English letters (`stt/whisper.roman`),
  and a search is always typed in English letters (`web.search`).
Cost of the old parts, measured (steps 4; history): an English clause is one call (~200 ms, unchanged); a mixed clause is one
call per part (~560 ms for "ठीक है, WhatsApp खोल दिया" against ~280 ms in one call), because each call has a
~180 ms fixed cost. Later clauses render while the one before plays, so only the first clause of a mixed Hindi reply
starts later. The cache key is the clause text; `CACHE_VERSION` 5 (7 now).

**Kokoro-82M tried and dropped (2026-11-23, D158):** the owner compared it by ear on the same lines (Kokoro's
Hindi voices; Kokoro alone with Hindi + English voices, switched or blended). Its Hindi was good, its English was
not, and a second voice model next to Supertonic was not wanted. Supertonic 3 stays the only voice.

## 3. Making it feel fast (where the real gain is)
| Technique | Effect | Source |
|---|---|---|
| **Clause-level first audio**: split at a comma / ~8–12 words, don't wait for sentence end | Kayra measured 6.94 s → 1.44 s to first word | Kayra `SentenceStreamer` |
| **Stream from the LLM**: feed tokens into the clause splitter while the brain is still generating | speech starts before the reply is complete | new |
| **Pipeline**: synthesize chunk n+1 while chunk n plays | no gaps | both |
| **Warm model**: load ONNX sessions at daemon start, run one dummy synth | Auren log: ready in ~0.7 s; avoids first-call cost | Auren |
| **Phrase cache**: pre-render short fixed replies ("Done.", "Opening Chrome.", "Which one?", "Okay.") per voice into RAM/disk | ~0 ms for the most common confirmations | new |
| **Don't speak what can be shown**: long lists/URLs go to screen/notification, voice says a summary | shorter audio | Auren `speakable()` rule |
| **Ack before action** for slow tasks ("On it.") from the phrase cache | covers brain latency | new |

## 4. Playback, interruption, echo
- One **persistent audio output stream in the same process as mic capture** (`sounddevice` → PipeWire), writing ~40 ms slices (Kayra pattern). Needed for instant cancel. **Correction (D58):** the AEC reference does not require in-process playback — PipeWire's echo-cancel sink supplies it for anything played through that sink, so Jarvis plays to that sink and all system audio is cancelled, not only TTS.
- **Epoch cancellation** (Kayra): interrupt = bump epoch, drain text/audio queues, abort stream, latch until next turn; nothing from before the interrupt can play. Push-to-talk press while speaking also cancels.
- **Audible-interval ledger**: record when audio was actually audible; used as second echo guard in hands-free mode (see stt.md).
- UI sync: 20 Hz clock reports current clause (captions) + loudness envelope (mascot/orb animation), as in Auren.

## 5. Exact tech stack
| Concern | Choice |
|---|---|
| Engine | `supertonic==1.3.1` (ONNX Runtime; 4 graphs: duration predictor, text encoder, flow-matching vector estimator, vocoder), 44.1 kHz |
| Runtime | `onnxruntime` CPU (`CPUExecutionProvider`); optional `onnxruntime-gpu` CUDA provider for opt-in GPU |
| Model files | fetched once via `huggingface_hub` at the **pinned commit**, stored in `~/.jarvis/models/supertonic/` and copied to a backup |
| Playback | `sounddevice` OutputStream (PortAudio → PipeWire), f32 mono, resample to device rate if needed |
| Text prep | `speakable()` normaliser (strip markdown/URLs/emoji, expand numbers/units), clause splitter |
| Threads | text queue → synth worker → audio queue → playback worker (Kayra's 3-thread decoupling), epoch counter |
| Cache | phrase cache keyed by (voice, steps, speed, text) |
| Config | TOML: `[voice] enabled, gender, id, speed, steps, volume, device=cpu|gpu` |

Interface (swap-ready):
```python
class TtsEngine(Protocol):
    voices() -> list[Voice]
    synth(text, voice, speed, steps) -> np.ndarray   # f32 mono
    sample_rate: int
```

## 6. Resource budget (target)
CPU-only, resident: Supertonic ~450 MB peak RAM (Picovoice, v2) — total daemon target well under Auren's 1.5 GB peak. VRAM use by TTS: 0 by default.

## 7. Tests / evaluation
- Time-to-first-audio from "reply text available" and from "LLM first token" on your CPU, with steps = 2/4/8.
- Subjective A/B of M1–M5 and F1–F5 for clarity on short commands.
- Interrupt latency: "stop" → silence.
- Soak: 200 turns, watch RAM growth.

## 8. Open items
- Which male voice is default (audition).
- Exact default `steps` on your CPU (measure).
- Confirm Supertonic 3 license and pinned-commit availability when downloading.

## 8b. Approved optimizations (2026-11-12, D58, D59, D67)
- **Earcons (M1):** instant T0 commands answer with a short non-speech sound (success / failure / question) instead of a spoken "Done."; speech is kept for questions, failures and results. Setting `voice.verbosity = earcon | short | full`.
- **Templated phrase cache (M1):** besides fixed phrases, pre-render slot phrases at idle ("Workspace 1–10", "Volume 0–100" in steps of 5, "Opening <installed app>") per voice; any synthesised clause also goes into an LRU cache on disk.
- **Thread cap (D59):** ONNX Runtime `intra_op_num_threads` limited (start at 4) so synthesis cannot starve capture/VAD; synthesis runs in a worker thread, never on the event loop.
- **Resume (D57):** reopen the output stream after suspend and after a default-device change.

---

## 9. Comparison — why Supertonic 3, why others fall short here (research added 2026-11-12)
Tags: **[doc]** your docs · **[vendor]** seller-run · **[web]** blog/hobbyist benchmarks (hardware often unstated) · **[judgment]** mine.

### 9.1 Why TTS matters more than it looks
After STT and the brain, TTS is where *perceived* latency is decided: if the assistant waits for a whole sentence before synthesising, a fast brain still feels slow. A preprint benchmarked 13 open-source TTS models specifically on **latency and tail latency** and calls this an under-studied gap **[web]**. A home-assistant analysis blames the *serial chain* around the LLM (capture, endpointing, tools, synthesis, playback) for slowness, not the LLM **[web]**.

### 9.2 Engines compared
| Engine | Speed evidence | Quality evidence | Memory / size | Languages | Notes |
|---|---|---|---|---|---|
| **Supertonic 3** (chosen) | one CPU test: 2-step **1.82 s** vs Kokoro (PyTorch) **5.62 s** for a 196-char passage **[web]**; Picovoice (v2): TTFS 2.6 s, 0.52× core-hour **[vendor]**; ~99M params, ~1,200 chars/s claimed **[web]** | no independent quality score found for v3 — **judge by ear** | peak ~450 MB (v2) **[vendor]**; ~383 MB model **[doc]** | sources describe it as multilingual (31 languages claimed) — irrelevant to your English-only need | upstream repo archived **[doc]** → pin + back up |
| **Kokoro-82M** | CPU ≈ 10× real-time, TTFA ≈ 749 ms **[web]**; Picovoice 3.7 s TTFS, 1.28× core-hour **[vendor]**; fp16 on RTX 4060 RTF ~0.04 **[doc]** | best naturalness among the open options (est. MOS 4.3–4.5, a site's own estimate) **[web]**; tops an open TTS arena per Picovoice's citation **[doc]** | 2.0 GB peak **[vendor]** | 9 | heavier; use fp16, never int8 **[doc]** |
| **Piper** | fastest CPU: ~32× real-time, **~208 ms warm TTFA** **[web, one benchmark, hardware unstated]**; Picovoice 1.7 s, 2.6 GB peak (different setup) **[vendor]** | est. MOS 3.8–4.0 **[web]** | 61 MB model | English-only voices | very fast, noticeably less natural |
| **Kitten TTS (nano)** | Picovoice 10.5 s TTFS **[vendor]** | est. MOS 3.2–3.5 **[web]** | 23.8 MB, Apache-2.0 | English | smallest, weakest |
| **Cloud TTS** (not chosen) | network round trip + vendor | high | none locally | many | audio text leaves PC; cost |
Benchmarks disagree by large factors (different hardware, single-call vs streaming, versions). **Only your measurement counts** → `usertests/04_tts` records first-audio ms and RTF on your CPU.

### 9.3 Why this choice fits *your* stated priorities
You asked for **faster response and very low resource usage, English only** → Supertonic is the best fit among the *higher-quality* options (lowest memory, strong CPU speed), and CPU-only keeps the RTX 4060's 8 GB for the local LLM/STT. If you later want a nicer voice, **Kokoro fp16 on GPU** is the upgrade path (it is the quality pick); if you want maximum raw speed with simpler voice, **Piper** is the speed pick. All sit behind one `TtsEngine` interface so swapping is config, not rewrite.

### 9.4 Why other assistants' voices feel slow (and the fix)
1. **Wait for the full reply, then synthesise** → Jarvis streams LLM text into a **clause splitter** (Kayra: 6.94 s → 1.44 s to first word **[doc]**).
2. **Cold model on first request** → warm at boot (≈0.7 s **[doc]**).
3. **Everything is synthesised fresh** → **phrase cache** for acks/confirmations (~tens of ms).
4. **Playback by spawning a process** (Auren `pw-cat`) can't be cancelled atomically or used as an echo reference → one in-process stream with epoch cancellation **[doc]**.
5. **Quality knob ignored** → `steps` 2–12 (Supertonic) lets you trade naturalness for speed per context.

### 9.5 Best practice checklist
Clause-level streaming · warm model · phrase cache · pinned model + backup · audition all 10 voices · measure RTF/first-audio on your CPU · never block the audio thread · keep reply text short and put long answers on screen.

### 9.6 Sources
[Picovoice on-device TTS benchmark](https://picovoice.ai/blog/on-device-tts/) · [Supertonic 3 overview](https://mer.vin/2026/06/supertonic-3-99m-on-device-tts-with-onnx-31-languages-and-1200-chars-sec/) · [Kokoro vs Supertonic 3 on CPU](https://bittide.aicompass.dev/article/213f0a6c-be96-402b-8672-c2d9d3cb6029) · [Kokoro vs Piper vs Kitten browser benchmark](https://offlinetts.pages.dev/blog/browser-tts-showdown-kokoro-piper-kitten/) · [TTS bench (Piper CPU)](https://5uck1ess.github.io/tts-bench/mac-default/speed.html) · [TTS/STT landscape H1 2026](https://offlinetts.com/blog/tts-stt-landscape-h1-2026/) · [Preprint: open-source TTS latency](https://www.preprints.org/manuscript/202508.0654) · [Why home voice assistants feel slow](https://shop.zimaspace.com/blogs/tech-ai-hub/home-voice-assistant-slow-when-llm-fast)
