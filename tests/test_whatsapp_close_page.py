"""Closing chats on the fake WhatsApp page (F3, F137, F237, F239, F306, F465, F486; the extension's closing.js):
a read closes the chat it opened but never the owner's, popups and windows that do or don't stop a close, the cursor
in the message box, the chat menu's "Close chat" when Escape can't, and a chat Jarvis left open closed next time.
Split from test_whatsapp_page.py (the size limit).

Uses tests/test_whatsapp_page.py's headless Chrome and fake page (tests/whatsapp_page/fake.html); skipped where Chrome
isn't installed. Made-up names only.
"""

import json

import pytest

from tests.test_whatsapp_page import CHROME, run_page

pytestmark = pytest.mark.skipif(CHROME is None, reason="Chrome isn't installed")


def test_open_a_group_and_close_it_but_never_a_private_chat(tmp_path):
    """D116: "open Events Team" / "close this chat" work for community groups only."""
    async def steps(page):
        assert await page.result("open_group", group="Events Team") == {"open": "Events Team"}
        assert await page.evaluate("openName") == "Events Team"
        closed = await page.ask("close_chat")
        assert closed.get("result") == {"closed": True, "group": "Events Team"}, closed
        assert await page.evaluate("openName") == "" and await page.evaluate("window.escapes") == 1
        assert (await page.result("close_chat"))["closed"] is False  # nothing open: nothing pressed
        assert "isn't one of your chats" in (await page.ask("open_group", group="Family"))["error"]
        await page.evaluate("openName = 'Family'; fakeDraw(); true")  # the owner opened a private chat
        assert "leave it alone" in (await page.ask("close_chat"))["error"]
        assert await page.evaluate("openName") == "Family" and await page.evaluate("window.escapes") == 1

    run_page(tmp_path, steps)


def test_a_read_closes_the_chat_it_opened_but_not_the_owners(tmp_path):
    """F237: after a read the chat it opened is closed, so a later message there isn't marked read while nobody
    looks. A chat the owner had open stays; another chat the owner had open is not opened again."""
    async def steps(page):
        read = await page.result("read", group="Events Team", count=70)
        assert read["messages"] and "chat_left_open" not in read
        assert await page.evaluate("openName") == "" and await page.evaluate("window.escapes") == 1
        await page.ask("open_group", group="Tech Wing")  # the owner is in Tech Wing
        await page.ask("read", group="Tech Wing", count=70)
        assert await page.evaluate("openName") == "Tech Wing"
        await page.ask("read", group="Events Team", count=70)  # Jarvis reads another group
        assert await page.evaluate("openName") == ""  # Events Team closed; Tech Wing is not opened again
        search = "[data-testid='chat-list-search-container'] input"
        await page.evaluate(f"document.querySelector({json.dumps(search)}).focus(); true")
        await page.ask("read", group="Tech Wing", count=70)  # the cursor left in the search box doesn't stop it
        assert await page.evaluate("openName") == ""

    run_page(tmp_path, steps)



def test_a_chat_closes_with_the_cursor_in_its_box_and_one_left_open_is_closed_next_time(tmp_path):
    """F486 (12-19): after a long read WhatsApp puts the cursor in the message box, where Escape doesn't close the
    chat (1 read in 5 left one open). And a chat Jarvis couldn't close was open "before" the next read, so it was
    taken for the owner's and never closed. The cursor leaves the box first; a chat Jarvis left open is closed next."""
    box = "[data-testid='conversation-compose-box-input']"

    async def steps(page):
        await page.ask("open_group", group="Events Team")
        await page.evaluate(f"document.querySelector({json.dumps(box)}).focus(); true")  # WhatsApp's own focus
        assert "error" not in await page.ask("close_chat") and await page.evaluate("openName") == ""
        assert await page.evaluate("window.menuClicks || []") == []  # Escape did it: the menu wasn't needed
        await page.evaluate("window.fakeEscapeStuck = true; window.fakeNoMenu = true; true")  # nothing closes it
        stuck = await page.result("read", group="Events Team", count=70)
        assert "didn't close the chat" in stuck["chat_left_open"] and "panel still there" in stuck["chat_left_open"]
        await page.evaluate("window.fakeEscapeStuck = false; window.fakeNoMenu = false; true")
        again = await page.result("read", group="Events Team", count=70)  # open before, but Jarvis left it open
        assert "chat_left_open" not in again and await page.evaluate("openName") == ""
        await page.ask("open_group", group="Tech Wing")  # the owner's own open chat still stays
        await page.ask("read", group="Tech Wing", count=70)
        assert await page.evaluate("openName") == "Tech Wing"

    run_page(tmp_path, steps)


def test_a_chat_escape_cannot_close_is_closed_from_its_menu_and_nothing_else_is_clicked(tmp_path):
    """F486 (12-19): in one group Escape never closed the chat (a bar inside it took every Escape). The chat menu's own
    "Close chat" closes it; Exit group and Clear chat, in the same menu, are never clicked."""
    async def steps(page):
        await page.evaluate("window.fakeEscapeStuck = true")
        read = await page.result("read", group="Events Team", count=70)
        assert "chat_left_open" not in read and await page.evaluate("openName") == ""
        assert await page.evaluate("window.menuClicks") == ["Close chat"]
        await page.ask("open_group", group="Tech Wing")
        assert (await page.result("close_chat"))["closed"] is True  # the owner's "close this chat" too
        assert await page.evaluate("window.menuClicks") == ["Close chat", "Close chat"]

    run_page(tmp_path, steps)

HIDDEN_LAYERS = """(() => {
  const d = document.createElement('div');
  d.setAttribute('role', 'dialog'); d.style.display = 'none'; d.innerHTML = '<button>x</button>';
  const e = document.createElement('div');
  e.setAttribute('data-animate-modal-popup', 'true');
  document.body.append(d, e);
  return true;
})()"""


def test_an_invisible_popup_layer_does_not_stop_close_chat(tmp_path):
    """F3: "close the chat" failed with "a WhatsApp window is open" while none was: WhatsApp keeps an empty,
    hidden popup layer in the page. Only a window you can see (with a button) stops it."""
    async def steps(page):
        await page.ask("open_group", group="Events Team")
        await page.evaluate(HIDDEN_LAYERS)
        closed = await page.ask("close_chat")
        assert closed.get("result") == {"closed": True, "group": "Events Team"}, closed
        await page.ask("open_group", group="Events Team")
        await page.evaluate("fakeStuckWindow(); true")  # a window with no Cancel: Escape would close it instead
        answer = await page.ask("close_chat")
        assert "window is open (its buttons: Got it)" in answer.get("error", ""), answer
        assert await page.evaluate("openName") == "Events Team"
        assert await page.evaluate("window.escapes") == 1  # only the first close pressed it

    run_page(tmp_path, steps)


def test_a_new_message_popup_does_not_keep_the_chat_open(tmp_path):
    """F239 (11-29 22:53): a read's chat stayed open: "a WhatsApp window is open (its buttons: Rekha : <group>)".
    A new message's small popup in a corner is not a window over the chat, so the chat still closes."""
    async def steps(page):
        await page.evaluate("fakeNewMessagePopup(); true")
        answer = await page.ask("read", group="Events Team", count=5)
        assert "chat_left_open" not in answer.get("result", {}), answer
        assert await page.evaluate("openName") == "" and await page.evaluate("window.escapes") == 1

    run_page(tmp_path, steps)


POPUP_OVER_TITLE = """(() => {
  const title = document.querySelector("[data-testid='conversation-info-header-chat-title']").getBoundingClientRect();
  const el = document.createElement('div');
  el.setAttribute('role', 'dialog');
  el.style.cssText = `position:fixed; left:${title.left}px; top:${title.top}px; width:${title.width + 40}px;
                      height:${title.height + 10}px; background:#fff; z-index:9`;
  el.innerHTML = '<button>Rohan Team : https://example.</button>';
  document.body.appendChild(el);
  return true;
})()"""


def test_a_message_popup_over_the_title_is_known_by_its_button(tmp_path):
    """F306 (12-03, 12-04, just after a start): "the chat stayed open: a WhatsApp window is open (its buttons: Rohan
    Team : https://example.)". A popup whose only button is a message never stops a close, wherever it is drawn;
    a real window (no "Name : text" button) still does."""
    async def steps(page):
        await page.ask("open_group", group="Events Team")
        await page.evaluate(POPUP_OVER_TITLE)
        closed = await page.ask("close_chat")
        assert closed.get("result") == {"closed": True, "group": "Events Team"}, closed
        assert await page.evaluate("window.escapes") == 1

    run_page(tmp_path, steps)


@pytest.mark.parametrize("buttons", ['<button>Rahul : team meet today at 5</button><button><span></span></button>',
                                     "<button>Review 2 requests to join</button>"])
def test_a_popup_with_an_icon_or_a_join_requests_bar_does_not_keep_the_chat_open(tmp_path, buttons):
    """F465 (12-17 17:41, 17:33): "the chat stayed open: a WhatsApp window is open (its buttons: Rahul : team meet
    today a)" and "(its buttons: Review 2 requests to join)". A message popup with a close icon, and a group's
    join-requests bar, are no windows over the chat."""
    async def steps(page):
        await page.ask("open_group", group="Events Team")
        await page.evaluate(POPUP_OVER_TITLE.replace("<button>Rohan Team : https://example.</button>", buttons))
        closed = await page.ask("close_chat")
        assert closed.get("result") == {"closed": True, "group": "Events Team"}, closed

    run_page(tmp_path, steps)


def test_a_window_left_by_a_delete_is_cancelled_before_the_chat_closes(tmp_path):
    """F137 (11-23 15:53): "close the chat" refused because a delete's window was still on the page. A window with
    its own Cancel button is cancelled (nothing chosen in it), then the chat closes."""
    async def steps(page):
        await page.ask("open_group", group="Events Team")
        await page.evaluate("fakeDeleteDialog(); true")
        closed = await page.ask("close_chat")
        assert closed.get("result") == {"closed": True, "group": "Events Team"}, closed
        assert await page.evaluate("!document.querySelector('#dialog')")
        assert await page.evaluate("CHATS['Events Team'].messages.filter(m => m.deleted).length") == 0

    run_page(tmp_path, steps)


# ---------- sending ----------
