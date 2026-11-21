"""L3, looking at the page (browser.md §2.2, v1.22): a screenshot of the tab with numbered boxes on what can be
clicked, and clicks by box number or by point.

    shot = look(profile, tab)    -> Look(image=JPEG bytes, legend=['[1] button "Send"', …], width, height)
    click_mark(profile, tab, 3)  -> clicks box 3 (a trusted click, browser/act.py)
    label_at(profile, tab, x, y) -> the words of what is under a point (for the safety gate)

The boxes are drawn INTO the page for the moment of the screenshot and removed straight after (no image library
needed; numbered boxes, not a dense grid: the cited paper dropped grids). The image is in page (CSS) pixels, so a
point read off it is a point to click. Only the visible part of the tab is shot.
"""

import base64
import os
import secrets
from dataclasses import dataclass, field

from jarvis.browser import obu
from jarvis.browser.page import clean_text  # the boxes' words get the same secret stripping as page text

MAX_MARKS = 60  # boxes drawn at most (more make the picture unreadable)
JPEG_QUALITY = 60  # small enough for a model, sharp enough to read buttons

MARK_SCRIPT = """(() => {
  document.querySelectorAll('[data-jarvis-mark-box]').forEach(e => e.remove());
  document.querySelectorAll('[data-jarvis-mark]').forEach(e => e.removeAttribute('data-jarvis-mark'));
  const sel = 'a[href], button, [role=button], [role=link], [role=tab], [role=menuitem], [role=option], '
            + '[role=checkbox], [role=radio], [role=switch], input, select, textarea, summary, [onclick], '
            + '[contenteditable=true]';
  const W = innerWidth, H = innerHeight, marks = [];
  for (const el of document.querySelectorAll(sel)) {
    if (marks.length >= __MAX__) break;
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    if (r.width < 4 || r.height < 4 || r.bottom < 0 || r.right < 0 || r.top > H || r.left > W) continue;
    if (s.visibility === 'hidden' || s.display === 'none' || s.opacity === '0') continue;
    const hit = document.elementFromPoint(Math.min(W - 1, Math.max(0, r.left + r.width / 2)),
                                          Math.min(H - 1, Math.max(0, r.top + r.height / 2)));
    if (hit && hit !== el && !el.contains(hit) && !hit.contains(el)) continue;  // covered by something else
    const text = (el.getAttribute('aria-label') || el.innerText || el.value || el.getAttribute('placeholder')
                  || el.getAttribute('title') || el.getAttribute('alt') || '')
                 .trim().replace(/\\s+/g, ' ').slice(0, 60);
    const type = el.getAttribute('type') || '';
    const role = el.getAttribute('role') || el.tagName.toLowerCase() + (type ? ':' + type : '');
    const n = marks.length + 1;
    el.setAttribute('data-jarvis-mark', String(n));
    const box = document.createElement('div');
    box.setAttribute('data-jarvis-mark-box', '');
    box.style.cssText = `position:fixed;left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px;`
      + 'border:2px solid #e8590c;z-index:2147483647;pointer-events:none;box-sizing:border-box;';
    const tag = document.createElement('span');
    tag.textContent = String(n);
    tag.style.cssText = 'position:absolute;left:-2px;top:-14px;background:#e8590c;color:#fff;font:bold 11px sans-serif;'
      + 'padding:0 3px;line-height:13px;';
    box.appendChild(tag);
    document.documentElement.appendChild(box);
    marks.push({n, role, text: type === 'password' ? '(password field)' : text,
                x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2)});
  }
  return {marks, width: W, height: H, ratio: devicePixelRatio || 1};
})()""".replace("__MAX__", str(MAX_MARKS))

UNMARK_SCRIPT = "document.querySelectorAll('[data-jarvis-mark-box]').forEach(e => e.remove()); true"


@dataclass
class Look:
    """One annotated screenshot: the picture, what each number is, and the page size in CSS pixels."""
    image: bytes
    width: int
    height: int
    marks: list[dict] = field(default_factory=list)

    def legend(self) -> str:
        """'[3] button "Send" at (412, 230)' per box, for the model (and for the safety gate's labels)."""
        return "\n".join(f'[{m["n"]}] {m["role"]} "{m["text"]}" at ({m["x"]}, {m["y"]})' for m in self.marks)


def look(profile: str, tab: int) -> Look:
    """Mark the clickable things in view, take a JPEG of the visible tab in CSS pixels, then remove the marks."""
    obu.front(profile, tab)
    found = obu.evaluate(profile, tab, MARK_SCRIPT) or {}
    try:
        width, height = int(found.get("width") or 1280), int(found.get("height") or 800)
        shot = obu.cdp(profile, tab, "Page.captureScreenshot", {
            "format": "jpeg", "quality": JPEG_QUALITY, "captureBeyondViewport": False,
            # scale 1/ratio: one image pixel = one CSS pixel, so a point on the picture is a point to click
            "clip": {"x": 0, "y": 0, "width": width, "height": height, "scale": 1 / float(found.get("ratio") or 1)}},
            timeout=20)
    finally:
        obu.evaluate(profile, tab, UNMARK_SCRIPT)  # the boxes must never stay on the owner's page
    data = shot.get("data")
    if not data:
        raise obu.Unavailable("Chrome gave no screenshot of the page")
    return Look(base64.b64decode(data), width, height, list(found.get("marks") or []))


def point_of_mark(profile: str, tab: int, number: int) -> tuple[float, float]:
    """The middle of box `number` from the last look, after scrolling it into view. LookupError if it's gone."""
    script = (f"(() => {{ const el = document.querySelector('[data-jarvis-mark=\"{int(number)}\"]');"
              " if (!el) return null; el.scrollIntoView({block: 'center', inline: 'center'});"
              " const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    found = obu.evaluate(profile, tab, script)
    if not found:
        raise LookupError(f"box {number} is gone from the page: look again")
    return float(found[0]), float(found[1])


def click_point(profile: str, tab: int, x: float, y: float) -> None:
    """A trusted left click at a page point (CSS pixels)."""
    for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
        obu.cdp(profile, tab, "Input.dispatchMouseEvent",
                {"type": kind, "x": x, "y": y, "button": "left" if kind != "mouseMoved" else "none",
                 "clickCount": 0 if kind == "mouseMoved" else 1})


def label_at(profile: str, tab: int, x: float, y: float) -> str:
    """The words of the clickable thing under a point ('' if none): what a click there would press."""
    script = (f"(() => {{ let el = document.elementFromPoint({float(x)}, {float(y)});"
              " while (el && !el.matches('a, button, [role=button], [role=link], input, [onclick], summary')) "
              "el = el.parentElement;"
              " return el ? (el.getAttribute('aria-label') || el.innerText || el.value || '').trim().slice(0, 60) : '';"
              " })()")
    return str(obu.evaluate(profile, tab, script) or "")


def fingerprint(profile: str, tab: int) -> str:
    """A cheap summary of the page state (address, title, amount of text, focused field) to tell whether an
    action changed anything (the progress detector, browser.md §2.1 rule 3)."""
    script = ("JSON.stringify([location.href, document.title, (document.body ? document.body.innerText.length : 0),"
              " document.activeElement ? document.activeElement.tagName : '',"
              " document.querySelectorAll('[aria-expanded=true], dialog[open], [role=dialog]').length])")
    return str(obu.evaluate(profile, tab, script, timeout=5) or "")


YOUTUBE_RESULTS = """(() => {
  const seen = new Set(), out = [];
  const links = document.querySelectorAll('ytd-video-renderer a#video-title, '
    + 'yt-lockup-view-model:not(:has([href*="start_radio"])) a.yt-lockup-metadata-view-model__title');
  links.forEach(a => {
    const id = (a.href.match(/[?&]v=([^&]+)/) || [])[1];
    const r = a.getBoundingClientRect();
    if (!id || seen.has(id) || r.width < 2 || r.height < 2) return;
    seen.add(id);
    out.push({text: (a.innerText || a.title || '').trim().replace(/\\s+/g, ' ').slice(0, 90),
              href: 'https://www.youtube.com/watch?v=' + id});
  });
  return out.slice(0, 20);
})()"""  # live 2026-11-21: the generic list counted the first song's "Mix" playlist as result 2


def results(profile: str, tab: int) -> list[dict]:
    """The page's result links in order (search results, lists of articles): [{text, href}]. Fast path for
    "open the first result" (browser.md §2.1 rule 7); empty when the page has no recognisable results.
    YouTube's results page has its own list: real videos by video id, so a Mix of the same song, Shorts and ads
    are never "the second result"."""
    url = str(obu.evaluate(profile, tab, "location.href") or "")
    if "youtube.com/results" in url:
        found = obu.evaluate(profile, tab, YOUTUBE_RESULTS)
        if isinstance(found, list) and found:
            return found
    script = """(() => {
      const seen = new Set(), out = [];
      const add = (a, text) => { if (!a || !a.href || seen.has(a.href) || a.href.startsWith('javascript:')) return;
        const r = a.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return;
        seen.add(a.href); out.push({text: (text || a.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 90),
                                    href: a.href}); };
      // search engines and most lists: a heading inside (or around) a link
      document.querySelectorAll('main a h3, #search a h3, a h2, a h3').forEach(h => add(h.closest('a'), h.innerText));
      if (out.length < 2) document.querySelectorAll('h2 a, h3 a').forEach(a => add(a));
      if (out.length < 2) document.querySelectorAll('main a[href], [role=main] a[href]').forEach(a => {
        if ((a.innerText || '').trim().length > 25) add(a); });
      return out.slice(0, 20);
    })()"""
    found = obu.evaluate(profile, tab, script)
    if isinstance(found, list) and found:
        return found
    found = obu.evaluate(profile, tab, ROWS)  # F81: Gmail, Drive, Sheets lists have rows, not links
    return found if isinstance(found, list) else []


# F81 (11-21 12:38 Sheets search, 12:55 Gmail): app lists are rows that open on a click and carry no link.
# Header rows and empty rows are skipped. Rows below the fold count too: the chosen one is scrolled into view
# (row_point) just before the click, so each row is given by its place in the list ("row": i).
ROW_LIST = """Array.from(document.querySelectorAll('[role=main] [role=row], [role=grid] [role=row], '
    + '[role=listbox] [role=option], [role=main] [role=listitem], main tbody tr, [role=main] tbody tr'))
  .filter(row => { const r = row.getBoundingClientRect();
    return !row.querySelector('[role=columnheader], th') && r.width >= 20 && r.height >= 8
      && (row.innerText || '').trim().length >= 3; })"""
ROWS = f"""{ROW_LIST}.slice(0, 20).map((row, i) =>
  ({{text: row.innerText.trim().replace(/\\s+/g, ' ').slice(0, 90), row: i}}))"""


def row_point(profile: str, tab: int, index: int) -> tuple[float, float]:
    """Scroll the index-th list row into view and give its click point (left part, where the title is)."""
    script = (f"(() => {{ const row = {ROW_LIST}[{int(index)}]; if (!row) return null;"
              " row.scrollIntoView({block: 'center'}); const r = row.getBoundingClientRect();"
              " return [r.left + Math.min(r.width / 2, 300), r.top + r.height / 2]; })()")
    point = obu.evaluate(profile, tab, script)
    if not isinstance(point, list) or len(point) != 2:
        raise LookupError("that row is gone from the page")
    return float(point[0]), float(point[1])


def double_click_point(profile: str, tab: int, x: float, y: float) -> None:
    """A trusted double click at a page point: Drive and Sheets open a row this way (F81)."""
    for count in (1, 2):
        for kind in ("mousePressed", "mouseReleased"):
            obu.cdp(profile, tab, "Input.dispatchMouseEvent",
                    {"type": kind, "x": x, "y": y, "button": "left", "clickCount": count})


def image_file(shot: Look, folder) -> str:
    """Write the picture to a private file the MCP server attaches for Claude (and deletes). Returns its path."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / f"look-{secrets.token_hex(6)}.jpg"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(shot.image)
    return str(path)


def describe(shot: Look) -> str:
    """The text that goes with the picture: its size and what every box is (JSON-free, for any model)."""
    return f"Screenshot of the page, {shot.width}x{shot.height} page pixels. Boxes:\n" + \
        clean_text(shot.legend() or "(none)")

