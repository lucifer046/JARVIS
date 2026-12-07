"""v1.40: Install pressed means install (no second question, Jarvis restarts by itself), and the uninstall: yours
alone, in your own terminal, keeping your data. Nothing here installs, restarts or removes anything for real."""

import asyncio
import subprocess
from pathlib import Path

import pytest

from jarvis.actions import policy
from jarvis.actions import update as update_actions
from jarvis.actions.gate import Gate
from jarvis.actions.registry import Action
from jarvis.core import config
from jarvis.ipc.update_commands import UpdateCommands
from tests.test_update import READY

ROOT = Path(__file__).resolve().parents[1]


# ---------- Install pressed ----------

class FakeConv:
    """The real gate; report() only records what would be said."""

    def __init__(self):
        self.gate, self.reported = Gate(), []

    async def report(self, outcome):
        self.reported.append(outcome.message)


def _install(origin: str, monkeypatch) -> tuple[dict, list]:
    """Press Install as `origin` at the "task" level (where the gate asks before an update)."""
    config.set_value("safety.level", "task")
    update_actions.STATE["status"] = dict(READY)
    launched = []
    monkeypatch.setattr(update_actions, "launch", lambda *extra: launched.append(extra))
    commands = UpdateCommands()
    commands.conv = FakeConv()
    result = asyncio.run(commands.cmd_update_install({}, origin))
    return result, launched


def test_a_click_on_install_installs_without_asking_again(monkeypatch):
    """The owner: clicking Install should install and restart Jarvis, not ask. The click answers the gate's
    question at once (it is still audited), and the updater restarts Jarvis by itself."""
    result, launched = _install("ui", monkeypatch)
    assert result["status"] == "done" and "0.1.30" in result["message"] and launched == [()]


def test_a_phones_install_still_waits_for_the_fingerprint(monkeypatch):
    """A phone's Install is not a click at the PC: its question stays open for the owner's fingerprint."""
    result, launched = _install("remote:abc", monkeypatch)
    assert result["status"] == "asked" and launched == []


def test_the_web_ui_and_the_bar_panel_install_with_the_new_command():
    js = (ROOT / "ui" / "web" / "src" / "jarvis.js").read_text(encoding="utf-8")
    assert 'api("update_install")' in js
    assert 'send("update_install"' in (ROOT / "ui" / "quickshell" / "JarvisLink.qml").read_text(encoding="utf-8")


# ---------- the uninstall: only you ----------

@pytest.mark.parametrize("command", ["bash uninstall.sh", "bash /home/rahul/.local/share/jarvis/uninstall.sh --dry-run",
                                     "./uninstall.sh", "jarvis uninstall", "/opt/j/.venv/bin/python run.py uninstall"])
def test_jarvis_can_never_run_the_uninstall(command):
    """Its shell refuses every way of starting it."""
    assert policy.shell_risk(command)[0] == "deny"


def test_jarvis_can_not_type_the_uninstall_into_a_terminal_or_an_agent():
    """Typing it into a terminal window or a coding agent's prompt would get round the shell: refused too."""
    from jarvis.actions import desktop, registry  # noqa: F401  (desktop registers input.type)

    for kind, args in (("input.type", {"text": "jarvis uninstall"}),
                       ("claudedesktop.prompt", {"text": "run bash ~/.local/share/jarvis/uninstall.sh"})):
        assert policy.classify(Action(kind, args, "claude"), registry.get(kind), "free").decision == "DENY"
    assert policy.classify(Action("input.type", {"text": "hello"}, "claude"), registry.get("input.type"),
                           "free").decision != "DENY"


def test_the_uninstall_script_refuses_without_a_terminal():
    """A program (no keyboard to answer from) is refused before anything is touched."""
    done = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--dry-run"], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=30)
    assert done.returncode != 0 and "Refused" in done.stderr
    assert (ROOT / "setup.py").exists()  # nothing was removed


def test_the_uninstall_keeps_your_data_and_asks_twice():
    """It never deletes ~/.jarvis, asks for "uninstall jarvis" and sudo, and refuses inside Jarvis's service."""
    script = (ROOT / "uninstall.sh").read_text(encoding="utf-8")
    assert '"uninstall jarvis"' in script and "sudo -v" in script and "jarvis(-update)?\\.service" in script
    assert 'rm -rf "$data"' not in script and '"$data"/*) echo "Refused' in script
    assert "--undo-desktop" in script and "/etc/udev/rules.d/60-jarvis-uinput.rules" in script


def test_doctor_shows_how_to_update_and_uninstall(capsys, monkeypatch):
    from jarvis import firstrun

    monkeypatch.setattr(firstrun, "doctor_checks", lambda: [])
    firstrun.cmd_doctor()
    out = capsys.readouterr().out
    assert "jarvis update" in out and "jarvis uninstall" in out and "keeps" in out


def test_the_readme_says_how_to_update_and_uninstall():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "### Updating" in readme and "### Uninstalling" in readme and "jarvis uninstall" in readme
