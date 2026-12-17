"""Pasting the clipboard into WhatsApp (F121): sent as it is, an empty clipboard says so. Moved out of
test_whatsapp_reply.py to keep that file under the size limit. Every name is made up; the extension is FakeLink."""

import pytest

from jarvis.brain import orchestrator
from jarvis.services import whatsapp_compose, whatsapp_direct, whatsapp_reply
from tests.test_whatsapp_reply import EVENTS, fresh_state, run  # noqa: F401  (fresh_state: autouse fixture)


def test_the_text_on_the_clipboard_is_sent_as_it_is(monkeypatch):
    """F121 (11-22 20:10): "paste the text on my clipboard into <group> and send it" opened the group and sent
    nothing. op send from_clipboard reads the clipboard when the send is built, sends it unchanged (no polish), and
    the read-back carries exactly that text."""
    from jarvis.hands import keymouse

    monkeypatch.setattr(keymouse, "clipboard", lambda: "  Meet at 6 in room 204\nBring the posters  ")
    monkeypatch.setattr(whatsapp_compose, "polish", lambda *a: pytest.fail("clipboard text must not be re-worded"))

    async def steps(conv, link):
        whatsapp_reply.set_focus(EVENTS)
        await whatsapp_direct.direct(conv, {"from_clipboard": True, "text": "ignored"}, [], "claude")
        assert "Meet at 6 in room 204\nBring the posters" in orchestrator.snapshot()
        orchestrator.focus("whatsapp_draft", "")

    run(steps)


def test_an_empty_clipboard_is_said_and_nothing_is_sent(monkeypatch):
    """F121: an empty clipboard (or one holding an image) is said plainly; nothing reaches the gate."""
    from jarvis.hands import keymouse

    monkeypatch.setattr(keymouse, "clipboard", lambda: "")

    async def steps(conv, link):
        text, failed = await whatsapp_direct.direct(conv, {"from_clipboard": True, "group": "events"}, [], "claude")
        assert failed and "clipboard has no text" in text

    run(steps)
