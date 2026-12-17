"""Community groups the owner keeps in WhatsApp's Archived folder (v1.46 part 15, D315): the daemon's side.

    results, problem = await whatsapp_archived.after_scan(conv, settings, found)   # a full check's unread answer
    whatsapp_archived.rose(fresh.get("archived_unread"), settings)                 # did the Archived number go up?

The extension looks in Archived itself, in the background, and puts the page back as it found it (archive.js). This
file is only what the daemon does with the answer: it keeps only archived results that are confirmed community groups
(a second check, the extension makes the first), remembers which confirmed groups sit in Archived (the `archived`
flag in community.py, which the extension is told so it can keep them there), and decides when the number on the
Archived entry rising means a check is due. Groups in no community are never looked for in Archived.
"""

from jarvis.core import log
from jarvis.whatsapp import community

logger = log.get("whatsapp")
# the number shown on WhatsApp's Archived entry the last time it was looked at (None = not seen yet), when a rise was
# last noticed ("pending", None = none waiting) and when a check was last started because of one ("at"); memory only
LAST = {"unread": None, "pending": None, "at": None}
COOLDOWN_S = 300  # at most one check started by the Archived number every 5 minutes (I3)


def only_community(settings: dict, counts: list[dict]) -> list[dict]:
    """Unread results without any archived one that isn't a confirmed community group (not off, with a community):
    a group in no community is never read from Archived, whatever the extension said."""
    return community.only_community_archived(settings, counts)


async def after_scan(conv, settings: dict, found: dict) -> tuple[list[dict], str]:
    """A full check's unread answer -> (the usable results, a sentence for the digest about Archived or ""):
    archived results of other groups are dropped, and each confirmed group's archived flag follows where the scan saw
    it (in Archived, or in the main list). A changed flag is sent to the extension at once."""
    counts = only_community(settings, found["groups"])
    if community.set_archived({c["group"]: bool(c.get("archived")) for c in counts}):
        logger.info("WhatsApp: the groups kept in Archived changed")  # never a name
        await conv.whatsapp.send_allowed()
    return counts, skipped_note(str(found.get("archived_problem") or "")) + closed_note(found)


def skipped_note(problem: str) -> str:
    """A sentence for the digest when Archived couldn't be looked in ("" when nothing went wrong)."""
    return f" ({problem}, so I skipped your archived groups.)" if problem else ""


def closed_note(found: dict) -> str:
    """A sentence when the owner had Archived open and the extension could not open it again afterwards (M7)."""
    return " (I couldn't open your Archived folder again after looking; please open it if you want it.)" \
        if found.get("archived_left_closed") else ""


def rose(value, settings: dict) -> bool:
    """Did the number on the Archived entry go UP since the last look, while a confirmed group is archived? Only a
    rise counts: someone else's archived chat left unread keeps the number the same and never triggers again. The
    first look only remembers the number; no entry (None) forgets it."""
    if isinstance(value, bool) or not isinstance(value, int):
        LAST["unread"] = None
        return False
    before, LAST["unread"] = LAST["unread"], value
    kept = any(g["archived"] and g["community"] and g["mode"] != "off" for g in settings["groups"])
    return kept and before is not None and value > before


def due(value, settings: dict, now: float) -> bool:
    """Should a check start now because the Archived number went up (I3)? A rise is noted; the number must then have
    stayed quiet for the realtime `settle_s` (as D131 does for auto groups) and the last such check must be at least
    COOLDOWN_S ago, so a busy archived chat can't start a full check every look. The rise waits through a cooldown and
    fires once it ends. A number that falls to 0 forgets a waiting rise (the owner read it)."""
    if rose(value, settings):
        LAST["pending"] = now  # a further rise restarts the quiet time
    elif value == 0:
        LAST["pending"] = None
    if LAST["pending"] is None:
        return False
    cooling = LAST["at"] is not None and now - LAST["at"] < COOLDOWN_S
    if now - LAST["pending"] < float(settings["realtime"].get("settle_s", 60)) or cooling:
        return False
    LAST["pending"], LAST["at"] = None, now
    return True
