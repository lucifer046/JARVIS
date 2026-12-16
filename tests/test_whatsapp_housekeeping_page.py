"""The extension's `chat` command on the fake WhatsApp page (v1.46 part 10, D313): mute, pin, archive and mark read
through a chat row's menu, each with a postcondition, and the boundary (a confirmed group only, and a group).

Uses tests/test_whatsapp_page.py's headless Chrome and fake page; skipped where Chrome isn't installed. The row's
menu shapes are a guess (R17), so the fake draws what the extension looks for. Made-up names only.
"""

import json

import pytest

from tests.test_whatsapp_page import ALLOWED, CHROME, run_page

pytestmark = pytest.mark.skipif(CHROME is None, reason="Chrome isn't installed")

# the confirmed list as the worker sends it: `groups` are those not switched off, `listed` every confirmed one
LISTED = {**ALLOWED, "listed": ["Events Team", "Tech Wing"]}
EVENTS = "CHATS['Events Team']"
IN_LIST = "document.querySelector(\"[data-testid='chat-list'] [title='Events Team']\")"  # Events Team's row


async def chat(page, do, group="Events Team", **args):
    """One `chat` command with the confirmed list; the answer is {result} or {error}."""
    return await page.ask("chat", allowed=LISTED, group=group, do=do, **args)


def test_mute_pin_archive_postconditions(tmp_path):
    """Each action is done through the row's menu and checked on the row afterwards: the muted and pinned marks, the
    row gone from the list (and back), the unread badge. The chat is left closed, and nothing else is touched."""
    async def steps(page):
        assert (await chat(page, "mute", hours=168))["result"]["done"] is True
        assert await page.evaluate(f"{EVENTS}.muted") == "1 week" and await page.evaluate("openName") == ""
        assert (await chat(page, "unmute"))["result"]["done"] is True
        assert await page.evaluate(f"{EVENTS}.muted") == ""
        await chat(page, "pin")
        assert await page.evaluate(f"{EVENTS}.pinned") is True
        await chat(page, "unpin")
        assert await page.evaluate(f"{EVENTS}.pinned") is False
        await chat(page, "unread")
        assert await page.evaluate(f"{EVENTS}.markedUnread") is True
        await chat(page, "read")
        assert await page.evaluate(f"{EVENTS}.markedUnread") is False
        assert await page.evaluate(f"{EVENTS}.unread") == 0
        await chat(page, "archive")
        assert await page.evaluate(f"fakeQuery = ''; fakeDraw(); !{IN_LIST}")
        assert await page.evaluate(f"{EVENTS}.archived") is True
        await chat(page, "unarchive")
        assert await page.evaluate(f"{EVENTS}.archived") is False
        assert await page.evaluate(f"!!{IN_LIST}")
        assert await page.evaluate("openName") == "" and await page.evaluate("CHATS['Tech Wing'].muted === undefined")

    run_page(tmp_path, steps)


def test_mute_lengths_and_what_cannot_be_done_say_so(tmp_path):
    """Only 8 hours, a week or always; a missing menu or item, a click that changes nothing, and a chat already in
    the state asked for are each a plain error, never a guess."""
    async def steps(page):
        assert "8 hours, 1 week or always" in (await chat(page, "mute", hours=5))["error"]
        await chat(page, "mute", hours=0)
        assert await page.evaluate(f"{EVENTS}.muted") == "Always"
        assert "already muted" in (await chat(page, "mute", hours=8))["error"]
        await chat(page, "unmute")
        await page.evaluate("window.fakeMissingItem = 'Pin chat'; true")
        assert "couldn't find" in (await chat(page, "pin"))["error"]
        await page.evaluate("window.fakeMissingItem = ''; window.fakeMenuBroken = true; true")
        assert "can't see" in (await chat(page, "pin"))["error"]
        await page.evaluate("window.fakeMenuBroken = false; window.fakeNoRowMenu = true; fakeDraw(); true")
        assert "menu" in (await chat(page, "pin"))["error"]
        assert await page.evaluate(f"!{EVENTS}.pinned")

    run_page(tmp_path, steps)


def test_housekeeping_outside_the_boundary_is_refused(tmp_path):
    """A chat not on the confirmed list is refused before anything opens; a person named like a confirmed group is
    opened, seen not to be a group, closed again and left alone; a switched-off group that is confirmed is inside
    (it is how an archived group is brought back), a chat that is not listed is not."""
    async def steps(page):
        answer = await chat(page, "pin", group="Family")
        assert answer["error"] == "that chat isn't one of your chats", answer
        await page.evaluate("""CHATS['Events Team'] = { kind: 'person', community: '', unread: 1, messages: [
          { id: 'P1', own: false, sender: 'Events Team', text: 'a private note' } ] }; fakeDraw(); true""")
        answer = await chat(page, "pin")
        assert answer["error"] == "that chat isn't a group, so I won't touch it", answer
        assert await page.evaluate("openName") == "" and not await page.evaluate(f"{EVENTS}.pinned")
        off = {**ALLOWED, "groups": ["Tech Wing"], "listed": ["Events Team", "Tech Wing"]}
        assert "isn't one of your chats" in (await page.ask("read", allowed=off, group="Events Team"))["error"]
        await page.evaluate("CHATS['Tech Wing'].kind = 'group'; true")
        done = await page.ask("chat", allowed=off, group="Tech Wing", do="pin")
        assert done["result"]["done"] is True
        answer = await page.ask("chat", allowed=ALLOWED, group="Tech Wing", do="pin")  # no `listed` at all
        assert answer["error"] == "that chat isn't one of your chats", answer

    run_page(tmp_path, steps)


def test_probe_send_describes_the_row_menu_without_names(tmp_path):
    """Structure only: whether the menu opened, how many items, which of the eight actions were found; the menu is
    closed again and nothing is picked."""
    async def steps(page):
        menu = (await page.result("probe_send", group="Events Team"))["rowMenu"]
        assert menu["opened"] is True and menu["items"] >= 5 and menu["found"]["mute"] is True, menu
        assert menu["found"]["unmute"] is False and menu["found"]["archive"] is True, menu
        assert "Events Team" not in json.dumps(menu) and await page.evaluate("!document.querySelector('#menu')")
        assert await page.evaluate(f"!{EVENTS}.muted && !{EVENTS}.archived && !{EVENTS}.pinned")

    run_page(tmp_path, steps)


def test_a_row_not_drawn_in_the_list_is_never_confidently_done(tmp_path):
    """A group far down the list is found by search. Mute is checked on the search result's row; an archive cannot be
    seen (the row was never in the list), so it says done but unconfirmed; a click that changes nothing is an error."""
    async def steps(page):
        await page.evaluate("window.fakeHidden = ['Events Team']; fakeDraw(); true")
        muted = await chat(page, "mute", hours=8)
        assert muted["result"]["confirmed"] is True and await page.evaluate(f"{EVENTS}.muted") == "8 hours", muted
        archived = await chat(page, "archive")
        assert "result" in archived, archived
        assert archived["result"]["done"] is True and archived["result"]["confirmed"] is False, archived
        assert await page.evaluate(f"{EVENTS}.archived") is True
        back = await chat(page, "unarchive")
        assert back["result"]["done"] is True and back["result"]["confirmed"] is False, back  # still below the list
        await page.evaluate("window.fakeMenuBroken = true; true")
        assert "can't see" in (await chat(page, "pin"))["error"]
        await page.evaluate("window.fakeMenuBroken = false; window.fakeHidden = []; fakeQuery = ''; fakeDraw(); true")
        listed = await chat(page, "archive")  # drawn in the list: its going is evidence
        assert listed["result"]["confirmed"] is True, listed

    run_page(tmp_path, steps)
