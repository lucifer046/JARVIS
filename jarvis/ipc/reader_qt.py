"""The Quickshell answer reader's page (D229, trial): one saved answer as Qt rich text with its formulas as pictures.

    page(answer, ex=8.2, ink="#ece6da", width=330, ascent=14.5)  -> the answer's blocks for Reader.qml:
        [{"kind": "text", "html": …}, {"kind": "code", "language": "python", "html": "<pre>…</pre>"},
         {"kind": "ask", "text": "a follow-up question (D234)"}, …]
    to_html("Since $x^2 \\ge 0$ …", draw)           -> the same, with `draw` making the formula pictures (tests)

The saved answer is Markdown with LaTeX formulas, the same text the web reader shows (D214). Here:
  1. the formulas are taken out first, like ui/web/src/answer.js does, so Markdown never changes them (never out of
     code: a $ in `code` is a dollar sign; "$5 and $10" stays money);
  2. markdown-it-py (the Python port of the web reader's markdown-it) makes the HTML, with raw HTML off: anything in
     the answer that looks like HTML is shown as text;
  3. each formula becomes an <img> of an SVG made by MathJax (ui/web/tools/tex2svg.mjs, run with Node), saved in
     ~/.jarvis/cache/formulas/ so an answer's formulas are made once;
  4. each code block becomes a block of its own (F297): Qt's rich text can't round or pad a block, so Reader.qml draws
     it as a rounded box that scrolls sideways. Its code is coloured by Pygments (D230), one <span class> per kind of
     word (keyword, string, number …); a language Pygments doesn't know is shown plain, never guessed.
Qt's rich text runs no scripts and the only pictures are Jarvis's own files, so the page can't do anything but show.
The look (colours, fonts, the style sheet, the code's colours) is Reader.qml's; only the formula pictures need the ink
colour, since a picture can't take the text's colour. Without Node or MathJax a formula is shown as its LaTeX in code
style.
"""

import hashlib
import html
import json
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from markdown_it import MarkdownIt
from pygments.lexers import get_lexer_by_name
from pygments.token import Token
from pygments.util import ClassNotFound

from jarvis.core import log, paths
from jarvis.services import reader_chat

logger = log.get("web")

SCRIPT = Path(__file__).resolve().parents[2] / "ui" / "web" / "tools" / "tex2svg.mjs"  # code asset, not user data
NODE_TIMEOUT_S = 20  # MathJax makes ~30 formulas in well under a second; a hung Node never holds the reader up
SHARP = 3  # pictures are saved 3x larger than shown, so they stay sharp on the 2.25x screen
MIDDLE_EX = 0.25  # an align="middle" picture's centre sits this many x-heights above the baseline (see fit)
MATH_SCALE = 0.88  # a formula's x-height / the text's: the web reader's KaTeX size (1.12 em), so maths isn't too big
# a table is a real table when its words fit the reader, else one block per row (like the web reader's narrow tables)
CHAR_PX = 7.5  # px a character when Reader.qml doesn't send it (its 15 px text measures 7.0, spaces included)
HEAD_SCALE = 0.9  # a column name is 12.5 px semi-bold beside 15 px text: about 0.9 of the text's width a character
COMFORT_CHARS = 12  # a column of sentences gets at least this many characters a line, or it is a ribbon one word wide
CELL_PAD_PX = 16  # cellpadding 7 on each side of a cell, and its line
CELLS = r"<t([hd])(?:\s[^>]*)?>(.*?)</t\1>"  # one cell: its kind (h = column name, d = value) and its HTML
OPEN, SHUT = "", ""  # private-use markers for a formula's place; markdown-it never touches them

md = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False}).enable("table")


# ---------- 1. the formulas out of the prose ----------

# the same four forms as answer.js, in the same order: $$…$$ and \[…\] on their own, \(…\) and $…$ in a line;
# $x$ needs no space just inside the dollars and no digit right after, so "$5 and $10" stays money
FORMS = [
    (re.compile(r"\$\$([\s\S]+?)\$\$"), True),
    (re.compile(r"\\\[([\s\S]+?)\\\]"), True),
    (re.compile(r"\\\(([\s\S]+?)\\\)"), False),
    (re.compile(r"(?<![\\$])\$(?=\S)([^$\n]*?\S)\$(?!\d)"), False),
]
CODE = re.compile(r"(```[\s\S]*?```|`[^`\n]*`)")  # code blocks and inline code: left as they are


def take_formulas(text: str) -> tuple[str, list[tuple[str, bool]]]:
    """The text with each formula replaced by a marker, and the formulas [(tex, display)] in marker order."""
    formulas: list[tuple[str, bool]] = []

    def keep(display: bool) -> Callable:
        """A replacer that stores one formula and leaves its marker."""
        def replace(match: re.Match) -> str:
            formulas.append((match.group(1).strip(), display))
            return f"{OPEN}{len(formulas) - 1}{SHUT}"
        return replace

    parts = CODE.split(str(text or ""))
    for i in range(0, len(parts), 2):  # even parts are prose, odd parts are code
        for pattern, display in FORMS:
            parts[i] = pattern.sub(keep(display), parts[i])
    return "".join(parts), formulas


# ---------- 2. Markdown -> Qt rich text ----------

def to_html(text: str, draw: Callable[[list[tuple[str, bool]]], list[str]], width: float = 0,
            char: float = CHAR_PX) -> list[dict]:
    """The answer's Markdown as blocks Reader.qml shows (see the top of the file): text as Qt rich text, and each code
    block apart, coloured. draw(formulas) gives each formula's <img> (or its LaTeX as code when it couldn't be drawn),
    in order. width (px, 0 = any): a table whose words don't fit is shown one block per row; char is the text's
    average character width (px), to measure them."""
    prose, formulas = take_formulas(text)
    body = md.render(prose)
    shown = draw(formulas) if formulas else []

    def back(match: re.Match) -> str:
        """A marker -> its formula's picture."""
        n = int(match.group(1))
        return shown[n] if n < len(shown) else ""

    def centre(paragraph: re.Match) -> str:
        """A paragraph with display formulas ($$…$$, \\[…\\]) -> the text around them as paragraphs of its own and
        each display formula in a centred paragraph (the web reader shows them as blocks; Qt reads align on a <p>)."""
        pieces = re.split(rf"({OPEN}\d+{SHUT})", paragraph.group(1))  # text, marker, text, marker, … text
        out, text = [], ""
        for i, piece in enumerate(pieces):
            number = int(piece[1:-1]) if i % 2 else -1
            if 0 <= number < len(formulas) and formulas[number][1]:  # a display formula: a centred block
                if text.strip():
                    out.append(f"<p>{text.strip()}</p>")
                out.append(f'<p align="center">{piece}</p>')
                text = ""
            else:  # prose, or an inline formula: stays in the running text
                text += piece
        if text.strip():
            out.append(f"<p>{text.strip()}</p>")
        return "".join(out)
    body = re.sub(r"<p>(.*?)</p>", centre, body, flags=re.S)
    body = re.sub(rf"{OPEN}(\d+){SHUT}", back, body)
    # headings: Qt ignores a style sheet's size on <h1>-<h6> (its own sizes win, measured 12-03), so they become
    # paragraphs with a class Reader.qml's style sheet sizes
    body = re.sub(r"<h([1-6])>(.*?)</h\1>", r'<p class="h\1">\2</p>', body, flags=re.S)
    body = re.sub(r"<table>.*?</table>", lambda m: _table(m.group(0), width, char), body, flags=re.S)
    return _blocks(body)


# ---------- 2b. code blocks: boxes of their own, coloured ----------

# a code block as markdown-it renders it; only one at the top of the page (not inside a list or a quote) becomes a box,
# since cutting the page there would cut the list in two. None of the first 58 saved answers had one inside a list.
FENCE = re.compile(r'<pre><code(?: class="language-([^"]*)")?>(.*?)</code></pre>', re.S)
INSIDE = re.compile(r"<(/?)(?:li|blockquote)\b")  # a list item or quote opening or closing (code is escaped: never)
# Pygments' kinds of word -> the class Reader.qml colours; a kind's own kinds count too (Keyword.Constant is a
# Keyword), and the first match wins, so a function's name is a function and not just a name
KINDS = [(Token.Comment, "c"), (Token.Literal.String, "s"), (Token.Literal.Number, "n"), (Token.Name.Decorator, "d"),
         (Token.Name.Function, "f"), (Token.Name.Class, "f"), (Token.Name.Builtin, "b"), (Token.Keyword, "k"),
         (Token.Operator.Word, "k")]


def highlight(code: str, language: str) -> str:
    """Code -> Qt rich text with each coloured word in a <span class> (KINDS). Every piece is escaped, so code that
    looks like HTML is shown as text. A missing or unknown language: the code plain (Pygments' guesses are often
    wrong, and a wrong colouring is worse than none)."""
    try:
        lexer = get_lexer_by_name(language, stripnl=False, ensurenl=False) if language else None
    except ClassNotFound:
        lexer = None
    if lexer is None:
        return html.escape(code)
    out = []
    for kind, piece in lexer.get_tokens(code):
        name = next((name for parent, name in KINDS if kind in parent), "")
        out.append(f'<span class="{name}">{html.escape(piece)}</span>' if name else html.escape(piece))
    return "".join(out)


def _blocks(body: str) -> list[dict]:
    """The page's HTML -> its blocks in order: the text between code blocks, and each top-level code block coloured
    (its text unescaped from markdown-it's HTML first, then escaped again piece by piece in highlight). A code block
    inside a list or a quote stays in its text, coloured too."""
    blocks, text, start = [], "", 0
    for match in FENCE.finditer(body):
        language = (match.group(1) or "").strip()
        code = html.unescape(match.group(2)).rstrip("\n")
        coloured = f"<pre>{highlight(code, language)}</pre>"
        text += body[start:match.start()]
        start = match.end()
        # 1. inside a list item or a quote: more of them opened than closed so far
        depth = sum(1 if opening == "" else -1 for opening in INSIDE.findall(body, 0, match.start()))
        if depth > 0:
            text += coloured
            continue
        # 2. at the top: the text so far is one block, the code the next
        if text.strip():
            blocks.append({"kind": "text", "html": text.strip()})
        blocks.append({"kind": "code", "language": language, "html": coloured})
        text = ""
    text += body[start:]
    if text.strip():
        blocks.append({"kind": "text", "html": text.strip()})
    return blocks


def _fits(table: str, width: float, char: float) -> bool:
    """Whether a table fits `width` px as a real table (F299). Each column needs room for its longest word (Qt never
    breaks a word, so a narrower column spills over) and, for a column of sentences, COMFORT_CHARS characters a line.
    Column names may wrap at their spaces ("In / candidate"), so only their longest word counts. A word is measured
    as its characters x char; a formula's picture by its own width (pictures are already no wider than the reader)."""
    needs: list[float] = []  # px, one per column
    for row in re.findall(r"<tr>(.*?)</tr>", table, flags=re.S):
        for column, (kind, cell) in enumerate(re.findall(CELLS, row, flags=re.S)):
            # 1. the cell's words and pictures
            pictures = [float(w) for w in re.findall(r'<img[^>]*\swidth="([\d.]+)"', cell)]
            words = html.unescape(re.sub(r"<[^>]+>", " ", cell)).split()
            size = char * (HEAD_SCALE if kind == "h" else 1)
            longest = max([len(word) * size for word in words] + pictures + [0.0])
            # 2. a value's whole text up to COMFORT_CHARS a line; a column name only its longest word
            whole = sum(len(word) + 1 for word in words) * size + sum(pictures)
            need = (longest if kind == "h" else max(longest, min(whole, COMFORT_CHARS * size))) + CELL_PAD_PX
            # 3. the column needs what its widest cell needs
            if column < len(needs):
                needs[column] = max(needs[column], need)
            else:
                needs.append(need)
    return sum(needs) <= width


def _table(table: str, width: float, char: float = CHAR_PX) -> str:
    """One table for Qt: a real table with faint lines, or, when its words don't fit the width (_fits), one block per
    row (the web reader's narrow tables, F281): the row's first cell as its title, and each other cell beside its
    column's name, the names lined up in a column of their own (F298: a name and a value on lines of their own each
    made a table four times as tall). width <= 0 means not known yet: a real table."""
    names = [text for kind, text in re.findall(CELLS, table, flags=re.S) if kind == "h"]
    # F299: measured by its words, not a fixed 120 px a column, so a table of short words stays a table in a narrow
    # reader (the owner's 4-column BLEU table came stacked at 331 px with half the reader empty)
    if width <= 0 or len(names) < 3 or _fits(table, width, char):
        # Qt draws a table's lines only with border="1", and then on every side of every cell (measured 12-04:
        # one-sided cell borders are ignored); Reader.qml's style sheet makes them faint
        return table.replace("<table>", '<table width="100%" border="1" cellspacing="0" cellpadding="7">')
    rows = re.findall(r"<tr>(.*?)</tr>", table.split("</thead>", 1)[-1], flags=re.S)
    blocks = []
    for row in rows:
        values = [text for kind, text in re.findall(CELLS, row, flags=re.S) if kind == "d"]
        title = f'<p class="rowtitle">{values[0]}</p>' if values and values[0].strip() else ""
        pairs = [f'<tr><td class="label" width="34%">{name}</td><td class="cell">{value}</td></tr>'
                 for name, value in zip(names[1:], values[1:], strict=False) if value.strip()]
        table_of_pairs = (f'<table class="pairs" width="100%" cellspacing="0" cellpadding="3">{"".join(pairs)}</table>'
                          if pairs else "")
        blocks.append(title + table_of_pairs)
    return "".join(blocks)  # the bold titles part the rows; Qt drew a line between them in full white



# ---------- 3. formulas -> pictures (MathJax through Node, cached) ----------

def _cache() -> Path:
    """~/.jarvis/cache/formulas: one SVG per (formula, display, ink, x-height)."""
    folder = paths.folder("cache") / "formulas"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _mathjax(formulas: list[tuple[str, bool]]) -> list[dict]:
    """MathJax's answers [{svg} | {error}] for the formulas, in order. Raises OSError / ValueError when it can't run."""
    node = shutil.which("node")
    if not node or not SCRIPT.exists():
        raise OSError("Node or the formula script is missing")
    sent = json.dumps([{"tex": tex, "display": display} for tex, display in formulas])
    done = subprocess.run([node, str(SCRIPT)], input=sent, capture_output=True, text=True, timeout=NODE_TIMEOUT_S,
                          check=False)
    if done.returncode != 0:
        raise OSError(f"MathJax failed: {done.stderr.strip()[-200:]}")
    found = json.loads(done.stdout)
    if not isinstance(found, list) or len(found) != len(formulas):
        raise ValueError("MathJax gave an odd answer")
    return found


def fit(svg: str, ex: float, ink: str, ascent: float) -> tuple[str, float, float]:
    """MathJax's SVG -> (the SVG to save, its shown width and height in px). Sized so a formula's x-height is
    MATH_SCALE of the text's (ex px), coloured with ink, saved SHARP times larger, and padded (transparent) so the
    formula's baseline lands on the text's.
    How Qt places an align="middle" picture (qtextlayout.cpp, Qt 6.12, measured 12-03): it is drawn centred in the
    line's box, and a middle picture adds (height + x-height/2) / 2 above the baseline and the rest below. So when the
    picture is the tallest thing on its line, its centre is x-height/4 above the baseline (MIDDLE_EX), whatever else
    is on the line; when the text is taller (a small formula like $x$), the centre moves and the formula floats up.
    Every picture is therefore padded to at least 2 x ascent - x-height/2 tall (ascent: the text's, px), evenly
    above and below, so it always is the tallest; Reader.qml gives every line the same least height, so lines with
    and without formulas are spaced alike."""
    # 1. MathJax's size in its own x-heights -> px: a formula x-height is MATH_SCALE of the text's
    math = ex * MATH_SCALE
    width = float(re.search(r'width="([\d.]+)ex"', svg).group(1)) * math
    height = float(re.search(r'height="([\d.]+)ex"', svg).group(1)) * math
    depth = -float((re.search(r"vertical-align:\s*(-?[\d.]+)ex", svg) or [0, 0])[1]) * math  # below the baseline
    x, y, w, h = (float(v) for v in re.search(r'viewBox="([^"]+)"', svg).group(1).split())
    unit = h / height  # viewBox units in one px
    # 2. padding: centre = (bottom pad + height + top pad) / 2 must equal bottom pad + depth + the middle's height
    gap = 2 * depth - height + 2 * MIDDLE_EX * ex
    top, bottom = max(gap, 0.0), max(-gap, 0.0)
    height += top + bottom
    least = 2 * ascent - ex / 2  # the tallest thing on any line of text, px
    if height < least:  # the same on both sides keeps the centre where it is
        top, bottom = top + (least - height) / 2, bottom + (least - height) / 2
        height = least
    view = f"{x} {y - top * unit} {w} {h + (top + bottom) * unit}"
    shown_w, shown_h = width, height
    svg = re.sub(r'width="[\d.]+ex"', f'width="{shown_w * SHARP:.1f}"', svg, count=1)
    svg = re.sub(r'height="[\d.]+ex"', f'height="{shown_h * SHARP:.1f}"', svg, count=1)
    svg = re.sub(r'viewBox="[^"]+"', f'viewBox="{view}"', svg, count=1)
    svg = re.sub(r'\sstyle="vertical-align:[^"]*"', "", svg, count=1)
    svg = re.sub(r'<path[^>]*\sd=""[^>]*>(</path>)?', "", svg)  # a space draws nothing; Qt logged "invalid path"
    return svg.replace("currentColor", ink), shown_w, shown_h


def drawer(ex: float, ink: str, width: float, ascent: float) -> Callable[[list[tuple[str, bool]]], list[str]]:
    """draw(formulas) -> each formula's <img> from the cache (making the missing ones in one Node run), no wider than
    width px; a formula that can't be drawn comes back as its LaTeX in <code>. ex and ascent are the text's x-height
    and ascent in px (fit)."""
    ex, ascent = round(ex, 1), round(ascent or 1.8 * ex, 1)  # Inter-like text: ascent ~1.8 x-heights
    ink = ink if re.fullmatch(r"#[0-9a-fA-F]{6}", ink) else "#000000"

    def draw(formulas: list[tuple[str, bool]]) -> list[str]:
        """The pictures for one answer's formulas, in order."""
        # 1. which are cached already
        names = [hashlib.sha1(f"{tex}|{display}|{ink}|{ex}|{ascent}|{MATH_SCALE}".encode()).hexdigest()[:20]
                 for tex, display in formulas]
        files = [_cache() / f"{name}.svg" for name in names]
        sizes = [_cached_size(file) for file in files]
        missing = [i for i, size in enumerate(sizes) if size is None]
        # 2. make the rest in one MathJax run
        if missing:
            try:
                made = _mathjax([formulas[i] for i in missing])
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                logger.info("reader: formulas unavailable (%s)", error)
                made = [{"error": str(error)}] * len(missing)
            for i, result in zip(missing, made, strict=True):
                if "svg" in result:
                    svg, w, h = fit(result["svg"], ex, ink, ascent)
                    paths.write_text_atomic(files[i], svg, mode=0o644)
                    sizes[i] = (w, h)
        # 3. the <img> tags, scaled down to the reader's width when wider
        out = []
        for (tex, _display), file, size in zip(formulas, files, sizes, strict=True):
            if size is None:
                out.append(f"<code>{html.escape(tex)}</code>")
                continue
            w, h = size
            scale = min(1.0, width / w) if width > 0 and w > 0 else 1.0
            # Qt's rich text takes a picture's vertical place from align="middle", not from CSS vertical-align
            out.append(f'<img src="{file.as_uri()}" width="{w * scale:.0f}" height="{h * scale:.0f}" align="middle">')
        return out
    return draw


def _cached_size(file: Path) -> tuple[float, float] | None:
    """A cached picture's shown size in px (its saved size / SHARP), or None when it isn't there or can't be read."""
    try:
        head = file.read_text(encoding="utf-8")[:400]
    except OSError:
        return None
    found = re.search(r'width="([\d.]+)" height="([\d.]+)"', head)
    return (float(found.group(1)) / SHARP, float(found.group(2)) / SHARP) if found else None


# ---------- the page ----------

def page(answer: dict, ex: float, ink: str, width: float, ascent: float = 0, char: float = CHAR_PX) -> list[dict]:
    """One saved answer {text, …} -> its blocks for Reader.qml (see the top of the file); char is the text's average
    character width (px), to decide whether a table fits. Its follow-ups (D234) come after it, each as an "ask" block
    (the question as plain text, never HTML: Reader.qml shows it as a bubble) and then the reply's blocks."""
    draw = drawer(ex, ink, width, ascent)
    first, turns = reader_chat.thread(answer.get("text", ""))
    blocks = to_html(first, draw, width, char)
    for question, reply in turns:
        blocks.append({"kind": "ask", "text": question})
        blocks += to_html(reply, draw, width, char)
    return blocks
