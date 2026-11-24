"""Gesture pointer benchmark (D154, D164): Kayra's 30 Hz stabiliser, the D154 glide and the D164 glide (the palm
centre, settings tuned on the owner's recorded hand too), on simulated hands or on your own recording.

  python usertests/gesture_bench.py              the comparison table (every motion, the same hands, 5 seeds)
  python usertests/gesture_bench.py --tune       search the glide's settings for the best score (a minute)
  python usertests/gesture_bench.py --recording ~/.jarvis/data/gesture-recordings/still.jsonl
                                                 replays YOUR recorded hand (usertests/gesture.py --record) through
                                                 every motion: a still recording gives the real rest jitter, a
                                                 slow pan the real wobble and lag

No camera and no real pointer: a simulated hand is "seen" 30 times a second with MediaPipe-like noise (a whole-
hand shake, per-landmark noise that is larger at the fingertip than at the knuckles, a 9 Hz tremor), the camera's
timing jitter and the detector's delay, and drawn on a 120 Hz screen at 2x scale (this laptop). Measured per run:
  rest jitter   how far a still hand's pointer wanders (px RMS)      moves/s at rest   pointer events a still hand
  pan wobble    how uneven a slow steady move looks (0 = perfectly even; Kayra's 30 Hz steps score about 1.7)
  pan lag       how far behind a steady move the pointer is (ms)    circle error      px RMS off a circling hand
  overshoot     px past the end of a quick flick                    settle            ms until it stays within 2 px
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import itertools  # noqa: E402
import math  # noqa: E402
import random  # noqa: E402
import statistics  # noqa: E402
from dataclasses import replace  # noqa: E402

SCREEN = (1440.0, 900.0)  # this laptop in layout pixels (2880x1800 at 2x)
REFRESH = 120.0
FPS = 30.0
# MediaPipe-like noise, in frame widths (Kayra measured 1.5-3 px RMS at the fingertip in a 640 px frame)
SHAKE, TIP_NOISE, KNUCKLE_NOISE, TREMOR = 0.0010, 0.0030, 0.0014, 0.0006
ANCHOR_SPREAD = math.sqrt(0.45 ** 2 + 0.35 ** 2 + 0.20 ** 2)  # the palm anchor averages three knuckle-like points
PALM_SPREAD = 1 / math.sqrt(5)  # D164: the palm centre is the plain mean of five palm points
TIP_ABOVE = 0.12  # the fingertip sits this far above the palm in the frame


# ---------- the simulated hand ----------

def hand_path(scenario: str):
    """(duration s, palm position at time t in frame fractions, the moment the move ends or None)."""
    centre = (0.5, 0.5)
    if scenario == "rest":
        return 3.0, lambda t: centre, None
    if scenario == "pan":  # 0.03 frame widths a second: a slow, careful move (~60 px/s on screen)
        return 3.5, lambda t: (centre[0] - 0.045 + 0.03 * max(t - 0.5, 0.0), centre[1]), None
    if scenario == "circle":  # radius 0.08, one turn in 2 s
        return 4.0, lambda t: (centre[0] + 0.08 * math.cos(math.pi * t), centre[1] + 0.08 * math.sin(math.pi * t)), \
            None

    def flick(t):  # 0.25 frame widths in 0.25 s (a quick reach), then still
        u = min(max((t - 0.5) / 0.25, 0.0), 1.0)
        return centre[0] - 0.125 + 0.25 * u * u * (3 - 2 * u), centre[1]
    return 2.0, flick, 0.75


class SimPointer:
    """The pointer with the calls both stabilisers make; remembers where it was put."""
    enabled = True

    def __init__(self):
        self.at = (SCREEN[0] / 2, SCREEN[1] / 2)

    def screen_size(self):
        return int(SCREEN[0]), int(SCREEN[1])

    def move(self, x, y):
        self.at = (int(x), int(y))  # Kayra's pointer moves in whole pixels

    def move_exact(self, x, y):
        self.at = (x, y)

    def position(self):
        return self.at

    def refresh_rate(self):
        return REFRESH

    def pixel_step(self):
        return 0.5  # one physical pixel at 2x


def to_screen(x: float, y: float, region: tuple) -> tuple[float, float]:
    """A frame point on the screen through a region box (x margin, top, bottom), clamped like both stabilisers."""
    rx, top, bottom = region
    u = (min(max(x, rx), 1 - rx) - rx) / (1 - 2 * rx)
    v = (min(max(y, top), 1 - bottom) - top) / (1 - top - bottom)
    return u * SCREEN[0], v * SCREEN[1]


# ---------- one run ----------

def motion(kind: str):
    """The glide settings of a named motion: "glide" = D154 exactly (knuckle anchor, its tuned numbers), "palm" =
    today's defaults (D164: the palm centre, tuned on the owner's recorded hand and these simulated hands)."""
    from jarvis.services.gesture.motion import GlideSettings

    base = GlideSettings()
    if kind == "glide":
        return replace(base, aim="anchor", min_cutoff=0.7, band_px=2.5, spring_hz=18.0)
    return base


def run(kind: str, scenario: str, settings=None, seed: int = 0) -> dict:
    """Simulate one scenario with Kayra's stabiliser (kind "kayra") or a glide motion; return the metrics."""
    from jarvis.services.gesture.config import GestureConfig
    from jarvis.services.gesture.filters import PointerStabilizer
    from jarvis.services.gesture.motion import Glide

    rng = random.Random(seed)
    duration, palm, stop_at = hand_path(scenario)
    config = GestureConfig()
    pointer = SimPointer()
    if kind == "kayra":
        engine, region = PointerStabilizer(config, pointer.screen_size()), (config.region_x, config.region_top,
                                                                             config.region_bottom)
    else:
        s = settings or motion(kind)
        engine, region = Glide(config, pointer, s, threaded=False), (s.region_x, s.region_top, s.region_bottom)
        spread = ANCHOR_SPREAD if s.aim == "anchor" else PALM_SPREAD
    phase = rng.uniform(0, 2 * math.pi)
    # 1. the camera's frames: captured on a jittery 30 Hz clock, ready after the detector's delay
    frames, k = [], 0
    while (captured := k / FPS + rng.gauss(0, 0.002)) < duration:
        ready = captured + rng.uniform(0.008, 0.016)
        px, py = palm(captured)
        shake = (rng.gauss(0, SHAKE), rng.gauss(0, SHAKE))
        tremor = TREMOR * math.sin(2 * math.pi * 9 * captured + phase)
        if kind == "kayra":  # the fingertip, stamped when processing started (Kayra's monotonic())
            point = (px + shake[0] + tremor + rng.gauss(0, TIP_NOISE), py - TIP_ABOVE + shake[1]
                     + rng.gauss(0, TIP_NOISE))
            stamp = captured + rng.uniform(0.0, 0.012)
        else:  # the palm anchor or the palm centre, stamped with the capture time
            point = (px + shake[0] + tremor + rng.gauss(0, KNUCKLE_NOISE * spread),
                     py + shake[1] + rng.gauss(0, KNUCKLE_NOISE * spread))
            stamp = captured
        frames.append((ready, stamp, point))
        k += 1
    # 2. the screen: 120 refreshes a second; frames are handed over when ready
    out, truth, times = [], [], []
    tick, i = 0, 0
    while (now := tick / REFRESH) < duration:
        while i < len(frames) and frames[i][0] <= now:
            _ready, stamp, (x, y) = frames[i]
            moved = engine.update(stamp, x, y, 0.15)
            if kind == "kayra" and moved is not None:
                pointer.move(*moved)
            i += 1
        if kind != "kayra":
            engine.tick(now)
        tx, ty = palm(now)
        out.append(pointer.at)
        truth.append(to_screen(tx, ty - (TIP_ABOVE if kind == "kayra" else 0.0), region))
        times.append(now)
        tick += 1
    return measure(scenario, times, out, truth, stop_at)


# ---------- the numbers ----------

def measure(scenario: str, times, out, truth, stop_at) -> dict:
    """The metrics of one run (see the file's docstring)."""
    if scenario == "rest":
        held = [p for t, p in zip(times, out, strict=True) if t >= 0.6]
        mx, my = statistics.fmean(p[0] for p in held), statistics.fmean(p[1] for p in held)
        changes = sum(1 for a, b in itertools.pairwise(held) if a != b)
        return {"rest jitter px": math.sqrt(statistics.fmean((p[0] - mx) ** 2 + (p[1] - my) ** 2 for p in held)),
                "moves/s at rest": changes / (times[-1] - 0.6)}
    if scenario == "pan":
        window = [(t, p, q) for t, p, q in zip(times, out, truth, strict=True) if t >= 1.2]
        steps = [b[1][0] - a[1][0] for a, b in itertools.pairwise(window)]
        speed = (window[-1][2][0] - window[0][2][0]) / (window[-1][0] - window[0][0])
        lag = statistics.fmean(q[0] - p[0] for _t, p, q in window) / speed * 1000
        return {"pan wobble": statistics.pstdev(steps) / max(statistics.fmean(steps), 1e-9), "pan lag ms": lag}
    if scenario == "circle":
        pairs = [(p, q) for t, p, q in zip(times, out, truth, strict=True) if t >= 1.0]
        return {"circle error px": math.sqrt(statistics.fmean((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2
                                                              for p, q in pairs))}
    final = truth[-1]
    after = [(t, p) for t, p in zip(times, out, strict=True) if t >= stop_at]
    overshoot = max(max(p[0] - final[0], 0.0) for _t, p in after)
    # settled = from the refresh after the LAST one that was more than 2 px off the final point
    off = [n for n, (_t, p) in enumerate(after) if abs(p[0] - final[0]) > 2.0]
    settle = after[min(off[-1] + 1, len(after) - 1)][0] if off else stop_at
    return {"overshoot px": overshoot, "settle ms": (settle - stop_at) * 1000}


SCENARIOS = ("rest", "pan", "circle", "flick")


def score(kind: str, settings=None, seeds=range(5)) -> dict:
    """Every metric averaged over the scenarios' seeds."""
    totals: dict = {}
    for scenario in SCENARIOS:
        for seed in seeds:
            for name, value in run(kind, scenario, settings, seed).items():
                totals.setdefault(name, []).append(value)
    return {name: statistics.fmean(values) for name, values in totals.items()}


def cost(m: dict) -> float:
    """One number to minimise when tuning: stillness and evenness first, then lag, overshoot and settling."""
    return (6 * m["rest jitter px"] + 0.3 * m["moves/s at rest"] + 12 * m["pan wobble"] + 0.08 * abs(m["pan lag ms"])
            + 0.4 * m["circle error px"] + 3 * m["overshoot px"] + 0.01 * m["settle ms"])


def tune() -> None:
    """Grid search over the glide's main settings; prints the best few."""
    base, results = motion("glide"), []
    for cutoff, beta, d_cut, band, spring, cap, gate in itertools.product(
            (0.7, 0.9, 1.2), (5.0, 8.0, 12.0), (3.0, 4.0, 6.0), (2.0, 2.5, 3.0), (11.0, 14.0, 18.0), (2.0, 3.0, 4.0),
            ((0.04, 0.12), (0.03, 0.09), (0.05, 0.16))):
        settings = replace(base, min_cutoff=cutoff, beta=beta, d_cutoff=d_cut, band_px=band, spring_hz=spring,
                           max_lead_px=cap, move_lo=gate[0], move_hi=gate[1])
        metrics = score("glide", settings, seeds=range(3))
        results.append((cost(metrics), settings, metrics))
    results.sort(key=lambda r: r[0])
    for value, s, m in results[:5]:
        print(f"cost {value:6.2f}  cutoff {s.min_cutoff} beta {s.beta} d {s.d_cutoff} band {s.band_px} spring "
              f"{s.spring_hz} cap {s.max_lead_px} gate {s.move_lo}-{s.move_hi}  "
              + "  ".join(f"{k} {v:.2f}" for k, v in m.items()))


KINDS = (("kayra", "Kayra 30 Hz"), ("glide", "Glide D154"), ("palm", "Glide D164"))


# ---------- your recorded hand (D164) ----------

def replay(rows: list, kind: str) -> dict:
    """Feed a recording through one glide motion on a 120 Hz screen. A still hand: rest jitter and moves a second;
    a moving one: pan wobble and the lag behind a smoothed copy of the same path (no true path exists)."""

    from jarvis.services.gesture.config import GestureConfig
    from jarvis.services.gesture.motion import Glide

    s = motion(kind)
    pointer, start = SimPointer(), rows[0]["t"]
    engine = Glide(GestureConfig(), pointer, s, threaded=False)
    key = "anchor" if s.aim == "anchor" else "palm"
    times, out, i, tick = [], [], 0, 0
    while (now := tick / REFRESH) < rows[-1]["t"] - start:
        while i < len(rows) and rows[i]["t"] - start <= now:
            engine.update(rows[i]["t"] - start, *rows[i][key], rows[i]["scale"])
            i += 1
        engine.tick(now)
        times.append(now)
        out.append(pointer.at)
        tick += 1
    raw = [r[key] for r in rows]
    spread = max(max(p[0] for p in raw) - min(p[0] for p in raw), max(p[1] for p in raw) - min(p[1] for p in raw))
    held = [p for t, p in zip(times, out, strict=True) if t >= 0.6]
    result = {}
    if spread < 0.03:  # a still hand: how much the point itself jitters, before any filter (frame widths, %)
        result["raw jitter (frame %)"] = 100 * math.sqrt(statistics.pvariance([p[0] for p in raw])
                                                         + statistics.pvariance([p[1] for p in raw]))
        mx, my = statistics.fmean(p[0] for p in held), statistics.fmean(p[1] for p in held)
        result["rest jitter px"] = math.sqrt(statistics.fmean((p[0] - mx) ** 2 + (p[1] - my) ** 2 for p in held))
        result["moves/s at rest"] = sum(1 for a, b in itertools.pairwise(held) if a != b) / max(times[-1] - 0.6, 1e-6)
        return result
    steps = [b[0] - a[0] for a, b in itertools.pairwise(held)]
    result["pan wobble"] = statistics.pstdev(steps) / max(abs(statistics.fmean(steps)), 1e-9)
    return result


def show_recording(path: str) -> None:
    """The replay table of one recording, every glide motion side by side."""
    import json

    rows = [json.loads(line) for line in Path(path).expanduser().read_text().splitlines() if line.strip()]
    if len(rows) < 30:
        print(f"only {len(rows)} hand frames in {path}: record at least 2 s with your hand in view")
        return
    kinds = KINDS[1:]  # Kayra's stabiliser follows the fingertip, which the recording doesn't hold
    results = {kind: replay(rows, kind) for kind, _label in kinds}
    print(f"{len(rows)} frames over {rows[-1]['t'] - rows[0]['t']:.1f} s")
    print(f"{'':22}" + "".join(f"{label:>14}" for _kind, label in kinds))
    for name in results[kinds[0][0]]:
        print(f"{name:22}" + "".join(f"{results[kind][name]:14.3f}" for kind, _label in kinds))


def main() -> int:
    """The comparison table, --tune, or --recording."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tune", action="store_true", help="search the D154 glide's settings")
    parser.add_argument("--recording", metavar="FILE", help="replay a recorded hand (usertests/gesture.py --record)")
    args = parser.parse_args()
    if args.recording:
        show_recording(args.recording)
        return 0
    if args.tune:
        tune()
        return 0
    scores = {kind: score(kind) for kind, _label in KINDS}
    print(f"{'':20}" + "".join(f"{label:>14}" for _kind, label in KINDS))
    for name in scores["kayra"]:
        print(f"{name:20}" + "".join(f"{scores[kind][name]:14.2f}" for kind, _label in KINDS))
    print(f"{'score (lower=better)':20}" + "".join(f"{cost(scores[kind]):14.2f}" for kind, _label in KINDS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
