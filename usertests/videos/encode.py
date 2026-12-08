"""A filmed scene -> the website's files: <name>.av1.mp4, <name>.mp4 and <name>.jpg (the poster).

The waits marked in take.json are cut from picture and sound together. AV1 (SVT-AV1, CRF 42) is visually lossless
for this flat UI footage (VMAF about 97 against the master) and is what most browsers play; H.264 is the fallback,
with at most 4 reference frames, because some hardware decoders refuse more (a 1080p H.264 with 16 failed in Chrome).
"""

import json
import os
import subprocess
from pathlib import Path


def ffmpeg(*args: str) -> None:
    """One quiet ffmpeg run (an argument list, a timeout)."""
    # SVT_LOG=1: the AV1 library prints its memory use and settings to the terminal otherwise
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args], check=True, timeout=3600,
                   env={**os.environ, "SVT_LOG": "1"})


def encode(scene: Path, name: str, width: int, poster_at: float, out: Path) -> list[Path]:
    """Cut, then encode both files and the poster into `out`; returns them."""
    take = json.loads((scene / "take.json").read_text())
    # 1. one cut master: what lies outside the waits, re-timed from 0 (picture and sound alike)
    waits = " + ".join(f"between(t,{a:.3f},{b:.3f})" for a, b in take["cuts"]) or "0"
    cut = scene / "cut.mov"
    ffmpeg(
        "-i",
        str(scene / "master.mkv"),
        "-i",
        str(scene / "audio.wav"),
        "-filter_complex",
        f"[0:v]select='not({waits})',setpts=N/30/TB[v];[1:a]aselect='not({waits})',asetpts=N/SR/TB[a]",
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "10",
        "-c:a",
        "pcm_s16le",
        str(cut),
    )
    # 2. the two web files and the poster, `width` wide
    out.mkdir(parents=True, exist_ok=True)
    scale = f"scale={width}:-2:flags=lanczos"
    sound = ["-c:a", "aac", "-b:a", "80k", "-ac", "1", "-movflags", "+faststart"]
    files = [out / f"{name}.av1.mp4", out / f"{name}.mp4", out / f"{name}.jpg"]
    ffmpeg(
        "-i",
        str(cut),
        "-vf",
        scale,
        "-c:v",
        "libsvtav1",
        "-preset",
        "4",
        "-crf",
        "42",
        "-g",
        "300",
        "-svtav1-params",
        "tune=0:enable-overlays=1:scd=1",
        "-pix_fmt",
        "yuv420p",
        *sound,
        str(files[0]),
    )
    ffmpeg(
        "-i",
        str(cut),
        "-vf",
        scale,
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-crf",
        "23",
        "-x264-params",
        "ref=4:bframes=3",
        "-profile:v",
        "high",
        "-pix_fmt",
        "yuv420p",
        *sound,
        str(files[1]),
    )
    ffmpeg("-ss", f"{poster_at:.2f}", "-i", str(cut), "-frames:v", "1", "-vf", scale, "-q:v", "4", str(files[2]))
    return files
