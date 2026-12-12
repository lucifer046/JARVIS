"""Backend A: Open Browser Use (OBU), the bridge to your real, logged-in Chrome (browser.md §3, D16, v1.20).

How it works: the Open Browser Use extension (added once to your Chrome profiles) starts a native host
that listens on a Unix socket in /tmp/open-browser-use, one socket per profile with a Chrome window open.
Jarvis runs the `open-browser-use` command for each request (`--socket` = that profile's socket), so two
profiles are never mixed up (Kayra bug B1).

    connected()                          -> [{"directory": "Default", "displayName": "Personal", "socketPath": …}]
    tab = open_tab("Default", "https://example.com")
    evaluate("Default", tab, "document.title")       -> "Example Domain"
    cdp("Default", tab, "Accessibility.getFullAXTree") -> {"nodes": […]}
    close_tabs("Default", keep=[])                   # closes only the tabs Jarvis opened

Rules kept from Auren and Kayra: Jarvis works in tabs it opens itself (an OBU "session", grouped as "jarvis" in
Chrome); it never closes or reuses your tabs; a profile that isn't connected gets a window opened in it and
Jarvis waits for the extension; anything missing is said plainly ("unavailable"), never guessed.
Tests replace RUN, so they never start a program.
"""

import contextlib
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from jarvis.core import config, log, paths, platform

logger = log.get("browser")

SESSION = "jarvis"  # Jarvis's tab group in Chrome; tabs outside it are yours
CACHE_S = 2.0  # a scan of the connected profiles is reused this long (each scan starts a program)
CONNECT_WAIT_S = 25  # after opening a window in a profile, wait this long for its extension to connect
RECONNECT_WAIT_S = 3  # a host that dropped its socket often comes back with a new one within this long (Auren)
BROWSERS = {"chrome": "google-chrome-stable", "chromium": "chromium", "brave": "brave"}
# P3 part 4 (a Mac): Chrome reads no chrome-flags.conf there, so the flags Linux keeps in that file (F119: no
# debugger bar) are given when Jarvis starts Chrome itself. They count only when Chrome wasn't running yet.
MAC_FLAGS = ("--silent-debugger-extension-api",)
STORE_URL = "https://chromewebstore.google.com/detail/bgjoihaepiejlfjinojjfgokghnodnhd"
HOST = "com.ifuryst.open_browser_use.extension"  # Chrome's name for the program the extension starts (setup.py)


class Unavailable(Exception):
    """Browser control can't work right now; the message says why in plain words."""


class NotConnected(Unavailable):
    """The profile has no live extension connection (no window open, or the extension is reloading)."""


# ---------- running the command ----------

def _run(args: list[str], timeout: float) -> tuple[int, str, str]:
    """Run a program for real: (exit code, stdout, stderr). No shell, a timeout (AGENTS.md §5)."""
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    return result.returncode, result.stdout, result.stderr


def _launch(args: list[str]) -> None:
    """Start a browser window that outlives this request (no shell; Chrome is never waited for)."""
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)  # noqa: S603


RUN = _run  # tests swap these for fakes
LAUNCH = _launch


def binary() -> str:
    """The open-browser-use program: the browser.obu_path setting, setup.py's copy (~/.jarvis/bin, D221), or one on
    PATH."""
    for candidate in (str(config.get("browser.obu_path") or ""), str(paths.folder("bin") / "open-browser-use")):
        candidate = str(Path(candidate).expanduser()) if candidate else ""  # D201: the default starts with ~
        if candidate and Path(candidate).is_file():
            return candidate
    found = shutil.which("open-browser-use")
    if not found:
        raise Unavailable("Open Browser Use isn't installed (run: python setup.py)")
    return found


def command(args: list[str], timeout: float = 15.0) -> dict | list:
    """Run one open-browser-use command and return its JSON result. Raises Unavailable / NotConnected."""
    try:
        code, out, err = RUN([binary(), *args], timeout)
    except subprocess.TimeoutExpired:
        raise Unavailable(f"the browser didn't answer within {timeout:.0f} s") from None
    except OSError as error:
        raise Unavailable(f"Open Browser Use couldn't start ({error})") from None
    try:
        data = json.loads(out) if out.strip() else {}
    except json.JSONDecodeError:
        data = {}
    problem = data.get("error") if isinstance(data, dict) else None
    if code != 0 or problem:
        message = (problem.get("message") if isinstance(problem, dict) else problem) or err or out
        text = str(message).strip()[:300]
        # F419 (12-12): "browser: EOF": the extension's connection ended during the call (Chrome restarts its
        # background worker now and then). That is a lost connection too, so call() reconnects and tries once more
        if any(word in text.lower() for word in ("connect", "no active", "socket", "no such file")) \
                or text.upper() == "EOF" or text.lower().endswith(": eof"):
            raise NotConnected(text)
        raise Unavailable(f"browser: {text}")
    return data.get("result", data) if isinstance(data, dict) else data


# ---------- Chrome's link to the program ----------

def host_link() -> Path:
    """Chrome's link file for Open Browser Use (setup.py writes it): which program the extension may start. Chrome
    reads it from its own folder (core/paths.py hosts_dir(): ~/.config/google-chrome on Linux), for every profile."""
    return paths.hosts_dir("chrome") / f"{HOST}.json"


def link_problem() -> str:
    """Why Chrome can't start the program, in plain words, or "" when its link is fine (F363). With a broken link
    the extension never connects, in any profile, however long Jarvis waits."""
    file = host_link()
    if not file.is_file():
        return "Chrome isn't linked to Open Browser Use; run python setup.py"
    try:
        program = Path(json.loads(file.read_text(encoding="utf-8")).get("path") or "")
    except (OSError, ValueError, AttributeError):  # unreadable, not JSON, or JSON that isn't an object
        return "Chrome's link to Open Browser Use can't be read; run python setup.py"
    if not program.is_file():
        # F362: it named a test's folder in /tmp, emptied by the restart
        return "Chrome's link to Open Browser Use names a program that is gone; run python setup.py"
    if _temporary(program) and not _temporary(file):
        # F389 (12-12, a Mac): a test run wrote the real link, naming an empty file in its own folder; it existed,
        # so the doctor said "yes" while no profile could connect. A test's own link (also temporary) is fine
        return "Chrome's link to Open Browser Use names a program in a temporary folder; run python setup.py"
    return ""


def _temporary(path: Path) -> bool:
    """Is `path` in a temporary folder, emptied at restart (/tmp, or a Mac's /var/folders/…/T)?"""
    resolved = path.resolve()
    return any(resolved.is_relative_to(Path(folder).resolve()) for folder in (tempfile.gettempdir(), "/tmp"))


# ---------- which profiles are connected ----------

_SCAN: dict = {"at": 0.0, "rows": []}


def scan(fresh: bool = False) -> list[dict]:
    """Every Chrome profile that has the extension, with `connected` and `socketPath` for the live ones.
    (OBU 1.1 reads Chrome's own profile files for this; Chromium and Brave are listed by profiles.py.)"""
    if not fresh and time.monotonic() - _SCAN["at"] < CACHE_S:
        return _SCAN["rows"]
    rows = command(["profiles", "--json", "--connected"], timeout=10)
    _SCAN.update(at=time.monotonic(), rows=rows if isinstance(rows, list) else [])
    return _SCAN["rows"]


def connected() -> list[dict]:
    """The profiles whose extension is connected right now."""
    return [row for row in scan() if row.get("connected") and row.get("socketPath")]


def socket_of(directory: str) -> str:
    """The live socket of a profile ("Default", "Profile 1"); NotConnected if it has none."""
    for row in connected():
        if row.get("directory") == directory:
            return str(row["socketPath"])
    raise NotConnected(f"Chrome profile {directory!r} isn't connected")


# F93 (11-21): Chrome shows its "started debugging this browser" bar on EVERY tab while any tab of that profile has
# a debugger attached. So the turn is ended in every profile Jarvis sent a page command to since the last end, not
# only after some kinds of actions. These commands only read or end and never attach.
NO_ATTACH = {"turn-ended", "tabs", "user-tabs", "profiles", "ping", "info", "version", "name-session"}
USED: set[str] = set()  # profiles (folder names) that may have a debugger attached since the last end_turns()


def call(directory: str, args: list[str], timeout: float = 15.0) -> dict | list:
    """One command for one profile's extension, in Jarvis's own tab session.
    If the profile's socket is gone or dead (the extension reconnects now and then with a NEW socket), the scan is
    thrown away and re-read for up to RECONNECT_WAIT_S, then the command is tried once more (from Auren: F78, the
    "connected" flag was stale, so the first command failed). A profile that stays away raises NotConnected."""
    if args and args[0] not in NO_ATTACH:
        USED.add(directory)
    try:
        return command([*args, "--session-id", SESSION, "--socket", socket_of(directory)], timeout)
    except NotConnected:
        pass
    end = time.monotonic() + RECONNECT_WAIT_S
    while True:
        _SCAN["at"] = 0.0  # forget the cached scan: it names the dead socket
        if any(row.get("directory") == directory for row in connected()):
            break
        if time.monotonic() >= end:
            raise NotConnected(f"Chrome profile {directory!r} isn't connected")
        time.sleep(0.5)
    return command([*args, "--session-id", SESSION, "--socket", socket_of(directory)], timeout)


def launch(directory: str, browser: str = "chrome", urls: list[str] | tuple = ()) -> None:
    """Open a new window of that profile on the browser's own new-tab page (no address is given, so no extra
    tab: F155), or with `urls` as its tabs (v1.35: your work tabs, opened again). Chrome starts when it isn't
    running. Raises Unavailable when the browser isn't installed. On a Mac the program inside the app is started
    (platform.mac_browser), with MAC_FLAGS."""
    mac = platform.system() == "macos"
    program = platform.mac_browser(browser) if mac else shutil.which(BROWSERS.get(browser, browser))
    if not program:
        raise Unavailable(f"{browser} isn't installed")
    # F45: only the asked profile is ever launched; the addresses are plain arguments (no shell)
    LAUNCH([program, *(MAC_FLAGS if mac else ()), f"--profile-directory={directory}", *[str(u) for u in urls]])


def ensure(directory: str, browser: str = "chrome", wait_s: float = CONNECT_WAIT_S) -> None:
    """Make sure a profile is connected: if not, open a window in it and wait for its extension.
    Raises Unavailable with the reason (no extension in that profile, or it never connected)."""
    try:
        socket_of(directory)
        return
    except NotConnected:
        pass
    known = [row for row in scan(fresh=True) if row.get("directory") == directory]
    if not known:
        raise Unavailable(f"Open Browser Use isn't installed in that profile ({directory}); add it from "
                          f"{STORE_URL}")
    # F363: with Chrome's link broken the extension can't start in any profile: say why now, not after 25 s
    problem = link_problem() if browser == "chrome" else ""
    if problem:
        raise Unavailable(problem)
    asked = known[0].get("displayName") or directory
    logger.info("opening a %s window in profile %s (%s) so its extension connects", browser, directory, asked)
    launch(directory, browser)
    end = time.monotonic() + wait_s
    while time.monotonic() < end:
        time.sleep(0.5)
        rows = scan(fresh=True)
        if any(row.get("directory") == directory and row.get("connected") for row in rows):
            # F45 (11-21 09:42): Chrome may bring up another profile by itself (a running app or a restored
            # window there); the log says which one was asked, so "Personal and Work connected" is explained
            others = [f"{row.get('displayName') or row.get('directory')} ({row.get('directory')})" for row in rows
                      if row.get("connected") and row.get("directory") != directory]
            logger.info("%s (%s) connected as asked%s", asked, directory,
                        f"; Chrome also has {', '.join(others)} open" if others else "")
            return
    raise Unavailable(f"the extension in profile {directory} didn't connect within {wait_s:.0f} s")


# ---------- tabs and pages ----------

def open_tab(directory: str, url: str) -> int:
    """Open `url` in a new Jarvis tab of that profile; returns Chrome's tab id.
    F326: Chrome allows tab groups only in normal windows, and Open Browser Use may pick an installed web app's window
    (WhatsApp, say) for the new tab. So a normal window is brought in front first when one of those is in the way,
    and if Chrome still refuses the group, the tab is opened by Chrome itself and then taken into the Jarvis group."""
    with _normal_window_in_front(directory):
        try:
            return _open_tab(directory, url)
        except Unavailable as error:
            if isinstance(error, NotConnected) or "grouping is not supported" not in str(error).lower():
                raise
            logger.warning("Chrome refused the Jarvis tab group in %s (%s); opening the tab through Chrome",
                           directory, error)
            return _open_through_chrome(directory, url)


def _open_tab(directory: str, url: str) -> int:
    """open_tab's work: ask the extension for a new tab, with the F78, F94 and F118 recoveries."""
    call(directory, ["name-session", "--name", SESSION])
    before = [t.get("id") for t in session_tabs(directory)]
    every_before = {t.get("id") for t in _user_tabs_or_none(directory)}  # F118: the owner's tabs too
    for attempt in (1, 2):
        try:
            result = call(directory, ["open-tab", "--url", url], timeout=40)
            tab = ((result or {}).get("tab") or {}).get("id") if isinstance(result, dict) else None
            if not tab:
                raise Unavailable(f"Chrome didn't open a tab ({str(result)[:120]})")
            return int(tab)
        except Unavailable as error:
            no_tab = "tab id" in str(error) or "didn't open" in str(error)
            if no_tab and not isinstance(error, NotConnected) and (stray := _new_blank_tab(directory, every_before)):
                # F118 (11-22 01:51): createTab gave no id, but its about:blank tab exists outside the Jarvis
                # group, where F94's cleanup can't see it. Take that tab and load the page in it instead.
                call(directory, ["claim-tab", "--tab-id", str(stray)])
                navigate(directory, stray, url)
                return stray
            # F94 (11-21 12:51, 12:56): OBU makes an about:blank tab first; when createTab then failed or gave no
            # id, that empty tab stayed on screen. Close any Jarvis tab that wasn't there before this try.
            with contextlib.suppress(Unavailable):
                if not isinstance(error, NotConnected) and \
                        [t for t in session_tabs(directory) if t.get("id") not in before]:
                    close_tabs(directory, keep=before)
            # F78 (Auren saw it too): right after profiles are reopened the extension's createTab answers with no
            # tab id; one more try a moment later works. Anything else, and the second failure, is raised.
            if attempt == 2 or isinstance(error, NotConnected) or not no_tab:
                raise
            logger.info("Chrome gave no tab id for the new tab in %s; trying once more", directory)
            time.sleep(1)
    raise Unavailable("Chrome didn't open a tab")  # not reached; keeps the return type honest


# ---------- a normal Chrome window for new tabs (F326) ----------

# What Hyprland calls a normal Chrome window. An installed web app's window is "chrome-<site>__-<profile folder>"
# instead (the WhatsApp app is "chrome-web.whatsapp.com__-Default"), and Chrome refuses tab groups in those.
NORMAL_CLASSES = ("google-chrome", "chromium", "brave-browser")
FOCUS_WAIT_S = 1.5  # F326: Chrome needs this long to notice the new focus (0.6 s was not enough on the first try)
CHROME_TAB_WAIT_S = 5.0  # how long a tab opened through Chrome itself is looked for before giving up


def _hyprctl(args: list[str]) -> str:
    """Ask Hyprland something as JSON: hyprctl's output, or "" when there is no Hyprland (never raises).
    The browser layer may not import hands/ (layering), and hands.windows() hides Jarvis's own windows, so
    hyprctl is asked directly."""
    try:
        code, out, _ = _run(["hyprctl", "-j", *args], 3)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return out if code == 0 else ""


HYPRCTL = _hyprctl  # tests swap this for a fake


def _hypr(what: str) -> list | dict:
    """hyprctl clients / activewindow as parsed JSON; [] or {} when it can't be read."""
    try:
        return json.loads(HYPRCTL([what]) or "null") or ([] if what == "clients" else {})
    except json.JSONDecodeError:
        return [] if what == "clients" else {}


def _focus(address: str) -> None:
    """Focus one window by its Hyprland address (on another workspace, Hyprland switches to it)."""
    HYPRCTL(["dispatch", "focuswindow", f"address:{address}"])


@contextlib.contextmanager
def _normal_window_in_front(directory: str):
    """F326: while the block runs, a normal Chrome window is focused when an app window of that profile could be
    picked instead; afterwards the window you were in gets the focus back. Nothing happens when no such app window
    is open, or when you are already in a normal Chrome window, so there is no flash in the usual case.
    Open Browser Use puts a new tab in the focused window of the profile, or else the first one, and Chrome lists
    app windows there too, so a hidden WhatsApp window could be picked even though it was never in front."""
    clients, active = _hypr("clients"), _hypr("activewindow")
    suffix = "__-" + directory.replace(" ", "_")  # Chrome writes "Profile 1" as Profile_1 in a window's class
    apps = [c for c in clients if str(c.get("class", "")).startswith("chrome-")
            and str(c.get("class", "")).endswith(suffix)]
    back = ""
    if apps and active.get("class") not in NORMAL_CLASSES:
        # 1. the normal Chrome window used most recently (Hyprland counts focus from 0 = now)
        normal = sorted((c for c in clients if c.get("class") in NORMAL_CLASSES),
                        key=lambda c: c.get("focusHistoryID", 99))
        back = str(active.get("address") or "")
        if normal:
            _focus(str(normal[0]["address"]))
        else:  # 2. none open: a new window in that profile (it takes the focus by itself)
            with contextlib.suppress(Unavailable):
                launch(directory)
        time.sleep(FOCUS_WAIT_S)
        logger.info("a Chrome app window could take the new tab in %s; a normal window was put in front", directory)
    try:
        yield
    finally:
        if back:  # 3. back to where you were
            _focus(back)


def _open_through_chrome(directory: str, url: str) -> int:
    """F326's last resort: Chrome itself opens the address (it always uses a normal window of that profile), then
    the new tab is taken into the Jarvis group. Raises Unavailable, in words Jarvis can say, when that fails too."""
    before = {t.get("id") for t in _user_tabs_or_none(directory)}
    back = str(_hypr("activewindow").get("address") or "")
    launch(directory, urls=[url])
    end = time.monotonic() + CHROME_TAB_WAIT_S
    while time.monotonic() < end:
        time.sleep(0.5)
        new = [t for t in _user_tabs_or_none(directory)
               if t.get("id") not in before and str(t.get("url") or "") not in ("", "about:blank")]
        if new:
            tab = int(new[0]["id"])
            call(directory, ["claim-tab", "--tab-id", str(tab)])
            if back:
                _focus(back)  # Chrome came to the front to open it
            return tab
    raise Unavailable("Chrome couldn't open a tab for Jarvis. Please open a normal Chrome window and try again")


def _user_tabs_or_none(directory: str) -> list[dict]:
    """user_tabs, or [] when they can't be read (only used to spot a stray new tab; never fatal)."""
    try:
        return user_tabs(directory)
    except Unavailable:
        return []


def _new_blank_tab(directory: str, every_before: set) -> int | None:
    """An about:blank tab that appeared during this open_tab call (not one of the tabs seen before it), or None.
    Only such a tab is ever taken: the owner's own tabs, blank ones included, are never touched."""
    for tab in _user_tabs_or_none(directory):
        if tab.get("id") not in every_before and str(tab.get("url") or "") in ("about:blank", ""):
            return int(tab["id"])
    return None


def navigate(directory: str, tab: int, url: str) -> None:
    """Send a Jarvis tab to another address."""
    call(directory, ["navigate", "--tab-id", str(tab), "--url", url], timeout=40)


def session_tabs(directory: str) -> list[dict]:
    """The tabs Jarvis opened in that profile: [{id, title, url, active}]."""
    result = call(directory, ["tabs"])
    return result if isinstance(result, list) else []


def user_tabs(directory: str) -> list[dict]:
    """Every tab in that profile, most recently used first: [{id, title, url, lastOpened}] (read only)."""
    result = call(directory, ["call", "--method", "getUserTabs", "--params", json.dumps({"session_id": SESSION})])
    return result if isinstance(result, list) else []


def cdp(directory: str, tab: int, method: str, params: dict | None = None, timeout: float = 15.0) -> dict:
    """One Chrome DevTools Protocol command on a tab (Accessibility, Runtime, Page, Input)."""
    result = call(directory, ["cdp", "--tab-id", str(tab), "--method", method,
                              "--params", json.dumps(params or {})], timeout)
    return result if isinstance(result, dict) else {}


def evaluate(directory: str, tab: int, script: str, timeout: float = 15.0, gesture: bool = False):
    """Run a small script in the page and return its value (Runtime.evaluate, by value, promises awaited).
    gesture: run it as if the user had clicked (F334: Chrome blocks video.play() in a tab nobody touched)."""
    result = cdp(directory, tab, "Runtime.evaluate",
                 {"expression": script, "returnByValue": True, "awaitPromise": True,
                  **({"userGesture": True} if gesture else {})}, timeout)
    if result.get("exceptionDetails"):
        raise Unavailable("the page script failed: " + str(result["exceptionDetails"].get("text"))[:160])
    return (result.get("result") or {}).get("value")


def wait_ready(directory: str, tab: int, timeout: float = 15.0) -> bool:
    """Wait until the page has loaded (readyState complete), plus a moment for apps that draw afterwards."""
    end = time.monotonic() + timeout
    time.sleep(0.4)
    while time.monotonic() < end:
        try:
            if evaluate(directory, tab, "document.readyState", timeout=5) == "complete":
                time.sleep(0.6)  # Gmail, Sheets, WhatsApp draw their content after the load event (Auren)
                return True
        except Unavailable:
            pass
        time.sleep(0.4)
    return False


def front(directory: str, tab: int) -> None:
    """Bring a Jarvis tab to the front of its window: Chrome doesn't lay out background tabs, so their text
    reads as empty (Auren, Google Drive rows)."""
    try:
        if evaluate(directory, tab, "document.visibilityState", timeout=5) != "visible":
            cdp(directory, tab, "Page.bringToFront")
            time.sleep(0.5)
    except Unavailable:
        pass


def end_turn(directory: str) -> None:
    """Tell the extension Jarvis's turn is over: it detaches Chrome's debugger from Jarvis's tabs (the "Open Browser
    Use started debugging this browser" bar goes away; the next command attaches again by itself) and hides its drawn
    cursor in those tabs. Without it the bar and a cursor stayed on screen for good (owner's report 2026-11-21)."""
    call(directory, ["turn-ended"])


def end_turns() -> None:
    """end_turn() in every connected profile; a profile that can't be reached is skipped (nothing to clean there).
    Called after any turn that used Chrome, and at daemon start and stop (F93: a debugger left attached by an
    earlier run, a failed step or a rule action would keep the bar on every tab)."""
    USED.clear()
    try:
        rows = connected()
    except Unavailable:
        return
    for row in rows:
        try:
            end_turn(row["directory"])
        except Unavailable:
            pass


def close_tabs(directory: str, keep: list[int] | tuple = ()) -> None:
    """Close the tabs Jarvis opened in that profile, except `keep`. Your own tabs are never touched."""
    call(directory, ["finalize-tabs", "--keep", json.dumps([{"tabId": t, "status": "handoff"} for t in keep])])


# ---------- heartbeat ----------

def heartbeat(previous: set[str]) -> tuple[set[str], list[str]]:
    """One heartbeat (browser.md §3, Kayra B5): which profiles are connected now, and a log line for every
    change since `previous` ("Work connected", "Personal disconnected"). Unavailable OBU = nothing connected."""
    try:
        rows = scan(fresh=True)
    except Unavailable:
        rows = []
    names = {row.get("directory", ""): row.get("displayName") or row.get("directory", "") for row in rows}
    now = {row["directory"] for row in rows if row.get("connected") and row.get("directory")}
    # F45: the folder is named too ("Work (Profile 1)"), so a log line can't be read as the wrong profile
    changes = [f"{names.get(d, d)} ({d}) connected" for d in sorted(now - previous)]
    changes += [f"{names.get(d, d)} ({d}) disconnected" for d in sorted(previous - now)]
    return now, changes
