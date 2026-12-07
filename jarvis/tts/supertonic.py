"""Jarvis's voice on strong computers: Supertonic 3 (Hindi and English) on the CPU, plus the phrase cache (D227).

    voice = Voice("M1", steps=8, speed=1.0)   # loads the model (~0.5 s) and warms it up
    samples = voice.synth("Done.")            # float32 at voice.rate (44.1 kHz); memory -> disk cache -> synthesis
    voice.configure(name="F2", steps=4)       # another of the 10 voices, quality or speed

One call per clause, with no language set ("na"): the model reads Hindi from Devanagari and English from English
letters in the same breath. The old way (one call per language, glued) made the voice change between words. Every
call starts from the same random state (SEED), so the voice doesn't drift from clause to clause.
Weak computers get Phonon 31M instead (tts/phonon.py, the same Voice interface; tts/engine.py decides, D237).
Common short replies ("Done.", "Okay.") are rendered once at start-up and kept in memory; everything else spoken is
also kept in a small disk cache (~/.jarvis/cache/tts) for repeats. Synthesis is slow work (~0.3 s a clause at 4 steps,
~0.6 s at 8): it runs in a worker thread, never on the event loop (D59).
"""

import hashlib
import shutil
import time
from pathlib import Path

import numpy as np

from jarvis.core import log, paths
from jarvis.tts import hindi
from jarvis.tts.spoken import spoken

logger = log.get("tts")

# ---------- the model files (pinned, kept in ~/.jarvis/models/supertonic-3) ----------

ENGINE = "supertonic"
HINDI = True  # says Hindi from Devanagari (tts/hindi.py writes Hinglish in it)
MODEL = "supertonic-3"
# the pinned copy: Supertonic's own repository is archived
MODEL_REPO, MODEL_REVISION = "supertone-oss-archive/supertonic-3", "aafc6e32416a594460b32413efc49d7fe4ce6d46"
MODEL_FILES = ["config.json", "LICENSE", "onnx/*", "voice_styles/*"]
VOICES = [f"{gender}{n}" for gender in "FM" for n in range(1, 6)]  # F1-F5 female, M1-M5 male

# ---------- how it speaks ----------

THREADS = 4  # measured fastest on the Ryzen 9 (8 threads was slower); also leaves cores for the mic (D59)
LANG = "na"  # D227: no language label, so a clause that mixes Hindi and English is one call (the owner's choice)
SEED = 7  # the same random start for every call, so the voice doesn't drift between clauses
STEPS_MAX = 16  # 2 = fastest, 4 = balanced, 8 = best (the default); more is only slower
SPEED_MIN, SPEED_MAX = 0.7, 1.5
FIXED_PHRASES = ["Done.", "Okay.", "On it.", "Cancelled.", "Which one?", "Sorry, I didn't catch that.",
                 "Yes?", "I can't do that yet."]
DISK_CACHE_MB = 50
CACHE_VERSION = 7  # 7 = Supertonic again (6 was Phonon): bump when rendering changes, so old clips are never reused
# Supertonic pads ~0.5 s of silence before and after every clip; only a natural edge is kept
KEEP_BEFORE_S, KEEP_AFTER_S, SILENCE = 0.03, 0.12, 0.01
PEAK = 0.95  # loudest allowed sample; louder clips are scaled down, never clipped


def model_dir() -> Path:
    """~/.jarvis/models/supertonic-3."""
    return paths.folder("models") / MODEL


def model_ready(folder: Path) -> bool:
    """True if the folder has the four ONNX parts, their two tables and all 10 voices."""
    parts = ("duration_predictor.onnx", "text_encoder.onnx", "vector_estimator.onnx", "vocoder.onnx", "tts.json",
             "unicode_indexer.json")
    return all((folder / "onnx" / part).exists() for part in parts) and all(
        (folder / "voice_styles" / f"{voice}.json").exists() for voice in VOICES)


def ensure_model(say=print) -> Path:
    """Make sure the model is in ~/.jarvis/models: already there, or downloaded (~383 MB, pinned revision).
    Called by setup.py (eval.run fetch), never during a turn."""
    target = model_dir()
    if model_ready(target):
        return target
    from huggingface_hub import snapshot_download

    temp = target.with_name(f".{MODEL}.tmp")  # filled first, renamed at the end: never a half model
    say(f"downloading the voice model from {MODEL_REPO} (~383 MB)")
    # an interrupted download goes on from the files already in temp (383 MB is slow to fetch twice)
    snapshot_download(MODEL_REPO, revision=MODEL_REVISION, local_dir=str(temp), allow_patterns=MODEL_FILES)
    shutil.rmtree(temp / ".cache", ignore_errors=True)  # huggingface_hub's own bookkeeping, not needed
    if not model_ready(temp):
        raise RuntimeError("the voice model is incomplete after downloading")
    shutil.rmtree(target, ignore_errors=True)
    temp.rename(target)
    return target


# ---------- the voice ----------

class Voice:
    """A loaded Supertonic model with one chosen voice, quality (steps) and speed."""

    engine, hindi = ENGINE, HINDI  # read by services/speaking.py and the UIs (D237)
    phrases = FIXED_PHRASES  # warmed one at a time after a voice change (services/speaking.py, F341)

    def __init__(self, name: str = "M1", steps: int = 8, speed: float = 1.0):
        """Load the model (about 0.5 s) and warm it up, so the first real sentence isn't slow."""
        from supertonic import TTS

        start = time.perf_counter()
        self.tts = TTS(model=MODEL, model_dir=ensure_model(logger.info), auto_download=False,
                       intra_op_num_threads=THREADS)
        self.rate = int(self.tts.sample_rate)
        # fixed phrases, by cache key (voice, quality, speed and text): F341 keeps them across voice changes, so
        # switching back to a voice (a character's) costs nothing
        self.memory: dict[str, np.ndarray] = {}
        self.styles: dict = {}  # F341: each voice's style, read from its file once (it blocked the daemon ~100 ms)
        self.configure(name, steps, speed)
        self.tts.synthesize(text="Ready.", voice_style=self.style, total_steps=2, lang=LANG)  # warm-up
        self.load_ms = round((time.perf_counter() - start) * 1000, 1)
        logger.info("voice %s loaded in %.0f ms", name, self.load_ms)

    def configure(self, name: str | None = None, steps: int | None = None, speed: float | None = None) -> None:
        """Change voice, quality or speed. Cheap: the voice's style is read once, and the phrases in memory are
        keyed by these settings, so they stay for the next time."""
        if name is not None:
            if name not in VOICES:
                raise ValueError(f"unknown voice {name!r}; choose one of {', '.join(VOICES)}")
            if name not in self.styles:
                self.styles[name] = self.tts.get_voice_style(voice_name=name)
            self.name, self.style = name, self.styles[name]
        if steps is not None:
            self.steps = max(1, min(int(steps), STEPS_MAX))
        if speed is not None:
            self.speed = max(SPEED_MIN, min(float(speed), SPEED_MAX))

    def prewarm(self) -> None:
        """Have the fixed phrases ready in memory, so saying them later costs nothing. services/speaking.py warms
        them one at a time (warm), so a sentence can go between two of them."""
        for phrase in FIXED_PHRASES:
            self.warm(phrase)

    def warm(self, phrase: str) -> None:
        """One fixed phrase into memory for the current settings: already there, from the disk cache, or rendered."""
        text = spoken(phrase)
        key = self._key(text)
        if key not in self.memory:
            samples = self._clip(text, key)
            if key == self._key(text):  # the voice changed while it was made: it is the old voice's, not kept
                self.memory[key] = samples

    def synth(self, text: str) -> np.ndarray:
        """Text -> samples, said the way a person would (F282). Order: memory (fixed phrases) -> disk cache -> real
        synthesis (then cached)."""
        text = spoken(text.strip())
        if not any(ch.isalnum() for ch in text):  # only marks: nothing to say (the model would make up a sound)
            return np.zeros(int(0.05 * self.rate), np.float32)
        key = self._key(text)
        return self.memory[key] if key in self.memory else self._clip(text, key)

    def _clip(self, text: str, key: str) -> np.ndarray:
        """The clip from the disk cache, or rendered now and saved there (so a voice used once warms in ms)."""
        file = paths.folder("cache") / "tts" / f"{key}.npy"
        if file.exists():
            file.touch()  # keeps recently used clips when the cache is pruned
            return np.load(file).astype(np.float32) / 32767
        samples = self._render(text)
        self._store(file, samples)
        return samples

    def _render(self, text: str) -> np.ndarray:
        """Run Supertonic once on one clause (the slow part), Hinglish in Devanagari; trimmed and kept below PEAK."""
        text = hindi.for_speech(text)
        # F322: one letter outside the model's alphabet (Chinese, a rare symbol) made it refuse the whole clause, so
        # the sentence was never said: those letters are left out instead
        _ok, unsupported = self.tts.model.text_processor.validate_text(text)
        if unsupported:
            logger.info("left out letters the voice can't say: %s", "".join(sorted(set(unsupported))))
            text = "".join(ch for ch in text if ch not in set(unsupported))
        np.random.seed(SEED)  # Supertonic draws its starting noise from numpy's global generator
        wav, _ = self.tts.synthesize(text=text, voice_style=self.style, total_steps=self.steps,
                                     speed=self.speed, silence_duration=0.1, lang=LANG)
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
    """Cut silence at the edges down to a natural margin, so clauses follow each other without dragging."""
    loud = np.flatnonzero(np.abs(samples) > SILENCE)
    if not loud.size:
        return samples
    start = max(0, loud[0] - int(KEEP_BEFORE_S * rate))
    end = min(len(samples), loud[-1] + int(KEEP_AFTER_S * rate))
    return samples[start:end]
