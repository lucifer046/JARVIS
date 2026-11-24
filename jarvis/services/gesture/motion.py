"""Glide: Jarvis's cursor motion for hand gestures (D154). It replaces Kayra's 30 Hz stabiliser unless
gesture.motion is "kayra": still when the hand is still, smooth and even when it moves.

    stabilizer = make_stabilizer(config, pointer)       # Glide, or Kayra's PointerStabilizer
    stabilizer.update(capture_time, x, y, hand_scale)   # every camera frame (30 a second): sets the target
    # … the glide thread moves the pointer towards it at the screen's refresh rate (120 a second here)

The path of one camera frame:
  palm centre (features.palm, D164; or D154's features.anchor): steadier than the fingertip, still while you pinch
  -> outlier gate (Kayra's: a jump no hand can make is dropped)
  -> 2-D One Euro filter on CAPTURE times (one cutoff for both axes, so a diagonal move isn't bent)
  -> the screen point (absolute: a box of the camera frame = the screen; relative: the hand's movement x a gain
     that grows with its speed, like a mouse: slow = precise, fast = far)
  -> soft dead-zone ("rubber band": jitter inside band_px is absorbed; a real move drags the band along smoothly,
     never stop-then-jump; the band shrinks to nothing once the hand clearly moves, so it adds no lag then)
  -> target + its velocity
Between frames the glide thread runs a critically damped spring that tracks the target AND its velocity: it settles
without overshoot, adds no lag of its own on a steady move, and fills the screen refreshes between camera frames
(3 of every 4 at 120 Hz), which is what removes the 30 Hz staircase. Between frames the target is carried on along
its velocity, at most max_lead_px, so a hand that stops dead is never overshot by more than that.

Measured on usertests/gesture_bench.py (simulated hands, seeds the tuning never saw), Kayra's stabiliser -> Glide:
rest jitter 3.1 -> 0.6 px, pointer events of a still hand 12 -> 3 a second, pan wobble 2.9 -> 0.7, overshoot after a
flick 5.5 -> 2.3 px, settling 1.2 -> 0.28 s; lag on a slow pan 100 -> 115 ms and on a circling hand +3 px (the
price of stillness: at very slow speeds a real move and the noise look the same).

D164 (2026-11-24): the pointer follows the palm centre (aim palm) and the numbers were re-tuned on the owner's
recorded hand together with the simulated ones (smooth_cutoff 0.9, band_px 5, spring_hz 12): on that recording rest
jitter 2.05 -> 1.52 px and pan wobble 0.70 -> 0.46 against D154. A palm outside the pointer's box can't click
(can_click). A Kalman filter was tried and lost.

Settings ([gesture] in config.toml): motion glide | kayra, pointer_mode absolute | relative, aim palm | anchor,
smooth_cutoff, smooth_beta, band_px, spring_hz, refresh_hz (0 = the monitor's), slow_gain, fast_gain.
"""

import math
import threading
from dataclasses import dataclass

from jarvis.services.gesture.filters import OutlierGate, PointerStabilizer, monotonic
from jarvis.services.gesture.host import env, env_float

GAP_S = 0.15  # samples further apart than this (a frozen pointer during a pinch, a lost hand) restart the filter
VELOCITY_KEEP = 0.45  # how much of the old target velocity each new sample keeps (a light low-pass)
SETTLED_PX = 0.15  # the spring is at rest when it is this close to a still target …
SETTLED_PX_S = 2.0  # … and slower than this (px a second)
EDGE_MARGIN = 0.03  # frame fractions past the pointer's box where a pinch still clicks (D164)


# ---------- settings ----------

@dataclass
class GlideSettings:
    """Every number of the glide. The defaults are the tuned ones: D154 on simulated hands, then D164 on the owner's
    recorded hand and the simulated hands together (min_cutoff 0.7 -> 0.9, band_px 2.5 -> 5, spring_hz 18 -> 12)."""
    pointer_mode: str = "absolute"  # absolute: where the hand is = where the pointer is; relative: like a trackpad
    min_cutoff: float = 0.9  # Hz: smoothing of a still hand (lower = calmer, more lag on slow moves)
    beta: float = 8.0  # how fast the smoothing lets go as the hand speeds up
    d_cutoff: float = 3.0  # Hz: smoothing of the speed estimate the filter uses
    band_px: float = 5.0  # soft dead-zone radius, screen pixels
    spring_hz: float = 12.0  # the glide's natural frequency (higher = snappier, lower = silkier)
    max_extrapolate_ms: float = 45.0  # the target is carried on along its velocity this long after a frame at most …
    max_lead_px: float = 2.0  # … and this far at most (uncapped, a quick flick overshot its stop by ~40 px)
    refresh_hz: float = 0.0  # pointer updates per second; 0 = the focused monitor's refresh rate
    # D164: which point of the hand the pointer follows: palm = the least-squares palm centre (the mean of the wrist
    # and the four knuckles), anchor = D154's weighted knuckles
    aim: str = "palm"
    # the motion gate, in frame widths a second (a still hand's noise reaches ~0.04): from move_lo to move_hi the band
    # shrinks to nothing, so a hand that clearly moves isn't held back by it
    move_lo: float = 0.03
    move_hi: float = 0.09
    # absolute mode: the box of the camera frame the PALM moves in (the palm sits lower than Kayra's fingertip)
    region_x: float = 0.16
    region_top: float = 0.22
    region_bottom: float = 0.24
    # relative mode: gain = the absolute gain x a factor from slow_gain (precise) to fast_gain (far), by hand speed
    slow_gain: float = 0.45
    fast_gain: float = 1.6
    slow_speed: float = 0.04  # frame widths a second at or below which the slow gain applies
    fast_speed: float = 0.6  # … at or above which the fast gain applies

    @classmethod
    def from_env(cls):
        """The settings from [gesture] (GESTURE_* names, see host.env), each clamped to a sane range."""
        mode = str(env("GESTURE_POINTER_MODE", "absolute") or "absolute").strip().lower()
        return cls(
            pointer_mode=mode if mode in ("absolute", "relative") else "absolute",
            min_cutoff=env_float("GESTURE_SMOOTH_CUTOFF", cls.min_cutoff, 0.2, 8.0),
            beta=env_float("GESTURE_SMOOTH_BETA", cls.beta, 0.0, 60.0),
            band_px=env_float("GESTURE_BAND_PX", cls.band_px, 0.0, 12.0),
            aim=_choice(env("GESTURE_AIM", cls.aim), ("palm", "anchor"), cls.aim),
            spring_hz=env_float("GESTURE_SPRING_HZ", cls.spring_hz, 2.0, 30.0),
            refresh_hz=env_float("GESTURE_REFRESH_HZ", 0.0, 0.0, 360.0),
            slow_gain=env_float("GESTURE_SLOW_GAIN", cls.slow_gain, 0.1, 2.0),
            fast_gain=env_float("GESTURE_FAST_GAIN", cls.fast_gain, 0.5, 4.0),
        )


def _choice(value, allowed: tuple, default: str) -> str:
    """A word setting: one of `allowed` (any case), else the default."""
    word = str(value or "").strip().lower()
    return word if word in allowed else default


def make_stabilizer(config, pointer):
    """The cursor motion the settings ask for: Glide (default) or Kayra's original PointerStabilizer."""
    if str(env("GESTURE_MOTION", "glide") or "glide").strip().lower() == "kayra":
        return PointerStabilizer(config, pointer.screen_size())
    return Glide(config, pointer, GlideSettings.from_env())


# ---------- the filter ----------

def _alpha(dt: float, cutoff: float) -> float:
    """One Euro's smoothing factor for a step of dt seconds at this cutoff frequency."""
    tau = 1.0 / (2.0 * math.pi * cutoff)
    return 1.0 / (1.0 + tau / dt)


def _smooth(edge0: float, edge1: float, value: float) -> float:
    """0 below edge0, 1 above edge1, a smooth S-curve between."""
    u = min(max((value - edge0) / max(edge1 - edge0, 1e-9), 0.0), 1.0)
    return u * u * (3.0 - 2.0 * u)


class OneEuro2D:
    """Casiez's One Euro filter on a 2-D point with ONE cutoff from the point's speed (one per axis would smooth a
    diagonal move's two axes differently and bend its path)."""

    def __init__(self, min_cutoff: float, beta: float, d_cutoff: float):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.reset()

    def reset(self) -> None:
        """Forget the history: the next sample is taken as it is."""
        self.t = None
        self.x = self.y = 0.0
        self.vx = self.vy = 0.0

    def __call__(self, t: float, x: float, y: float) -> tuple[float, float]:
        """The filtered point for a sample taken at time t."""
        if self.t is None:
            self.t, self.x, self.y = t, x, y
            return x, y
        dt = t - self.t
        if dt <= 0:
            return self.x, self.y  # a repeated timestamp: nothing new
        a_d = _alpha(dt, self.d_cutoff)
        self.vx += a_d * ((x - self.x) / dt - self.vx)
        self.vy += a_d * ((y - self.y) / dt - self.vy)
        a = _alpha(dt, self.min_cutoff + self.beta * math.hypot(self.vx, self.vy))
        self.x += a * (x - self.x)
        self.y += a * (y - self.y)
        self.t = t
        return self.x, self.y

    @property
    def speed(self) -> float:
        """The filtered speed, frame widths a second."""
        return math.hypot(self.vx, self.vy)


# ---------- the glide ----------

class Glide:
    """The stabiliser the controller uses (the same calls as Kayra's PointerStabilizer). update() only sets a target
    and returns None; the glide thread moves the pointer itself, through the PointerController, so gesture off (or a
    question being open, host.hold) stops it at once."""

    def __init__(self, config, pointer, settings: GlideSettings, threaded: bool = True):
        """threaded=False: no glide thread; the caller calls tick() itself (the benchmark and the tests)."""
        self.config, self.pointer, self.s, self.threaded = config, pointer, settings, threaded
        self.screen_w, self.screen_h = pointer.screen_size()
        self.filter = OneEuro2D(settings.min_cutoff, settings.beta, settings.d_cutoff)
        self._gate = OutlierGate(config.outlier_scales_per_s, config.max_consecutive_outliers)
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = None
        self.dropped_outliers = self.deadzone_holds = self.speed_clamps = 0  # telemetry, as Kayra's
        self._sent = None  # the last point sent to the pointer
        self._pos = None  # where the glide is (screen px), and how fast it moves
        self._vel = (0.0, 0.0)
        self._ticked = None  # when the glide last stepped
        self._forget()

    # ---------- the controller's calls ----------

    def aim(self, features) -> tuple[float, float]:
        """The point of the hand the pointer follows: the palm centre (D164) or D154's weighted anchor."""
        return features.palm if self.s.aim == "palm" else features.anchor

    def can_click(self, features) -> bool:
        """May this frame click? Not while the palm is outside the box of the camera picture that maps to the screen
        (with EDGE_MARGIN to spare): found on the owner's recording (D164), lowering the hand out of the picture
        curled the fingers into a pinch and clicked twice."""
        x, y = self.aim(features)
        s = self.s
        return (s.region_x - EDGE_MARGIN <= x <= 1.0 - s.region_x + EDGE_MARGIN
                and s.region_top - EDGE_MARGIN <= y <= 1.0 - s.region_bottom + EDGE_MARGIN)

    def reset(self) -> None:
        """The hand is gone: stop carrying the target on, keep the pointer where it is."""
        with self._lock:
            self._forget()

    def reacquire(self) -> None:
        """The hand came back: drop the filter history (the pointer then glides to the hand, never jumps)."""
        with self._lock:
            self.filter.reset()
            self._gate.reset()
            self._last = None

    def update(self, t: float, nx: float, ny: float, hand_scale: float):
        """One camera sample (t = when the frame was captured). Sets the glide's target; always returns None."""
        with self._lock:
            accepted, jumped = self._gate.check(t, nx, ny, hand_scale)
            if not accepted:
                self.dropped_outliers += 1
                return None
            if jumped or (self.filter.t is not None and t - self.filter.t > GAP_S):
                self.filter.reset()  # stale history (a pinch froze the pointer, a glitch): start from this sample
                self._last = None
            fx, fy = self.filter(t, nx, ny)
            point = self._screen_point(t, fx, fy)
            if point is not None:
                moving = _smooth(self.s.move_lo, self.s.move_hi, self.filter.speed)  # 0 = still, 1 = moving
                self._band(t, point, self.s.band_px * (1.0 - moving))
            self._last = (t, fx, fy)
        self._wake.set()
        self._ensure_thread()
        return None

    def close(self) -> None:
        """Stop the glide thread (gesture off, or a new stabiliser replaces this one)."""
        self._stop.set()
        self._wake.set()
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)

    @property
    def last_point(self):
        """Where the glide has put the pointer (screen px), or None."""
        return self._pos

    @property
    def velocity(self) -> float:
        """The filtered hand speed in frame widths a second (telemetry)."""
        return self.filter.speed

    # ---------- the stages ----------

    def _forget(self) -> None:
        """Forget the hand. The target becomes where the glide is now, so it comes to rest there."""
        self.filter.reset()
        self._gate.reset()
        self._last = None  # (time, filtered x, filtered y) of the previous sample
        self._target_vel = (0.0, 0.0)
        self._target_t = None
        self._held = self._pos  # the band's point = the target (screen px)

    def _screen_point(self, t: float, fx: float, fy: float):
        """The filtered hand point on the screen (absolute), or the target moved by the hand's movement times a
        speed-dependent gain (relative; None for the first sample, which only sets where movement counts from)."""
        s = self.s
        x0, x1 = s.region_x, 1.0 - s.region_x
        y0, y1 = s.region_top, 1.0 - s.region_bottom
        gain_x, gain_y = self.screen_w / max(x1 - x0, 1e-6), self.screen_h / max(y1 - y0, 1e-6)
        if s.pointer_mode == "absolute":
            return (min(max(fx, x0), x1) - x0) * gain_x, (min(max(fy, y0), y1) - y0) * gain_y
        if self._last is None:
            if self._held is None:  # nothing yet: relative movement starts from where the pointer is
                self._held = self._pos = self._pointer_now() or (self.screen_w / 2.0, self.screen_h / 2.0)
            return None
        _last_t, lx, ly = self._last
        factor = s.slow_gain + (s.fast_gain - s.slow_gain) * _smooth(s.slow_speed, s.fast_speed, self.filter.speed)
        hx, hy = self._held
        return (min(max(hx + (fx - lx) * gain_x * factor, 0.0), self.screen_w - 1.0),
                min(max(hy + (fy - ly) * gain_y * factor, 0.0), self.screen_h - 1.0))

    def _band(self, t: float, point: tuple[float, float], radius: float) -> None:
        """The soft dead-zone: the held point follows `point` only beyond `radius` px. Then the target and its
        velocity are set from the held point."""
        if self._held is None:
            self._held = point
        hx, hy = self._held
        ex, ey = point[0] - hx, point[1] - hy
        distance = math.hypot(ex, ey)
        if distance > radius:  # a real move: dragged along, continuously (never stop-then-jump)
            follow = (distance - radius) / distance  # distance > radius >= 0: never a division by 0
            hx, hy = hx + ex * follow, hy + ey * follow
        else:
            self.deadzone_holds += 1
        if self._target_t is not None and t > self._target_t:
            dt = t - self._target_t
            keep = VELOCITY_KEEP
            self._target_vel = (keep * self._target_vel[0] + (1 - keep) * (hx - self._held[0]) / dt,
                                keep * self._target_vel[1] + (1 - keep) * (hy - self._held[1]) / dt)
        self._held, self._target_t = (hx, hy), t
        if self._pos is None:  # the first target: the glide starts where the pointer is, never a jump
            self._pos = self._pointer_now() or self._held

    def _pointer_now(self):
        """Where the real pointer is (floats), or None when it can't be read."""
        try:
            x, y = self.pointer.position()
            return float(x), float(y)
        except Exception:  # an injector that can't say (tests, the null pointer): start at the target instead
            return None

    # ---------- the glide thread ----------

    def _ensure_thread(self) -> None:
        """Start the glide thread with the first sample (a stabiliser that is never fed never starts one)."""
        if self.threaded and self._thread is None and not self._stop.is_set():
            self._thread = threading.Thread(target=self._run, name="jarvis-glide", daemon=True)
            self._thread.start()

    def refresh_hz(self) -> float:
        """Pointer updates a second: the setting, else the monitor's refresh rate (60 to 240)."""
        if self.s.refresh_hz:
            return self.s.refresh_hz
        try:
            return min(max(float(self.pointer.refresh_rate()), 60.0), 240.0)
        except Exception:  # an injector that can't say
            return 120.0

    def _run(self) -> None:
        """Tick at the refresh rate while moving; wait on an event while at rest (no CPU when the hand is still)."""
        period = 1.0 / self.refresh_hz()
        next_tick = monotonic()
        while not self._stop.is_set():
            if self.tick(monotonic()):
                next_tick = max(next_tick + period, monotonic())  # an even cadence; never a burst to catch up
                self._stop.wait(max(next_tick - monotonic(), 0.0))
            else:
                self._wake.clear()
                self._wake.wait(0.25)
                self._ticked = None  # after a rest the first step is a fresh one
                next_tick = monotonic()

    def tick(self, now: float) -> bool:
        """One glide step to time `now`: move the spring and send the pointer there when it moved by a physical
        pixel. Returns False when at rest (nothing to do until the next sample)."""
        with self._lock:
            if self._held is None or self._pos is None:
                return False
            if self._target_t is None and self._pos == self._held:  # reset() and already resting there
                return False
            s = self.s
            vx, vy = self._target_vel
            age = now - self._target_t if self._target_t is not None else 1.0
            reach = s.max_extrapolate_ms / 1000.0
            if age > reach:  # no new frame for a while: stop carrying on, settle on the target
                vx = vy = 0.0
            # 1. the target, carried on along its velocity since its frame (capped: a dead stop isn't overshot)
            ax, ay = vx * min(max(age, 0.0), reach), vy * min(max(age, 0.0), reach)
            carried = math.hypot(ax, ay)
            if carried > s.max_lead_px:
                ax, ay = ax * s.max_lead_px / carried, ay * s.max_lead_px / carried
            tx, ty = self._held[0] + ax, self._held[1] + ay
            # 2. one exact step of a critically damped spring on the error relative to the moving target: no
            #    overshoot, no steady lag on a steady move, stable at any step size
            dt = min(max(now - (self._ticked or now - 1.0 / 120.0), 0.0), 0.05)
            self._ticked = now
            omega = 2.0 * math.pi * s.spring_hz
            decay = math.exp(-omega * dt)
            new = []
            for p, u, target, speed in ((self._pos[0], self._vel[0], tx, vx), (self._pos[1], self._vel[1], ty, vy)):
                error, rate = p - target, u - speed
                carry = (rate + omega * error) * dt
                new.append((target + (error + carry) * decay, speed + (rate - omega * carry) * decay))
            (px, ux), (py, uy) = new
            px, py = min(max(px, 0.0), self.screen_w - 1.0), min(max(py, 0.0), self.screen_h - 1.0)
            self._pos, self._vel = (px, py), (ux, uy)
            still = (vx == 0.0 and vy == 0.0) or age > reach
            at_rest = still and math.hypot(px - tx, py - ty) < SETTLED_PX and math.hypot(ux, uy) < SETTLED_PX_S
            if at_rest:
                self._pos, self._vel = (tx, ty), (0.0, 0.0)
        self._send(px, py)
        return not at_rest

    def _send(self, x: float, y: float) -> None:
        """Move the real pointer when the position changed by at least one physical pixel."""
        step = self.pointer.pixel_step()
        point = (round(x / step) * step, round(y / step) * step)
        if point != self._sent and self.pointer.move_exact(*point) is not False:
            self._sent = point  # only once really moved: a pointer disabled meanwhile (a question) catches up after
