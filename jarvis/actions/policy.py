"""The policy: ALLOW, CONFIRM or DENY for an action. Plain code, no model involved (safety.md §1).

The answer depends on the action's risk class, your safety level, and who asked:
               read     change    floor     deny
  ask          ALLOW    CONFIRM   CONFIRM   DENY
  task         ALLOW    ALLOW     CONFIRM   DENY     (default)
  free         ALLOW    ALLOW     CONFIRM   DENY
"floor" asks at EVERY level; "deny" is never done. A remote origin (phone, later) is capped at
"task". Shell commands get their own analysis first (D62): an allowlist of read-only commands
runs, a deny list never runs, and anything unknown asks.
"""

import shlex
from dataclasses import dataclass

from jarvis.actions.registry import Action, Spec

LEVELS = ("ask", "task", "free")
PROTECTED_SETTINGS = {"safety.level"}  # only you change these (UI, ctl, a spoken control word) — never an action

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
    decision: str  # ALLOW | CONFIRM | DENY
    reason: str


def classify(action: Action, spec: Spec, level: str) -> Verdict:
    """ALLOW / CONFIRM / DENY for `action` at safety `level` (ask | task | free)."""
    if level not in LEVELS:
        level = "ask"  # an unknown level is treated as the safest one
    if action.origin.startswith("remote:") and level == "free":
        level = "task"  # phones can never use "free" (remote-control-future.md §5)
    risk = spec.risk_of(action.args) if spec.risk_of else spec.risk
    if action.origin == "guest" and risk != "read":  # hands-free: a voice that isn't yours (v1.17, D67)
        return Verdict("DENY", "only your own voice can change things; press Super Z if that was you")
    if spec.kind == "jarvis.setting" and action.args.get("key") in PROTECTED_SETTINGS:
        return Verdict("DENY", f"{action.args.get('key')} can only be changed by you directly")
    if spec.kind == "shell.run":
        risk, why = shell_risk(str(action.args.get("command", "")))
        if risk == "deny":
            return Verdict("DENY", why)
        if risk == "floor":
            return Verdict("CONFIRM", why)
    if risk == "deny":
        return Verdict("DENY", f"{spec.title}: Jarvis never does this")
    if risk == "floor":
        return Verdict("CONFIRM", f"{spec.title}: always asks")
    if risk == "change" and level == "ask":
        return Verdict("CONFIRM", "safety level 'ask': every change is confirmed")
    return Verdict("ALLOW", f"{risk} action at level '{level}'")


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
