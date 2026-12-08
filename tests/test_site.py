"""The public website in site/ (D281): every file it points to is there, it loads nothing from other servers, and
its install command is the README's. Reads only the project folder; needs no network."""

import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


class _Links(HTMLParser):
    """Collects every href and src on the page, and the script and stylesheet addresses on their own."""

    def __init__(self):
        super().__init__()
        self.links, self.loaded = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for key in ("href", "src"):
            if a.get(key):
                self.links.append(a[key])
        # what the browser runs or styles with, as opposed to links a visitor clicks
        if tag == "script" and a.get("src"):
            self.loaded.append(a["src"])
        if tag == "link" and a.get("rel") in ("stylesheet", "preload", "icon"):
            self.loaded.append(a["href"])


def _page():
    parser = _Links()
    parser.feed((SITE / "index.html").read_text(encoding="utf-8"))
    return parser


def test_every_local_file_exists():
    """A link that isn't a web address or an anchor names a file in site/, relative (the site lives under /JARVIS/)."""
    for link in _page().links:
        if link.startswith(("https://", "#")):
            continue
        assert not link.startswith("/"), f"{link}: an absolute path breaks under /JARVIS/"
        assert (SITE / link).is_file(), f"{link} is missing from site/"


def test_nothing_loaded_from_other_servers():
    """Scripts, styles, fonts and icons come from the site itself: no CDN, no outside fonts, no trackers."""
    page = _page()
    assert page.loaded, "the page loads its own css and js"
    for address in page.loaded:
        assert not address.startswith(("http:", "https:", "//")), address
    css = (SITE / "css" / "site.css").read_text(encoding="utf-8")
    for url in re.findall(r'url\("([^"]+)"\)', css):
        assert not url.startswith(("http", "//")), url
        assert (SITE / "css" / url).resolve().is_file(), f"{url} is missing"


def test_copy_buttons_have_a_command():
    """Each Copy button sits in a command box with the code it copies (js/site.js reads the box's <code>)."""
    html = (SITE / "index.html").read_text(encoding="utf-8")
    boxes = re.findall(r'<div class="cmd[^"]*">(.*?)</div>', html, re.S)
    assert html.count('class="copy"') == len(boxes) > 0
    for box in boxes:
        assert "<code>" in box and 'class="copy"' in box


def test_install_command_matches_the_readme():
    """The page's one-line install is the README's, so the two never drift apart."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    command = re.search(r"curl -fsSL https://raw\.githubusercontent\.com/\S+/install\.sh \| bash", readme).group(0)
    # <wbr> only marks where a narrow box may wrap the address; it is not part of the copied text
    page = (SITE / "index.html").read_text(encoding="utf-8").replace("<wbr>", "")
    assert command in page


def test_every_anchor_has_its_section():
    """A link like #install or #step-7e lands on an element with that id, so no in-page link goes nowhere."""
    html = (SITE / "index.html").read_text(encoding="utf-8")
    ids = set(re.findall(r'\bid="([^"]+)"', html))
    for link in _page().links:
        if link.startswith("#"):
            assert link[1:] in ids, f"{link} has no element with that id"


def test_pages_workflow_publishes_the_site_folder():
    """GitHub Pages gets site/ as it is, from main only."""
    flow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "path: site" in flow and "branches: [main]" in flow


def test_top_bar_shows_the_app_icon_and_no_version():
    """The top bar is the phone app's arc reactor icon and the name, with no version beside it (the owner's choice)."""
    html = (SITE / "index.html").read_text(encoding="utf-8")
    bar = html[html.index('<header class="bar">'):html.index("</header>")]
    assert "img/favicon.svg" in bar and "data-version" not in bar
    # the icon is the launcher icon's reactor: its ten copper coils
    assert (SITE / "img" / "favicon.svg").read_text(encoding="utf-8").count('href="#coil"') == 10


def test_demo_videos_play_everywhere_and_stay_small():
    """Each of the three demo videos can autoplay (muted, inline), shows a poster first, offers AV1 then H.264, and
    the files stay small enough for a phone on mobile data (D282)."""
    html = (SITE / "index.html").read_text(encoding="utf-8")
    videos = re.findall(r"<video (.*?)>(.*?)</video>", html, re.S)
    assert len(videos) == 3
    for attrs, inside in videos:
        assert all(word in attrs for word in ("muted", "playsinline", 'preload="none"'))
        poster = re.search(r'poster="([^"]+)"', attrs).group(1)
        assert (SITE / poster).is_file()
        sources = re.findall(r'<source src="([^"]+)" type=\'?"?([^>]+?)[\'"]?>', inside)
        assert [src.endswith(".av1.mp4") for src, _ in sources] == [True, False]  # AV1 first, H.264 after
        assert "av01" in sources[0][1]
    total = sum(f.stat().st_size for f in (SITE / "video").iterdir())
    assert total < 20_000_000, f"site/video is {total / 1e6:.1f} MB"


def test_video_tool_says_only_lines_it_has(tmp_path):
    """Every line a video's story says or listens to is in the dialogue (a typo would only show 10 minutes into a
    recording), and the sandbox desktop's config puts the filmed screen and its rules in place (D283)."""
    from usertests.videos import desk, voices

    stories = (ROOT / "usertests" / "videos" / "scenes.py").read_text(encoding="utf-8")
    used = set(re.findall(r"""(?:speak|listen)\(\s*"([a-z0-9_]+)\"""", stories))
    used |= set(re.findall(r"""info\["([a-z0-9_]+)"\]""", stories))
    assert used and used <= set(voices.LINES), used - set(voices.LINES)
    desk.lua_config(tmp_path / "hypr.lua", 1.2, rules="-- a rule")
    config = (tmp_path / "hypr.lua").read_text()
    assert 'output = "DEMO"' in config and "scale = 1.2" in config and "-- a rule" in config
