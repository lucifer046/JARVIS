# The answer reader in Quickshell (D229) — plan

Status: **trial**, started 2026-12-03. The web reader (D214, D216, D217) stays exactly as it is; one setting picks
which reader opens. If the trial goes well the Quickshell reader stays; if not, `ui.reader = "web"` steps back and
the Quickshell files can be removed.

## Why

The owner (2026-12-03): "I still found a lot of issues in this UI part of the answer section … I need the reader to
be redesigned … instead of using web, where it gets rendered completely and exactly as it is." Then: "let's go with
Quickshell … create a Quickshell one and leave the current one. Let's try Quickshell for some time."

Most of the web reader's trouble came from being a **Chrome window** that Hyprland treats like any app: it fought
the fullscreen course page (F295: no redraws without focus), needed window rules to open in place, a polling thread
to follow the bot (D217, F283), a pointer-following resize through Jarvis (D216), an opacity override, and a whole
browser page with its own login and reload. A Quickshell **layer surface** (like the hover bot) has none of that:
it is drawn above every window including fullscreen ones, takes the pointer without focus tricks, and sits beside
the bot by a binding in the same program.

The owner chose **Qt text with formula pictures** (over a Typst picture of the whole answer): the text is real text
(selectable, reflows at once when resized); each formula is a small picture.

## What it looks like and does

The same reader as today, drawn by Quickshell:

- A dark card beside the hover bot, on the side with more room, its top level with the bot's, kept on the screen;
  without the bot, on the right under the bar. Drag the bot and it follows at once (a binding, no polling).
- A header: the question (one line), the time, ‹ n / 20 › for the last 20 answers, Copy (the whole answer's
  Markdown and LaTeX, as today) and X.
- The answer, scrolling inside: headings, numbered steps, bold terms, tables, code blocks and formulas. No
  scrollbar (the owner, 12-03). (Planned: code wrapped, never a sideways box; changed by F297, see the end.)
- A grip in the bottom-right corner resizes it (at least 260 x 180); the size is remembered in
  `~/.jarvis/data/reader.json`, shared with the web reader.
- Opens by itself when a full worked answer arrives, by "show the answer", by Super+Shift+R and by
  `python run.py ctl reader`, exactly like the web reader. A new answer replaces what it shows.
- It takes no keyboard focus when it opens; click in it to select text and copy a part with Ctrl+C.

## How it works

```
brain_turn ── "answer" (reader=True) ─┐
"show the answer" ── "reader_open" ───┼─> ipc/reader.watch ── ui.reader?
ctl reader / Super+Shift+R ───────────┘        ├─ "web"        -> the Chrome window, as before (open_window)
                                               └─ "quickshell" -> publishes "reader_show"
ui/quickshell/JarvisLink.qml ── "reader_show" ──> Reader.qml shows itself and asks for the newest answer:
Reader.qml ── reader_page {index, ex, ink} ──> ipc/reader_qt.page():
      the saved answer (Markdown with LaTeX) -> Qt rich-text HTML (markdown-it-py, raw HTML off)
      each formula -> an SVG picture in ~/.jarvis/cache/formulas/ (MathJax, one Node run for the new ones)
```

- **`ipc/reader_qt.py`** (new): `page(index, ex, ink)` returns `{count, index, at, request, text, html}` (since
  F297 `blocks` in place of `html`: see the end).
  1. Takes the formulas out first, the same way `ui/web/src/answer.js` does (`$$…$$`, `\[…\]`, `\(…\)`, `$…$`
     but never inside code, and "$5 and $10" stays money), so Markdown never changes them.
  2. Markdown -> HTML with **markdown-it-py** (the Python port of the markdown-it the web reader uses; raw HTML
     off, so anything in the answer that looks like HTML is shown as text), with a small style sheet Qt's rich
     text understands (headings, lists, tables with lines, code blocks with a darker background and
     `white-space: pre-wrap`).
  3. Each formula becomes `<img>`: an SVG made by **MathJax** (`ui/web/tools/tex2svg.mjs`, run with Node,
     `shell=False` and a timeout), coloured with the reader's ink colour (a picture can't use the text's colour),
     drawn 3x larger than shown so it stays sharp on a 2.25x screen, sized from the text's x-height (`ex`, sent
     by the page) so formulas match the text, and padded so an inline formula sits on the text's line. Pictures
     are cached by (formula, display, ink, ex), so an answer's formulas are made once.
  4. Without Node or MathJax a formula is shown as its LaTeX in code style, and the log says "formulas
     unavailable" (never a guess).
- **`ipc/reader.py`**: the `ui.reader` switch in `watch` and `cmd_reader`; two commands for the page:
  `reader_page` and `reader_size {w, h}` (saves the size). The web reader's code is untouched.
- **`ui/quickshell/Reader.qml`** (new): the layer surface (namespace `jarvis-reader`, the Overlay layer like the
  bot, keyboard focus only on demand), placed from the bot's position that `shell.qml` already has; a
  `Flickable` with a read-only `TextEdit` (rich text, selectable, wraps), the header, the grip.
- **`ui/quickshell/JarvisLink.qml`**: a `readerShow()` signal for the `reader_show` event.
- **`ui/quickshell/shell.qml`**: creates the Reader and gives it the bot's place.
- **Setting** `ui.reader`: `quickshell` (the default during the trial) or `web`; in Settings on the web UI and the
  phone (Advanced), changes the next time the reader opens.
- **Dependencies:** `markdown-it-py` (Python, pure Python, ~100 KB; the same parser as the web reader, so both
  readers read an answer the same way) and `mathjax-full` 3.2.2 (npm, in `ui/web`, installed by `setup.py` with the
  rest; MathJax is the one library that turns any LaTeX into SVG; KaTeX makes HTML only).

## Safety

The page's HTML is made only by markdown-it-py with raw HTML off and by MathJax pictures saved by Jarvis. Qt's rich
text runs no scripts and loads no outside files; the only pictures are files in Jarvis's own formula cache. Links in
an answer are shown, never opened.

## Known limits (accepted by the owner when choosing this way)

- Qt's tables and code blocks look plainer than the web reader's. (Code is now as good: F297. Tables still draw
  their lines on every side of every cell: Qt can't draw one side only, F298.)
- An inline formula can sit a pixel or two off the text's line (Qt places a picture by its middle, not by a
  baseline); measured and tuned live.
- Colours are the reader's dark look only during the trial (the web reader follows the character theme and
  light/dark).
- The first time an answer is shown, its new formulas take about half a second (one Node run); after that they
  come from the cache.

## Tests

- `tests/test_reader.py`: the switch (Quickshell publishes `reader_show` and opens no Chrome window; web opens the
  window as before); `reader_page` (newest first, stepping back, an empty folder); the HTML (raw HTML shown as
  text, formulas taken out of prose but not out of code, money left alone, formulas as `<img>` from the cache,
  LaTeX shown when MathJax is unavailable); `reader_size` saved and kept at the smallest size.
- `usertests/reader.py --quickshell`: renders the sample answer to the Qt page, says how long its formulas took
  and where the pictures are; `--sample` opens whichever reader `ui.reader` picks.
- Live: open over the fullscreen course page, scroll with the touchpad and the mouse, follow the bot, resize,
  step through answers, copy, close.

## As built (2026-12-03)

Built as planned, with three things learned live (a virtual touchpad and mouse through /dev/uinput, grim frames,
pixel measurements, and Qt 6.12's own source):

- **Formula placement.** Qt draws an `align="middle"` picture centred in its *line's* box (qtextlayout.cpp), not
  around the baseline, so a small formula like $x$ floated ~3 px up when the text was the tallest thing on the line.
  Each picture is now padded (transparent, evenly) to at least 2 x ascent - x-height/2 (~25 px), so it is always the
  tallest thing on its line, and its padding puts the formula's baseline exactly on the text's (measured: within one
  screen pixel). The page sends the text's x-height and ascent (`FontMetrics`). CSS `vertical-align` and
  `align="middle"` both reach Qt; Qt honours either. A space's empty path is dropped (Qt logged "invalid path").
- **Line spacing.** A px `line-height` is a least height in Qt; every line is at least 26 px (~1.73, the web reader
  uses 1.65), so lines with and without a simple formula are spaced alike; a tall inline formula (a fraction, big
  brackets) makes its own line taller, as in a browser.
- **Touchpad.** Qt moves a Flickable exactly as far as the fingers and stops when they lift; with the touchpad set slow
  for Chrome (scroll_factor 0.16) a 2 cm swipe moved ~60 px. A `WheelHandler` for touchpads moves the page 3x the
  fingers and glides on after a 50 ms pause in the moves (Qt on Wayland gave no "fingers lifted" phase), slowing at
  1000 px/s². The mouse wheel is the Flickable's own. Both numbers are tuned by feel during the trial.
- **Display formulas** in the middle of a paragraph (`text:\n$$…$$\nmore`) are split out into their own centred
  paragraph, like the web reader's blocks.
- Timings: an answer's page 150 ms the first time (12 formulas, one Node run), ~1 ms from the cache.

## After the owner's first try (2026-12-03)

"Fix the responsiveness … it scrolls laggy … too slow, increase it 2 or 2.5 times … smooth, just like web UIs":

- **Layout.** Headings are `<p class="h1">`…: Qt ignored the style sheet's size on `<h1>`-`<h6>` and drew "Intuition"
  far bigger than the text. Formulas are drawn at 0.88 of the text's x-height (`MATH_SCALE`, the web reader's KaTeX
  size), not 1.0 (they looked too big). A table whose columns don't fit (`COLUMN_PX` = 120 px each) is one block per
  row with each cell under its column's name, like the web reader's narrow tables (F281); the page is made for the
  reader's width and made again when you let go of the grip. A small reader (under 340 px) has less padding and
  hides the n / 20 count.
- **Scrolling.** The Flickable no longer scrolls itself (`interactive: false`; a drag selects text). Every input moves
  a target and a `FrameAnimation` eases the page towards it each frame (63 % every 45 ms): a wheel click moves 120 px,
  touchpad fingers move it 7x (was 3x), and after the fingers lift it glides on and slows like Chrome's fling (speed
  of the last 100 ms, decaying with a 0.33 s time constant). Measured: the picture changes in every capture
  (~45 ms apart, grim's limit) through a swipe and its ~1.4 s glide, and through three wheel clicks (~0.6 s).
- **Other apps.** The slow touchpad in VS Code and Antigravity was Hyprland's global `scroll_factor = 0.16` in
  `~/.config/hypr/input.lua` (set low for Chrome, which adds its own glide), not Quickshell. Those two editors now get
  their own `scroll_touchpad = 1.0` there (Omarchy's terminals use 1.5); Chrome is unchanged. That file is the owner's
  desktop config, outside the project (backup `input.lua.bak.*`).

## After the owner's second try (2026-12-03, F296)

"It should be natural scrolling … smooth and natural scrolling, not accelerated": the touchpad's glide is gone. The
page moves 7x the fingers at any speed and stops when they stop; the 50 ms "fingers lifted" timer is gone with it
(a slow-down mid-swipe used to start a glide). The per-frame easing and the mouse wheel are unchanged.

## After the owner's third try (2026-12-03 and 12-04, F297, F298, D230)

- **Code (F297, D230):** "the code is not colored … the box is not rounded corners … no spacing". Qt's rich text
  can't round or pad a block, so `reader_qt` now gives the answer as `blocks` (text, and each top-level code block
  apart) and `Reader.qml` draws each code block as a rounded box (12 px corners and padding) whose lines never wrap;
  a wide one scrolls sideways (touchpad or a tilted wheel). Pygments colours the code (keywords, strings, numbers,
  comments, names of functions and classes, built-ins, decorators); a language it doesn't know is plain. A code
  block inside a list stays in its text, coloured.
- **Tables (F298):** a three-column table came one block per row in a 500 px reader: a just-opened reader sent its
  width before it was laid out. The width now comes from the reader's own size, and a width not known gives a real
  table. Real tables have faint lines and grey column names; a table that really is too wide shows each row as a
  bold title with its other cells beside their column names.

## Stepping back

`python run.py ctl set ui.reader web` (or Settings), and the web reader opens again. To remove the trial:
delete `Reader.qml`, `reader_qt.py`, `tex2svg.mjs`, the `readerShow` lines in `JarvisLink.qml` and `shell.qml`,
the switch in `reader.py`, the setting and the three dependencies (markdown-it-py, mathjax-full, pygments).
