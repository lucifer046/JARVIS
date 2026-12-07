"""Seeing the screen: screenshots, reading text with OCR, finding a phrase to click (family L).

    words = screen.read_window()                  # OCR of the focused window: Words with positions
    screen.lines(words)                           # the text in reading order
    screen.find(words, "send", ordinal=1)         # where "Send" is, in screen coordinates
    screen.save_screenshot("screen")              # a picture you asked for (kept, and on the clipboard)
    screen.screen_shot()                          # the focused screen with a grid, for the screen agent (v1.30)
    screen.peek(workspace="2", fmt="jpeg")        # another workspace or one window, for the phone (v1.32, D177)

How text is read (D55): `grim` takes only the focused window, at 2 image pixels per screen point
(sharp text on a normal screen; this laptop is already 2.25×). F264: the window's OWN picture (`grim -T`, its
toplevel id), not the screen where it sits, so a window on top (the answer reader beside the hover bot) can't hide
part of it (12-01: a quiz's options were under the reader); it comes at the window's own scale (2.25 here). When
the focused window is Jarvis's own (you just resized the reader), the window you used before it is read. Then the
picture is turned grey
and, on a dark theme, inverted to dark-on-light — Tesseract reads that ~40 % faster with the same
accuracy (measured on your screen). Tesseract runs on the CPU, ~0.5–0.8 s per window.

Privacy: the pictures Jarvis takes to read the screen are deleted right after reading, and the
text is never written to a log. Jarvis's own overlay is never read or clicked.
"""

import csv
import io
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from jarvis.core import paths
from jarvis.hands import hyprland, tools

SCALE = 2  # image pixels per screen point for OCR
MIN_CONFIDENCE = 50  # Tesseract's own 0-100 score; below this a word is a guess (Kayra used 50 too)
KEEP_SCREENSHOTS = 30  # screenshots you asked for: the newest 30 are kept
OCR_TIMEOUT_S = 20
OWN_LAYER = "jarvis-"  # every layer of Jarvis's own (ui/quickshell/shell.qml): overlay, speech bubble, gallery
#   F35 (11-20 23:01): only "jarvis-overlay" was skipped, so "what's on my screen" read the speech bubble's words
SEE_THROUGH = {"jarvis-input"}  # F47 (11-21): a transparent full-screen layer (only the character's box takes
#   clicks); counting it as "Jarvis's overlay" threw away EVERY word read and refused every click


@dataclass
class Word:
    """One word Tesseract read, with its box in SCREEN coordinates (what the pointer uses)."""
    text: str
    confidence: float
    x: float
    y: float
    w: float
    h: float
    line: tuple  # (block, paragraph, line): words with the same key are on one line

    @property
    def centre(self) -> tuple[int, int]:
        """The middle of the word, where a click should land."""
        return round(self.x + self.w / 2), round(self.y + self.h / 2)


# ---------- taking pictures ----------

def _own(client: dict) -> bool:
    """Is this window one of Jarvis's own (the answer reader, the web UI)?"""
    return any(name in str(client.get("class", "")).lower() for name in hyprland.OWN_CLASSES)


def _target() -> dict | None:
    """The window to read: the focused one, or (F264) when that is Jarvis's own, the one used before it on the same
    workspace (clicking the reader's grip focuses the reader, but "the question on my screen" is the window under)."""
    window = hyprland.ask("activewindow")
    if not (isinstance(window, dict) and window.get("address")):
        return None
    if not _own(window):
        return window
    here = str((window.get("workspace") or {}).get("name", ""))
    others = [c for c in hyprland.ask("clients") if c.get("mapped", True) and not c.get("hidden") and not _own(c)
              and str((c.get("workspace") or {}).get("name", "")) == here]
    return min(others, key=lambda c: int(c.get("focusHistoryID", 99)), default=window)


def _area(with_id: bool = False) -> tuple:
    """(x, y, width, height, title) of the window to read (_target), or of the focused screen if none; with_id adds
    the window's toplevel id for `grim -T` ('' for the screen)."""
    window = _target()
    if window is not None:
        (x, y), (w, h) = window["at"], window["size"]
        found = (x, y, w, h, str(window.get("title", "")))
        return (*found, str(window.get("stableId") or "")) if with_id else found
    monitor = next((m for m in hyprland.ask("monitors") if m.get("focused")), None)
    if monitor is None:
        raise tools.Unavailable("no screen found")
    found = (monitor["x"], monitor["y"], round(monitor["width"] / monitor["scale"]),
             round(monitor["height"] / monitor["scale"]), "the screen")
    return (*found, "") if with_id else found


def _grab(x: int, y: int, w: int, h: int, file: Path, ident: str = "") -> bool:
    """grim, as a PPM file: the window's own picture when its toplevel id is known (F264: nothing on top of it is
    in it; True), else the screen area x,y w×h at SCALE pixels per point (False)."""
    if ident:
        try:
            tools.read(["grim", "-T", ident, "-t", "ppm", str(file)], timeout=10)
            return True
        except RuntimeError:  # an older grim or compositor: the screen area, as before
            pass
    tools.read(["grim", "-s", str(SCALE), "-g", f"{x},{y} {w}x{h}", "-t", "ppm", str(file)], timeout=10)
    return False


def _prepare(ppm: Path, pgm: Path) -> int:
    """Colour PPM -> grey PGM, inverted when the picture is mostly dark (dark theme, D55). Returns its width."""
    import numpy as np  # loaded only when reading the screen (numpy comes with the speech models)

    data = ppm.read_bytes()
    _magic, size, _maxval, pixels = data.split(b"\n", 3)  # grim writes "P6\nW H\n255\n" then the pixels
    width, height = map(int, size.split())
    grey = np.frombuffer(pixels, np.uint8, width * height * 3).reshape(height, width, 3).mean(axis=2)
    if grey.mean() < 128:
        grey = 255 - grey
    pgm.write_bytes(b"P5\n%d %d\n255\n" % (width, height) + grey.astype(np.uint8).tobytes())
    return width


# ---------- reading ----------

def read_window(paragraphs: bool = False) -> tuple[list[Word], str]:
    """OCR the focused window: (words, window title). Pictures are deleted straight after.
    paragraphs=True (F122) reads the page as columns and paragraphs (Tesseract's page mode, --psm 3) and keeps
    Tesseract's reading order, so a side panel (a call's chat) comes out as one block instead of its lines being
    mixed with the rest of the window. The default (--psm 11, sparse text) finds lone buttons and labels best,
    which is what clicking by text needs."""
    hyprland.wake_screen()  # D188: the screensaver would be in the picture
    x, y, w, h, title, ident = _area(with_id=True)
    folder = paths.folder("cache") / "screen"
    folder.mkdir(exist_ok=True)
    stamp = f"{time.time_ns()}"
    ppm, pgm = folder / f"{stamp}.ppm", folder / f"{stamp}.pgm"
    try:
        own_picture = _grab(x, y, w, h, ppm, ident)
        width = _prepare(ppm, pgm)
        tsv = tools.read(["tesseract", str(pgm), "stdout", "--psm", "3" if paragraphs else "11", "-l", "eng", "tsv"],
                         timeout=OCR_TIMEOUT_S)
    finally:
        ppm.unlink(missing_ok=True)
        pgm.unlink(missing_ok=True)
    # the window's own picture comes at its own scale (2.25 here), the screen area at SCALE: measured, not assumed
    words = parse_tsv(tsv, x, y, width / w if own_picture and w else SCALE)
    if own_picture and paragraphs:  # read for a brain: nothing of Jarvis is in the window's own picture
        return words, title
    # a screen area may show Jarvis's overlay; and a word to CLICK must never sit under Jarvis's overlay or reader
    return [word for word in words if not _on_overlay(word)], title


def read_strip(x: int, y: int, w: int, h: int) -> str:
    """The text of one line-high screen area (F348: a grey hint inside a box that a whole-window read misses)."""
    folder = paths.folder("cache") / "screen"
    folder.mkdir(exist_ok=True)
    ppm, pgm = folder / f"{time.time_ns()}.ppm", folder / f"{time.time_ns()}s.pgm"
    try:
        _grab(x, y, w, h, ppm)
        _prepare(ppm, pgm)
        return tools.read(["tesseract", str(pgm), "stdout", "--psm", "7", "-l", "eng"], timeout=OCR_TIMEOUT_S)
    finally:
        ppm.unlink(missing_ok=True)
        pgm.unlink(missing_ok=True)


def parse_tsv(tsv: str, left: float, top: float, scale: float = SCALE) -> list[Word]:
    """Tesseract's TSV -> Words in screen coordinates (image pixels / scale + the area's corner)."""
    words = []
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        text = (row.get("text") or "").strip()
        confidence = float(row.get("conf") or -1)
        if not text or confidence < MIN_CONFIDENCE:
            continue
        words.append(Word(text, confidence, left + int(row["left"]) / scale, top + int(row["top"]) / scale,
                          int(row["width"]) / scale, int(row["height"]) / scale,
                          (int(row["block_num"]), int(row["par_num"]), int(row["line_num"]))))
    return words


def _on_overlay(word: Word) -> bool:
    """Is this word on Jarvis's own overlay? (Never read or click Jarvis itself.)"""
    for box in _overlay_boxes():
        x, y, w, h = box
        if x <= word.centre[0] <= x + w and y <= word.centre[1] <= y + h:
            return True
    return False


def _overlay_boxes() -> list[tuple[int, int, int, int]]:
    """Where Jarvis's overlay and its own windows are on screen (Hyprland's layer and window lists)."""
    try:
        layers = hyprland.ask("layers")
    except (tools.Unavailable, RuntimeError):
        return []
    boxes = [(layer["x"], layer["y"], layer["w"], layer["h"]) for monitor in layers.values()
             for level in monitor.get("levels", {}).values() for layer in level
             if str(layer.get("namespace", "")).startswith(OWN_LAYER) and layer.get("namespace") not in SEE_THROUGH]
    # F264: and Jarvis's own windows in view (the answer reader): a click there would land on Jarvis. F349: only on
    # a workspace that is showing; the web UI on workspace 2 hid every word of the window under its place on 1
    try:
        clients, monitors = hyprland.ask("clients"), hyprland.ask("monitors")
    except (tools.Unavailable, RuntimeError):
        clients, monitors = [], []
    shown = {str((m.get(key) or {}).get("name") or "") for m in monitors if isinstance(m, dict)
             for key in ("activeWorkspace", "specialWorkspace")} - {""}
    return boxes + [(*c["at"], *c["size"]) for c in clients if isinstance(c, dict) and _own(c)
                    and not c.get("hidden") and "at" in c and "size" in c
                    and str((c.get("workspace") or {}).get("name", "")) in shown]


def lines(words: list[Word], reading_order: bool = False) -> list[str]:
    """The words as lines of text, top to bottom; reading_order=True keeps Tesseract's own order (block by block,
    for read_window(paragraphs=True)) instead of sorting the whole window by height."""
    grouped: dict[tuple, list[Word]] = {}
    for word in words:
        grouped.setdefault(word.line, []).append(word)
    ordered = list(grouped.values()) if reading_order else \
        sorted(grouped.values(), key=lambda line: (round(min(w.y for w in line) / 8), min(w.x for w in line)))
    return [" ".join(w.text for w in sorted(line, key=lambda w: w.x)) for line in ordered]


def _clean(text: str) -> str:
    """Lowercase, letters and digits only (so "Send," matches "send")."""
    return re.sub(r"[^\w]", "", text.lower())


def find(words: list[Word], phrase: str) -> list[tuple[int, int]]:
    """Every place the WHOLE phrase appears (consecutive words on one line), top-left first.

    Returns click points (the middle of the phrase). Whole words only: "Save" doesn't match
    "Saved", and "send" doesn't match "resend".
    """
    wanted = [_clean(part) for part in phrase.split() if _clean(part)]
    if not wanted:
        return []
    by_line: dict[tuple, list[Word]] = {}
    for word in words:
        by_line.setdefault(word.line, []).append(word)
    found = []
    for line in by_line.values():
        line.sort(key=lambda w: w.x)
        for start in range(len(line) - len(wanted) + 1):
            run = line[start:start + len(wanted)]
            if [_clean(w.text) for w in run] == wanted:
                left, right = run[0], run[-1]
                found.append((round((left.x + right.x + right.w) / 2), round(left.y + left.h / 2)))
    return sorted(found, key=lambda point: (round(point[1] / 8), point[0]))


# ---------- a picture for the cloud brain ----------

def window_picture(fmt: str = "png") -> tuple[bytes, str]:
    """(picture bytes, title) of the focused window at normal size, for Claude (v1.14 Sonnet, F278 Haiku; the caller
    checks that a picture may be sent). fmt: png | jpeg.

    Kept in memory only: the file grim writes is deleted at once, nothing is saved.
    """
    hyprland.wake_screen()  # D188: the screensaver would be in the picture
    x, y, w, h, title, ident = _area(with_id=True)
    folder = paths.folder("cache") / "screen"
    folder.mkdir(exist_ok=True)
    file = folder / f"{time.time_ns()}.{fmt}"
    kind = ["-t", "jpeg", "-q", "90"] if fmt == "jpeg" else ["-t", "png"]
    try:
        try:  # F264: the window's own picture, so the reader on top can't hide the question
            if not ident:
                raise RuntimeError("no toplevel id")
            # the window's own picture is at the screen's scale (2.25 here): back to 1 pixel per point, as before
            scale = next((float(m.get("scale") or 1) for m in hyprland.ask("monitors") if m.get("focused")), 1.0)
            tools.read(["grim", "-T", ident, "-s", f"{1 / scale:.4f}", *kind, str(file)], timeout=10)
        except RuntimeError:
            tools.read(["grim", "-s", "1", "-g", f"{x},{y} {w}x{h}", *kind, str(file)], timeout=10)
        return file.read_bytes(), title
    finally:
        file.unlink(missing_ok=True)


# ---------- the screen agent's picture (v1.30, D141) ----------

PICTURE_WIDTH = 1024  # the screen agent's picture (from Auren): smaller is faster to send and read, and the grid
#   keeps small targets findable
GRID = 50  # a faint line every 50 picture pixels, numbered every 100 along the top and left edges
# windows whose picture never leaves this computer, by title or app (passwords, banking, payments, sign-in)
PRIVATE_WINDOW = re.compile(r"password|passwort|keepass|bitwarden|1password|proton pass|\bbank|net ?banking|"
                            r"\bupi\b|paypal|paytm|phonepe|razorpay|stripe|credit card|debit card|\bcvv\b|"
                            r"\botp\b|\bsign in\b|\blog ?in\b|wallet|seed phrase|private key", re.I)


def target_is_private() -> bool:
    """Is the window to read (_target) a private one, so its picture may not leave the PC (F278, D226)?"""
    window = _target() or {}
    return bool(PRIVATE_WINDOW.search(f"{window.get('class', '')} {window.get('title', '')}"))


@dataclass
class Shot:
    """One picture of the focused screen for the screen agent, and how to turn its pixels back into screen points."""
    image: bytes
    x: int  # the screen's top-left corner (layout points)
    y: int
    w: int  # its size in layout points
    h: int
    scale: float  # picture pixels per layout point (1.0, or less on a big screen)
    titles: list  # the titles of the windows on it (for the model, and the privacy check)
    media: str = "image/png"  # a PNG with the grid drawn in (no image library: numpy + zlib)

    def to_screen(self, px: float, py: float) -> tuple[int, int]:
        """A point in the picture -> a point on the screen (kept inside the screen)."""
        sx = self.x + min(max(px / self.scale, 0), self.w - 1)
        sy = self.y + min(max(py / self.scale, 0), self.h - 1)
        return round(sx), round(sy)


def private_window(windows: list) -> str:
    """The title of the first private window (password manager, bank, payment, sign-in) among these, or ''."""
    for window in windows:
        if PRIVATE_WINDOW.search(f"{window.app} {window.title}"):
            return window.title[:60] or window.app
    return ""


def screen_windows() -> tuple[dict, list]:
    """(the focused monitor, the windows visible on it now): what a whole-screen picture would show."""
    monitor = next((m for m in hyprland.ask("monitors") if m.get("focused")), None)
    if monitor is None:
        raise tools.Unavailable("no screen found")
    shown = str((monitor.get("activeWorkspace") or {}).get("name", ""))
    return monitor, [w for w in hyprland.windows() if w.workspace == shown]


def screen_shot() -> Shot:
    """The focused screen, PICTURE_WIDTH pixels wide, with a labelled grid so the model reads positions off the
    picture instead of guessing them (Auren's lesson). Points map back to the pointer's own layout points
    (Shot.to_screen), so a 2.25x screen has no scaling error. Kept in memory; the file is deleted."""
    hyprland.wake_screen()  # D188: the screensaver would be in the picture
    import numpy as np  # loaded only when the agent looks

    monitor, shown = screen_windows()
    w, h = round(monitor["width"] / monitor["scale"]), round(monitor["height"] / monitor["scale"])
    scale = PICTURE_WIDTH / w
    folder = paths.folder("cache") / "screen"
    folder.mkdir(exist_ok=True)
    file = folder / f"{time.time_ns()}.ppm"
    try:
        tools.read(["grim", "-s", f"{scale:.4f}", "-t", "ppm", "-g", f"{monitor['x']},{monitor['y']} {w}x{h}",
                    str(file)], timeout=10)
        data = file.read_bytes()
    finally:
        file.unlink(missing_ok=True)
    _magic, size, _maxval, pixels = data.split(b"\n", 3)  # grim writes "P6\nW H\n255\n" then the pixels
    width, height = map(int, size.split())
    rgb = np.frombuffer(pixels, np.uint8, width * height * 3).reshape(height, width, 3).copy()
    _draw_grid(rgb)
    return Shot(_png(rgb), monitor["x"], monitor["y"], w, h, width / w, [win.title[:60] for win in shown])


# 3x5 digits for the grid's numbers (no font file, no image library)
DIGITS = {"0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001111001111",
          "4": "101101111001001", "5": "111100111001111", "6": "111100111101111", "7": "111001001001001",
          "8": "111101111101111", "9": "111101111001111"}


def _draw_grid(rgb) -> None:
    """Faint magenta lines every GRID pixels (stronger every 2*GRID), numbers in yellow on black every 2*GRID."""
    height, width, _ = rgb.shape
    magenta = (255, 0, 255)
    for x in range(GRID, width, GRID):
        alpha = 0.45 if x % (GRID * 2) == 0 else 0.25
        rgb[:, x] = (rgb[:, x] * (1 - alpha) + [c * alpha for c in magenta]).astype(rgb.dtype)
    for y in range(GRID, height, GRID):
        alpha = 0.45 if y % (GRID * 2) == 0 else 0.25
        rgb[y, :] = (rgb[y, :] * (1 - alpha) + [c * alpha for c in magenta]).astype(rgb.dtype)
    for x in range(GRID * 2, width - 20, GRID * 2):
        _label(rgb, str(x), x - 10, 1)
    for y in range(GRID * 2, height - 8, GRID * 2):
        _label(rgb, str(y), 1, y - 5)


def _label(rgb, text: str, left: int, top: int) -> None:
    """A number at (left, top): digits drawn 2x size, yellow on a black box."""
    cell = 2  # each font dot is 2x2 pixels
    box_w, box_h = len(text) * 4 * cell + cell, 5 * cell + 2 * cell
    rgb[top:top + box_h, left:left + box_w] = 0
    for i, digit in enumerate(text):
        dots = DIGITS[digit]
        for row in range(5):
            for col in range(3):
                if dots[row * 3 + col] == "1":
                    y, x = top + cell + row * cell, left + cell + (i * 4 + col) * cell
                    rgb[y:y + cell, x:x + cell] = (255, 230, 0)


def _png(rgb) -> bytes:
    """An RGB picture as PNG bytes (standard library zlib; every row starts with filter byte 0)."""
    import struct
    import zlib

    import numpy as np

    height, width, _ = rgb.shape
    rows = np.concatenate([np.zeros((height, 1), np.uint8), rgb.reshape(height, width * 3)], axis=1).tobytes()

    def chunk(tag: bytes, body: bytes) -> bytes:
        """One PNG chunk: length, tag, body, CRC."""
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)  # 8-bit RGB, no interlace
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b"")


def on_own_layer(x: int, y: int) -> bool:
    """Is this screen point on one of Jarvis's own layers (overlay, bubble)? The agent never clicks Jarvis."""
    return any(bx <= x <= bx + bw and by <= y <= by + bh for bx, by, bw, bh in _overlay_boxes())


# ---------- screenshots you ask for ----------

def save_screenshot(what: str = "screen") -> Path:
    """screen | window | region (you drag a box). Saved in ~/.jarvis/data/screenshots and copied."""
    hyprland.wake_screen()  # D188: the screensaver would be in the picture
    folder = paths.folder("data") / "screenshots"
    folder.mkdir(exist_ok=True)
    file = folder / time.strftime("screenshot-%Y%m%d-%H%M%S.png")
    if what == "window":
        x, y, w, h, _title = _area()
        tools.change(["grim", "-g", f"{x},{y} {w}x{h}", str(file)], timeout=10)
    elif what == "region":
        box = tools.read(["slurp"], timeout=60)  # you drag a box; Escape cancels (slurp then fails)
        tools.change(["grim", "-g", box, str(file)], timeout=10)
    else:
        monitor = next((m["name"] for m in hyprland.ask("monitors") if m.get("focused")), "")
        tools.change(["grim", *(["-o", monitor] if monitor else []), str(file)], timeout=10)
    if tools.DRY_RUN is not None:
        return file
    file.chmod(0o600)
    tools.change(["wl-copy", "--type", "image/png"], stdin=file.read_bytes())
    for old in sorted(folder.glob("screenshot-*.png"))[:-KEEP_SCREENSHOTS]:  # keep the newest 30
        old.unlink()
    return file


# ---------- a picture for a paired phone (v1.28, D163) ----------

def phone_picture(width: int = 1080) -> tuple[bytes, str]:
    """(JPEG bytes, "") of the focused screen, `width` pixels wide, for a paired phone; or (b"", title) when a
    private window (password manager, bank, payment, sign-in) is showing: then nothing is taken at all.
    Kept in memory only: grim's file (in the runtime folder) is deleted at once."""
    hyprland.wake_screen()  # D188: the screensaver would be in the picture
    monitor, shown = screen_windows()
    private = private_window(shown)
    if private:
        return b"", private
    w, h = round(monitor["width"] / monitor["scale"]), round(monitor["height"] / monitor["scale"])
    file = paths.runtime_dir() / f"phone-{time.time_ns()}.jpg"
    try:
        tools.read(["grim", "-s", f"{width / w:.4f}", "-t", "jpeg", "-q", "70", "-g",
                    f"{monitor['x']},{monitor['y']} {w}x{h}", str(file)], timeout=10)
        return file.read_bytes(), ""
    finally:
        file.unlink(missing_ok=True)


# ---------- screen peek: another workspace or one window (v1.32, D177) ----------

PEEK_WIDTH = {"jpeg": 1080, "png": 1024}  # the phone's picture (~150 KB at q70); the picture Claude reads
FRAME_WAIT_S = 0.04  # after the switch, before grim: the new workspace's first frame (measured: usertests/screen.py)
_PEEK_LOCK = threading.Lock()  # two peeks never mix their switches


@dataclass
class Peek:
    """One peek, kept in memory only (never written to disk or a log)."""
    image: bytes  # the picture (JPEG for the phone, PNG for Claude); b"" when nothing was taken
    caption: str  # what it shows, for the answer: "workspace 2", "Chrome"
    titles: list  # "app: title" of each window it shows, for Claude and the no-brain answer
    private: str = ""  # the title of a private window on it ('' when none)
    switched: bool = False  # True when Jarvis switched there and back
    ms: dict | None = None  # timings: switch, capture, back (the usertest prints them)


def _shown() -> dict:
    """Workspace name -> the monitor showing it now (one entry per monitor)."""
    return {str((m.get("activeWorkspace") or {}).get("name", "")): m for m in hyprland.ask("monitors")}


def _pick_window(app: str) -> hyprland.Window:
    """The one window whose app or title has these words. Minimized: refused (it isn't drawn); several on
    different workspaces: asks which; none: says so."""
    words = app.lower().strip()
    found = [w for w in hyprland.windows(hidden=True) if words in f"{w.app} {w.title}".lower()]
    if not found:
        raise LookupError(f"I can't find a window for {app}")
    places = sorted({w.workspace for w in found})
    if len(places) > 1:
        raise LookupError(f"{app} is open on workspaces {' and '.join(places)}. Which one?")
    window = found[0]  # most recently used first
    if window.workspace.startswith("special:"):
        raise PermissionError(f"{app} is minimized, so I can't see it")
    return window


def peek(workspace: str = "", app: str = "", fmt: str = "jpeg", sharing: bool = False) -> Peek:
    """A picture of a workspace (switched to and straight back when it isn't on screen), of one window (`app`),
    or of the screen as it is (neither). fmt: "jpeg" for the phone, "png" for Claude.
    Refuses (PermissionError) a locked PC, a minimized window, and switching during a screen share (`sharing`:
    the call would see the other workspace). The caller decides what to do with a private window (Peek.private).
    Always switches back, refocuses the same window and restores the slide, whatever fails in between."""
    hyprland.wake_screen()  # D188: the screensaver would be in the picture
    if hyprland.locked():
        raise PermissionError("your PC is locked, so I can't see it")
    shown = _shown()
    here = next((name for name, m in shown.items() if m.get("focused")), "")
    window = _pick_window(app) if app else None
    target = window.workspace if window else (str(workspace) if workspace else here)
    # the window is named with the owner's own words ("Chrome"): its class may be "google-chrome"
    caption = app.strip()[:1].upper() + app.strip()[1:] if window else (
        "your screen" if target == here and not workspace else f"workspace {target}")
    on_it = [w for w in hyprland.windows() if w.workspace == target]
    if not on_it and not window:
        return Peek(b"", caption, [])  # an empty workspace: nothing to switch to or show
    shows = [window] if window else on_it
    titles = [f"{w.app.split('.')[-1]}: {w.title[:60]}" for w in shows]
    private = private_window(shows)
    monitor = shown.get(target)
    switch = monitor is None  # not on any monitor now: switch the focused one there and back
    if switch and sharing:
        raise PermissionError("you're sharing your screen, so I won't switch workspaces now")
    monitor = monitor or shown[here]
    w, h = round(monitor["width"] / monitor["scale"]), round(monitor["height"] / monitor["scale"])
    x, y = monitor["x"], monitor["y"]
    if window:  # just that window (cropped to the monitor it is drawn on)
        x, y, w, h = window.box
    scale = PEEK_WIDTH[fmt] / w if not window else min(PEEK_WIDTH[fmt] / w, 1.0)
    with _PEEK_LOCK:
        image, ms = _switch_and_grab(target if switch else "", here, (x, y, w, h), scale, fmt)
    return Peek(image, caption, titles, private, switch, ms)


def _switch_and_grab(target: str, home: str, area: tuple, scale: float, fmt: str) -> tuple[bytes, dict]:
    """(picture, timings): switch to `target` (unless ''), wait a frame, grim the area, switch back to `home` and
    refocus the window that was in front. The way back is in `finally`: an error never leaves you elsewhere."""
    started = time.monotonic()
    ms: dict = {}
    front = hyprland.active() if target else None
    slide = None
    folder = paths.runtime_dir()  # RAM (the runtime folder); the file is deleted at once
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = folder / f"peek-{time.time_ns()}.{fmt}"
    try:
        if target:
            slide = hyprland.workspace_slide()
            hyprland.set_workspace_slide(slide, False)
            hyprland.go_to_workspace(target)
            time.sleep(FRAME_WAIT_S)
            ms["switch"] = round((time.monotonic() - started) * 1000)
        x, y, w, h = area
        quality = ["-q", "70"] if fmt == "jpeg" else []
        tools.read(["grim", "-s", f"{scale:.4f}", "-t", fmt, *quality, "-g", f"{x},{y} {w}x{h}", str(file)],
                   timeout=10)
        ms["capture"] = round((time.monotonic() - started) * 1000)
        return file.read_bytes(), ms
    finally:
        file.unlink(missing_ok=True)
        if target:
            try:
                hyprland.go_to_workspace(home)
                if front and front.workspace == home:
                    hyprland.focus(front)
            finally:
                hyprland.set_workspace_slide(slide, True)
            ms["back"] = round((time.monotonic() - started) * 1000)
