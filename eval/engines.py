"""The engines being compared: speech-to-text, voice activity detection, wake word, and TTS timing.

Each function takes plain inputs (a WAV path or text) and returns a plain dict, so run.py can score them.
"""

import asyncio
import json
import time
import wave
from pathlib import Path

import numpy as np

RATE = 16000
CHUNK_MS = 50  # AssemblyAI recommends 50-100 ms frames


def read_wav(path: Path) -> np.ndarray:
    """16 kHz mono 16-bit WAV -> float32 samples in [-1, 1]."""
    with wave.open(str(path)) as f:
        if f.getframerate() != RATE or f.getnchannels() != 1 or f.getsampwidth() != 2:
            raise ValueError(f"{path} must be 16 kHz mono 16-bit")
        data = f.readframes(f.getnframes())
    return np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768


# ---------- cloud: AssemblyAI streaming v3 ----------

def assemblyai_url(keyterms: list[str], model: str = "universal-streaming-english") -> str:
    """The streaming address (same one Jarvis uses, from jarvis/stt/cloud.py)."""
    from jarvis.stt.cloud import session_url

    return session_url(keyterms, model)


async def _assemblyai(path: Path, key: str, keyterms: list[str], model: str) -> dict:
    """Stream one WAV to AssemblyAI at real-time pace and time how fast the final text comes back."""
    import websockets

    url = assemblyai_url(keyterms, model)
    pcm = (read_wav(path) * 32767).astype(np.int16).tobytes()
    step = RATE * 2 * CHUNK_MS // 1000
    t0 = time.perf_counter()
    async with websockets.connect(url, additional_headers={"Authorization": key}) as ws:
        begin = json.loads(await ws.recv())
        if begin.get("type") != "Begin":  # e.g. too many sessions, bad key, no balance
            raise RuntimeError(f"AssemblyAI refused the session: {begin.get('error') or begin}")
        connect_ms = (time.perf_counter() - t0) * 1000
        final, words, audio_end = "", [], 0.0

        async def send():
            """Send the audio in 50 ms pieces at real speed, then end the turn like releasing the talk key."""
            nonlocal audio_end
            for i in range(0, len(pcm), step):  # real-time pace, like a live microphone
                await ws.send(pcm[i:i + step])
                await asyncio.sleep(CHUNK_MS / 1000)
            audio_end = time.perf_counter()  # = the moment you release the talk key
            await ws.send(json.dumps({"type": "ForceEndpoint"}))

        sender = asyncio.create_task(send())
        final_at = None
        try:  # silent clips may never produce a final turn, so never wait forever
            async with asyncio.timeout(len(pcm) / (RATE * 2) + 8):
                async for raw in ws:
                    msg = json.loads(raw)
                    if msg.get("type") == "Turn" and msg.get("end_of_turn"):
                        final = (final + " " + msg.get("transcript", "")).strip()
                        words += msg.get("words", [])
                        if sender.done():
                            final_at = time.perf_counter()
                            break
        except TimeoutError:
            pass
        await sender
        await ws.send(json.dumps({"type": "Terminate"}))
        try:  # wait for the server to close the session, so it doesn't count against the session limit
            async with asyncio.timeout(3):
                async for raw in ws:
                    if json.loads(raw).get("type") == "Termination":
                        break
        except TimeoutError:
            pass
    confidences = [w["confidence"] for w in words if "confidence" in w]
    return {
        "text": final,
        "final_ms": round((final_at - audio_end) * 1000, 1) if final_at else None,
        "connect_ms": round(connect_ms, 1),
        "confidence": round(sum(confidences) / len(confidences), 3) if confidences else None,
        "low_words": [w["text"] for w in words if w.get("confidence", 1) < 0.6],
        "model": begin.get("configuration", {}).get("model", model),
    }


def assemblyai(path: Path, key: str, keyterms: list[str], model: str = "universal-streaming-english") -> dict:
    """One clip through AssemblyAI. Retries twice (5 s, then 20 s pause) on network or session-limit errors."""
    for wait in (5, 20, None):
        try:
            return asyncio.run(_assemblyai(path, key, keyterms, model))
        except Exception as error:  # network error, refused session, or connection closed early
            if wait is None:
                raise
            print(f"   AssemblyAI: {error} — retrying in {wait} s")
            time.sleep(wait)
    raise AssertionError("unreachable")


# ---------- local: Parakeet TDT 0.6B v3 through sherpa-onnx (CPU) ----------

class Parakeet:
    """Local speech-to-text: NVIDIA Parakeet TDT 0.6B v3 (int8) running on the CPU through sherpa-onnx."""
    def __init__(self, folder: Path, threads: int = 4):
        """Load the model from `folder` (encoder, decoder, joiner, tokens). Takes 1.5-2.5 s."""
        import sherpa_onnx

        start = time.perf_counter()
        self.recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(folder / "encoder.int8.onnx"), decoder=str(folder / "decoder.int8.onnx"),
            joiner=str(folder / "joiner.int8.onnx"), tokens=str(folder / "tokens.txt"),
            num_threads=threads, model_type="nemo_transducer",
        )
        self.load_ms = round((time.perf_counter() - start) * 1000, 1)

    def __call__(self, path: Path) -> dict:
        """Transcribe one WAV file. Returns {text, final_ms} where final_ms is the decode time."""
        samples = read_wav(path)
        start = time.perf_counter()  # offline model: all decoding happens after you stop talking
        stream = self.recognizer.create_stream()
        stream.accept_waveform(RATE, samples)
        self.recognizer.decode_stream(stream)
        return {"text": stream.result.text.strip(), "final_ms": round((time.perf_counter() - start) * 1000, 1)}


# ---------- voice activity detection: Silero vs TEN ----------

def vad(path: Path, kind: str, model: Path) -> dict:
    """How much speech the VAD finds, and how long it takes per second of audio."""
    import sherpa_onnx

    config = sherpa_onnx.VadModelConfig()
    if kind == "silero":
        config.silero_vad.model, config.silero_vad.min_silence_duration = str(model), 0.25
        window = config.silero_vad.window_size
    else:
        config.ten_vad.model, config.ten_vad.min_silence_duration = str(model), 0.25
        window = config.ten_vad.window_size
    config.sample_rate = RATE
    detector = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=60)
    samples = read_wav(path)
    start = time.perf_counter()
    for i in range(0, len(samples), window):
        detector.accept_waveform(samples[i:i + window])
    detector.flush()
    speech = 0
    while not detector.empty():
        speech += len(detector.front.samples)
        detector.pop()
    seconds = len(samples) / RATE
    return {"speech_s": round(speech / RATE, 2), "audio_s": round(seconds, 2),
            "ms_per_audio_s": round((time.perf_counter() - start) * 1000 / max(seconds, 0.01), 2)}


# ---------- wake word: sherpa-onnx open-vocabulary keyword spotting ----------

class WakeWord:
    """Wake-word detector: sherpa-onnx keyword spotter; phrases are given as text, no training needed."""
    def __init__(self, folder: Path, phrases: list[str], threshold: float = 0.25, work_dir: Path = Path(".")):
        """Turn the phrases into model tokens, write the keywords file, and load the spotter."""
        import sentencepiece
        import sherpa_onnx

        bpe = sentencepiece.SentencePieceProcessor(model_file=str(folder / "bpe.model"))
        tokens = [bpe.encode(p.upper(), out_type=str) for p in phrases]
        keywords = work_dir / "keywords.txt"
        lines = [f"{' '.join(t)} @{p.replace(' ', '_')}\n" for t, p in zip(tokens, phrases, strict=True)]
        keywords.write_text("".join(lines))
        name = "epoch-12-avg-2-chunk-16-left-64"
        self.spotter = sherpa_onnx.KeywordSpotter(
            tokens=str(folder / "tokens.txt"), encoder=str(folder / f"encoder-{name}.onnx"),
            decoder=str(folder / f"decoder-{name}.onnx"), joiner=str(folder / f"joiner-{name}.onnx"),
            keywords_file=str(keywords), keywords_threshold=threshold, num_threads=2,
        )

    def __call__(self, path: Path) -> list[str]:
        """Run one WAV through the spotter. Returns the list of phrases it heard (empty = none)."""
        stream = self.spotter.create_stream()
        stream.accept_waveform(RATE, read_wav(path))
        stream.accept_waveform(RATE, np.zeros(RATE // 2, dtype=np.float32))  # tail so the last word finishes
        stream.input_finished()
        hits = []
        while self.spotter.is_ready(stream):
            self.spotter.decode_stream(stream)
            if result := self.spotter.get_result(stream):
                hits.append(result)
                self.spotter.reset_stream(stream)
        return hits


# ---------- TTS: Supertonic 3 first-audio time on this CPU ----------

def supertonic_timing(folder: Path, sentences: list[str], voice: str, steps_list: list[int]) -> dict:
    """Time Supertonic 3 on this CPU: model load, then each sentence at each step count."""
    import resource

    from supertonic import TTS

    start = time.perf_counter()
    tts = TTS(model="supertonic-3", model_dir=folder, auto_download=False)
    style = tts.get_voice_style(voice_name=voice)
    load_ms = (time.perf_counter() - start) * 1000
    tts.synthesize(text="Warm up.", voice_style=style, total_steps=2, speed=1.0, lang="en")
    rate = int(getattr(tts, "sample_rate", 44100))
    rows = []
    for steps in steps_list:
        for text in sentences:
            start = time.perf_counter()
            wav, _ = tts.synthesize(text=text, voice_style=style, total_steps=steps, speed=1.0, lang="en")
            synth_ms = (time.perf_counter() - start) * 1000
            audio_s = np.asarray(wav).size / rate
            rows.append({"steps": steps, "text": text, "synth_ms": round(synth_ms, 1),
                         "audio_s": round(audio_s, 2), "rtf": round(synth_ms / 1000 / max(audio_s, 0.01), 3)})
    peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    return {"load_ms": round(load_ms, 1), "peak_rss_mb": round(peak_mb, 1), "voice": voice, "rows": rows}
