"""What the window in front counts as: work, study or other (v1.35, D183). Split out of actions/day.py (size limit),
which the rest of Jarvis uses it through (day.look(), day.Seen …).

    seen = look()      -> Seen(kind="work", app="Chrome", profile="Work", key=(address, title))

Work = a Chrome window of a profile in worktime.profiles ("Work"), except sites in worktime.exclude (WhatsApp, which
runs in the Work profile too). Study = a window of a profile in worktime.study_profiles, or any other window (not
Work) whose title has one of worktime.study_words in it ("OS Concepts - Live Session Week 5" in Personal, "Practice
OSConcepts questions" on a practice site), or on a site in worktime.study_sites (F300: chatgpt.com, where a question's
title has no study word; "this is for study" adds a site), or a lecture
playing behind a window that would be "other" (F201: a lecture watched together over Meet keeps the call in front;
the playing video's title or channel has a study word, `lecture_playing`). A normal Chrome window does not say its
profile (every one is "google-chrome", and the title has no profile name), so its title is matched with
each connected profile's tabs through Open Browser Use (a few ms; only when the window or its title changed), or
for a profile without the extension (F256), with the tab titles Chrome saves in each profile's session file. A
web-app window says its profile in its class ("chrome-web.whatsapp.com__-Profile_1").
The answer reader (F280) counts as study: what it shows is a worked answer to something you are studying.
System-wide (F301, D232): any window the rules leave as "other" (any app, not only Chrome) whose app and title Claude
judged to be study (services/study_judge.py) is study; the verdicts are kept in ~/.jarvis/data/study_judged.json, so
each title is judged once. "This is for study" and "this isn't study" set your own verdict for a title (`remember`
with by_you), which wins over the rules too (a title with a study word, a study site, a Study profile), but never
over Work.
"""

import json
import re
from dataclasses import dataclass, replace
from urllib.parse import urlsplit

from jarvis.browser import obu, profiles
from jarvis.core import config, paths
from jarvis.hands import desktop, media, tools

# a normal Chrome window's class, whatever its profile; on a Mac (P3) Chrome's bundle id, lower case
CHROME = ("google-chrome", "google-chrome-stable", "com.google.chrome")
MAC_WEB_APP = "com.google.chrome.app."  # a Mac's installed web app (WhatsApp) is a bundle of its own: …app.<id>
CHROME_TITLE = " - Google Chrome"  # Chrome ends every window title with this
READER = "Answer reader"  # the reader's name in the totals (F280)
_LOOK: dict = {"key": None, "seen": None}  # the last Chrome window looked up, reused while it doesn't change
JUDGED_MAX = 2000  # verdicts kept (the oldest go first): a few weeks of titles, a small file
YOURS = "you:"  # a verdict you gave ("you:other"), not Claude's: it wins over the rules (F302)


# ---------- what is in front ----------

@dataclass(frozen=True)
class Seen:
    """What the window in front counts as."""
    kind: str  # work | study | other | none (no window, or Hyprland can't say)
    app: str = ""  # "Chrome", "Code", "web.whatsapp.com" …
    profile: str = ""  # the Chrome profile's name, "" when it isn't Chrome or can't be told
    key: tuple = ()  # (address, title): a new key = the owner did something
    site: str = ""  # the site of a Chrome tab in front ("chatgpt.com"), "" when it isn't Chrome or can't be told


def _site(url: str) -> str:
    """'https://web.whatsapp.com/…' -> 'web.whatsapp.com'."""
    return (urlsplit(str(url)).hostname or "").lower()


def _profile_name(directory: str) -> str:
    """'Profile 1' -> 'Work' (the name you gave it in Chrome); the folder name when it isn't found."""
    found = next((p for p in profiles.every() if p.browser == "chrome" and p.directory.lower() == directory.lower()),
                 None)
    return found.name if found else directory


def chrome_profile(window: desktop.Window) -> tuple[str, str]:
    """(profile name, site of the tab in front) for a Chrome window; ("", "") when it can't be told."""
    app = window.app.lower()
    if app.startswith("chrome-") and "__-" in app:  # a web app: "chrome-web.whatsapp.com__-Profile_1"
        site, _, directory = window.app[len("chrome-"):].partition("__-")
        return _profile_name(directory.replace("_", " ")), site.lower()
    if app not in CHROME:
        return "", ""
    title = window.title.removesuffix(CHROME_TITLE).strip()
    best = None  # (rank of the tab in its profile's most-recently-used order, profile name, site)
    try:
        rows = obu.connected()
    except obu.Unavailable:
        rows = []  # F256: Chrome's saved sessions may still tell (below)
    for row in rows:
        try:
            tabs = obu.user_tabs(str(row.get("directory", "")))
        except obu.Unavailable:
            continue  # that profile's extension is reconnecting: the others may still tell
        for rank, tab in enumerate(tabs):
            if str(tab.get("title", "")).strip() == title:
                # the same page open in two profiles: the profile that used it most recently is the one in front
                if best is None or rank < best[0]:
                    best = (rank, str(row.get("displayName") or row.get("directory")), _site(tab.get("url", "")))
                break
    if best:
        return best[1], best[2]
    found = profiles.holding(title)  # F256: a profile without the extension (Study): Chrome's saved session
    return (found.name, "") if found else ("", "")


def _named(name: str, setting: str) -> bool:
    """Is this profile name in a list setting (worktime.profiles …)? Case does not matter."""
    return bool(name) and name.lower() in {str(n).lower() for n in config.get(setting) or []}


def _on(site: str, setting: str) -> bool:
    """Is the site one of a list setting's sites, or under one ("www.chatgpt.com" is on "chatgpt.com")?"""
    return bool(site) and any(site == s or site.endswith("." + s) for s in map(str, config.get(setting) or []))


def _study_title(title: str) -> bool:
    """Has the window's title one of worktime.study_words in it, as a whole word or its plural? ("Live Session" and
    "Lectures" yes; "coursera" no for "course".)"""
    words = [str(w).strip() for w in config.get("worktime.study_words") or [] if str(w).strip()]
    return bool(words) and re.search(r"\b(" + "|".join(map(re.escape, words)) + r")(s|es)?\b", title, re.I) is not None


def kind_of(profile: str, site: str, title: str = "") -> str:
    """work / study / other for a Chrome profile, the site and the window title in front (WhatsApp never counts as
    work). The Work profile is always work: a work page whose title says "course" stays work, so the limit can't be
    dodged by a title."""
    if _named(profile, "worktime.profiles"):
        return "other" if _on(site, "worktime.exclude") else "work"
    # lectures are mostly watched in Personal: the title tells them from the rest of YouTube; practice and questions
    # too (F300), and a study site whatever its title (ChatGPT names a chat after its question)
    studying = _named(profile, "worktime.study_profiles") or _on(site, "worktime.study_sites") or _study_title(title)
    return "study" if studying else "other"


def lecture_playing() -> bool:
    """Is a lecture playing anywhere, even in a tab behind the window in front? Its title or its channel (a YouTube
    video's artist, "WEB II") has one of worktime.study_words. False when nothing plays or it can't be told."""
    try:
        title, channel = media.playing_track()
    except (tools.Unavailable, RuntimeError):  # no session bus or gdbus
        return False
    return _study_title(title) or _study_title(channel)


def _app_name(window: desktop.Window, site: str) -> str:
    """A short name for the totals: 'Chrome', 'Code', 'Claude' (com.anthropic.Claude) or a web app's site."""
    if window.app.lower() in CHROME:
        return "Chrome"
    if window.app.lower().startswith(MAC_WEB_APP):  # its bundle id ends in a random id: the title names it
        return site or window.title[:30] or "Chrome app"
    return site or window.app.split(".")[-1]


def look() -> Seen:
    """What the window in front counts as now. A Chrome window is looked up again only when it or its title
    changed, so a quiet afternoon on one page costs one Hyprland call every 30 s."""
    try:
        window = desktop.active()
    except (tools.Unavailable, RuntimeError):
        return Seen("none")
    if window is None:
        return Seen("none")
    key = (window.address, window.title)
    if window.app.startswith(desktop.READER_CLASS):  # F280: its answers are worked study answers
        return Seen("study", READER, "", key)
    if _LOOK["key"] == key:
        return _LOOK["seen"]
    profile, site = chrome_profile(window)
    seen = Seen(kind_of(profile, site, window.title), _app_name(window, site), profile, key, site)
    verdict = _verdicts().get(judge_key(seen), "")
    if seen.kind != "work" and verdict.startswith(YOURS):  # you said what this title is: that wins (F302)
        seen = replace(seen, kind=verdict.removeprefix(YOURS))
    elif seen.kind == "other" and verdict == "study":  # F301: Claude judged this title to be study
        seen = replace(seen, kind="study")
    # an unknown Chrome window (its profile's extension not connected yet) is looked up again next time
    if profile or window.app.lower() not in CHROME:
        _LOOK.update(key=key, seen=seen)
    return seen


# ---------- what Claude judged (F301, D232) ----------

def _judged_file():
    """~/.jarvis/data/study_judged.json: {"app|title": "study" | "other" | "you:study" | "you:other"}, oldest
    first."""
    return paths.folder("data") / "study_judged.json"


def judge_key(seen: Seen) -> str:
    """'Chrome|BLEU score example - ChatGPT': the app and its title without the browser's name and an unread count
    ("(3) "), so a new message doesn't make a page new."""
    title = seen.key[1] if len(seen.key) > 1 else ""
    title = re.sub(r"^\(\d+\)\s*", "", title.removesuffix(CHROME_TITLE)).strip()
    return f"{seen.app}|{title}"


def stored(seen: Seen) -> str:
    """The verdict as kept ("you:study", "other" …; "" none), for undo."""
    return str(_verdicts().get(judge_key(seen), ""))


def _verdicts() -> dict:
    """Every kept verdict; {} when there are none (or the file can't be read)."""
    try:
        found = json.loads(_judged_file().read_text())
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def judged(seen: Seen) -> str:
    """'study', 'other', or '' when this app and title were never judged (by Claude or by you)."""
    return str(_verdicts().get(judge_key(seen), "")).removeprefix(YOURS)


def remember(seen: Seen, kind: str, by_you: bool = False) -> str:
    """Keep a verdict for this app and title ("" forgets it); by_you: your own, which wins over the rules. Returns
    the verdict it had as stored ("you:other" …), so undo can put it back exactly."""
    verdicts, key = _verdicts(), judge_key(seen)
    before = str(verdicts.pop(key, ""))  # popped: a verdict set again moves to the newest end
    if kind:
        verdicts[key] = kind if kind.startswith(YOURS) or not by_you else YOURS + kind
    for old in list(verdicts)[:max(0, len(verdicts) - JUDGED_MAX)]:
        del verdicts[old]
    paths.write_text_atomic(_judged_file(), json.dumps(verdicts))
    forget_look()  # the window in front is looked at again, with this verdict
    return before


def forget_look() -> None:
    """Look up the window in front again next time (F242: a study word was just learned, so its kind may change)."""
    _LOOK.update(key=None, seen=None)
