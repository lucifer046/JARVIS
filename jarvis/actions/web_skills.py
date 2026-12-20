"""Site skill actions (v1.23, browser.md §5): the fast lane for your usual sites. Importing registers them.

    web.search   {site, query, url?, profile?}    any website, by its address (D331): a learned search address,
                                                  else the site's own search box (learned for next time)
    web.page     {site, name, profile?}           Gmail inbox / unread (read back), Calendar today / week / agenda
                                                  (read back), Drive recent
    web.mail     {query | n, profile?}            open one Gmail mail (by sender / subject words or its number,
                                                  searched in the same tab if needed) and give it to the brain (F105)
    web.mail_compose {to?, subject?, body?}       Gmail's compose window, filled in and read back; sends nothing (F106)
    web.mail_send    {to?, subject?}              press Send on that draft: asks at every safety level (F106)
    web.mail_rule    {mode, words}                "never" / "always" tell me about these mails, or "forget" (F107)
    web.youtube  {op, value?}                     speed, seek, at, pause, play, skip_ad, captions on the open video
    web.click    {name, ordinal?}                 click an element by its name on the tab in front, yours too (F39)
web.search with here=true (or a site that is already in front) searches in the tab in front instead of a new tab
(F42: "in YouTube search X" on the YouTube tab you opened).
Each checks its result (the page loaded, the video answered, the call's button changed). A failure says why and
the brain can still do the same thing step by step (L2/L3). The call controls (web.call, web.call_chat) are in
calls.py, imported here so they are registered wherever these are.
"""

import json
import time
from urllib.parse import quote_plus

from jarvis.actions import browser, calls  # noqa: F401  (calls: registers web.call)
from jarvis.actions.registry import Spec, register
from jarvis.browser import act, look, obu, page, sites, skills
from jarvis.core import log, paths
from jarvis.stt.whisper import roman

logger = log.get("web")
READ_LIMIT = 1500  # characters of calendar text returned


SEARCH_SETTLE_S = 5.0  # after Enter, how long the site may take to show its results address (a page or an app)


def _front_or_none() -> tuple[str, int, str] | None:
    """The tab in front of the focused Chrome window, or None when there is none to use."""
    try:
        return browser.front_tab()
    except LookupError:
        return None


def _search(args: dict) -> str:
    """Search any website (D331, F498). Nothing here decides which sites can be searched: the brain names the site
    (its address, e.g. x.com) and may give the search address it knows (url, with {q} for the words).
    1. the tab in front is that site (or here=true): searched there;
    2. a search address learned before (or just given by the brain): opened in one step;
    3. else the site itself is opened and searched through its own search box; the address it shows afterwards is
       learned for next time (browser/sites.py);
    4. a site with no search box Jarvis can use: Google, limited to that site, and the result says so.
    F498 (12-21 00:43): "search Claude on Twitter" became a Google search of the sentence, because site search knew
    eleven sites written into the code and X wasn't one of them."""
    query = roman(str(args.get("query") or "").strip())  # F127: a Hindi song is searched in English letters
    if not query:
        raise ValueError("what should I search for?")
    named, template = str(args.get("site") or "").strip(), str(args.get("url") or "").strip()
    host = sites.host_of(named) or sites.host_of(template)
    if named and not host and not args.get("here"):
        raise LookupError(f"give the site's address for \"{named}\" (e.g. x.com), not only its name")
    if template:
        sites.remember(host, template)  # refused quietly when it has no {q} or is for another site
    profile_arg = {"profile": args["profile"]} if args.get("profile") else {}
    # 1. the tab in front, when it is that site or you said "here"
    front = _front_or_none() if args.get("here") or host else None
    if front and (args.get("here") or sites.host_of(front[2]) == host):
        profile, tab, url = front
        with act.OnTab(profile, tab):
            note = _search_in_tab(profile, tab, sites.host_of(url), query)
        return f"Searched {sites.host_of(url) or 'this page'} for {query} in the tab in front{note}."
    if not host:
        raise LookupError("which site should I search? (no searchable tab is in front)")
    # 2. one step, from a learned or given address
    if address := sites.search_address(host, query):
        opened = browser._open({"url": address, **profile_arg})
        where = "in the same tab" if opened.endswith("in the same tab.") else "in a new tab"  # F104
        return f"Searched {host} for {query} {where}."
    # 3. the site's own search box (4. Google on that site when it has none)
    browser._open({"url": f"https://{host}", **profile_arg})
    profile, tab = browser._current()
    with act.OnTab(profile, tab):
        note = _search_in_tab(profile, tab, host, query)
    return f"Searched {host} for {query}{note}."


def _search_in_tab(profile: str, tab: int, host: str, query: str) -> str:
    """Search the page in this tab: its learned address, else its search box (and learn the address it shows), else
    Google on that site. Returns a note for the result ('' when the site's own search was used)."""
    if address := sites.search_address(host, query):
        obu.navigate(profile, tab, address)
        obu.wait_ready(profile, tab)
        return ""
    nodes = obu.cdp(profile, tab, "Accessibility.getFullAXTree").get("nodes", [])
    fields = skills.named(page.snapshot(nodes, profile, tab), "search box")
    if not fields:
        if not host:
            raise LookupError("I can't find a search box on this page")
        obu.navigate(profile, tab, "https://www.google.com/search?q=" + quote_plus(f"site:{host} {query}"))
        obu.wait_ready(profile, tab)
        return f" (it has no search box I could use, so I searched Google for it on {host})"
    before = str(obu.evaluate(profile, tab, "location.href") or "")
    where = page.resolve(fields[0])
    act.type_into(*where, query)
    after = _submit_search(profile, tab, where[2], before)
    if after == before and host:  # checked, not assumed: the box took the words but nothing searched
        obu.navigate(profile, tab, "https://www.google.com/search?q=" + quote_plus(f"site:{host} {query}"))
        obu.wait_ready(profile, tab)
        return f" (its search box didn't respond, so I searched Google for it on {host})"
    if after == before:
        raise RuntimeError("I typed it into the search box, but the page didn't search")
    if host and sites.learn(host, after, query):
        logger.info("learned the search address of %s", host)
    return ""


def _address_after(profile: str, tab: int, before: str, seconds: float) -> str:
    """The tab's address once it differs from `before`, or `before` after `seconds` (a page load or an app that only
    rewrites its address both count)."""
    deadline, after = time.monotonic() + seconds, before
    while time.monotonic() < deadline and after == before:
        time.sleep(0.25)
        try:
            after = str(obu.evaluate(profile, tab, "location.href") or before)
        except obu.Unavailable:  # the page is between two documents: look again
            continue
    return after


def _submit_search(profile: str, tab: int, backend: int, before: str) -> str:
    """Make the search box search; the address afterwards (`before` when nothing searched). Live 12-21 (Wikipedia):
    a box that suggests as you type ignored an Enter sent before its suggestions caught up (about a second, longer on
    a slow line), so: Enter, then Enter once more, then the box's own form submitted, each checked by the address."""
    for _try in range(2):
        act.press(profile, tab, "Enter")
        after = _address_after(profile, tab, before, SEARCH_SETTLE_S / 2)
        if after != before:
            return after
    try:  # the box's own form, as its search button would send it
        node = obu.cdp(profile, tab, "DOM.resolveNode", {"backendNodeId": backend}).get("object") or {}
        obu.cdp(profile, tab, "Runtime.callFunctionOn", {
            "objectId": node.get("objectId"), "returnByValue": True,
            "functionDeclaration": "function () { const f = this.form; if (!f) return false; "
                                   "f.requestSubmit ? f.requestSubmit() : f.submit(); return true; }"})
    except obu.Unavailable:
        return before
    return _address_after(profile, tab, before, SEARCH_SETTLE_S)


def _page(args: dict) -> str:
    """Open a named page (in the Jarvis tab already on that site, F104); Gmail lists and Calendar views are read
    back too."""
    site, name = str(args.get("site") or "").lower(), str(args.get("name") or "").lower()
    url = skills.page_url(site, name)
    if site == "gmail":
        rows = gmail_list(url, args.get("profile"))
        rules = mail_rules()  # F107: routine mail is counted, not read; your never / always words apply
        return skills.gmail_summary(rows, never=rules["never"], always=rules["always"])
    opened = browser._open({"url": url, **({"profile": args["profile"]} if args.get("profile") else {})})
    profile, tab = browser.CURRENT["profile"], browser.CURRENT["tab"]
    if site == "calendar":
        time.sleep(1.0)  # Calendar draws its events after the load event too
        text = obu.evaluate(profile, tab, "(document.querySelector('[role=main]') || document.body).innerText") or ""
        return page.clean_text(str(text))[:READ_LIMIT] or "The calendar page is empty."
    return opened


def calendar_day(profile: str | None = None) -> tuple[list[str], str]:
    """F437, for the briefing: (each event's label on Calendar's day page, the page's text), opened in `profile`.
    The text is only the fallback for when Calendar no longer marks its events the way CALENDAR_EVENTS reads them."""
    browser._open({"url": skills.page_url("calendar", "today"), **({"profile": profile} if profile else {})})
    profile_id, tab = browser.CURRENT["profile"], browser.CURRENT["tab"]
    time.sleep(1.0)  # Calendar draws its events after the load event too
    labels = obu.evaluate(profile_id, tab, skills.CALENDAR_EVENTS)
    text = obu.evaluate(profile_id, tab, "(document.querySelector('[role=main]') || document.body).innerText") or ""
    found = [page.clean_text(str(label)) for label in labels if str(label).strip()] if isinstance(labels, list) else []
    return found, page.clean_text(str(text))


def gmail_list(url: str, profile_words: str | None = None) -> list[dict]:
    """Open a Gmail list (inbox, unread …) in a profile and read its rows once Gmail has drawn them. Used by web.page
    and by the briefing's mail (v1.41: one call per profile)."""
    before = []
    directory = browser.profile_for(profile_words).directory
    if (old := browser.same_site_tab(directory, url)) is not None:  # F104: the old list stays drawn a moment
        before = skills.gmail_rows(directory, old)
    browser._open({"url": url, **({"profile": profile_words} if profile_words else {})})
    profile, tab = browser.CURRENT["profile"], browser.CURRENT["tab"]
    rows = []
    for attempt in range(10):  # Gmail draws its list a moment after the page loads
        rows = skills.gmail_rows(profile, tab)
        # a list equal to the old one is taken only after 2 s (the same view asked again looks the same)
        if rows and (rows != before or attempt >= 4):
            break
        time.sleep(0.5)
    return rows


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
            browser._open({"url": skills.GMAIL + "#search/" + quote_plus(words), **({"profile": args["profile"]}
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


# ---------- web.mail_compose / web.mail_send: write a mail, send only after a yes (F106) ----------

def _draft_wait(profile: str, tab: int, gone: bool = False) -> dict | None:
    """The compose window's fields once Gmail has drawn them (or None once it has closed, when gone=True)."""
    end = time.monotonic() + MAIL_OPEN_S
    draft = skills.gmail_draft(profile, tab)
    while (draft is None) != gone and time.monotonic() < end:
        time.sleep(0.4)
        draft = skills.gmail_draft(profile, tab)
    return draft


def _draft_text(draft: dict) -> str:
    """The draft as Claude reads it back to the user."""
    return (f"To: {draft.get('to') or '(nobody yet)'}\nSubject: {draft.get('subject') or '(none)'}\n\n"
            f"{draft.get('body', '')[:skills.MAIL_LIMIT]}")


_LAST_DRAFT: dict = {}  # the draft Jarvis composed last: {profile, tab, draft}; only that one may be discarded


def _discard_own_draft() -> bool:
    """Throw away Jarvis's own previous draft before a changed one is composed, so Drafts doesn't fill up with
    old versions. Only when the open compose window is still exactly what Jarvis wrote: a draft you typed in,
    or any other compose window, is never touched. True when the old draft was discarded."""
    last = dict(_LAST_DRAFT)
    _LAST_DRAFT.clear()
    if not last:
        return False
    profile, tab = last["profile"], last["tab"]
    if skills.gmail_draft(profile, tab) != last["draft"]:
        return False  # gone already, or changed by you: leave it alone
    point = skills.gmail_discard_point(profile, tab)
    if point is None:
        return False
    look.click_point(profile, tab, *point)  # a real click: Gmail ignores a click from a script
    return _draft_wait(profile, tab, gone=True) is None


def _compose(args: dict) -> str:
    """Open Gmail's compose window filled in, in the Jarvis Gmail tab (F104), and read the draft back. A changed
    draft ("change the subject to …") is composed again with every field and replaces Jarvis's own older draft.
    Nothing is ever sent here."""
    to, subject, body = (str(args.get(k) or "").strip() for k in ("to", "subject", "body"))
    if not (to or subject or body):
        raise ValueError("what should the mail say, and to whom?")
    replaced = _discard_own_draft()
    browser._open({"url": skills.compose_url(to, subject, body),
                   **({"profile": args["profile"]} if args.get("profile") else {})})
    profile, tab = browser.CURRENT["profile"], browser.CURRENT["tab"]
    draft = _draft_wait(profile, tab)
    if draft is None:
        raise LookupError("Gmail's compose window didn't open")
    _LAST_DRAFT.update(profile=profile, tab=tab, draft=draft)
    head = "Draft ready (it replaces the earlier draft), NOT sent" if replaced else "Draft ready, NOT sent"
    return head + " (Gmail keeps it in Drafts):\n" + _draft_text(draft)


def _send(args: dict) -> str:
    """Press Send on the open draft. Checked first: the draft is still open and goes to whom the user agreed."""
    directory = browser.profile_for(args.get("profile")).directory
    tab = browser.same_site_tab(directory, skills.GMAIL)
    draft = skills.gmail_draft(directory, tab) if tab is not None else None
    if tab is None or draft is None:
        raise LookupError("no mail is being written: compose it first")
    agreed = str(args.get("to") or "").lower()
    if agreed and not all(a.strip() in draft["to"].lower() for a in agreed.split(",") if a.strip()):
        raise RuntimeError(f"the draft goes to {draft['to'] or 'nobody'}, not {args['to']}: nothing sent")
    obu.front(directory, tab)
    point = skills.gmail_send_point(directory, tab)
    if point is None:
        raise LookupError("I can't find Gmail's Send button")
    look.click_point(directory, tab, *point)  # a real click: Gmail ignores a click from a script
    if _draft_wait(directory, tab, gone=True) is not None:
        raise RuntimeError("I pressed Send but the mail is still open: check Gmail")
    _LAST_DRAFT.clear()  # sent: there is no draft of Jarvis's left to replace
    return f"Sent the mail to {draft['to']}."


# ---------- web.mail_rule: which mails are worth telling (F107) ----------

def _rules_file():
    """~/.jarvis/data/mail_rules.json: {"never": [words …], "always": [words …]}."""
    return paths.folder("data") / "mail_rules.json"


def mail_rules() -> dict:
    """Your never / always words for mail summaries (empty lists when none are saved or the file is damaged)."""
    try:
        saved = json.loads(_rules_file().read_text())
    except (OSError, ValueError):
        saved = {}
    return {key: [str(w) for w in saved.get(key, [])] for key in ("never", "always")}


def _rule(args: dict) -> str:
    """Save "never tell me about Meet records" / "always tell me mails from Coding Club", or forget one."""
    mode, words = str(args.get("mode") or "").lower(), str(args.get("words") or "").strip().lower()
    if mode not in ("never", "always", "forget") or not words:
        raise ValueError("say never, always or forget, and which mails (words of the sender or subject)")
    rules = mail_rules()
    for key in ("never", "always"):  # one word list has one rule: the newest wins
        rules[key] = [w for w in rules[key] if w != words]
    if mode != "forget":
        rules[mode].append(words)
    _rules_file().parent.mkdir(parents=True, exist_ok=True)
    paths.write_text_atomic(_rules_file(), json.dumps(rules, indent=1))
    return {"never": f"I won't read out mails about {words} any more.",
            "always": f"I'll always tell you about mails from or about {words}.",
            "forget": f"Forgot the rule for {words}."}[mode]


def _youtube(args: dict) -> str:
    """One step on the YouTube video that is open (yours or Jarvis's)."""
    profile, tab = skills.youtube_tab()
    with act.OnTab(profile, tab):
        return skills.youtube(profile, tab, str(args.get("op") or ""), args.get("value"))


# ---------- web.click: an element by name on the tab in front (F39, F41, F46) ----------

def _click_name(args: dict) -> str:
    """Click the element called `name` on the tab in front (yours is claimed for the moment and given back)."""
    words = str(args.get("name") or "").strip()
    if not words:
        raise ValueError("what should I click?")
    profile, tab, _url = browser.front_tab()
    with act.OnTab(profile, tab):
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
register(Spec(kind="web.search", title="Search any website", risk="change", run=_search,
              describe=lambda a: f"search {a.get('site', '') or 'the page'} for \"{a.get('query', '')}\"",
              args={"site": "the site's address: x.com, youtube.com, reddit.com …", "query": "the words",
                    "url": "optional: the site's search address with {q} for the words, when you know it",
                    "profile": "optional: Chrome profile", "here": "optional: true = in the tab in front"},
              example={"site": "en.wikipedia.org", "query": "Hyprland"}))
register(Spec(kind="web.page", title="Open Gmail, Calendar or Drive", risk="read", run=_page,
              describe=lambda a: f"open {a.get('site', '')} {a.get('name', '')}",
              args={"site": "gmail, calendar or drive", "name": "gmail: inbox, unread, sent, starred, drafts, "
                    "scheduled, spam, trash, important, snoozed, all, label <name>; calendar: today, week, agenda; "
                    "drive: recent, home", "profile": "optional: Chrome profile"},
              example={"site": "calendar", "name": "today"}))
register(Spec(kind="web.mail", title="Open a Gmail mail and read it", risk="read", run=_mail,
              describe=lambda a: f"open the mail {a.get('query') or 'number ' + str(a.get('n', ''))}",
              args={"query": "optional: words of the sender or subject (Coding Club)",
                    "n": "optional: instead, its number in the list (one of the two is needed)",
                    "profile": "optional: Chrome profile"}, example={}))
register(Spec(kind="web.mail_compose", title="Write a Gmail mail (fills the compose window, never sends)",
              risk="change", run=_compose,
              describe=lambda a: f"write a mail to {a.get('to') or 'someone'}: {a.get('subject', '')}".rstrip(": "),
              args={"to": "optional: address(es), comma-separated", "subject": "optional", "body": "optional: the text",
                    "profile": "optional: Chrome profile"}, example={}))
register(Spec(kind="web.mail_send", title="Send the Gmail mail being written", risk="always", run=_send,
              describe=lambda a: f"send the mail to {a.get('to') or 'its recipients'}"
                                 + (f" about \"{a['subject']}\"" if a.get("subject") else ""),
              args={"to": "optional: the address(es) the user agreed to (checked against the draft)",
                    "subject": "optional", "profile": "optional: Chrome profile"}, example={}))
register(Spec(kind="web.mail_rule", title="Which mails are worth reading out", risk="change", run=_rule,
              describe=lambda a: f"{a.get('mode', '')} tell you about mails about {a.get('words', '')}",
              args={"mode": "never, always or forget", "words": "words of the sender or subject"},
              example={"mode": "forget", "words": "jarvis usertest mail rule"}))
register(Spec(kind="web.youtube", title="Control the YouTube video", risk="view", run=_youtube,
              describe=lambda a: f"YouTube: {a.get('op', '')} {a.get('value', '') or ''}".strip(),
              args={"op": "speed, seek, at, pause, play, skip_ad, captions",
                    "value": "optional: speed 0.25-2, seek +/- seconds, at seconds"},
              example={"op": "pause"}))
