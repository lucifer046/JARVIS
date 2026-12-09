"""The videos' sound: the made-up dialogue in Jarvis's own voice engine, and the mixer that lays the clips out in time.

Jarvis speaks in Supertonic M1 (its own voice); the person talking is Supertonic M5, the deepest male voice, so the
two never sound alike. Lines are rendered clause by clause like the daemon does, with Jarvis's spoken-text rules, into
<work>/audio/<key>.wav, and <work>/audio/lines.json keeps each line's text, length and loudness every 1/30 s (the
deck's meter and the character follow it). The engine runs with JARVIS_HOME in the work folder, so its cache never
touches your ~/.jarvis; the model is linked in from yours.
"""

import json
import os
import time
import wave
from pathlib import Path

import numpy as np

FPS = 30
RATE = 44100
GAP_S = 0.12  # the pause the daemon leaves between clauses
VOICES = {"you": "M5", "jarvis": "M1"}

# key -> (who, text). {name} is the person's name, given at render time (render's `name`: by default the name
# in your own Jarvis settings, so it is never written here); {greeting} follows the clock like the deck's. Other
# names are AGENTS.md's made-up examples.
LINES = {
    # ---------- the desktop demo ----------
    "d0_j": ("jarvis", "{greeting}, {name}. Everything is ready."),
    "d1_you": ("you", "What's my battery?"),
    "d1_j": ("jarvis", "84 percent, about five hours left."),
    "d2_you": ("you", "Open the Jarvis page on GitHub in workspace four."),
    "d2_j": ("jarvis", "GitHub is open on workspace 4."),
    "d3_you": ("you", "Open Files and a terminal side by side on workspace two."),
    "d3_j": ("jarvis", "Done. Files and a terminal, side by side."),
    "d4_you": ("you", "Ask OpenCode to add tests for the parser in demo app."),
    "d4_j": ("jarvis", "OpenCode is on it in demo app. I'll tell you when it's done."),
    "d4_done": ("jarvis", "OpenCode finished. It added tests for the parser, and they all pass."),
    "d4_fail": ("jarvis", "OpenCode finished, but its tests don't pass yet. Have a look when you can."),
    "d5_you": ("you", "Show me my coding agents."),
    "d5_j": (
        "jarvis",
        "Four agents. Claude Code is working, Antigravity is waiting for you, "
        "and Codex and OpenCode are ready for the next task.",
    ),
    "d8_you": ("you", "Remember that the Design Team review moved to Thursday at four."),
    "d8_j": ("jarvis", "Got it. The Design Team review is on Thursday at four."),
    "d9_you": ("you", "Research the best budget wireless earbuds."),
    "d9_j": ("jarvis", "On it. I'll tell you when the report is ready."),
    "d9_done": ("jarvis", "Your report is ready: three picks, from twelve review pages."),
    "d6_you": ("you", "Check for updates."),
    "d6_j": ("jarvis", "Version 0.1.43 is ready, with six changes. Press Install when you like."),
    "d6_inst": ("jarvis", "Installing version 0.1.43. I'll be right back."),
    "d6_back": ("jarvis", "Updated to version 0.1.43. Everything is back."),
    "d7_you": ("you", "Close all my apps and shut down the computer."),
    "d7_q": ("jarvis", "Close 5 windows and shut down the computer?"),
    "d7_yes": ("you", "Yes."),
    "d7_j": ("jarvis", "Closing everything. Shutting down in five seconds. Say stop to cancel."),
    # ---------- the phone app ----------
    "p1_you": ("you", "Lock my PC in ten minutes."),
    "p1_j": ("jarvis", "Okay. Your PC locks in ten minutes."),
    "p2_you": ("you", "Empty the trash on my PC."),
    "p2_q": ("jarvis", "Empty the trash? Twenty four files go for good."),
    "p2_j": ("jarvis", "Approved on your phone. The trash is empty."),
    # ---------- the hover bot ----------
    "b0_j": ("jarvis", "Jarvis here. At your service."),
    "b1_you": ("you", "Open YouTube and play some lo-fi music."),
    "b1_j": ("jarvis", "Playing lo-fi music on YouTube."),
    "b2_you": ("you", "Remind me to stretch in twenty minutes."),
    "b2_j": ("jarvis", "Done. I'll remind you in twenty minutes."),
    "b3_you": ("you", "Close all my windows."),
    "b3_q": ("jarvis", "Close 6 windows?"),
    "b3_yes": ("you", "Yes."),
    "b3_j": ("jarvis", "Done. Six windows closed."),
}


def greeting(hour: int) -> str:
    """The deck's and the phone's greeting for this hour (greeting() in ui/web/src/jarvis.js), so the spoken
    one matches the screen: the videos are filmed right after the voices are made."""
    if 5 <= hour < 12:
        return "Good morning"
    return "Good afternoon" if 12 <= hour < 17 else "Good evening"


def _save(path: Path, samples: np.ndarray) -> None:
    """Float samples -> a 16-bit mono wav."""
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())


def render(work: Path, models: Path, name: str) -> dict:
    """Render every line (with `name` in place of {name}) and the earcons into <work>/audio; returns the lines'
    info (also kept in lines.json, with the name under "_name" for the scenes)."""
    # 1. a sandbox Jarvis home for the engine, with your downloaded voice model linked in
    home = work / "home"
    (home / "models").mkdir(parents=True, exist_ok=True)
    link = home / "models" / "supertonic-3"
    if not link.exists():
        link.symlink_to(models / "supertonic-3")
    os.environ["JARVIS_HOME"] = str(home)
    from jarvis.audio.output import EARCONS, earcon
    from jarvis.tts import supertonic
    from jarvis.tts.streamer import clauses

    # 2. each line clause by clause, a short pause between clauses, like the daemon
    out = work / "audio"
    out.mkdir(parents=True, exist_ok=True)
    voices = {who: supertonic.Voice(voice, 8, 1.0) for who, voice in VOICES.items()}
    info = {}
    for key, (who, text) in LINES.items():
        text = text.replace("{name}", name).replace("{greeting}", greeting(time.localtime().tm_hour))
        gap = np.zeros(int(RATE * GAP_S), dtype=np.float32)
        parts = []
        for clause in clauses(text):
            parts += [voices[who].synth(clause), gap]
        audio = np.concatenate(parts[:-1]).astype(np.float32)
        _save(out / f"{key}.wav", audio)
        # 3. loudness every frame, scaled to the line's loudest moment (the meter's 0..1)
        step = RATE // FPS
        rms = [float(np.sqrt(np.mean(audio[i : i + step] ** 2))) for i in range(0, len(audio), step)]
        top = max(rms) or 1
        info[key] = {"who": who, "text": text, "dur": len(audio) / RATE, "env": [round(r / top, 3) for r in rms]}
    for sound in EARCONS:
        _save(out / f"earcon_{sound}.wav", earcon(sound, RATE, 0.2))
    info["_name"] = name  # the scenes show the same name the voice says
    (out / "lines.json").write_text(json.dumps(info))
    return info


def load(work: Path) -> dict:
    """The rendered lines' info (run `voices` first)."""
    return json.loads((work / "audio" / "lines.json").read_text())


def mix(work: Path, clips: list[tuple[float, str]], length: float, out: Path) -> None:
    """Every clip at its start time in one mono wav `length` seconds long, peaking at about -1 dB."""
    track = np.zeros(int(length * RATE) + RATE, dtype=np.float32)
    for at, key in clips:
        with wave.open(str(work / "audio" / f"{key}.wav")) as f:
            clip = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32767
        start = int(at * RATE)
        track[start : start + len(clip)] += clip[: max(0, len(track) - start)]
    track = track[: int(length * RATE)]
    track *= 0.89 / max(1e-6, float(np.abs(track).max()))
    _save(out, track)
