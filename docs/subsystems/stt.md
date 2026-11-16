# stt.md — Speech-to-text (ears)

Decisions this doc implements: D2 (push-to-talk + hands-free), D3 (accuracy first), D4 (cloud primary, local fallback), D5 (English, Indian accent).

> **As built (v1.6, D87):** `jarvis/audio/capture.py` (mic + WAV stand-in + mic health), `jarvis/stt/cloud.py` (AssemblyAI v3 session: open at key-down, ForceEndpoint at key-up, clean close in the background), `jarvis/stt/local.py` (Parakeet, lazy load ~2 s / ~1 GB, unload after 10 min idle), `jarvis/stt/repair.py` (`~/.jarvis/config/vocab.txt` → keyterms; sound-alike repair with Kayra's rules), `jarvis/stt/listen.py` (one push-to-talk turn, cloud → local fallback, `Heard` with engine/confidence/repairs/timings, logged every turn). Measured on recordings: final text **~0.18 s after key release** (cloud), 0.14 s (local, model loaded); mic opens in ~100 ms. Settings: `stt.engine` (auto | cloud | local), `stt.final_timeout_s`.

## 1. Why Kayra mishears (root causes, from your own docs)
1. **Chrome owns the mic.** Kayra's STT is the Web Speech API inside headless Chrome driven by Selenium. Python never sees the audio, so it cannot re-run, log, replay or compare it. "I said X, it recorded Y" can't even be diagnosed (BUGS B9: what was said is not logged).
2. **No vocabulary biasing.** The Web Speech API can't be told your app/contact/chat names. Kayra patches this *after* recognition (`transcript_repair.py`, 826 lines, N-best re-rank) which is why B2 ("work space" → profile), B6 ("well" → "Work", "on" as a chat name), B7 (garbled sender) still happen.
3. **Splitting words** like "workspace" → "work space" is a property of that recogniser.
4. **Endpointing guesses** inside a web page (clipped words fixed by `flushUtterance`).

Auren avoids most of this with push-to-talk + a streaming model with `keyterms_prompt` (up to 100 terms built from your apps, bookmarks, projects). Its final text arrives ~0.3–0.8 s after key release.

## 2. Accuracy strategy: five layers (each independently testable)
| Layer | What | From |
|---|---|---|
| L1 Capture | Own PipeWire capture, 16 kHz mono PCM, **raw audio kept in a ring buffer + optional on-disk debug clips** | new (fixes B9, enables everything below) |
| L2 Bias before recognition | `keyterms` list auto-built from: installed apps, open windows, bookmarks, projects, contacts/chat names seen on screen, Chrome profiles, command words | Auren `vocab.py` + Kayra `screen_vocabulary.py` |
| L3 Fallback recogniser | Cloud streaming (primary); local **CPU** model only when the cloud is unavailable (D43). Running both on the same audio is an **eval-harness check only**, not a runtime step (D44) | new |
| L4 Conservative repair | **Phonetic match of low-confidence words against the live vocabulary** (D54; N-best is used only if the engine returns alternatives — cloud streaming likely does not, verify); **never a replacement dictionary**; only committed utterances can trigger controls | Kayra `transcript_repair.py` principles |
| L5 Confidence gate | Low confidence on a *target name* (app, chat, file, profile) → ask "Did you mean X?" instead of acting. Short/stop-word targets ("on", "it", "well") are never names | Kayra B6 fix idea + Auren confirm pattern |

Also: the LLM brain sees the vocabulary snapshot and is told to map misheard words to names on screen (Auren does this in its prompt).

## 3. Pipeline
```
PipeWire mic ──► capture (sounddevice / pw-record, 16k mono, 20–50 ms frames)
            ──► AEC (PipeWire webrtc echo-cancel, reference = our own TTS sink)   [hands-free only]
            ──► Silero VAD
            ──► wake word (openWakeWord)                                          [hands-free only]
            ──► endpointer (Kayra endpointing.py logic + turn signal)             [hands-free only]
            ──► STT router ──► cloud streaming (primary)
                           └─► local CPU model (fallback only)
            ──► vocabulary bias (pre) + repair (post) + confidence gate
            ──► committed utterance ──► control words / fast path / brain
```
### Push-to-talk mode (default, most accurate)
- Hyprland keybind (e.g. Super+A) → `jarvis-ctl talk` → daemon starts capture + opens cloud stream; second press = release → **ForceEndpoint** → final text. Pauses never end the turn; the key does (Auren design, `min/max_turn_silence = 10000`).
- No wake word, no echo problem, no false triggers. Audio leaves the machine only while the key is held.

### Hands-free mode
> **As built (v1.16, D98):** `audio/handsfree.py` (Silero VAD + sherpa keyword spotter for "Jarvis" / "Hey Jarvis" — no training — restarted at every speech onset with a 0.4 s pre-roll, because one endless stream caught only 22/40; Endpointer 0.7 s silence / 4 s nothing said / 15 s max; Tap), `audio/devices.py` (headphones vs speakers, PipeWire echo canceller as the default sink+source while on — only on speakers — restored on stop, shutdown and after a crash; `pactl subscribe` and logind watchers), `services/handsfree.py` (the always-open mic while on, wake → command through the normal cloud STT, barge-in "stop"/"Jarvis" only silences, echo ledger 15 s / 60 % word overlap, Bluetooth mic refused, device changes, sleep/wake). Off by default; "hands free" / "push to talk" (or Settings, the rail, `ctl handsfree on|off`). Measured on the 10 TTS voices: 38/40 wakes, 0/60 false wakes, ~1.7 ms CPU per 50 ms chunk; your own voice is still to be measured (`usertests/handsfree.py --live`). openWakeWord was not needed.
- Wake word → listen → endpoint by VAD silence + recogniser-quiet (two signals, Kayra: fast endpoint ~420 ms for short commands, grace for uncommitted words).
- **Echo**: because capture and playback now live in one process/PipeWire graph, use real AEC with TTS as reference; keep Kayra's audible-interval timestamp ledger as second guard.
- **Barge-in**: "stop/wait/hold" on interim results, needs *sustained* voice, back-channels ignored; **barge-in may only silence playback, never trigger shutdown or actions** (Kayra rule).
- Fallback rule: if AEC isn't available on the current device → hands-free disabled, push-to-talk only.

## 4. Exact tech stack
| Concern | Choice | Notes |
|---|---|---|
| Language | Python 3.13 (uv) | same as Auren |
| Audio capture | PipeWire via `sounddevice` (PortAudio) or `pw-record` | Auren used `pw-record`; decide at prototype |
| AEC | PipeWire `libpipewire-module-echo-cancel` (WebRTC) | **verify on this machine** |
| VAD | **Silero VAD** (ONNX, MIT) | replaces in-page RMS VAD |
| Wake word | ~~openWakeWord~~ → **sherpa-onnx keyword spotter** (D43, built v1.16: phrases as text, no training) | measured 38/40, 0 false on TTS voices; your voice: `usertests/handsfree.py --live` |
| Cloud STT (primary) | **AssemblyAI Universal streaming v3** (`wss://streaming.assemblyai.com/v3/ws`) with `keyterms_prompt` | Auren's proven path; ≈$0.15/h + keyterms (vendor price, verify) |
| Cloud STT (candidate B) | **Deepgram Nova-3 / Flux** with keyterms | evaluate in bake-off; Flux has built-in end-of-turn |
| Local STT (fallback, candidate 1) | NVIDIA **Parakeet TDT 0.6B v3**, ONNX on **CPU** via `sherpa-onnx` (D43) | English; vendor table shows strong Indian-English score; **test first** (see §9) |
| Local STT (bake-off reference only, not shipped in the daemon — D43) | **faster-whisper** (CTranslate2) `large-v3-turbo` or `distil-large-v3` on RTX 4060 (CUDA, fp16), **only after VAD**, with `condition_on_previous_text=False` + silence-hallucination guard | batch per utterance; **one study shows 19 % WER / repetition loops on Indian-accented speech** — decided by bake-off |
| Local STT (candidate 3) | **Moonshine v2** | streaming, English-centric; licence unclear |
| Transport to cloud | `websockets` | already in Auren |
| Secrets | `secret-tool` keyring / `secrets.env` 0600 | Auren pattern |
| Config | TOML (`tomlkit`) | Auren pattern |

## 5. Interface (so engines are swappable)
```python
class SttEngine(Protocol):
    async def start(self, vocab: list[str]) -> None
    async def feed(self, pcm: bytes) -> None          # 16k mono s16
    async def finalize(self) -> Transcript            # words, per-word confidence, alternatives
    def abort(self) -> None
@dataclass Transcript: text, words[(w, conf, start, end)], alternatives[], engine, latency_ms
```
Router policy: cloud first; if no network / key error / timeout > N s → local. Running both engines on the same audio is an eval-harness check only (D44). Failure kinds reuse Kayra's `provider_router` vocabulary (RATE_LIMITED, AUTH_FAILURE, NETWORK_FAILURE, TIMEOUT…) with cooldowns, one retry authority.

## 6. Evaluation harness (build FIRST — your accuracy concern is the whole point)
Record ~100–150 utterances in **your** voice/accent: short commands ("workspace 5", "open email"), app/contact/chat names, long requests, noisy room, music playing, "stop" during TTS. Keep the WAVs + reference text. For each engine measure: command accuracy, **entity (name) accuracy**, time-to-final, false-trigger rate (hands-free). Candidates: AssemblyAI (with/without keyterms), Deepgram Nova-3, faster-whisper large-v3-turbo, Parakeet, Moonshine. **Pick the primary from these results**, not from vendor claims. No public Indian-English benchmark was found in your research docs; this is unverified.

## 7. Failure handling & logging
- Per-turn timings: capture→final, final→brain. Log text heard + engine + confidence (redacted like Kayra audit log). Keep last N audio clips locally (setting; off = privacy).
- Low-confidence/short-target → clarify question, never guess.
- Control words (stop listening, shutdown) match only on **committed whole utterances**.

## 8. Open items
- Confirm wake-word engine and "Jarvis" custom model quality (not researched).
- Confirm PipeWire echo-cancel works with chosen audio sink.
- Bake-off result decides cloud vendor and local model.
- Hinglish explicitly out of scope (D5).

## 8b. Approved optimizations (2026-11-12, D43–D44, D47, D50, D54, D57–D58, D67)
Where these differ from the sections above, these win.
| Item | Change | Verify in M0 |
|---|---|---|
| **CPU-only speech (D43)** | One runtime, `sherpa-onnx`, covers Silero VAD, the wake-word keyword spotter and the local STT fallback (Parakeet TDT 0.6B v3). No PyTorch, NeMo or CUDA Whisper in the daemon; the GPU is left to the local LLM. The fallback model is loaded only when the cloud is down and unloaded after idle | Parakeet v3 export availability in `sherpa-onnx`, its speed and RAM on the Ryzen 9, accuracy on your recordings |
| **Wake word (D43)** | Add `sherpa-onnx` open-vocabulary keyword spotting to the bake-off: the keyword is given as text, so "Jarvis" needs no training run. openWakeWord stays the comparison | false accepts per hour on your own non-wake audio |
| **No runtime cross-check (D44)** | Cloud and local engines are compared only in `stt_compare`/`stt_bakeoff` | — |
| **Phonetic repair (D54)** | Low-confidence words are matched by sound against the vocabulary (e.g. double metaphone + edit distance); a single clear match repairs, anything else asks | whether the cloud engine returns alternatives at all |
| **Keyterm ranking (D54)** | The ≤100 terms are filled in this order: names in the focused app/tab, entries in the `corrections` table, recently used names, then the rest. List is built at key-down, when the focused window is known | — |
| **Warm on key-down (D47)** | Key press opens the STT socket and starts the Claude process if it is not alive; a ~300 ms pre-roll ring buffer is sent first so the first word is never clipped | first-word clipping rate |
| **Speculative classify (D50)** | T1a runs on the latest partial transcript; if the final text is identical the result is ready at key release (about −0.4 s). Nothing executes before the final | hit rate of partial = final |
| **Hold-to-talk** | Hyprland press and release binds give true hold-to-talk; tap-to-toggle stays as a setting | — |
| **AEC (D58)** | Capture from PipeWire's echo-cancel source and play to its sink; PipeWire supplies the reference, so music and video are cancelled too, not only TTS. `libspa-aec-webrtc.so` is present on this machine. Skipped when output is headphones | cancellation quality on laptop speakers |
| **Audio devices (D57)** | Follow default-device changes (headset plug/unplug) by reopening streams; never pick a Bluetooth mic unless set explicitly, because opening it drops the headset to call-quality audio | — |
| **Suspend/resume (D57)** | On logind resume: close and reopen the STT socket and capture stream before accepting a turn | — |
| **Speaker verification (D67, M4)** *(built v1.17, D99: NeMo TitaNet small via sherpa-onnx, `python run.py enrol` (6 sentences; only the average vector is saved, 0600), bands you ≥ 0.55 / other ≤ 0.40 / unsure between or < 0.6 s; other and unsure = "guest")* | Small CPU speaker-embedding model, enrolled once; in hands-free, speech that is not your voice cannot trigger actions | false reject rate on your voice |
| **Mic health (D67, M1)** | `doctor` and the wizard measure level, clipping and noise floor and say so plainly ("your mic is too quiet") | — |
| **Dictation mode (D67, M2)** | "Start dictation" streams final segments into the focused app (`wtype`/clipboard) until "stop dictation"; formatted turns on, routing off | — |
| **Follow-up window (D67, M4)** *(built v1.17: `handsfree.follow_up_s` = 6, opened once Jarvis's voice has finished; speech opens a command, silence closes it; overlay countdown)* | In hands-free the mic stays open 5–8 s after a reply so a follow-up needs no wake word; closes on silence | — |
**As built (v1.13, D95):** dictation is formatted locally (spoken punctuation → marks, capitals after a sentence end), not by the engine, so no formatted turns are requested. For commands, route on the unformatted final (faster); request formatted text only for dictation and chat (verify the engine's option name).

---

## 9. Comparison — why these choices, why others fail (research added 2026-11-12)
Tags: **[doc]** your docs · **[vendor]** run by the seller · **[web]** independent-but-small or secondary · **[judgment]** mine.

### 9.1 Why accuracy is the hard part for *you*
Headline STT scores come from clean, mostly US-English test sets. Your case is the hardest combination: **Indian accent + proper names (contacts, chats, files) + room noise + short commands.** Evidence:
- An independent study on Common Voice Indian-accented English reports **Whisper large-v3 at 19.0 % WER with a 9.62 % insertion rate**, blamed on repetition loops; Indian and African accents were hardest for every model tested (small sample, n=511) **[web]** — see the non-native-English study in the sources.
- AssemblyAI's own benchmark lists **Parakeet TDT 0.6B v3 = 6.9 and Deepgram Nova-3 = 8.2 on Indian-accented English** and claims AssemblyAI leads **[vendor]**; Whisper isn't in that table.
- General English leaderboards give Nova-3 ≈ 5.2 %, Whisper large-v3 ≈ 4.5 % (on one host), Parakeet v3 ≈ 11.0 % (on another host), and elsewhere Parakeet v2 ≈ 6.05 % vs Whisper v3 ≈ 7.44 % — **different test sets and hosting, not comparable** **[web]**.
- A large benchmark of Indian speech exists ([Voice of India](https://arxiv.org/html/2604.19151)) — a reason to expect real differences between engines on Indian audio.
**Conclusion:** no source ranks these engines on *your* voice. The bake-off (§6) is the only honest decision method. This is exactly why Kayra "records something else" — Web Speech gives you no control or evidence.

### 9.2 Engines compared
| Engine | Type | Streaming | Name biasing | Indian-English evidence | Cost/privacy | Main failure mode | Verdict |
|---|---|---|---|---|---|---|---|
| **AssemblyAI Universal** | cloud | yes (WebSocket) | **`keyterms_prompt` (≤100)** [doc] | vendor claims lead [vendor] | ~$0.15/h + keyterms [vendor]; audio leaves PC | network/key; vendor lock-in | **primary candidate** (Auren-proven) |
| **Deepgram Nova-3 / Flux** | cloud | yes; Flux has end-of-turn | keyterm boosting | 8.2 in AssemblyAI's table [vendor] | similar | cost, English-centric defaults | bake-off candidate B |
| **Whisper large-v3-turbo (faster-whisper)** | local GPU | **no** (batch; sliding-window wrappers ≈ 500–800 ms [web]) | prompt hints only | 19 % WER Indian sample [web] | free, private | **hallucinations/repeats on silence/noise** | fallback, **with guards** (§9.3) |
| **NVIDIA Parakeet TDT 0.6B v3** | local GPU | near-streaming variants | limited | 6.9 in vendor table [vendor] | free, private | English-only, NeMo/ONNX setup, mixed host numbers | **local fallback candidate #1 — test first** |
| **Moonshine v2** | local | yes | limited | none found | free | English-centric, licence unclear [doc 25] | candidate C |
| **Web Speech API (Kayra)** | browser→Google/MS | yes | **none** | none; you see the errors | audio to vendor | can't bias, can't see audio, Selenium/Chrome fragility [doc] | **drop** |
Ordering change from the first draft: **local fallback is Parakeet-vs-Whisper decided by the bake-off, not assumed Whisper.**

### 9.3 Why Whisper-only setups fail and how Jarvis avoids it
Known Whisper failure: invented/repeated text during silence or mic dropouts (a Sept 2026 report: large-v3-turbo repeating phrases after a mic failure) **[web]**. Community mitigations: `vad_filter=True`, `condition_on_previous_text=False`, `hallucination_silence_threshold=2.0` with word timestamps **[web, unverified]**. Over-aggressive thresholds can delete quiet real speech **[web]**. In Jarvis: audio only reaches Whisper **after VAD says speech** (we own the audio), clips are bounded, repetition detector on output, and cloud/local disagreement lowers confidence. Also: **VAD silence threshold matters more for perceived latency than model size** until the model is too heavy **[web]**.

### 9.4 VAD (voice activity detection) compared
| | Silero VAD v6 | TEN VAD | WebRTC VAD |
|---|---|---|---|
| Noise robustness | ESC-50 accuracy 0.87 (v6) per Silero [vendor] | claims better precision [vendor]; 0.42 on Silero's noise table [vendor] | weakest in noise [web] |
| Speed | ~0.22–0.24 ms per 32 ms chunk on 1 CPU thread, with spikes >8× p95 [web] | claims faster speech-end detection (Silero "several hundred ms" delay — vendor claim) [vendor] | lightest |
| Maturity | widely used, MIT | newer | old |
| Verdict | **default** (matches plan) | **add to bake-off**, test speech-end latency | only for clean audio |
All numbers are from the makers; Cekura (the one third-party source) did not reproduce them. Test on your audio. Design note: budget for CPU spikes.

### 9.5 Wake word compared
| | openWakeWord | Porcupine (Picovoice) | Mycroft Precise | NanoWakeWord |
|---|---|---|---|---|
| Custom "Jarvis" | easy; ~5–20 positive recordings + auto negatives [web] | Picovoice Console; **free tier limits custom models** [web] | hard data collection; higher false accepts [web] | new (Apr 2026), claims <1 false activation per 16–28 h, self-reported [web] |
| Accuracy | reported FRR ≈ 2–4 % (unsourced) | reports 97.3 % accept, 1 false activation/10 h at 10 dB SNR [vendor] | older | unproven |
| Licence | open | commercial | open | open |
| Verdict | **default** | alternative if its terms/free tier fit | no | watch |
How to decide fairly: compare **false-reject rate at a fixed false-accept rate (e.g. 1/hour)** using **hours of your own non-wake audio** (TV, YouTube, calls) **[web advice]**. Until then the claims are marketing.

### 9.6 Push-to-talk vs hands-free vs always-on (why we offer both)
| | PTT | Wake word | Always-listening (Kayra) |
|---|---|---|---|
| Accuracy | highest (clear start/end, no echo) | good | hardest (echo, false triggers, barge-in) |
| Privacy | audio leaves only while key held | after wake word | continuous |
| Cost (cloud STT) | ~$0.05/day | similar if gated | $1+/day if streamed continuously |
| Failure | none big | false wake/missed wake | self-hearing, TV triggers |
→ **default PTT; hands-free is gated by wake word + VAD + AEC** [judgment, consistent with doc 25].

### 9.7 Industry latency targets (context for STT)
Humans take turns ~200 ms apart; builders typically target **<800 ms end-to-end** with STT ≈ 100–200 ms, LLM first token 150–300 ms, TTS first chunk 100–200 ms, network 50–150 ms; leaders aim <500 ms **[web, vendor-heavy]**. Jarvis's PTT STT (≈300–800 ms after key release [doc]) is at the slow end of that budget, which is why rules + cached acks matter.

### 9.8 Sources
[AssemblyAI benchmarks](https://www.assemblyai.com/benchmarks) · [Voice of India benchmark](https://arxiv.org/html/2604.19151) · [Non-native English ASR study](https://arxiv.org/pdf/2503.06924) · [Open-source STT 2026 benchmarks (Northflank)](https://northflank.com/blog/best-open-source-speech-to-text-stt-model-in-2026-benchmarks) · [Whisper accuracy benchmark](https://vexascribe.com/how-accurate-is-whisper) · [Coval STT benchmarks](https://www.coval.ai/blog/best-speech-to-text-providers-in-2026-independent-benchmarks-and-how-to-choose/) · [Whisper hallucination fix](https://localaimaster.com/blog/whisper-hallucination-fix) · [Whisper hallucinations in silence](https://www.popularai.org/p/whisper-hallucinations-during-silence) · [faster-whisper streaming notes](https://www.dograh.com/feeds/blog/self-host-whisper-streaming) · [Silero/TEN VAD (Cekura)](https://www.cekura.ai/blogs/what-is-silero-vad) · [TEN VAD](https://github.com/TEN-framework/ten-vad) · [Picovoice wake-word benchmarks](https://picovoice.ai/blog/wake-word-benchmarks/) · [openWakeWord thread](https://community.mycroft.ai/t/new-wakeword-library-and-models-openwakeword/13076) · [voice latency budget](https://soniox.com/wiki/voice-agent-latency-budget)
