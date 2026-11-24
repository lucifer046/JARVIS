"""The policy: ALLOW, COUNTDOWN, CONFIRM or DENY for an action. Plain code, no model involved (safety.md §1).

The answer depends on the action's risk class, your safety level, and who asked (D128):
               read    view    change    loss        floor       always    deny
  ask          ALLOW   ALLOW   CONFIRM   CONFIRM     CONFIRM     CONFIRM   DENY
  task         ALLOW   ALLOW   ALLOW     CONFIRM     CONFIRM     CONFIRM   DENY     (default)
  free         ALLOW   ALLOW   ALLOW     COUNTDOWN   COUNTDOWN   CONFIRM   DENY
COUNTDOWN: Jarvis says what it is about to do and waits COUNTDOWN_S; "stop" or a key press cancels it
(services/controls.py countdown). At "free" even "floor" (shut down, a terminal, unknown shell commands, WhatsApp
sends) only counts down (D129, owner's choice); "always" (risky clicks: Pay, Buy, Send …) asks at every level;
"deny" is never done. A remote origin (a paired phone, v1.28) is capped at "task", and its "loss" and "floor"
actions always ask (no spoken countdown: nobody at the PC may hear it, D163). Shell commands get their own
analysis first (D62): an allowlist of read-only commands runs, a deny list never runs, and anything unknown asks.
"free" goes back to "task" whenever Jarvis starts (main.py), so it is never on by surprise.
"""

import shlex
from dataclasses import dataclass

from jarvis.actions.registry import Action, Spec

LEVELS = ("ask", "task", "free")
PROTECTED_SETTINGS = {"safety.level"}  # only you change these (UI, ctl, a spoken control word) — never an action
PROTECTED_SECTIONS = ("phone.",)  # v1.28 (D163): every phone setting too (who may reach Jarvis, which folders)


def protected(key) -> bool:
    """True for a setting only you may change (never an action, never a phone)."""
    return key in PROTECTED_SETTINGS or str(key).startswith(PROTECTED_SECTIONS)

# D62: read-only commands that may run without asking (first word only; arguments are still checked)
SHELL_ALLOW = {"ls", "cat", "head", "tail", "wc", "df", "du", "free", "uptime", "date", "whoami", "pwd", "echo",
               "uname", "which", "ps", "lsblk", "lscpu", "nproc", "hostname", "id", "env", "printenv", "file",
               "stat", "find", "grep", "sensors", "nvidia-smi", "ip", "ss"}
# Kayra's hard denies + obvious damage: never run, whatever the level
SHELL_DENY = {"rm", "rmdir", "dd", "mkfs", "shred", "kill", "pkill", "killall", "shutdown", "reboot", "poweroff",
              "halt", "sudo", "su", "doas", "pkexec", "chmod", "chown", "systemctl", "passwd", "crontab", "mount",
              "umount", "fdisk", "parted", "wipefs", "curl", "wget"}
SHELL_META = set(";|&><`$(){}\\\n")  # pipes, redirects, substitution: commands run without a shell, so refuse


@dataclass
class Verdict:
    """The policy's answer for one action."""
    decision: str  # ALLOW | COUNTDOWN | CONFIRM | DENY
    reason: str


def classify(action: Action, spec: Spec, level: str) -> Verdict:
    """ALLOW / CONFIRM / DENY for `action` at safety `level` (ask | task | free)."""
    if level not in LEVELS:
        level = "ask"  # an unknown level is treated as the safest one
    if action.origin.startswith("remote:") and level == "free":
        level = "task"  # phones can never use "free" (remote-control-future.md §5)
    risk = spec.risk_of(action.args) if spec.risk_of else spec.risk
    if spec.kind == "jarvis.setting" and protected(action.args.get("key")):
        return Verdict("DENY", f"{action.args.get('key')} can only be changed by you directly")
    if spec.kind == "shell.run":
        risk, why = shell_risk(str(action.args.get("command", "")))
        if risk == "deny":
            return Verdict("DENY", why)
        if risk == "floor":  # an unknown command: asks, or (D129) counts down at "free"
            return Verdict("COUNTDOWN" if level == "free" else "CONFIRM", why)
    if risk == "deny":
        return Verdict("DENY", f"{spec.title}: Jarvis never does this")
    if action.origin == "guest" and risk != "read" and spec.kind.startswith("whatsapp."):
        # words sent in your name to other people: never on an unrecognised voice, not even asked (D94)
        return Verdict("DENY", "only your own voice can send or delete WhatsApp messages; press Super Z")
    if action.origin == "guest" and risk != "read":
        # hands-free heard a voice it couldn't match to yours (v1.17, D67). F4 (D127): the owner's own voice
        # failed the check 10 times out of 10, so a flat refusal locked them out. Now it asks instead, and the
        # question can only be answered by a key or a button (Super Y, Yes on the overlay, or Super Z + "yes"):
        # someone else talking near the mic still can't change anything, because a guest's "yes" is refused.
        return Verdict("CONFIRM", "voice not recognised: a key or a button must answer")
    if risk == "always":
        return Verdict("CONFIRM", f"{spec.title}: always asks")
    if risk == "floor":  # D129 (owner's choice): at "free" said first, and "stop" cancels it
        # ... except WhatsApp's own auto runner (origin "whatsapp"): a send that broke a limit is never counted down
        # and sent; it asks, and the runner then keeps it as a draft (services/whatsapp_auto.py)
        if level == "free" and action.origin != "whatsapp":
            return Verdict("COUNTDOWN", "safety level 'free': said first, and 'stop' cancels it")
        return Verdict("CONFIRM", f"{spec.title}: asks (data could be lost, or it reaches other people)")
    if risk == "loss":  # D128: unsaved work in one app could be lost
        if level == "free":
            return Verdict("COUNTDOWN", "safety level 'free': said first, and 'stop' cancels it")
        return Verdict("CONFIRM", f"{spec.title}: unsaved work could be lost, so it asks")
    if risk == "change" and level == "ask":
        return Verdict("CONFIRM", "safety level 'ask': every change is confirmed")
    return Verdict("ALLOW", f"{risk} action at level '{level}'")  # read and view always; change below "ask"


def shell_risk(command: str) -> tuple[str, str]:
    """('read' | 'floor' | 'deny', why) for a shell command line."""
    if not command.strip():
        return "deny", "empty command"
    if any(char in SHELL_META for char in command):
        return "deny", "pipes, redirects and $(…) aren't supported: commands run without a shell"
    try:
        words = shlex.split(command)
    except ValueError as error:
        return "deny", f"can't read the command: {error}"
    program = words[0].rsplit("/", 1)[-1]
    if program in SHELL_DENY:
        return "deny", f"'{program}' is on the deny list"
    if program in SHELL_ALLOW and not any(w in ("-delete", "-exec", "--delete") for w in words):
        return "read", f"'{program}' is a read-only command"
    return "floor", f"'{program}' isn't on the read-only list, so it asks"
