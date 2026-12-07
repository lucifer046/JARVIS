"""Jarvis's voice on weak computers: Phonon 31M (English) on the CPU through ptts, plus the phrase cache (D237).

    voice = Voice("M1", speed=1.0)     # loads the model (~1.5 s) and warms it up
    samples = voice.synth("Done.")     # float32 at voice.rate (24 kHz); memory -> disk cache -> real synthesis
    voice.configure(name="F2")         # another of the 10 voices, or another speed

Strong computers use Supertonic 3 (tts/supertonic.py, D227); tts/engine.py decides which one a computer gets and
`python setup.py` installs only that one. Both files give the same Voice, VOICES, ensure_model() and model_ready().
Phonon was Jarvis's only voice from 2026-11-25 to 2026-12-02 (D178); this is the same code, back for weak CPUs.
Voices: the same 10 slots Jarvis always had (F1-F5 female, M1-M5 male), each one of Phonon's English voices
(VOICE_NAMES), so your saved voice, the characters' voices and every voice picker keep working.
Speed: Phonon has no speed knob; its `duration_delta` condition stretches or squeezes speech. SPEED_TO_DELTA was
measured on this PC (2026-11-25): from 0.8x to 1.25x it tracks the asked speed; beyond that it gets slower again.
Quality (voice.steps) is Supertonic's: Phonon takes it and ignores it, so callers needn't know which voice is loaded.
Phonon is English only (HINDI = False): Hindi in Devanagari must be turned into English letters before it gets here
(services/speaking.py does it), or it would be read as nonsense.
Common short replies ("Done.", "Okay.") are rendered once at start-up and kept in memory; everything else spoken is
also kept in a small disk cache (~/.jarvis/cache/tts) for repeats. Synthesis is slow work (~60 ms per second of
speech): it runs in a worker thread, never on the event loop (D59).
"""

import hashlib
import shutil
import time
from pathlib import Path

import numpy as np

from jarvis.core import log, paths
from jarvis.tts.spoken import spoken

logger = log.get("tts")

# ---------- the model files (pinned, kept in ~/.jarvis/models/phonon-31m-en) ----------

ENGINE = "phonon"
HINDI = False  # English only: services/speaking.py gives this voice English letters
MODEL = "phonon-31m-en"
MODEL_REPO, MODEL_REVISION = "gradium/phonon-31m-en", "8f7a37c94a4c58b04c8287300c53f11d2e208eae"
MODEL_FILES = ["config.json", "tokenizer.json", "model.q8.gguf"]  # q8: 65 MB, measured as fast as any other
VOICE_REPO, VOICE_REVISION = "gradium/phonon-voices", "da6c9ec0d47be8df5c87c730a3aa97187f3229c3"
# slot -> (Phonon voice, its file id). Chosen 2026-11-25 by the catalog's descriptions, keeping each slot's role:
# M1 is Jarvis's own voice (British, firm), F1 Panda (warm), M3 Owl (calm, wise), F3 Penguin (upbeat)
VOICE_NAMES = {
    "F1": ("Imogen", "gDT1nz7Ie36ZhL-C"),   # British, bubbly and friendly
    "F2": ("Maeve", "6PWnV0Nq4wu7RVBT"),    # British, attentive voice-assistant
    "F3": ("Pippa", "uem82D50GRv2Dwma"),    # British, confident and upbeat
    "F4": ("Hadley", "bXwrkHhURL1VFJdG"),   # American, calm and kind
    "F5": ("Harper", "4SZHfMpw-p46Ywgs"),   # American, confident and friendly
    "M1": ("Edwin", "zUCxzrOrugTSis03"),    # British, efficient and firm
    "M2": ("Toby", "dME3IWyZBvmh1n1q"),     # British, sparky voice-assistant
    "M3": ("Hugh", "YyKcxPG7iIgS3jsK"),     # British, soft and sincere
    "M4": ("Miles", "d9XCyhjo4JhkHF1d"),    # American, resonant and decisive
    "M5": ("Preston", "qIxlZ7Ei8KvWlyQH"),  # American, low and steady
}
VOICES = list(VOICE_NAMES)  # F1-F5 female, M1-M5 male

# ---------- how it speaks ----------

RATE = 24000  # Phonon's own rate (the Mimi codec); the speaker and the phone use it too, so nothing is resampled
THREADS = 4  # measured fastest on the Ryzen 9 (16 threads was slower); also leaves cores for the mic (D59)
# asked speed -> duration_delta, measured 2026-11-25 (two voices, two sentences, two seeds each)
SPEED_TO_DELTA = [(0.8, 0.6), (0.86, 0.3), (0.91, 0.15), (1.0, 0.0), (1.1, -0.15), (1.18, -0.3), (1.25, -0.45)]
SPEED_MIN, SPEED_MAX = 0.8, 1.25
FIXED_PHRASES = ["Done.", "Okay.", "On it.", "Cancelled.", "Which one?", "Sorry, I didn't catch that.",
                 "Yes?", "I can't do that yet."]
DISK_CACHE_MB = 50
CACHE_VERSION = 8  # 8 = Phonon beside Supertonic (7) with the spoken form (F282): bump when rendering changes
KEEP_BEFORE_S, KEEP_AFTER_S, SILENCE = 0.03, 0.12, 0.01  # trim silence at the edges, keep a natural edge
PEAK = 0.95  # loudest allowed sample; louder clips are scaled down, never clipped


def model_dir() -> Path:
    """~/.jarvis/models/phonon-31m-en (the voices are in its voices/ folder)."""
    return paths.folder("models") / MODEL


def model_ready(folder: Path) -> bool:
    """True if the folder has the model files and all 10 voices."""
    return all((folder / name).exists() for name in MODEL_FILES) and all(
        (folder / "voices" / f"{voice_id}.safetensors").exists() for _, voice_id in VOICE_NAMES.values())


def ensure_model(say=print) -> Path:
    """Make sure the model is in ~/.jarvis/models: already there, or downloaded (~66 MB, pinned revisions).
    Called by setup.py (eval.run fetch), never during a turn."""
    target = model_dir()
    if model_ready(target):
        return target
    from huggingface_hub import hf_hub_download

    temp = target.with_name(f".{MODEL}.tmp")  # fill a temp folder, rename at the end: never a half model
    shutil.rmtree(temp, ignore_errors=True)
    say(f"downloading the voice model from {MODEL_REPO} (~66 MB)")
    for name in MODEL_FILES:
        hf_hub_download(MODEL_REPO, name, revision=MODEL_REVISION, local_dir=str(temp))
    for _, voice_id in VOICE_NAMES.values():
        hf_hub_download(VOICE_REPO, f"voices/{voice_id}.safetensors", revision=VOICE_REVISION, local_dir=str(temp))
    shutil.rmtree(temp / ".cache", ignore_errors=True)  # huggingface_hub's own bookkeeping, not needed
    if not model_ready(temp):
        raise RuntimeError("the voice model is incomplete after downloading")
    shutil.rmtree(target, ignore_errors=True)
    temp.rename(target)
    return target


def speed_delta(speed: float) -> float:
    """Asked speed (0.8-1.25) -> Phonon's duration_delta, from the measured table."""
    speeds, deltas = zip(*SPEED_TO_DELTA, strict=True)
    return round(float(np.interp(speed, speeds, deltas)), 3)


# ---------- the voice ----------

class Voice:
    """A loaded Phonon model with one chosen voice and speed (steps: Supertonic's quality, kept but unused)."""

    engine, hindi = ENGINE, HINDI  # read by services/speaking.py and the UIs (D237)
    phrases = FIXED_PHRASES  # warmed one at a time after a voice change (services/speaking.py, F341)

    def __init__(self, name: str = "M1", steps: int = 8, speed: float = 1.0):
        """Load the model and the 10 voices (about 1.5 s), and warm it up so the first real sentence isn't slow."""
        import ptts

        start = time.perf_counter()
        folder = ensure_model(logger.info)
        ptts.set_num_threads(THREADS)
        self.tts = ptts.TTS(str(folder), lang="en", quant="q8")
        for slot, (_, voice_id) in VOICE_NAMES.items():
            self.tts.add_voice(slot, str(folder / "voices" / f"{voice_id}.safetensors"))
        self.rate = int(self.tts.sample_rate)
        # fixed phrases, by cache key (voice, quality, speed and text): F341 keeps them across voice changes, so
        # switching back to a voice (a character's) costs nothing
        self.memory: dict[str, np.ndarray] = {}
        self.speed = -1.0  # set by configure(); -1 so the first configure() always sets the condition
        self.configure(name, steps, speed)
        self.tts.synth("Ready.", voice=self.name)  # warm-up
        self.load_ms = round((time.perf_counter() - start) * 1000, 1)
        logger.info("voice %s (%s) loaded in %.0f ms", name, VOICE_NAMES[name][0], self.load_ms)

    def configure(self, name: str | None = None, steps: int | None = None, speed: float | None = None) -> None:
        """Change voice or speed. The phrases in memory are keyed by these settings, so they stay for the next
        time (F341). steps is Supertonic's quality: noted (the UIs read it back) but it changes nothing here."""
        if steps is not None:
            self.steps = int(steps)
        if name is not None:
            if name not in VOICE_NAMES:
                raise ValueError(f"unknown voice {name!r}; choose one of {', '.join(VOICES)}")
            self.name = name
        if speed is not None:
            speed = max(SPEED_MIN, min(float(speed), SPEED_MAX))
            if speed != self.speed:
                self.tts.set_conditions({"duration_delta": speed_delta(speed)})
            self.speed = speed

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
        """Run Phonon once on one clause (the ~60 ms per second of speech part), trimmed and kept below PEAK."""
        samples = trim(np.asarray(self.tts.synth(text, voice=self.name), np.float32).reshape(-1), self.rate)
        peak = float(np.abs(samples).max()) if samples.size else 0.0
        if peak > PEAK:  # never let a loud clip clip
            samples *= PEAK / peak
        return samples

    def _key(self, text: str) -> str:
        """Cache file name: the same text with the same settings always maps to the same file."""
        return hashlib.sha1(f"{CACHE_VERSION}|{self.name}|{self.speed}|{text}".encode()).hexdigest()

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
