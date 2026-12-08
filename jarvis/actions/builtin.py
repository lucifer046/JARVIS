"""The first built-in actions (v1.9). Desktop control (apps, windows, media …) is added in v1.10.

  jarvis.setting   change a Jarvis setting (can be undone). NOT the safety level: only you change that
  system.notify    show a desktop notification (harmless)
  shell.run        run one command without a shell; the policy's allowlist/deny list decides (D62)

Importing this module registers them. SETTING_HOOKS lets the daemon apply a changed setting live
(for example a new voice) — called after a change AND after its undo.
"""

import shlex
import subprocess
from collections.abc import Callable

from jarvis.actions import day
from jarvis.actions.policy import protected
from jarvis.actions.registry import Spec, register
from jarvis.core import config

SETTING_HOOKS: list[Callable[[str, object], None]] = []
SHELL_TIMEOUT_S = 10
SHELL_OUTPUT_CHARS = 600  # enough to read out or show; long output belongs on screen (v1.11)


# ---------- jarvis.setting ----------

def _set(args: dict) -> str:
    """Write the setting, then let the daemon apply it live."""
    key, value = args["key"], args["value"]
    if protected(key):  # second layer: the policy already denies this
        raise PermissionError(f"{key} can only be changed by you directly")
    if key == "assistant.name":  # v1.42 (D274): tidied as in the settings; blank = Jarvis again
        value = args["value"] = config.clean_name(value) or config.NAME_DEFAULT
    config.set_value(key, value)
    for hook in SETTING_HOOKS:
        hook(key, value)
    if key == "assistant.name":
        return f"Very well. From now on, my name is {value}."  # said as is: named() would change nothing now
    return f"{key} is now {value}."


def _set_undo(args: dict, previous) -> None:
    """Put the old value back (and apply it live)."""
    config.set_value(args["key"], previous)
    for hook in SETTING_HOOKS:
        hook(args["key"], previous)


register(Spec(
    kind="jarvis.setting", title="Change a Jarvis setting", risk="change",
    # D183, the no-cheat rule: once today's work limit is used up, loosening it asks yes or no at every level
    risk_of=lambda a: "always" if day.loosens(a.get("key"), a.get("value")) else "change",
    run=_set,
    describe=lambda a: f"change {a.get('key')} to {a.get('value')}",
    verify=lambda a, _: config.get(a["key"]) == a["value"],
    snapshot=lambda a: config.get(a["key"]),
    undo=_set_undo,
    args={"key": "setting name, e.g. voice.name", "value": "new value"},
    example={"key": "voice.speed", "value": 1.1},
))


# ---------- system.notify ----------

def _notify(args: dict) -> str:
    """notify-send through the desktop's notification service (the Omarchy shell here)."""
    title = str(args.get("title") or config.assistant_name())  # v1.42: the assistant's own name by default
    subprocess.run(["notify-send", "--app-name=Jarvis", config.named(title), config.named(str(args.get("text", "")))],
                   check=True, timeout=5, capture_output=True)
    return "Notification shown."


register(Spec(
    kind="system.notify", title="Show a notification", risk="read",  # only displays something: harmless
    run=_notify,
    describe=lambda a: f"show the notification \"{a.get('title', 'Jarvis')}\"",
    args={"title": "headline", "text": "body"},
    example={"title": "Jarvis test", "text": "This is a test notification from the action usertest."},
))


# ---------- shell.run ----------

def _shell(args: dict) -> str:
    """Run one command line as an argument list (shell=False), with a timeout. Raises if it fails."""
    words = shlex.split(str(args["command"]))
    result = subprocess.run(words, capture_output=True, text=True, timeout=SHELL_TIMEOUT_S, check=False)
    output = (result.stdout or result.stderr).strip()
    if result.returncode != 0:
        raise RuntimeError(f"exit code {result.returncode}: {output[:200]}")
    return output[:SHELL_OUTPUT_CHARS] or "Done (no output)."


register(Spec(
    kind="shell.run", title="Run a shell command", risk="floor",  # the policy looks at the command itself
    run=_shell,
    describe=lambda a: f"run the command: {a.get('command')}",
    args={"command": "one command line; no pipes or redirects"},
    example={"command": "uptime"},
))
