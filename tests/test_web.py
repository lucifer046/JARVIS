"""Web UI server: login, every security check, commands over /api, and live events over /ws."""

import asyncio

import aiohttp

import main
from jarvis.core import config, paths
from jarvis.ipc import web


def run_with_web(check):
    """Start a real daemon with its web UI on a free port, run async `check(base_url)`, then stop it."""
    async def scenario():
        paths.ensure()
        config.write_default_file()
        config.set_value("ui.port", 0)  # any free port, so tests never clash with a running Jarvis
        daemon = main.Daemon()
        task = asyncio.create_task(daemon.run())
        for _ in range(200):
            if web.port_file().exists() and daemon.state.state != "starting":  # ready, not only listening
                break
            await asyncio.sleep(0.02)
        try:
            return await check(f"http://127.0.0.1:{web.port_file().read_text()}")
        finally:
            daemon.stop.set()
            await task

    return asyncio.run(scenario())


HEADERS = {"X-Jarvis": "1"}


def session() -> aiohttp.ClientSession:
    """A client that keeps cookies from 127.0.0.1 (aiohttp refuses cookies from IP addresses by default)."""
    return aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True))


async def login(session: aiohttp.ClientSession, base: str) -> None:
    """Log in the way the page does: POST the token, get the cookie."""
    async with session.post(f"{base}/api/login", json={"token": web.ui_token()}, headers=HEADERS) as r:
        assert r.status == 200


def test_security_checks(capsys):
    async def check(base):
        async with session() as s:
            async with s.get(f"{base}/") as r:  # the page itself is public and locked down by CSP
                assert r.status == 200 and "script-src 'self'" in r.headers["Content-Security-Policy"]
            async with s.get(f"{base}/api/status") as r:
                assert r.status == 401  # no cookie
            async with s.get(f"{base}/", headers={"Host": "evil.com"}) as r:
                assert r.status == 403  # DNS rebinding
            async with s.post(f"{base}/api/login", json={"token": web.ui_token()},
                              headers={**HEADERS, "Origin": "http://evil.com"}) as r:
                assert r.status == 403  # another website
            async with s.post(f"{base}/api/login", json={"token": web.ui_token()}) as r:
                assert r.status == 403  # no X-Jarvis header (CSRF)
            async with s.post(f"{base}/api/login", json={"token": "wrong"}, headers=HEADERS) as r:
                assert r.status == 401
            await login(s, base)
            async with s.get(f"{base}/api/status") as r:
                assert r.status == 200 and (await r.json())["result"]["state"] == "idle"
            async with s.post(f"{base}/api/bogus", json={}, headers=HEADERS) as r:
                assert r.status == 404
            async with s.post(f"{base}/api/set", json={"key": "nope"}, headers=HEADERS) as r:
                assert r.status == 400  # bad arguments: an error reply, the daemon keeps running

    run_with_web(check)


def test_websocket_events(capsys):
    async def check(base):
        async with session() as s:
            await login(s, base)
            async with s.ws_connect(f"{base}/ws", headers={"Origin": base}) as ws:
                assert (await ws.receive_json())["event"] == "snapshot"
                async with s.post(f"{base}/api/ask", json={"text": "hello"}, headers=HEADERS) as r:
                    assert (await r.json())["ok"]
                seen = []
                while not seen or seen[-1].get("state") != "idle":
                    seen.append(await asyncio.wait_for(ws.receive_json(), 5))
                return seen

    seen = run_with_web(check)
    assert [e["state"] for e in seen if e["event"] == "state"] == ["thinking", "speaking", "idle"]
    assert any(e["event"] == "turn" and e["origin"] == "ui" for e in seen)


def test_built_ui_is_served_with_its_assets(capsys):
    """The Vue build (ui/web/dist) is served at / and /assets; without a build, / explains how to make one.

    / must never be cached: an open page finds a new build by fetching / again (D117, jarvis.js checkBuild).
    """
    async def check(base):
        async with session() as s:
            async with s.get(f"{base}/") as r:
                page, cache = await r.text(), r.headers.get("Cache-Control")
            if not web.DIST.joinpath("index.html").exists():
                return page, cache, None
            asset = next((web.DIST / "assets").glob("index-*.js")).name
            async with s.get(f"{base}/assets/{asset}") as r:
                return page, cache, (r.status, r.headers.get("Content-Security-Policy"))

    page, cache, asset = run_with_web(check)
    assert cache == "no-store"
    if asset is None:
        assert "isn't built yet" in page
    else:
        assert '<div id="app">' in page and asset[0] == 200 and "script-src 'self'" in asset[1]



def test_no_vue_file_has_a_static_style_attribute():
    """F37: the CSP (style-src 'self') refuses inline style attributes inside Vue's static HTML; use classes,
    data attributes or :style bindings instead."""
    import re
    from pathlib import Path

    folder = Path(__file__).resolve().parents[1] / "ui" / "web" / "src"
    offenders = [f"{file.name}: {m.group(0)}" for file in folder.rglob("*.vue")
                 for m in re.finditer(r'(?<![:\w-])style="[^"]*"', file.read_text(encoding="utf-8"))]
    assert offenders == []


def test_choices_and_times_use_the_deck_s_own_pickers():
    """D275: a choice from a list is components/Dropdown.vue, never the browser's <select> (its system list looked
    foreign); D260: a time is components/TimeField.vue, never <input type="time">. Comments may name them."""
    import re
    from pathlib import Path

    folder = Path(__file__).resolve().parents[1] / "ui" / "web" / "src"
    offenders = []
    for file in folder.rglob("*.vue"):
        code = re.sub(r"<!--.*?-->", "", file.read_text(encoding="utf-8"), flags=re.S)
        code = re.sub(r"(?<!:)//[^\n]*", "", code)  # script comments too (never an address's "://")
        offenders += [f"{file.name}: {m.group(0)}" for m in re.finditer(r'<select[\s>]|type="time"', code)]
    assert offenders == []


def test_removing_or_deleting_asks_first():
    """D262: a single click used to remove a phone at once. Every removal, deletion, cancel and key overwrite in the
    web UI asks through the deck's confirm box (components/Confirm.vue) before it calls Jarvis."""
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "ui" / "web" / "src"
    asks = {  # page -> (the command it sends, the function that must ask before it)
        "pages/Devices.vue": ('"device_revoke", { id: device.id }', "areYouSure("),
        "pages/Memory.vue": ('"memory_delete"', "confirm("),
        "pages/System.vue": ('"task_cancel"', "confirm("),
        "pages/Settings.vue": ('"set_secret"', "confirm("),
        "pages/Agents.vue": ('act("agent.close"', "confirm("),
    }
    for page, (command, ask) in asks.items():
        text = (src / page).read_text()
        assert "components/Confirm.vue" in text, page
        call = text.index(command)
        assert ask in text[max(0, call - 400):call], f"{page} sends {command} without asking"
    memory = (src / "pages/Memory.vue").read_text()
    assert memory.index("confirm(", memory.index("async function remove(")) < memory.index('"unlearn"')
    settings = (src / "pages/Settings.vue").read_text()
    assert "removeName(n)" in settings and "saveVocab(data.vocab.filter((x) => x !== n))" not in settings
    assert "<Confirm />" in (src / "App.vue").read_text()
    for vue in src.rglob("*.vue"):  # the browser's own confirm box is never used
        assert "window.confirm" not in vue.read_text(), vue.name


def test_the_web_ui_s_port_is_one_no_other_program_gets_by_chance():
    """D223: not a well-known development port (8765 was), and below the range Linux hands out by itself (32768+)."""
    from pathlib import Path

    port = config.DEFAULTS["ui"]["port"]
    assert 10000 < port < 32768
    services = Path("/etc/services")
    if services.exists():  # the registered services on this machine
        assert f"\t{port}/" not in services.read_text() and f" {port}/" not in services.read_text()


def test_the_port_is_waited_for_after_a_restart(monkeypatch):
    """F324: right after a restart something held 28653 for a moment and Jarvis came back on another port, which the
    open web UI never found. Now the configured port is tried for a few seconds first."""
    import socket

    from jarvis.core.events import Bus
    from jarvis.ipc import web as web_module

    monkeypatch.setattr(web_module, "PORT_WAIT_S", 0.05)
    holder = socket.socket()
    holder.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    holder.bind(("127.0.0.1", 0))
    holder.listen()
    wanted = holder.getsockname()[1]

    async def run():
        ui = web_module.WebUI({}, Bus(), lambda: {}, wanted)
        asyncio.get_running_loop().call_later(0.2, holder.close)  # the other program lets go after 0.2 s
        port = await ui.start()
        await ui.stop()
        return port

    assert asyncio.run(run()) == wanted


def test_tests_never_use_the_real_web_ui_port():
    assert config.get("ui.port") == 0  # conftest (F324)


def test_every_shown_command_has_a_copy_button():
    """F354: a command shown to be run (the firewall's "sudo ufw allow …", "python run.py") had to be selected by hand.
    No page shows a bare <code> any more: commands go through CopyCode, and both answer readers copy code blocks."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "ui"
    src = root / "web" / "src"
    bare = [f"{vue.name}: {line.strip()[:60]}" for vue in src.rglob("*.vue") if vue.name != "CopyCode.vue"
            for line in vue.read_text(encoding="utf-8").splitlines()
            if "<code" in line and "Copy" not in line and "copy(" not in line]
    # the browser setup steps keep their own Copy button on the line after the code box
    assert all(line.startswith("BrowserSetup.vue") for line in bare), bare
    assert "export async function copyText" in (src / "jarvis.js").read_text(encoding="utf-8")
    assert "codecopy" in (src / "Reader.vue").read_text(encoding="utf-8")
    assert "codeText.copy()" in (root / "quickshell" / "ReaderBlock.qml").read_text(encoding="utf-8")


def test_help_text_is_short_and_more_links_land():
    """D293: help notes under a card are short (they ran to 539 characters), show no decision numbers, and every
    `More` link names a heading that exists in the user manual (the website's reader uses GitHub's heading ids)."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    src = root / "ui" / "web" / "src"
    long_notes, internal, parts = [], [], set()
    for file in src.rglob("*.vue"):
        code = re.sub(r"<!--.*?-->", "", file.read_text(encoding="utf-8"), flags=re.S)
        parts |= set(re.findall(r"manual\('([\w-]+)'\)", code))
        for m in re.finditer(r'<p class="(?:faint|muted)[^"]*small[^"]*"[^>]*>(.*?)</p>', code, re.S):
            text = " ".join(re.sub(r"<[^>]+>|\{\{.*?\}\}", "", m.group(1), flags=re.S).split())  # {{ }} may span lines
            if len(text) > 160:
                long_notes.append(f"{file.name}: {text[:60]}…")
            if re.search(r"\bD\d{2,3}\b", text):
                internal.append(f"{file.name}: {text[:60]}…")
    assert long_notes == [] and internal == [], (long_notes, internal)
    # the manual's heading ids, as GitHub makes them (site/src/docs.js slugify)
    ids = set()
    for line in (root / "docs" / "USER-MANUAL.md").read_text(encoding="utf-8").splitlines():
        heading = re.match(r"#+\s+(.*)", line)
        if heading:
            words = re.sub(r"[*`]", "", heading.group(1)).strip().lower()
            ids.add(re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", words)))
    assert parts and parts <= ids, parts - ids
