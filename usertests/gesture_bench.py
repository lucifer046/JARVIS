"""Gesture pointer benchmark (D154): Kayra's 30 Hz stabiliser against Jarvis's glide, on simulated hands.

  python usertests/gesture_bench.py              the comparison table (both motions, the same hands, 5 seeds)
  python usertests/gesture_bench.py --tune       search the glide's settings for the best score (a minute)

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

def run(kind: str, scenario: str, settings=None, seed: int = 0) -> dict:
    """Simulate one scenario with Kayra's stabiliser (kind "kayra") or the glide; return the metrics."""
    from jarvis.services.gesture.config import GestureConfig
    from jarvis.services.gesture.filters import PointerStabilizer
    from jarvis.services.gesture.motion import Glide, GlideSettings

    rng = random.Random(seed)
    duration, palm, stop_at = hand_path(scenario)
    config = GestureConfig()
    pointer = SimPointer()
    if kind == "kayra":
        engine, region = PointerStabilizer(config, pointer.screen_size()), (config.region_x, config.region_top,
                                                                             config.region_bottom)
    else:
        s = settings or GlideSettings()
        engine, region = Glide(config, pointer, s, threaded=False), (s.region_x, s.region_top, s.region_bottom)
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
        else:  # the palm anchor, stamped with the capture time
            point = (px + shake[0] + tremor + rng.gauss(0, KNUCKLE_NOISE * ANCHOR_SPREAD),
                     py + shake[1] + rng.gauss(0, KNUCKLE_NOISE * ANCHOR_SPREAD))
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
    from jarvis.services.gesture.motion import GlideSettings

    base, results = GlideSettings(), []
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


def main() -> int:
    """The comparison table, or --tune."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tune", action="store_true", help="search the glide's settings")
    if parser.parse_args().tune:
        tune()
        return 0
    old, new = score("kayra"), score("glide")
    print(f"{'':18}{'Kayra (30 Hz)':>15}{'Glide':>12}")
    for name in old:
        print(f"{name:18}{old[name]:15.2f}{new[name]:12.2f}")
    print(f"{'score (lower=better)':18}{cost(old):13.2f}{cost(new):12.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
