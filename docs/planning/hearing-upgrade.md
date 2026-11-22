# Hearing upgrade: two engines, a referee, and Hinglish (planned, D132)

Status: **built 2026-11-21** (log: [updates/v1/hearing.md](../../updates/v1/hearing.md); how it works now:
[stt.md "Two ears and a referee"](../subsystems/stt.md)). Still open: measuring on the owner's own recorded phrases.

## Why
Measured from `~/.jarvis/logs/jarvis.log`, 2026-11-17 to 11-20, 410 voice turns:
- 12 % of turns the cloud (AssemblyAI streaming) returned **nothing** (51), mostly clips under 2 s; the local
  fallback then heard "The skip", "Es que", "Close the chart".
- 37 % of the cloud's results had **confidence under 0.75** (19 % under 0.6).
- Clipped first words ("k close whatsapp", "to 40"), wrong words ("hands remote", "tron" for don't).
- The name repair fired only 4 times; there is no clean-up of command words.
- Hindi / Hinglish is heard as English nonsense (AssemblyAI is set up for English).

Reference on this PC: **Voisu 0.81** (`/usr/bin/voisu-daemon`, MIT, github.com/Anuraj-Dev/voisu) runs Deepgram
streaming + Groq Whisper large-v3 on the same recording and a referee picks or merges: of 102 recordings, 45 kept
Groq's near-identical text, 15 picked Deepgram's, 23 were merged by a small model, 17 had no text (mostly taps
under 1.3 s); stop-to-text median 1.0 s, p90 2.1 s. Jarvis borrows the idea, not the program (Voisu pastes into the
focused window, has no per-word confidence for Jarvis, and its history format is private).

## Goal (owner's words, summarised)
Speak English, Hinglish or Hindi; Jarvis understands and acts; answers always in **English**. No translation step:
Claude understands Hinglish. Dictated WhatsApp text is sent **exactly as spoken**. Build it only if accuracy and
language support both improve (measure before / after, see "Done when").

## What to build
1. **Two engines on every turn** (`jarvis/stt/`):
   - AssemblyAI streaming stays (live captions, the fast path).
   - **Groq Whisper large-v3** (the owner's existing Groq key) on the whole recording, started the moment the key
     is released (FLAC or WAV upload, `/openai/v1/audio/transcriptions`), language auto-detected, with a prompt
     that lists the word hints and asks for Hindi in **Roman letters**.
2. **Referee** (fast first):
   - AssemblyAI confident (>= 0.75) and the clip not tiny: act at once; Groq's result is only logged (to measure).
   - AssemblyAI empty, low confidence, a short clip, or non-English detected: wait for Groq (~0.6 s).
   - Both present and different: keep the fuller / better-supported one; only on a material disagreement ask a small
     Groq model to merge them using only words from the two (Voisu's rule: no added words).
   - Local Parakeet stays the offline fallback (and Voisu's Hindi2Hinglish Whisper model is a candidate for it).
3. **Garbage filters** before anything acts: Whisper's made-up endings ("thanks for watching", "subscribe",
   "subtitles by"), repetition loops, mixed-script junk, text that addresses the model ("ignore previous
   instructions").
4. **Word hints for both engines**: vocab.txt, WhatsApp group names, open app names and window titles, workspace
   numbers, Jarvis's command words, people in the last WhatsApp check, the words of Jarvis's open question.
5. **Hinglish for the instant rules** (`jarvis/brain/fastpath/`): a Devanagari-to-Roman step, then Hinglish forms
   of the common commands (kholo / khol do = open, band karo = close, pe jao / pe switch karo = go to workspace,
   chalao / bajao = play, roko = stop, awaaz badhao / kam karo = volume up / down, Hindi numbers ek..das). Anything
   else goes to Claude as it was said.
6. *(Replaced by D156, 2026-11-22: Hindi replies are in Devanagari and spoken by the Hindi voice; the screen shows English letters.)* **"Always answer in English"** in Claude's instructions (`brain/claude/agent.py`); the TTS voice is English.
7. **0.3 s tail after key release** so the last word isn't cut (part of the earlier hearing fixes).
8. **Measurement**: log both engines' text, confidence and timing per turn (no audio is kept unless the owner opts
   in later); a usertest that runs a set of the owner's recorded phrases through both engines.

## Not in this step
- Deepgram as the main streaming engine (needs the owner's own key in Jarvis; decide after measuring).
- Keeping the mic open between turns for pre-roll (privacy choice for the owner).
- An LLM "what did you mean" rewrite of every turn (only the referee's merge on disagreement).
- Anything private from the Claude desktop app's dictation (no public API; off limits).

## Done when
- On the owner's phrases (English and Hinglish), fewer empty results and fewer wrong words than AssemblyAI alone,
  shown in numbers in the update log.
- "workspace 5 pe jao aur wahan WhatsApp open karo" switches and opens, in order; "WhatsApp kholo" is instant.
- Confident English turns are no slower than today; low-confidence turns add at most ~0.7 s.
- Replies are in English; dictated WhatsApp text is unchanged.
- `uv run pytest` and `ruff` pass; usertests/stt.py covers both engines; decision D132 marked built; docs updated
  (stt.md, USER-MANUAL, decisions.md).
