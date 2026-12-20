"""The extension's reactions (extras.js react, v1.46 part 7, D313) on the fake WhatsApp page.

The fake page draws reactions the way the real page does (F490, probed 2026-12-20): the picker's emojis are pictures
and never marked as chosen, the reactions under a message are a reaction-bubble button, and a reaction is taken back
from the list that button opens ("You … Click to remove"). Moved here from test_whatsapp_chats_page.py (size limit).
Uses tests/test_whatsapp_page.py's headless Chrome and fake page; skipped where Chrome isn't installed. Made-up names.
"""

import json

import pytest

from tests.test_whatsapp_chats_page import PERSON_EVENTS
from tests.test_whatsapp_page import CHROME, run_page

pytestmark = pytest.mark.skipif(CHROME is None, reason="Chrome isn't installed")

REACTION_OF = "CHATS['Events Team'].messages.find((m) => m.id === 'A2').reaction || null"
# what message A2 shows as its reactions, each emoji picture read as its emoji ("👍", "👍 2", "" for none)
SHOWN = """(() => {
  const bubble = document.querySelector("[data-id='A2'] [data-testid='reaction-bubble']");
  if (!bubble) return "";
  const copy = bubble.cloneNode(true);
  copy.querySelectorAll("img").forEach((img) => img.replaceWith(img.alt));
  return copy.textContent.trim();
})()"""
OTHERS_THUMB = "CHATS['Events Team'].messages.find((m) => m.id === 'A2').others = { '👍': 1 }; true"


def test_react_adds_the_reaction(tmp_path):
    """The picker's emoji is found by its picture (F490: it was looked for as text, so every reaction failed). After
    the click the emoji shows under the message, and the chat the command opened is closed again."""
    async def steps(page):
        done = await page.result("react", group="Events Team", message="A2", emoji="👍")
        assert done == {"id": "A2", "emoji": "👍", "reacted": True}, done
        assert await page.evaluate(REACTION_OF) == "👍" and await page.evaluate(SHOWN) == "👍"
        assert await page.evaluate("openName") == ""  # left as found (F237)
        # a heart is written with or without its variation selector: the same emoji; it replaces the thumb
        again = await page.result("react", group="Events Team", message="A2", emoji="❤")
        assert again["reacted"] and await page.evaluate(REACTION_OF) == "❤️"

    run_page(tmp_path, steps)


def test_react_refuses_an_emoji_not_in_the_list(tmp_path):
    """Only the short list, before any chat is opened: ✅ and 🎉 are no longer on it (F490: WhatsApp's quick picker
    doesn't have them, so they always failed)."""
    async def steps(page):
        for emoji in ("🔥", "✅", "🎉", "", "thumbs up"):
            answer = await page.ask("react", group="Events Team", message="A2", emoji=emoji)
            assert answer.get("error") == "that emoji isn't one I react with", answer
        assert await page.evaluate(REACTION_OF) is None and await page.evaluate("openName") == ""

    run_page(tmp_path, steps)


def test_a_reaction_is_taken_back_from_the_messages_reactions_list(tmp_path):
    """F490: undo presses the owner's own entry in the message's reactions list; reacting twice is recognised there
    as already done (the picker never marks it), and taking back one that isn't there says so."""
    async def steps(page):
        await page.result("react", group="Events Team", message="A2", emoji="🙏")
        twice = await page.result("react", group="Events Team", message="A2", emoji="🙏")
        assert twice == {"id": "A2", "emoji": "🙏", "reacted": True, "already": True}, twice
        assert await page.evaluate(REACTION_OF) == "🙏"
        gone = await page.result("react", group="Events Team", message="A2", emoji="🙏", remove=True)
        assert gone == {"id": "A2", "emoji": "🙏", "reacted": False}, gone
        assert await page.evaluate(REACTION_OF) is None and await page.evaluate(SHOWN) == ""
        nothing = await page.ask("react", group="Events Team", message="A2", emoji="🙏", remove=True)
        assert nothing.get("error") == "I haven't reacted to that message with that emoji", nothing
        assert await page.evaluate("!document.querySelector('#react-list') && !document.querySelector('#react-picker')")

    run_page(tmp_path, steps)


def test_someone_elses_reaction_is_joined_and_only_the_owners_is_taken_back(tmp_path):
    """Someone else reacted 👍: the list shows no "You" entry for it, so the owner's 👍 is added ("👍 2"); taking it
    back presses only the owner's entry, and someone else's 👍 stays."""
    async def steps(page):
        await page.evaluate(OTHERS_THUMB)
        done = await page.result("react", group="Events Team", message="A2", emoji="👍")
        assert done == {"id": "A2", "emoji": "👍", "reacted": True}, done
        assert await page.evaluate(SHOWN) == "👍 2"
        gone = await page.result("react", group="Events Team", message="A2", emoji="👍", remove=True)
        assert gone["reacted"] is False and await page.evaluate(SHOWN) == "👍"
        # with only someone else's 👍 there, nothing of the owner's is there to take back
        nothing = await page.ask("react", group="Events Team", message="A2", emoji="👍", remove=True)
        assert nothing.get("error") == "I haven't reacted to that message with that emoji", nothing
        assert await page.evaluate(SHOWN) == "👍"

    run_page(tmp_path, steps)


def test_react_says_so_when_it_cannot_find_its_parts(tmp_path):
    """With no button, no emoji in the picker, or a click the page doesn't take, it says what it could not find, and
    nothing else is clicked."""
    async def steps(page):
        await page.evaluate("window.fakeNoReact = true; true")  # read when the chat is drawn
        answer = await page.ask("react", group="Events Team", message="A2", emoji="👍")
        assert answer.get("error") == "I couldn't find WhatsApp's reaction button", answer
        await page.evaluate("window.fakeNoReact = false; window.fakePickerMissing = '🙏'; true")
        missing = await page.ask("react", group="Events Team", message="A2", emoji="🙏")
        assert missing.get("error") == "I couldn't find that emoji in WhatsApp's reaction picker", missing
        await page.evaluate("window.fakeReactBroken = true; true")
        broken = await page.ask("react", group="Events Team", message="A2", emoji="👍")
        assert broken.get("error", "").startswith("I clicked the reaction but can't see it on the message"), broken
        assert "before none, now none" in broken["error"]  # emojis and counts only
        assert await page.evaluate(REACTION_OF) is None
        gone = await page.ask("react", group="Events Team", message="Z9", emoji="👍")
        assert gone.get("error") == "I can't find the message to react to in that chat", gone

    run_page(tmp_path, steps)


def test_react_in_a_person_named_like_a_group_does_nothing(tmp_path):
    """The group-only guard of openChat() covers reactions too."""
    async def steps(page):
        await page.evaluate(PERSON_EVENTS)
        answer = await page.ask("react", group="Events Team", message="P1", emoji="👍")
        assert answer.get("error") == "that chat isn't a group, so I won't touch it", answer
        assert await page.evaluate("CHATS['Events Team'].messages[0].reaction || null") is None

    run_page(tmp_path, steps)


def test_probe_send_describes_the_reaction_button_without_picking_anything(tmp_path):
    """So the owner can check the page: structure only (test ids, icon words, counts, emoji glyphs), never message
    text or WhatsApp's label words; the picker is closed again and no reaction is made."""
    async def steps(page):
        # the probe looks at the newest message: someone else's 👍 is put there
        await page.evaluate("CHATS['Events Team'].messages.at(-1).others = { '👍': 1 }; true")
        found = await page.result("probe_send", group="Events Team")
        react = found["react"]
        assert react["button"]["testId"] == "msg-react-btn" and react["opened"] is True, react
        assert react["pickerButtons"] == 7 and react["pickerStateMarked"] is False, react
        assert react["shown"]["selector"] is True and react["shown"]["reads"] == "👍👍", react["shown"]
        text = json.dumps(react, ensure_ascii=False)  # structure only: no label words, no message words, no names
        for word in ("A2", "Asha", "Ravi", "label", "words", "View reactions"):
            assert word not in text, (word, react)
        assert {p["glyph"] for p in react["pickerParts"]} >= {"👍", "😂", "🙏"}
        assert await page.evaluate("!document.querySelector('#react-picker')")
        assert await page.evaluate(REACTION_OF) is None

    run_page(tmp_path, steps)
