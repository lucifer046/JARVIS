"""Screen share, the browser side (screen-share.md, D28, v1.21): the call tab, its share and stop buttons, the
picker request and its ack, and the portal setup. The state machine that uses these is actions/share.py.

    call_tabs()                      -> [("Default", 123, "https://meet.google.com/abc-defg-hij", "meet")]
    request_monitor("DP-1") / request_window(address, cls, title)   the one-shot request for the picker helper
    ack(request_id)                  -> {"result": "answered" | "fell-through", "reason": …} or None
    picker_status()                  -> "installed" | "not-installed" | "no-portal"
    setup() / remove()               point xdph at Jarvis's helper (backed up) / put the old picker back

The helper (extension/jarvis-share-picker) answers the portal itself, so no picker window and no blind Enter
(Kayra's H1/H2). A Mac (P3 part 4) has no portal and no way for Jarvis to answer Chrome's "choose what to share"
dialog: picker_status() says "you-pick" there, Jarvis presses the call's Share button and you choose.
Labels are an accelerator: the buttons are found in the accessibility tree by their name.
"""

import json
import os
import re
import secrets
import shutil
import subprocess
import time
from pathlib import Path

from jarvis.browser import obu
from jarvis.core import paths, platform

HELPER = Path(__file__).resolve().parents[2] / "extension" / "jarvis-share-picker" / "jarvis-share-picker"
XDPH_KEY = "custom_picker_binary"
# call sites: url pattern -> site name (Meet first; the others share the same pipeline, screen-share.md §5)
SITES = {"meet": r"https://meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}", "zoom": r"https://[\w.]*zoom\.us/wc/",
         "teams": r"https://teams\.(?:microsoft|live)\.com/", "discord": r"https://discord\.com/channels/"}
# accessible names of the controls, any site (label tables are the fast path, not the only one)
SHARE_BUTTON = re.compile(r"^(share screen|present now|share|share content|share your screen|screen share)$|"
                          r"^(share screen|present)\b", re.I)
STOP_BUTTON = re.compile(r"^(stop presenting|stop sharing|stop share|stop screen ?share)", re.I)
PRESENTING = re.compile(r"\b(you are presenting|you're presenting|stop presenting|stop sharing|"
                        r"you are sharing|you're sharing)\b", re.I)
# Older Meet shows a menu after "Present now": pick the item for the surface
MENU_ITEMS = {"screen": r"(your )?entire screen", "window": r"a window", "tab": r"a tab"}
# F157 (11-24 22:54): after a restart Chrome restored the Meet tab on its "Ready to join?" page, so there was no share
# button; Jarvis only said "are you in the call?" and logged nothing about what the page showed
LOBBY_BUTTON = re.compile(r"^(join now|ask to join|rejoin|switch here|join)$", re.I)


def no_button_reason(labels: dict[str, str]) -> tuple[str, str]:
    """When the call page has no share button: (what to tell the owner, what to write in the share trace).
    labels: page.Snapshot.labels ('button "Join now"' …). The join screen gets its own plain answer; otherwise
    the trace lists the buttons seen, so the next failure shows what Meet drew instead. The call's own controls
    come last in page order (F160, 23:03: the first 12 were all video tiles), so the last ones are always kept."""
    buttons = [name.strip('"') for role, _, name in (label.partition(" ") for label in labels.values())
               if role == "button"]
    if any(LOBBY_BUTTON.match(name) for name in buttons):
        return ("You're not in the call yet: the Meet page is waiting for you to join. Say \"join the meet\", "
                "then ask me to share again.", "the page is the call's join screen (not in the call yet)")
    shown = buttons if len(buttons) <= 24 else [*buttons[:4], "…", *buttons[-20:]]
    return ("I can't find the share button on the call page (are you in the call?)",
            f"no share button in the page; {len(buttons)} buttons seen: {', '.join(shown) or 'none'}")


# ---------- the call tab ----------

def call_tabs() -> list[tuple[str, int, str, str]]:
    """Every open call tab in the connected profiles: (profile folder, tab id, url, site)."""
    found = []
    for row in obu.connected():
        for tab in obu.user_tabs(row["directory"]):
            url = str(tab.get("url") or "")
            for site, pattern in SITES.items():
                if re.match(pattern, url):
                    found.append((row["directory"], int(tab["id"]), url, site))
    return found


def claim(profile: str, tab: int) -> None:
    """Let Jarvis act on your tab (OBU groups it under "jarvis" until it is released). Every claim of an owner's
    tab (share, page clicks, the browser agent) comes through here."""
    # F158 (11-24 23:05): a claim before Jarvis had opened a tab itself made a group titled "Task - OBU" (the
    # extension's default); the session is named first, as open_tab does
    obu.call(profile, ["name-session", "--name", obu.SESSION])
    obu.call(profile, ["claim-tab", "--tab-id", str(tab)])


def release(profile: str, tab: int) -> None:
    """Give the call tab back (ungrouped, never closed) and detach Chrome's debugger, so its "is debugging this
    browser" bar disappears (it would be visible in the share, D60). Jarvis's other tabs stay open.
    The turn is ended FIRST, while the tab is still Jarvis's: only then does the extension hide its drawn cursor in
    it (finalize-tabs detaches but leaves the cursor painted on the page: it stayed on the owner's Meet, 11-21)."""
    try:
        obu.end_turn(profile)
    except obu.Unavailable:
        pass  # giving the tab back matters more than the cursor
    others = [t["id"] for t in obu.session_tabs(profile) if t.get("id") != tab]
    obu.close_tabs(profile, keep=others)


def hook_script(surface: str, audio: bool) -> str:
    """A page script that makes the next getDisplayMedia ask Chrome for this surface (and sound): Chrome then
    preselects it. Run in the page itself (Runtime.evaluate is the main world). Safe to run twice."""
    display = {"screen": "monitor", "window": "window", "tab": "browser"}[surface]
    return ("(() => { const md = navigator.mediaDevices; if (!md || !md.getDisplayMedia) return false;"
            " if (!md.__jarvisOriginal) md.__jarvisOriginal = md.getDisplayMedia.bind(md);"
            f" window.__jarvisShare = {{surface: '{display}', audio: {'true' if audio else 'false'}}};"
            " md.getDisplayMedia = (asked = {}) => { const want = window.__jarvisShare || {};"
            "  const video = Object.assign({}, typeof asked.video === 'object' ? asked.video : {},"
            "    want.surface ? {displaySurface: want.surface} : {});"
            "  const options = Object.assign({}, asked, {video, selfBrowserSurface: 'exclude',"
            "    surfaceSwitching: 'include', monitorTypeSurfaces: 'include'},"
            "    want.audio ? {audio: true, systemAudio: 'include'} : {});"
            "  return md.__jarvisOriginal(options); };"
            " return true; })()")


# ---------- the picker request and ack ----------

def runtime_dir() -> Path:
    """$XDG_RUNTIME_DIR/jarvis (the helper uses the same folder)."""
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/jarvis-{os.getuid()}"
    return Path(base) / "jarvis"


REQUEST_USES = 3  # Chrome asks the portal twice for one share (preview + stream, 11-21); one spare. Withdrawn
#   when the attempt ends either way


def _write_request(payload: dict) -> str:
    """Write the request for this attempt (0600, atomic; it answers up to REQUEST_USES portal requests) and return
    its id."""
    folder = runtime_dir()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    request_id = secrets.token_hex(6)
    (folder / "share-ack.json").unlink(missing_ok=True)  # an old ack must never be read as this one's
    part = folder / "share-request.json.part"
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump({**payload, "id": request_id, "created": time.time(), "uses": REQUEST_USES}, handle)
    os.replace(part, folder / "share-request.json")
    return request_id


def request_monitor(name: str) -> str:
    """Ask the helper to answer this attempt's portal requests with this monitor."""
    return _write_request({"kind": "monitor", "name": name})


def request_window(address: str, cls: str, title: str) -> str:
    """Ask the helper to answer this attempt's portal requests with this window (by Hyprland address first)."""
    return _write_request({"kind": "window", "address": address, "class": cls, "title": title})


def withdraw() -> None:
    """Remove the attempt's request (it ended, either way), so a later manual share is never answered by it."""
    (runtime_dir() / "share-request.json").unlink(missing_ok=True)


def ack(request_id: str) -> dict | None:
    """The helper's answer to this request, once it has run; None before (or for another request)."""
    try:
        data = json.loads((runtime_dir() / "share-ack.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if data.get("id") == request_id else None


# ---------- the portal setup (asked, reversible) ----------

def xdph_file() -> Path:
    """~/.config/hypr/xdph.conf."""
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "hypr" / "xdph.conf"


_LINE = re.compile(r"^(\s*" + XDPH_KEY + r"\s*=\s*)(.*?)\s*$", re.M)


def configured_picker() -> str:
    """The picker xdph.conf names now, or ''."""
    try:
        found = _LINE.search(xdph_file().read_text(encoding="utf-8"))
    except OSError:
        return ""
    return found.group(2).strip() if found else ""


def picker_status() -> str:
    """"installed" (xdph points at Jarvis's helper), "not-installed", "no-portal", or "you-pick" on a Mac (you
    choose in Chrome's own dialog; nothing to set up)."""
    if platform.system() == "macos":
        return "you-pick"
    current = configured_picker()
    if current and os.path.realpath(current.split()[0]) == os.path.realpath(HELPER):
        return "installed"
    if not Path("/usr/lib/xdg-desktop-portal-hyprland").exists() and not shutil.which("xdg-desktop-portal-hyprland"):
        return "no-portal"
    return "not-installed"


MAC_SETUP = "A Mac needs no share setup: I press Share in the call and you choose what to share in Chrome's dialog."


def setup() -> str:
    """Point xdph at Jarvis's helper. The old picker is recorded (the helper falls back to it, remove() puts it
    back) and xdph.conf is backed up first. Applies after the portal restarts (restart_portal)."""
    if picker_status() == "you-pick":
        return MAC_SETUP
    if picker_status() == "installed":
        return "Jarvis's share picker is already set."
    file = xdph_file()
    text = file.read_text(encoding="utf-8") if file.exists() else ""
    previous = configured_picker()
    paths.write_text_atomic(paths.folder("config") / "share-picker-fallback", (previous or "") + "\n")
    if text:
        shutil.copy2(file, file.with_name(file.name + ".jarvis-backup"))
    line = f"{XDPH_KEY} = {HELPER}"
    if _LINE.search(text):
        text = _LINE.sub(lambda m: m.group(1) + str(HELPER), text, count=1)
    elif re.search(r"^\s*screencopy\s*\{", text, re.M):
        text = re.sub(r"^(\s*screencopy\s*\{[^\n]*\n)", lambda m: m.group(1) + f"    {line}\n", text, count=1,
                      flags=re.M)
    else:
        text = (text.rstrip("\n") + "\n\n" if text else "") + f"screencopy {{\n    {line}\n}}\n"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    return "Jarvis's share picker is set" + (f" (it falls back to {previous})" if previous else "") + "."


def remove() -> str:
    """Put back the picker that was configured before (or remove the line)."""
    if picker_status() == "you-pick":
        return MAC_SETUP
    if picker_status() != "installed":
        return "Jarvis's share picker is not set."
    record = paths.folder("config") / "share-picker-fallback"
    previous = record.read_text(encoding="utf-8").strip() if record.exists() else ""
    file = xdph_file()
    text = file.read_text(encoding="utf-8")
    text = _LINE.sub(lambda m: m.group(1) + previous, text, count=1) if previous else _LINE.sub("", text, count=1)
    file.write_text(text, encoding="utf-8")
    return "Jarvis's share picker is removed" + (f"; {previous} is back." if previous else ".")


def restart_portal() -> bool:
    """Restart xdg-desktop-portal-hyprland (a user service) so it reads xdph.conf again. A Mac has none: True."""
    if platform.system() == "macos":
        return True
    try:
        return subprocess.run(["systemctl", "--user", "restart", "xdg-desktop-portal-hyprland.service"],
                              capture_output=True, timeout=10, check=False).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def precheck() -> list[str]:
    """H8 (screen-share.md §10): portal, environment and Chrome flags that no macro can fix. Problems, in words.
    A Mac has none of these (Chrome asks for the Screen Recording permission itself the first time)."""
    problems = []
    if platform.system() == "macos":
        return problems
    if picker_status() == "no-portal":
        problems.append("xdg-desktop-portal-hyprland isn't installed (no screen sharing on Hyprland without it)")
    try:
        env = subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True, text=True,
                             timeout=5, check=False).stdout
        for name in ("XDG_CURRENT_DESKTOP", "WAYLAND_DISPLAY"):
            if f"{name}=" not in env:
                problems.append(f"{name} isn't in the systemd user session (the portal can't find Hyprland)")
    except (OSError, subprocess.TimeoutExpired):
        pass
    flags = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "chrome-flags.conf"
    text = flags.read_text(encoding="utf-8") if flags.exists() else ""
    if "ozone-platform=wayland" not in text and "ozone-platform-hint=wayland" not in text:
        problems.append("Chrome may run under Xwayland (no --ozone-platform=wayland in chrome-flags.conf)")
    if "WebRTCPipeWireCapturer" not in text:
        problems.append("Chrome's PipeWire capture isn't switched on (WebRTCPipeWireCapturer in chrome-flags.conf)")
    return problems
