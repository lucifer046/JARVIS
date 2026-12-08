"""The website's link-preview picture (D288): the card a link to the site shows on WhatsApp, LinkedIn, X, Discord …

  python usertests/site_og.py              make it and print where it is (in ~/.jarvis/cache/site-og/)
  python usertests/site_og.py --install    the same, then copy it to site/public/img/og.jpg (the site uses it)

A 1200 x 630 card in the site's own look: the eyebrow, the JARVIS wordmark with one letter as its dashed outline in
a selection frame (like the home page), the headline, the address, and the core's rings from HeroDeck.vue. Drawn
by headless Chrome from site/src/styles/site.css and the site's fonts, so it never drifts from the page; then
saved as a JPEG, lowering the quality until it is under 100 KB (link previews load it on every share).
Needs google-chrome (or chromium) and ImageMagick (magick); either missing is said, never guessed.
Changes nothing on the machine except its work folder, and site/public/img/og.jpg with --install.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402

from jarvis.core import paths  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
TARGET = SITE / "public" / "img" / "og.jpg"
LIMIT = 100_000  # bytes: the most a link preview should have to load
SIZE = (1200, 630)  # the size every big link-preview card uses


def card_html() -> str:
    """The card's page: the site's stylesheet, the core copied from HeroDeck.vue, the words laid out for 1200 x 630."""
    deck = (SITE / "src" / "components" / "HeroDeck.vue").read_text(encoding="utf-8")
    core = re.search(r'<button class="core".*?</button>', deck, re.S).group(0)
    css = (SITE / "src" / "styles" / "site.css").as_uri()
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><link rel="stylesheet" href="{css}">
<style>
  /* the card: no zoom, no scrollbars; the site's background and grid stay */
  html, body {{ width: {SIZE[0]}px; height: {SIZE[1]}px; overflow: hidden; zoom: 1; }}
  .og {{ display: grid; grid-template-columns: 1fr 470px; align-items: center; gap: 24px; height: 100%;
         padding: 0 64px 0 72px; }}
  .og .eyebrow {{ font-size: 15px; margin-bottom: 4px; }}
  .og .mark {{ display: block; width: 600px; height: 170px; overflow: visible; }}
  .og .mark text {{ font: 600 150px "Chakra Petch"; letter-spacing: -7px; }}
  .og h1 {{ font-size: 50px; letter-spacing: -0.02em; margin-top: 6px; }}
  .og .line {{ margin-top: 14px; font-size: 24px; color: var(--signal); }}
  .og .url {{ display: inline-block; margin-top: 30px; padding: 8px 14px; border: 1px solid var(--line);
             font: 500 17px var(--mono); color: var(--signal-hi); letter-spacing: 0.02em; }}
  .og .core {{ width: 470px; cursor: default; }}
  /* the rings stand still in a picture: no power-on, no turning */
  .og .boot, .og .turn {{ animation: none !important; }}
</style></head>
<body><div class="og">
  <div>
    <p class="eyebrow">Voice assistant for Omarchy · Arch Linux · Hyprland</p>
    <!-- the wordmark: J A R filled, V as its dashed outline in a frame with corner handles, I S filled -->
    <svg class="mark" viewBox="0 0 600 170" aria-hidden="true">
      <text id="word" x="0" y="140" fill="#fff">JAR<tspan id="v" fill="none" stroke="#fff" stroke-width="3"
        stroke-dasharray="4 2">V</tspan>IS</text>
      <g id="frame" fill="none" stroke="#8f9aa3" stroke-width="1"></g>
    </svg>
    <h1>Talk to your Linux PC.</h1>
    <p class="line">It hears you, does the job, and answers out loud.</p>
    <span class="url">lucifer046.github.io/JARVIS</span>
  </div>
  {core}
</div>
<script>
  // the frame around the outlined letter, placed once the font is in: a thin box and its four handles
  document.fonts.ready.then(() => {{
    // across: the letter's own box; up and down: the capitals' height (the box would hold the whole line)
    const b = document.getElementById("v").getBBox(), p = 8, g = document.getElementById("frame");
    const base = 140, cap = 0.705 * 150;  // the baseline (y above) and Chakra Petch's cap height at 150 px
    const x1 = b.x - p, y1 = base - cap - p, x2 = b.x + b.width + p, y2 = base + p;
    let html = `<rect x="${{x1}}" y="${{y1}}" width="${{x2 - x1}}" height="${{y2 - y1}}"/>`;
    for (const [x, y] of [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]) {{
      html += `<rect x="${{x - 3}}" y="${{y - 3}}" width="6" height="6" fill="#8f9aa3"/>`;
    }}
    g.innerHTML = html;
  }});
</script>
</body></html>"""


def tool(*names: str) -> str | None:
    """The first of `names` found on the PATH, or None."""
    return next((found for name in names if (found := shutil.which(name))), None)


def make(work: Path) -> Path:
    """Draw the card with headless Chrome, then save it as a JPEG under LIMIT. Returns the JPEG's path."""
    chrome, magick = tool("google-chrome-stable", "google-chrome", "chromium"), tool("magick")
    if not chrome or not magick:
        raise SystemExit(f"unavailable: {'google-chrome or chromium' if not chrome else 'ImageMagick (magick)'}")
    work.mkdir(parents=True, exist_ok=True)
    page, shot, out = work / "og.html", work / "og.png", work / "og.jpg"
    page.write_text(card_html(), encoding="utf-8")
    # 1. the screenshot: a window exactly the card's size; the fonts and the frame's script get time to finish
    subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                    f"--window-size={SIZE[0]},{SIZE[1]}", "--virtual-time-budget=4000",
                    f"--screenshot={shot}", page.as_uri()], check=True, timeout=120, capture_output=True)
    # 2. a JPEG: the best quality that stays under the limit (progressive, no metadata)
    for quality in range(90, 40, -5):
        subprocess.run([magick, str(shot), "-strip", "-interlace", "Plane", "-sampling-factor", "4:2:0",
                        "-quality", str(quality), str(out)], check=True, timeout=60)
        if out.stat().st_size <= LIMIT:
            print(f"og.jpg: {SIZE[0]} x {SIZE[1]}, quality {quality}, {out.stat().st_size / 1000:.0f} KB")
            return out
    raise SystemExit(f"could not get the picture under {LIMIT // 1000} KB")


def main() -> None:
    """Make the picture; with --install, put it where the site uses it."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--install", action="store_true", help="copy the result to site/public/img/og.jpg")
    args = parser.parse_args()
    out = make(paths.home() / "cache" / "site-og")
    print(f"made {out}")
    if args.install:
        shutil.copy(out, TARGET)
        print(f"installed {TARGET}")


if __name__ == "__main__":
    main()
