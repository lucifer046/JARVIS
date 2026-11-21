"""T0 rules for the system services (v1.26): diagnosis, status, backups, background tasks and your files.
Split out of rules.py (its size limit); same contract: a WHOLE normalised request -> (action kind, args), or None,
in well under a millisecond, never guessing.

    match("why is my laptop so slow")              -> ("system.diagnose", {})
    match("find my resume pdf")                    -> ("files.find", {"name": "resume", "type": "pdf"})
    match("organize my downloads")                 -> ("files.organize", {"where": "downloads"})

File rules need a file word ("file", "pdf", "photos" …), so "open spotify" or "find the bug" never become file
actions. `t` is the normalised text (control.normalise).
"""

import re

# spoken type words -> files.find's type
TYPE_WORDS = {"pdf": "pdf", "pdfs": "pdf", "document": "document", "documents": "document", "doc": "document",
              "docs": "document", "photo": "image", "photos": "image", "picture": "image", "pictures": "image",
              "image": "image", "images": "image", "screenshot": "image", "screenshots": "image", "video": "video",
              "videos": "video", "song": "audio", "songs": "audio", "music": "audio", "audio": "audio",
              "recording": "audio", "recordings": "audio", "spreadsheet": "spreadsheet", "spreadsheets": "spreadsheet",
              "excel": "spreadsheet", "presentation": "presentation", "presentations": "presentation",
              "slides": "presentation", "zip": "archive", "zips": "archive", "archive": "archive",
              "archives": "archive", "installer": "installer", "installers": "installer"}
_TYPE = "|".join(sorted(TYPE_WORDS, key=len, reverse=True))
_PLACE = (r"(?: (?:in|from|on) (?:my |the )?(downloads|documents|desktop|pictures|photos|music|videos|home)"
          r"(?: folder)?)?")
_WHEN = r"(?: (?:from )?(today|yesterday|this week|last week))?"
_DAYS = {"today": 1, "yesterday": 2, "this week": 7, "last week": 14}
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "last": -1}


def _services(t: str):
    """Diagnosis, the status report, backups and background tasks (v1.26 part 1, moved from rules.py)."""
    if re.fullmatch(r"why is (?:my |the )?(?:pc|computer|laptop|system|machine) (?:so )?(?:slow|lagging|laggy)|"
                    r"(?:diagnose|check) (?:my |the )?(?:pc|computer|laptop|system)|"
                    r"what(?:'s| s| is) slowing (?:down )?(?:my |the )?(?:pc|computer|laptop)(?: down)?", t):
        return "system.diagnose", {}
    if re.fullmatch(r"(?:give me (?:a |the )?)?status report|jarvis status|how are you doing", t):
        return "system.status", {}
    if re.fullmatch(r"back ?up (?:my |your |the )?(?:data|memories|stuff)(?: now)?", t):
        return "backup.now", {}
    if re.fullmatch(r"what(?:'s| s|s| is) running(?: in the background)?|what tasks are running|(?:list|show) "
                    r"(?:the )?(?:background )?tasks", t):
        return "task.list", {}
    if found := re.fullmatch(r"(?:cancel|stop) (?:the )?(research|backup|background tasks?|tasks)", t):
        kind = found.group(1)
        return "task.cancel", {"kind": kind} if kind in ("research", "backup") else {}
    return None


def _place(word: str | None) -> dict:
    """{"where": "downloads"} for a named folder, {} for none."""
    return {"where": word} if word else {}


def _files(t: str):
    """Family H part 1: find, open, recent work, space, duplicates, organize Downloads."""
    # 1. duplicates before find: "find duplicate files in downloads" is not a file called "duplicate"
    if found := re.fullmatch(rf"(?:find|look for|show|check for) (?:any |the )?duplicate(?: files|s)?{_PLACE}", t):
        return "files.duplicates", _place(found.group(1))
    # 2. find: "find all pdfs in documents" (type only) is tried before "find my resume pdf" (name + type),
    #    so the folder word "documents" is never taken for the type
    verb = r"(?:find|search for|look for|locate|where (?:is|are)|show me) (?:my |the |all |a |any )?"
    name = None
    found = re.fullmatch(rf"{verb}(file|files|{_TYPE}){_PLACE}{_WHEN}", t)
    if not found and (found := re.fullmatch(rf"{verb}(.+?) (file|files|{_TYPE}){_PLACE}{_WHEN}", t)):
        name = found.group(1)
    if found:
        word, place, when = found.groups()[-3:]
        if name in ("recent", "new", "latest"):
            name = None
        args = {**({"name": name} if name else {}), **({"type": TYPE_WORDS[word]} if word in TYPE_WORDS else {}),
                **_place(place), **({"days": _DAYS[when]} if when else {})}
        if args.get("name") or args.get("type"):
            return "files.find", args
    # 3. open: "open the second file" (from the latest find) / "open my budget file"
    if found := re.fullmatch(r"open (?:the )?(\w+) (?:file|one of those files)", t):
        if (n := ORDINALS.get(found.group(1))) is not None:
            return "files.open", {"n": n}
    if found := re.fullmatch(rf"open (?:my |the )?(.+?) (?:file|{_TYPE}){_PLACE}", t):
        return "files.open", {"name": found.group(1), **_place(found.group(2))}
    # 4. recent work, space, organize
    if re.fullmatch(r"what (?:did i|have i) (?:work(?:ed)? on|change|changed|edit|edited)"
                    r"(?: today| yesterday| this week)?|(?:show|list) (?:me )?my recent files|"
                    r"what files did i (?:change|edit|work on)(?: today| yesterday| this week)?", t):
        return "files.recent", {"days": next((days for word, days in _DAYS.items() if t.endswith(word)), 1)}
    if found := re.fullmatch(rf"what(?:'s| s|s| is) (?:taking up|using|eating) (?:all )?(?:(?:my|the) )?"
                             rf"(?:so much )?(?:disk )?space{_PLACE}|where did (?:all )?my (?:disk )?space go", t):
        return "files.space", _place(found.group(1))
    if re.fullmatch(r"(?:organi[sz]e|sort|tidy up|clean up) (?:my |the )?downloads(?: folder)?", t):
        return "files.organize", {"where": "downloads"}
    return None


def match(t: str):
    """(kind, args) for a system-service or file request, or None."""
    return _services(t) or _files(t)
