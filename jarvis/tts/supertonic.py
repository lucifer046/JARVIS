"""Jarvis's voice: Supertonic 3 on the CPU (tts.md), plus the phrase cache.

Voice.synth(text) turns text into audio samples (44.1 kHz float32). Common short replies
("Done.", "Okay.") are rendered once at start-up and kept in memory, so they play instantly;
everything else spoken is also kept in a small disk cache (~/.jarvis/cache/tts) for repeats.
Synthesis is slow work (100-400 ms): it must run in a worker thread, never on the event loop (D59).
"""

import hashlib
import shutil
import time
from pathlib import Path

import numpy as np

from jarvis.core import log, paths
from jarvis.tts import hindi

logger = log.get("tts")

MODEL = "supertonic-3"
# Pinned copy of the model (Supertonic upstream was archived; same pin Auren uses).
ARCHIVE_REPO, ARCHIVE_REVISION = "supertone-oss-archive/supertonic-3", "aafc6e32416a594460b32413efc49d7fe4ce6d46"
MODEL_FILES = ["config.json", "LICENSE", "onnx/*", "voice_styles/*"]
AUREN_COPY = Path.home() / ".local/share/auren/models/supertonic-3"  # reused if present: no download
VOICES = [f"{gender}{n}" for gender in "FM" for n in range(1, 6)]  # F1-F5 female, M1-M5 male
THREADS = 4  # measured fastest on the Ryzen 9 (8 threads was slower); also leaves cores for the mic (D59)
FIXED_PHRASES = ["Done.", "Okay.", "On it.", "Cancelled.", "Which one?", "Sorry, I didn't catch that.",
                 "Yes?", "I can't do that yet."]
DISK_CACHE_MB = 50
CACHE_VERSION = 5  # bump when rendering changes, so old cached clips are never reused
# Supertonic pads ~0.5 s of silence before and after every clip; we keep only a natural edge.
KEEP_BEFORE_S, KEEP_AFTER_S, SILENCE = 0.03, 0.12, 0.01
PEAK = 0.95  # loudest allowed sample; louder clips are scaled down, never clipped
JOIN_GAP_S = 0.04  # F120: the pause between a Hindi and an English part of one clause (a word gap)


# ---------- the model files ----------

def model_dir() -> Path:
    """~/.jarvis/models/supertonic-3."""
    return paths.folder("models") / MODEL


def model_ready(folder: Path) -> bool:
    """True if the folder has all four ONNX parts and at least one voice."""
    parts = ("duration_predictor", "text_encoder", "vector_estimator", "vocoder")
    has_parts = all((folder / "onnx" / f"{p}.onnx").exists() for p in parts)
    return has_parts and any((folder / "voice_styles").glob("*.json"))


def ensure_model(say=print) -> Path:
    """Make sure the model is in ~/.jarvis/models: already there, copied from Auren, or downloaded (~380 MB)."""
    target = model_dir()
    if model_ready(target):
        return target
    temp = target.with_name(f".{MODEL}.tmp")  # fill a temp folder, rename at the end: never a half model
    shutil.rmtree(temp, ignore_errors=True)
    if model_ready(AUREN_COPY):
        say(f"copying the voice model from Auren ({AUREN_COPY})")
        shutil.copytree(AUREN_COPY, temp, ignore=shutil.ignore_patterns(".cache"))
    else:
        from huggingface_hub import snapshot_download

        say(f"downloading the voice model from {ARCHIVE_REPO} (~380 MB)")
        snapshot_download(repo_id=ARCHIVE_REPO, revision=ARCHIVE_REVISION, local_dir=str(temp),
                          allow_patterns=MODEL_FILES)
    if not model_ready(temp):
        raise RuntimeError("the voice model is incomplete after copying/downloading")
    shutil.rmtree(target, ignore_errors=True)
    temp.rename(target)
    return target


# ---------- the voice ----------

class Voice:
    """A loaded Supertonic model with one chosen voice, speed and quality (steps)."""

    def __init__(self, name: str = "M1", steps: int = 4, speed: float = 1.0):
        """Load the model (about 1.5 s) and warm it up, so the first real sentence isn't slow."""
        from supertonic import TTS

        start = time.perf_counter()
        self.tts = TTS(model=MODEL, model_dir=ensure_model(logger.info), auto_download=False,
                       intra_op_num_threads=THREADS)
        self.rate = int(getattr(self.tts, "sample_rate", 44100))
        self.memory: dict[str, np.ndarray] = {}  # fixed phrases for the current voice settings
        self.configure(name, steps, speed)
        self.tts.synthesize(text="Ready.", voice_style=self.style, total_steps=2, lang="en")  # warm-up
        self.load_ms = round((time.perf_counter() - start) * 1000, 1)
        logger.info("voice %s loaded in %.0f ms", name, self.load_ms)

    def configure(self, name: str | None = None, steps: int | None = None, speed: float | None = None) -> None:
        """Change voice, quality or speed. Cached phrases are for the old settings, so they are dropped."""
        if name is not None:
            if name not in VOICES:
                raise ValueError(f"unknown voice {name!r}; choose one of {', '.join(VOICES)}")
            self.name, self.style = name, self.tts.get_voice_style(voice_name=name)
        if steps is not None:
            self.steps = max(1, min(int(steps), 16))  # 2 = fastest, 4 = default, 8+ = best quality
        if speed is not None:
            self.speed = max(0.7, min(float(speed), 1.5))
        self.memory = {}

    def prewarm(self) -> None:
        """Render the fixed phrases now (at idle), so saying them later costs nothing."""
        for phrase in FIXED_PHRASES:
            self.memory[phrase] = self._render(phrase)

    def synth(self, text: str) -> np.ndarray:
        """Text -> samples. Order: memory (fixed phrases) -> disk cache -> real synthesis (then cached)."""
        text = text.strip()
        if text in self.memory:
            return self.memory[text]
        file = paths.folder("cache") / "tts" / f"{self._key(text)}.npy"
        if file.exists():
            file.touch()  # keeps recently used clips when the cache is pruned
            return np.load(file).astype(np.float32) / 32767
        samples = self._render(text)
        self._store(file, samples)
        return samples

    def _render(self, text: str) -> np.ndarray:
        """Speak one clause: Hinglish words made Devanagari (F120), then each language part rendered by its own
        language and joined with a word gap. An all-English clause is one Supertonic call, as before."""
        parts = hindi.pieces(hindi.for_speech(text)) or [(text, "en")]
        if any(lang == "hi" for _, lang in parts):  # F129: the log shows what the Hindi voice said, to check by ear
            logger.info("spoken in parts: %s", " | ".join(f"{lang}:{part}" for part, lang in parts))
        gap = np.zeros(int(JOIN_GAP_S * self.rate), np.float32)
        clips = [self._render_part(part, lang) for part, lang in parts]
        return np.concatenate([piece for clip in clips for piece in (clip, gap)][:-1]) if len(clips) > 1 \
            else clips[0]

    def _render_part(self, text: str, lang: str) -> np.ndarray:
        """Run Supertonic once in one language (this is the 100-400 ms part)."""
        wav, _ = self.tts.synthesize(text=text, voice_style=self.style, total_steps=self.steps,
                                     speed=self.speed, silence_duration=0.1, lang=lang)
        samples = trim(np.asarray(wav, np.float32).reshape(-1), self.rate)
        peak = float(np.abs(samples).max()) if samples.size else 0.0
        if peak > PEAK:  # Supertonic sometimes overshoots full scale (seen: 1.11), which would sound distorted
            samples *= PEAK / peak
        return samples

    def _key(self, text: str) -> str:
        """Cache file name: the same text with the same settings always maps to the same file."""
        return hashlib.sha1(f"{CACHE_VERSION}|{self.name}|{self.steps}|{self.speed}|{text}".encode()).hexdigest()

    def _store(self, file: Path, samples: np.ndarray) -> None:
        """Save a clip as 16-bit (half the size of float), then keep the cache under DISK_CACHE_MB."""
        file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        np.save(file, (np.clip(samples, -1, 1) * 32767).astype(np.int16))
        clips = sorted(file.parent.glob("*.npy"), key=lambda f: f.stat().st_mtime)
        total = sum(f.stat().st_size for f in clips)
        while clips and total > DISK_CACHE_MB * 2**20:  # drop the least recently used first
            oldest = clips.pop(0)
            total -= oldest.stat().st_size
            oldest.unlink()


def trim(samples: np.ndarray, rate: int) -> np.ndarray:
    """Cut the padding Supertonic adds: the first word plays ~0.45 s sooner and clauses don't drag."""
    loud = np.flatnonzero(np.abs(samples) > SILENCE)
    if not loud.size:
        return samples
    start = max(0, loud[0] - int(KEEP_BEFORE_S * rate))
    end = min(len(samples), loud[-1] + int(KEEP_AFTER_S * rate))
    return samples[start:end]
