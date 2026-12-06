"""Site skill actions (v1.23, browser.md §5): the fast lane for your usual sites. Importing registers them.

    web.search   {site, query, sort?, profile?}   YouTube, Amazon, Flipkart, Wikipedia, GitHub, Maps, Gmail, Drive …
    web.page     {site, name, profile?}           Gmail inbox / unread (read back), Calendar today / week / agenda
                                                  (read back), Drive recent
    web.mail     {query | n, profile?}            open one Gmail mail (by sender / subject words or its number,
                                                  searched in the same tab if needed) and give it to the brain (F105)
    web.mail_compose {to?, subject?, body?}       Gmail's compose window, filled in and read back; sends nothing (F106)
    web.mail_send    {to?, subject?}              press Send on that draft: asks at every safety level (F106)
    web.mail_rule    {mode, words}                "never" / "always" tell me about these mails, or "forget" (F107)
    web.youtube  {op, value?}                     speed, seek, at, pause, play, skip_ad, captions on the open video
    web.call     {op}                             mute, unmute, camera_off, camera_on, leave, admit, hand, join
    web.call_chat {}                              every message in the call's chat, read from the page (F122)
    web.click    {name, ordinal?}                 click an element by its name on the tab in front, yours too (F39)
web.search with here=true (or a site that is already in front) searches in the tab in front instead of a new tab
(F42: "in YouTube search X" on the YouTube tab you opened).
Each checks its result (the page loaded, the video answered, the call's button changed). A failure says why and
the brain can still do the same thing step by step (L2/L3).
"""

import contextlib
import json
import re
import time

from jarvis.actions import browser
from jarvis.actions.registry import Spec, register
from jarvis.browser import act, look, obu, page, skills
from jarvis.browser import share as call_site
from jarvis.core import paths
from jarvis.hands import media
from jarvis.stt.whisper import roman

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
    query = roman(query)  # F127 (owner): a Hindi song is searched in English letters ("tu shayar hai …")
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
        rules = mail_rules()  # F107: routine mail is counted, not read; your never / always words apply
        return skills.gmail_summary(rows, never=rules["never"], always=rules["always"])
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
        "leave": "Left the call.", "admit": "Let them in.", "hand": "Done.", "join": "Joining the call.",
        "end_all": "Ended the call for everyone."}
# F337 (12-06 16:05): after "End the call for everyone" Meet can ask once more, in a box with its own End button
END_CONFIRM = re.compile(r"^(end call|end|end the call|end meeting|end for everyone)$", re.I)
CHANGE_S = 2.5  # F113: how long a toggled button may take to show its new name (one look after 0.6 s missed it)
LEAVE_S = 8.0  # F168: how long leaving (and the host's choice box) may take; F337: 5 s missed a confirm box
JOIN_S = 25.0  # Meet connects for a few seconds after Join (F291); F317: a late-night rejoin took longer than 12 s
HOVER_EVERY_S = 3.0  # F317: Meet hides its bar (and its Leave button) while the mouse is still (F168)
# F113: Meet's own shortcuts (Ctrl+D microphone, Ctrl+E camera), tried once when a click didn't change the button
MEET_KEYS = {"mute": ("d", "KeyD", 68), "unmute": ("d", "KeyD", 68), "camera_off": ("e", "KeyE", 69),
             "camera_on": ("e", "KeyE", 69)}
CTRL = 2  # CDP modifier bit for Ctrl


def _snap(profile: str, tab: int) -> page.Snapshot:
    """A fresh snapshot of the call page's buttons."""
    return page.snapshot(obu.cdp(profile, tab, "Accessibility.getFullAXTree").get("nodes", []), profile, tab)


def _shows(profile: str, tab: int, op: str, seconds: float) -> str | None:
    """Look again every 0.3 s for up to `seconds` for the button `op`; its ref, or None."""
    end = time.monotonic() + seconds
    while True:
        found = skills.call_control(_snap(profile, tab), op)
        if found or time.monotonic() >= end:
            return found
        time.sleep(0.3)


def _meet_key(profile: str, tab: int, op: str) -> None:
    """Press Meet's shortcut for the microphone or the camera in the call tab."""
    key, code, vk = MEET_KEYS[op]
    for kind in ("keyDown", "keyUp"):
        obu.cdp(profile, tab, "Input.dispatchKeyEvent", {"type": kind, "key": key, "code": code,
                                                         "windowsVirtualKeyCode": vk, "modifiers": CTRL})


def _call(args: dict) -> str:
    """Press a call control by its accessible name, then check the call's button changed (the postcondition).
    F113: the change is waited for (up to CHANGE_S) and, on Meet, the keyboard shortcut is tried once.
    F114: end_all = leave, then Meet's "End the call for everyone" (only the host has it). F168: leaving is
    checked (_hang_up)."""
    op = str(args.get("op") or "")
    if op not in skills.CALL_BUTTONS and op != "end_all":
        raise ValueError(f"the call can't {op!r} (it can {', '.join(skills.CALL_BUTTONS)}, end_all)")
    profile, tab, site = _call_tab()
    if op == "join":
        return _join(profile, tab)
    with _OnTab(profile, tab):
        with contextlib.suppress(obu.Unavailable):  # F168 (as F160): Meet hides its bar while the mouse is still
            act.hover_page(profile, tab)
        snap = _snap(profile, tab)
        button = skills.call_control(snap, "leave" if op == "end_all" else op)
        if not button:
            if op in DONE_SIGN and skills.call_control(snap, DONE_SIGN[op]):
                return f"Already {SAID[op].lower().rstrip('.')}."
            raise LookupError(f"I can't find the call's button to {op.replace('_', ' ')}")
        act.click(*page.resolve(button))
        if op in ("leave", "end_all"):
            return _hang_up(profile, tab, op)
        if op in DONE_SIGN:  # the button now offers the opposite: that's how we know it worked
            if not _shows(profile, tab, DONE_SIGN[op], CHANGE_S):
                if site != "meet" or op not in MEET_KEYS:
                    raise RuntimeError("the call didn't change (its button is the same)")
                _meet_key(profile, tab, op)
                if not _shows(profile, tab, DONE_SIGN[op], CHANGE_S):
                    raise RuntimeError("the call didn't change, by click or by Meet's shortcut")
        else:
            time.sleep(0.6)  # let the page react before the tab is given back
    return SAID[op]


def _call_tab() -> tuple[str, int, str]:
    """(profile folder, tab id, site) of the call: the tab Jarvis just opened when it is one, else the first found.
    F291: an old Meet tab in another profile must not be the one joined."""
    calls = call_site.call_tabs()
    if not calls:
        raise LookupError("I don't see a call open in Chrome")
    chosen = next((c for c in calls if c[1] == browser.CURRENT["tab"]), calls[0])
    return chosen[0], chosen[1], chosen[3]


def _join(profile: str, tab: int) -> str:
    """Press Join and check it (F291: "you should be in the call" was never checked): done when the Leave button shows;
    a call that must let you in first is said as that; otherwise RuntimeError."""
    with _OnTab(profile, tab):
        with contextlib.suppress(obu.Unavailable):  # Meet hides its bar while the mouse is still (F168)
            act.hover_page(profile, tab)
        snap = _snap(profile, tab)
        if skills.call_control(snap, "leave"):
            return "You're already in the call."
        button = skills.call_control(snap, "join")
        if not button:
            raise LookupError("I can't find the Join button on the call's page")
        asking = "ask to join" in snap.labels[button].lower()
        before = media.mic_user()  # F336: who records now; Chrome starting to record after the click = in the call
        act.click(*page.resolve(button))
        end, hovered = time.monotonic() + JOIN_S, time.monotonic()
        while time.monotonic() < end:
            snap = _snap(profile, tab)
            if skills.call_control(snap, "leave"):
                # an "asking to be let in" page has a Leave button too: it counts only when Join was not a request
                return "You're in the call." if not asking else "I asked to join; the host has to let you in."
            if asking and not skills.call_control(snap, "join"):
                return "I asked to join; the host has to let you in."
            if not asking and _chrome_took_mic(before):  # F336: Meet hid its bar, but the call has the mic
                return "You're in the call."
            if time.monotonic() - hovered > HOVER_EVERY_S:  # F317: bring Meet's bar back to see its Leave button
                with contextlib.suppress(obu.Unavailable):
                    act.hover_page(profile, tab)
                hovered = time.monotonic()
            time.sleep(0.3)
        # F317 (12-03 01:27): "I don't see the call yet" though it may have worked. The Join button gone = the page
        # moved on: said as unsure, never as failed; still on the page = the press did nothing
        if not skills.call_control(_snap(profile, tab), "join"):
            return "I pressed Join and the join page is gone, but I can't see the call's buttons to be sure you're in."
    raise RuntimeError("I pressed Join, but I don't see the call yet")


def _chrome_took_mic(before: str) -> bool:
    """F336 (12-06 15:04): Join worked (Chrome took the mic 20 s later, and Jarvis's call watch said "in a call on
    Meet") but the page's Leave button never showed in time, so the join was said to have failed. Chrome starting to
    record when it wasn't before is the call's own sign. Muted in the call, there is no such sign: nothing changes."""
    return not before and "chrome" in media.mic_user().lower()


def _chrome_let_go(before: str) -> bool:
    """F337: Chrome was recording (the call had the mic) and has stopped: the call is over for this computer."""
    return "chrome" in before.lower() and "chrome" not in media.mic_user().lower()


def _hang_up(profile: str, tab: int, op: str) -> str:
    """After pressing Leave: answer the host's choice box, then check the call is really left.
    F168 (11-25 00:47 "end this meet" -> "Left the call", but nothing happened): as the host, Meet first asks "Just
    leave the call" or "End the call for everyone", and Jarvis stopped there. Now leave picks "Just leave the call",
    end_all picks "End the call for everyone"; a guest gets no box (Leave leaves at once). It is done only when the
    Leave button is gone or Rejoin shows."""
    end, chose, confirmed = time.monotonic() + LEAVE_S, False, False
    before = media.mic_user()  # F337: the call's mic, to see it let go
    while time.monotonic() < end:
        snap = _snap(profile, tab)
        choice = None if chose else skills.call_control(snap, "end_all" if op == "end_all" else "leave_only")
        confirm = _end_confirm(snap) if op == "end_all" and chose and not confirmed else None
        if choice:
            act.click(*page.resolve(choice))
            chose = True
        elif confirm:  # F337: Meet asked once more ("End the call for everyone?" … End call)
            act.click(*page.resolve(confirm))
            confirmed = True
        elif skills.call_control(snap, "left") or not skills.call_control(snap, "leave") or _chrome_let_go(before):
            if op == "end_all" and not chose:  # a guest: leaving was all it could do
                return "Left the call. Only the host can end it for everyone, so it goes on for the others."
            return SAID[op]
        time.sleep(0.3)
    raise RuntimeError("I pressed Leave, but the call is still on")


def _end_confirm(snap: page.Snapshot) -> str | None:
    """F337: the End button of Meet's last "end the call for everyone?" box, or None. Meet's own bar button is
    "Leave call", so a button named exactly "End call" (or "End") is the box's."""
    for ref, label in snap.labels.items():
        role, _, name = label.partition(" ")
        if role == "button" and END_CONFIRM.match(name.strip('"')):
            return ref
    return None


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
def _call_chat(_args: dict) -> str:
    """F122: every message in the open call's chat, word for word, read from the page (not OCR, which cut the
    text off and mixed it with the video area). Opens the chat panel first when it is closed."""
    calls = call_site.call_tabs()
    if not calls:
        raise LookupError("I don't see a call open in Chrome")
    profile, tab = calls[0][0], calls[0][1]
    with _OnTab(profile, tab):
        raw = obu.evaluate(profile, tab, skills.CHAT_SCRIPT)
        if not raw:  # the panel is closed: open it, give the messages a moment to draw, read again
            button = skills.chat_button(_snap(profile, tab))
            if not button:
                raise LookupError("I can't find the call's chat (is the chat panel there?)")
            act.click(*page.resolve(button))
            time.sleep(1.0)
            raw = obu.evaluate(profile, tab, skills.CHAT_SCRIPT)
    text = skills.chat_text(raw)
    return text or "The call's chat is empty."


register(Spec(kind="web.call", title="Control the call (mute, camera, leave, admit, end for everyone)", risk="change",
              run=_call, describe=lambda a: "end the call for everyone" if a.get("op") == "end_all"
              else f"{str(a.get('op', '')).replace('_', ' ')} in the call",
              risk_of=lambda a: "loss" if a.get("op") in ("leave", "end_all") else "change",
              args={"op": "mute, unmute, camera_off, camera_on, leave, admit, hand, join, end_all (end it for "
                    "everyone; host only)"}, example={"op": "mute"}))
register(Spec(kind="web.call_chat", title="Read the call's chat", risk="view", run=_call_chat,
              describe=lambda a: "read the call's chat", example={}))
