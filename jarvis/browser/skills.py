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
from urllib.parse import quote_plus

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
PAGES = {  # site -> a page by name (no search words)
    "gmail": {"inbox": GMAIL + "#inbox", "unread": GMAIL + "#search/is%3Aunread"},
    "calendar": {"today": CALENDAR + "day", "week": CALENDAR + "week", "agenda": CALENDAR + "agenda"},
    "drive": {"recent": DRIVE + "recent", "home": DRIVE + "my-drive"},
}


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
    """A named page of a site (gmail inbox, calendar today …). ValueError if unknown."""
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
          unread: r.classList.contains('zE')};
}))()"""


def gmail_rows(profile: str, tab: int) -> list[dict]:
    """The rows of the Gmail list open in the tab (sender, subject, snippet, time, unread), secrets stripped."""
    rows = obu.evaluate(profile, tab, GMAIL_ROWS) or []
    return [{k: page.clean_text(str(v)).strip() if isinstance(v, str) else v for k, v in row.items()} for row in rows]


def gmail_summary(rows: list[dict], limit: int = 8) -> str:
    """'3 unread. From Rekha: Lab report due (2:15 pm) …' for speaking or for Claude."""
    if not rows:
        return "No mail in that list (or Gmail hasn't drawn it yet)."
    unread = sum(1 for r in rows if r.get("unread"))
    lines = [f"{'• ' if r.get('unread') else ''}{r.get('from', '')}: {r.get('subject', '')} ({r.get('when', '')})"
             f" — {r.get('snippet', '')[:80]}" for r in rows[:limit]]
    return f"{unread} unread of the {len(rows)} shown.\n" + "\n".join(lines)


def gmail_match(rows: list[dict], words: str) -> list[int]:
    """The places (0 = top) of the rows whose sender, subject or preview hold every word ("jarvis society")."""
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
        "play": VIDEO.format(body="v.play(); return 'Playing.';"),
        "skip_ad": "(() => { const b = document.querySelector('.ytp-skip-ad-button, .ytp-ad-skip-button, "
                   ".ytp-ad-skip-button-modern'); if (!b) return 'There is no ad to skip.'; b.click();"
                   " return 'Skipped the ad.'; })()",
        "captions": "(() => { const b = document.querySelector('.ytp-subtitles-button'); if (!b) return null;"
                    " b.click(); return b.getAttribute('aria-pressed') === 'true' ? 'Captions on.' : 'Captions off.';"
                    " })()",
    }
    if op not in scripts:
        raise ValueError(f"YouTube can't {op!r} (it can {', '.join(scripts)})")
    said = obu.evaluate(profile, tab, scripts[op])
    if said is None:
        raise LookupError("there is no video playing in that tab")
    return str(said)


def youtube_tab() -> tuple[str, int]:
    """The YouTube watch tab (yours or Jarvis's) in the connected profiles; LookupError if none or several."""
    found = [(row["directory"], int(t["id"])) for row in obu.connected() for t in obu.user_tabs(row["directory"])
             if re.match(r"https://(www\.|m\.)?youtube\.com/(watch|shorts)", str(t.get("url") or ""))]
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
}


def call_control(snap: page.Snapshot, op: str) -> str | None:
    """The ref of the call page's button for `op` (by its accessible name), or None."""
    pattern = re.compile(CALL_BUTTONS[op], re.I)
    for ref, label in snap.labels.items():
        role, _, name = label.partition(" ")
        if role in ("button", "menuitem", "switch") and pattern.search(name.strip('"')):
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
