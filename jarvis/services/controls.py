"""Control words (T0): what Jarvis does for "stop", "yes", "undo", "repeat", "hands free" … itself.

    await controls.run(conversation, "undo", "voice")

They are matched in brain/fastpath/control.py and answered here, in well under a millisecond plus
the spoken reply, never by a model. Split out of services/conversation.py (v1.17, size limit).
A voice that isn't yours (hands-free speaker check, v1.17) may only use the harmless ones.
"""

from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import config
from jarvis.hands import keymouse
from jarvis.services import dictation, learning, whatsapp, whatsapp_direct, whatsapp_reply
from jarvis.whatsapp import community

CAPABILITIES = ("I can open and switch apps and workspaces, move and close windows, type and press keys, "
                "control music, volume and brightness, Wi-Fi and Bluetooth, set timers and reminders, read and "
                "click things on your screen, take screenshots, and answer questions about your computer. "
                "Say undo to take something back.")


# harmless for a voice that isn't yours (the WhatsApp kill switch only ever makes Jarvis do less)
GUEST_OK = {"cancel", "repeat", "ping", "capabilities", "status", "why", "whatsapp_off"}


async def run(conv, action: str, origin: str, arg: str = "") -> None:
    """Carry out a control word (T0). Answers are short and mostly from the phrase cache.

    arg carries extra detail for some words: the corrected name for "no, I said …".
    """
    if origin == "guest" and action not in GUEST_OK:  # hands-free heard a voice that isn't yours
        await conv.speak(f"Only {config.user_name()} can ask me that. Press Super Z if it was you.")
        return
    if action in ("yes", "no"):
        await conv.answer(action == "yes", origin)
    elif action == "cancel":
        # a background WhatsApp check first: "stop" during an auto send's countdown must stop that send even
        # while another question is open (services/whatsapp_auto.py)
        stopped = await whatsapp.stop()
        if stopped:
            conv.bus.publish("log", level="info", text="WhatsApp check stopped")
        if conv.gate.pending:  # "cancel" while a question is open = "no"
            await conv.answer(False, origin)
        elif conv.speech:
            await conv.speech.earcon("stop")
    elif action == "whatsapp_off":  # the kill switch: nothing more is sent by itself until you switch it again
        await whatsapp.stop()
        whatsapp_reply.end()
        was_auto = sum(1 for g in community.load()["groups"] if g["mode"] == "auto")
        community.all_to_draft()
        conv.bus.publish("log", level="info", text="WhatsApp stopped: auto groups back to draft")
        await conv.speak(f"WhatsApp stopped. {was_auto} auto group{'s' if was_auto != 1 else ''} back to drafts."
                         if was_auto else "WhatsApp stopped. No group was sending by itself.")
    elif action == "panic":  # safety.md §4b: drop everything
        await whatsapp.stop()
        whatsapp_reply.end()
        conv.gate.cancel_questions()
        conv.state.update(confirm=None)
        keymouse.release_all()  # let go of any held mouse button (safety reset, not an action)
        await orchestrator.interrupt()
        await conv.listener.cancel()
        if conv.speech:
            await conv.speech.earcon("stop")
    elif action == "undo":
        if await whatsapp_direct.undo_send(conv, origin):  # right after a WhatsApp send: delete it (asks first)
            return
        undone = await conv.gate.undo()
        orchestrator.note(f"The user said undo; result: {undone.message}")
        await conv.report(undone)
    elif action == "repeat":
        await conv.speak(conv.last_reply or "I haven't said anything yet.")
    elif action in ("mute_voice", "unmute_voice"):
        conv.muted = action == "mute_voice"
        conv.bus.publish("setting", key="muted", value=conv.muted, origin=origin)
        await conv.speak("Okay.")
    elif action.startswith("safety_"):
        await conv.set_level(action.removeprefix("safety_"), origin)
    elif action == "correct":
        await conv.speak(learning.correct(conv, conv.last_heard, arg, origin))
    elif action == "why":
        await conv.speak(learning.explain(conv))
    elif action == "wrong":
        await conv.speak(await learning.wrong(conv, origin))
    elif action in ("dictation_on", "dictation_off"):
        await dictation.switch(conv, action == "dictation_on", origin)
    elif action in ("hands_free", "hands_free_off"):
        await conv.speak(await (conv.handsfree.start(origin) if action == "hands_free"
                                else conv.handsfree.stop(origin)))
    elif action in ("standby", "wake"):
        conv.standby = action == "standby"
        conv.bus.publish("setting", key="standby", value=conv.standby, origin=origin)
        await conv.speak("Standing by. Timers will only show a notification." if conv.standby else "I'm back.")
    elif action == "ping":
        await conv.speak("I'm here.")
    elif action == "capabilities":
        await conv.speak(CAPABILITIES)
    elif action == "status":
        await conv.speak(conv.status())
    elif action == "quit":
        await conv.report(conv.gate.ask([Action("jarvis.quit", {}, origin)], "Shut myself down?", origin,
                                        "stopping Jarvis", on_yes=conv._quit))
