"""Your voiceprint: is the voice giving a hands-free command yours? (speaker verification, D67, v1.17)

    voiceprint.enrol([pcm1, pcm2, …])   # once: `python run.py enrol` reads ~6 sentences in your voice
    voiceprint.verdict(pcm)             -> ("you" | "other" | "unsure" | "off", score)

A small CPU model (NVIDIA NeMo TitaNet small, 40 MB, ONNX through sherpa-onnx — your choice) turns
speech into 192 numbers; two recordings of the same voice point in nearly the same direction (cosine
similarity close to 1). Only that average direction is saved — ~/.jarvis/data/voice/owner.json
(0600), never your audio — and it is compared with each hands-free command (~12 ms).

Three bands, because a short command can't be judged surely (measured on Jarvis's TTS voices, which
all come from one model and so sound alike: the enrolled voice scored 0.52-0.83 on new sentences,
the closest other voice up to 0.50-0.59):
    score >= handsfree.voice_accept (0.55)  -> "you"
    score <= handsfree.voice_reject (0.40)  -> "other"
    in between, or under 0.6 s of speech    -> "unsure"  (treated like "other")
"other" and "unsure" are answered, and a change they ask for waits for a key or a button (F4, D127).
Silence is cut out before comparing (speech_only), both when enrolling and when judging.
`python run.py enrol --test` shows your real scores, so the two numbers can be set for your voice.
"""

import json
import time

import numpy as np

from jarvis.audio.capture import RATE
from jarvis.core import config, paths

MODEL = "nemo_en_titanet_small.onnx"
MODEL_URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/{MODEL}"
MIN_SPEECH_S = 0.6  # shorter than this ("yes") is too little voice to judge
FRAME = RATE // 50  # 20 ms frames for finding the quiet parts
QUIET_SHARE = 0.1  # a frame under 10 % of the loud frames' level is silence or room noise
QUIET_FLOOR = 100  # … and anything under this (of 32768) is silence whatever the recording's level

_EXTRACTOR: dict = {}  # the loaded model, made on first use (~0.1 s)


def model_path():
    """~/.jarvis/models/nemo_en_titanet_small.onnx (fetched by python setup.py)."""
    return paths.folder("models") / MODEL


def owner_file():
    """Where your voiceprint is kept: ~/.jarvis/data/voice/owner.json."""
    folder = paths.folder("data") / "voice"
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder / "owner.json"


def enrolled() -> bool:
    """Has your voice been enrolled (and the model is on disk)?"""
    return owner_file().exists() and model_path().exists()


def embed(pcm: bytes) -> np.ndarray:
    """16 kHz 16-bit mono speech -> a unit-length voice vector."""
    import sherpa_onnx

    if "model" not in _EXTRACTOR:
        _EXTRACTOR["model"] = sherpa_onnx.SpeakerEmbeddingExtractor(
            sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(model_path()), num_threads=2))
    extractor = _EXTRACTOR["model"]
    stream = extractor.create_stream()
    stream.accept_waveform(RATE, np.frombuffer(pcm, np.int16).astype(np.float32) / 32768)
    stream.input_finished()
    vector = np.array(extractor.compute(stream), np.float32)
    return vector / (np.linalg.norm(vector) or 1.0)


def speech_only(pcm: bytes) -> bytes:
    """Drop the quiet 20 ms frames (silence before and after, pauses) so only the voice is compared.

    F4 (2026-11-20): a hands-free command carries ~0.4 s of audio from before the wake word and ~0.7 s of
    silence at the end, and an enrolment recording has the gaps around the Enter presses. That silence and
    room noise pulls the voice vector away from your voice. If too little is left (< 0.3 s), the recording
    is kept whole: better a weak judgement than none.
    """
    samples = np.frombuffer(pcm[: len(pcm) - len(pcm) % (2 * FRAME)], np.int16).astype(np.float32)
    if len(samples) < FRAME:
        return pcm
    frames = samples.reshape(-1, FRAME)
    level = np.sqrt(np.mean(frames ** 2, axis=1))
    loud = frames[level >= max(QUIET_SHARE * float(np.percentile(level, 95)), QUIET_FLOOR)]
    if len(loud) * FRAME < 0.3 * RATE:
        return pcm
    return loud.astype(np.int16).tobytes()


def enrol(recordings: list[bytes]) -> dict:
    """Average the voice vectors of your recordings and save them (replacing any earlier enrolment)."""
    if not recordings:
        raise ValueError("no recordings to enrol")
    vectors = [embed(speech_only(pcm)) for pcm in recordings]
    average = np.mean(vectors, axis=0)
    average /= np.linalg.norm(average) or 1.0
    spread = [round(float(np.dot(average, v)), 3) for v in vectors]  # how alike your own recordings are
    record = {"model": MODEL, "at": round(time.time()), "recordings": len(recordings),
              "seconds": round(sum(len(p) for p in recordings) / 2 / RATE, 1), "self_scores": spread,
              "vector": [round(float(x), 6) for x in average]}
    paths.write_text_atomic(owner_file(), json.dumps(record))  # 0600
    return {k: v for k, v in record.items() if k != "vector"}


def score(pcm: bytes) -> float | None:
    """How much this speech sounds like you (cosine similarity), or None if not enrolled."""
    if not enrolled():
        return None
    owner = np.array(json.loads(owner_file().read_text())["vector"], np.float32)
    return round(float(np.dot(owner, embed(speech_only(pcm)))), 3)


def verdict(pcm: bytes) -> tuple[str, float | None]:
    """("you" | "other" | "unsure" | "off", score). "off" = not enrolled or switched off (everyone allowed)."""
    if not config.get("handsfree.verify_voice") or not enrolled():
        return "off", None
    value = score(pcm)
    if len(pcm) / 2 / RATE < MIN_SPEECH_S:
        return "unsure", value
    if value >= float(config.get("handsfree.voice_accept")):
        return "you", value
    if value <= float(config.get("handsfree.voice_reject")):
        return "other", value
    return "unsure", value
