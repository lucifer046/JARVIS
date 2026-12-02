"""Your notes and your phone (v1.26, D152): search your own notes, and send a notification to your phone.

    notes.search  {query}          the notes whose text holds every word, best first, with the lines that match;
                                   "open the first file" then opens one (the list is shared with files.find)
    phone.push    {text, title?}   a notification on your phone through ntfy (https://ntfy.sh or your own server)

Notes: the folder in notes.folder (config), or, when it is "Documents" (the default) or blank, every .md / .txt /
.org file in Documents (and ~/Notes if you have one) that is not part of a code project (a folder with .git). The
text found goes to the brain marked untrusted (a note could hold orders).
Phone: install the ntfy app, subscribe to a topic name only you know, and give that name to Jarvis as the key
NTFY_TOPIC (web UI → Settings → keys, kept in secrets.env, never shown again). Without it phone.push says
"unavailable". The topic is like a password: anyone who knows it can read what is sent.
"""

import re
import urllib.request
from pathlib import Path

from jarvis.actions import files
from jarvis.actions.registry import Spec, register
from jarvis.core import config

NOTE_ENDINGS = {".md", ".txt", ".org", ".rst", ".markdown"}
NOTE_BYTES = 256 * 1024  # a bigger "note" is not a note (a log, an export): skipped
SHOWN = 5  # notes listed per search
PUSH_S = 8  # seconds to reach the ntfy server


# ---------- notes ----------

DEFAULT_FOLDER = "Documents"  # D201: notes.folder's default, the same search as a blank one


def _chosen() -> str:
    """The notes folder you chose; '' for the default search (blank, or "Documents", the default since D201)."""
    chosen = str(config.get("notes.folder") or "").strip()
    return "" if chosen.rstrip("/") in (DEFAULT_FOLDER, f"~/{DEFAULT_FOLDER}") else chosen


def note_folders() -> list[Path]:
    """Where your notes are: notes.folder, else Documents and ~/Notes (those that exist)."""
    chosen = _chosen()
    if chosen:
        folder = Path(chosen).expanduser()
        return [folder if folder.is_absolute() else files.home() / chosen]
    return [p for p in (files.home() / "Documents", files.home() / "Notes") if p.is_dir()]


def search(query: str) -> tuple[list[tuple[int, Path, list[str]]], bool]:
    """Notes holding every word of the query: [(score, path, matching lines)], best first, and whether the walk
    was cut short. Score = how often the words appear, a hit in the file name counting extra."""
    words = re.findall(r"\w+", query.lower())
    hits, cut = [], False
    chosen = bool(_chosen())
    for folder in note_folders():
        stats: dict = {}
        projects: dict[Path, bool] = {}  # folder -> is it inside a code project (has .git)?
        for entry in files.walk(folder, stats):
            if Path(entry.name).suffix.lower() not in NOTE_ENDINGS or entry.stat().st_size > NOTE_BYTES:
                continue
            # found live 11-21: a code project's README and docs are not your notes (unless you chose the folder)
            if not chosen and _in_project(Path(entry.path).parent, folder, projects):
                continue
            try:
                with open(entry.path, encoding="utf-8", errors="replace") as file:
                    text = file.read()
            except OSError:
                continue
            low = text.lower()
            if not all(word in low for word in words):
                continue
            score = sum(low.count(word) for word in words) + 5 * sum(word in entry.name.lower() for word in words)
            lines = [line.strip() for line in text.splitlines() if any(w in line.lower() for w in words)][:3]
            hits.append((score, Path(entry.path), lines))
        cut = cut or bool(stats.get("cut"))
    hits.sort(key=lambda hit: -hit[0])
    return hits, cut


def _in_project(folder: Path, top: Path, seen: dict) -> bool:
    """Is this folder inside a git project (a .git in it or a parent, up to `top`)? Answers are cached in `seen`."""
    if folder in seen:
        return seen[folder]
    answer = (folder / ".git").exists() or (folder != top and folder.parent != folder
                                             and _in_project(folder.parent, top, seen))
    seen[folder] = answer
    return answer


def _search(args: dict) -> str:
    """The best notes for the words, each with up to 3 matching lines (cut to 160 characters)."""
    query = str(args.get("query") or "").strip()
    if not re.search(r"\w", query):
        raise ValueError("what should I look for in your notes?")
    if not note_folders():
        raise LookupError("I don't know where your notes are: set notes.folder in Settings")
    hits, cut = search(query)
    files.LAST_FOUND[:] = [path for _, path, _ in hits[:SHOWN]]  # "open the first file" opens a note
    if not hits:
        return f"No note mentions {query}." + files._cut({"cut": cut})
    parts = [f"{n}. {files._show(path)}: " + " / ".join(line[:160] for line in lines)
             for n, (_, path, lines) in enumerate(hits[:SHOWN], 1)]
    more = f" (best {SHOWN} of {len(hits)})" if len(hits) > SHOWN else ""
    return f"{len(hits)} notes{more}:\n" + "\n".join(parts) + files._cut({"cut": cut})


# ---------- phone push (ntfy) ----------

def _push(args: dict) -> str:
    """The phone.push action: POST the text to <server>/<topic>; the ntfy app shows it as a notification."""
    text = str(args.get("text") or "").strip()
    if not text:
        raise ValueError("what should I send to your phone?")
    send_push(text, str(args.get("title") or "Jarvis"))
    return "Sent to your phone."


def send_push(text: str, title: str) -> None:
    """Send one ntfy notification (also the phone listener's title-only alerts, v1.28). Raises when it can't."""
    topic = config.secret("NTFY_TOPIC")
    if not topic:
        raise RuntimeError("phone notifications are unavailable: set your ntfy topic (key NTFY_TOPIC) in Settings")
    server = str(config.get("phone.ntfy_server") or "https://ntfy.sh").rstrip("/")
    if not server.startswith("https://") and not server.startswith("http://localhost"):
        raise ValueError("the ntfy server must be an https:// address")
    request = urllib.request.Request(f"{server}/{topic}", data=text[:4000].encode("utf-8"), method="POST",
                                     headers={"Title": title[:120].encode("ascii", "replace").decode(),
                                              "Tags": "robot"})
    with urllib.request.urlopen(request, timeout=PUSH_S) as answer:  # an HTTP error raises (said as failed)
        answer.read(200)


# ---------- registration ----------

register(Spec(kind="notes.search", title="Search my notes", risk="read", run=_search,
              describe=lambda a: f"search your notes for {a.get('query', '')}",
              args={"query": "the words to look for"}, example={"query": "jarvis usertest words in no note"}))
# "change": it reaches outside the computer, but only your own phone (the topic is yours)
register(Spec(kind="phone.push", title="Send a notification to my phone", risk="change", run=_push,
              describe=lambda a: f"send \"{str(a.get('text', ''))[:60]}\" to your phone",
              args={"text": "the message", "title": "optional: its title"},
              example={"text": ""}))  # an empty message stops at "what should I send?": nothing leaves
