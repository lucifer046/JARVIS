"""Site skill actions (v1.23, browser.md §5): the fast lane for your usual sites. Importing registers them.

    web.search   {site, query, sort?, profile?}   YouTube, Amazon, Flipkart, Wikipedia, GitHub, Maps, Gmail, Drive …
    web.page     {site, name, profile?}           Gmail inbox / unread (read back), Calendar today / week / agenda
                                                  (read back), Drive recent
    web.mail     {query | n, profile?}            open one Gmail mail (by sender / subject words or its number,
                                                  searched in the same tab if needed) and give it to the brain (F105)
    web.youtube  {op, value?}                     speed, seek, at, pause, play, skip_ad, captions on the open video
    web.call     {op}                             mute, unmute, camera_off, camera_on, leave, admit, hand, join
    web.click    {name, ordinal?}                 click an element by its name on the tab in front, yours too (F39)
web.search with here=true (or a site that is already in front) searches in the tab in front instead of a new tab
(F42: "in YouTube search X" on the YouTube tab you opened).
Each checks its result (the page loaded, the video answered, the call's button changed). A failure says why and
the brain can still do the same thing step by step (L2/L3).
"""

import re
import time

from jarvis.actions import browser
from jarvis.actions.registry import Spec, register
from jarvis.browser import act, look, obu, page, skills
from jarvis.browser import share as call_site

READ_LIMIT = 1500  # characters of calendar text returned


SITE_NAMES = {"youtube": "YouTube", "github": "GitHub", "gmail": "Gmail", "drive": "Google Drive"}  # spoken names
HOSTS = {"youtube.": "youtube", "amazon.": "amazon", "flipkart.": "flipkart", "en.wikipedia.": "wikipedia",
         "github.": "github", "mail.google.": "gmail", "drive.google.": "drive", "google.": "google"}


def _site_of(url: str) -> str:
    """The search skill's site name for a page address ("https://www.youtube.com/watch…" -> "youtube"), or ''."""
    host = re.sub(r"^https?://(www\.|m\.)?", "", url.lower()).split("/")[0]
    return next((site for prefix, site in HOSTS.items() if host.startswith(prefix)), "")


def _front_or_none() -> tuple[str, int, str] | None:
    """The tab in front of the focused Chrome window, or None when there is none to use."""
    try:
        return browser.front_tab()
    except LookupError:
        return None


def _search(args: dict) -> str:
    """Search a site. F42: in the tab in front when it is that site (or here=true), else a new Jarvis tab; the
    result says which tab was used."""
    query, site = str(args.get("query") or "").strip(), str(args.get("site") or "").lower().replace("google ", "")
    sort = str(args.get("sort") or "")
    if not query:
        raise ValueError("what should I search for?")
    front = _front_or_none() if args.get("here") or site else None
    front_site = _site_of(front[2]) if front else ""
    if front and (args.get("here") or front_site == site):
        profile, tab, _url = front
        with _OnTab(profile, tab):
            if front_site:  # 1. a site Jarvis knows: its own search page, in your tab
                obu.navigate(profile, tab, skills.search_url(front_site, query, sort))
                obu.wait_ready(profile, tab)
            else:  # 2. any other site: type into its search field and press Enter
                nodes = obu.cdp(profile, tab, "Accessibility.getFullAXTree").get("nodes", [])
                snap = page.snapshot(nodes, profile, tab)
                fields = skills.named(snap, "search box")
                if not fields:
                    raise LookupError("I can't find a search box on this page")
                act.type_into(*page.resolve(fields[0]), query)
                act.press(profile, tab, "Enter")
        name = SITE_NAMES.get(front_site, front_site.capitalize()) or "this page"
        return f"Searched {name} for {query} in the tab in front."
    if not site:
        raise LookupError("which site should I search? (no searchable tab is in front)")
    url = skills.search_url(site, query, sort)
    opened = browser._open({"url": url, **({"profile": args["profile"]} if args.get("profile") else {})})
    # live 11-21: "Opened https://www.youtube.com/results?…" was read out (the title wasn't drawn yet): not said now
    where = "in the same tab" if opened.endswith("in the same tab.") else "in a new tab"  # F104
    return f"Searched {SITE_NAMES.get(site, site.capitalize())} for {query} {where}."


def _page(args: dict) -> str:
    """Open a named page (in the Jarvis tab already on that site, F104); Gmail lists and Calendar views are read
    back too."""
    site, name = str(args.get("site") or "").lower(), str(args.get("name") or "").lower()
    url = skills.page_url(site, name)
    before = []
    if site == "gmail":  # F104: in a re-used Gmail tab the old list stays drawn for a moment after the switch
        directory = browser.profile_for(args.get("profile")).directory
        if (old := browser.same_site_tab(directory, url)) is not None:
            before = skills.gmail_rows(directory, old)
    opened = browser._open({"url": url, **({"profile": args["profile"]} if args.get("profile") else {})})
    profile, tab = browser.CURRENT["profile"], browser.CURRENT["tab"]
    if site == "gmail":
        rows = []
        for attempt in range(10):  # Gmail draws its list a moment after the page loads
            rows = skills.gmail_rows(profile, tab)
            # a list equal to the old one is taken only after 2 s (the same view asked again looks the same)
            if rows and (rows != before or attempt >= 4):
                break
            time.sleep(0.5)
        return skills.gmail_summary(rows)
    if site == "calendar":
        time.sleep(1.0)  # Calendar draws its events after the load event too
        text = obu.evaluate(profile, tab, "(document.querySelector('[role=main]') || document.body).innerText") or ""
        return page.clean_text(str(text))[:READ_LIMIT] or "The calendar page is empty."
    return opened


# ---------- web.mail: open one mail and read it (F105) ----------

MAIL_OPEN_S = 6.0  # how long a clicked mail may take to show


def _gmail_tab(profile_words: str | None) -> tuple[str, int]:
    """The Jarvis Gmail tab of the profile (the current one first), opening the inbox when there is none."""
    directory = browser.profile_for(profile_words).directory
    tab = browser.same_site_tab(directory, skills.GMAIL)
    if tab is None:
        where = {"profile": profile_words} if profile_words else {}
        browser._open({"url": skills.page_url("gmail", "inbox"), **where})
        return browser.CURRENT["profile"], browser.CURRENT["tab"]
    obu.front(directory, tab)  # Chrome doesn't lay out a background tab: its rows would read as empty
    browser.CURRENT.update(profile=directory, tab=tab)
    return directory, tab


def _rows(profile: str, tab: int, old: list | None = None) -> list[dict]:
    """The visible Gmail rows, waiting up to 5 s for them (and for a list other than `old` after a switch)."""
    rows: list[dict] = []
    for attempt in range(10):
        rows = skills.gmail_rows(profile, tab)
        if rows and (old is None or rows != old or attempt >= 4):
            break
        time.sleep(0.5)
    return rows


def _mail(args: dict) -> str:
    """Open the mail the user means and return it as text: by words of its sender or subject (the newest that fits;
    searched in Gmail, in the same tab, when it isn't in the list shown) or by its number in the list."""
    words, n = str(args.get("query") or "").strip(), int(args.get("n") or 0)
    if not words and not n:
        raise ValueError("which mail? say words of its sender or subject, or its number in the list")
    profile, tab = _gmail_tab(args.get("profile"))
    rows = _rows(profile, tab)
    if words:
        hits = skills.gmail_match(rows, words)
        if not hits:  # not in the list on screen: Gmail's own search, in the same tab (F104)
            browser._open({"url": skills.search_url("gmail", words), **({"profile": args["profile"]}
                                                                         if args.get("profile") else {})})
            rows = _rows(profile, tab, old=rows)
            hits = skills.gmail_match(rows, words) or list(range(len(rows)))  # Gmail's search found these
        if not hits:
            raise LookupError(f"I found no mail about {words!r}")
        place = hits[0]  # the list is newest first: the newest mail that fits
    else:
        if not 1 <= n <= len(rows):
            raise LookupError(f"there are only {len(rows)} mails in the list")
        place, hits = n - 1, [n - 1]
    look.click_point(profile, tab, *skills.gmail_row_point(profile, tab, place))  # a real click: Gmail ignores JS
    mail = None
    end = time.monotonic() + MAIL_OPEN_S
    while mail is None and time.monotonic() < end:
        time.sleep(0.4)
        mail = skills.gmail_opened(profile, tab)
    if mail is None:
        raise LookupError("I clicked the mail but it didn't open")
    browser.note_page(profile, tab)  # F83: "it" is this mail now
    others = f"{len(hits) - 1} other mail(s) also fit; this is the newest.\n" if len(hits) > 1 else ""
    return others + skills.mail_text(mail)


class _OnTab:
    """`with _OnTab(profile, tab):` lets Jarvis act on a tab: your tab is claimed and given back afterwards (its
    debugger detached); a tab Jarvis opened itself is used as it is (giving it back would close it)."""

    def __init__(self, profile: str, tab: int):
        self.profile, self.tab = profile, tab
        self.claimed = tab not in {t.get("id") for t in obu.session_tabs(profile)}

    def __enter__(self):
        if self.claimed:
            call_site.claim(self.profile, self.tab)
        return self

    def __exit__(self, *_):
        if self.claimed:
            call_site.release(self.profile, self.tab)
        return False


def _youtube(args: dict) -> str:
    """One step on the YouTube video that is open (yours or Jarvis's)."""
    profile, tab = skills.youtube_tab()
    with _OnTab(profile, tab):
        return skills.youtube(profile, tab, str(args.get("op") or ""), args.get("value"))


DONE_SIGN = {"mute": "unmute", "unmute": "mute", "camera_off": "camera_on", "camera_on": "camera_off"}
SAID = {"mute": "Muted.", "unmute": "Unmuted.", "camera_off": "Camera off.", "camera_on": "Camera on.",
        "leave": "Left the call.", "admit": "Let them in.", "hand": "Done.", "join": "Joining the call."}


def _call(args: dict) -> str:
    """Press a call control by its accessible name, then check the call's button changed (the postcondition)."""
    op = str(args.get("op") or "")
    if op not in skills.CALL_BUTTONS:
        raise ValueError(f"the call can't {op!r} (it can {', '.join(skills.CALL_BUTTONS)})")
    calls = call_site.call_tabs()
    if not calls:
        raise LookupError("I don't see a call open in Chrome")
    profile, tab = calls[0][0], calls[0][1]
    with _OnTab(profile, tab):
        snap = page.snapshot(obu.cdp(profile, tab, "Accessibility.getFullAXTree").get("nodes", []), profile, tab)
        button = skills.call_control(snap, op)
        if not button:
            if op in DONE_SIGN and skills.call_control(snap, DONE_SIGN[op]):
                return f"Already {SAID[op].lower().rstrip('.')}."
            raise LookupError(f"I can't find the call's button to {op.replace('_', ' ')}")
        act.click(*page.resolve(button))
        time.sleep(0.6)
        if op in DONE_SIGN:  # the button now offers the opposite: that's how we know it worked
            again = page.snapshot(obu.cdp(profile, tab, "Accessibility.getFullAXTree").get("nodes", []), profile, tab)
            if not skills.call_control(again, DONE_SIGN[op]):
                raise RuntimeError("the call didn't change (its button is the same)")
    return SAID[op]


# ---------- web.click: an element by name on the tab in front (F39, F41, F46) ----------

def _click_name(args: dict) -> str:
    """Click the element called `name` on the tab in front (yours is claimed for the moment and given back)."""
    words = str(args.get("name") or "").strip()
    if not words:
        raise ValueError("what should I click?")
    profile, tab, _url = browser.front_tab()
    with _OnTab(profile, tab):
        snap = page.snapshot(obu.cdp(profile, tab, "Accessibility.getFullAXTree").get("nodes", []), profile, tab)
        hits = skills.named(snap, words)
        ordinal = int(args.get("ordinal") or 0)
        if not hits:
            raise LookupError(f"there's nothing called \"{words}\" on the page")
        if len(hits) > 1 and not ordinal:
            raise LookupError(f"I see {len(hits)} things called \"{words}\" on the page. Say the first, second … one")
        if abs(ordinal) > len(hits):
            raise LookupError(f"I only see {len(hits)} of them")
        chosen = hits[ordinal - 1 if ordinal > 0 else (ordinal if ordinal < 0 else 0)]
        act.click(*page.resolve(chosen))
        time.sleep(0.4)  # let the page react before the tab is given back
    return f"Clicked {snap.labels[chosen].partition(' ')[2] or words}."


def _click_name_risk(args: dict) -> str:
    """'deny' for buying on a shopping site, 'always' for a risky word (Send, Pay, Delete, Share …), else 'change'."""
    from jarvis.actions.screen import click_risk  # the one risky-word list (actions/screen.py)

    words = str(args.get("name") or "")
    front = _front_or_none()
    if front and skills.shopping_stop(front[2], words):
        return "deny"
    return click_risk({"text": words})


register(Spec(kind="web.click", title="Click something on the web page in front, by its name", risk="change",
              run=_click_name, risk_of=_click_name_risk,
              describe=lambda a: f"click \"{a.get('name', '')}\" on the page",
              args={"name": "its words: join now, search bar, search button, sign up …",
                    "ordinal": "optional: 1, 2 … or -1 for the last"},
              example={"name": "Jarvis usertest button that does not exist"}))
register(Spec(kind="web.search", title="Search a website", risk="change", run=_search,
              describe=lambda a: f"search {a.get('site', '')} for \"{a.get('query', '')}\"",
              args={"site": "youtube, amazon, flipkart, wikipedia, github, maps, gmail, drive, images, news, google",
                    "query": "the words", "sort": "optional: price, price high, rating, newest, views",
                    "profile": "optional: Chrome profile", "here": "optional: true = in the tab in front"},
              example={"site": "wikipedia", "query": "Hyprland"}))
register(Spec(kind="web.page", title="Open Gmail, Calendar or Drive", risk="read", run=_page,
              describe=lambda a: f"open {a.get('site', '')} {a.get('name', '')}",
              args={"site": "gmail, calendar or drive", "name": "gmail: inbox, unread; calendar: today, week, agenda; "
                    "drive: recent, home", "profile": "optional: Chrome profile"},
              example={"site": "calendar", "name": "today"}))
register(Spec(kind="web.mail", title="Open a Gmail mail and read it", risk="read", run=_mail,
              describe=lambda a: f"open the mail {a.get('query') or 'number ' + str(a.get('n', ''))}",
              args={"query": "optional: words of the sender or subject (Jarvis Society)",
                    "n": "optional: instead, its number in the list (one of the two is needed)",
                    "profile": "optional: Chrome profile"}, example={}))
register(Spec(kind="web.youtube", title="Control the YouTube video", risk="view", run=_youtube,
              describe=lambda a: f"YouTube: {a.get('op', '')} {a.get('value', '') or ''}".strip(),
              args={"op": "speed, seek, at, pause, play, skip_ad, captions",
                    "value": "optional: speed 0.25-2, seek +/- seconds, at seconds"},
              example={"op": "pause"}))
register(Spec(kind="web.call", title="Control the call (mute, camera, leave, admit)", risk="change", run=_call,
              describe=lambda a: f"{str(a.get('op', '')).replace('_', ' ')} in the call",
              risk_of=lambda a: "loss" if a.get("op") == "leave" else "change",
              args={"op": "mute, unmute, camera_off, camera_on, leave, admit, hand, join"}, example={"op": "mute"}))
