"""Keyboard shortcuts check (D218): Jarvis's shortcuts as set, whether Hyprland loads them, and what it has bound.

  python usertests/shortcuts.py         read only: each shortcut (talk, stop, yes, web UI, answer reader) and its
                                        keys, whether your bindings.lua loads keys.lua, and whether Hyprland has each
                                        key bound to Jarvis right now (exactly once)

The real way to use it: the web UI's Settings -> Shortcuts. Click Change and press the new keys, or type them; the new
key works at once. "Show the answer" by voice opens the answer reader too.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402

from jarvis.hands import desktop, shortcuts, tools  # noqa: E402
from usertests.harness import Report  # noqa: E402


def main() -> int:
    """Read-only report of the shortcuts and Hyprland's binds."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.parse_args()
    report = Report("Jarvis's keyboard shortcuts: settings, keys.lua, Hyprland's binds",
                    requires="Hyprland; Jarvis started once since the update (it writes keys.lua)")
    # 1. does Hyprland load the file?
    installed = shortcuts.installed()
    report.details.append(f"bindings.lua loads keys.lua: {installed}"
                          + ("" if installed else " (run: python setup.py --desktop)"))
    report.details.append(f"keys.lua written: {shortcuts.keys_file().exists()}")
    # 2. each shortcut, and how many times Hyprland has it bound to Jarvis (1 = right, 2 = the old fixed line too)
    try:
        binds = desktop.taken_keys()
    except (tools.Unavailable, RuntimeError) as error:
        binds = []
        report.details.append(f"the desktop's key bindings unavailable: {error}")
    for name, keys in shortcuts.current().items():
        description = shortcuts.ACTIONS[name][1]
        bound = sum(1 for b in binds if b["description"] == description)
        report.details.append(f"{description.removeprefix('Jarvis: ')}: "
                              f"{shortcuts.spoken(keys) if keys else 'off'} (bound {bound}x)")
        if keys and installed and binds and bound != 1:
            report.fail(f"{name} is bound {bound} times (should be once)")
    report.should_see = ("every shortcut bound exactly once; the keys work (the reader key opens the reader, "
                         "and closes it when pressed again)")
    report.next_step = "change one in Settings -> Shortcuts and press it: it works without a restart"
    report.print()
    return 0 if report.result == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
