"""The browser heartbeat (v1.20, browser.md §3, Kayra B5): every `browser.heartbeat_s` seconds, which Chrome
profiles are connected through Open Browser Use. Every change is logged with the profile's name ("Work
connected", "Personal disconnected"), so a lost connection can be diagnosed afterwards (Kayra's B5 had no log).

Started by main.py; it never changes anything. After a suspend the next beat finds the real state (D57): no
connection is trusted from before.
"""

import asyncio
import base64
import contextlib
import json
import shutil
from pathlib import Path

from jarvis.actions import browser as browser_actions
from jarvis.actions import browser_recipes, share
from jarvis.browser import look, obu, page, profiles
from jarvis.browser import share as call_site
from jarvis.core import config, log, paths
from jarvis.core.events import Bus

logger = log.get("browser")


async def heartbeat(bus: Bus) -> None:
    """Check the connections forever (until cancelled); log and show every change. A profile that (re)connects
    gets its turn ended once (F93): a debugger left attached by an earlier run of Jarvis, or before Chrome's
    extension reconnected, would otherwise keep Chrome's "started debugging" bar on every tab."""
    loop = asyncio.get_running_loop()
    connected: set[str] = set()
    while True:
        before = connected
        connected, changes = await loop.run_in_executor(None, obu.heartbeat, connected)
        for change in changes:
            logger.info("browser: %s", change)
            bus.publish("log", level="info", text=f"browser: {change}")
        for directory in sorted(connected - before):
            with contextlib.suppress(obu.Unavailable):
                await loop.run_in_executor(None, obu.end_turn, directory)
        await asyncio.sleep(max(5.0, float(config.get("browser.heartbeat_s"))))


async def end_all() -> None:
    """At shutdown: end Open Browser Use's turn in every profile, so nothing stays attached after Jarvis (F93)."""
    await asyncio.get_running_loop().run_in_executor(None, obu.end_turns)


# ---------- browser setup (D245: the Browser page's setup checklist) ----------

# the same places setup.py writes to (Chrome reads its native-messaging hosts there, for every profile)
CHROME_HOSTS = Path.home() / ".config" / "google-chrome" / "NativeMessagingHosts"
OBU_HOST_FILE = "com.ifuryst.open_browser_use.extension.json"  # setup.py install_browser
WHATSAPP_HOST_FILE = "com.jarvis.whatsapp.json"                # setup.py --whatsapp
WHATSAPP_EXTENSION = Path(__file__).resolve().parents[2] / "extension" / "jarvis-whatsapp"  # code, not user data


def setup_status() -> dict:
    """What browser control still needs, step by step (read only): Chrome installed, the open-browser-use program,
    Chrome linked to it, and for WhatsApp the host registered and where its extension folder is. The profiles and
    which have the extension are in page_status's "profiles"."""
    try:
        program = bool(obu.binary())
    except obu.Unavailable:
        program = False
    return {"chrome": bool(shutil.which(obu.BROWSERS["chrome"])), "program": program,
            "linked": (CHROME_HOSTS / OBU_HOST_FILE).is_file(), "store": obu.STORE_URL,
            "whatsapp_host": (CHROME_HOSTS / WHATSAPP_HOST_FILE).is_file(),
            "whatsapp_folder": str(WHATSAPP_EXTENSION)}


# ---------- the "Screen & browser" web page (v1.23) ----------

def page_status() -> dict:
    """Everything the Screen & browser page shows, read now (blocking: run it in a worker thread):
    profiles (and which are connected), Jarvis's own tabs, recipes, the last benchmark run, the share trace, and
    the setup checklist (D245)."""
    try:
        live = {row["directory"] for row in obu.connected()}
        tabs = [{"profile": d, "title": page.clean_text(str(t.get("title") or ""))[:80],
                 "url": page.mask_url(str(t.get("url") or ""))[:120]}
                for d in sorted(live) for t in obu.session_tabs(d)]
        problem = ""
    except obu.Unavailable as error:
        live, tabs, problem = set(), [], str(error)
    found = [{"browser": p.label.split(" (")[0], "name": p.name, "folder": p.directory, "obu": p.obu,
              "connected": p.browser == "chrome" and p.directory in live} for p in profiles.every()]
    default = profiles.default()
    results = paths.folder("data") / "browser-bench-results.jsonl"
    lines = results.read_text(encoding="utf-8").splitlines()[-40:] if results.exists() else []
    rows = [json.loads(line) for line in lines]
    last_run = [r for r in rows if r.get("run") == rows[-1].get("run")] if rows else []  # the newest run's rows
    trace = paths.folder("logs") / "share-trace.json"
    return {"profiles": found, "default": default.name if default else "", "tabs": tabs, "problem": problem,
            "recipes": [{"name": n, "steps": len(r["steps"]), "start": page.mask_url(r["start"])[:80]}
                        for n, r in sorted(browser_recipes.load().items())],
            "bench": last_run, "picker": call_site.picker_status(), "sharing": share.STATE["sharing"],
            "trace": json.loads(trace.read_text(encoding="utf-8")) if trace.exists() else None,
            "setup": setup_status()}


def look_now() -> dict:
    """An annotated screenshot of the tab Jarvis is driving, for the page (it stays on this computer)."""
    profile, tab = browser_actions._current()
    shot = look.look(profile, tab)
    title = str(obu.evaluate(profile, tab, "document.title + '\\n' + location.href") or "\n").split("\n")
    return {"image": "data:image/jpeg;base64," + base64.b64encode(shot.image).decode(),
            "legend": page.clean_text(shot.legend()).splitlines(), "title": title[0][:80],
            "url": page.mask_url(title[1] if len(title) > 1 else "")[:120], "width": shot.width, "height": shot.height}
