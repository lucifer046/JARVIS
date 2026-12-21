"""One WhatsApp message to several groups (v1.46 part 5, D313): one question or one countdown for all, each group
told apart, refused names left out. Moved out of test_whatsapp_flows.py to keep that file under the size limit.
Every name is made up; the extension is replaced by SendLink."""

import asyncio

from jarvis.whatsapp import community


class SendLink:
    """The extension for a broadcast: records each send; a group in `broken` fails like a closed chat."""

    def __init__(self, broken: tuple = ()):
        self.connected, self.asked, self.broken = True, [], broken

    async def request(self, cmd, args=None, timeout=0, test=False):
        self.asked.append((cmd, dict(args or {})))
        if args.get("group") in self.broken:
            raise RuntimeError("the chat would not open")
        return {"id": f"true_x_{len(self.asked)}", "status": "sent"}


def broadcast(monkeypatch, level, given, broken=(), modes=None, yes=False, more=()):
    """Run direct() with "groups" at a safety level; returns (text, failed, link, said, gate). Haiku is faked."""
    from jarvis.actions import whatsapp as wa_actions
    from jarvis.actions.gate import Gate
    from jarvis.brain import orchestrator
    from jarvis.core import config
    from jarvis.services import whatsapp_direct

    async def haiku(system, text, *_, **__):
        return "We start at 6."

    monkeypatch.setattr(orchestrator, "ask_once", haiku)
    community.confirm("Demo Council", [{"name": "Events Team"}, {"name": "Tech Wing"}, {"name": "Design Team"},
                                       {"name": "Demo Council", "announcements": True},
                                       *({"name": n} for n in more)])
    for name, mode in (modes or {}).items():
        community.set_mode(name, mode)
    config.set_value("safety.level", level)

    async def go():
        link, said, gate = SendLink(broken), [], Gate()
        wa_actions.use(link, asyncio.get_running_loop())

        async def countdown(words, quiet=False, shown=False):
            said.append(words)
            return True

        gate.countdown = countdown

        class Conv:
            pass

        conv = Conv()
        conv.gate = gate
        text, failed = await whatsapp_direct.direct(conv, given, [], "claude")
        if yes:  # the owner's one yes covers every group
            await gate.answer(None, True, "voice")
        return text, failed, link, said, gate

    return asyncio.run(go())


def test_broadcast_one_question_for_all_groups(monkeypatch):
    # D335: Claude's own text goes as it is (no request re-words it), once for every group
    text, failed, link, said, gate = broadcast(monkeypatch, "task", {"groups": "Events Team and Tech Wing",
                                                                     "text": "We start at 6."})
    assert "NOT DONE YET" in text and not link.asked and not said
    assert len(gate.pending) == 1  # one question, never one per group
    question = next(iter(gate.pending.values())).question
    assert "Events Team" in question and "Tech Wing" in question and question.count("We start at 6.") == 1
    # the one yes sends to both
    text, failed, link, said, gate = broadcast(monkeypatch, "task", {"groups": "Events Team and Tech Wing",
                                                                     "text": "we start at 6"}, yes=True)
    assert [a["group"] for _, a in link.asked] == ["Events Team", "Tech Wing"]


def test_broadcast_reports_each_group(monkeypatch):
    text, failed, link, said, gate = broadcast(
        monkeypatch, "free", {"groups": "Events Team, Tech Wing, Design Team, Hobby Club", "text": "we start at 6"},
        broken=("Tech Wing",), modes={"Design Team": "off"})
    assert [a["group"] for _, a in link.asked] == ["Events Team", "Tech Wing"]  # the off group never became an action
    assert "Sent to Events Team." in text
    assert "Failed: Tech Wing" in text and "the chat would not open" in text
    assert "Design Team is switched off" in text and "None of your chats is called Hobby Club" in text
    assert failed is False  # something went out


def test_broadcast_at_free_counts_down_once(monkeypatch):
    text, failed, link, said, gate = broadcast(monkeypatch, "free", {"groups": "Events Team and Tech Wing",
                                                                     "text": "we start at 6"})
    assert len(said) == 1 and "Events Team and Tech Wing" in said[0] and not gate.pending
    assert len(link.asked) == 2 and "Sent to Events Team, Tech Wing." in text


def test_broadcast_with_announcements_group_follows_the_level(monkeypatch):
    """R6: the announcements group is no special case: at "free" one countdown for the whole batch, no question."""
    text, failed, link, said, gate = broadcast(monkeypatch, "free", {"groups": "Events Team and Demo Council",
                                                                     "text": "we start at 6"})
    assert len(said) == 1 and not gate.pending and len(link.asked) == 2


def test_broadcast_with_every_group_refused_submits_nothing(monkeypatch):
    text, failed, link, said, gate = broadcast(monkeypatch, "free", {"groups": "Design Team and Hobby Club",
                                                                     "text": "hi"}, modes={"Design Team": "off"})
    assert failed and text.startswith("NOT SENT") and "Design Team is switched off" in text
    assert not link.asked and not said and not gate.pending


def test_broadcast_targets_names_one_group_once():
    from jarvis.services import whatsapp_direct
    community.confirm("Demo Council", [{"name": "Events Team"}, {"name": "Tech Wing"}])
    found, refused = whatsapp_direct.broadcast_targets({"groups": "events team, Events Team & tech wing"},
                                                       community.load())
    assert found == ["Events Team", "Tech Wing"] and refused == []


def test_a_group_name_with_and_or_ampersand_stays_whole():
    from jarvis.services import whatsapp_direct
    community.confirm("Demo Council", [{"name": "Press & Alumni Core Team"}, {"name": "Tech Wing"},
                                       {"name": "Events Team"}, {"name": "Press"}])
    settings = community.load()
    one = whatsapp_direct.broadcast_targets({"groups": "Press & Alumni Core Team"}, settings)
    assert one == (["Press & Alumni Core Team"], [])
    two = whatsapp_direct.broadcast_targets({"groups": "Press & Alumni Core Team and Tech Wing"}, settings)
    assert two == (["Press & Alumni Core Team", "Tech Wing"], [])
    split = whatsapp_direct.broadcast_targets({"groups": "Events Team and Tech Wing"}, settings)
    assert split == (["Events Team", "Tech Wing"], [])


def test_broadcast_stop_at_free_sends_nothing(monkeypatch):
    from jarvis.actions.gate import Gate

    async def stop(self, words, quiet=False, shown=False):
        return False

    # the countdown the helper installs says yes; make every countdown a "stop"
    orig = Gate.submit_all

    async def stopped(self, actions, question, reason, said=""):
        self.countdown = lambda *a, **k: stop(self, *a)
        return await orig(self, actions, question, reason, said)

    monkeypatch.setattr(Gate, "submit_all", stopped)
    text, failed, link, said, gate = broadcast(monkeypatch, "free", {"groups": "Events Team and Tech Wing",
                                                                     "text": "we start at 6"})
    assert text.startswith("NOT SENT") and "stop" in text and not link.asked and failed is False


def test_broadcast_denied_outcome_is_told_not_claimed_sent(monkeypatch):
    from jarvis.actions.gate import Gate, Outcome

    async def denied(self, actions, question, reason, said=""):
        return [Outcome("denied", "I won't do that: test.", kind="whatsapp.send")]

    monkeypatch.setattr(Gate, "submit_all", denied)
    text, failed, link, said, gate = broadcast(monkeypatch, "free", {"groups": "Events Team and Tech Wing",
                                                                     "text": "hi"})
    assert text.startswith("denied") and "Sent to" not in text and failed and not link.asked


def test_broadcast_ambiguous_name_is_refused_by_name_and_the_rest_go(monkeypatch):
    text, failed, link, said, gate = broadcast(monkeypatch, "free", {"groups": "design and Tech Wing",
                                                                     "text": "we start at 6"}, more=("Design Crew",))
    assert "design could be Design Team or Design Crew" in text and "Sent to Tech Wing." in text
    assert [a["group"] for _, a in link.asked] == ["Tech Wing"]


def test_one_surviving_group_is_named_alone_in_the_focus_text(monkeypatch):
    """M9: when refusals leave a single group, the words say "to Events Team", never " and Events Team"."""
    from jarvis.brain import orchestrator

    text, failed, link, said, gate = broadcast(monkeypatch, "ask", {"groups": "Events Team and Nowhere Club",
                                                                    "text": "we start at 6"})
    focus = orchestrator.snapshot()
    assert "to Events Team:" in focus and "and Events Team" not in focus, focus
