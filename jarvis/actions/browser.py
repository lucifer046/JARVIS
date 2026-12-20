"""Browser actions (v1.20): open a page in the right profile, read it, list tabs and profiles, close Jarvis's tabs.

Importing this module registers them with the gate. They work in your real Chrome through Open Browser Use
(browser/obu.py), in tabs Jarvis opens itself; your own tabs are only listed, never changed, and closed only when you
ask to close a whole profile (F367) or a site ("close YouTube", F370).

    browser.open      {url | query, profile?, workspace?}   a page (or a Google search) in a new Jarvis tab   change
    browser.read      {elements?}               the Jarvis tab's text (or its numbered elements)  read
    browser.tabs      {profile?}                every open tab, named by profile (Kayra B4)       read
    browser.history   {words?, profile?}        pages visited, newest first (F289)                read
    browser.profiles  {}                        your profiles and which are connected             read
    browser.close     {profile?, all?}          close the tabs Jarvis opened (all: every tab)     change
    (close_site_tabs: "close YouTube" closes that site's tabs, F370; called by app.close, not an action itself)
    browser.setup     {profile, page}           D245: a window of that profile on the extension's store page
    browser.whatsapp_host {}                    F331: register the WhatsApp extension's host (setup.py --whatsapp)
                                                ("store"), chrome://extensions or WhatsApp Web          change

No profile named = the browser.profile setting (Personal, the owner's choice). A profile name nobody has is
refused with the list of yours: never a guess (Kayra B1 opened Work pages in Personal).
"""

import json
import re
import time
from pathlib import Path
from urllib.parse import quote_plus, urlsplit

from jarvis.actions.registry import Spec, progress, register
from jarvis.browser import obu, page, profiles
from jarvis.browser import share as tab_lane  # claiming / releasing a user's tab lives with screen sharing
from jarvis.core import log, platform
from jarvis.hands import desktop, keymouse
from jarvis.hands import tools as hand_tools

logger = log.get("browser")
HISTORY_ROWS = 10  # F289: pages given back by one look in the history
SPOKEN_TITLE = 60  # characters of a page title said aloud
CURRENT: dict = {"profile": None, "tab": None, "at": 0.0}  # the Jarvis tab acted on last, and when it was opened
# F83 (11-21 12:54): after a rollover the new Claude process did not know which page "it" was. The page last
# opened or changed by Jarvis is kept here and told in every snapshot (browser.page_line) for PAGE_MEMORY_S.
PAGE: dict = {"directory": "", "profile": "", "title": "", "url": "", "at": 0.0}
PAGE_MEMORY_S = 600


# ---------- which profile ----------

def profile_for(words: str | None, control: bool = True) -> profiles.Profile:
    """The profile a request means (words like "work"); with none named, the profile Jarvis's current tab is in
    (F79, 11-21 12:52: "open my email" right after working in Work went to Personal), else the default setting.
    control: Jarvis will act inside the profile's tabs, so Open Browser Use must be installed there. Only
    opening a plain window passes False (F216). LookupError names your profiles."""
    working = next((p for p in profiles.every() if p.browser == "chrome" and p.directory == CURRENT["profile"]),
                   None) if not words and CURRENT["profile"] else None
    found = profiles.find(words) if words else (working or profiles.default())
    if found is None:
        known = [p for p in profiles.every() if p.browser == "chrome"]
        raise LookupError(f"I don't know a browser profile called {words!r}; you have {profiles.names(known)}"
                          if words else "there is no Chrome profile on this computer")
    if control and not found.obu and not words and not working:
        found = _one_that_can(found)
    if control and not found.obu:
        # F399: no web address in a line that is spoken; the web UI's Browser setup opens the store page
        raise LookupError(f"I can't control {found.label}: Open Browser Use isn't installed there "
                          "(add it from the web UI's Settings, Browser setup)")
    return found


def _one_that_can(default: profiles.Profile) -> profiles.Profile:
    """F390 (12-12, a Mac): the default profile lacked Open Browser Use, so every web request failed. With exactly one
    profile that has it, that one is used (logged); with several, the refusal names them."""
    able = [p for p in profiles.every() if p.browser == "chrome" and p.obu]
    if len(able) == 1:
        logger.info("using %s for this request: the default profile %s has no Open Browser Use",
                    able[0].name, default.name)
        return able[0]
    if able:
        raise LookupError(f"I can't control {default.label}: Open Browser Use isn't installed there. "
                          f"Say which profile: {profiles.names(able)}")
    return default


def spoken_terms() -> list[str]:
    """Words the speech engine should expect for the browser (F84: "work profile" was heard as "web web profile",
    "all mail" as "all meals"): each Chrome profile name with "profile", and Gmail's own folder names."""
    # F216: every profile, not only those with Open Browser Use: a plain window opens in any of them
    names = [f"{p.name} profile" for p in profiles.every() if p.browser == "chrome"]
    return names + ["All Mail", "Inbox", "Starred", "Sent", "Drafts", "Spam"]


def url_of(text: str) -> str:
    """A spoken or typed address as a URL: "github dot com" / "github.com/x" -> https://github.com/x."""
    text = text.strip().replace(" dot ", ".").replace(" slash ", "/")
    text = re.sub(r"\s+", "", text) if re.fullmatch(r"[\w.\-/: ]+\.[a-z]{2,}[\w./\-?=&%#]*", text, re.I) else text
    if re.match(r"^[a-z][a-z0-9+.-]*://", text, re.I):
        return text
    if re.fullmatch(r"[\w\-]+(\.[\w\-]+)+([/?#].*)?", text):
        return "https://" + text
    raise ValueError(f"{text!r} isn't a web address (say it like 'github.com', or ask me to search for it)")


# ---------- browser.open ----------

def _host(url: str) -> str:
    """'mail.google.com' for any Gmail address ('' when there is none): the site a tab is on."""
    return urlsplit(url).hostname or ""


def same_site_tab(directory: str, url: str) -> int | None:
    """A Jarvis tab of that profile already on url's site (the current one first, else the newest), or None.
    F104 (11-21 20:58): "check out all mail" opened a SECOND Gmail tab next to the one Jarvis had just opened."""
    host = _host(url)
    # found live 11-21: asked before Chrome was started in that profile, session_tabs raised "isn't connected".
    # Not connected = Jarvis has no tab there: the caller opens one (and starts Chrome first)
    if not host or directory not in {row["directory"] for row in obu.connected()}:
        return None
    tabs = [t for t in obu.session_tabs(directory) if _host(str(t.get("url") or "")) == host]
    if not tabs:
        return None
    current = next((t["id"] for t in tabs if t.get("id") == CURRENT["tab"]), None)
    return current if current is not None else tabs[-1].get("id")


def _open(args: dict) -> str:
    """Open the page in the chosen profile, wait for it, and say its title. A Jarvis tab already on the same site is
    sent to the new address (F104: Gmail's All Mail in the same tab); a new tab only when there is none, or when
    new_tab is true ("open it in a new tab")."""
    query = str(args.get("query") or "").strip()
    page_asked = bool(args.get("url") or query)
    # F216 (11-27 18:21): "open chrome on study profile" failed twice because Open Browser Use isn't in Study;
    # a plain window is only a Chrome launch, so it needs no control of the profile
    own_page = str(args.get("url") or "").lower().startswith("chrome://")
    target = profile_for(args.get("profile"), control=page_asked and not own_page)
    if not page_asked:  # F155: "open Chrome in my work profile" = a window, not a Google tab
        return _window(target, args)
    if own_page:  # F288: no extension works in Chrome's own pages
        return _history_page(target, str(args["url"]))
    url = url_of(args["url"]) if args.get("url") else "https://www.google.com/search?q=" + quote_plus(query)
    if target.directory not in {row["directory"] for row in obu.connected()}:
        progress(f"Opening Chrome in {target.name}.")  # F49: starting Chrome takes a few seconds
    obu.ensure(target.directory, target.browser)
    # a workspace move (F44) wants the window Chrome makes for a new tab, so it always opens one
    tab = None if args.get("new_tab") or args.get("workspace") else same_site_tab(target.directory, url)
    if tab is not None:  # F104: the same tab, brought forward (Chrome doesn't lay out a background tab)
        obu.navigate(target.directory, tab, url)
        obu.front(target.directory, tab)
        CURRENT.update(profile=target.directory, tab=tab, at=time.monotonic())  # F494: "the first result" uses it
        obu.wait_ready(target.directory, tab)
        title = note_page(target.directory, tab, target.label)
        where = f" in {target.label}" if args.get("profile") else ""
        return f"Opened {title[:SPOKEN_TITLE] or url}{where} in the same tab."
    tab = obu.open_tab(target.directory, url)
    CURRENT.update(profile=target.directory, tab=tab, at=time.monotonic())  # F494: "the first result" uses it
    try:
        obu.wait_ready(target.directory, tab)
        title = note_page(target.directory, tab, target.label)
    except obu.Unavailable:
        # F94: the tab was made but the page never came: close it (only that tab) rather than leave it blank
        others = [t["id"] for t in obu.session_tabs(target.directory) if t.get("id") != tab]
        obu.close_tabs(target.directory, keep=others)
        CURRENT.update(tab=None)
        raise
    where = f" in {target.label}" if args.get("profile") else ""
    if args.get("workspace"):  # F44: Chrome opens where it likes; its window is moved to the asked workspace
        obu.front(target.directory, tab)
        _place(title, str(args["workspace"]))
        where += f" on workspace {args['workspace']}"
    return f"Opened {title[:SPOKEN_TITLE] or url}{where}."


def _window(target: profiles.Profile, args: dict) -> str:
    """A new Chrome window in that profile, on Chrome's own new-tab page, moved to the asked workspace (F44).
    F155 (11-24 22:21): "open Chrome with my work profile" opened the window AND a Google tab nobody asked for.
    Raises RuntimeError when no new window shows up, so the gate reports a failure (this is the verify step)."""
    new = _new_window(target)
    where = f" in {target.label}" if args.get("profile") else ""
    # F44: Chrome opens where it likes; the window is moved to the asked workspace, and we go there
    if workspace := str(args.get("workspace") or ""):
        if new.workspace != workspace:
            desktop.move_to_workspace(new, workspace)
        desktop.go_to_workspace(workspace)
        where += f" on workspace {workspace}"
    return f"Opened Chrome{where}."


def _new_window(target: profiles.Profile) -> desktop.Window:
    """Open a new Chrome window in that profile and return it. RuntimeError when none shows up."""
    def chrome() -> list:
        return [w for w in desktop.windows() if "chrome" in w.app.lower()]
    before = {w.address for w in chrome()}
    obu.launch(target.directory, target.browser)
    for _ in range(40):  # a cold start of Chrome takes a few seconds (40 x 0.25 s = 10 s)
        if new := [w for w in chrome() if w.address not in before]:
            return new[0]  # newest first (desktop.windows): the window just made
        time.sleep(0.25)
    raise RuntimeError(f"Chrome didn't open a window in {target.label}")


def _history_page(target: profiles.Profile, url: str) -> str:
    """F288 (12-02 22:37): Chrome's History page in that profile: a new window, Chrome's own key (ctrl+h), its title
    checked. Chrome refuses chrome:// addresses from a launch (tried), and an extension can't work inside them."""
    if urlsplit(url).netloc.lower() != "history":
        raise ValueError("of Chrome's own pages I can only open History")
    window = _new_window(target)
    desktop.focus(window)
    front = desktop.active()
    if front is None or front.address != window.address:  # never press a key in another window
        raise RuntimeError("the new Chrome window didn't come to the front, so I pressed nothing")
    time.sleep(0.8)  # a window just made takes no keys for a moment
    keymouse.press_keys(f"{keymouse.primary()}+h")
    for _ in range(20):  # 5 s
        now = desktop.find(window.address)
        if now and now.title.lower().startswith("history"):
            return f"Opened the History page in {target.label}."
        time.sleep(0.25)
    raise RuntimeError("Chrome's History page didn't open in the new window")


def _place(title: str, workspace: str) -> None:
    """Move the Chrome window showing the tab titled `title` to `workspace`, go there, and check it arrived.
    F44 (11-21 09:46): "open Chrome in workspace 4 with my work profile" left the window where it was, twice."""
    for _ in range(10):  # a window Chrome just made may need a moment to show the new tab's title
        hits = [w for w in desktop.windows() if "chrome" in w.app.lower()
                and re.sub(r" - Google Chrome$", "", w.title).strip() == title]
        if len(hits) == 1:
            break
        time.sleep(0.3)
    else:
        raise LookupError(f"the page opened, but I can't tell which Chrome window to move to workspace {workspace}")
    if hits[0].workspace != workspace:
        desktop.move_to_workspace(hits[0], workspace)
    desktop.go_to_workspace(workspace)
    moved = desktop.find(hits[0].address)
    if moved is None or moved.workspace != workspace:
        raise RuntimeError(f"the page opened, but its window didn't move to workspace {workspace}")


def _describe_open(args: dict) -> str:
    """'open github.com in Work' / 'search Google for "weather"'."""
    query = str(args.get("query") or "").strip()
    what = args.get("url") or (f'a Google search for "{query}"' if query else "Chrome")
    return f"open {what}" + (f" in the {args['profile']} profile" if args.get("profile") else "") + \
        (f" and move its Chrome window to workspace {args['workspace']}" if args.get("workspace") else "")


def _opened(args: dict, result: object) -> bool:
    """Did the tab really open? (It is in Jarvis's session tabs of that profile.) A plain window (F155) was
    already checked by _window, which fails when no new Chrome window appears."""
    if not args.get("url") and not str(args.get("query") or "").strip():
        return True
    if str(args.get("url") or "").lower().startswith("chrome://"):
        return True  # _history_page checked the window's title
    return CURRENT["tab"] in {t.get("id") for t in obu.session_tabs(CURRENT["profile"])}


# ---------- the page Jarvis is on (F83) ----------

def note_page(profile: str, tab: int, label: str = "") -> str:
    """Remember the address and title of the page Jarvis just opened or changed (for the snapshot). Returns the
    title. label = the profile's spoken name, when the caller knows it."""
    title = str(obu.evaluate(profile, tab, "document.title", timeout=5) or "").strip()
    url = str(obu.evaluate(profile, tab, "location.href", timeout=5) or "")
    if not label:  # keep the spoken name from browser.open while Jarvis stays in the same profile
        label = PAGE["profile"] if PAGE.get("directory") == profile else profile
    PAGE.update(directory=profile, profile=label, title=title, url=url, at=time.time())
    return title


def page_line() -> str:
    """'browser page: "Inbox (3)" https://mail.google.com/… in Work' for the snapshot, or '' when Jarvis hasn't
    been on a page in the last PAGE_MEMORY_S."""
    if not PAGE["url"] or time.time() - PAGE["at"] > PAGE_MEMORY_S:
        return ""
    return f"browser page Jarvis is on: \"{PAGE['title'][:80]}\" {PAGE['url'][:100]} in profile {PAGE['profile']}"


# ---------- browser.read ----------

def _current() -> tuple[str, int]:
    """The Jarvis tab to read: the last one acted on, if it is still open; else the newest Jarvis tab."""
    directory, tab = CURRENT["profile"], CURRENT["tab"]
    if directory and tab:
        try:
            if tab in {t.get("id") for t in obu.session_tabs(directory)}:
                return directory, tab
        except obu.Unavailable:
            pass
    for row in obu.connected():
        tabs = obu.session_tabs(row["directory"])
        if tabs:
            CURRENT.update(profile=row["directory"], tab=tabs[-1]["id"])
            return row["directory"], tabs[-1]["id"]
    raise LookupError("I have no browser tab open (I only read tabs I opened: ask me to open the page first)")


def _read(args: dict) -> str:
    """The page as text (default) or as numbered elements (elements=true, for acting on it in v1.22). With no tab of
    Jarvis's own, the text of the tab in front, yours (F292): claimed for the moment and given back."""
    try:
        directory, tab = _current()
    except LookupError as none_open:
        try:
            directory, tab, _url = front_tab()
        except LookupError:
            raise none_open from None
        tab_lane.claim(directory, tab)
        try:
            return page.page_text(obu.evaluate(directory, tab, page.TEXT_SCRIPT) or {})
        finally:
            tab_lane.release(directory, tab)
    obu.front(directory, tab)
    if args.get("elements"):
        info = obu.evaluate(directory, tab, "({title: document.title, url: location.href})") or {}
        nodes = obu.cdp(directory, tab, "Accessibility.getFullAXTree").get("nodes", [])
        return page.snapshot(nodes, directory, tab, info.get("title", ""), info.get("url", "")).text()
    return page.page_text(obu.evaluate(directory, tab, page.TEXT_SCRIPT) or {})


# ---------- browser.tabs / profiles / close ----------

def _tabs(args: dict) -> str:
    """Every open tab of the connected profiles (or one), named by profile: 'Work: Inbox, Sheets …'."""
    wanted = profile_for(args["profile"]).directory if args.get("profile") else None
    names = {p.directory: p.name for p in profiles.every() if p.browser == "chrome"}
    lines = []
    for row in obu.connected():
        if wanted and row["directory"] != wanted:
            continue
        titles = [page.clean_text(str(t.get("title") or t.get("url") or ""))[:50]
                  for t in obu.user_tabs(row["directory"])][:15]
        lines.append(f"{names.get(row['directory'], row['directory'])}: " + ("; ".join(titles) or "no tabs"))
    return "\n".join(lines) or "No Chrome profile is connected (no Chrome window is open)."


def _history(args: dict) -> str:
    """F289: the pages visited, newest first, whose title or address holds the words. With no profile named, only the
    profiles Jarvis may control (another person's profile is never searched unless you name it)."""
    words = str(args.get("words") or "").strip()
    if args.get("profile"):
        where = [profile_for(args["profile"], control=False)]
    else:
        where = [p for p in profiles.every() if p.browser == "chrome" and p.obu]
    rows = sorted(((when, p.name, title, url) for p in where for when, title, url in profiles.history(p, words)),
                  reverse=True)[:HISTORY_ROWS]
    if not rows:
        return f"Nothing in the history of {profiles.names(where)}" + (f" for \"{words}\"." if words else ".")
    lines = []
    for when, name, title, url in rows:
        parts = urlsplit(url)
        # the query and fragment can hold tokens; a video's id is the one query part that names the page
        video = re.search(r"(?:^|&)v=([\w-]{6,16})(?:&|$)", parts.query)
        address = f"{parts.scheme}://{parts.hostname or ''}{parts.path}" + (f"?v={video.group(1)}" if video else "")
        lines.append(f"{time.strftime('%d %b %H:%M', time.localtime(when))} [{name}] {title[:80]} {address[:200]}")
    return page.clean_text("\n".join(lines))


def window_profile(window: desktop.Window) -> str | None:
    """Kayra B4: which profile a Chrome window belongs to, by matching its title with each profile's tabs
    (Chrome's title is "<front tab> - Google Chrome"). None when no profile's tab matches."""
    front_title = re.sub(r" - Google Chrome$", "", window.title).strip()
    names = {p.directory: p.name for p in profiles.every() if p.browser == "chrome"}
    hits = [names.get(row["directory"], row["directory"]) for row in obu.connected()
            if any(str(t.get("title") or "").strip() == front_title for t in obu.user_tabs(row["directory"]))]
    return hits[0] if len(hits) == 1 else None


def front_tab() -> tuple[str, int, str]:
    """(profile folder, tab id, url) of the tab in front of the focused Chrome window, yours or Jarvis's (F39, F42:
    "click join" / "search X in YouTube" on a tab you opened by hand). LookupError when Chrome isn't in front or the
    tab can't be told apart (two tabs with the same title): never a guess."""
    try:
        window = desktop.active()
    except hand_tools.Unavailable:
        window = None  # no Hyprland: no window is "in front"
    if window is None or not any(name in window.app.lower() for name in ("chrome", "chromium")):
        raise LookupError("Chrome isn't the window in front")
    front_title = re.sub(r" - Google Chrome$", "", window.title).strip()
    try:
        hits = [(row["directory"], int(t["id"]), str(t.get("url") or "")) for row in obu.connected()
                for t in obu.user_tabs(row["directory"]) if str(t.get("title") or "").strip() == front_title]
    except obu.Unavailable as error:
        raise LookupError(f"I can't reach Chrome's tabs: {error}") from None
    if len(hits) != 1:
        raise LookupError("I can't tell which tab is in front" if hits else "I can't reach the tab in front")
    return hits[0]


def bring_tab(words: list[str], site: str = "") -> str | None:
    """F36: the browser tab (any profile, even behind other tabs) whose title holds all the words, brought to the
    front; its title, None when none fits, LookupError when several do (never a guess). F454: several, and the words
    name a web app's `site`: only its tabs (YouTube, not YouTube Music). Your tab is claimed only for the moment."""
    try:
        hits = [(row["directory"], t) for row in obu.connected() for t in obu.user_tabs(row["directory"])
                if all(word in str(t.get("title") or "").lower() for word in words)]
    except obu.Unavailable:
        return None
    if len(hits) > 1 and site and (on := [h for h in hits if on_site(str(h[1].get("url") or ""), site)]):
        hits = on
    if not hits:
        return None
    if len(hits) > 1:
        raise LookupError("several tabs match: " + "; ".join(f"'{str(t.get('title'))[:40]}'" for _, t in hits[:4])
                          + ". Which one?")
    directory, tab = hits[0][0], int(hits[0][1]["id"])
    own = tab in {t.get("id") for t in obu.session_tabs(directory)}
    if not own:
        tab_lane.claim(directory, tab)
    try:
        obu.cdp(directory, tab, "Page.bringToFront")
    finally:
        if not own:
            tab_lane.release(directory, tab)
    return str(hits[0][1].get("title") or "")


def _profiles(_args: dict) -> str:
    """'Chrome: Personal (connected), Work, Study … Default for requests: Personal.'"""
    try:
        live = {row["directory"] for row in obu.connected()}
    except obu.Unavailable:
        live = set()
    by_browser: dict[str, list[str]] = {}
    for p in profiles.every():
        mark = " (connected)" if p.browser == "chrome" and p.directory in live else "" if p.obu else " (no OBU)"
        by_browser.setdefault(profiles.LABELS.get(p.browser, p.browser), []).append(p.name + mark)
    default = profiles.default()
    lines = [f"{browser}: {', '.join(names)}" for browser, names in by_browser.items()]
    return "\n".join(lines + [f"Default for requests: {default.name if default else 'none'}."])


def _close(args: dict) -> str:
    """Close every tab Jarvis opened in that profile (or the current one). Your own tabs stay, unless `all`:
    then every tab of the profile is closed (F367)."""
    directory = profile_for(args["profile"]).directory if args.get("profile") else (CURRENT["profile"] or "")
    if not directory:
        return "I have no browser tabs open."
    if args.get("all"):
        return _close_profile(directory, profile_for(args["profile"]).name if args.get("profile") else "this")
    count = len(obu.session_tabs(directory))
    obu.close_tabs(directory)
    if CURRENT["profile"] == directory:
        CURRENT.update(profile=None, tab=None)
    return f"Closed {count} tab{'s' if count != 1 else ''} I opened." if count else "I had no tabs open there."


def _close_profile(directory: str, name: str) -> str:
    """F367 (12-09 14:33): "close my Work profile" closed only the Gmail tab Jarvis had opened; you meant the whole
    profile. Every tab is closed one by one (CDP Page.close, as the tab's own X does), so when the last goes Chrome
    closes that profile's window by itself. WhatsApp Web stays: the WhatsApp assistant reads through it (D204)."""
    every = obu.user_tabs(directory)
    tabs = [t for t in every if "web.whatsapp.com" not in str(t.get("url") or "")]
    closed = 0
    for tab in tabs:
        try:
            obu.cdp(directory, int(tab["id"]), "Page.close", timeout=5)
            closed += 1
        except (obu.Unavailable, KeyError, ValueError):  # gone already, or Chrome closed with the last one
            continue
    if CURRENT["profile"] == directory:
        CURRENT.update(profile=None, tab=None)
    if closed < len(tabs):
        raise RuntimeError(f"Closed {closed} of {len(tabs)} tabs in the {name} profile; the rest didn't close")
    kept = " WhatsApp stays open." if len(tabs) < len(every) else ""
    return f"Closed all {closed} tab{'s' if closed != 1 else ''} in the {name} profile.{kept}"


def on_site(url: str, site: str) -> bool:
    """Is this address the site itself (or its www./m. address)? F454: not music.youtube.com for youtube.com."""
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.").removeprefix("m.")
    return bool(site) and host == site.lower().removeprefix("www.")


def close_site_tabs(site: str) -> int:
    """F370: close every tab on this site in every connected Chrome profile ("close YouTube": the song's tab); how
    many. Never WhatsApp Web (the assistant reads through it, D204); a profile that doesn't answer is skipped."""
    if site == "web.whatsapp.com":
        return 0
    try:
        live = [str(row["directory"]) for row in obu.connected()]
    except obu.Unavailable:
        return 0
    closed = 0
    for directory in live:
        try:
            tabs = [t for t in obu.user_tabs(directory) if on_site(str(t.get("url") or ""), site)]
        except obu.Unavailable:
            continue
        for tab in tabs:
            try:  # Page.close, as the tab's own X does
                obu.cdp(directory, int(tab["id"]), "Page.close", timeout=5)
                closed += 1
            except (obu.Unavailable, KeyError, ValueError):  # gone already
                continue
            if CURRENT["profile"] == directory and CURRENT["tab"] == int(tab["id"]):  # Jarvis's own tab went too
                CURRENT.update(profile=None, tab=None)
    return closed


# ---------- browser setup (D245: the web UI's Browser setup buttons) ----------

SETUP_PAGES = {"store": obu.STORE_URL, "extensions": "chrome://extensions", "whatsapp": "https://web.whatsapp.com"}
SETUP_WORDS = {"store": "the Open Browser Use page", "extensions": "chrome://extensions", "whatsapp": "WhatsApp Web",
               "folder": "the WhatsApp extension's folder"}

# the same places and values setup.py --whatsapp writes (setup.py may not be imported: it runs before the libraries)
CHROME_HOSTS = Path.home() / ".config" / "google-chrome" / "NativeMessagingHosts"  # read by every Chrome profile
WHATSAPP_HOST_FILE = "com.jarvis.whatsapp.json"
WHATSAPP_EXTENSION = Path(__file__).resolve().parents[2] / "extension" / "jarvis-whatsapp"  # code, not user data
WHATSAPP_EXTENSION_ID = "gfnfolfpbeanjbanjgdkmhebmakfgfai"  # fixed by the "key" in the extension's manifest.json


def _setup(args: dict) -> str:
    """Open a window of one Chrome profile on a setup page: Open Browser Use's page in the Chrome Web Store,
    chrome://extensions (to load the WhatsApp extension) or WhatsApp Web (to sign in). Adding an extension is yours:
    Chrome asks."""
    # 1. only a real profile and a known page: never a guess, never an address from outside
    found = next((p for p in profiles.every() if p.browser == "chrome" and p.directory == args.get("profile")), None)
    if not found:
        yours = profiles.names(profiles.every())
        raise LookupError(f"There's no Chrome profile {args.get('profile')!r}. Yours: {yours}.")
    if args.get("page") == "folder":
        # F331: the extension's folder in the file manager, to drag onto chrome://extensions. The code lives in a
        # hidden folder (~/.local/share/jarvis) that Chrome's "Load unpacked" picker doesn't show, and on some
        # desktops that picker doesn't open at all; dragging the folder needs no picker
        # F424: a Mac has no xdg-open; its `open` shows a folder in Finder
        obu.LAUNCH(["open" if platform.system() == "macos" else "xdg-open", str(WHATSAPP_EXTENSION)])
        return f"Opened {SETUP_WORDS['folder']}. Drag it onto the chrome://extensions page in {found.name}."
    url = SETUP_PAGES.get(str(args.get("page") or "store"))
    if not url:
        raise ValueError("page must be store, extensions, whatsapp or folder")
    # 2. a plain window of that profile (Chrome itself, so it works before the extension is there)
    obu.launch(found.directory, urls=[url])
    return f"Opened {SETUP_WORDS[str(args.get('page') or 'store')]} in {found.name}."


def _whatsapp_host(args: dict) -> str:
    """F331: register the WhatsApp extension's host with Chrome, what `python setup.py --whatsapp` does, so the web
    UI's setup needs no terminal. Chrome then starts host.py for the Jarvis extension only (allowed_origins)."""
    CHROME_HOSTS.mkdir(parents=True, exist_ok=True)
    manifest = {"name": WHATSAPP_HOST_FILE.removesuffix(".json"),
                "description": "Jarvis WhatsApp assistant (pipes the extension to the Jarvis daemon)",
                "path": str(WHATSAPP_EXTENSION / "host.py"), "type": "stdio",
                "allowed_origins": [f"chrome-extension://{WHATSAPP_EXTENSION_ID}/"]}
    (CHROME_HOSTS / WHATSAPP_HOST_FILE).write_text(json.dumps(manifest, indent=2) + "\n")
    return "Chrome can talk to Jarvis's WhatsApp extension now."


def _whatsapp_host_snapshot(args: dict) -> str | None:
    """The host file as it was before (None = there was none), so undo can put it back."""
    file = CHROME_HOSTS / WHATSAPP_HOST_FILE
    return file.read_text() if file.is_file() else None


def _whatsapp_host_undo(args: dict, before: str | None) -> None:
    """Put the host file back as it was: removed when there was none."""
    file = CHROME_HOSTS / WHATSAPP_HOST_FILE
    if before is None:
        file.unlink(missing_ok=True)
    else:
        file.write_text(before)


# ---------- registration ----------

register(Spec(kind="browser.open", title="Open a web page", risk="change", run=_open, describe=_describe_open,
              verify=_opened, args={"url": "address, e.g. github.com", "query": "or: words to search Google for",
                                    "profile": "optional: Chrome profile name (default: browser.profile)",
                                    "workspace": "optional: move its Chrome window to this workspace (1-10)",
                                    "new_tab": "optional: true = a new tab even if one is on that site (F104)"},
              example={"url": "example.com"}))
register(Spec(kind="browser.read", title="Read the web page Jarvis opened", risk="read", run=_read,
              describe=lambda a: "read the page" + (" elements" if a.get("elements") else ""),
              args={"elements": "optional: true = numbered links, buttons and fields instead of text"}, example={}))
register(Spec(
    kind="browser.history", title="Look in the browsing history", risk="read", run=_history,
    describe=lambda a: f"look in the browsing history for \"{a['words']}\"" if a.get("words")
    else "look in the browsing history",
    args={"words": "optional: words of the title or address", "profile": "optional: Chrome profile"},
    example={"words": "jarvis usertest no such page"},
))

register(Spec(kind="browser.tabs", title="List open browser tabs", risk="read", run=_tabs,
              describe=lambda a: "list the browser tabs", args={"profile": "optional: only this profile"}, example={}))
register(Spec(kind="browser.profiles", title="List browser profiles", risk="read", run=_profiles,
              describe=lambda a: "list the browser profiles", example={}))
register(Spec(kind="browser.close", title="Close the tabs Jarvis opened (or every tab of a profile)", risk="change",
              run=_close, describe=lambda a: (f"close every tab in the {a.get('profile') or 'current'} profile"
                                              if a.get("all") else "close the browser tabs I opened"),
              args={"profile": "optional: only this profile",
                    "all": "optional: true = every tab of the profile, yours too (\"close my Work profile\")"},
              example={}))
register(Spec(kind="browser.setup", title="Open a Chrome profile's extension page (browser setup)", risk="change",
              run=_setup, describe=lambda a: f"open the {a.get('page') or 'store'} page in Chrome profile "
              f"{a.get('profile')}", args={"profile": "the profile's folder (Default, Profile 1 …)",
                                           "page": "store (Open Browser Use), extensions, whatsapp (WhatsApp Web) "
                                                   "or folder (the WhatsApp extension's folder, to drag in)"},
              example={"profile": "Default", "page": "store"}))
register(Spec(kind="browser.whatsapp_host", title="Let Chrome talk to Jarvis's WhatsApp extension", risk="change",
              run=_whatsapp_host, describe=lambda a: "register the WhatsApp extension's host with Chrome",
              verify=lambda a, result: (CHROME_HOSTS / WHATSAPP_HOST_FILE).is_file(),
              snapshot=_whatsapp_host_snapshot, undo=_whatsapp_host_undo, example={}))
