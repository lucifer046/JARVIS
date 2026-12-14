"""L1 site skills (browser.md §5, D19, v1.23): fast, deterministic steps for the sites you use most, each with a
postcondition. They are accelerators only: when one fails, the generic agent (L2/L3) still works.

    search_url("youtube", "lofi beats")          -> "https://www.youtube.com/results?search_query=lofi+beats"
    search_url("flipkart", "earbuds", "price")   -> sorted by price, low to high
    gmail_rows(profile, tab)                      -> [{"from", "subject", "snippet", "when", "unread"}]
    youtube(profile, tab, "speed", 1.5)           -> "Playing at 1.5x."
    call_control(snapshot, "mute")                -> the ref of the button that mutes the call (Meet, Zoom, Teams,
                                                     Discord), or None
    named(snapshot, "join now")                   -> the refs of the elements a person would call that (F39, F41)

Shopping is search, sort and open only: a click on add-to-cart / buy / checkout on Amazon or Flipkart is refused
(policy `_SHOPPING_STOP`, browser.md §5). Mail and calendar text is read only when you ask for it.
"""

import re
from urllib.parse import quote, quote_plus

from jarvis.browser import obu, page

# ---------- search pages (site -> URL template; {q} = the words, quoted) ----------

SEARCH = {
    "google": "https://www.google.com/search?q={q}",
    "youtube": "https://www.youtube.com/results?search_query={q}",
    "amazon": "https://www.amazon.in/s?k={q}",
    "flipkart": "https://www.flipkart.com/search?q={q}",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search={q}",
    "github": "https://github.com/search?q={q}",
    "maps": "https://www.google.com/maps/search/{q}",
    "gmail": "https://mail.google.com/mail/u/0/#search/{q}",
    "drive": "https://drive.google.com/drive/search?q={q}",
    "images": "https://www.google.com/search?tbm=isch&q={q}",
    "news": "https://news.google.com/search?q={q}",
}
SORT = {  # site -> sort word -> extra query
    "amazon": {"price": "&s=price-asc-rank", "price high": "&s=price-desc-rank", "rating": "&s=review-rank",
               "newest": "&s=date-desc-rank"},
    "flipkart": {"price": "&sort=price_asc", "price high": "&sort=price_desc", "rating": "&sort=popularity",
                 "newest": "&sort=recency_desc"},
    "youtube": {"newest": "&sp=CAI%253D", "views": "&sp=CAM%253D"},
}
GMAIL, CALENDAR, DRIVE = ("https://mail.google.com/mail/u/0/", "https://calendar.google.com/calendar/r/",
                          "https://drive.google.com/drive/")
GMAIL_VIEWS = ("sent", "starred", "drafts", "scheduled", "spam", "trash", "important", "snoozed", "all")
PAGES = {  # site -> a page by name (no search words)
    "gmail": {"inbox": GMAIL + "#inbox", "unread": GMAIL + "#search/is%3Aunread",
              **{view: GMAIL + "#" + view for view in GMAIL_VIEWS}},  # F108: every Gmail view, not only the inbox
    "calendar": {"today": CALENDAR + "day", "week": CALENDAR + "week", "agenda": CALENDAR + "agenda"},
    "drive": {"recent": DRIVE + "recent", "home": DRIVE + "my-drive"},
}
# F438: the briefing's unread mail leaves out Gmail's Promotions and Social tabs (an offer Gmail marked important was
# named in it); "read my unread mail" still reads them all
BRIEF_UNREAD = GMAIL + "#search/is%3Aunread+-category%3Apromotions+-category%3Asocial"


def search_url(site: str, query: str, sort: str = "") -> str:
    """The search page of a site for these words (and a sort, where the site has one). ValueError if unknown."""
    site = site.lower().strip()
    if site not in SEARCH:
        raise ValueError(f"I have no search skill for {site!r} (I know {', '.join(sorted(SEARCH))})")
    url = SEARCH[site].format(q=quote_plus(query.strip()))
    if sort:
        extra = SORT.get(site, {}).get(sort.lower().strip())
        if extra is None:
            raise ValueError(f"{site} can't be sorted by {sort!r}")
        url += extra
    return url


def page_url(site: str, name: str) -> str:
    """A named page of a site (gmail inbox, gmail label college, calendar today …). ValueError if unknown."""
    if site.lower() == "gmail" and name.lower().startswith("label "):  # F108: a Gmail label by its name
        return GMAIL + "#label/" + quote_plus(name[6:].strip())
    try:
        return PAGES[site.lower()][name.lower()]
    except KeyError:
        known = ", ".join(f"{s} {n}" for s, names in PAGES.items() for n in names)
        raise ValueError(f"I don't know that page (I know {known})") from None


# ---------- shopping stop ----------

SHOPPING_SITES = ("amazon.", "flipkart.")
SHOPPING_STOP = re.compile(r"\b(add to (cart|basket|bag)|buy now|buy|checkout|check out|place (your )?order|"
                           r"proceed to (buy|pay|checkout)|pay now|go to cart|one-click)\b", re.I)


def shopping_stop(url: str, label: str) -> bool:
    """True when a click would put something in a cart or buy it on a shopping site (never done by Jarvis)."""
    return any(site in url.lower() for site in SHOPPING_SITES) and bool(SHOPPING_STOP.search(label))


# ---------- Gmail ----------

# Gmail keeps earlier lists in the page, hidden, after you switch view or search: only the rows you can see count,
# so "row 3" means the third row on screen (F105)
GMAIL_VISIBLE = "[...document.querySelectorAll('tr.zA')].filter(r => r.offsetParent !== null)"
GMAIL_ROWS = """(() => """ + GMAIL_VISIBLE + """.slice(0, 15).map(r => {
  const who = r.querySelector('.yX .yP, .yX .zF, .yW span[email]');
  const text = s => (r.querySelector(s) || {}).innerText || '';
  return {from: who ? (who.getAttribute('name') || who.innerText) : text('.yX'), subject: text('.bog'),
          snippet: text('.y2').replace(/^\\s*-\\s*/, ''), when: text('td.xW span, td.xW'),
          unread: r.classList.contains('zE'),
          important: !!r.querySelector('[aria-label^="Important because"]')};
}))()"""


def gmail_rows(profile: str, tab: int) -> list[dict]:
    """The rows of the Gmail list open in the tab (sender, subject, snippet, time, unread), secrets stripped."""
    rows = obu.evaluate(profile, tab, GMAIL_ROWS) or []
    return [{k: page.clean_text(str(v)).strip() if isinstance(v, str) else v for k, v in row.items()} for row in rows]


# F107: mail that is counted, not read out (meeting records, invitations answered, newsletters, no-reply senders).
# (?!\w) ends a word instead of \b, because "accepted:" and "re:" end in a colon
# v1.41 (D273, the owner's request): a work inbox full of Meet's own mail: updates, attendance sheets, recordings,
# transcripts and Gemini's notes are routine too
ROUTINE = re.compile(r"\b(no-?reply|do-?not-?reply|notifications?@|newsletter|digest|unsubscribe|promotion|"
                     r"meeting records?|recording is ready|notes from|accepted:|declined:|invitation:|updated "
                     r"invitation|has accepted|webinar|sale|attendance|recordings?|recorded|transcripts?|"
                     r"meeting (?:notes|summary|updates?)|notes by gemini|gemini notes|notification:|"
                     r"(?:event|invitation|meeting) (?:updated|cancelled|canceled|rescheduled)|"
                     r"has been (?:updated|cancelled|canceled|rescheduled))(?!\w)", re.I)
ROUTINE_SENDERS = re.compile(r"^(google meet|google calendar|google|linkedin|youtube|medium|quora|naukri|"
                             r"swiggy|zomato|amazon|flipkart)\b", re.I)
# F107: words that put a mail first (a deadline, money, a reply to you)
URGENT = re.compile(r"\b(deadline|due|urgent|asap|today|tomorrow|exam|submit|interview|offer letter|payment|"
                    r"invoice|fee|fees|refund|salary|re:)(?!\w)", re.I)


def mail_rank(row: dict, never: list[str] = (), always: list[str] = ()) -> int:
    """How much a mail matters (F107): 2 = say it first, 1 = say it, 0 = only count it.

    never / always: words the owner gave by voice ("never tell me about Meet records", "always tell me mails from
    Coding Club"); a word list matches when every word is in the sender, subject or preview.
    """
    seen = " ".join(str(row.get(k, "")) for k in ("from", "subject", "snippet")).lower()

    def fits(rule: str) -> bool:
        return all(word in seen for word in re.findall(r"\w+", rule.lower()))
    if any(fits(rule) for rule in always):
        return 2
    if any(fits(rule) for rule in never):
        return 0
    if ROUTINE.search(seen) or ROUTINE_SENDERS.search(str(row.get("from", ""))):
        return 0
    return 2 if row.get("important") or URGENT.search(seen) else 1


def gmail_summary(rows: list[dict], limit: int = 8, never: list[str] = (), always: list[str] = ()) -> str:
    """'2 unread of the 6 shown. From Rekha: Lab report due (2:15 pm) … Plus 4 routine mails.' for Claude.

    F107: the mails that matter come first (always-words, Gmail's important mark, deadline and money words, then
    people); routine mail (meeting records, newsletters, no-reply senders, never-words) is only counted.
    """
    if not rows:
        return "No mail in that list (or Gmail hasn't drawn it yet)."
    unread = sum(1 for r in rows if r.get("unread"))
    ranked = [(mail_rank(r, never, always), n, r) for n, r in enumerate(rows)]
    told = sorted((x for x in ranked if x[0] > 0), key=lambda x: (-x[0], x[1]))  # most important, then newest
    lines = [f"{'• ' if r.get('unread') else ''}{r.get('from', '')}: {r.get('subject', '')} ({r.get('when', '')})"
             f" — {r.get('snippet', '')[:80]}" for _rank, _n, r in told[:limit]]
    routine = len(ranked) - len(told)
    tail = f"\nPlus {routine} routine mail(s) (meeting records, newsletters, notifications): not worth reading out." \
        if routine else ""
    if not told:
        return f"{unread} unread of the {len(rows)} shown, all routine (meeting records, newsletters, notifications)."
    return f"{unread} unread of the {len(rows)} shown. The ones that matter, most important first:\n" + \
        "\n".join(lines) + tail


def mail_brief(label: str, rows: list[dict], never: list[str] = (), always: list[str] = (), limit: int = 3) -> str:
    """The briefing's line for one profile's unread mail, important mail only (v1.41, D273):
    'Work: 2 important mails: Rekha Verma about Lab report due; Rahul about Invoice. 4 other mails.'
    Important = your always-words, Gmail's important mark, deadline and money words (mail_rank 2). Mail from people
    is only counted; routine mail (Meet updates, recordings, newsletters, never-words) is not mentioned at all."""
    head = f"{label}: " if label else ""
    ranked = [(mail_rank(r, never, always), r) for r in rows if r.get("unread", True)]
    top = [r for rank, r in ranked if rank == 2]
    others = sum(1 for rank, _r in ranked if rank == 1)
    other_text = f"{others} other mail{'s' if others != 1 else ''}." if others else ""
    if not top:
        return f"{head}no important mail." + (f" {other_text}" if other_text else "")
    named = [f"{r.get('from') or 'someone'} about {str(r.get('subject') or 'no subject')[:60]}" for r in top[:limit]]
    more = f"; and {len(top) - limit} more" if len(top) > limit else ""
    return (f"{head}{len(top)} important mail{'s' if len(top) != 1 else ''}: " + "; ".join(named) + more + "." +
            (f" {other_text}" if other_text else ""))


def gmail_match(rows: list[dict], words: str) -> list[int]:
    """The places (0 = top) of the rows whose sender, subject or preview hold every word ("coding club")."""
    wanted = re.findall(r"\w+", words.lower())
    found = []
    for n, row in enumerate(rows):
        seen = " ".join(str(row.get(k, "")) for k in ("from", "subject", "snippet")).lower()
        if wanted and all(word in seen for word in wanted):
            found.append(n)
    return found


def gmail_row_point(profile: str, tab: int, n: int) -> tuple[float, float]:
    """Scroll the n-th visible row (0 = top) into view and give a point on its subject, for a real click."""
    script = (f"(() => {{ const r = {GMAIL_VISIBLE}[{int(n)}]; if (!r) return null;"
              " r.scrollIntoView({block: 'center'}); const c = (r.querySelector('.xT') || r).getBoundingClientRect();"
              " return [c.left + Math.min(c.width / 2, 200), c.top + c.height / 2]; })()")
    point = obu.evaluate(profile, tab, script)
    if not isinstance(point, list) or len(point) != 2:
        raise LookupError("that mail is no longer in the list")
    return float(point[0]), float(point[1])


# The open conversation: its subject, and the newest message's sender, date and text (Gmail draws every message of a
# thread; the last one shown open is the newest). null while no mail is open.
GMAIL_OPENED = """(() => {
  const h = document.querySelector('h2.hP');
  if (!h || h.offsetParent === null) return null;
  const shown = [...document.querySelectorAll('.adn.ads')].filter(m => m.offsetParent !== null);
  const last = shown[shown.length - 1] || document;
  const who = last.querySelector('.gD'), when = last.querySelector('.g3'), body = last.querySelector('.a3s');
  return {subject: h.innerText, from: who ? (who.getAttribute('name') || who.innerText) : '',
          email: who ? (who.getAttribute('email') || '') : '', when: when ? (when.getAttribute('title') ||
          when.innerText) : '', body: body ? body.innerText : '', messages: shown.length};
})()"""
MAIL_LIMIT = 3000  # characters of a mail's text given to Claude


def gmail_opened(profile: str, tab: int) -> dict | None:
    """The mail open in the tab (subject, from, email, when, body, messages), or None while none is open."""
    found = obu.evaluate(profile, tab, GMAIL_OPENED)
    return found if isinstance(found, dict) and found.get("subject") else None


def mail_text(mail: dict) -> str:
    """The opened mail as text for Claude, secrets removed and the body cut to MAIL_LIMIT."""
    clean = {k: page.clean_text(str(v)).strip() for k, v in mail.items() if k != "messages"}
    body = re.sub(r"\n{3,}", "\n\n", clean.get("body", ""))
    more = f" ({mail['messages']} messages in this conversation; the newest is shown)" if mail.get("messages", 1) > 1 \
        else ""
    cut = " […]" if len(body) > MAIL_LIMIT else ""
    return (f"From: {clean.get('from', '')} <{clean.get('email', '')}>\nDate: {clean.get('when', '')}\n"
            f"Subject: {clean.get('subject', '')}{more}\n\n{body[:MAIL_LIMIT]}{cut}")


# ---------- the briefing's calendar line (F437) ----------

# Each event on Calendar's day page once (an all-day event is drawn in two places), by its screen-reader label:
# "All day, Reading hour, Rahul, Accepted, No location, December 14, 2026" or "10am to 11am, Lab, …".
CALENDAR_EVENTS = """(() => {
  const seen = new Set(), found = [];
  for (const chip of document.querySelectorAll('[data-eventid]')) {
    const id = chip.getAttribute('data-eventid');
    const hidden = chip.querySelector('.XuJrye');
    const label = (chip.getAttribute('aria-label') || (hidden && hidden.textContent) || chip.innerText || '').trim();
    if (!label || seen.has(id)) continue;
    seen.add(id);
    found.push(label.replace(/\\s+/g, ' '));
  }
  return found;
})()"""
# two hour labels in a row ("1 AM 2 AM", "13:00 14:00"): the grid down the side of the day page, never an event
_HOUR_GRID = re.compile(r"\b\d{1,2}(?: ?[AP]M|:00)\s+\d{1,2}(?: ?[AP]M|:00)\b", re.I)


def calendar_event(label: str) -> str:
    """An event's label as said in the briefing: its time and its title ("all day: Reading hour"); the rest of the
    label (who made it, the answer, the place, the date) is left out."""
    parts = [part.strip() for part in label.split(", ") if part.strip()]
    if len(parts) >= 2 and (parts[0].lower() == "all day" or re.search(r"\d", parts[0])):
        return f"{parts[0][:1].lower() + parts[0][1:]}: {parts[1]}"
    return parts[0] if parts else ""


def calendar_line(head: str, labels: list[str], text: str, limit: int = 5) -> str:
    """'Your Work calendar: all day: Reading hour; 10am to 11am: Lab.' from the day page's events. Without any
    (Calendar changed its page), its text with the hour grid left out, cut at a word, never mid-word."""
    said = [event for label in labels if (event := calendar_event(label))]
    if said:
        more = f"; and {len(said) - limit} more" if len(said) > limit else ""
        return f"{head}: " + "; ".join(said[:limit]) + more + "."
    if re.search(r"\bno events\b", text, re.I):
        return f"{head}: nothing on it today."
    words = " ".join(text.split())
    if grid := _HOUR_GRID.search(words):
        words = words[:grid.start()].rstrip()
    if len(words) > 200:
        words = words[:200].rsplit(" ", 1)[0] + " …"
    return f"{head}: {words}" if words else f"{head}: nothing on it today."


# ---------- Gmail compose (F106) ----------

def compose_url(to: str = "", subject: str = "", body: str = "") -> str:
    """Gmail's own compose window, already filled in (Gmail saves it as a draft by itself; nothing is sent)."""
    fields = {"to": to, "su": subject, "body": body}
    return GMAIL + "?view=cm&fs=1&tf=1" + "".join(f"&{k}={quote(v, safe='')}" for k, v in fields.items() if v)


# The compose window as Gmail shows it: the recipients (chips carry the address), the subject and the body text.
# null while no compose window is drawn.
GMAIL_DRAFT = """(() => {
  const subject = [...document.querySelectorAll('input[name=subjectbox]')].find(e => e.offsetParent !== null);
  if (!subject) return null;
  const form = subject.closest('form') || document;
  const chips = [...form.querySelectorAll('[data-hovercard-id]')].map(c => c.getAttribute('data-hovercard-id'));
  const typed = [...form.querySelectorAll('input[name=to], input[aria-label*="ecipient"]')].map(i => i.value);
  const body = document.querySelector('div[aria-label="Message Body"], div[role=textbox][g_editable]');
  return {to: [...chips, ...typed].filter(Boolean).join(', '), subject: subject.value,
          body: body ? body.innerText : ''};
})()"""
# A point on the Send button of the open compose window, for a real click (Gmail ignores a click from a script)
GMAIL_SEND_POINT = """(() => {
  const b = [...document.querySelectorAll('div[role=button][data-tooltip^="Send"], '
    + 'div[role=button][aria-label^="Send"]')].find(e => e.offsetParent !== null);
  if (!b) return null;
  const c = b.getBoundingClientRect();
  return [c.left + c.width / 2, c.top + c.height / 2];
})()"""


# A point on the "Discard draft" (bin) button of the open compose window: a changed draft replaces Jarvis's own older
# one instead of leaving it in Drafts (v1.26 known issue)
GMAIL_DISCARD_POINT = GMAIL_SEND_POINT.replace('data-tooltip^="Send"', 'data-tooltip^="Discard draft"').replace(
    'aria-label^="Send"', 'aria-label^="Discard draft"')


def gmail_draft(profile: str, tab: int) -> dict | None:
    """The open compose window's to, subject and body (secrets stripped), or None while there is none."""
    found = obu.evaluate(profile, tab, GMAIL_DRAFT)
    if not isinstance(found, dict):
        return None
    return {k: page.clean_text(str(v)).strip() for k, v in found.items()}


def gmail_send_point(profile: str, tab: int) -> tuple[float, float] | None:
    """Where to click Send in the open compose window, or None when there is no Send button."""
    return _point(obu.evaluate(profile, tab, GMAIL_SEND_POINT))


def gmail_discard_point(profile: str, tab: int) -> tuple[float, float] | None:
    """Where to click "Discard draft" in the open compose window, or None when there is no such button."""
    return _point(obu.evaluate(profile, tab, GMAIL_DISCARD_POINT))


def _point(found) -> tuple[float, float] | None:
    """An [x, y] answer from the page as a point, or None for anything else."""
    return (float(found[0]), float(found[1])) if isinstance(found, list) and len(found) == 2 else None


# ---------- YouTube ----------

VIDEO = "(() => {{ const v = document.querySelector('video'); if (!v) return null; {body} }})()"
AT = "return 'Now at ' + Math.round(v.currentTime) + ' s.';"


def youtube(profile: str, tab: int, op: str, value: float | None = None) -> str:
    """One YouTube player step: speed (0.25-2), seek (+/- seconds), at (seconds), pause, play, skip_ad, captions."""
    scripts = {
        "speed": VIDEO.format(body=f"v.playbackRate = {max(0.25, min(2.0, float(value or 1)))};"
                                   " return 'Playing at ' + v.playbackRate + 'x.';"),
        "seek": VIDEO.format(body=f"v.currentTime = Math.max(0, v.currentTime + {float(value or 10)}); {AT}"),
        "at": VIDEO.format(body=f"v.currentTime = {max(0.0, float(value or 0))}; {AT}"),
        "pause": VIDEO.format(body="v.pause(); return 'Paused.';"),
        "play": VIDEO.format(body="v.play(); return 'Playing.';"),  # with a click's permission (F334)
        "skip_ad": "(() => { const b = document.querySelector('.ytp-skip-ad-button, .ytp-ad-skip-button, "
                   ".ytp-ad-skip-button-modern'); if (!b) return 'There is no ad to skip.'; b.click();"
                   " return 'Skipped the ad.'; })()",
        "captions": "(() => { const b = document.querySelector('.ytp-subtitles-button'); if (!b) return null;"
                    " b.click(); return b.getAttribute('aria-pressed') === 'true' ? 'Captions on.' : 'Captions off.';"
                    " })()",
    }
    if op not in scripts:
        raise ValueError(f"YouTube can't {op!r} (it can {', '.join(scripts)})")
    said = obu.evaluate(profile, tab, scripts[op], gesture=op == "play")
    if said is None:
        raise LookupError("there is no video playing in that tab")
    return str(said)


# F334: YouTube Music's player is a YouTube watch page too (music.youtube.com/watch?v=…); it wasn't counted, so
# "play the music" on a YouTube Music tab failed with "no YouTube video is open in Chrome"
WATCH = re.compile(r"https://(www\.|m\.|music\.)?youtube\.com/(watch|shorts)")


def youtube_tab() -> tuple[str, int]:
    """The YouTube or YouTube Music watch tab (yours or Jarvis's) in the connected profiles, the most recently used;
    LookupError if there is none."""
    found = [(row["directory"], int(t["id"])) for row in obu.connected() for t in obu.user_tabs(row["directory"])
             if WATCH.match(str(t.get("url") or ""))]
    if not found:
        raise LookupError("no YouTube video is open in Chrome")
    return found[0]  # most recently used first (getUserTabs order)


# ---------- call controls (Meet, Zoom web, Teams, Discord) ----------

CALL_BUTTONS = {  # op -> the accessible names that do it on any of the four sites
    "mute": r"^(turn off microphone|mute(?! notifications)|mute mic)",
    "unmute": r"^(turn on microphone|unmute)",
    "camera_off": r"^(turn off camera|stop video|turn camera off)",
    "camera_on": r"^(turn on camera|start video|turn camera on)",
    "leave": r"^(leave call|leave|end call|disconnect|hang up)",
    "admit": r"^(admit|admit all|let in)",
    "hand": r"^(raise hand|lower hand)",
    "join": r"^(join now|ask to join|join|switch here)$",  # F39: Meet's green button (or "ask to join" when locked)
    "end_all": r"^(end (the )?call for everyone|end meeting for all|end for everyone)",  # F114: the host's choice
    # F168: the host's other choice after Leave ("Just leave the call"), and the signs that the call is left
    "leave_only": r"^(just leave( the call)?|leave (the )?call only|just leave the meeting)",
    "left": r"^(rejoin|return to home screen|join again)",
}


def call_control(snap: page.Snapshot, op: str) -> str | None:
    """The ref of the call page's button for `op` (by its accessible name), or None."""
    pattern = re.compile(CALL_BUTTONS[op], re.I)
    for ref, label in snap.labels.items():
        role, _, name = label.partition(" ")
        if role in ("button", "menuitem", "switch") and pattern.search(name.strip('"')):
            return ref
    return None


# ---------- the call's chat (F122) ----------

# The button that opens the chat panel (Meet: "Chat with everyone"; Zoom/Teams: "Chat"); never "chat" in a longer name
CHAT_BUTTON = r"^(chat with everyone|open chat|show chat|chat|meeting chat)$"
CHAT_CHARS = 6000  # the newest end of a long chat; plenty for "read the chat box"

# Reads the chat panel's text from the page (exact words, no OCR). Meet marks each message with data-message-id:
# the smallest block holding all of them is the chat (sender names and times included). Elsewhere, the element
# labelled as the chat. null when no chat panel is open.
CHAT_SCRIPT = r"""(() => {
  const msgs = [...document.querySelectorAll('[data-message-id]')];
  let box = msgs.length ? msgs[0] : null;
  while (box && msgs.length > 1 && !box.contains(msgs[msgs.length - 1])) box = box.parentElement;
  if (!box) box = [...document.querySelectorAll('[aria-label]')].find(e =>
      /^(in-call messages|chat messages|chat|meeting chat)$/i.test(e.getAttribute('aria-label').trim())
      && e.innerText.trim());
  return box ? box.innerText : null;
})()"""


def chat_text(raw: str | None) -> str:
    """The chat panel's text tidied: blank lines and the panel's own hints dropped, the newest CHAT_CHARS kept."""
    hints = {"send a message", "send message", "continuous chat is off", "pin message"}
    lines = [" ".join(line.split()) for line in str(raw or "").splitlines()]
    text = "\n".join(line for line in lines if line and line.lower() not in hints)
    return text[-CHAT_CHARS:]


def chat_button(snap: page.Snapshot) -> str | None:
    """The ref of the button that opens the call's chat panel, or None."""
    pattern = re.compile(CHAT_BUTTON, re.I)
    for ref, label in snap.labels.items():
        role, _, name = label.partition(" ")
        if role in ("button", "tab", "switch") and pattern.search(name.strip('"')):
            return ref
    return None


# ---------- an element by the words you'd use for it (F39, F41) ----------

# what people call an element that has no such words on it: the search box has no text, the button is an icon
SPOKEN_ROLES = {
    "search bar": ("searchbox", "combobox", "textbox"), "search box": ("searchbox", "combobox", "textbox"),
    "search field": ("searchbox", "combobox", "textbox"),
}
CLICKABLE = {"button", "link", "menuitem", "tab", "checkbox", "switch", "radio", "option", "combobox", "searchbox",
             "textbox", "treeitem"}


def _norm(text: str) -> str:
    """Lowercase words only ("Join now!" -> "join now")."""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


PLACE_WORDS = ("section", "tab", "folder", "option", "menu", "label", "icon", "page")


def named(snap: page.Snapshot, words: str) -> list[str]:
    """The refs of the clickable elements a person would call `words`, best first: an exact name, then a name
    that starts with the words ("join" -> "Join now"), then one holding them as whole words. "search bar / box"
    means the page's search field; "search button" a button named Search. [] when nothing fits."""
    want = _norm(words).removeprefix("the ").removesuffix(" button").removesuffix(" link").strip()
    # F82 (11-21 12:53): "click on the all mail section" found nothing; words naming the KIND of place are not
    # part of its label, so "section", "tab", "folder" … are dropped ("all mail" -> the "All Mail" link)
    for filler in PLACE_WORDS:
        want = want.removesuffix(" " + filler).strip()
    rows = []
    for ref, label in snap.labels.items():
        role, _, name = label.partition(" ")
        rows.append((ref, role, _norm(name.strip('"'))))
    if want in SPOKEN_ROLES:  # the search field: one named "search" first, else any of these roles
        roles = SPOKEN_ROLES[want]
        fields = [ref for ref, role, _ in rows if role in roles]
        return [ref for ref, role, name in rows if role in roles and "search" in name] or fields
    said = _norm(words).split()
    kind = said[-1] if said and said[-1] in ("button", "link") else ""  # "the search button": a button first
    want_words = want.split()
    for test in (lambda name: name == want, lambda name: name.startswith(want + " "),
                 lambda name: f" {want} " in f" {name} ",
                 lambda name: all(w in name.split() for w in want_words)):  # F82: the words in any order
        hits = [(ref, role) for ref, role, name in rows if role in CLICKABLE and want and test(name)]
        if hits:
            return [ref for ref, role in hits if role == kind] or [ref for ref, _ in hits]
    return []
