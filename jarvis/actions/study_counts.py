"""What counts as study, said by you (split out of actions/study_mode.py, size limit): "this is for study" and
"this isn't study". Registered by importing actions/study_mode.py, which imports this file at its end.

    studymode.allow {}       "this is for study", "this is a lecture" (F241): what is in front counts as study
    studymode.not_study {}   "this isn't study" (F302): the window in front's title is not study, for good

"This is for study" (F242, F300, F301): a playing lecture's course becomes a study word; a site (not Work, never all of
YouTube) becomes a study site; any other window's title is study for good, and in study mode its whole app until the
session ends. "This isn't study" (F302) wins over the rules and Claude's verdict for that title, never over Work. Both
are kept as your own verdict in ~/.jarvis/data/study_judged.json (actions/day_look.py) and can be undone.
"""

from jarvis.actions import day
from jarvis.actions.registry import Spec, register
from jarvis.actions.study_mode import _playing_course, active, label, load, save
from jarvis.core import config

# F300: sites with lectures and everything else: "this is for study" there never makes the whole site study (F242)
MIXED_SITES = ("youtube.com", "youtu.be")


def _allow(args: dict) -> str:
    """'This is for study': what is in front counts as study.
    1. A video playing in the browser: its course becomes a study word, for good (F242, 11-30 01:23: allowing all of
       "YouTube" was too broad and was forgotten at the session's end).
    2. Another site (not Work): it goes in worktime.study_sites, for good, in study mode or not (F300, 12-04: the
       practice site and ChatGPT were allowed only until the session ended, and never counted in the day's study time).
    3. Anything else (an app, a YouTube page with nothing playing): this window's title is study for good, whatever
       the study judge said (F301: system-wide), and in study mode the whole app or site until the session ends.
       The Work profile stays work: only the session's warnings stop."""
    running = active()
    session = load()
    seen = day.look()
    session["drift"] = {}  # a warning about the window in front no longer stands
    if course := _playing_course(seen):
        words = [str(w) for w in config.get("worktime.study_words") or []]
        if course.lower() not in {w.lower() for w in words}:
            config.set_value("worktime.study_words", words + [course])
        day.forget_look()  # the window in front is looked at again, now with the new word
        if running:
            save(session)
        return f"Noted, sir: {course} counts as study from now on."
    name = label(seen)
    site = seen.site.removeprefix("www.")
    if site and seen.kind != "work" and not any(site == m or site.endswith("." + m) for m in MIXED_SITES):
        sites = [str(s) for s in config.get("worktime.study_sites") or []]
        if site not in sites:
            config.set_value("worktime.study_sites", sites + [site])
        day.forget_look()
        if running:
            save(session)
        return f"Noted, sir: {name} counts as study from now on."
    window = "page" if seen.app == "Chrome" else "window"
    if seen.kind != "work":
        day.remember(seen, "study", by_you=True)  # this app and title, for good, over the rules (F301, F302)
    if not running:
        if seen.kind == "work":
            return "You're not in study mode, sir."
        return f"Noted, sir: this {name} {window} counts as study from now on."
    session["allowed"] = sorted(set(session.get("allowed") or []) | {name.lower()})
    save(session)
    if seen.kind == "work":
        return f"Noted, sir: {name} counts as study until this session ends."
    return f"Noted, sir: {name} counts as study until this session ends, and this {window} from now on."


def _allow_snapshot(args: dict) -> dict:
    """The study words and sites, the session's allowed apps and the window in front's verdict before a "this is for
    study" (undo puts them back)."""
    seen = day.look()
    return {"words": list(config.get("worktime.study_words") or []),
            "sites": list(config.get("worktime.study_sites") or []), "allowed": list(load().get("allowed") or []),
            "seen": seen, "verdict": day.stored(seen)}


def _allow_undo(args: dict, before: dict) -> None:
    """Undo "this is for study": the study words and sites and the allowed apps as they were."""
    config.set_value("worktime.study_words", before["words"])
    config.set_value("worktime.study_sites", before.get("sites", []))
    if before.get("seen") and before["seen"].kind != "work":
        day.remember(before["seen"], before.get("verdict", ""))  # the verdict as it was (Claude's, yours or none)
    session = load()
    if session:  # no session file: nothing was allowed in one
        session["allowed"] = before["allowed"]
        save(session)
    day.forget_look()


def _not_study(args: dict) -> str:
    """'This isn't study' (F302): the window in front's title is not study, for good, whatever the rules or the study
    judge said (a title with a study word, a study site, Claude's verdict). In study mode, its app or site is no longer
    allowed for the session either, so it is a drift again. Work stays work."""
    seen = day.look()
    if seen.kind == "none":
        return "There's no window in front, sir."
    if seen.kind == "work":
        return "That's work, sir: it never counts as study."
    day.remember(seen, "other", by_you=True)
    if active():
        session = load()
        session["allowed"] = [a for a in session.get("allowed") or [] if a != label(seen).lower()]
        save(session)
    window = "page" if seen.app == "Chrome" else "window"
    return f"Noted, sir: this {label(seen)} {window} doesn't count as study from now on."


def _not_study_snapshot(args: dict) -> dict:
    """The window in front's verdict and the session's allowed apps before "this isn't study" (undo puts them back)."""
    seen = day.look()
    return {"seen": seen, "verdict": day.stored(seen), "allowed": list(load().get("allowed") or [])}


def _not_study_undo(args: dict, before: dict) -> None:
    """Undo "this isn't study": the verdict and the allowed apps as they were."""
    if before["seen"].kind not in ("none", "work"):
        day.remember(before["seen"], before["verdict"])
    session = load()
    if session:
        session["allowed"] = before["allowed"]
        save(session)


register(Spec(kind="studymode.allow", title="Count the app in front as study", risk="change", run=_allow,
              describe=lambda a: "count the window in front as study (its site or a playing lecture's course, "
                                 "for good)",
              snapshot=_allow_snapshot, undo=_allow_undo, example={}))
register(Spec(kind="studymode.not_study", title="Count the window in front as not study", risk="change",
              run=_not_study, describe=lambda a: "count the window in front as not study, for good",
              snapshot=_not_study_snapshot, undo=_not_study_undo, example={}))
