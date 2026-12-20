"""Acting on a page through Chrome DevTools (v1.21, used by screen share and the v1.22 agent).

    click(profile, tab, backend_id)          a real mouse click on the element (its middle, or a free part of it;
                                             a script click only if all of it is covered: a cookie banner, an overlay)
    type_into(profile, tab, backend_id, "hi")  focus the field and insert the text
    press(profile, tab, "Enter")             one key
    press_on(profile, tab, backend_id, "Enter")  focus the element, then press the key on it
    with OnTab(profile, tab): ...            act on a tab: yours is claimed for the step and given back

Why CDP Input events and not element.click(): a page script's click carries no user gesture, and Chrome only
lets a page start screen sharing (getDisplayMedia), open a file chooser or a popup from a real gesture. CDP's
Input.dispatchMouseEvent counts as one. Every function raises obu.Unavailable when the page can't be reached and
LookupError when the element is gone (the page changed: look again).
"""

from jarvis.browser import obu
from jarvis.browser import share as call_site

# keyboard facts, not a list of what may be pressed (D331): key name -> (key, code, Windows virtual key code) as
# Chrome expects them. A letter, digit or sign is worked out in key_event; any of them may carry modifiers.
KEYS = {
    "enter": ("Enter", "Enter", 13), "escape": ("Escape", "Escape", 27), "tab": ("Tab", "Tab", 9),
    "backspace": ("Backspace", "Backspace", 8), "delete": ("Delete", "Delete", 46), "space": (" ", "Space", 32),
    "arrowdown": ("ArrowDown", "ArrowDown", 40), "arrowup": ("ArrowUp", "ArrowUp", 38),
    "arrowleft": ("ArrowLeft", "ArrowLeft", 37), "arrowright": ("ArrowRight", "ArrowRight", 39),
    "home": ("Home", "Home", 36), "end": ("End", "End", 35), "pageup": ("PageUp", "PageUp", 33),
    "pagedown": ("PageDown", "PageDown", 34), **{f"f{n}": (f"F{n}", f"F{n}", 111 + n) for n in range(1, 13)},
}
KEY_ALIASES = {"esc": "escape", "return": "enter", "del": "delete", "up": "arrowup", "down": "arrowdown",
               "left": "arrowleft", "right": "arrowright", "page up": "pageup", "page down": "pagedown"}
MODIFIER_BITS = {"alt": 1, "option": 1, "ctrl": 2, "control": 2, "meta": 4, "cmd": 4, "command": 4, "shift": 8}


def key_event(combo: str) -> tuple[str, str, int, int]:
    """'Ctrl+A' -> ("a", "KeyA", 65, 2): the key, its code, its virtual key code and the modifier bits Chrome's
    Input.dispatchKeyEvent takes. Any named key, letter, digit or sign, with any modifiers. ValueError if unknown."""
    parts = [p.strip() for p in str(combo).split("+")] if combo.strip() != "+" else ["+"]
    *mods, key = [p for p in parts if p] or [""]
    bits = 0
    for mod in mods:
        if mod.lower() not in MODIFIER_BITS:
            raise ValueError(f"unknown modifier {mod!r} in {combo!r}")
        bits |= MODIFIER_BITS[mod.lower()]
    named = KEY_ALIASES.get(key.lower(), key.lower())
    if named in KEYS:
        return (*KEYS[named], bits)
    if len(key) == 1:  # a letter, digit or sign; "Ctrl+A" is the lower-case a with Ctrl, as a keyboard sends it
        letter = key.upper() if bits & 8 else key.lower()
        code = f"Key{key.upper()}" if key.isalpha() else f"Digit{key}" if key.isdigit() else ""
        return letter, code, ord(key.upper()), bits
    raise ValueError(f"unknown key {key!r}")


def aim_points(profile: str, tab: int, backend_id: int) -> list[tuple[float, float]]:
    """Where a click may land on the element, in viewport (CSS) pixels, after scrolling it into view: its middle
    first, then the middle of each quarter (a sticky bar or a badge often covers only part of a button).
    LookupError if it has no box."""
    obu.cdp(profile, tab, "DOM.getDocument", {"depth": 0})  # the DOM agent must know the document first
    try:
        obu.cdp(profile, tab, "DOM.scrollIntoViewIfNeeded", {"backendNodeId": backend_id})
        model = obu.cdp(profile, tab, "DOM.getBoxModel", {"backendNodeId": backend_id}).get("model") or {}
    except obu.Unavailable as error:
        raise LookupError(f"that element is gone from the page ({error})") from None
    quad = model.get("content") or model.get("border") or []
    if len(quad) < 8:
        raise LookupError("that element isn't drawn on the page (no size)")
    xs, ys = quad[0::2], quad[1::2]
    mx, my = sum(xs) / 4, sum(ys) / 4
    return [(mx, my)] + [((mx + x) / 2, (my + y) / 2) for x, y in zip(xs, ys, strict=True)]


def covered(profile: str, tab: int, backend_id: int, x: float, y: float) -> bool:
    """Would a click at (x, y) land on something other than the element (or a part of it / what holds it)?
    From Auren's "aim": a real click on a cookie banner or an overlay presses THAT, which could be anything.
    Unknown (the page can't say) counts as not covered, as before."""
    try:
        hit = obu.cdp(profile, tab, "DOM.getNodeForLocation", {"x": int(x), "y": int(y)}).get("backendNodeId")
        if not hit or hit == backend_id:
            return False
        target = obu.cdp(profile, tab, "DOM.resolveNode", {"backendNodeId": backend_id}).get("object") or {}
        other = obu.cdp(profile, tab, "DOM.resolveNode", {"backendNodeId": hit}).get("object") or {}
        if not target.get("objectId") or not other.get("objectId"):
            return False
        same = obu.cdp(profile, tab, "Runtime.callFunctionOn", {
            "objectId": target["objectId"], "arguments": [{"objectId": other["objectId"]}], "returnByValue": True,
            "functionDeclaration": "function (o) { return this === o || this.contains(o) || o.contains(this); }"})
        return (same.get("result") or {}).get("value") is False
    except obu.Unavailable:
        return False


def script_click(profile: str, tab: int, backend_id: int) -> None:
    """element.click() from the page itself: no user gesture, but it reaches the element even when it is covered
    or off-screen. The fallback when a real click can't land on it. LookupError if the element is gone."""
    try:
        node = obu.cdp(profile, tab, "DOM.resolveNode", {"backendNodeId": backend_id}).get("object") or {}
        if not node.get("objectId"):
            raise LookupError("that element is gone from the page")
        obu.cdp(profile, tab, "Runtime.callFunctionOn", {"objectId": node["objectId"], "returnByValue": True,
                                                         "functionDeclaration": "function () { this.click(); }"})
    except obu.Unavailable as error:
        raise LookupError(f"that element is gone from the page ({error})") from None


def hover_page(profile: str, tab: int) -> None:
    """Move Chrome's own pointer over the page, middle then near the bottom (the real pointer stays where it is).
    F160: Meet hides its bottom bar (Share screen, Leave call) while the mouse is still, most of all when someone
    presents; hidden, the bar is left out of the accessibility tree or the first click only shows it again."""
    size = obu.evaluate(profile, tab, "[innerWidth, innerHeight]", timeout=5)
    width, height = (int(size[0]), int(size[1])) if isinstance(size, list) and len(size) == 2 else (1280, 720)
    for x, y in ((width // 2, height // 2), (width // 2, max(height - 60, 0))):  # two moves: Meet wants motion
        obu.cdp(profile, tab, "Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "button": "none"})


def click(profile: str, tab: int, backend_id: int) -> tuple[float, float]:
    """A trusted left click on the element: its middle, or another part of it when something covers the middle;
    a script click only when every part is covered. Returns where it clicked.
    Never press whatever lies on top of it (Auren's aim), but keep the real gesture whenever any part is free:
    Meet's share button and file choosers do nothing on a script click."""
    points = aim_points(profile, tab, backend_id)
    free = next(((x, y) for x, y in points if not covered(profile, tab, backend_id, x, y)), None)
    if free is None:
        script_click(profile, tab, backend_id)
        return points[0]
    x, y = free
    for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
        obu.cdp(profile, tab, "Input.dispatchMouseEvent",
                {"type": kind, "x": x, "y": y, "button": "left" if kind != "mouseMoved" else "none",
                 "clickCount": 0 if kind == "mouseMoved" else 1})
    return x, y


SECRET_AUTOCOMPLETE = ("cc-", "one-time-code", "current-password", "new-password")


def secret_field(profile: str, tab: int, backend_id: int) -> bool:
    """Is this a password, card or one-time-code field? (Jarvis never types into those: browser.md §9.)"""
    node = obu.cdp(profile, tab, "DOM.describeNode", {"backendNodeId": backend_id}).get("node") or {}
    raw = node.get("attributes") or []
    attributes = {str(raw[i]).lower(): str(raw[i + 1]).lower() for i in range(0, len(raw) - 1, 2)}
    return attributes.get("type") == "password" or \
        any(hint in attributes.get("autocomplete", "") for hint in SECRET_AUTOCOMPLETE)


def type_into(profile: str, tab: int, backend_id: int, text: str) -> None:
    """Focus a field and insert text as if typed (one insertText: fast, and nothing is lost to autocomplete).
    Refuses password, card and code fields: Jarvis never types secrets."""
    if secret_field(profile, tab, backend_id):
        raise PermissionError("that is a password, card or code field: type it yourself")
    try:
        obu.cdp(profile, tab, "DOM.focus", {"backendNodeId": backend_id})
    except obu.Unavailable as error:
        raise LookupError(f"that field can't take text ({error})") from None
    obu.cdp(profile, tab, "Input.insertText", {"text": text})


def press(profile: str, tab: int, key: str) -> None:
    """Press and release one key or shortcut ("Enter", "Delete", "Ctrl+A", "Shift+Tab"): see key_event."""
    name, code, vk, bits = key_event(key)
    # a key that types something carries its text, unless Ctrl, Alt or Meta make it a shortcut
    text = "\r" if name == "Enter" else name if len(name) == 1 and not bits & 7 else ""
    for kind in ("keyDown", "keyUp"):
        params = {"type": kind, "key": name, "code": code, "windowsVirtualKeyCode": vk, "modifiers": bits}
        if kind == "keyDown" and text:
            # F498 (12-21, Wikipedia live): without unmodifiedText Chrome delivers Enter to the field but a form's
            # submit never fires, so a search box took the words and nothing happened
            params["text"] = params["unmodifiedText"] = text
        obu.cdp(profile, tab, "Input.dispatchKeyEvent", params)


def press_on(profile: str, tab: int, backend_id: int, key: str) -> None:
    """Focus the element and press a key on it (a real key event, so it counts as the user's gesture).
    F351: the keyboard way to press a button when a click on it did nothing."""
    try:
        obu.cdp(profile, tab, "DOM.focus", {"backendNodeId": backend_id})
    except obu.Unavailable as error:
        raise LookupError(f"that element can't take the keyboard ({error})") from None
    press(profile, tab, key)


# ---------- acting on your tab ----------

class OnTab:
    """`with OnTab(profile, tab):` lets Jarvis act on a tab: your tab is claimed and given back afterwards (its
    debugger detached); a tab Jarvis opened itself is used as it is (giving it back would close it).
    Shared by the site skills (actions/web_skills.py) and the call controls (actions/calls.py)."""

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
