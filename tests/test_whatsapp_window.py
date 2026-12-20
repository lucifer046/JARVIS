"""WhatsApp's window: where and when the assistant opens WhatsApp out of sight (v1.19, D204, F327), moved out of
test_whatsapp_flows.py to keep that file under the size limit. Every name is made up; nothing touches WhatsApp."""

import asyncio
import json

from jarvis.whatsapp import community
from tests.test_whatsapp_flows import setup_groups


def test_whatsapp_opens_at_start_on_the_first_empty_far_workspace(monkeypatch):
    """D204 (owner, 2026-11-29): at start WhatsApp opens out of sight on the first empty workspace from 5; not when
    no group is switched on (F327), when it is already open or connected, or when switched off."""
    from jarvis.core import config
    from jarvis.hands import hyprland
    from jarvis.services import whatsapp_window
    from jarvis.whatsapp.channel import Unavailable

    submitted = []

    class Gate:
        async def submit(self, action):
            submitted.append((action.kind, action.args, action.origin))
            said = "WhatsApp is open on workspace 6, out of sight."
            return type("Outcome", (), {"status": "done", "message": said})()

    published = []

    class Conv:
        gate, whatsapp = Gate(), None
        bus = type("Bus", (), {"publish": lambda self, event, **data: published.append(data["text"])})()

    monkeypatch.setattr(whatsapp_window, "host_registered", lambda: True)
    clients = [{"address": f"0x{n}", "class": "kitty", "title": "t", "workspace": {"name": str(n)}, "mapped": True}
               for n in (1, 2, 5, 7)]
    monkeypatch.setattr(hyprland, "SEND", lambda command: json.dumps(clients) if command == "j/clients" else "[]")
    # F327: it says what is missing (no group switched on), never "isn't set up" while the extension works
    assert asyncio.run(whatsapp_window.open_at_start(Conv())) == \
        "no WhatsApp groups are switched on yet (Settings → WhatsApp)"
    setup_groups()
    assert asyncio.run(whatsapp_window.open_at_start(Conv())) == "watch my groups is off"  # F244: nothing to open for
    assert submitted == []
    community.set_periodic(True, 5)
    assert asyncio.run(whatsapp_window.open_at_start(Conv())).startswith("WhatsApp is open on workspace 6")
    assert submitted == [("app.open", {"name": "WhatsApp", "workspace": "6", "quiet": True}, "whatsapp")]
    clients.append({"address": "0xa", "class": "chrome-web.whatsapp.com__-Profile_1", "title": "WhatsApp",
                    "workspace": {"name": "3"}, "mapped": True})
    # never moved; F466: not "already open" alone while the extension isn't connected
    assert asyncio.run(whatsapp_window.open_at_start(Conv())) == "already open, but its extension hasn't connected yet"
    # F466 (12-17 22:01): no host registered after a fresh install: said plainly (log and UI), nothing opened
    monkeypatch.setattr(whatsapp_window, "host_registered", lambda: False)
    assert asyncio.run(whatsapp_window.open_at_start(Conv())).startswith("WhatsApp can't reach Jarvis")
    assert published and "isn't set up" in published[0] and len(submitted) == 1
    monkeypatch.setattr(whatsapp_window, "host_registered", lambda: True)
    clients.pop()
    class Link:
        connected, page = True, True

        async def request(self, cmd, args=None, timeout=10, open_if_needed=True):
            assert cmd == "fresh" and not open_if_needed  # F440: a read-only look that never opens the app
            if not self.page:
                raise Unavailable("WhatsApp isn't open (not opened for background work)")
            return {"groups": []}

    Conv.whatsapp = Link()
    assert asyncio.run(whatsapp_window.open_at_start(Conv())) == "already connected"
    Conv.whatsapp.page = False  # F440: the extension connected from Chrome, but no WhatsApp page is open
    assert asyncio.run(whatsapp_window.open_at_start(Conv())).startswith("WhatsApp is open")
    submitted.pop()
    assert asyncio.run(whatsapp_window.open_at_start(Conv(), page_missing=True)).startswith("WhatsApp is open")
    submitted.pop()  # F376: connected, but the extension found no WhatsApp page
    Conv.whatsapp = None
    config.set_value("whatsapp.open_at_start", False)
    assert asyncio.run(whatsapp_window.open_at_start(Conv())) == "off"
    assert len(submitted) == 1
    assert whatsapp_window.far_workspace(5) == "6" and whatsapp_window.far_workspace(11) == "10"


def test_whatsapp_closed_while_watching_is_opened_again_after_a_while(monkeypatch):
    """F376 (owner, 12-11): with "Watch my groups" on, a WhatsApp closed later is opened again out of sight. Not at
    once (F38), not while it answers from a page (a tab), once in REOPEN_EVERY_S, never while watching is off."""
    from jarvis.services import whatsapp_window

    opened, clock = [], {"now": 1000.0}

    async def fake_open(conv, page_missing=False):
        opened.append(page_missing)
        return "WhatsApp is open on workspace 6, out of sight."

    class Conv:
        standby, whatsapp = False, type("Link", (), {"connected": True, "no_page": False})()

    monkeypatch.setattr(whatsapp_window, "open_at_start", fake_open)
    monkeypatch.setattr(whatsapp_window.time, "time", lambda: clock["now"])
    monkeypatch.setattr(whatsapp_window, "REOPENED", {"at": 0.0, "gone": 0.0})
    # F384: never quiet hours, whatever the real clock says (the test failed when run after 23:00)
    monkeypatch.setattr(community, "in_quiet_hours", lambda settings, hour, minute: False)
    setup_groups()
    community.set_periodic(True, 5)
    reopen = lambda: asyncio.run(whatsapp_window.reopen_if_closed(Conv()))  # noqa: E731
    assert reopen() == ""  # connected and answering from a page (an app or a tab): open
    Conv.whatsapp.no_page = True  # the last check found no WhatsApp page: closed
    assert reopen() == "" and opened == []  # found gone just now: not yet (F38)
    clock["now"] += whatsapp_window.REOPEN_AFTER_S
    assert reopen().startswith("WhatsApp is open") and opened == [True]
    assert reopen() == "" and len(opened) == 1  # one try in REOPEN_EVERY_S
    clock["now"] += whatsapp_window.REOPEN_EVERY_S
    community.set_periodic(False, 5)
    assert reopen() == "" and len(opened) == 1  # watching is off: it stays closed
    community.set_periodic(True, 5)
    Conv.whatsapp = type("Link", (), {"connected": False, "no_page": False})()  # Chrome closed altogether
    assert reopen().startswith("WhatsApp is open") and len(opened) == 2


def test_switching_watch_my_groups_on_opens_whatsapp_out_of_sight(monkeypatch):
    """F244: a check by itself never opens WhatsApp, so "Watch my groups" switched on with no window open would
    never check anything; switching it on opens WhatsApp as at start, and switching it off opens nothing."""
    from jarvis.ipc import whatsapp_commands
    from jarvis.services import whatsapp, whatsapp_window

    opened = []

    async def fake_open(conv):
        opened.append(conv)
        return "WhatsApp is open on workspace 6, out of sight."

    async def no_watch(enabled):
        return None

    monkeypatch.setattr(whatsapp_window, "open_at_start", fake_open)
    monkeypatch.setattr(whatsapp, "watch", no_watch)
    setup_groups()
    commands = whatsapp_commands.WhatsAppCommands()
    commands.conv = "the conversation"

    async def flip(enabled):
        answer = await commands.cmd_whatsapp_periodic({"enabled": enabled, "minutes": 5}, "cli")
        await asyncio.sleep(0)  # the open runs in the background
        return answer

    assert asyncio.run(flip(False)) == {"periodic": {"enabled": False, "minutes": 5}} and opened == []
    asyncio.run(flip(True))
    assert opened == ["the conversation"]


def test_changing_only_how_often_keeps_the_switch_and_starts_no_check(monkeypatch):
    """The web UI's "how often" (owner's request, 2026-12-18): changing only the interval saves it without a check
    now or a second WhatsApp window; the switch left without minutes keeps the interval (it used to reset to 5)."""
    import pytest

    from jarvis.ipc import whatsapp_commands
    from jarvis.services import whatsapp, whatsapp_window

    watched, opened = [], []

    async def fake_open(conv):
        opened.append(conv)
        return "open"

    async def fake_watch(enabled):
        watched.append(enabled)

    monkeypatch.setattr(whatsapp_window, "open_at_start", fake_open)
    monkeypatch.setattr(whatsapp, "watch", fake_watch)
    setup_groups()
    commands = whatsapp_commands.WhatsAppCommands()
    commands.conv = "the conversation"

    async def send(args):
        answer = await commands.cmd_whatsapp_periodic(args, "cli")
        await asyncio.sleep(0)  # the open runs in the background
        return answer

    asyncio.run(send({"enabled": True, "minutes": 5}))
    assert watched == [True] and len(opened) == 1
    assert asyncio.run(send({"enabled": True, "minutes": 30})) == {"periodic": {"enabled": True, "minutes": 30}}
    assert watched == [True] and len(opened) == 1  # no check now, no second open
    assert asyncio.run(send({"enabled": False})) == {"periodic": {"enabled": False, "minutes": 30}}
    assert watched == [True, False]
    with pytest.raises(ValueError, match="minutes must be one of"):
        asyncio.run(send({"enabled": False, "minutes": 7}))
