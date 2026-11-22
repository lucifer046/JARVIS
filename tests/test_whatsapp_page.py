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
ALLOWED = {"community": "Demo Council", "groups": ["Events Team", "Tech Wing"], "test": ""}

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

    async def ask(self, cmd: str, **args):
        """One command as the extension's worker sends it: {"result"} or {"error"}."""
        call = json.dumps({"cmd": cmd, "args": args, "allowed": ALLOWED})
        return await self.evaluate(f"handle({call}).then(r => ({{result: r}}))"
                                   ".catch(e => ({error: String(e.message)}))")


def with_page(steps):
    """Start Chrome on the fake page, run `steps(page)`, always stop Chrome."""
    async def go(profile: Path):
        process = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
                                    "--no-default-browser-check", "--remote-debugging-port=0",
                                    f"--user-data-dir={profile}", "--allow-file-access-from-files",
                                    PAGE.as_uri()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            port_file = profile / "DevToolsActivePort"
            for _ in range(100):  # Chrome writes its port here once it listens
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
        health = (await page.ask("health"))["result"]
        assert health["ok"] and health["state"] == "ready"
        found = (await page.ask("unread"))["result"]
        assert {u["group"] for u in found["groups"]} == {"Events Team", "Tech Wing"}  # "Family": never reported
        assert found["partial"] is False  # the page is drawn: the whole list was scanned
        # F130: one group's row only, from the rows already drawn; a group outside is never looked up
        assert [u["group"] for u in (await page.ask("unread", only=["Tech Wing"]))["result"]["groups"]] == ["Tech Wing"]
        assert (await page.ask("unread", only=["Family"]))["result"]["groups"] != []  # outside: falls back to all
        read = (await page.ask("read", group="Events Team", count=70))["result"]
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
        read = (await page.ask("read", group="Events Team", count=70, after="A1"))["result"]
        assert [m["id"] for m in read["messages"]] == ["A2", "A3"] and read["after_found"] is True
        read = (await page.ask("read", group="Events Team", count=70, after="A3"))["result"]
        assert read["messages"] == [] and read["after_found"] is True  # nothing new since the summary
        read = (await page.ask("read", group="Events Team", count=70, after="A3", unread=1))["result"]
        assert [m["id"] for m in read["messages"]] == ["A3"]  # unread is always given back
        read = (await page.ask("read", group="Events Team", count=70, after="GONE"))["result"]
        assert len(read["messages"]) == 3 and read["after_found"] is False

    run_page(tmp_path, steps)


def test_the_extension_refuses_a_chat_outside_the_allowed_list(tmp_path):
    async def steps(page):
        for cmd in ("read", "send", "delete_own", "last_own"):
            answer = await page.ask(cmd, group="Family", text="hi", message="C1", count=5)
            assert "isn't one of your community's groups" in answer["error"]
        assert await page.evaluate("CHATS['Family'].messages.length") == 1  # nothing was sent there

    run_page(tmp_path, steps)


def test_open_a_group_and_close_it_but_never_a_private_chat(tmp_path):
    """D116: "open Events Team" / "close this chat" work for community groups only."""
    async def steps(page):
        assert (await page.ask("open_group", group="Events Team"))["result"] == {"open": "Events Team"}
        assert await page.evaluate("openName") == "Events Team"
        closed = await page.ask("close_chat")
        assert closed.get("result") == {"closed": True, "group": "Events Team"}, closed
        assert await page.evaluate("openName") == "" and await page.evaluate("window.escapes") == 1
        assert (await page.ask("close_chat"))["result"]["closed"] is False  # nothing open: nothing pressed
        assert "isn't one of your community's groups" in (await page.ask("open_group", group="Family"))["error"]
        await page.evaluate("openName = 'Family'; fakeDraw(); true")  # the owner opened a private chat
        assert "leave it alone" in (await page.ask("close_chat"))["error"]
        assert await page.evaluate("openName") == "Family" and await page.evaluate("window.escapes") == 1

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
        await page.evaluate("fakeDeleteDialog(); true")  # a real window is open: Escape would close it instead
        answer = await page.ask("close_chat")
        assert "window is open" in answer.get("error", ""), answer

    run_page(tmp_path, steps)


# ---------- sending ----------

def test_a_send_types_checks_sends_and_confirms_with_the_tick(tmp_path):
    async def steps(page):
        sent = (await page.ask("send", group="Events Team", text="We start at 5"))["result"]
        assert sent["status"] == "sent" and sent["checked"] and sent["id"].startswith("3EB0")
        assert await page.evaluate("CHATS['Events Team'].messages.at(-1).text") == "We start at 5"
        assert await page.evaluate("window.escapes") == 0

    run_page(tmp_path, steps)


def test_lines_are_kept_and_a_quoted_reply_is_checked_by_its_own_words(tmp_path):
    async def steps(page):
        sent = (await page.ask("send", group="Events Team", text="Yes, share it\nThanks", reply_to="A1"))["result"]
        assert sent["status"] == "sent" and sent["checked"]  # the quote ("Can I share …") is not read as the reply
        last = await page.evaluate("JSON.stringify(CHATS['Events Team'].messages.at(-1))")
        assert json.loads(last)["text"] == "Yes, share it\nThanks"
        assert json.loads(last)["quote"] == "Can I share the screenshot of the chat?"

    run_page(tmp_path, steps)


def test_text_you_are_typing_is_never_touched(tmp_path):
    async def steps(page):
        await page.ask("read", group="Events Team", count=5)  # open it
        await page.evaluate("document.querySelector(\"[data-testid='conversation-compose-box-input']\")"
                            ".textContent = 'my half-written note'")
        answer = await page.ask("send", group="Events Team", text="hello")
        assert "unsent text" in answer["error"]
        assert await page.evaluate("document.querySelector(\"[data-testid='conversation-compose-box-input']\")"
                                   ".textContent") == "my half-written note"

    run_page(tmp_path, steps)


def test_a_dry_run_types_checks_and_clears_without_sending(tmp_path):
    async def steps(page):
        before = await page.evaluate("CHATS['Events Team'].messages.length")
        dry = (await page.ask("send", group="Events Team", text="line one\nline two", dry=True))["result"]
        assert dry == {"dry": True, "lines": 2, "sendButton": True, "emptied": True}
        assert await page.evaluate("CHATS['Events Team'].messages.length") == before

    run_page(tmp_path, steps)


# ---------- deleting ----------

def test_delete_for_everyone_through_select_mode_and_never_escape(tmp_path):
    async def steps(page):
        sent = (await page.ask("send", group="Events Team", text="oops"))["result"]
        newest = (await page.ask("last_own", group="Events Team"))["result"]
        assert newest["found"] and newest["id"] == sent["id"] and newest["text"] == "oops"
        done = (await page.ask("delete_own", group="Events Team", message=sent["id"], text="oops"))["result"]
        assert done == {"id": sent["id"], "deleted": True}
        assert await page.evaluate("CHATS['Events Team'].messages.at(-1).deleted") is True
        assert await page.evaluate("window.escapes") == 0
        assert await page.evaluate("!!document.querySelector(\"[data-testid='conversation-compose-box-input']\")")

    run_page(tmp_path, steps)


def test_never_someone_elses_message_nor_one_with_other_words(tmp_path):
    async def steps(page):
        answer = await page.ask("delete_own", group="Events Team", message="A1",
                                text="Can I share the screenshot of the chat?")
        assert "can't find your message" in answer["error"]  # Asha's message: not yours
        answer = await page.ask("delete_own", group="Events Team", message="A3", text="something else")
        assert "can't find your message" in answer["error"]  # yours, but not the words read back
        assert await page.evaluate("CHATS['Events Team'].messages.filter(m => m.deleted).length") == 0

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
        me = (await page.ask("me"))["result"]
        assert me == {"names": ["Sam Demo"]}  # the number never leaves the page
        read = (await page.ask("read", group="Tech Wing", count=70, unread=2))["result"]
        tags = {m["id"]: (m["mentions"], m["mentions_me"]) for m in read["messages"]}
        assert tags["B2"] == (["@Sammy"], True) and tags["B3"] == (["@Leo"], False)
        fresh = (await page.ask("fresh"))["result"]
        assert fresh["scrolled"] is False and {g["group"] for g in fresh["groups"]} <= {"Events Team", "Tech Wing"}

    run_page(tmp_path, steps)
