"""The extension's real code on a fake WhatsApp page (v1.19 part 8, whatsapp.md §12).

A headless Chrome (a throwaway profile in the test's temp folder; never your profile, never WhatsApp, no window)
opens tests/whatsapp_page/fake.html, which loads extension/jarvis-whatsapp/{selectors,content,sending}.js, and the
tests call the content script's handle() the way the extension's worker does. Chrome is driven over its DevTools
protocol with aiohttp (already a Jarvis library): no new dependency. Skipped where Chrome isn't installed.
"""

import asyncio
import json
import shutil
import subprocess
import time
from pathlib import Path

import aiohttp
import pytest

PAGE = Path(__file__).with_name("whatsapp_page") / "fake.html"
CHROME = shutil.which("google-chrome-stable") or shutil.which("google-chrome") or shutil.which("chromium")
ALLOWED = {"community": "Demo Council", "communities": ["Demo Council"], "groups": ["Events Team", "Tech Wing"],
           "test": ""}
# v1.46 (D312): a second community's group and a standalone group are inside too
MORE = {**ALLOWED, "communities": ["Demo Council", "Core Team"],
        "groups": ["Events Team", "Tech Wing", "Design Team", "Study Circle"]}

pytestmark = pytest.mark.skipif(CHROME is None, reason="Chrome isn't installed")


class Page:
    """One headless Chrome tab on the fake page; evaluate() runs JavaScript there and returns its value."""

    def __init__(self, ws, session):
        self.ws, self.session, self.ids = ws, session, 0

    async def evaluate(self, expression: str):
        """Run JavaScript (awaiting a promise) and return its JSON value; a JavaScript error is raised."""
        self.ids += 1
        await self.ws.send_json({"id": self.ids, "method": "Runtime.evaluate",
                                 "params": {"expression": expression, "awaitPromise": True, "returnByValue": True}})
        while True:
            reply = json.loads((await self.ws.receive()).data)
            if reply.get("id") == self.ids:
                break
        result = reply["result"]
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"].get("exception", {}).get("description", "error"))
        return result["result"].get("value")

    async def ask(self, cmd: str, allowed: dict | None = None, **args):
        """One command as the extension's worker sends it: {"result"} or {"error"}. `allowed` = the worker's
        list (ALLOWED when not given)."""
        call = json.dumps({"cmd": cmd, "args": args, "allowed": allowed or ALLOWED})
        return await self.evaluate(f"handle({call}).then(r => ({{result: r}}))"
                                   ".catch(e => ({error: String(e.message)}))")

    async def result(self, cmd: str, **args):
        """One command's result; a failed command fails the test with the extension's own error (12-12: a CI run
        said only KeyError: 'result', and the reason was lost)."""
        answer = await self.ask(cmd, **args)
        assert "result" in answer, f"{cmd} failed: {answer.get('error')}"
        return answer["result"]


def with_page(steps):
    """Start Chrome on the fake page, run `steps(page)`, always stop Chrome."""
    async def go(profile: Path):
        process = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
                                    "--no-default-browser-check", "--remote-debugging-port=0",
                                    f"--user-data-dir={profile}", "--allow-file-access-from-files",
                                    PAGE.as_uri()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            port_file = profile / "DevToolsActivePort"
            # Chrome writes its port here once it listens: up to 30 s (a busy CI runner took over 10 s, 12-12)
            for _ in range(300):
                if port_file.exists() and port_file.read_text().strip():
                    break
                await asyncio.sleep(0.1)
            port = port_file.read_text().split()[0]
            async with aiohttp.ClientSession() as session:
                async with session.get(f"http://127.0.0.1:{port}/json/list") as answer:
                    target = next(t for t in await answer.json() if t["url"].startswith("file:"))
                async with session.ws_connect(target["webSocketDebuggerUrl"], max_msg_size=0) as ws:
                    page = Page(ws, session)
                    for _ in range(50):  # the page and the extension's scripts have loaded
                        if await page.evaluate("typeof handle === 'function' && typeof send === 'function'"):
                            break
                        await asyncio.sleep(0.1)
                    return await steps(page)
        finally:
            process.terminate()
            process.wait(timeout=10)

    return go


def run_page(tmp_path, steps):
    """Run async page steps in a fresh Chrome profile."""
    return asyncio.run(with_page(steps)(tmp_path / "chrome"))


# ---------- reading ----------

def test_health_unread_and_read_on_the_fake_page(tmp_path):
    async def steps(page):
        health = await page.result("health")
        assert health["ok"] and health["state"] == "ready"
        found = await page.result("unread")
        assert {u["group"] for u in found["groups"]} == {"Events Team", "Tech Wing"}  # "Family": never reported
        assert found["partial"] is False  # the page is drawn: the whole list was scanned
        # F130: one group's row only, from the rows already drawn; a group outside is never looked up
        assert [u["group"] for u in (await page.result("unread", only=["Tech Wing"]))["groups"]] == ["Tech Wing"]
        assert (await page.result("unread", only=["Family"]))["groups"] != []  # outside: falls back to all
        read = await page.result("read", group="Events Team", count=70)
        texts = [(m["from_me"], m["text"]) for m in read["messages"]]
        assert texts[-1] == (True, "I'll check the venue")  # yours: by its tick label (ids have no "true_" now)
        assert texts[0][0] is False and read["messages"][0]["sender"] == "Asha"

    run_page(tmp_path, steps)


def test_a_read_keeps_to_the_day_window_but_always_gives_the_unread(tmp_path):
    """F9 (D125): only messages from `since` on, in either date order the page uses; unread ones always."""
    def ids(answer):
        return [m["id"] for m in answer["result"]["messages"]]

    async def steps(page):
        window = {"since": "2026-11-18", "today": "2026-11-18"}
        assert ids(await page.ask("read", group="Tech Wing", count=70, unread=0, **window)) == []  # all from 11-17
        assert ids(await page.ask("read", group="Tech Wing", count=70, unread=1, **window)) == ["B1"]  # unread: kept
        same_day = {"since": "2026-11-17", "today": "2026-11-17"}
        assert ids(await page.ask("read", group="Events Team", count=70, unread=0, **same_day)) == ["A1", "A2", "A3"]
        # month/day order: 11/16 is the day before, 11/17 is today
        await page.evaluate("CHATS['Events Team'].messages[0].time = '10:00, 11/16/2026';"
                            "CHATS['Events Team'].messages[1].time = '10:00, 11/17/2026'; true")
        await page.ask("open_group", group="Tech Wing")  # redraw the chat with the new times
        assert ids(await page.ask("read", group="Events Team", count=70, unread=0, **same_day)) == ["A2", "A3"]
        # 05/11 is 5 Nov or 11 May: before the window either way
        await page.evaluate("CHATS['Events Team'].messages[1].time = '10:00, 05/11/2026'; true")
        await page.ask("open_group", group="Tech Wing")
        assert ids(await page.ask("read", group="Events Team", count=70, unread=0, **same_day)) == ["A3"]

    run_page(tmp_path, steps)


def test_a_read_after_a_summarised_message_gives_only_the_newer_ones(tmp_path):
    """F10: `after` = the newest message a saved summary covers; a gone message says so (Jarvis then rebuilds)."""
    async def steps(page):
        read = await page.result("read", group="Events Team", count=70, after="A1")
        assert [m["id"] for m in read["messages"]] == ["A2", "A3"] and read["after_found"] is True
        read = await page.result("read", group="Events Team", count=70, after="A3")
        assert read["messages"] == [] and read["after_found"] is True  # nothing new since the summary
        read = await page.result("read", group="Events Team", count=70, after="A3", unread=1)
        assert [m["id"] for m in read["messages"]] == ["A3"]  # unread is always given back
        read = await page.result("read", group="Events Team", count=70, after="GONE")
        assert len(read["messages"]) == 3 and read["after_found"] is False

    run_page(tmp_path, steps)


def test_a_read_with_context_gives_the_messages_before_the_summary_too(tmp_path):
    """F385 (D304): with `context`, the read also gives up to that many messages up to the summarised one, so the
    sorter sees the conversation; Jarvis splits old from new itself."""
    async def steps(page):
        read = await page.result("read", group="Events Team", count=70, after="A2", context=40)
        assert [m["id"] for m in read["messages"]] == ["A1", "A2", "A3"] and read["after_found"] is True
        read = await page.result("read", group="Events Team", count=70, after="A2", context=1)
        assert [m["id"] for m in read["messages"]] == ["A2", "A3"]  # just the summarised one before the new one

    run_page(tmp_path, steps)


def test_a_read_whose_chat_changes_on_screen_is_thrown_away(tmp_path):
    """F387 (12-12 00:09: a private chat's messages came back as a group's): if the chat on screen changes while
    the extension reads (someone using WhatsApp), the read fails instead of mixing two chats."""
    async def steps(page):
        await page.evaluate("setTimeout(() => { openName = 'Family'; fakeDraw(); }, 800); true")
        answer = await page.ask("read", group="Events Team", count=70)  # 3 messages: it waits for more to draw
        assert "WhatsApp is in use" in answer.get("error", ""), answer

    run_page(tmp_path, steps)


def test_the_extension_refuses_a_chat_outside_the_allowed_list(tmp_path):
    async def steps(page):
        for cmd in ("read", "send", "delete_own", "last_own"):
            answer = await page.ask(cmd, group="Family", text="hi", message="C1", count=5)
            assert "isn't one of your chats" in answer["error"]
        assert await page.evaluate("CHATS['Family'].messages.length") == 1  # nothing was sent there

    run_page(tmp_path, steps)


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

def test_a_send_types_checks_sends_and_confirms_with_the_tick(tmp_path):
    async def steps(page):
        sent = await page.result("send", group="Events Team", text="We start at 5")
        assert sent["status"] == "sent" and sent["checked"] and sent["id"].startswith("3EB0")
        assert await page.evaluate("CHATS['Events Team'].messages.at(-1).text") == "We start at 5"
        # F237: Escape only once, after the send, to close the chat it opened
        assert await page.evaluate("window.escapes") == 1 and await page.evaluate("openName") == ""

    run_page(tmp_path, steps)


def test_lines_are_kept_and_a_quoted_reply_is_checked_by_its_own_words(tmp_path):
    async def steps(page):
        sent = await page.result("send", group="Events Team", text="Yes, share it\nThanks", reply_to="A1")
        assert sent["status"] == "sent" and sent["checked"]  # the quote ("Can I share …") is not read as the reply
        last = await page.evaluate("JSON.stringify(CHATS['Events Team'].messages.at(-1))")
        assert json.loads(last)["text"] == "Yes, share it\nThanks"
        assert json.loads(last)["quote"] == "Can I share the screenshot of the chat?"

    run_page(tmp_path, steps)


def test_text_you_are_typing_is_never_touched(tmp_path):
    async def steps(page):
        await page.ask("open_group", group="Events Team")  # the owner has it open
        await page.evaluate("document.querySelector(\"[data-testid='conversation-compose-box-input']\")"
                            ".textContent = 'my half-written note'")
        answer = await page.ask("send", group="Events Team", text="hello")
        assert "unsent text" in answer["error"]
        assert await page.evaluate("document.querySelector(\"[data-testid='conversation-compose-box-input']\")"
                                   ".textContent") == "my half-written note"
        assert await page.evaluate("openName") == "Events Team"  # the owner's own open chat stays open (F237)

    run_page(tmp_path, steps)


def test_a_dry_run_types_checks_and_clears_without_sending(tmp_path):
    async def steps(page):
        before = await page.evaluate("CHATS['Events Team'].messages.length")
        dry = await page.result("send", group="Events Team", text="line one\nline two", dry=True)
        assert dry == {"dry": True, "lines": 2, "sendButton": True, "emptied": True, "typed": "line one\nline two",
                       "plain_tags": []}
        assert await page.evaluate("CHATS['Events Team'].messages.length") == before

    run_page(tmp_path, steps)


# ---------- deleting ----------

def test_delete_for_everyone_through_select_mode_and_escape_only_to_close(tmp_path):
    async def steps(page):
        sent = await page.result("send", group="Events Team", text="oops")
        newest = await page.result("last_own", group="Events Team")
        assert newest["found"] and newest["id"] == sent["id"] and newest["text"] == "oops"
        done = await page.result("delete_own", group="Events Team", message=sent["id"], text="oops")
        assert done == {"id": sent["id"], "deleted": True}
        assert await page.evaluate("CHATS['Events Team'].messages.at(-1).deleted") is True
        # never Escape inside a command (it would close the chat mid-way); once after each of the three (F237)
        assert await page.evaluate("window.escapes") == 3
        assert await page.evaluate("openName") == "" and await page.evaluate("selectMode") is False

    run_page(tmp_path, steps)


def test_never_someone_elses_message_nor_one_with_other_words(tmp_path):
    async def steps(page):
        answer = await page.ask("delete_own", group="Events Team", message="A1",
                                text="Can I share the screenshot of the chat?")
        assert "can't find your message" in answer["error"]  # Asha's message: not yours
        answer = await page.ask("delete_own", group="Events Team", message="A3", text="something else")
        assert "can't find your message" in answer["error"]  # yours, but not the words read back
        assert await page.evaluate("CHATS['Events Team'].messages.filter(m => m.deleted).length") == 0
        assert await page.evaluate("openName") == ""  # a command that failed closes its chat too (F237)

    run_page(tmp_path, steps)


def test_a_menu_that_didnt_open_is_tried_again_on_the_redrawn_message(tmp_path):
    """F136 (11-23 15:51): "I couldn't open the message's menu" for a message sent 25 s earlier; the same delete
    worked 37 s later. WhatsApp had drawn the bubble again; the message is found again and its menu opened."""
    async def steps(page):
        sent = await page.result("send", group="Events Team", text="oops")
        await page.evaluate("window.redrawOnce = true; true")
        done = await page.ask("delete_own", group="Events Team", message=sent["id"], text="oops")
        assert done.get("result") == {"id": sent["id"], "deleted": True}, done
        assert await page.evaluate("window.redrawOnce") is False  # the first try really failed

    run_page(tmp_path, steps)


# ---------- editing (F141) and tagging (F142) ----------

def test_edit_your_own_message_in_place(tmp_path):
    """F141 (11-23 15:51): "edit the last message, it's Rahul not Hush" deleted it and sent a new one. Now
    WhatsApp's own Edit changes the words of that same message; never someone else's, never other words."""
    async def steps(page):
        sent = await page.result("send", group="Events Team", text="Hush, make the reel")
        done = await page.ask("edit_own", group="Events Team", message=sent["id"], text="Hush, make the reel",
                              new="Rahul, make the reel")
        assert done.get("result") == {"id": sent["id"], "edited": True, "text": "Rahul, make the reel"}, done
        last = json.loads(await page.evaluate("JSON.stringify(CHATS['Events Team'].messages.at(-1))"))
        assert last["id"] == sent["id"] and last["text"] == "Rahul, make the reel" and last["edited"]
        assert await page.evaluate("CHATS['Events Team'].messages.filter(m => m.deleted).length") == 0
        # the edit window is closed with its own button; Escape only after the send and the edit (F237)
        assert await page.evaluate("!document.querySelector('#edit')") and await page.evaluate("window.escapes") == 2
        answer = await page.ask("edit_own", group="Events Team", message="A1",
                                text="Can I share the screenshot of the chat?", new="hacked")
        assert "can't find your message" in answer["error"]  # Asha's message: never edited

    run_page(tmp_path, steps)


def test_an_old_message_has_no_edit_and_nothing_changes(tmp_path):
    """F141: WhatsApp offers Edit only for about 15 minutes; then Jarvis says so and changes nothing."""
    async def steps(page):
        await page.evaluate("CHATS['Events Team'].messages.at(-1).old = true; true")
        answer = await page.ask("edit_own", group="Events Team", message="A3", text="I'll check the venue",
                                new="I'll check the hall")
        assert "no Edit" in answer["error"] and "15 minutes" in answer["error"]
        assert await page.evaluate("CHATS['Events Team'].messages.at(-1).text") == "I'll check the venue"

    run_page(tmp_path, steps)


def test_a_tag_picks_the_person_from_whatsapps_list(tmp_path):
    """F142: "tag Rahul and say …" makes a real mention of Rahul Kumar (picked from WhatsApp's own members list,
    not Rahulika), then the words; the send is checked with the mention included."""
    async def steps(page):
        sent = await page.result("send", group="Events Team", text="make the reel", tags=["Rahul"])
        assert sent["status"] == "sent" and sent["checked"], sent
        assert sent["text"] == "@Rahul Kumar make the reel"
        shown = await page.evaluate("CHATS['Events Team'].messages.at(-1).text")
        assert shown.replace(" ", " ") == "@Rahul Kumar make the reel"

    run_page(tmp_path, steps)


def test_tag_all_uses_whatsapps_all_or_plain_words(tmp_path):
    """F142, F144 (11-23 17:28: "@all" was typed but WhatsApp's @all row was never clicked): "tag everyone" CLICKS
    WhatsApp's @all row (a row with no role or title, outside the chat, "@all" + "Notify everyone …") where the
    group has it, else the plain words "@all" stay, and the answer says so (plain_tags)."""
    async def steps(page):
        first = await page.result("send", group="Events Team", text="meet at 5", tags=["all"])
        assert first["checked"] and first["text"] == "@all meet at 5" and first["plain_tags"] == [], first
        assert await page.evaluate("CHATS['Events Team'].messages.at(-1).mentions") == ["all"]  # a real @all
        second = await page.result("send", group="Tech Wing", text="build at 6", tags=["all"])
        assert second["checked"] and second["text"] == "@all build at 6" and second["plain_tags"] == ["all"], second
        assert await page.evaluate("CHATS['Tech Wing'].messages.at(-1).mentions") == []

    run_page(tmp_path, steps)


def test_no_list_or_a_click_that_does_not_take_sends_nothing(tmp_path):
    """F144: when WhatsApp shows no people list after "@", or the click on @all doesn't take, nothing is sent and
    the box is emptied (never a silent "@all" as words in a group that has @all)."""
    async def steps(page):
        before = await page.evaluate("CHATS['Events Team'].messages.length")
        await page.evaluate("window.noMentionList = true; true")
        none = await page.ask("send", group="Events Team", text="meet at 5", tags=["all"])
        assert "didn't show its list of people" in none.get("error", ""), none
        await page.evaluate("window.noMentionList = false; window.clicksIgnored = true; true")
        ignored = await page.ask("send", group="Events Team", text="meet at 5", tags=["all"])
        assert "didn't take" in ignored.get("error", ""), ignored
        assert await page.evaluate("CHATS['Events Team'].messages.length") == before
        assert await page.evaluate("document.querySelector(\"[data-testid='conversation-compose-box-input']\")"
                                   ".textContent.trim()") == ""

    run_page(tmp_path, steps)


def test_a_tag_that_fits_nobody_or_two_people_sends_nothing(tmp_path):
    """F142: never a guess. Nobody of that name, or two people (Ravi Mehta, Ravi Shah): nothing is sent, the box
    is emptied, and the names are given to ask about."""
    async def steps(page):
        before = await page.evaluate("CHATS['Events Team'].messages.length")
        nobody = await page.ask("send", group="Events Team", text="hi", tags=["Zoya"])
        assert "can't find anyone called \"Zoya\"" in nobody["error"]
        two = await page.ask("send", group="Events Team", text="hi", tags=["Ravi"])
        assert "Ravi Mehta, Ravi Shah" in two["error"]
        assert await page.evaluate("CHATS['Events Team'].messages.length") == before
        assert await page.evaluate("document.querySelector(\"[data-testid='conversation-compose-box-input']\")"
                                   ".textContent.trim()") == ""

    run_page(tmp_path, steps)


def test_the_page_is_fast_enough(tmp_path):
    # a send on the fake page (open, type, check, send, tick) stays well inside the daemon's 60 s limit
    async def steps(page):
        started = time.perf_counter()
        await page.ask("send", group="Tech Wing", text="ok")
        return time.perf_counter() - started

    assert run_page(tmp_path, steps) < 10


def test_the_owner_name_and_tags_come_from_the_account(tmp_path):
    """D131: the owner's WhatsApp name is read from the account (WhatsApp Web's local storage), never typed in; a real
    @mention of the owner is flagged by the account number on it; "fresh" reports news among the drawn rows only."""
    async def steps(page):
        await page.evaluate('localStorage.setItem("me-display-name", JSON.stringify("Sam Demo"));'
                            'localStorage.setItem("last-wid-md", JSON.stringify("15550001111:3@c.us"));'
                            'CHATS["Tech Wing"].messages.push({ id: "B2", own: false, sender: "Mia", text: '
                            '\'hi <span data-jid="15550001111@c.us">@Sammy</span> can you check?\' });'
                            'CHATS["Tech Wing"].messages.push({ id: "B3", own: false, sender: "Mia", text: '
                            '\'and <span data-jid="15559999999@c.us">@Leo</span> too\' }); fakeDraw(); true')
        me = await page.result("me")
        assert me == {"names": ["Sam Demo"]}  # the number never leaves the page
        read = await page.result("read", group="Tech Wing", count=70, unread=2)
        tags = {m["id"]: (m["mentions"], m["mentions_me"]) for m in read["messages"]}
        assert tags["B2"] == (["@Sammy"], True) and tags["B3"] == (["@Leo"], False)
        fresh = await page.result("fresh")
        assert fresh["scrolled"] is False and {g["group"] for g in fresh["groups"]} <= {"Events Team", "Tech Wing"}

    run_page(tmp_path, steps)


def test_a_page_with_none_of_its_parts_drawn_is_loading_not_changed(tmp_path):
    """F308 (12-03 20:56): WhatsApp's start screen (nothing of the app drawn yet) was called "changed its page".
    No main part at all = still loading; some parts missing = a real change."""
    async def steps(page):
        await page.evaluate('document.querySelector("[data-testid=chat-list-search-container]").remove(); true')
        assert (await page.ask("unread"))["error"] == "WhatsApp changed its page: reading is paused"
        await page.evaluate('document.querySelectorAll("[data-testid=wa-web-main-screen], [data-testid=chat-list]")'
                            '.forEach((e) => e.remove()); true')
        assert (await page.result("health"))["state"] == "loading"
        assert (await page.ask("unread"))["error"] == "WhatsApp is still loading"

    run_page(tmp_path, steps)


def test_probe_kinds_returns_no_names(tmp_path):
    """v1.46 part 0: probe_kinds tells rows and the header apart by kind only, never by a chat's name or words."""
    async def steps(page):
        await page.result("open_group", group="Events Team")
        kinds = await page.result("probe_kinds")
        assert isinstance(kinds["rows"], list) and len(kinds["rows"]) == 6
        # three rows carry a community's label; the private one, the standalone and the announcements group don't
        assert sorted(row["has_community_label"] for row in kinds["rows"]) == [False] * 3 + [True] * 3
        assert kinds["header"]["open"] is True and kinds["header_words"] == kinds["header"]["kind"]
        # the open chat's address kind is counted per message; the fake page's ids ("A1") carry none, so their
        # shape is given instead, with every digit and hex letter turned to x
        assert kinds["header"]["servers"] == {"shape xx": 3}
        everything = json.dumps(kinds)
        for name in ("Events Team", "Tech Wing", "Family", "Demo Council", "Asha", "Ravi", "Mia", "Mum", "venue",
                     "Design Team", "Core Team", "Study Circle", "Rekha", "Rahul"):
            assert name not in everything
        # it needs no open chat and no allowed list entry: the closed page answers too
        await page.result("close_chat")
        assert (await page.result("probe_kinds"))["header"]["open"] is False

    run_page(tmp_path, steps)


# ---------- more chats, and only groups (v1.46 part 2, D312, R12) ----------

FILTER_ON = """Array.from(document.querySelectorAll("[data-testid='filter-button'] button"))
  .filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.textContent)"""


def test_list_chats_returns_standalone_groups_only(tmp_path):
    """list_chats lists groups through WhatsApp's own Groups filter: never a person (Family), never a community's
    group (they carry its label), never a community's announcements group (named like the community). The filter
    that was on before (All) is put back."""
    async def steps(page):
        listed = await page.result("list_chats")
        assert listed["chats"] == [{"name": "Study Circle", "kind": "group"}], listed
        assert listed["scanned"] == 5  # only the groups were drawn while it looked
        assert await page.evaluate(FILTER_ON) == ["All"] and await page.evaluate("fakeFilter") == "All"
        assert await page.evaluate("openName") == ""  # it opens nothing

    run_page(tmp_path, steps)


def test_list_chats_puts_back_the_owners_filter_even_when_it_fails(tmp_path):
    """The owner's own filter (here Unread) is on again afterwards, also when the scan fails; with no Groups filter
    on the page it refuses instead of listing every chat (people would be in it)."""
    async def steps(page):
        unread = "document.querySelectorAll(\"[data-testid='filter-button'] button\")[1]"
        await page.evaluate(f"click({unread}); true")
        assert (await page.result("list_chats"))["chats"] == [{"name": "Study Circle", "kind": "group"}]
        assert await page.evaluate(FILTER_ON) == ["Unread"]
        await page.evaluate("window.scanChats = async () => { throw new Error('the list broke'); }; true")
        assert "the list broke" in (await page.ask("list_chats"))["error"]
        assert await page.evaluate(FILTER_ON) == ["Unread"]
        await page.evaluate("document.querySelector('#fake-filters').remove(); true")
        answer = await page.ask("list_chats")
        assert answer.get("error") == "WhatsApp's Groups filter isn't there, so I can't list your groups", answer

    run_page(tmp_path, steps)


PERSON_EVENTS = """CHATS['Events Team'] = { kind: 'person', community: '', unread: 1, messages: [
  { id: 'P1', own: false, sender: 'Events Team', text: 'a private note', quote: 'earlier', quoteAuthor: 'You' } ] };
fakeDraw(); true"""


def test_a_person_named_like_a_group_is_never_read(tmp_path):
    """Review focus 1: a private contact named exactly like a confirmed group. The chat is opened, seen not to be a
    group, closed again, and nothing is read or sent; a chat the owner had open stays open but is not read."""
    async def steps(page):
        await page.evaluate(PERSON_EVENTS)
        for cmd in ("read", "send", "open_group"):
            answer = await page.ask(cmd, group="Events Team", text="hi", count=70)
            assert answer.get("error") == "that chat isn't a group, so I won't touch it", answer
            assert await page.evaluate("openName") == ""  # closed what it opened
        assert await page.evaluate("CHATS['Events Team'].messages.length") == 1  # nothing was sent there
        await page.evaluate("openName = 'Events Team'; fakeDraw(); true")  # the owner has it open
        answer = await page.ask("read", group="Events Team", count=70)
        assert answer.get("error") == "that chat isn't a group, so I won't touch it", answer
        assert await page.evaluate("openName") == "Events Team"

    run_page(tmp_path, steps)


def test_two_rows_with_one_confirmed_name_open_nothing(tmp_path):
    """Review focus 2: two chats in WhatsApp's list carry a confirmed name. Nothing is opened (Tech Wing's unread
    count stays), and the owner is told how to fix it."""
    async def steps(page):
        await page.evaluate("window.fakeTwins = ['Tech Wing']; CHATS['Tech Wing'].unread = 4; fakeDraw(); true")
        for cmd in ("read", "send", "open_group"):
            answer = await page.ask(cmd, group="Tech Wing", text="hi", count=70)
            assert answer.get("error") == "two of your chats are called that; rename one in WhatsApp", answer
        assert await page.evaluate("openName") == "" and await page.evaluate("CHATS['Tech Wing'].unread") == 4
        assert await page.evaluate("CHATS['Tech Wing'].messages.length") == 1

    run_page(tmp_path, steps)


def test_second_community_group_is_inside(tmp_path):
    """D312: a group of a second community and a standalone group are read like the first community's."""
    async def steps(page):
        design = await page.ask("read", allowed=MORE, group="Design Team", count=70)
        assert [m["text"] for m in design["result"]["messages"]] == ["Posters are ready"], design
        study = await page.ask("read", allowed=MORE, group="Study Circle", count=70)
        assert [m["sender"] for m in study["result"]["messages"]] == ["Rahul"], study
        assert "isn't one of your chats" in (await page.ask("read", group="Design Team"))["error"]  # not in ALLOWED

    run_page(tmp_path, steps)


def test_labels_holding_the_chats_own_name_are_skipped_and_the_test_chat_is_exempt(tmp_path):
    """R12: a person called "Group Leader Ravi" is not a group because of their name, and a group called "Contact
    Desk" is not a person because of its name. The owner's test chat (their own number) is not a group and is
    still opened for the usertest's test commands."""
    async def steps(page):
        await page.evaluate("""CHATS['Group Leader Ravi'] = { kind: 'person', community: '', unread: 0, messages: [
            { id: 'G1', own: false, sender: 'Group Leader Ravi', text: 'hello' } ] };
          CHATS['Contact Desk'] = { kind: 'group', community: '', unread: 0, messages: [
            { id: 'H1', own: false, sender: 'Asha', text: 'desk open' } ] }; fakeDraw(); true""")
        both = {**ALLOWED, "groups": ["Group Leader Ravi", "Contact Desk"]}
        answer = await page.ask("read", allowed=both, group="Group Leader Ravi", count=70)
        assert answer.get("error") == "that chat isn't a group, so I won't touch it", answer
        desk = await page.ask("read", allowed=both, group="Contact Desk", count=70)
        assert [m["text"] for m in desk["result"]["messages"]] == ["desk open"], desk
        # a group whose header has no "group" label is still known by its member list, then by a sender's name
        for header in ("subtitle", "none"):
            await page.evaluate(f"window.fakeHeader = {json.dumps(header)}; true")
            assert (await page.result("read", group="Tech Wing", count=70))["messages"], header
        tested = await page.ask("read", allowed={**ALLOWED, "test": "Family"}, group="Family", count=70)
        assert [m["text"] for m in tested["result"]["messages"]] == ["Dinner?"], tested

    run_page(tmp_path, steps)
