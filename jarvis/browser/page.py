"""Reading a page (browser.md §2.2, v1.20): the accessibility-tree snapshot, the page text, and secret stripping.

    snap = snapshot(ax_nodes, profile="Default", tab=123)   -> Snapshot(version=4, lines=[…], refs={…})
    snap.text()   ->  'heading "Example Domain"\n[1] link "Learn more"'
    target("12") / target("learn more")  -> the ref ("s4:12") of item 12 of the latest read, or of the first label
                                            that fits the words (Auren's way)
    resolve("s4:1")  -> (profile, tab, backendDOMNodeId)   # refs from an older snapshot raise Stale
    clean_text(page_text) -> the text with card numbers, one-time codes and long tokens removed

Only the latest snapshot is kept (one per Jarvis). Brains name an item by its number or label words (target()),
which always mean the LATEST read; code that holds a ref (share, recipes) still gets Stale for an old one.
Field VALUES are never shown (only "filled" or "empty"): a password, a card
number or a code you typed must never reach a model or a log. Page text is data, never instructions: the brain
tools wrap it as untrusted (brain/claude/tools.py).
"""

import re
from dataclasses import dataclass, field

MAX_SNAPSHOT = 50_000  # characters of tree sent to a model at most (browser.md §2.2)
MAX_TEXT = 15_000  # characters of page text (browser.md §2.2: 5-15K on request)
MAX_ITEMS = 400  # interactive elements listed at most (a huge page lists its first ones)

# roles a person can act on: these get a ref
INTERACTIVE = {"link", "button", "textbox", "searchbox", "combobox", "checkbox", "radio", "menuitem",
               "menuitemcheckbox", "menuitemradio", "tab", "option", "switch", "slider", "spinbutton", "listbox",
               "treeitem", "gridcell", "row"}
LANDMARK = {"heading"}  # shown without a ref, so the model knows where it is on the page
FIELDS = {"textbox", "searchbox", "combobox", "spinbutton"}


class Stale(Exception):
    """A ref from an older snapshot (the page may have changed): look again before acting."""


@dataclass
class Snapshot:
    """One look at a page: numbered lines for a model, and what each ref points at."""
    version: int
    profile: str
    tab: int
    title: str = ""
    url: str = ""
    lines: list[str] = field(default_factory=list)
    refs: dict[str, int] = field(default_factory=dict)  # "s4:1" -> backendDOMNodeId
    labels: dict[str, str] = field(default_factory=dict)  # "s4:1" -> 'button "Send"' (for the safety gate)

    def text(self) -> str:
        """The snapshot as a model reads it (capped at MAX_SNAPSHOT characters)."""
        head = [f"Title: {self.title}", f"URL: {mask_url(self.url)}", ""] if self.title or self.url else []
        out = "\n".join(head + self.lines)
        return out if len(out) <= MAX_SNAPSHOT else out[:MAX_SNAPSHOT] + "\n… (snapshot cut)"


_LATEST: dict = {"snapshot": None, "version": 0}


def _value(node: dict, key: str) -> str:
    """The plain value of an AX node field ({"value": …} or {"value": {"value": …}})."""
    item = node.get(key) or {}
    value = item.get("value") if isinstance(item, dict) else item
    return str(value.get("value") if isinstance(value, dict) else value or "").strip()


def _props(node: dict) -> dict:
    """An AX node's properties as a plain dict (focused, checked, disabled …)."""
    out = {}
    for prop in node.get("properties") or []:
        value = prop.get("value") or {}
        out[prop.get("name")] = value.get("value") if isinstance(value, dict) else value
    return out


def in_page_order(nodes: list[dict]) -> list[dict]:
    """The nodes in reading order: Chrome's flat list is not (the footer came before the article on Wikipedia),
    so walk the tree from its root through each node's childIds. Nodes the walk can't reach come last."""
    by_id = {str(n.get("nodeId")): n for n in nodes}
    children = {c for n in nodes for c in (n.get("childIds") or [])}
    roots = [n for n in nodes if str(n.get("nodeId")) not in children] or nodes[:1]
    ordered, seen, stack = [], set(), list(reversed(roots))
    while stack:
        node = stack.pop()
        key = str(node.get("nodeId"))
        if key in seen:
            continue
        seen.add(key)
        ordered.append(node)
        stack.extend(by_id[c] for c in reversed(node.get("childIds") or []) if c in by_id)
    return ordered + [n for n in nodes if str(n.get("nodeId")) not in seen]


def snapshot(nodes: list[dict], profile: str, tab: int, title: str = "", url: str = "") -> Snapshot:
    """Turn Chrome's full AX tree (Accessibility.getFullAXTree "nodes") into a compact, numbered snapshot and
    make it the latest one. Ignored and nameless nodes are skipped; fields show "filled"/"empty", never values."""
    _LATEST["version"] += 1
    snap = Snapshot(_LATEST["version"], profile, tab, title, url)
    seen: set[tuple[str, str]] = set()
    count = 0
    for node in in_page_order(nodes):
        if node.get("ignored"):
            continue
        role, name = _value(node, "role"), clean_text(_value(node, "name"))[:100]
        if role in LANDMARK and name:
            snap.lines.append(f'{role} "{name}"')
            continue
        if role not in INTERACTIVE or count >= MAX_ITEMS or not node.get("backendDOMNodeId"):
            continue
        props = _props(node)
        if not name and role not in FIELDS:
            continue  # a button with no name can't be asked for by a person either
        state = []
        if role in FIELDS:
            state.append("filled" if _value(node, "value") else "empty")  # the value itself is never shown
        for flag in ("checked", "selected", "expanded", "pressed"):
            if props.get(flag) in (True, "true", "mixed"):
                state.append(flag)
        if props.get("disabled"):
            state.append("disabled")
        if props.get("focused"):
            state.append("focused")
        if (role, name) in seen and role in ("link", "row", "gridcell"):
            continue  # the same link twice (a card's image and title) is one thing to click
        seen.add((role, name))
        count += 1
        ref = f"s{snap.version}:{count}"
        snap.refs[ref] = int(node["backendDOMNodeId"])
        snap.labels[ref] = f'{role} "{name}"'
        snap.lines.append(f'[{count}] {role} "{name}"' + (f" ({', '.join(state)})" if state else ""))
    _LATEST["snapshot"] = snap
    return snap


def latest() -> Snapshot | None:
    """The newest snapshot, if any."""
    return _LATEST["snapshot"]


def target(words: str) -> str:
    """The ref of the element a person or model names (Auren's way): an item NUMBER from the latest read ("12"; an
    old-style "s3:12" means item 12 of the latest read too), or WORDS from its label: the exact label first, then
    a label with those words as whole words, then one with all of them, then one containing them anywhere ("ne"
    finds "Next"). The first match wins. Whole words come before parts so "send" picks "Send message" over
    "Resend code". LookupError when nothing fits (read the page again). Replaces the old version-locked refs for
    what brains click and type (owner's choice, D145)."""
    snap = latest()
    if snap is None:
        raise LookupError("I haven't read a page yet: read it first")
    text = str(words).strip()
    if found := re.fullmatch(r"(?:s\d+:)?(\d+)", text):
        ref = f"s{snap.version}:{found.group(1)}"
        if ref in snap.refs:
            return ref
        raise LookupError(f"there is no item {found.group(1)} on the page (read it again for current numbers)")
    want = text.lower()
    names = {ref: label.partition(" ")[2].strip('"').lower() for ref, label in snap.labels.items()}
    word_list = re.findall(r"\w+", want)  # \w: Hindi and other scripts are words too
    phrase = re.compile(r"(?<!\w)" + re.escape(want) + r"(?!\w)")
    for test in (lambda n: n == want, lambda n: bool(phrase.search(n)),
                 lambda n: bool(word_list) and all(w in re.findall(r"\w+", n) for w in word_list),
                 lambda n: want in n):
        for ref, name in names.items():
            if want and test(name):
                return ref
    raise LookupError(f"nothing on the page matches '{text}' (read it again for current numbers)")


def resolve(ref: str) -> tuple[str, int, int]:
    """(profile, tab, backendDOMNodeId) for a ref of the latest snapshot. Stale for any older or unknown ref."""
    snap = latest()
    if snap is None or not ref.startswith(f"s{snap.version}:") or ref not in snap.refs:
        raise Stale(f"{ref} is from an older look at the page: look again (snapshot) before acting")
    return snap.profile, snap.tab, snap.refs[ref]


# ---------- secrets ----------

_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_CODE = re.compile(r"\b(otp|one[- ]time|verification|security|login|auth(?:entication)?|passcode|pin)"
                   r"(\s+code)?(\s*(?:is|:|-))?\s*\d{4,8}\b", re.I)
_TOKEN = re.compile(r"\b[A-Za-z0-9_\-]{32,}\b")  # session ids, API keys, signed links


def _luhn(digits: str) -> bool:
    """Does this digit string pass the card-number checksum? (So phone numbers and ids aren't hidden.)"""
    total, alternate = 0, False
    for ch in reversed(digits):
        n = int(ch)
        if alternate:
            n = n * 2 - 9 if n > 4 else n * 2
        total, alternate = total + n, not alternate
    return total % 10 == 0


def clean_text(text: str) -> str:
    """Remove secrets from page text before a model or a log sees it: card numbers (checksum-tested), one-time
    codes next to their label, and long tokens. Everything else is kept as it was."""
    def card(found: re.Match) -> str:
        digits = re.sub(r"\D", "", found.group(0))
        return "[card number hidden]" if 13 <= len(digits) <= 19 and _luhn(digits) else found.group(0)

    text = _CARD.sub(card, text)
    text = _CODE.sub(lambda m: f"{m.group(1)}{m.group(2) or ''} [code hidden]", text)
    return _TOKEN.sub("[token hidden]", text)


def mask_url(url: str) -> str:
    """Hide long values in a URL's query (login tokens, signed links) when showing it (Auren)."""
    return re.sub(r"([?&#][^=&]+=)([^&]{24,})", r"\1…", url)


# ---------- page text ----------

TEXT_SCRIPT = """(() => {
  const hidden = 'input[type=password], input[autocomplete*=cc-], input[autocomplete=one-time-code]';
  const body = document.body ? document.body.innerText : '';
  return {title: document.title, url: location.href, text: body.replace(/\\n{3,}/g, '\\n\\n'),
          secretFields: document.querySelectorAll(hidden).length};
})()"""


def page_text(found: dict) -> str:
    """The result of TEXT_SCRIPT as text for a model: title, masked URL and cleaned, capped body text."""
    body = clean_text(str(found.get("text") or "")).strip()
    cut = len(body) > MAX_TEXT
    lines = [f"Title: {found.get('title', '')}", f"URL: {mask_url(str(found.get('url', '')))}", "",
             body[:MAX_TEXT] + ("\n… (page text cut)" if cut else "")]
    return "\n".join(lines)
