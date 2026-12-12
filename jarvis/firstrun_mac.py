"""The Mac's own lines in `jarvis doctor` and its own step in the first-run wizard (v1.45 part 7, plan 03-macos.md
§1.3). Split from firstrun.py, which was near its size limit; firstrun.py calls these only on a Mac.

    firstrun_mac.doctor_lines(add)          the permissions, Low Power Mode
    firstrun_mac.walk_permissions(ask, run) after the Jarvis app opened: each missing permission's page, one by one

The permissions belong to the Jarvis app (D305), not to the terminal you type in, so they are asked of the running
Jarvis over jarvis.sock (the `permissions` command): a terminal's own permissions say nothing about Jarvis's.
"""

import time

from jarvis.core import log

logger = log.get("firstrun")

OK, WARN = "ok  ", "warn"
# permission -> (its name in System Settings, what Jarvis needs it for, the page that opens it)
PANES = {
    "accessibility": ("Accessibility", "typing, clicks, keys and moving windows",
                      "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"),
    "screen_recording": ("Screen Recording", "window titles, screenshots and reading your screen",
                         "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"),
}
START_WAIT_S = 30  # the app starts Jarvis; the voice and the brain take a few seconds before it answers
APP_ID = "local.jarvis.launcher"  # macos/launcher/Info.plist's bundle id


# ---------- asking the running Jarvis ----------

def permissions_now() -> dict | None:
    """{"accessibility": bool, "screen_recording": bool} as the Jarvis app has them, or None when Jarvis isn't
    running (or too old to say)."""
    from jarvis.ipc import socket as ipc

    try:
        found = ipc.request("permissions", timeout=5)
    except (ConnectionError, RuntimeError, OSError, TimeoutError):
        return None
    return found if isinstance(found, dict) and found else None


def wait_for_jarvis(seconds: float = START_WAIT_S) -> dict | None:
    """The permissions once Jarvis answers, waiting up to `seconds` for it to start; None when it never does."""
    end = time.monotonic() + seconds
    while True:
        found = permissions_now()
        if found is not None or time.monotonic() > end:
            return found
        time.sleep(1)


# ---------- doctor ----------

def doctor_lines(add) -> None:
    """Every Mac-only doctor line: each permission (asked of the running Jarvis) and Low Power Mode."""
    found = permissions_now()
    if found is None:
        add(False, "Mac permissions", "Jarvis isn't running: open the Jarvis app, then run doctor again", WARN)
    else:
        for key, (name, why, _page) in PANES.items():
            given = bool(found.get(key))
            add(given, f"permission: {name}", "given" if given else
                f"not given (needed for {why}): System Settings > Privacy & Security > {name}, switch Jarvis on, "
                "then quit and reopen Jarvis (or: jarvis first-run)", WARN)
    low_power_check(add)


def low_power_check(add) -> None:
    """F400 (12-12, a Mac): with Low Power Mode on, speech came 3-8 s late with pauses between sentences, and the
    event loop froze for up to 14 s. `pmset -g` says "lowpowermode 1" while it is on."""
    from jarvis.hands import tools

    try:
        settings = tools.read(["pmset", "-g"], timeout=5)  # through tools: the tests' guard sees it
    except (tools.Unavailable, RuntimeError, OSError):
        return
    on = any(line.split() == ["lowpowermode", "1"] for line in settings.splitlines())
    add(not on, "Low Power Mode", "on: speech will be slow and pause between sentences; turn it off in System "
        "Settings > Battery, or set voice steps to 4 in Settings" if on else "off", WARN)


# ---------- the wizard ----------

def walk_permissions(ask, run) -> bool:
    """After the Jarvis app opened: open the System Settings page of each permission it lacks and wait for you to
    switch Jarvis on there. macOS uses a new permission only after the app starts again, so the app is restarted
    once at the end. `run` starts a program (firstrun.OPEN_APP: the tests block it). True when both are given."""
    print("  Waiting for Jarvis to start…")
    found = wait_for_jarvis()
    if found is None:
        print("  Jarvis didn't answer: open the Jarvis app, then run  jarvis first-run  again for the permissions.")
        return False
    missing = [key for key in PANES if not found.get(key)]
    if not missing:
        print("  Jarvis has the Accessibility and Screen Recording permissions.")
        return True
    for key in missing:
        name, why, page = PANES[key]
        print(f"\n  {name}: Jarvis needs it for {why}.")
        print(f"  System Settings opens at {name}: switch Jarvis on (if it isn't listed, add it with +: "
              "~/Applications/Jarvis.app).")
        run(["open", page], capture_output=True, timeout=30, check=False)
        ask("  Press Enter when Jarvis is switched on there (or to skip). ")
    print("\n  Restarting Jarvis so macOS uses the new permissions…")
    run(["osascript", "-e", f'tell application id "{APP_ID}" to quit'], capture_output=True, timeout=60, check=False)
    time.sleep(3)  # the app stops Jarvis cleanly before it quits
    run(["open", "-b", APP_ID], capture_output=True, timeout=30, check=False)
    found = wait_for_jarvis() or {}
    still = [PANES[key][0] for key in PANES if not found.get(key)]
    if still:
        print(f"  Still not given: {', '.join(still)}. Jarvis works without it, with less: run  jarvis doctor  to "
              "check again later.")
        return False
    print("  Both permissions are given. The microphone is asked the first time you talk; macOS also asks once for "
          "each app Jarvis controls (Music, Chrome, System Events).")
    return True
