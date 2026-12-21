"""The safety gate (v1.9): policy table, shell analysis, confirmations, undo, audit, and the daemon path."""

import asyncio

import pytest

from jarvis.actions import builtin, gate, policy, registry  # noqa: F401  (builtin registers the actions)
from jarvis.actions.gate import Gate
from jarvis.actions.registry import Action, Spec
from jarvis.core import config


def spec(risk: str) -> Spec:
    """A throwaway spec with the given risk (not registered)."""
    return Spec(kind=f"test.{risk}", title=f"test {risk}", risk=risk, run=lambda a: "ok", describe=lambda a: "x")


@pytest.mark.parametrize("risk, level, expected", [
    ("read", "ask", "ALLOW"), ("change", "ask", "CONFIRM"), ("change", "task", "ALLOW"),
    ("change", "free", "ALLOW"), ("floor", "free", "COUNTDOWN"), ("floor", "task", "CONFIRM"),  # D129
    ("always", "free", "COUNTDOWN"), ("always", "task", "CONFIRM"),  # D174: at "free" only money still asks
    ("loss", "free", "COUNTDOWN"), ("view", "ask", "ALLOW"),
    ("deny", "free", "DENY"), ("change", "bogus-level", "CONFIRM"),  # unknown level = safest
])
def test_policy_table(risk, level, expected):
    assert policy.classify(Action(f"test.{risk}", {}, "cli"), spec(risk), level).decision == expected


@pytest.mark.parametrize("command, risk", [
    ("uptime", "read"), ("ls -la /tmp", "read"), ("df -h", "read"),
    ("rm -rf /", "deny"), ("/usr/bin/kill 1", "deny"), ("echo $(whoami)", "deny"), ("", "deny"),
    # v1.48 (D334): each command judged by what it does; in a line the riskiest part decides
    ("ls | wc", "read"), ("ps -eo rss,comm --sort=-rss | head -20", "read"), ("free -h && df -h ~", "read"),
    ("sudo pacman -Syu", "always"), ("cat x > /tmp/new-file-from-a-test", "change"), ("find / -delete", "loss"),
    ("touch /tmp/x", "change"), ("git status", "read"), ("git commit -m x", "change"), ("git push", "always"),
    ("git reset --hard", "loss"), ("ls && rm /tmp/old.txt", "loss"), ("curl https://example.com", "always"),
    ("cp a /etc/hosts", "always"), ("echo x | sudo tee /etc/x", "always"), ("echo $HOME", "deny"), ("ls &", "deny"),
    ("hyprctl clients -j", "read"), ("hyprctl dispatch closewindow address:0x1", "loss"),
    ("hyprctl dispatch workspace 3", "change"), ("kill 4242", "loss"), ("kill -s TERM 4242", "loss"),
    ("pkill chrome", "deny"), ("killall chrome", "deny"), ("systemctl --user status jarvis", "read"),
    ("systemctl --user restart pipewire", "loss"), ("systemctl restart sshd", "always"),
    ("journalctl -k --since today | grep -i 'out of memory'", "read"), ("awk '{s+=$1} END {print s}' f", "read"),
    ("awk '{system(\"rm x\")}' f", "loss"), ("sed -n 1,5p f", "read"), ("sed -i s/a/b/ f", "loss"),
    ("python3 script.py", "loss"), ("true", "loss"), ("rm -rf ~", "deny"),
    # F208 (log 2026-11-27 01:22): only reading crashes and logs is read-only
    ("coredumpctl list --since=-1d", "read"), ("coredumpctl info 10295", "read"), ("journalctl -b -p err", "read"),
    ("journalctl", "read"), ("coredumpctl debug 10295", "loss"), ("coredumpctl dump -o core", "loss"),
    ("journalctl --vacuum-time=1d", "loss"), ("journalctl --rotate", "loss"),
    # D241 (v1.29): a wrapped command counts, shells can't hide a command line, key files are never read, a
    # "read-only" program that changes something isn't read-only, a program named by a path isn't trusted
    ("env rm -rf ~", "deny"), ("timeout 5 rm -rf /", "deny"), ("nice -n 5 shred x", "deny"), ("xargs rm", "loss"),
    ("env FOO=1 uptime", "read"), ("env", "always"), ("printenv", "loss"), ("sh -c ls", "deny"),
    ("bash -lc ls", "deny"), ("bash script.sh", "loss"), ("cat ~/.jarvis/config/secrets.env", "deny"),
    ("cat ~/.ssh/id_ed25519", "deny"), ("grep -r key /home/a/.jarvis/config", "deny"), ("ip addr", "read"),
    ("ip link set wlan0 down", "loss"), ("ss -tlnp", "read"), ("ss -K dst 1.2.3.4", "loss"),
    ("nvidia-smi", "read"), ("nvidia-smi -pl 50", "loss"), ("/tmp/x/ls", "loss"), ("hostname", "read"),
    ("hostname newbox", "always"), ("date -s 2020-01-01", "loss"), ("find . -okdir echo x", "loss"),
    ("cat /proc/self/environ", "deny"), ("echo hi > ~/.ssh/authorized_keys", "deny"),
])
def test_shell_analysis(command, risk):
    assert policy.shell_risk(command)[0] == risk


def test_protected_setting_and_remote_cap():
    setting = registry.get("jarvis.setting")
    assert policy.classify(Action("jarvis.setting", {"key": "safety.level", "value": "free"}, "cli"),
                           setting, "free").decision == "DENY"
    # a phone at level "free" is treated as "task": still fine for a change, never fewer questions than that
    assert policy.classify(Action("test.change", {}, "remote:phone"), spec("change"), "free").decision == "ALLOW"


def run(coro):
    """Run one coroutine (tests are synchronous)."""
    return asyncio.run(coro)


def test_submit_all_counts_down_once_at_free_and_asks_once_otherwise(monkeypatch):
    """F445: several actions the owner chose together are one step: at "free" one line, then they all run (or none,
    on "stop"); at "task" one question covers all of them; anything denied stops the lot."""
    ran, said = [], []
    monkeypatch.setitem(registry._SPECS, "test.batch", Spec(  # only for this test: gone afterwards
        kind="test.batch", title="test batch", risk="floor", run=lambda a: ran.append(a["n"]),
        describe=lambda a: f"item {a['n']}"))
    actions = [Action("test.batch", {"n": n}, "voice") for n in (1, 2)]
    g = Gate()

    async def countdown(words, quiet=False, shown=False):
        said.append(words)
        return len(said) == 1  # the first countdown goes ahead, the second is stopped

    async def scenario():
        g.countdown = countdown
        config.set_value("safety.level", "free")
        done = await g.submit_all(actions, "Do both?", "test", "Doing both")
        stopped = await g.submit_all(actions, "Do both?", "test", "Doing both")
        config.set_value("safety.level", "task")
        asked = await g.submit_all(actions, "Do both?", "test", "Doing both")
        return done, stopped, asked

    done, stopped, asked = run(scenario())
    assert [o.status for o in done] == ["done", "done"] and stopped == [] and said == ["Doing both"] * 2
    assert ran == [1, 2]  # once each, from the first countdown only
    assert len(asked) == 1 and asked[0].status == "asked" and len(g.pending) == 1
    assert len(g.pending[asked[0].token].actions) == 2  # ONE question, both actions


def test_gate_confirm_yes_runs_exactly_once():
    events = []
    g = Gate(lambda event, **data: events.append(event))

    async def scenario():
        asked = await g.submit(Action("shell.run", {"command": "true"}, "voice"))  # unknown cmd -> asks
        assert asked.status == "asked" and g.questions()[0]["token"] == asked.token
        first = await g.answer(asked.token, True, "voice")
        again = await g.answer(asked.token, True, "voice")  # single use
        return first, again

    first, again = run(scenario())
    assert first[0].status == "done"
    assert again[0].message == "There's nothing waiting for an answer."
    assert events.count("confirm") == 1 and "confirm_done" in events


def test_gate_no_and_expiry(monkeypatch):
    g = Gate()

    async def scenario():
        asked = await g.submit(Action("shell.run", {"command": "true"}, "voice"))
        declined = await g.answer(None, False, "ui")  # None = the newest question
        asked2 = await g.submit(Action("shell.run", {"command": "true"}, "voice"))
        monkeypatch.setattr(gate.time, "time", lambda: 10**12)  # far in the future: expired
        late = await g.answer(asked2.token, True, "voice")
        return asked, declined, late

    _, declined, late = run(scenario())
    assert declined[0].message == "Okay, I won't."
    assert late[0].status == "failed" and not g.pending


def test_remote_origin_cannot_answer_local_question():
    g = Gate()

    async def scenario():
        asked = await g.submit(Action("shell.run", {"command": "true"}, "voice"))
        return asked, await g.answer(asked.token, True, "remote:phone")

    asked, answer = run(scenario())
    assert answer[0].status == "denied" and asked.token in g.pending  # still open for you at the PC


def test_undo_and_verify():
    config.set_value("voice.speed", 1.0)
    g = Gate()

    async def scenario():
        done = await g.submit(Action("jarvis.setting", {"key": "voice.speed", "value": 1.25}, "cli"))
        changed = config.get("voice.speed")
        undone = await g.undo()
        nothing = await g.undo()
        return done, changed, undone, nothing

    done, changed, undone, nothing = run(scenario())
    assert done.status == "done" and changed == 1.25
    assert undone.status == "done" and config.get("voice.speed") == 1.0
    assert nothing.message == "There's nothing from the last few minutes I can undo."


def test_failed_action_and_unknown_kind():
    g = Gate()
    failed = run(g.submit(Action("shell.run", {"command": "mkdir /definitely/not/here"}, "cli")))
    unknown = run(g.submit(Action("nope.nothing", {}, "cli")))
    assert failed.status == "failed" and "exit code" in failed.message
    # D334: a read that ends with an error code still says what it printed (grep finding nothing isn't a failure)
    looked = run(g.submit(Action("shell.run", {"command": "ls /definitely/not/here"}, "cli")))
    # F527: the code is ls's own (2 from GNU ls on Linux, 1 from a Mac's ls): any error code says it
    assert looked.status == "done" and "(exit code " in looked.message and "No such file" in looked.message
    assert unknown.status == "denied"


def test_audit_logs_names_not_values():
    run(Gate().submit(Action("shell.run", {"command": "echo secret-value-123"}, "cli")))
    entries = gate.audit_tail(5)
    assert entries[-1]["args"] == ["command"] and entries[-1]["decision"] == "RAN"
    assert "secret-value-123" not in str(entries)


def test_every_registered_action_is_complete():
    """D65: the registry is the source of truth; each kind needs a description and a harmless example."""
    from jarvis.actions import desktop, system  # noqa: F401  (v1.10 actions)

    for item in registry.specs():
        assert item.risk in registry.RISKS and item.title and item.describe(item.example)
        required = [name for name, text in item.args.items() if "optional" not in text]
        assert item.example or not required, f"{item.kind} has no example for the usertest"
        assert (item.undo is None) == (item.snapshot is None), f"{item.kind}: undo needs a snapshot"


def test_the_control_panel_opens_by_voice(monkeypatch):
    """F368 (12-09 14:34): "open web UI control panel of Jarvis" got "I can't find a web control panel among my
    actions". The ui.open action opens it (through the daemon's hook), and the words reach it without a model."""
    from jarvis.brain.fastpath import rules

    opened = []
    monkeypatch.setitem(builtin.UI, "open", opened.append)
    assert rules.match("Open web UI control panel of Jarvis") == ("ui.open", {})
    assert rules.match("open the dashboard on settings") == ("ui.open", {"page": "settings"})
    spec = registry.get("ui.open")
    assert spec.risk == "view" and spec.run({}) == "The control panel is open."
    assert spec.run({"page": "History"}) == "The control panel is open on history." and opened == ["", "history"]
    with pytest.raises(ValueError, match="page must be one of"):
        spec.run({"page": "nowhere"})
    monkeypatch.setitem(builtin.UI, "open", None)
    with pytest.raises(RuntimeError, match="unavailable"):
        spec.run({})


def test_the_control_panel_opens_on_the_workspace_asked(monkeypatch):
    """F518 (12-21 04:09): "open the control panel in workspace 3" left it where it was, and the brain said a web
    window can't be moved. F519: "the phone section" is the devices page."""
    from jarvis.hands.desktop import Window

    panel = Window("0xa", "chrome-jarvis.localhost__-default", "Jarvis", "1", False, 0, False, 0)
    moved, shown, opened = [], [], []
    monkeypatch.setitem(builtin.UI, "open", opened.append)
    monkeypatch.setattr(builtin.desktop, "ui_windows", lambda: [panel])
    monkeypatch.setattr(builtin.desktop, "move_to_workspace", lambda w, name: moved.append((w.address, name)))
    monkeypatch.setattr(builtin.desktop, "go_to_workspace", shown.append)
    monkeypatch.setattr(builtin.desktop, "current_workspace", lambda: "4")
    spec = registry.get("ui.open")
    assert spec.run({"workspace": "3"}) == "The control panel is open, on workspace 3."
    assert moved == [("0xa", "3")] and shown == ["3"]
    assert spec.run({"page": "phone", "workspace": "here"}) == "The control panel is open on devices, on workspace 4."
    assert opened == ["", "devices"] and moved[-1] == ("0xa", "4")
    monkeypatch.setattr(builtin.desktop, "ui_windows", lambda: [])
    monkeypatch.setattr(builtin, "UI_APPEAR_S", 0.2)
    monkeypatch.setattr(builtin.time, "sleep", lambda _s: None)
    with pytest.raises(RuntimeError, match="didn't appear"):
        spec.run({"workspace": "2"})
