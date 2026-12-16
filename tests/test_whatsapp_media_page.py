"""The extension's `media` command on the fake WhatsApp page (v1.46 part 11, D313): the file of a voice note, a
picture or a document as base64, refused above 8 MB before anything is sent, and only from a group.

Uses tests/test_whatsapp_page.py's headless Chrome and fake page; skipped where Chrome isn't installed. The page's
parts for a file are a guess (R14/R17), so the fake draws what the extension looks for. Made-up names only.
"""

import base64
import json

import pytest

from tests.test_whatsapp_page import CHROME, run_page

pytestmark = pytest.mark.skipif(CHROME is None, reason="Chrome isn't installed")

MB = 1024 * 1024
EVENTS = "CHATS['Events Team']"


async def add(page, kind, size=1000, mid="", **extra):
    """Put one message with a file of this size in Events Team (drawn at once when the chat is open, else when it
    opens); its id is M + the kind unless `mid` is given (a bubble already drawn keeps its file, so a second
    one needs its own id)."""
    media = {"kind": kind, "size": size, "type": {"voice": "audio/ogg", "image": "image/jpeg",
                                                 "document": "application/pdf"}[kind], **extra}
    await page.evaluate(f"{EVENTS}.messages.push({{ id: '{mid or 'M' + kind}', own: false, sender: 'Asha', text: '', "
                        f"media: {json.dumps(media)} }}); if (openName) fakeDraw(); true")


def test_media_refuses_over_8_mb(tmp_path):
    """A file just under 8 MB is given; one byte over is refused with the limit said, and nothing is sent (the error
    has no data). The chat is left closed either way."""
    async def steps(page):
        await add(page, "voice", size=8 * MB)
        answer = await page.ask("media", group="Events Team", message="Mvoice")
        got = answer["result"]
        assert got["size"] == 8 * MB and len(got["data"]) == (8 * MB + 2) // 3 * 4, answer.keys()
        await add(page, "voice", size=8 * MB + 1, mid="Mbig")
        refused = await page.ask("media", group="Events Team", message="Mbig")
        assert refused == {"error": "that file is over 8 MB, so I won't read it"}, refused
        assert await page.evaluate("openName") == ""

    run_page(tmp_path, steps)


def test_media_gives_each_kind_with_its_type_and_name(tmp_path):
    """A voice note (its play button is clicked once, to get the file), a picture and a document: kind, type, name
    (documents only) and the bytes."""
    async def steps(page):
        await add(page, "voice")
        await add(page, "image")
        await add(page, "document", name="minutes.pdf")
        voice = (await page.ask("media", group="Events Team", message="Mvoice"))["result"]
        assert (voice["kind"], voice["type"], voice["name"]) == ("voice", "audio/ogg", "")
        assert base64.b64decode(voice["data"]) == bytes(1000) and await page.evaluate("window.fakePlays") == 1
        picture = (await page.ask("media", group="Events Team", message="Mimage"))["result"]
        assert (picture["kind"], picture["type"]) == ("image", "image/jpeg")
        document = (await page.ask("media", group="Events Team", message="Mdocument"))["result"]
        assert (document["kind"], document["type"], document["name"]) == ("document", "application/pdf", "minutes.pdf")
        read = await page.result("read", group="Events Team", count=70)
        kinds = {m["id"]: m["type"] for m in read["messages"]}
        assert kinds["Mvoice"] == "voice" and kinds["Mimage"] == "image" and kinds["Mdocument"] == "document"
        assert kinds["A2"] == "text"

    run_page(tmp_path, steps)


def test_a_voice_note_that_plays_elsewhere_is_paused_when_its_file_is_not_found(tmp_path):
    """The audio that starts is outside the message (the guessed selector misses it): the command fails, and nothing
    is left playing."""
    async def steps(page):
        await add(page, "voice", playOutside=True)
        answer = await page.ask("media", group="Events Team", message="Mvoice")
        assert "couldn't find the voice note's file" in answer["error"], answer
        assert await page.evaluate("window.fakePlays") == 1 and await page.evaluate("window.fakePlayer.paused") is True

    run_page(tmp_path, steps)


def test_a_missing_part_or_message_is_a_clear_error(tmp_path):
    """No file address on the page, a message that isn't there, a text message and an empty id each say so; nothing
    is guessed."""
    async def steps(page):
        await add(page, "document", name="x.pdf", noBlob=True)
        async def error(message):
            return (await page.ask("media", group="Events Team", message=message))["error"]
        assert "couldn't find the document's file" in await error("Mdocument")
        assert "can't find that message" in await error("nope")
        assert "no voice note" in await error("A2")
        assert "need the message" in await error("")

    run_page(tmp_path, steps)


def test_media_only_from_a_group_jarvis_may_read(tmp_path):
    """A chat not on the list, a switched-off group and a person named like a confirmed group are refused: the person's
    chat is opened, seen not to be a group, closed again and never read."""
    async def steps(page):
        await add(page, "voice")
        assert "isn't one of your chats" in (await page.ask("media", group="Family", message="C1"))["error"]
        off = {"community": "Demo Council", "communities": ["Demo Council"], "groups": ["Tech Wing"], "test": ""}
        refused = await page.ask("media", allowed=off, group="Events Team", message="Mvoice")
        assert "isn't one of your chats" in refused["error"]
        await page.evaluate("""CHATS['Events Team'] = { kind: 'person', community: '', unread: 1, messages: [
          { id: 'P1', own: false, sender: 'Events Team', text: '',
            media: { kind: 'voice', size: 10, type: 'audio/ogg' } } ] }; fakeDraw(); true""")
        answer = await page.ask("media", group="Events Team", message="P1")
        assert answer["error"] == "that chat isn't a group, so I won't touch it", answer
        assert await page.evaluate("openName") == "" and not await page.evaluate("window.fakePlays")

    run_page(tmp_path, steps)


def test_probe_describes_the_file_parts_without_names_or_content(tmp_path):
    """Structure only: how many messages of each kind and which parts they have; no file name, no words, no play."""
    async def steps(page):
        await add(page, "document", name="secret-plan.pdf")
        parts = (await page.result("probe_send", group="Events Team"))["media"]
        assert parts["document"]["messages"] == 1 and parts["document"]["blobLink"] == 1, parts
        assert parts["voice"]["messages"] == 0 and parts["image"]["messages"] == 0
        assert "secret-plan" not in json.dumps(parts) and not await page.evaluate("window.fakePlays")

    run_page(tmp_path, steps)
