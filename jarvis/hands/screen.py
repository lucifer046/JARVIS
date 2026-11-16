"""Seeing the screen: screenshots, reading text with OCR, finding a phrase to click (family L).

    words = screen.read_window()                  # OCR of the focused window: Words with positions
    screen.lines(words)                           # the text in reading order
    screen.find(words, "send", ordinal=1)         # where "Send" is, in screen coordinates
    screen.save_screenshot("screen")              # a picture you asked for (kept, and on the clipboard)

How text is read (D55): `grim` takes only the focused window, at 2 image pixels per screen point
(sharp text on a normal screen; this laptop is already 2.25×), then the picture is turned grey
and, on a dark theme, inverted to dark-on-light — Tesseract reads that ~40 % faster with the same
accuracy (measured on your screen). Tesseract runs on the CPU, ~0.5–0.8 s per window.

Privacy: the pictures Jarvis takes to read the screen are deleted right after reading, and the
text is never written to a log. Jarvis's own overlay is never read or clicked.
"""

import csv
import io
import re
import time
from dataclasses import dataclass
from pathlib import Path

from jarvis.core import paths
from jarvis.hands import hyprland, tools

SCALE = 2  # image pixels per screen point for OCR
MIN_CONFIDENCE = 50  # Tesseract's own 0-100 score; below this a word is a guess (Kayra used 50 too)
KEEP_SCREENSHOTS = 30  # screenshots you asked for: the newest 30 are kept
OCR_TIMEOUT_S = 20
OWN_LAYER = "jarvis-overlay"  # the overlay's layer name (ui/quickshell/shell.qml)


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

def _area() -> tuple[int, int, int, int, str]:
    """(x, y, width, height, title) of the focused window, or of the focused screen if none."""
    window = hyprland.ask("activewindow")
    if isinstance(window, dict) and window.get("address"):
        (x, y), (w, h) = window["at"], window["size"]
        return x, y, w, h, str(window.get("title", ""))
    monitor = next((m for m in hyprland.ask("monitors") if m.get("focused")), None)
    if monitor is None:
        raise tools.Unavailable("no screen found")
    return (monitor["x"], monitor["y"], round(monitor["width"] / monitor["scale"]),
            round(monitor["height"] / monitor["scale"]), "the screen")


def _grab(x: int, y: int, w: int, h: int, file: Path) -> None:
    """grim: the area x,y w×h (screen points) at SCALE pixels per point, as a PPM file."""
    tools.read(["grim", "-s", str(SCALE), "-g", f"{x},{y} {w}x{h}", "-t", "ppm", str(file)], timeout=10)


def _prepare(ppm: Path, pgm: Path) -> None:
    """Colour PPM -> grey PGM, inverted when the picture is mostly dark (dark theme, D55)."""
    import numpy as np  # loaded only when reading the screen (numpy comes with the speech models)

    data = ppm.read_bytes()
    _magic, size, _maxval, pixels = data.split(b"\n", 3)  # grim writes "P6\nW H\n255\n" then the pixels
    width, height = map(int, size.split())
    grey = np.frombuffer(pixels, np.uint8, width * height * 3).reshape(height, width, 3).mean(axis=2)
    if grey.mean() < 128:
        grey = 255 - grey
    pgm.write_bytes(b"P5\n%d %d\n255\n" % (width, height) + grey.astype(np.uint8).tobytes())


# ---------- reading ----------

def read_window() -> tuple[list[Word], str]:
    """OCR the focused window: (words, window title). Pictures are deleted straight after."""
    x, y, w, h, title = _area()
    folder = paths.folder("cache") / "screen"
    folder.mkdir(exist_ok=True)
    stamp = f"{time.time_ns()}"
    ppm, pgm = folder / f"{stamp}.ppm", folder / f"{stamp}.pgm"
    try:
        _grab(x, y, w, h, ppm)
        _prepare(ppm, pgm)
        tsv = tools.read(["tesseract", str(pgm), "stdout", "--psm", "11", "-l", "eng", "tsv"], timeout=OCR_TIMEOUT_S)
    finally:
        ppm.unlink(missing_ok=True)
        pgm.unlink(missing_ok=True)
    return [word for word in parse_tsv(tsv, x, y) if not _on_overlay(word)], title


def parse_tsv(tsv: str, left: float, top: float) -> list[Word]:
    """Tesseract's TSV -> Words in screen coordinates (image pixels / SCALE + the area's corner)."""
    words = []
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        text = (row.get("text") or "").strip()
        confidence = float(row.get("conf") or -1)
        if not text or confidence < MIN_CONFIDENCE:
            continue
        words.append(Word(text, confidence, left + int(row["left"]) / SCALE, top + int(row["top"]) / SCALE,
                          int(row["width"]) / SCALE, int(row["height"]) / SCALE,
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
    """Where Jarvis's overlay is on screen (from Hyprland's layer list)."""
    try:
        layers = hyprland.ask("layers")
    except (tools.Unavailable, RuntimeError):
        return []
    return [(layer["x"], layer["y"], layer["w"], layer["h"]) for monitor in layers.values()
            for level in monitor.get("levels", {}).values() for layer in level if layer.get("namespace") == OWN_LAYER]


def lines(words: list[Word]) -> list[str]:
    """The words as lines of text, top to bottom."""
    grouped: dict[tuple, list[Word]] = {}
    for word in words:
        grouped.setdefault(word.line, []).append(word)
    ordered = sorted(grouped.values(), key=lambda line: (round(min(w.y for w in line) / 8), min(w.x for w in line)))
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

def window_picture() -> tuple[bytes, str]:
    """(PNG bytes, title) of the focused window at normal size, for Sonnet (only after your yes, v1.14).

    Kept in memory only: the file grim writes is deleted at once, nothing is saved.
    """
    x, y, w, h, title = _area()
    folder = paths.folder("cache") / "screen"
    folder.mkdir(exist_ok=True)
    file = folder / f"{time.time_ns()}.png"
    try:
        tools.read(["grim", "-s", "1", "-g", f"{x},{y} {w}x{h}", str(file)], timeout=10)
        return file.read_bytes(), title
    finally:
        file.unlink(missing_ok=True)


# ---------- screenshots you ask for ----------

def save_screenshot(what: str = "screen") -> Path:
    """screen | window | region (you drag a box). Saved in ~/.jarvis/data/screenshots and copied."""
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
