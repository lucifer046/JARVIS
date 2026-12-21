"""The browser agent's hands (v1.22, browser.md §2): L2 acts on numbered elements, L3 on a screenshot.

Claude (or a backup brain) drives the page with these, one step at a time, through the gate:
    browser.click   {target | mark | x,y}    L2 item number or label words from browser.read elements, L3 box or point
    browser.type    {target | mark, text, submit?}   their words or the brain's writing; never password/card/code fields
    browser.key     {key}                    any key or shortcut on the page (Enter, Delete, Ctrl+A …; D331)
    browser.scroll  {direction}              up / down one screen
    browser.back    {}                       the previous page
    browser.look    {}                       L3: a screenshot with numbered boxes (the picture goes to Claude)
    browser.result  {n}                      open the n-th result of a results page (fast path for ordinals)
    browser.close_tab {target, all?}         close tabs by site or title words, any profile, checked (F497)
    browser.use     {tab}                    work in one of YOUR open tabs (title or address words: meet, gmail);
                                             the steps above then act on it; given back when the request ends (D338)

The anti-stuck rules (browser.md §2.1) live here, so no brain can loop:
- a step budget per task (L2 15 steps, L3 6 looks), after which Jarvis says what it tried;
- the progress detector: an action that changed nothing says NO CHANGE and tells the brain to change layer;
  the same action twice in a row is refused;
- every action waits for the page with a hard limit and reports what changed (a postcondition, not a hope).
A click on a word like Send, Pay, Buy or Delete always asks first (risk "always", D24). Clicks and typing name an
item by its number or by words of its label (Auren's way, owner's choice); the old pinning re-check is gone.
"""

import re
import time

from jarvis.actions import browser
from jarvis.actions.registry import Spec, register
from jarvis.actions.screen import RISKY
from jarvis.browser import act, look, obu, page, sites, skills
from jarvis.browser import share as tab_lane  # claiming / releasing a user's tab lives with screen sharing
from jarvis.core import config, paths

L2_BUDGET, L3_BUDGET = 15, 6  # steps per task (browser.md §2.1 rule 4)
TASK_GAP_S = 90  # no browser step for this long = a new task (the budgets start again)
SETTLE_S = 6.0  # how long an action waits for the page to settle at most (hard timeout, rule 1)
TASK: dict = {"last": 0.0, "l2": 0, "l3": 0, "previous": None, "unchanged": 0, "start": "", "steps": []}
LAST_MARKS: dict = {}  # box number -> its words, from the last look (for the safety gate)


# ---------- the guards ----------

def _step(layer: str, signature: tuple) -> None:
    """Count a step against the task's budget and refuse an exact repeat. PermissionError says what to do."""
    now = time.monotonic()
    if now - TASK["last"] > TASK_GAP_S:
        TASK.update(l2=0, l3=0, previous=None, unchanged=0, start="", steps=[])
    TASK["last"] = now
    if signature == TASK["previous"]:
        raise PermissionError("you just did exactly that; if it didn't help, try a different element, or "
                              "browser look (a screenshot) to see the page")
    budget = L3_BUDGET if layer == "l3" else L2_BUDGET
    if TASK[layer] >= budget:
        raise PermissionError(f"the {layer.upper()} step budget for this task is used up: stop and tell the user "
                              "what you tried and where it got stuck")
    TASK[layer] += 1
    TASK["previous"] = signature


def _record(step: dict) -> None:
    """Keep a step that worked, by role and name (never by id), so "remember this as …" can save the task as a
    recipe (browser_recipes.py). The first step also notes the page the task started on."""
    if not TASK["start"]:
        TASK["start"] = str(TASK.get("before_url") or "")
    TASK["steps"].append(step)


def _settle(profile: str, tab: int, before: str) -> str:
    """Wait for the page after an action (load, then a moment for apps that draw later) and say what changed."""
    time.sleep(0.3)
    obu.wait_ready(profile, tab, timeout=SETTLE_S)
    after = look.fingerprint(profile, tab)
    if after != before:
        TASK["unchanged"] = 0
        title = browser.note_page(profile, tab)[:80]  # F83: the snapshot names this page after a rollover
        return f"The page changed (now: {title})."
    TASK["unchanged"] += 1
    escalate = " Use browser look (a screenshot) and click by box number or point." if TASK["unchanged"] >= 1 else ""
    return "NO CHANGE: the page did not react." + escalate


def _tab() -> tuple[str, int]:
    """The Jarvis tab being driven (browser.read's choice)."""
    return browser._current()


# ---------- what a click would press (for the gate) ----------

def _label(args: dict) -> str:
    """The words of the element a click/type targets: from the snapshot (target), the last look (mark) or the page
    (point). '' when unknown."""
    if args.get("target"):
        try:
            ref = page.target(str(args["target"]))
            return page.latest().labels.get(ref, "")
        except LookupError:
            return ""
    if args.get("mark"):
        return LAST_MARKS.get(int(args["mark"]), "")
    if "x" in args and "y" in args:
        try:
            profile, tab = _tab()
            return look.label_at(profile, tab, float(args["x"]), float(args["y"]))
        except (obu.Unavailable, LookupError):
            return ""
    return ""


def _risky(label: str) -> bool:
    """Does pressing this send, pay, buy, delete, post … (Kayra's risky words, safety.md §2)?"""
    words = re.findall(r"[a-z]+", label.lower())  # 'button "Send"' -> ['button', 'send']
    joined = " ".join(words)
    return any((" " in word and f" {word} " in f" {joined} ") or word in words for word in RISKY)


def _url(args: dict) -> str:
    """The address of the page a click would happen on ('' when it can't be told)."""
    snap = page.latest()
    if args.get("target") and snap:
        return snap.url
    try:
        profile, tab = _tab()
        return str(obu.evaluate(profile, tab, "location.href", timeout=5) or "")
    except (obu.Unavailable, LookupError):
        return ""


def _click_risk(args: dict) -> str:
    """"deny" for add-to-cart / buy on a shopping site (never done, browser.md §5); "always" (asks at every level)
    for a risky word or an unknown point; "change" otherwise."""
    label = _label(args)
    if skills.shopping_stop(_url(args), label):
        return "deny"
    if _risky(label):
        return "always"
    return "change" if label or args.get("target") or args.get("mark") else "always"


# ---------- the actions ----------

def _remember_url(profile: str, tab: int) -> None:
    """The page address before a step (a recipe starts where its first step was taken)."""
    if not TASK["steps"]:
        TASK["before_url"] = str(obu.evaluate(profile, tab, "location.href", timeout=5) or "")


def _click(args: dict) -> str:
    """Click a numbered item or label (L2), a box from the last look or a point (L3); then report what changed."""
    profile, tab = _tab()
    _remember_url(profile, tab)
    layer = "l3" if args.get("mark") or "x" in args else "l2"
    _step(layer, ("click", args.get("target"), args.get("mark"), args.get("x"), args.get("y")))
    before = look.fingerprint(profile, tab)
    # the name to replay a recipe by, read BEFORE the click (after it, a point would name the next page's
    # element); a point has no lasting name, so it is never recorded
    label = "" if "x" in args and not args.get("target") and not args.get("mark") else _label(args)
    if args.get("target"):
        act.click(*page.resolve(page.target(str(args["target"]))))  # item number or label words (Auren)
    elif args.get("mark"):
        look.click_point(profile, tab, *look.point_of_mark(profile, tab, int(args["mark"])))
    elif "x" in args and "y" in args:
        look.click_point(profile, tab, float(args["x"]), float(args["y"]))
    else:
        raise ValueError("click needs target, mark, or x and y")
    result = _settle(profile, tab, before)
    if label and not result.startswith("NO CHANGE"):
        role, _, name = label.partition(" ")
        _record({"do": "click", "role": role, "name": name.strip('"')})
    return "Clicked. " + result


def _type(args: dict) -> str:
    """Type the user's words into a field (target or mark), optionally pressing Enter after."""
    profile, tab = _tab()
    _remember_url(profile, tab)
    text = str(args.get("text") or "")
    if not text:
        raise ValueError("type needs text")
    _step("l3" if args.get("mark") else "l2", ("type", args.get("target"), args.get("mark"), text))
    before = look.fingerprint(profile, tab)
    if args.get("target"):
        act.type_into(*page.resolve(page.target(str(args["target"]))), text)
    elif args.get("mark"):
        look.click_point(profile, tab, *look.point_of_mark(profile, tab, int(args["mark"])))
        obu.cdp(profile, tab, "Input.insertText", {"text": text})
    else:
        raise ValueError("type needs target or mark")
    if args.get("submit"):
        act.press(profile, tab, "Enter")
    label = _label(args)  # no new read happens in between, so the target still names the same field
    if label:
        role, _, name = label.partition(" ")
        _record({"do": "type", "role": role, "name": name.strip('"'), "text": text,
                 "submit": bool(args.get("submit"))})
    return "Typed. " + _settle(profile, tab, before)


def _key(args: dict) -> str:
    """Press one key in the page."""
    profile, tab = _tab()
    _step("l2", ("key", args.get("key"), TASK["l2"]))  # the same key again later is fine (counts the step)
    before = look.fingerprint(profile, tab)
    act.press(profile, tab, str(args.get("key") or "Enter"))
    return "Pressed. " + _settle(profile, tab, before)


def _scroll(args: dict) -> str:
    """Scroll one screen up or down."""
    profile, tab = _tab()
    _step("l2", ("scroll", args.get("direction"), TASK["l2"]))
    sign = -1 if str(args.get("direction")) == "up" else 1
    obu.evaluate(profile, tab, f"window.scrollBy(0, {sign} * innerHeight * 0.85); true")
    return "Scrolled. Read or look again to see what is there now."


def _back(_args: dict) -> str:
    """Go back one page in the Jarvis tab."""
    profile, tab = _tab()
    _step("l2", ("back", TASK["l2"]))
    before = look.fingerprint(profile, tab)
    obu.evaluate(profile, tab, "history.back(); true")
    return "Went back. " + _settle(profile, tab, before)


def _look(_args: dict) -> str:
    """L3: an annotated screenshot. The picture goes to Claude as an image (see mcp_server.py); the text lists
    the boxes, so a model without vision can still use it."""
    if str(config.get("privacy.screen_to_cloud")) == "never":  # D135: a page picture is like page text, unless "never"
        raise PermissionError("your privacy setting says no pictures to the cloud: use browser read elements")
    profile, tab = _tab()
    _step("l3", ("look", TASK["l3"]))
    folder = paths.runtime_dir() / "looks"
    for old in folder.glob("look-*.jpg") if folder.exists() else []:  # pictures nobody collected (backup brains)
        if time.time() - old.stat().st_mtime > 300:
            old.unlink(missing_ok=True)
    shot = look.look(profile, tab)
    LAST_MARKS.clear()
    LAST_MARKS.update({int(m["n"]): f'{m["role"]} "{m["text"]}"' for m in shot.marks})
    path = look.image_file(shot.image, folder)
    return f"{look.describe(shot)}\n[image: {path}]"


# ---------- working in one of your tabs (D338) ----------
# F526 (12-21 19:10): asked to reply in the Meet chat, Claude read the chat and then could not type: the page steps
# acted only on tabs Jarvis had opened. Now the brain names any open tab of yours and works in it like its own; the
# AI finds the box and the button itself (no site's page is coded in). Typing and clicking still go through the gate.
YOURS: dict = {"profile": "", "tab": 0}  # your tab Jarvis is working in (claimed), or none


def _use(args: dict) -> str:
    """Claim the user's open tab that fits `tab` (its site, or words of its title: tab_matches, as close_tab finds
    tabs), so read, click, type, key and look act on it. One tab only: several or none says so (never a guess);
    WhatsApp Web is never one (D204)."""
    words = str(args.get("tab") or "").strip()
    if not words:
        raise ValueError("use needs tab: its site or words of its title (e.g. meet)")
    hits = _matching_tabs(words)
    if not hits:
        raise LookupError(f"no open tab matches \"{args['tab']}\"")
    if len(hits) > 1:
        raise LookupError("several tabs match: " + "; ".join(f"'{str(t.get('title'))[:40]}'" for _, t in hits[:4])
                          + ". Which one?")
    profile, tab, title = hits[0][0], int(hits[0][1]["id"]), str(hits[0][1].get("title") or "")
    give_back()  # one of your tabs at a time
    if tab not in {t.get("id") for t in obu.session_tabs(profile)}:
        tab_lane.claim(profile, tab)
        YOURS.update(profile=profile, tab=tab)
    browser.CURRENT.update(profile=profile, tab=tab, at=time.monotonic())
    return f"Working in your tab \"{page.clean_text(title)[:80]}\": read it (elements=true) to act on it."


def give_back() -> None:
    """Give your claimed tab back (ungrouped, never closed); called when the request ends (brain_turn)."""
    if not YOURS["tab"]:
        return
    profile, tab = YOURS["profile"], YOURS["tab"]
    YOURS.update(profile="", tab=0)
    try:
        tab_lane.release(profile, tab)
    except obu.Unavailable:
        pass  # Chrome went away: there is nothing left to give back


FRESH_TAB_S = 90  # a page Jarvis opened this recently is what "the first result" is about (F494)
CHROME_OWN = ("chrome://", "chrome-untrusted://", "about:", "edge://", "brave://")  # pages with no results to open


def _results_tab() -> tuple[str, int, bool]:
    """(profile, tab, claimed) for "open the first result". claimed = it is yours and must be given back afterwards.
    1. the page Jarvis opened in the last 90 s (F494, 12-21 00:41: YouTube was opened on an empty workspace, Chrome's
       new window showed its New Tab page in front, and "play the first video" tried that blank page);
    2. else the tab in front of Chrome, yours too (F41: a YouTube tab you opened by hand), never one of Chrome's own
       pages (chrome://newtab can't be read or claimed);
    3. else Jarvis's tab."""
    profile, tab, opened = browser.CURRENT["profile"], browser.CURRENT["tab"], browser.CURRENT.get("at") or 0.0
    if profile and tab and time.monotonic() - opened < FRESH_TAB_S:
        try:
            if tab in {t.get("id") for t in obu.session_tabs(profile)}:  # still open (you may have closed it)
                return profile, tab, False
        except obu.Unavailable:
            pass
    try:
        profile, tab, url = browser.front_tab()
    except LookupError:
        return (*_tab(), False)
    if url.lower().startswith(CHROME_OWN):
        return (*_tab(), False)
    return profile, tab, tab not in {t.get("id") for t in obu.session_tabs(profile)}


def _result(args: dict) -> str:
    """Open the n-th result of the page (1 = first, -1 = last) in the same tab: the fast path for ordinals."""
    profile, tab, claimed = _results_tab()
    if claimed:
        tab_lane.claim(profile, tab)
    try:
        return _open_result(profile, tab, args)
    finally:
        if claimed:
            tab_lane.release(profile, tab)


def _open_result(profile: str, tab: int, args: dict) -> str:
    """Find the results on the page and open the n-th one."""
    found = look.results(profile, tab)
    if not found:
        raise LookupError("I can't tell the results apart on this page: read its elements and click one instead")
    n = int(args.get("n") or 1)
    if not (1 <= n <= len(found) or -len(found) <= n <= -1):
        raise LookupError(f"there are only {len(found)} results")
    chosen = found[n - 1 if n > 0 else n]
    title = page.clean_text(chosen["text"])[:80] or chosen.get("href", "")
    if not chosen.get("href"):  # F81: an app row (Gmail, Drive) opens on a click, not by its address
        x, y = look.row_point(profile, tab, int(chosen["row"]))  # scrolled into view first
        before = look.fingerprint(profile, tab)
        look.click_point(profile, tab, x, y)
        if _settle(profile, tab, before).startswith("NO CHANGE"):  # Drive and Sheets open a row on a double click
            look.double_click_point(profile, tab, x, y)
            if _settle(profile, tab, before).startswith("NO CHANGE"):
                raise LookupError(f"I clicked {title} but nothing opened")
        return f"Opened {title}."
    obu.navigate(profile, tab, chosen["href"])
    obu.wait_ready(profile, tab)
    browser.note_page(profile, tab)
    return f"Playing {title}." if "youtube.com/watch" in chosen["href"] else f"Opened {title}."  # a video starts


def _describe_click(args: dict) -> str:
    """'click button "Send"' — the question names what would be pressed."""
    label = _label(args)
    return f"click {label}" if label else "click at a point on the page"


# ---------- closing a tab by its site or title ----------

def tab_matches(tab: dict, words: str) -> int:
    """How well this tab fits the words: 2 = it is that site ("youtube", "x.com": the address is the site or its
    www./m. address, never music.youtube.com for youtube, F454), 1 = the words are all in its title, 0 = not at all."""
    words = " ".join(words.lower().split())
    host = sites.host_of(str(tab.get("url") or ""))
    site = words.replace(" ", "")
    if host and (host == site or host.startswith(site + ".")):
        return 2
    title = str(tab.get("title") or "").lower()
    return 1 if words and all(word in title for word in words.split()) else 0


def _matching_tabs(words: str) -> list[tuple[str, dict]]:
    """(profile folder, tab) for the open tabs in every connected profile that fit the words best: the tabs of
    that site when there are any (a YouTube Music tab has "YouTube" in its title too), else the tabs whose title
    holds the words. WhatsApp Web is never one (the WhatsApp assistant reads through it, D204)."""
    scored = []
    for row in obu.connected():
        for tab in obu.user_tabs(str(row["directory"])):
            if "web.whatsapp.com" not in str(tab.get("url") or "") and (score := tab_matches(tab, words)):
                scored.append((score, str(row["directory"]), tab))
    best = max((score for score, _d, _t in scored), default=0)
    return [(directory, tab) for score, directory, tab in scored if score == best]


def _close_tab(args: dict) -> str:
    """F497 (12-21 00:42): "close YouTube" was answered "YouTube is closed" after one Ctrl+W that reached another
    window, and YouTube stayed open. This closes the tabs that fit the words in any profile, yours too (CDP
    Page.close, as the tab's own X does), then checks they are gone. Tabs of different pages that all fit ("close
    the docs tab" with two docs open) are only closed with all=true; otherwise Jarvis names them and asks which."""
    words = str(args.get("target") or "").strip()
    if not words:
        raise ValueError("which tab? say its site or words of its title")
    found = _matching_tabs(words)
    if not found:
        raise LookupError(f"no open tab fits \"{words}\"")
    hosts = {sites.host_of(str(t.get("url") or "")) for _d, t in found}  # www.youtube.com is youtube.com
    if len(found) > 1 and len(hosts) > 1 and not args.get("all"):
        titles = "; ".join(page.clean_text(str(t.get("title") or ""))[:40] for _d, t in found[:5])
        raise LookupError(f"{len(found)} tabs fit \"{words}\" ({titles}): say which, or all")
    for directory, tab in found:
        try:
            obu.cdp(directory, int(tab["id"]), "Page.close", timeout=5)
        except (obu.Unavailable, KeyError, ValueError):  # gone already: the check below decides
            continue
        if browser.CURRENT["profile"] == directory and browser.CURRENT["tab"] == int(tab["id"]):
            browser.CURRENT.update(profile=None, tab=None)
    # checked, not assumed: a tab still listed is reported as open, never as closed
    time.sleep(0.3)
    left = [t for d, t in found
            if int(t["id"]) in {int(x.get("id") or 0) for x in _user_tabs_quietly(d)}]
    if left:
        raise RuntimeError(f"\"{page.clean_text(str(left[0].get('title') or words))[:40]}\" is still open")
    return f"Closed {len(found)} tab{'s' if len(found) != 1 else ''}: " + \
        "; ".join(page.clean_text(str(t.get("title") or ""))[:40] for _d, t in found[:3]) + "."


def _user_tabs_quietly(directory: str) -> list[dict]:
    """The profile's tabs, or [] when Chrome closed with its last tab (nothing left open there)."""
    try:
        return obu.user_tabs(directory)
    except obu.Unavailable:
        return []


register(Spec(kind="browser.close_tab", title="Close browser tabs by their site or title (any tab, any profile)",
              risk="change", run=_close_tab,
              describe=lambda a: f"close the {a.get('target', '')} tab" + ("s" if a.get("all") else ""),
              args={"target": "the site (youtube, x.com) or words of the tab's title",
                    "all": "optional: true = every tab that fits, when they are different pages"},
              example={"target": "jarvis usertest tab that is not open"}))
register(Spec(kind="browser.click", title="Click on the web page", risk="change", run=_click,
              describe=_describe_click, risk_of=_click_risk,
              args={"target": "optional: item number from browser.read elements (e.g. 12) or words from its label",
                    "mark": "optional: box number from browser.look", "x": "optional: page x", "y": "optional: page y"},
              example={"target": "1"}))
register(Spec(kind="browser.type", title="Type into a field on the web page", risk="change", run=_type,
              describe=lambda a: f"type \"{str(a.get('text', ''))[:40]}\" on the page",
              args={"text": "the user's words", "target": "optional: field number or label words",
                    "mark": "optional: box number", "submit": "optional: true = press Enter after"},
              example={"target": "1", "text": "hello"}))
register(Spec(kind="browser.key", title="Press a key on the web page", risk="change", run=_key,
              describe=lambda a: f"press {a.get('key', 'Enter')} on the page",
              args={"key": "any key or shortcut: Enter, Delete, Ctrl+A, Shift+Tab, End, F5 …"},
              example={"key": "Escape"}))
register(Spec(kind="browser.scroll", title="Scroll the web page", risk="view", run=_scroll,
              describe=lambda a: f"scroll the page {a.get('direction', 'down')}",
              args={"direction": "up or down"}, example={"direction": "down"}))
register(Spec(kind="browser.back", title="Go back a page", risk="view", run=_back,
              describe=lambda a: "go back a page", example={}))
register(Spec(kind="browser.look", title="Look at the web page (screenshot)", risk="read", run=_look,
              describe=lambda a: "look at the page", example={}))
register(Spec(kind="browser.result", title="Open a result on the page", risk="change", run=_result,
              describe=lambda a: f"open result {a.get('n', 1)}", args={"n": "1 = first, 2 = second, -1 = last"},
              example={"n": 1}))
register(Spec(kind="browser.use", title="Work in one of your open tabs", risk="view", run=_use,
              describe=lambda a: f"work in your {a.get('tab', '')} tab",
              args={"tab": "words of the tab's title or address: meet, gmail, docs …"}, example={"tab": "meet"}))
