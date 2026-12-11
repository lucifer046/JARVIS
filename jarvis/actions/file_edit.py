"""File tools, part 2 (v1.26, family H, D152): change files, and read or convert one.

    files.trash      {path | n | pick | all | name}  to the desktop's Trash; undo restores it. Several files are one
                                                     action, so one question (F373): pick = "1, 3" or all = every
                                                     file of the last find
    files.delete     {same as trash}                 deleted for good, no undo (F374): only when you say so
    files.move       {path | n | name, to}           into another folder of yours; undo moves it back
    files.rename     {path | n | name, new_name}     same folder, new name (the ending is kept if you leave it out)
    files.create     {name, where?, folder?, text?}  a new folder, or a text file with your words; undo removes it
                                                     while it is still as Jarvis made it
    files.summarize  {path | n | name}               the text of a document (txt, md, code, pdf, docx, odt) for the
                                                     brain to summarize; marked untrusted (a file can hold orders)
    files.convert    {path | n | name, to}           a new file next to it: documents via LibreOffice, pictures via
                                                     ImageMagick, sound and video via ffmpeg; undo removes it
    files.receive    {temp, name}                    a file a paired phone sent (v1.28): from Jarvis's cache into
                                                     ~/Downloads/From phone/; undo takes it back out

The file is chosen exactly like files.open (files.py `_target`): a path under home, the n-th of the last find, or
the one file a name finds. Only visible files under your home folder; nothing is ever overwritten (a taken name
gets " (2)"). Every change asks first at safety level "ask"; trash and delete ask at every level (D152, D174).
Names are said short ("Gram Sabha S03", not the whole release name) so a question stays one breath (F375).
"""

import re
import shutil
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from jarvis.actions import files
from jarvis.actions.registry import Spec, register
from jarvis.core import paths
from jarvis.hands import tools

READ_LIMIT = 6000  # characters of a document given to the brain
CONVERT_S = 120  # LibreOffice and ffmpeg can be slow on big files


# ---------- helpers ----------

def _free(target: Path) -> Path:
    """target, or 'name (2).ext', 'name (3).ext' … when it is taken."""
    stem, n = target.stem, 2
    while target.exists():
        target = target.with_name(f"{stem} ({n}){target.suffix}")
        n += 1
    return target


def _folder(words: str) -> Path:
    """A folder you named: downloads / documents … (files.FOLDERS), a path under home, or a subfolder of home."""
    words = str(words or "").strip()
    try:
        return files.where(words)
    except LookupError:
        pass
    folder = Path(words).expanduser()
    folder = folder if folder.is_absolute() else files.home() / words
    if not folder.is_dir() or not files._inside(folder):
        raise LookupError(f"I don't see a folder {words!r} in your home folder")
    return folder


# The gate calls snapshot() just before run(): it hands out this record (emptied) and run() fills it with what was
# really done, so undo puts back exactly that (the same pattern as files.organize).
_DONE: dict = {}


def _record(_args: dict) -> dict:
    """A fresh record for undo, filled by the action."""
    _DONE.clear()
    return _DONE


# ---------- trash and delete: one or several files, one question (F373, F374) ----------

def trash_dir() -> Path:
    """The desktop's Trash (freedesktop.org spec): ~/.local/share/Trash."""
    return files.home() / ".local" / "share" / "Trash"


def _targets(args: dict) -> list[Path]:
    """The files one trash or delete is about: frozen `paths`, every file of the last find (`all`), some numbers of
    it (`pick` = "1, 3"), or one file chosen like files.open. Never a main folder or the home folder itself."""
    if isinstance(args.get("n"), list):  # a brain may send n as a list: the same as pick
        args = {**args, "pick": ",".join(str(n) for n in args["n"]), "n": None}
    if args.get("paths"):
        found = [files._target({"path": str(p)}) for p in args["paths"]]
    elif args.get("all"):
        if not files.LAST_FOUND:
            raise LookupError("I have no list of files: find them first")
        found = [files._target({"path": str(p)}) for p in files.LAST_FOUND]
    elif args.get("pick"):
        numbers = re.findall(r"-?\d+", str(args["pick"]))
        if not numbers:
            raise ValueError("which numbers from the list?")
        found = [files._target({"n": n}) for n in numbers]
    else:
        found = [files._target(args)]
    found = list(dict.fromkeys(found))  # "1, 1" is one file
    protected = [files.home()] + [files.home() / f for f in files.FOLDERS.values() if f]
    if any(path in protected for path in found):
        raise PermissionError("I won't remove a whole main folder")
    return found


def _freeze(args: dict) -> None:
    """The gate's check, run before the question: fix the exact files in args["paths"], so your yes acts on the
    files the question named even if another find runs before you answer. Raises (no question) if one is missing."""
    found = _targets(args)
    for key in ("n", "pick", "all", "name", "where", "path"):
        args.pop(key, None)
    args["paths"] = [str(path) for path in found]


def short_name(path: Path) -> str:
    """The name as said aloud (F375): a long release name is cut to its first 3 words ("Gram Sabha S03")."""
    words = [w for w in re.split(r"[\s._\-\[\]()]+", path.stem) if w]
    name = path.name if len(words) <= 3 else " ".join(words[:3])
    return f"the folder {name}" if path.is_dir() else name


def _names(args: dict) -> str:
    """'old report.pdf' / 'the 3 files A, B and C' / 'the 7 files A, B, C and 4 more' for the question."""
    try:
        found = _targets(args)
    except (LookupError, ValueError, PermissionError, OSError):
        return _which(args)  # the check says what is wrong before anything is asked
    names = [short_name(p) for p in found]
    if len(names) == 1:
        return names[0]
    if len(names) <= 3:
        return f"the {len(names)} files {', '.join(names[:-1])} and {names[-1]}"
    return f"the {len(names)} files {', '.join(names[:3])} and {len(names) - 3} more"


def _what(found: list[Path]) -> str:
    """'old report.pdf' for one file, '3 files' for several: the short result line names no long list (F375)."""
    return short_name(found[0]) if len(found) == 1 else f"{len(found)} files"


def _trash(args: dict) -> str:
    """Move each file or folder into the Trash, with the .trashinfo note your file manager uses to restore it."""
    found = _targets(args)
    (trash_dir() / "files").mkdir(parents=True, exist_ok=True)
    (trash_dir() / "info").mkdir(parents=True, exist_ok=True)
    _DONE["moved"] = []
    for path in found:
        target = _free(trash_dir() / "files" / path.name)
        info = trash_dir() / "info" / f"{target.name}.trashinfo"
        info.write_text(f"[Trash Info]\nPath={quote(str(path))}\nDeletionDate={datetime.now():%Y-%m-%dT%H:%M:%S}\n")
        path.rename(target)  # same disk under home: a rename, never a copy
        _DONE["moved"].append({"source": path, "target": target, "info": info})  # kept as it goes: undo sees each
    return f"Moved {_what(found)} to the trash."


def _untrash(_args: dict, done: dict) -> None:
    """Put the trashed files back (each one whose old place is still free)."""
    for one in done.get("moved", []):
        if one["target"].exists() and not one["source"].exists():
            one["target"].rename(one["source"])
            one["info"].unlink(missing_ok=True)


def _delete(args: dict) -> str:
    """Delete each file or folder for good (F374: "permanently delete them"). No undo, so it always asks first."""
    found = _targets(args)
    said = f"Deleted {_what(found)} for good."  # named first: a deleted folder no longer looks like a folder
    for path in found:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()  # a link is removed, never what it points to
    return said


# ---------- move, rename, create ----------

def _move(args: dict) -> str:
    """Move the file or folder into another folder; a name taken there gets ' (2)'."""
    path = files._target(args)
    folder = _folder(str(args.get("to") or ""))
    if folder == path.parent:
        return f"{path.name} is already in {files._show(folder)}."
    if path.is_dir() and folder.resolve().is_relative_to(path.resolve()):
        raise ValueError("a folder can't go inside itself")
    target = _free(folder / path.name)
    path.rename(target)
    _DONE.update(source=path, target=target)
    return f"Moved {path.name} to {files._show(folder) or 'your home folder'}."


def _rename(args: dict) -> str:
    """Give the file a new name in the same folder (its ending stays if the new name has none)."""
    path = files._target(args)
    new = str(args.get("new_name") or "").strip()
    if not new or "/" in new or new.startswith("."):
        raise ValueError("say the new name (no slashes, not hidden)")
    if not Path(new).suffix and path.is_file():
        new += path.suffix
    target = path.with_name(new)
    if target.exists():
        raise FileExistsError(f"{new} already exists there")
    path.rename(target)
    _DONE.update(source=path, target=target)
    return f"Renamed {path.name} to {new}."


def _move_back(_args: dict, done: dict) -> None:
    """Undo a move or a rename: back to the old place, if that is still free."""
    if done.get("target") and done["target"].exists() and not done["source"].exists():
        done["target"].rename(done["source"])


def _create(args: dict) -> str:
    """Make a new folder, or a text file holding `text`. Never overwrites."""
    name = str(args.get("name") or "").strip()
    if not name or "/" in name or name.startswith("."):
        raise ValueError("what should it be called? (no slashes, not hidden)")
    parent = _folder(str(args.get("where") or "documents"))
    target = _free(parent / name)
    if args.get("folder"):
        target.mkdir()
    else:
        target.write_text(str(args.get("text") or ""), encoding="utf-8")
    _DONE.update(target=target, text=str(args.get("text") or ""), folder=bool(args.get("folder")))
    return f"Made the {'folder' if args.get('folder') else 'file'} {files._show(target)}."


def _uncreate(_args: dict, done: dict) -> None:
    """Remove what was made, but only while it is still as Jarvis made it (an empty folder, the same text)."""
    target = done.get("target")
    if not target or not target.exists():
        return
    if done["folder"] and not any(target.iterdir()):
        target.rmdir()
    elif not done["folder"] and target.read_text(encoding="utf-8") == done["text"]:
        target.unlink()


# ---------- receive: a file sent from a paired phone (v1.28, D163) ----------

def uploads_dir() -> Path:
    """Where the phone listener keeps an upload until this action takes it (~/.jarvis/cache/uploads)."""
    folder = paths.folder("cache") / "uploads"
    folder.mkdir(exist_ok=True)
    return folder


def _receive(args: dict) -> str:
    """Move an upload from the cache into ~/Downloads/From phone/ under a free name (never overwrites)."""
    temp, name = str(args.get("temp") or ""), Path(str(args.get("name") or "")).name  # only the last part
    if not temp or not name:
        raise ValueError("nothing to receive")
    source = Path(temp)
    if source.resolve().parent != uploads_dir().resolve() or not source.is_file():
        raise PermissionError("only a file a phone just sent can be received")
    folder = files.home() / "Downloads" / "From phone"
    folder.mkdir(parents=True, exist_ok=True)
    target = _free(folder / (name.lstrip(".") or "from-phone"))  # never a hidden file
    shutil.move(source, target)  # the cache and Downloads may be on different disks
    _DONE.update(source=source, target=target)
    return f"Saved {target.name} in Downloads, From phone."


# ---------- summarize: read a document's text ----------

TEXT_ENDINGS = {".txt", ".md", ".csv", ".json", ".py", ".js", ".ts", ".html", ".css", ".tex", ".log", ".yaml",
                ".yml", ".toml", ".ini", ".sh", ".c", ".cpp", ".h", ".java", ".rs", ".go", ".org", ".rst"}


def document_text(path: Path) -> str:
    """The plain text of a document: text files as they are, PDF via pdftotext, Word / OpenDocument from the XML
    inside the zip. ValueError for a type Jarvis can't read."""
    ending = path.suffix.lower()
    if ending in TEXT_ENDINGS:
        with open(path, encoding="utf-8", errors="replace") as file:
            return file.read(READ_LIMIT * 2)
    if ending == ".pdf":
        return tools.read(["pdftotext", "-l", "20", "-layout", str(path), "-"], timeout=30)
    if ending in (".docx", ".odt"):
        inner = "word/document.xml" if ending == ".docx" else "content.xml"
        with zipfile.ZipFile(path) as archive:
            xml = archive.read(inner).decode("utf-8", "replace")
        xml = re.sub(r"</w:p>|</text:p>|</text:h>", "\n", xml)  # paragraph ends become new lines
        return re.sub(r"<[^>]+>", "", xml)
    raise ValueError(f"I can't read {ending or 'that kind of'} files (text, PDF, Word and OpenDocument only)")


def _summarize(args: dict) -> str:
    """The document's text (cut to READ_LIMIT) for the brain to summarize; the file isn't changed."""
    path = files._target(args)
    if not path.is_file():
        raise ValueError(f"{path.name} is a folder, not a document")
    text = re.sub(r"\n{3,}", "\n\n", document_text(path)).strip()
    if not text:
        return f"{path.name} has no text I can read (it may be scanned pictures)."
    cut = f"\n[… cut: the first {READ_LIMIT} characters of {len(text)}]" if len(text) > READ_LIMIT else ""
    return f"The text of {files._show(path)}:\n{text[:READ_LIMIT]}{cut}"


# ---------- convert ----------

DOCUMENT_TO = {"pdf", "docx", "odt", "txt", "html", "xlsx", "ods", "csv", "pptx", "odp"}
IMAGE_TO = {"png", "jpg", "jpeg", "webp", "gif", "bmp", "tiff", "avif", "pdf"}
MEDIA_TO = {"mp3", "wav", "ogg", "opus", "flac", "m4a", "mp4", "mkv", "webm", "gif"}


def convert_command(path: Path, to: str, target: Path) -> list[str]:
    """The program and arguments that turn path into target (its type chosen by `to`)."""
    ending = path.suffix.lower()
    office = files.TYPES["document"] | files.TYPES["spreadsheet"] | files.TYPES["presentation"]
    if ending in files.TYPES["image"] and to in IMAGE_TO:
        return ["magick", str(path), str(target)]
    if ending in files.TYPES["audio"] | files.TYPES["video"] and to in MEDIA_TO:
        return ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(path), str(target)]
    if ending in office and to in DOCUMENT_TO:
        # LibreOffice names the output itself (same stem, in --outdir): the caller renames it to `target`
        return ["soffice", "--headless", "--convert-to", to, "--outdir", str(target.parent), str(path)]
    raise ValueError(f"I can't turn a {ending} file into {to}")


def _convert(args: dict) -> str:
    """Make a converted copy next to the file. The original is never touched."""
    path = files._target(args)
    to = str(args.get("to") or "").lower().strip().lstrip(".")
    if not to or not path.is_file():
        raise ValueError("convert which file into what (pdf, docx, png, mp3 …)?")
    if path.suffix.lower() == f".{to}":
        return f"{path.name} is already a {to} file."
    target = _free(path.with_suffix(f".{to}"))
    command = convert_command(path, to, target)
    if command[0] == "soffice" and target != path.with_suffix(f".{to}"):
        # LibreOffice names its output itself (the same stem) and would overwrite the file already there
        raise FileExistsError(f"{path.with_suffix('.' + to).name} already exists next to it")
    tools.change(command, timeout=CONVERT_S)
    if not target.exists():
        raise RuntimeError(f"{command[0]} finished but no {to} file appeared")
    _DONE.update(target=target)
    return f"Made {target.name} next to {path.name}."


def _unconvert(_args: dict, done: dict) -> None:
    """Undo a conversion: remove the copy it made (the original was never touched)."""
    if done.get("target"):
        done["target"].unlink(missing_ok=True)


# ---------- registration ----------

WHICH = {"path": "optional: path under home", "n": "optional: number from the last find",
         "name": "optional: words of the file's name"}
# trash and delete take several files in one action (F373): one question for all of them
SEVERAL = {**WHICH, "pick": "optional: several numbers from the last find, '1, 3'",
           "all": "optional: true = every file of the last find", "paths": "optional: a list of paths under home"}
NO_FILE = {"name": "jarvis usertest file that does not exist"}  # the examples: each stops at "I didn't find …"


def _which(a: dict) -> str:
    """'report.pdf' / 'file 2' / 'the file' for the questions."""
    return str(a.get("path") or a.get("name") or (f"file {a['n']}" if a.get("n") else "the file"))


# trash and delete are "loss" and in policy.FILES_ALWAYS_ASK: one yes or no at every level. The check freezes the
# files before the question; undo and the Trash bring trashed files back; a delete has no undo, and says so
register(Spec(kind="files.trash", title="Move files to the trash", risk="loss", run=_trash,
              describe=lambda a: f"move {_names(a)} to the trash", snapshot=_record, undo=_untrash, args=SEVERAL,
              example=NO_FILE, check=_freeze))
register(Spec(kind="files.delete", title="Delete files for good", risk="loss", run=_delete,
              describe=lambda a: f"delete {_names(a)} for good (it can't be undone)", args=SEVERAL,
              example=NO_FILE, check=_freeze))
register(Spec(kind="files.move", title="Move a file to another folder", risk="change", run=_move,
              describe=lambda a: f"move {_which(a)} to {a.get('to', '')}", snapshot=_record, undo=_move_back,
              args={**WHICH, "to": "the folder: downloads, documents … or a path under home"},
              example={**NO_FILE, "to": "documents"}))
register(Spec(kind="files.rename", title="Rename a file", risk="change", run=_rename,
              describe=lambda a: f"rename {_which(a)} to {a.get('new_name', '')}", snapshot=_record,
              undo=_move_back, args={**WHICH, "new_name": "the new name"}, example={**NO_FILE, "new_name": "x"}))
register(Spec(kind="files.create", title="Make a new folder or text file", risk="change", run=_create,
              describe=lambda a: f"make the {'folder' if a.get('folder') else 'file'} {a.get('name', '')}",
              snapshot=_record, undo=_uncreate,
              args={"name": "its name", "where": "optional: folder (default documents)",
                    "folder": "optional: true = a folder", "text": "optional: the file's text"},
              example={"name": "jarvis-usertest.txt", "where": "jarvis usertest folder that does not exist"}))
register(Spec(kind="files.summarize", title="Read a document to summarize it", risk="read", run=_summarize,
              describe=lambda a: f"read {_which(a)}", args=WHICH, example=NO_FILE))
register(Spec(kind="files.convert", title="Convert a file (pdf, docx, png, mp3 …)", risk="change", run=_convert,
              describe=lambda a: f"convert {_which(a)} to {a.get('to', '')}", snapshot=_record, undo=_unconvert,
              args={**WHICH, "to": "the new type: pdf, docx, txt, png, jpg, mp3, mp4 …"},
              example={**NO_FILE, "to": "pdf"}))
# "change": a new file in your Downloads, nothing overwritten; undo moves it back to the cache
register(Spec(kind="files.receive", title="Save a file sent from my phone", risk="change", run=_receive,
              describe=lambda a: f"save {Path(str(a.get('name', ''))).name or 'a file'} from your phone in Downloads",
              snapshot=_record, undo=_move_back, args={"temp": "the upload in Jarvis's cache", "name": "its name"},
              example={"temp": "", "name": ""}))  # stops at "nothing to receive": nothing moves
