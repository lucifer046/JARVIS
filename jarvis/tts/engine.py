"""Which voice model this computer uses: Supertonic 3 (strong CPUs, Hindi) or Phonon 31M (weak CPUs, English; D237).

    facts = machine()                 # cores, RAM, AVX2 and a one-second Python speed test
    name, why = pick(facts)           # ("phonon", "2 CPU threads") on a dual-core laptop
    voice_module = module(current())  # jarvis.tts.supertonic or jarvis.tts.phonon, for the daemon

`python setup.py` asks pick() once, installs only that engine's library and model, and saves the answer as the
setting voice.engine. `python setup.py --voice phonon|supertonic|auto` changes it later.
Standard library only (and core/paths.py, which is too): setup.py imports this file before any library is installed.
"""

import importlib
import importlib.util
import os
import subprocess
import time
import tomllib
from pathlib import Path

from jarvis.core import paths, platform

ENGINES = ("supertonic", "phonon")
LIBRARIES = {"supertonic": "supertonic", "phonon": "ptts"}  # engine -> the Python package it needs
RATES = {"supertonic": 44100, "phonon": 24000}  # each model's own sample rate: the speaker opens at it
VOICES = [f"{gender}{n}" for gender in "FM" for n in range(1, 6)]  # the 10 slots both engines have (F1-F5, M1-M5)

# ---------- what counts as a weak computer (first guesses, from the Ryzen 9 8945HS, 2026-12-05) ----------
# Supertonic at 8 steps on 2 of the Ryzen's cores: 790 ms a clause; a cheap dual-core core is 3-5x slower, so the
# pause between sentences would be seconds. Phonon needs about a third of Supertonic's work and half its RAM.
MIN_THREADS = 6  # 4 threads or fewer (2 cores with hyper-threading, or 4 small cores) -> Phonon
MIN_RAM_GB = 6  # under 6 GB in total (a 4 GB laptop) -> Phonon: Supertonic needs ~500 MB beside Chrome
SLOW_LOOP_MS = 40  # the speed test takes 12-16 ms on the Ryzen 9; over 40 ms (~3x slower a core) -> Phonon


def machine() -> dict:
    """The facts pick() decides on: logical CPU threads, total RAM in GB, AVX2 or not, and the speed test in ms."""
    return {"threads": os.cpu_count() or 1, "ram_gb": _ram_gb(), "avx2": _has_avx2(), "loop_ms": speed_test()}


def pick(facts: dict) -> tuple[str, str]:
    """(engine, reason) for these facts. Any one weak sign is enough for Phonon: each one alone makes Supertonic
    slow enough to leave pauses between sentences."""
    reasons = []
    if facts["threads"] < MIN_THREADS:
        reasons.append(f"{facts['threads']} CPU threads")
    if facts["ram_gb"] and facts["ram_gb"] < MIN_RAM_GB:  # 0 = unknown: never a reason on its own
        reasons.append(f"{facts['ram_gb']} GB of RAM")
    if not facts["avx2"]:
        reasons.append("no AVX2 in the CPU (both models run much slower without it)")
    if facts["loop_ms"] > SLOW_LOOP_MS:
        reasons.append(f"a slow CPU core ({facts['loop_ms']:.0f} ms speed test, {SLOW_LOOP_MS} is the limit)")
    if reasons:
        return "phonon", "; ".join(reasons)
    return "supertonic", (f"{facts['threads']} CPU threads, {facts['ram_gb']} GB of RAM, AVX2, "
                          f"{facts['loop_ms']:.0f} ms speed test")


def speed_test() -> float:
    """A fixed piece of plain Python, best of 5 tries, in ms (~15 ms on the Ryzen 9). One core's speed, roughly."""
    best = float("inf")
    for _ in range(5):  # the best try: a busy moment (setup is downloading) shouldn't make the CPU look slow
        start = time.perf_counter()
        total = 0
        for i in range(300_000):
            total += i * i % 7
        best = min(best, time.perf_counter() - start)
    return round(best * 1000, 1)


def _ram_gb() -> float:
    """Total RAM in GB from /proc/meminfo, or `sysctl hw.memsize` on a Mac (P3); 0 when it can't be read."""
    if platform.system() == "macos":
        found = _sysctl("hw.memsize")  # bytes
        return round(int(found) / 1024 ** 3, 1) if found.isdigit() else 0
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return round(int(line.split()[1]) / 1024 / 1024, 1)
    except (OSError, ValueError, IndexError):
        pass
    return 0


def _has_avx2() -> bool:
    """True if the CPU has AVX2 (/proc/cpuinfo flags). Unknown counts as yes: a missing file is no proof of weakness.
    On a Mac (P3): Apple Silicon has no AVX2 but its own vector unit, on which both models run well, so yes; an Intel
    Mac is asked with sysctl."""
    if platform.system() == "macos":
        if os.uname().machine == "arm64":
            return True
        features = _sysctl("machdep.cpu.leaf7_features").split()
        return not features or "AVX2" in features
    try:
        text = Path("/proc/cpuinfo").read_text()
    except OSError:
        return True
    flags = next((line for line in text.splitlines() if line.startswith("flags")), "")
    return not flags or "avx2" in flags.split()


def _sysctl(name: str) -> str:
    """One macOS system value (`sysctl -n name`), '' when it can't be read."""
    try:
        return subprocess.run(["sysctl", "-n", name], capture_output=True, text=True, timeout=5,
                              check=False).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


# ---------- the saved choice and what is installed ----------

def saved() -> str:
    """The setting voice.engine from config.toml: "supertonic", "phonon", or "auto" (not decided yet).
    Read with tomllib, not core/config.py: setup.py calls this before tomlkit is installed."""
    try:
        with paths.config_file().open("rb") as file:
            value = tomllib.load(file).get("voice", {}).get("engine", "auto")
    except (OSError, tomllib.TOMLDecodeError):
        return "auto"
    return value if value in ENGINES else "auto"


def installed(name: str) -> bool:
    """True if that engine's Python library is installed (setup.py installs only the chosen one)."""
    return importlib.util.find_spec(LIBRARIES[name]) is not None


def current() -> str | None:
    """The engine the daemon loads: the saved one if its library is installed, else whichever is installed
    (Supertonic first), else None (no voice library at all: the voice is unavailable)."""
    choice = saved()
    if choice in ENGINES and installed(choice):
        return choice
    return next((name for name in ENGINES if installed(name)), None)


def module(name: str):
    """jarvis.tts.supertonic or jarvis.tts.phonon. Both give Voice, VOICES, ensure_model() and model_ready()."""
    if name not in ENGINES:
        raise ValueError(f"unknown voice engine {name!r}; choose one of {', '.join(ENGINES)}")
    return importlib.import_module(f"jarvis.tts.{name}")


def rate() -> int:
    """The sample rate the speaker opens at: the engine that will load (Supertonic's 44.1 kHz if none)."""
    return RATES[current() or "supertonic"]
