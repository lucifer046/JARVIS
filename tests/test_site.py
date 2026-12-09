"""The public website in site/ (D281, D284), a Vue app with one route per page: every page the top bar names has a
route and a component, every link in the app lands on a route (and its #part on an element of that page), every
docs-reader link names a document that exists, nothing is loaded from other servers, the build serves clean
addresses on GitHub Pages, and the install command is the README's. Reads only the project folder; needs no network
and no build."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
SRC = SITE / "src"
VUE = sorted(SRC.rglob("*.vue"))


def _text(path):
    return path.read_text(encoding="utf-8")


def _routes():
    """router.js: route path -> the page's component file ("/docs/:slug" included)."""
    js = _text(SRC / "router.js")
    imports = dict(re.findall(r'import (\w+) from "\./(pages/\w+\.vue)";', js))
    routes = {}
    for path, component in re.findall(r'\{ path: "([^"]+)", component: ([^,]+),', js):
        lazy = re.search(r'import\("\./(pages/\w+\.vue)"\)', component)
        routes[path] = SRC / (lazy.group(1) if lazy else imports[component.strip()])
    return routes


def _docs():
    """The docs reader's documents (src/meta.js DOCS): slug -> file in the repository."""
    return dict(re.findall(r'"([a-z-]+)": \{ file: "([^"]+)"', _text(SRC / "meta.js")))


def _pages():
    """The pages' addresses (src/meta.js PAGES)."""
    meta = _text(SRC / "meta.js")
    return re.findall(r'^  "(/[a-z]*)": \{', meta[meta.index("PAGES"):meta.index("DOCS")], re.M)


def _ids(page):
    """Every id on a page: its component and the components it uses."""
    html = _text(page)
    for name in re.findall(r'import \w+ from "\.\./components/(\w+\.vue)";', html):
        html += _text(SRC / "components" / name)
    return set(re.findall(r'\bid="([^"]+)"', html))


def test_every_page_has_a_route_and_a_component():
    """The home page, one route per top-bar link and the docs reader, each with its component (D284)."""
    routes = _routes()
    assert {"/", "/features", "/install", "/download", "/use", "/help", "/docs", "/docs/:slug"} <= set(routes)
    for path, file in routes.items():
        assert file.is_file(), f"{path}: {file} is missing"
    bar = re.findall(r'\["(/[a-z]+)", "\w+"\]', _text(SRC / "App.vue"))
    assert bar and set(bar) <= set(routes), "every top-bar link is a route"


def test_every_link_lands():
    """A RouterLink's address is a route (/docs/<name> a known document), and its #part is an element of that page."""
    routes, docs = _routes(), _docs()
    for file in VUE:
        for to in re.findall(r'<RouterLink[^>]*?\sto="([^"]+)"', _text(file)):
            path, _, part = to.partition("#")
            if path.startswith("/docs/"):
                assert path[len("/docs/"):] in docs, f"{file.name}: {to}: the reader has no such document"
                continue
            assert path in routes, f"{file.name}: {to} is not a route"
            if part:
                assert part in _ids(routes[path]), f"{file.name}: {to} has no element with that id"


def test_reader_documents_exist():
    """Every document the reader offers is a file in the repository (it fetches the same path from main)."""
    docs = _docs()
    assert {"readme", "user-manual", "features", "changelog"} <= set(docs)
    for slug, file in docs.items():
        assert (ROOT / file).is_file(), f"{slug}: {file} is not in the repository"


def test_nothing_loaded_from_other_servers():
    """Scripts, styles, fonts and icons come from the site itself: no CDN, no outside fonts, no trackers. The only
    libraries are Vue, Vue Router and markdown-it, bundled by Vite."""
    html = _text(SITE / "index.html")
    # what the browser loads: scripts, and links that style, preload or give the icon (not canonical, sitemap …)
    loaded = re.findall(r'<script[^>]*?src="([^"]+)"', html)
    loaded += re.findall(r'<link rel="(?:stylesheet|preload|modulepreload|icon)"[^>]*?href="([^"]+)"', html)
    for address in loaded:
        assert not address.startswith(("http:", "https:", "//")), address
    for sheet in (SRC / "styles").glob("*.css"):
        for url in re.findall(r'url\("([^"]+)"\)', _text(sheet)):
            assert not url.startswith(("http", "//")), url
            assert (sheet.parent / url).resolve().is_file(), f"{url} is missing"
    for file in [*VUE, *SRC.glob("*.js")]:
        assert not re.search(r'from "(https?:)?//', _text(file)), f"{file.name} imports from another server"
    package = json.loads(_text(SITE / "package.json"))
    assert set(package["dependencies"]) == {"vue", "vue-router", "markdown-it"}
    assert (SITE / "package-lock.json").is_file(), "the build installs exactly the locked versions (npm ci)"


def test_clean_addresses_work_on_pages():
    """Built for /JARVIS/ with clean addresses: each page its own folder, any other address the app's 404.html."""
    assert 'base: "/JARVIS/"' in _text(SITE / "vite.config.js")
    assert "createWebHistory(import.meta.env.BASE_URL)" in _text(SRC / "main.js")
    assert '"404.html"' in _text(SITE / "prerender.js")


def test_every_page_and_document_is_prerendered_for_search_and_ai():
    """D288: the build writes every page and document as real HTML (status 200 on Pages, readable without
    JavaScript), the sitemap lists them, and each copy gets its own words in the tags the build swaps."""
    build = _text(SITE / "package.json")
    assert "--ssr src/entry-server.js" in build and "node prerender.js" in build
    pages = _pages()
    assert set(pages) >= {"/", "/features", "/install", "/download", "/use", "/help", "/docs"}
    assert set(pages) <= set(_routes())  # every page the build writes is a route
    prerender = _text(SITE / "prerender.js")
    assert "Object.keys(PAGES)" in prerender and "Object.keys(DOCS)" in prerender and "sitemap.xml" in prerender
    # the tags the build swaps per page are all in index.html (a lost one would make the build fail)
    html = _text(SITE / "index.html")
    for tag in ("<title>", '<meta name="description" content="', '<meta property="og:title" content="',
                '<meta property="og:description" content="', '<meta property="og:url" content="',
                '<link rel="canonical" href="', '<div id="app"></div>'):
        assert tag in html, tag
    assert 'application/ld+json' in html and '"SoftwareApplication"' in html  # structured data for search


def test_link_preview_picture_is_small_and_named():
    """The link-preview picture exists, is 1200 x 630 and under 100 KB, and the page names it (usertests/site_og.py)."""
    picture = SITE / "public" / "img" / "og.jpg"
    assert picture.is_file() and picture.stat().st_size < 100_000
    head = picture.read_bytes()
    assert head[:2] == b"\xff\xd8"  # a JPEG
    html = _text(SITE / "index.html")
    assert "https://lucifer046.github.io/JARVIS/img/og.jpg" in html
    assert '<meta property="og:image:width" content="1200">' in html and 'og:image:height" content="630"' in html


def test_ai_tools_get_an_llms_txt_that_points_at_real_pages():
    """public/llms.txt (llmstxt.org): a title, a summary, and links to the site's pages and documents."""
    text = _text(SITE / "public" / "llms.txt")
    assert text.startswith("# Jarvis\n") and "\n> " in text
    site = "https://lucifer046.github.io/JARVIS/"
    for path in _pages():
        if path != "/docs":
            assert site + (path[1:] + "/" if path != "/" else "") in text, path


def test_pages_workflow_builds_and_publishes_the_site():
    """GitHub Pages gets the built site, from main only."""
    flow = _text(ROOT / ".github" / "workflows" / "pages.yml")
    assert "branches: [main]" in flow and "npm ci" in flow and "npm run build" in flow and "path: site/dist" in flow
    assert '"docs/*.md"' in flow  # a changed document rebuilds the pages it is drawn into (D288)
    # F361: deploying in the upload's own job found no artifact (GitHub's list lagged); deploy is its own job
    assert "  build:\n" in flow and "  deploy:\n    needs: build" in flow


def test_copy_buttons_have_a_command():
    """Each Copy button sits in a command box with the code it copies (motion.js reads the box's <code>)."""
    for file in VUE:
        html = _text(file)
        boxes = re.findall(r'<div class="cmd[^"]*">(.*?)</div>', html, re.S)
        assert html.count('class="copy"') == len(boxes), file.name
        for box in boxes:
            assert "<code>" in box and 'class="copy"' in box


def test_install_command_matches_the_readme():
    """The site's one-line install is the README's, so the two never drift apart."""
    readme = _text(ROOT / "README.md")
    command = re.search(r"curl -fsSL https://raw\.githubusercontent\.com/\S+/install\.sh \| bash", readme).group(0)
    # <wbr> only marks where a narrow box may wrap the address; it is not part of the copied text
    for name in ("Home.vue", "Install.vue", "Download.vue"):
        assert command in _text(SRC / "pages" / name).replace("<wbr>", ""), name


def test_top_bar_shows_the_app_icon_and_no_version():
    """The top bar is the phone app's arc reactor icon and the name, with no version beside it (the owner's choice)."""
    app = _text(SRC / "App.vue")
    bar = app[app.index('<header class="bar"'):app.index("</header>")]
    assert "img/favicon.svg" in bar and "release" not in bar
    # the icon is the launcher icon's reactor: its ten copper coils
    assert _text(SITE / "public" / "img" / "favicon.svg").count('href="#coil"') == 10


def test_demo_videos_play_everywhere_and_stay_small():
    """Each of the three demo videos plays inline, shows a poster first, offers AV1 then H.264, and the files stay
    small enough for a phone on mobile data (D282). Sound is on by default (no muted attribute; D290), the player
    falls back to muted only when the browser refuses sound, and its seek bar can jump anywhere."""
    html = _text(SRC / "components" / "DemoPlayer.vue")
    videos = re.findall(r"<video (.*?)>(.*?)</video>", html, re.S)
    assert len(videos) == 3
    folder = SITE / "public" / "video"
    for attrs, inside in videos:
        assert all(word in attrs for word in ("playsinline", 'preload="none"', "data-length="))
        assert "muted" not in attrs
        poster = re.search(r':poster="`\$\{video\}([^`]+)`"', attrs).group(1)
        assert (folder / poster).is_file()
        sources = re.findall(r'<source :src="`\$\{video\}([^`]+)`" type=\'?"?([^>]+?)[\'"]?>', inside)
        assert [src.endswith(".av1.mp4") for src, _ in sources] == [True, False]  # AV1 first, H.264 after
        assert "av01" in sources[0][1]
        assert all((folder / src).is_file() for src, _ in sources)
    assert 'type="range"' in html and "data-seek" in html and "data-time" in html  # jump to any moment
    assert "NotAllowedError" in html and '"pointerdown", "keydown"' in html  # muted only until the first gesture
    total = sum(f.stat().st_size for f in folder.iterdir())
    assert total < 20_000_000, f"site/public/video is {total / 1e6:.1f} MB"


def test_video_tool_says_only_lines_it_has(tmp_path):
    """Every line a video's story says or listens to is in the dialogue (a typo would only show 10 minutes into a
    recording), and the sandbox desktop's config puts the filmed screen and its rules in place (D283)."""
    from usertests.videos import desk, voices

    stories = (ROOT / "usertests" / "videos" / "scenes.py").read_text(encoding="utf-8")
    used = set(re.findall(r"""(?:speak|listen)\(\s*"([a-z0-9_]+)\"""", stories))
    used |= set(re.findall(r"""info\["([a-z0-9_]+)"\]""", stories))
    used.discard("_name")  # the person's name, kept with the lines (D289), not a line
    assert used and used <= set(voices.LINES), used - set(voices.LINES)
    # the only blanks in the lines are the name and the greeting; nobody's real name is written in them (D289)
    blanks = {b for _, text in voices.LINES.values() for b in re.findall(r"\{(\w+)\}", text)}
    assert blanks == {"name", "greeting"}
    desk.lua_config(tmp_path / "hypr.lua", 1.2, rules="-- a rule")
    config = (tmp_path / "hypr.lua").read_text()
    assert 'output = "DEMO"' in config and "scale = 1.2" in config and "-- a rule" in config


def test_video_greeting_matches_the_deck():
    """The spoken greeting follows the deck's clock rule (greeting() in ui/web/src/jarvis.js), so the voice never
    says "Good evening" over a deck that says "Good morning" (it did when the videos were filmed in the morning)."""
    from usertests.videos import voices

    said = {hour: voices.greeting(hour) for hour in (0, 4, 5, 11, 12, 16, 17, 23)}
    assert said == {0: "Good evening", 4: "Good evening", 5: "Good morning", 11: "Good morning",
                    12: "Good afternoon", 16: "Good afternoon", 17: "Good evening", 23: "Good evening"}
    deck = _text(ROOT / "ui" / "web" / "src" / "jarvis.js")
    assert 'hour < 5 ? "Good evening" : hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon"' in deck


def test_video_waits_for_opencode_to_finish(tmp_path):
    """The desktop demo waits for OpenCode's own "idle" in its session database before Jarvis says it finished. A
    quiet test file was not enough: Jarvis spoke while OpenCode was still running the tests and writing its answer."""
    import sqlite3

    from usertests.videos import scenes

    home = tmp_path / "home"
    assert not scenes.opencode_done(home, 100.0)  # no database yet
    db = home / ".local" / "share" / "opencode" / "opencode.db"
    db.parent.mkdir(parents=True)
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE session_message (id TEXT, type TEXT, time_created INTEGER)")
        con.execute("INSERT INTO session_message VALUES ('a', 'assistant', 101000), ('b', 'idle', 90000)")
    assert not scenes.opencode_done(home, 100.0)  # an older session's idle does not count
    with sqlite3.connect(db) as con:
        con.execute("INSERT INTO session_message VALUES ('c', 'idle', 130000)")
    assert scenes.opencode_done(home, 100.0)
    db.write_text("not a database")  # another layout or a damaged file: keep waiting, never crash
    assert not scenes.opencode_done(home, 100.0)


def test_credit_shows_the_developers_photo():
    """The Built by panel shows the developer's photo (from their GitHub profile's README, the owner's choice): a small
    file in public/img, addressed through the base URL, with alternative text."""
    app = _text(SRC / "App.vue")
    credit = app[app.index('<section class="credit"'):app.index("</section>", app.index('<section class="credit"'))]
    assert 'class="credit-photo" :src="`${base}img/developer.jpg`"' in credit and 'alt="' in credit
    # the name line is exactly the text the owner made public (D292), so the privacy check lets only it through
    import privacy_check

    name = re.search(r'<p class="credit-name">[^<]*</p>', credit).group(0)
    assert name in privacy_check.PUBLIC_TEXT
    photo = SITE / "public" / "img" / "developer.jpg"
    assert photo.is_file() and photo.stat().st_size < 60_000


def test_local_server_sends_byte_ranges(tmp_path):
    """usertests/site.py answers a Range request with 206 and just those bytes, as GitHub Pages does: without it the
    demo videos' seek bar can't move when the site is checked locally (Chrome treats the video as unseekable)."""
    import http.client
    import threading

    from usertests import site

    (tmp_path / "v.bin").write_bytes(bytes(range(200)))
    old = site.DIST
    site.DIST = tmp_path
    try:
        handler = lambda *a: site._Handler(*a, directory=str(tmp_path))  # noqa: E731
        server = site.http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        con = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        con.request("GET", "/JARVIS/v.bin", headers={"Range": "bytes=10-19"})
        answer = con.getresponse()
        assert answer.status == 206 and answer.read() == bytes(range(10, 20))
        assert answer.getheader("Content-Range") == "bytes 10-19/200"
        con.request("GET", "/JARVIS/v.bin")
        whole = con.getresponse()
        assert whole.status == 200 and whole.getheader("Accept-Ranges") == "bytes" and len(whole.read()) == 200
        server.shutdown()
    finally:
        site.DIST = old
