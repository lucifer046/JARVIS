"""The first built-in actions (v1.9). Desktop control (apps, windows, media …) is added in v1.10.

  jarvis.setting   change a Jarvis setting (can be undone). NOT the safety level: only you change that
  system.notify    show a desktop notification (harmless)
  shell.run        run one command without a shell; the policy's allowlist/deny list decides (D62)
  ui.open          open Jarvis's own web UI, the control panel (F368)
  ui.close         close it again, checked (F496)

Importing this module registers them. SETTING_HOOKS lets the daemon apply a changed setting live
(for example a new voice) — called after a change AND after its undo. UI["open"] is how the daemon opens the
web UI (actions may not import ipc, AGENTS.md §3).
"""

import shlex
import subprocess
from collections.abc import Callable

from jarvis.actions import day
from jarvis.actions.policy import protected
from jarvis.actions.registry import Spec, register
from jarvis.core import config, platform
from jarvis.hands import desktop, macos_system, tools

SETTING_HOOKS: list[Callable[[str, object], None]] = []
UI: dict = {"open": None}  # the daemon sets it (main.py): page ("" = home) -> opens the web UI's window
UI_PAGES = ("home", "chat", "timeline", "history", "memory", "safety", "settings", "devices", "agents", "browser")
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
    """notify-send through the desktop's notification service (the Omarchy shell here); on a Mac, the Jarvis app."""
    title = str(args.get("title") or config.assistant_name())  # v1.42: the assistant's own name by default
    if platform.system() == "macos":  # D305
        macos_system.notify(config.named(title), config.named(str(args.get("text", ""))))
        return "Notification shown."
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


# ---------- ui.open ----------

def _open_ui(args: dict) -> str:
    """F368 (12-09 14:34): "open the web UI control panel of Jarvis" got "I can't find a web control panel among my
    actions": only the keyboard shortcut and `python run.py ui` could open it. Opens the logged-in window (D101)."""
    page = str(args.get("page") or "").lower()
    if page and page not in UI_PAGES:
        raise ValueError(f"page must be one of {', '.join(UI_PAGES)}")
    if UI["open"] is None:
        raise RuntimeError("the web UI is unavailable (it did not start)")
    UI["open"]("" if page == "home" else page)
    return f"The control panel is open{f' on {page}' if page and page != 'home' else ''}."


register(Spec(
    kind="ui.open", title="Open Jarvis's web UI (the control panel, dashboard, settings page)", risk="view",
    run=_open_ui,
    describe=lambda a: "open the control panel" + (f" on {a['page']}" if a.get("page") else ""),
    args={"page": "optional: " + ", ".join(UI_PAGES)},
    example={"page": "home"},
))


# ---------- ui.close ----------

UI_CLOSE_WAIT_S = 3  # a Chrome app window closes in well under a second; more means it didn't


def _close_ui(_args: dict) -> str:
    """F496 (12-21 00:42): "close the web UI of Jarvis" closed nothing. Jarvis's own windows are left out of every
    window list, so the brain never saw the control panel, and there was no action to close it. This closes the web
    UI's windows by their address (no keys are sent) and checks that they are gone."""
    found = desktop.ui_windows()
    if not found:
        return "The control panel isn't open."
    for window in found:
        desktop.close(window)
    if tools.DRY_RUN is not None:
        return "The control panel is closed."
    # checked, not assumed: a window that is still listed is reported, never called closed
    addresses = {w.address for w in found}
    tools.wait_for(lambda: not [w for w in desktop.ui_windows() if w.address in addresses], UI_CLOSE_WAIT_S, 0.1)
    if [w for w in desktop.ui_windows() if w.address in addresses]:
        raise RuntimeError("the control panel is still open")
    return "The control panel is closed."


register(Spec(
    kind="ui.close", title="Close Jarvis's web UI (the control panel, dashboard)", risk="view",
    run=_close_ui,
    describe=lambda a: "close the control panel",
    example={},
))
