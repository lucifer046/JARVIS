"""T0 rules for the system services (v1.26): diagnosis, status, backups, tasks, your files, system admin, notes.
Split out of rules.py (its size limit); same contract: a WHOLE normalised request -> (action kind, args), or None,
in well under a millisecond, never guessing.

    match("why is my laptop so slow")              -> ("system.diagnose", {})
    match("find my resume pdf")                    -> ("files.find", {"name": "resume", "type": "pdf"})
    match("organize my downloads")                 -> ("files.organize", {"where": "downloads"})
    match("check for updates")                     -> ("sys.updates", {})
    match("is there a jarvis update")              -> ("jarvis.update_check", {})   (v1.29, D238: Jarvis's own)
    match("update jarvis")                         -> ("jarvis.update", {})
    match("undo the jarvis update")                -> ("jarvis.update_undo", {})
    match("search my notes for linear algebra")    -> ("notes.search", {"query": "linear algebra"})
    match("who messaged me")                       -> ("inbox.all", {})
    match("my DBMS exam is on 3 December", …)      -> ("study.deadline_add", {"text": "DBMS exam is on 3 December"})
    match("which local model is loaded")           -> ("localmodel.status", {})

File rules need a file word ("file", "pdf", "photos" …), so "open spotify" or "find the bug" never become file
actions. `t` is the normalised text (control.normalise).
"""

import re

from jarvis.brain.fastpath.control import original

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


_NAME = r"(\w+(?: \w+)?)"  # one or two words: "Friday", "Optimus Prime"
_RENAME = re.compile(rf"(?:change|set) your name to {_NAME}|(?:rename yourself|call yourself)(?: to| as)? {_NAME}|"
                     rf"from now on (?:your name is|you are called|call yourself) {_NAME}")


def _services(t: str):
    """Diagnosis, the status report, backups and background tasks (v1.26 part 1, moved from rules.py)."""
    if re.fullmatch(r"why is (?:my |the )?(?:pc|computer|laptop|system|machine) (?:so )?(?:slow|lagging|laggy)|"
                    r"(?:diagnose|check) (?:my |the )?(?:pc|computer|laptop|system)|"
                    r"what(?:'s| s| is) slowing (?:down )?(?:my |the )?(?:pc|computer|laptop)(?: down)?", t):
        return "system.diagnose", {}
    if re.fullmatch(r"(?:give me (?:a |the )?)?status report|jarvis status|how are you doing", t):
        return "system.status", {}
    # v1.42 (D274): a new name for the assistant ("change your name to Friday"); "Jarvis" puts the old one back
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
    # F333: "open youtube music" and "open youtube music and play <song> song" are not files: a site or app name
    # before the type word, or a second command, is left to the other rules
    if (found := re.fullmatch(rf"open (?:my |the )?(.+?) (?:file|{_TYPE}){_PLACE}", t)) \
            and not re.search(r"\b(?:youtube|spotify|and|play)\b", found.group(1)):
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


# v1.29 (D238): Jarvis's own updates always say "jarvis" (or "your"/"yourself"), so "check for updates" stays the
# system's packages. "update yourself" is a control word (control.py): it installs a ready update, else restarts
_J = r"(?:jarvis|your|the jarvis)"
_JARVIS_CHECK = re.compile(rf"(?:is there|are there|any) (?:a |an )?(?:new )?{_J} (?:update|updates|version)|"
                           rf"check for (?:a )?(?:new )?{_J} (?:update|updates|version)|"
                           r"(?:is jarvis|are you) up to date|(?:what|which) version (?:are you|is jarvis|of jarvis)"
                           r"(?: running| on)?")
# "update jarvis" arrives as "update" (normalise drops a trailing "jarvis"); nothing ready -> the action says why
_JARVIS_UPDATE = re.compile(rf"update|upgrade|update jarvis|install (?:the )?(?:new )?{_J} (?:update|version)|"
                            r"upgrade jarvis|update to the new (?:jarvis )?version")
_JARVIS_UNDO = re.compile(rf"(?:undo|roll back|rollback|revert) (?:the |your |my )?(?:last )?{_J}? ?update|"
                          r"go back to (?:the |your )?(?:previous|old|last) (?:jarvis )?version")


def _admin(t: str):
    """System admin, the security check, notes and the phone (v1.26 part 3, D152); Jarvis's own updates (D238)."""
    if _JARVIS_CHECK.fullmatch(t):
        return "jarvis.update_check", {}
    if _JARVIS_UPDATE.fullmatch(t):
        return "jarvis.update", {}
    if _JARVIS_UNDO.fullmatch(t):
        return "jarvis.update_undo", {}
    if re.fullmatch(r"(?:check for|are there any|any) (?:system )?updates|(?:is|is my) (?:system|computer|laptop) "
                    r"up to date|how many updates (?:are there|are waiting|do i have)", t):
        return "sys.updates", {}
    if re.fullmatch(r"update (?:my |the )?(?:system|computer|laptop|packages|pc)|(?:run|start) (?:the )?(?:system )?"
                    r"update", t):
        return "sys.update", {}
    if found := re.fullmatch(r"is ([a-z0-9][a-z0-9._+-]*) installed", t):
        return "sys.packages", {"name": found.group(1)}
    if found := re.fullmatch(r"install (?:the )?(?:package )?([a-z0-9][a-z0-9._+-]*)(?: package)?", t):
        return "sys.install", {"name": found.group(1)}
    if re.fullmatch(r"(?:what|which) (?:docker )?containers are running|docker status|(?:show|list) (?:my )?(?:docker "
                    r")?containers", t):
        return "docker.status", {}
    if re.fullmatch(r"(?:which|what) (?:of my )?projects have (?:uncommitted|unsaved|unpushed) (?:changes|work)|"
                    r"did i (?:commit|push) (?:everything|my projects)|git status", t):
        return "git.status", {}
    if found := re.fullmatch(r"(?:git status (?:of|for)|did i push|did i commit) (?:my |the )?(.+?)(?: project)?", t):
        return "git.status", {"name": found.group(1)}
    if re.fullmatch(r"(?:run a |do a )?security (?:check|scan|audit)|(?:check|scan) (?:my )?(?:system |computer |"
                    r"laptop )?(?:security|for security problems)|is my (?:computer|laptop|system) secure", t):
        return "system.security", {}
    # F259: "what's listening on port 5173?", "what is on port 8080", "which ports are open"
    if found := re.fullmatch(r"(?:check )?(?:what(?: is|'s)?|who(?: is|'s)?) (?:listening|running) on port (\d+)|"
                             r"what(?: is|'s) (?:on|using) port (\d+)", t):
        return "system.ports", {"port": next(g for g in found.groups() if g)}
    if re.fullmatch(r"(?:which|what) ports are (?:open|listening)|(?:list|show) (?:the |my )?open ports|"
                    r"what(?: is|'s) listening(?: on my (?:computer|laptop|network))?", t):
        return "system.ports", {}
    if found := re.fullmatch(r"(?:search|look in|check) my notes (?:for|about) (.+)|what do my notes say about (.+)|"
                             r"find (.+) in my notes", t):
        return "notes.search", {"query": next(g for g in found.groups() if g)}
    if found := re.fullmatch(r"(?:send|push) (?:this )?to my phone (.+)|(?:notify|remind) my phone(?: that)? (.+)|"
                             r"send (.+) to my phone", t):
        return "phone.push", {"text": next(g for g in found.groups() if g)}
    return None


# ---------- v1.26 part 4: one inbox, study tools, local-model control ----------

_DUE_THING = r"(?:exam|test|quiz|assignment|homework|project|submission|presentation|viva|deadline|paper|lab)"
_ON_DAY = r"(?:is |are )?(?:on|due|due on|due by|by)"


def _part4(t: str, text: str):
    """"Who messaged me", deadlines and quizzes, and the local model (each needs its own words: never a guess)."""
    if re.fullmatch(r"who (?:has )?messaged me(?: anywhere| today| lately)?|did (?:anyone|anybody) message me|"
                    r"(?:any|do i have any) (?:new )?messages(?: anywhere)?|check (?:all )?my messages(?: anywhere)?|"
                    r"(?:one|my) inbox", t):
        return "inbox.all", {}
    # deadlines: "what's due this week", "my deadlines", "add a deadline …", "my DBMS exam is on 3 December"
    if found := re.fullmatch(r"what(?:'s| s| is) due(?: (this week|this month|today|tomorrow|soon))?|(?:show |list |"
                             r"what are )?(?:my |the )?(?:upcoming )?deadlines(?: (this week|this month))?", t):
        span = found.group(1) or found.group(2) or ""
        return "study.deadlines", {"days": {"this month": 31, "today": 1, "tomorrow": 2}.get(span, 7)}
    if found := re.fullmatch(r"(?:remove|delete|cancel) (?:the |my )?deadline (?:for |about |of )?(.+)|(?:remove|"
                             rf"delete|cancel) (?:the |my )?(.+? {_DUE_THING}) deadline", t):
        return "study.deadline_remove", {"text": next(g for g in found.groups() if g)}
    if found := re.fullmatch(rf"(?:add (?:a )?deadline:? |new deadline:? )(.+)|(?:my |the |our )?(.+? {_DUE_THING}"
                             rf"s? {_ON_DAY} .+)", t):
        return "study.deadline_add", {"text": original(text, next(g for g in found.groups() if g))}
    if re.fullmatch(r"quiz me(?: on (?:this|the|my) (?:pdf|document|file|notes|chapter))?", t):
        return "study.quiz", {}
    if found := re.fullmatch(r"quiz me on (?:my |the )?(.+?)(?: pdf| document| file)?", t):
        return "study.quiz", {"name": original(text, found.group(1))}
    # the local model (LM Studio): "model" is always said, so "load the page" is never one of these
    if re.fullmatch(r"(?:which|what) (?:local )?model is (?:loaded|running)|is (?:the |a )?local model "
                    r"(?:loaded|running)|local model status", t):
        return "localmodel.status", {}
    if re.fullmatch(r"how fast is (?:my |the )?local model|(?:test|check) (?:the )?local model(?:'s)? speed", t):
        return "localmodel.speed", {}
    if found := re.fullmatch(r"unload (?:the |my )?local models?|unload (?:the )?(.+?) (?:local )?model", t):
        return "localmodel.unload", {"name": found.group(1)} if found.group(1) else {}
    if found := re.fullmatch(r"load (?:the )?(?:local )?model (.+)|load (?:the )?(.+?) (?:local )?model|switch "
                             r"(?:the )?local model to (.+)", t):
        return "localmodel.load", {"name": next(g for g in found.groups() if g)}
    return None


def match(t: str, text: str = ""):
    """(kind, args) for a system-service, file, admin, notes, inbox, study or local-model request, or None.
    text: the original words (deadlines keep their capitals: "DBMS exam")."""
    return _rename(text or t) or _web_ui(t) or _services(t) or _part4(t, text or t) or _files(t) or _admin(t)


_PANEL = r"(?:web ui|web interface|control panel|dashboard|jarvis panel|settings page)"
_WEB_UI = re.compile(rf"(?:open|show|bring up|launch)(?: me)? (?:up )?(?:the |your |my )?(?:jarvis'?s? )?{_PANEL}"
                     rf"(?: {_PANEL})?(?: of(?: jarvis| yours)?)?(?: on (?:the )?(\w+)(?: page)?)?")


# F496: closing it is as plain as opening it; only these exact shapes, anything longer goes to the brain
_CLOSE_WEB_UI = re.compile(rf"(?:close|hide|exit|quit)(?: the| your| my)? (?:jarvis'?s? )?{_PANEL}"
                           rf"(?: {_PANEL})?(?: of(?: jarvis| yours)?)?")


def _web_ui(t: str):
    """F368: "open the control panel", "open the web UI of Jarvis", "show the dashboard on settings".
    F496: "close the control panel", "close the web UI of Jarvis"."""
    if found := _WEB_UI.fullmatch(t):
        return "ui.open", {"page": found.group(1)} if found.group(1) else {}
    if _CLOSE_WEB_UI.fullmatch(t):
        return "ui.close", {}
    return None


def _rename(text: str):
    """v1.42 (D274): "change your name to Friday" -> the assistant.name setting. Read from the raw words, because
    normalise() drops a trailing "jarvis" ("rename yourself to Jarvis" puts the old name back)."""
    words = re.sub(r"\s+", " ", re.sub(r"[^\w\s']", " ", text.lower())).strip()
    words = re.sub(r"^(?:hey |hi |hello |ok |okay )?(?:jarvis |\w+ )?(?=change|set|rename|call|from)", "", words)
    if found := _RENAME.fullmatch(words):
        return "jarvis.setting", {"key": "assistant.name", "value": next(g for g in found.groups() if g).title()}
    return None
