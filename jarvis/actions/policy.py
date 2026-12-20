"""The policy: ALLOW, COUNTDOWN, FINGERPRINT, CONFIRM or DENY for an action. Plain code, no model (safety.md §1).

The answer depends on the action's risk class, your safety level, and who asked (D128, D174):
               read    view    change    loss        floor       always      deny
  ask          ALLOW   ALLOW   CONFIRM   CONFIRM     CONFIRM     CONFIRM     DENY
  task         ALLOW   ALLOW   ALLOW     CONFIRM     CONFIRM     CONFIRM     DENY     (default)
  free         ALLOW   ALLOW   ALLOW     COUNTDOWN   COUNTDOWN   COUNTDOWN*  DENY
COUNTDOWN: Jarvis says what it is about to do and waits COUNTDOWN_S; "stop" or a key press cancels it
(services/controls.py countdown). D174 (2026-11-24, owner: "for free mode it shouldn't ask me questions", F166):
at "free" nothing asks yes or no, except two things that still ask at every level:
  - deleting or moving your files (FILES_ALWAYS_ASK: trash, delete, organize, move), once for all of them (F373);
  - * a click that spends money (Pay, Buy, Order, Checkout …: money_words).
A paired phone (origin "remote:<id>", v1.28) may use "free" too, but its countdown is a FINGERPRINT: no spoken
countdown (nobody at the PC may hear it, D163) and no question; the phone opens its fingerprint prompt at once and
the action runs on a signed yes. At "task" and "ask" a phone's risky actions ask as before (yes needs the
fingerprint). "deny" is never done. Shell commands get their own analysis first (D62): an allowlist of read-only
commands runs, a deny list never runs, and anything unknown asks (counts down at "free").
The level you choose, "free" too, stays after a restart (D150, owner's choice).
The proactive mind (origin "proactive", D325): what Jarvis does by its own idea, nobody having asked. A change
follows your level as usual (it runs at task and free, asks at ask); anything that could lose work (loss, floor,
always) asks yes or no at every level, never a countdown: you may not be looking when it starts.
READ_BACK (D182, owner's rule 2026-11-26): a prompt to a coding agent is shown for COUNTDOWN_S at "free" (nothing
spoken: the owner reads it on a screen and says "stop" if it's wrong) and read back as a question at task and ask.
D186 (owner, 2026-11-26): from the phone at "free" it is the same 3-second showing (on the phone too, where Stop
cancels it), not a fingerprint: nothing is spoken at the PC, so D174's reason for the fingerprint doesn't apply.
"""

import shlex
from dataclasses import dataclass

from jarvis.actions.registry import Action, Spec

# D182: words a coding agent will act on are read back or shown first; D191: so are words typed into Claude Desktop;
# F212: so is the choice picked in an agent's question (it may be "Yes, I trust this folder")
READ_BACK = ("agent.start", "agent.prompt", "agent.answer", "claudedesktop.prompt")
LEVELS = ("ask", "task", "free")
PROACTIVE = "proactive"  # D325: the origin of what the mind (or another part) does by itself
PROTECTED_SETTINGS = {"safety.level"}  # only you change these (UI, ctl, a spoken control word) — never an action
PROTECTED_SECTIONS = ("phone.", "keys.")  # v1.28 (D163): every phone setting too (who may reach Jarvis, which
# folders); D218: your keyboard shortcuts (they belong to the PC in front of you)


def protected(key) -> bool:
    """True for a setting only you may change (never an action, never a phone)."""
    return key in PROTECTED_SETTINGS or str(key).startswith(PROTECTED_SECTIONS)

# D62: read-only commands that may run without asking (first word only; arguments are still checked)
SHELL_ALLOW = {"ls", "cat", "head", "tail", "wc", "df", "du", "free", "uptime", "date", "whoami", "pwd", "echo",
               "uname", "which", "ps", "lsblk", "lscpu", "nproc", "hostname", "id", "file",
               "stat", "find", "grep", "sensors", "nvidia-smi", "ip", "ss"}  # D241: env, printenv ask (print keys)
# F208 (log 2026-11-27 01:22): looking at crashes and logs is read-only too, but only these subcommands and never
# these options (coredumpctl debug/dump write or start a debugger; journalctl --vacuum… deletes logs)
SHELL_READ_ONLY_SUB = {"coredumpctl": {"list", "info"}}
SHELL_WRITE_OPTIONS = {"coredumpctl": ("-o", "--output"),
                       "journalctl": ("--vacuum", "--rotate", "--flush", "--sync", "--relinquish", "--smart-relinquish",
                                      "--setup-keys", "--update-catalog")}
# Kayra's hard denies + obvious damage: never run, whatever the level
SHELL_DENY = {"rm", "rmdir", "dd", "mkfs", "shred", "kill", "pkill", "killall", "shutdown", "reboot", "poweroff",
              "halt", "sudo", "su", "doas", "pkexec", "chmod", "chown", "systemctl", "passwd", "crontab", "mount",
              "umount", "fdisk", "parted", "wipefs", "curl", "wget"}
SHELL_META = set(";|&><`$(){}\\\n")  # pipes, redirects, substitution: commands run without a shell, so refuse
# ---------- D241 (v1.29): the holes closed in shell commands ----------
# programs that run another program ("env rm -rf ~", "timeout 5 rm …"): the program they run is what counts
SHELL_WRAPPERS = {"env", "nice", "ionice", "nohup", "timeout", "setsid", "stdbuf", "time", "command", "exec", "xargs",
                  "chrt", "taskset", "flock", "watch", "unbuffer", "systemd-run", "runuser", "strace", "ltrace"}
SHELLS = {"sh", "bash", "zsh", "fish", "dash", "ksh", "csh", "tcsh", "busybox"}  # with -c: a hidden command line
# files with your keys and passwords: never read by a command Jarvis runs (its output reaches the brain and the log)
KEY_FILES = (".ssh", ".gnupg", "secrets.env", ".credentials.json", "keyring", "shadow", ".password-store", ".netrc",
             "id_rsa", "id_ed25519", ".jarvis/config", ".env", "devices.json")
# v1.40 (D272): uninstalling Jarvis is yours alone, in your own terminal: no command Jarvis runs may start it
UNINSTALL = ("uninstall.sh", "uninstall")
# a "read-only" program with one of these words changes something: it asks like any other command
SHELL_CHANGING = {"ip": ("add", "del", "delete", "set", "flush", "change", "replace", "append", "prepend"),
                  "ss": ("-K", "--kill"), "sensors": ("-s", "--set"), "date": ("-s", "--set"),
                  "find": ("-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"),
                  "nvidia-smi": ("-pl", "--power-limit", "-r", "--gpu-reset", "-pm", "--persistence-mode", "-ac",
                                 "--applications-clocks", "-rac", "-lgc", "-rgc", "-lmc", "-rmc", "-c",
                                 "--compute-mode", "-e", "--ecc-config", "-am", "-acp", "-mig")}

# D174 (owner's rule, F166): what still asks yes or no at "free". Deleting or moving files ("from my file system")…
FILES_ALWAYS_ASK = {"files.trash", "files.delete", "files.organize", "files.move"}
# D183, the no-cheat rule: these are "always" only while they would loosen a used-up work limit (actions/day.py),
# and then they ask yes or no at every level: no countdown at "free" that runs by itself
LIMIT_KINDS = {"jarvis.setting", "worktime.today_off"}
# F459 (a friend's Mac, 12-17): "close all the apps" was counted down and done during a Meet call. While another app
# holds the microphone (a call, most likely), closing everything asks yes or no at every level: no countdown.
CALL_ASKS = {"windows.close_all"}


def in_call() -> bool:
    """Is another app recording from a microphone now (a call)? False when that can't be told."""
    from jarvis.hands import media  # here, not at the top: only close-all needs it, and only when asked

    try:
        return bool(media.mic_user())
    except Exception:  # can't tell: never block the gate on it
        return False
# … and a click that spends money: these words in what is clicked (Send, Delete, Post … only count down at "free")
MONEY_WORDS = {"pay", "buy", "purchase", "order", "checkout", "subscribe", "donate", "payment"}


def money_words(action: Action) -> bool:
    """Does this action click or press something that spends money ("Pay now", "Place order", "Buy")?"""
    text = " ".join(str(v) for v in action.args.values() if isinstance(v, str)).lower()
    words = set("".join(c if c.isalnum() else " " for c in text).split())
    return bool(words & MONEY_WORDS)


@dataclass
class Verdict:
    """The policy's answer for one action."""
    decision: str  # ALLOW | COUNTDOWN | FINGERPRINT | CONFIRM | DENY
    reason: str


def classify(action: Action, spec: Spec, level: str) -> Verdict:
    """ALLOW / COUNTDOWN / FINGERPRINT / CONFIRM / DENY for `action` at safety `level` (ask | task | free)."""
    verdict = _classify(action, spec, level)
    if action.origin == PROACTIVE and verdict.decision == "COUNTDOWN":  # D325: nobody asked for it, so it asks
        return Verdict("CONFIRM", f"{verdict.reason}; Jarvis's own idea: asked first")
    if verdict.decision == "COUNTDOWN" and action.origin.startswith("remote:") and spec.kind not in READ_BACK:
        # D174: a phone's countdown would be spoken at the PC, where nobody may hear it; the owner's fingerprint on
        # the phone stands in for it (the phone opens its prompt by itself; no yes-or-no question). D186: a coding-agent
        # prompt keeps its silent 3-second showing instead (nothing is spoken; the phone shows it, with Stop)
        return Verdict("FINGERPRINT", f"{verdict.reason}; from the phone: your fingerprint, no question")
    return verdict


def _uninstalls(args: dict) -> bool:
    """v1.40 (D272): do an action's words start Jarvis's uninstall ("uninstall.sh", "jarvis uninstall")? Typing them
    into a terminal or a coding agent's prompt would get round the shell's deny list."""
    words = " ".join(str(value) for value in args.values()).lower()
    return "uninstall.sh" in words or "jarvis uninstall" in words or "run.py uninstall" in words


def _classify(action: Action, spec: Spec, level: str) -> Verdict:
    """The verdict as if asked at the PC (classify turns a phone's COUNTDOWN into FINGERPRINT)."""
    if level not in LEVELS:
        level = "ask"  # an unknown level is treated as the safest one
    risk = spec.risk_of(action.args) if spec.risk_of else spec.risk
    if _uninstalls(action.args):  # v1.40: not typed into a terminal or an agent's prompt either
        return Verdict("DENY", "only you can uninstall Jarvis, in your own terminal")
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
    if spec.kind in FILES_ALWAYS_ASK and risk != "read":  # D174: your files are deleted or moved: asks at every level
        return Verdict("CONFIRM", f"{spec.title}: deleting or moving your files always asks")
    if spec.kind in READ_BACK:  # D182: the owner checks the exact words an agent will act on
        if level == "free":
            return Verdict("COUNTDOWN", "safety level 'free': shown for 3 s, and 'stop' cancels it")
        return Verdict("CONFIRM", "a prompt to a coding agent is read back first")
    if spec.kind in CALL_ASKS and "*" not in (action.args.get("keep") or []) and in_call():
        return Verdict("CONFIRM", "an app is using the microphone (a call?): closing everything asks first")
    if risk == "always" and spec.kind in LIMIT_KINDS:
        return Verdict("CONFIRM", "your work time is used up today: loosening the limit asks first")
    if risk == "always":
        # D174: Send, Delete, Post … only count down at "free" (not for WhatsApp's own auto runner: it keeps a draft)
        if level == "free" and not money_words(action) and action.origin != "whatsapp":
            return Verdict("COUNTDOWN", "safety level 'free': said first, and 'stop' cancels it")
        return Verdict("CONFIRM", f"{spec.title}: always asks" + (" (it spends money)" if money_words(action) else ""))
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
    return _words_risk(words)


def _words_risk(words: list[str]) -> tuple[str, str]:
    """shell_risk for a command already split into words (also the command a wrapper runs, D241)."""
    if not words:
        return "deny", "a wrapper with no command after it"
    program = words[0].rsplit("/", 1)[-1]
    if program in SHELL_DENY:
        return "deny", f"'{program}' is on the deny list"
    if any(marker in word for word in words[1:] for marker in KEY_FILES):  # D241
        return "deny", "it touches files with your keys or passwords"
    if program in UNINSTALL or any(word.rsplit("/", 1)[-1] in UNINSTALL for word in words[1:]):  # v1.40
        return "deny", "only you can uninstall Jarvis, in your own terminal"
    if program in SHELLS and any(word.startswith("-") and "c" in word.lstrip("-") for word in words[1:]):
        return "deny", f"'{program} -c' runs a hidden command line: commands run without a shell"
    if program in SHELL_WRAPPERS:  # D241: what it runs decides; a wrapper itself is never read-only
        inner = _wrapped(program, words[1:])
        if not inner:  # "env" alone prints your environment (it may hold keys): it asks
            return "floor", f"'{program}' with no command shows your environment, so it asks"
        risk, why = _words_risk(inner)
        return ("deny", why) if risk == "deny" else ("floor", f"'{program}' runs another program, so it asks")
    if "/" in words[0] and program in SHELL_ALLOW:  # D241: /tmp/x/ls is not the real ls
        return "floor", f"'{words[0]}' is named by a path, so it asks"
    changing = SHELL_CHANGING.get(program, ())
    if program == "hostname" and any(not w.startswith("-") for w in words[1:]):
        return "floor", "'hostname NAME' renames the computer, so it asks"
    if changing and any(w in changing or w.startswith(tuple(f"{c}=" for c in changing)) for w in words[1:]):
        return "floor", f"'{program}' changes something with those options, so it asks"
    if program in SHELL_ALLOW:
        return "read", f"'{program}' is a read-only command"
    if program in SHELL_WRITE_OPTIONS and not any(w.startswith(SHELL_WRITE_OPTIONS[program]) for w in words[1:]) \
            and (program not in SHELL_READ_ONLY_SUB or (len(words) > 1 and words[1] in SHELL_READ_ONLY_SUB[program])):
        return "read", f"'{program}' only reads here"
    return "floor", f"'{program}' isn't on the read-only list, so it asks"


def _wrapped(program: str, rest: list[str]) -> list[str]:
    """The command a wrapper runs: its own options, NAME=value settings (env) and the first number (timeout,
    nice -n) are skipped. "timeout 5 rm -rf ~" -> ["rm", "-rf", "~"]."""
    words = list(rest)
    while words and (words[0].startswith("-") or "=" in words[0] or
                     (program in ("timeout", "nice", "ionice", "chrt", "taskset", "watch", "flock") and
                      words[0].replace(".", "").rstrip("smhd").isdigit())):
        word = words.pop(0)
        # an option that takes a value as the next word (nice -n 5, timeout -s KILL, ionice -c 3, watch -n 2)
        if word in ("-n", "-s", "-c", "-k", "-u", "-g", "-p", "--signal", "--kill-after", "--user") and words:
            words.pop(0)
    return words
