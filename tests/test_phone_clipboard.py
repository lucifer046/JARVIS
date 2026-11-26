"""The PC's clipboard on the phone, automatically (D180, docs/planning/clipboard-sync.md).

The filter (secrets, private windows, empty, too long, unchanged), the long-poll, the per-phone switch (on needs the
fingerprint, off doesn't) and the route. No real clipboard, window or phone: all faked.
"""

import asyncio
import json
import time

import pytest
from test_phone import pair, sign
from test_phone_server import auth, run_phone

from jarvis.hands import keymouse, tools
from jarvis.ipc import devices, phone_clipboard
from jarvis.ipc.commands import Commands
from tests.test_conversation import quiet_conversation


@pytest.fixture
def desk(monkeypatch):
    """A fake clipboard, its types and the window in front."""
    state = {"text": "hello from the PC", "types": ["text/plain"], "front": "code: notes.md"}
    monkeypatch.setattr(keymouse, "clipboard", lambda: state["text"])
    monkeypatch.setattr(phone_clipboard, "_types", lambda: state["types"])
    monkeypatch.setattr(phone_clipboard, "_front", lambda: state["front"])
    return state


# ---------- the filter ----------

def test_a_copy_is_offered(desk):
    feed = phone_clipboard.Feed()
    assert feed.take_copy() is True and (feed.seq, feed.text) == (1, "hello from the PC")


@pytest.mark.parametrize("change", [
    {"types": ["text/plain", "x-kde-passwordManagerHint"]},  # the password manager says it is secret
    {"front": "KeePassXC: Personal.kdbx"},  # a private window is in front
    {"front": "chrome: HDFC NetBanking - Google Chrome"},
    {"text": ""},  # nothing, or a picture
    {"text": "x" * 100_001},  # too long
])
def test_secrets_and_odd_copies_are_skipped(desk, change):
    desk.update(change)
    feed = phone_clipboard.Feed()
    assert feed.take_copy() is False and feed.seq == 0


def test_the_same_text_twice_is_one_copy(desk):
    feed = phone_clipboard.Feed()
    feed.take_copy()
    assert feed.take_copy() is False and feed.seq == 1


def test_the_text_never_reaches_a_log(desk, caplog):
    desk["text"] = "hunter2-secret-text"
    with caplog.at_level("DEBUG"):
        phone_clipboard.Feed().take_copy()
    assert "hunter2" not in caplog.text


# ---------- the long-poll ----------

def test_the_long_poll_answers_at_once_waits_and_times_out(desk):
    async def scenario():
        feed = phone_clipboard.Feed()
        feed.take_copy()
        at_once = await feed.next(0, timeout=1)
        nothing = await feed.next(1, timeout=0.05)
        waiting = asyncio.create_task(feed.next(1, timeout=2))
        await asyncio.sleep(0.05)
        desk["text"] = "a new copy"
        feed.take_copy()
        return at_once, nothing, await waiting

    at_once, nothing, waited = asyncio.run(scenario())
    assert (at_once["seq"], at_once["text"]) == (1, "hello from the PC")
    assert (nothing["seq"], nothing["text"]) == (1, None)
    assert (waited["seq"], waited["text"]) == (2, "a new copy")


def test_a_phone_that_just_started_learns_the_number_without_getting_an_old_copy(desk):
    """After a phone restart (after=-1) the copy already there is not pasted again."""
    async def scenario():
        feed = phone_clipboard.Feed()
        feed.take_copy()
        return feed, await feed.next(-1, timeout=1)

    feed, first = asyncio.run(scenario())
    assert first == {"boot": feed.boot, "seq": 1, "text": None}


def test_after_a_pc_restart_the_phone_gets_the_new_copies(desk):
    """The PC's numbers start again at 1 after a restart: a phone still at 57 from before gets the copy anyway."""
    async def scenario():
        feed = phone_clipboard.Feed()
        feed.take_copy()
        return feed, await feed.next(57, boot="an-older-run", timeout=1)

    feed, answer = asyncio.run(scenario())
    assert answer == {"boot": feed.boot, "seq": 1, "text": "hello from the PC"}


# ---------- the switch and the route ----------

def test_on_needs_the_fingerprint_and_off_does_not():
    device = pair("mine")
    commands = Commands(quiet_conversation(), lambda: {}, asyncio.Event())
    with pytest.raises(PermissionError):
        asyncio.run(commands.cmd_clipboard_sync({"on": True}, f"remote:{device['device_id']}"))
    asyncio.run(commands.cmd_clipboard_sync({"on": True}, f"signed:{device['device_id']}"))
    assert devices.get(device["device_id"]).clipboard_sync is True
    asyncio.run(commands.cmd_clipboard_sync({"on": False}, f"remote:{device['device_id']}"))
    assert devices.get(device["device_id"]).clipboard_sync is False


def test_the_route_refuses_a_phone_without_the_switch_and_serves_one_with_it(desk):
    async def check(client, server, conv):
        mine = pair("mine")
        off = (await client.get("/api/clipboard/next?after=0", headers=auth(mine["token"]))).status
        devices.set_clipboard_sync(mine["device_id"], True)
        server.clipboard.take_copy()
        r = await client.get("/api/clipboard/next?after=0", headers=auth(mine["token"]))
        return off, await r.json()

    off, answer = run_phone(check)
    assert off == 403
    assert answer["ok"] is True and (answer["result"]["seq"], answer["result"]["text"]) == (1, "hello from the PC")


def test_the_switch_is_signed_through_the_phone_route():
    """The phone's Settings switch: POST /api/signed {clipboard_sync on} with the fingerprint signature."""
    commands = Commands(quiet_conversation(), lambda: {}, asyncio.Event())

    async def check(client, server, conv):
        mine = pair("mine")
        payload, at = json.dumps({"command": "clipboard_sync", "args": {"on": True}}), int(time.time())
        body = {"payload": payload, "nonce": "n1", "at": at,
                "signature": sign(mine["approval_key"], "signed", payload, "n1", at)}
        r = await client.post("/api/signed", json=body, headers=auth(mine["token"]))
        return (await r.json()), devices.get(mine["device_id"]).clipboard_sync

    answer, on = run_phone(check, handlers={"clipboard_sync": commands.cmd_clipboard_sync})
    assert answer["ok"] is True and on is True


def test_the_watcher_starts_only_when_wl_paste_is_there(monkeypatch):
    monkeypatch.setattr(tools, "have", lambda program: False)
    feed = phone_clipboard.Feed()
    asyncio.run(feed.ensure_watching())
    assert feed.watcher is None and feed.unavailable
