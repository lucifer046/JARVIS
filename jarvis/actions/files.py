"""File tools, part 1 (v1.26, family H): find, open, recent work, disk space, duplicates, organize Downloads.

    files.find        {name?, type?, days?, where?}  newest matches first; "open the first file" uses them
    files.open        {path | n | name}              opens with your default app (open on a Mac); several = "which one?"
    files.recent      {days?}                        "what did I work on today?": files changed, by folder
    files.space       {where?}                       "what's taking up space?": the biggest folders, disk free
    files.duplicates  {where?}                       same content (size, then SHA-256); NOTHING is deleted
    files.organize    {where?}                       Downloads' loose files into Documents/, Images/ … (asks
                                                     first; skips unfinished downloads; never deletes; undo)

Where (owner's choice, 2026-11-21): everything under your home folder EXCEPT hidden folders (.config, .cache …)
and tool folders (node_modules, .venv …). Every walk is bounded in entries and seconds, so a huge folder can't hang
Jarvis; a cut-short answer says so. Delete / move / rename / create come in a later piece (both you and Claude may
start them; each will ask first).
"""

import hashlib
import os
import re
import time
from datetime import datetime, timedelta
from pathlib import Path

from jarvis.actions.registry import Spec, register
from jarvis.core import platform
from jarvis.hands import apps

WALK_ENTRIES = 300_000  # files and folders looked at per walk at most
WALK_SECONDS = 6.0  # … and for this long at most
SKIP = {"node_modules", "venv", "__pycache__", "site-packages", "target", "dist", "build"}  # tool folders
FOLDERS = {"downloads": "Downloads", "documents": "Documents", "desktop": "Desktop", "pictures": "Pictures",
           "photos": "Pictures", "music": "Music", "videos": "Videos", "home": ""}
# a type word -> file endings; the same groups name the folders Downloads is sorted into
TYPES = {
    "pdf": {".pdf"},
    "document": {".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".tex", ".epub"},
    "spreadsheet": {".xls", ".xlsx", ".ods", ".csv"},
    "presentation": {".ppt", ".pptx", ".odp", ".key"},
    "image": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".svg", ".bmp", ".tiff", ".avif"},
    "video": {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v"},
    "audio": {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".opus", ".aac"},
    "archive": {".zip", ".tar", ".gz", ".xz", ".zst", ".7z", ".rar", ".bz2", ".tgz"},
    "installer": {".deb", ".rpm", ".appimage", ".exe", ".msi", ".dmg", ".pkg", ".run", ".iso"},
}
SORT_INTO = {"Documents": TYPES["document"] | TYPES["spreadsheet"] | TYPES["presentation"],
             "Images": TYPES["image"], "Videos": TYPES["video"], "Audio": TYPES["audio"],
             "Archives": TYPES["archive"], "Installers": TYPES["installer"]}
UNFINISHED = {".part", ".crdownload", ".download", ".tmp", ".partial"}  # downloads still being written
FRESH_S = 120  # a file changed this recently may still be downloading: organize leaves it alone
LAST_FOUND: list[Path] = []  # the latest find's results, newest first: "open the second file"


# ---------- walking your files (bounded) ----------

def home() -> Path:
    """Your home folder ($HOME; tests point it at a temporary folder)."""
    return Path(os.environ.get("HOME") or Path.home())


def where(words: str | None) -> Path:
    """'downloads' -> ~/Downloads; nothing -> home. LookupError for a folder Jarvis doesn't know."""
    key = (words or "home").strip().lower().removeprefix("my ").removesuffix(" folder")
    if key not in FOLDERS:
        raise LookupError(f"I only know your {', '.join(k for k in FOLDERS if k != 'photos')} folders")
    folder = home() / FOLDERS[key]
    if not folder.is_dir():
        raise LookupError(f"you have no {FOLDERS[key] or 'home'} folder")
    return folder


def _hidden(name: str) -> bool:
    """A name Jarvis never walks into or reports (hidden or a tool folder)."""
    return name.startswith(".") or name in SKIP


def walk(root: Path, stats: dict | None = None):
    """Every visible file under root as os.DirEntry (in no particular order). Stops after WALK_ENTRIES or
    WALK_SECONDS; stats["cut"] is then True so the answer can say it is partial."""
    stats = stats if stats is not None else {}
    stats["cut"] = False
    seen, end, stack = 0, time.monotonic() + WALK_SECONDS, [root]
    while stack:
        try:
            with os.scandir(stack.pop()) as entries:
                for entry in entries:
                    seen += 1
                    if seen > WALK_ENTRIES or (seen % 1000 == 0 and time.monotonic() > end):
                        stats["cut"] = True
                        return
                    if _hidden(entry.name) or entry.is_symlink():  # links could leave home or loop
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        stack.append(entry.path)
                    elif entry.is_file(follow_symlinks=False):
                        yield entry
        except OSError:
            continue  # a folder you can't read is skipped


def _inside(path: Path) -> bool:
    """Is this a visible path under your home folder (never a hidden one, never outside)?"""
    try:
        relative = path.resolve().relative_to(home().resolve())
    except ValueError:
        return False
    return not any(_hidden(part) for part in relative.parts)


def _show(path: Path) -> str:
    """'Downloads/report.pdf' (relative to home) for speaking and for Claude."""
    try:
        return str(path.relative_to(home()))
    except ValueError:
        return str(path)


def _size(n: float) -> str:
    """'3.2 GB' / '840 MB' / '12 KB'."""
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("bytes", "KB") or n >= 100 else f"{n:.1f} {unit}"
        n /= 1024
    return ""


def _cut(stats: dict) -> str:
    """The note added when a walk was cut short."""
    return " (I stopped looking after a while, so there may be more.)" if stats.get("cut") else ""


# ---------- find, open, recent ----------

def _words(text: str) -> list[str]:
    """'Final_Report-v2' -> ['final', 'report', 'v2'] (separators don't matter)."""
    return re.findall(r"[a-z0-9]+", text.lower())


def _find(args: dict) -> str:
    """Files whose name holds all the words, of a type, changed in the last N days; newest first (up to 8)."""
    words, kind = _words(str(args.get("name") or "")), str(args.get("type") or "").lower().rstrip("s")
    if kind and kind not in TYPES:
        raise LookupError(f"I know these file types: {', '.join(TYPES)}")
    if not words and not kind:
        raise ValueError("say part of the name or a type (pdf, image, video …)")
    since = time.time() - float(args["days"]) * 86400 if args.get("days") else 0.0
    stats, hits = {}, []
    for entry in walk(where(args.get("where")), stats):
        name = entry.name.lower()
        if kind and os.path.splitext(name)[1] not in TYPES[kind]:
            continue
        if words and not all(word in _words(name) or word in name for word in words):
            continue
        modified = entry.stat(follow_symlinks=False).st_mtime
        if modified >= since:
            hits.append((modified, Path(entry.path)))
    hits.sort(reverse=True)
    LAST_FOUND[:] = [path for _, path in hits[:8]]
    if not hits:
        return "I didn't find any." + _cut(stats)
    listed = "; ".join(f"{n}. {_show(p)}" for n, p in enumerate(LAST_FOUND, 1))
    more = f" (newest {len(LAST_FOUND)} of {len(hits)})" if len(hits) > len(LAST_FOUND) else ""
    return f"Found {len(hits)}{more}: {listed}.{_cut(stats)}"


def _target(args: dict) -> Path:
    """The file to open: a path, the n-th of the latest find, or the one file a name finds."""
    if args.get("path"):
        path = Path(str(args["path"])).expanduser()
        path = path if path.is_absolute() else home() / path
    elif args.get("n"):
        n = int(args["n"])
        if not LAST_FOUND or not (1 <= n <= len(LAST_FOUND) or -len(LAST_FOUND) <= n <= -1):
            raise LookupError("I have no list of files with that number: find them first")
        path = LAST_FOUND[n - 1 if n > 0 else n]
    elif args.get("name"):
        _find({"name": args["name"], "where": args.get("where")})
        if len(LAST_FOUND) != 1:
            names = ", ".join(_show(p) for p in LAST_FOUND[:4])
            raise LookupError(f"I found {len(LAST_FOUND)}: {names}. Which one?" if LAST_FOUND else
                              f"I didn't find a file called {args['name']!r}")
        path = LAST_FOUND[0]
    else:
        raise ValueError("which file?")
    if not _inside(path):
        raise PermissionError("I only open files in your home folder, not hidden ones")
    if not path.exists():
        raise LookupError(f"{_show(path)} isn't there any more")
    return path


def _open(args: dict) -> str:
    """Open the file (or folder) with your default app, detached from Jarvis (F424: a Mac's command is `open`)."""
    path = _target(args)
    apps.launch(["open" if platform.system() == "macos" else "xdg-open", str(path)])
    return f"Opened {path.name}."


def _recent(args: dict) -> str:
    """'What did I work on today?': files changed since the start of today (or the last N days), by folder."""
    days = max(1, int(args.get("days") or 1))
    start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
    stats, changed = {}, []
    for entry in walk(home(), stats):
        modified = entry.stat(follow_symlinks=False).st_mtime
        if modified >= start.timestamp():
            changed.append((modified, Path(entry.path)))
    if not changed:
        return ("Nothing in your files changed today." if days == 1 else f"Nothing changed in {days} days.") \
            + _cut(stats)
    # grouped two folders deep ("Documents/Jarvis"): projects usually live inside Documents or a code folder
    by_folder: dict[str, list[Path]] = {}
    for _, path in sorted(changed, reverse=True):  # the folder of your newest change first
        parts = path.relative_to(home()).parts[:-1]
        by_folder.setdefault("/".join(parts[:2]) or "your home folder", []).append(path)
    when = "today" if days == 1 else f"in the last {days} days"
    parts = [f"{folder} ({len(paths)}: {', '.join(list(dict.fromkeys(p.name for p in paths))[:3])})"
             for folder, paths in list(by_folder.items())[:4]]
    return f"{len(changed)} files changed {when}, newest first: {'; '.join(parts)}.{_cut(stats)}"


# ---------- space and duplicates ----------

def _space(args: dict) -> str:
    """The biggest folders (one level down) and how full the disk is. Hidden folders aren't counted."""
    root = where(args.get("where"))
    sizes: dict[str, int] = {}
    stats = {}
    for entry in walk(root, stats):
        relative = Path(entry.path).relative_to(root).parts
        key = relative[0] if len(relative) > 1 else "(loose files)"
        sizes[key] = sizes.get(key, 0) + entry.stat(follow_symlinks=False).st_size
    disk = os.statvfs(root)
    free, total = disk.f_bavail * disk.f_frsize, disk.f_blocks * disk.f_frsize
    biggest = sorted(sizes.items(), key=lambda item: item[1], reverse=True)[:5]
    listed = ", ".join(f"{name} {_size(size)}" for name, size in biggest) or "nothing"
    return (f"Biggest in {_show(root) if root != home() else 'your home folder'}: {listed}. The disk has "
            f"{_size(free)} free of {_size(total)}. Hidden folders like .cache aren't counted.{_cut(stats)}")


HASH_BYTES = 4 * 1024**3  # read at most this much content in one duplicate search
MIN_DUPLICATE = 1024  # smaller files aren't worth reporting


def _digest(path: str, limit: int | None = None) -> str:
    """SHA-256 of a file (of its first `limit` bytes when given)."""
    sha = hashlib.sha256()
    with open(path, "rb") as file:
        left = limit
        while chunk := file.read(1024 * 1024 if left is None else min(1024 * 1024, left)):
            sha.update(chunk)
            if left is not None:
                left -= len(chunk)
                if left <= 0:
                    break
    return sha.hexdigest()


def duplicates(root: Path) -> tuple[list[list[Path]], bool]:
    """Groups of files with the same content, most wasted space first, and whether the search was cut short.
    Same size first (free), then the first 64 KB, then the whole file: most files are never read."""
    stats, by_size = {}, {}
    for entry in walk(root, stats):
        size = entry.stat(follow_symlinks=False).st_size
        if size >= MIN_DUPLICATE:
            by_size.setdefault(size, []).append(entry.path)
    budget, groups = HASH_BYTES, []
    for size, paths in sorted(by_size.items(), reverse=True):  # big ones first: they waste the most
        if len(paths) < 2:
            continue
        heads: dict[str, list[str]] = {}
        for path in paths:
            try:
                heads.setdefault(_digest(path, 65536), []).append(path)
            except OSError:
                continue
        for same_head in heads.values():
            if len(same_head) < 2:
                continue
            if budget < size * len(same_head):
                stats["cut"] = True
                continue
            budget -= size * len(same_head)
            whole: dict[str, list[str]] = {}
            for path in same_head:
                try:
                    whole.setdefault(_digest(path), []).append(path)
                except OSError:
                    continue
            groups += [[Path(p) for p in sorted(g)] for g in whole.values() if len(g) > 1]
    groups.sort(key=lambda g: g[0].stat().st_size * (len(g) - 1), reverse=True)
    return groups, bool(stats.get("cut"))


def _duplicates(args: dict) -> str:
    """'Find duplicate files': the groups that waste the most space. Nothing is deleted."""
    root = where(args.get("where"))
    groups, cut = duplicates(root)
    if not groups:
        return "No duplicate files found." + _cut({"cut": cut})
    wasted = sum(g[0].stat().st_size * (len(g) - 1) for g in groups)
    listed = "; ".join(" = ".join(_show(p) for p in g[:3]) for g in groups[:3])
    return (f"{len(groups)} sets of duplicates, {_size(wasted)} that could be freed. Biggest: {listed}. "
            f"I haven't deleted anything.{_cut({'cut': cut})}")


# ---------- organize Downloads ----------

def plan(root: Path) -> list[tuple[Path, Path]]:
    """(from, to) for each loose file in the folder that has a known type. Left alone: subfolders, hidden files,
    unfinished downloads, files changed in the last FRESH_S, unknown types. A name already taken gets ' (2)'."""
    moves, taken = [], set()
    now = time.time()
    for entry in sorted(os.scandir(root), key=lambda e: e.name.lower()):
        if not entry.is_file(follow_symlinks=False) or entry.name.startswith("."):
            continue
        ending = os.path.splitext(entry.name)[1].lower()
        if ending in UNFINISHED or now - entry.stat().st_mtime < FRESH_S:
            continue
        folder = next((name for name, endings in SORT_INTO.items() if ending in endings), None)
        if folder is None:
            continue
        target = root / folder / entry.name
        stem, n = target.stem, 2
        while target.exists() or target in taken:
            target = root / folder / f"{stem} ({n}){target.suffix}"
            n += 1
        taken.add(target)
        moves.append((Path(entry.path), target))
    return moves


# The gate calls snapshot() just before run(): snapshot hands out this list (emptied) and run() fills it with the
# moves really made, so undo puts back exactly those, in reverse order.
_MOVES: list[tuple[Path, Path]] = []


def _snapshot_moves(_args: dict) -> list:
    """Start a fresh record of moves for undo (filled by _organize)."""
    _MOVES.clear()
    return _MOVES


def _organize(args: dict) -> str:
    """Sort the folder's loose files into type folders. Never deletes and never overwrites."""
    root = where(args.get("where") or "downloads")
    moves = plan(root)
    if not moves:
        return f"Nothing to sort in {_show(root)}."
    for source, target in moves:
        target.parent.mkdir(exist_ok=True)
        if target.exists():  # appeared since the plan: skip rather than overwrite
            continue
        source.rename(target)  # same folder tree, same disk: a rename, never a copy
        _MOVES.append((source, target))
    return f"Sorted {len(_MOVES)} files: {_counts(_MOVES)}."


def _counts(moves: list) -> str:
    """'Documents 10, Images 8' in a fixed order (SORT_INTO's), for the question and the answer."""
    names = [target.parent.name for _, target in moves]
    return ", ".join(f"{name} {names.count(name)}" for name in SORT_INTO if name in names)


def _undo_moves(_args: dict, moves: list) -> None:
    """Put every moved file back where it was (newest move first); a name taken meanwhile is skipped."""
    for source, target in reversed(list(moves)):
        if target.exists() and not source.exists():
            target.rename(source)


def _describe_organize(args: dict) -> str:
    """'sort 23 files in Downloads into folders (Documents 10, Images 8 …)': the question says what moves."""
    try:
        root = where(args.get("where") or "downloads")
        moves = plan(root)
    except (LookupError, OSError):
        return "sort your Downloads into folders"
    if not moves:
        return f"sort {_show(root)} into folders (nothing to sort right now)"
    return f"sort {len(moves)} files in {_show(root)} into folders ({_counts(moves)}); nothing is deleted"


# ---------- registration ----------

WHERE = "optional: downloads, documents, desktop, pictures, music, videos or home (default)"
register(Spec(kind="files.find", title="Find files", risk="read", run=_find,
              describe=lambda a: f"find files {a.get('name') or a.get('type') or ''}".strip(),
              args={"name": "optional: words of the name", "type": f"optional: {', '.join(TYPES)}",
                    "days": "optional: changed in the last N days", "where": WHERE},
              example={"name": "jarvis usertest file that does not exist"}))
register(Spec(kind="files.open", title="Open a file", risk="change", run=_open,
              describe=lambda a: f"open {a.get('path') or a.get('name') or 'file ' + str(a.get('n', ''))}",
              args={"path": "optional: path under home", "n": "optional: number from the last find",
                    "name": "optional: words of the name"}, example={}))
register(Spec(kind="files.recent", title="What did I work on (recent files)", risk="read", run=_recent,
              describe=lambda a: "list the files you changed recently", args={"days": "optional: 1 = today"},
              example={"days": 1}))
register(Spec(kind="files.space", title="What's taking up space", risk="read", run=_space,
              describe=lambda a: "measure what takes up space", args={"where": WHERE}, example={"where": "downloads"}))
register(Spec(kind="files.duplicates", title="Find duplicate files", risk="read", run=_duplicates,
              describe=lambda a: "look for duplicate files", args={"where": WHERE}, example={"where": "downloads"}))
# "loss" is the closest class: many files move at once, so it asks (a countdown at "free"); nothing is lost and
# undo puts every file back
register(Spec(kind="files.organize", title="Organize Downloads into folders", risk="loss", run=_organize,
              describe=_describe_organize, snapshot=_snapshot_moves, undo=_undo_moves,
              args={"where": "optional: the folder (default downloads)"}, example={}))
