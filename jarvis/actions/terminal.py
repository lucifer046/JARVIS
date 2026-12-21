"""The terminal (v1.48, D334): the brain runs command lines the way Claude Code does, one step at a time.

    risk, why = terminal.judge("ps -eo rss,comm | sort -rn | head")   # ("read", …)
    code, output = terminal.run("free -h && df -h ~")                # what the commands printed

The owner's request (2026-12-21): for terminal work Jarvis runs commands, reads them and decides the next step,
instead of a new script per feature. Here: the `shell.run` action, how a line is read, judged and run.

- A line may use pipes (|), && and || and ; and ONE redirect to a file (> or >>); 2>&1, 2>/dev/null and < too.
  Variables, $(…), backticks, subshells and & (background) aren't supported: there is no shell.
- Each part runs as an argument list (shell=False, AGENTS.md §5); Jarvis chains them. `cd` is done here and kept for
  CWD_KEEP_S, so a request's next step runs in the same folder. ~ and * ? [ ] are expanded like a shell would.
- Each part is judged by what it does; in a line the riskiest part decides (RISKS, lowest first):
    read    runs freely (ps, free, df, grep, journalctl, systemctl status, hyprctl clients …)
    change  runs at "free" and "task", asks at "ask" (cp, mv to a new name, mkdir, touch, git commit, extracting …)
    loss    said first at "free" ("stop" cancels), asked at the others (rm, overwriting, kill, closing a window …)
    always  asks at every level (sudo, a change in a system folder or in ~/.jarvis, a download or anything sent out)
    deny    never (key files, disks, killing by name, the uninstall, a hidden command line, shutting down)
  Anything not recognised counts as loss. Only the owner's own requests get the terminal (policy.py: never the
  proactive mind, WhatsApp, a scheduled send or a voice that isn't the owner's).
- The commands run without the owner's keys in their environment (KEY_NAMES), with no pager and no colours, and
  sudo never waits for a password (-n): it fails at once and says a password is needed.
"""

import glob
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from jarvis.actions.registry import Spec, register

RISKS = ("read", "change", "loss", "always", "deny")
TIMEOUT_S = 45  # one line; the brain waits at most 60 s for a tool (brain/claude/mcp_server.py)
OUTPUT_CHARS = 8000  # what the brain reads of a line's output; longer output keeps its start and its end
CWD_KEEP_S = 600  # a `cd` holds for the rest of the request (10 minutes), then the home folder again
STATE: dict = {"cwd": "", "at": 0.0}

# ---------- what each program is ----------

# only look: never asked
READ = {"ls", "cat", "head", "tail", "wc", "df", "du", "free", "uptime", "date", "whoami", "pwd", "echo", "uname",
        "which", "ps", "lsblk", "lscpu", "nproc", "hostname", "id", "file", "stat", "find", "grep", "egrep", "fgrep",
        "rg", "sensors", "nvidia-smi", "ip", "ss", "sort", "uniq", "cut", "tr", "nl", "tac", "rev", "column", "diff",
        "cmp", "md5sum", "sha1sum", "sha256sum", "basename", "dirname", "realpath", "readlink", "tree", "pgrep",
        "pstree", "pidof", "vmstat", "iostat", "mpstat", "lsof", "lsusb", "lspci", "lsmod", "dmesg", "upower", "acpi",
        "fc-list", "jq", "numfmt", "printf", "seq", "top", "zramctl", "last", "loginctl", "swapon", "sed",
        "awk", "gawk", "tee", "journalctl", "coredumpctl", "systemctl", "hyprctl", "git", "pactl", "wpctl",
        "playerctl", "nmcli", "brightnessctl", "pacman", "flatpak", "crontab", "ping", "dig", "host", "nslookup",
        "tracepath", "xdg-mime", "cd"}
# ordinary changes: run at "free" and "task" (a path in a system folder or an overwrite raises them: _paths)
CHANGE = {"cp", "mv", "ln", "mkdir", "touch", "install", "tar", "unzip", "7z", "gzip", "gunzip", "xz", "unxz",
          "bzip2", "bunzip2", "zstd", "xdg-open", "notify-send"}
# lose something: said first at "free", asked at the others
LOSS = {"rm", "rmdir", "unlink", "trash", "trash-put", "gio", "kill", "chmod", "chown", "chgrp", "truncate"}
# reach outside the PC (a download, an upload, another machine): always asked
OUTSIDE = {"curl", "wget", "scp", "sftp", "ssh", "rsync", "nc", "ncat", "ftp", "aria2c", "yt-dlp", "pip", "pip3",
           "npm", "npx", "pnpm", "yarn", "uv", "cargo", "gh", "docker", "podman", "yay", "paru", "sudo"}
# never: disks, accounts, power (Jarvis has its own actions for that), killing by name (AGENTS.md §5)
DENY = {"dd": "it writes whole disks", "mkfs": "it wipes a disk", "shred": "it destroys files for good",
        "wipefs": "it wipes a disk", "fdisk": "it changes disk partitions", "sfdisk": "it changes disk partitions",
        "parted": "it changes disk partitions", "passwd": "it changes a password", "su": "it changes user",
        "doas": "it runs as another user", "pkexec": "it runs as another user", "pkill": "it kills by name",
        "killall": "it kills by name", "shutdown": "use the power action", "reboot": "use the power action",
        "poweroff": "use the power action", "halt": "use the power action", "mount": "it mounts disks",
        "umount": "it unmounts disks"}
# programs that run another program: the program they run decides (D241); env alone prints the environment
WRAPPERS = {"env", "nice", "ionice", "nohup", "timeout", "setsid", "stdbuf", "time", "command", "exec", "xargs",
            "chrt", "taskset", "flock", "watch", "unbuffer", "systemd-run", "runuser", "strace", "ltrace"}
SHELLS = {"sh", "bash", "zsh", "fish", "dash", "ksh", "csh", "tcsh", "busybox"}  # with -c: a hidden command line
# files with the owner's keys and passwords: never read or written (the output reaches the brain and the log)
KEY_FILES = (".ssh", ".gnupg", "secrets.env", ".credentials.json", "keyring", "shadow", ".password-store", ".netrc",
             "id_rsa", "id_ed25519", ".jarvis/config", ".env", "devices.json", "environ")
UNINSTALL = ("uninstall.sh", "uninstall")  # v1.40 (D272): only the owner uninstalls, in their own terminal
SYSTEM = ("/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64", "/boot", "/efi", "/opt", "/var", "/srv", "/root",
          "/sys", "/dev", "/proc", "/run")
# the commands' environment: no keys (an `env` or a crash report could print them), no pager, no colours
KEY_NAMES = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH|COOKIE", re.I)
PLAIN = {"PAGER": "cat", "GIT_PAGER": "cat", "SYSTEMD_PAGER": "", "SYSTEMD_COLORS": "0", "NO_COLOR": "1",
         "TERM": "dumb", "GIT_TERMINAL_PROMPT": "0"}


class Refused(ValueError):
    """A line that can't be read or run here (a variable, $(…), a background &)."""


# ---------- reading a line ----------

def tokens(line: str) -> list[tuple[str, str, bool]]:
    """The line's words and operators like a shell reads them: [(kind, text, quoted)], kind "w" (a word) or "op"
    (| || && ; > >> < 2> 2>&1). Single quotes keep everything ($ too: awk '{print $1}'). Raises Refused."""
    found: list[tuple[str, str, bool]] = []
    word, quoted, started, i = "", False, False, 0

    def end_word():
        """Close the word being read (an empty "" still counts as a word)."""
        nonlocal word, quoted, started
        if started:
            found.append(("w", word, quoted))
        word, quoted, started = "", False, False

    while i < len(line):
        char = line[i]
        if char == "'":  # 1. quotes: everything up to the closing one, as it is
            close = line.find("'", i + 1)
            if close < 0:
                raise Refused("a quote isn't closed")
            word, quoted, started, i = word + line[i + 1:close], True, True, close + 1
            continue
        if char == '"':
            i, quoted, started = i + 1, True, True
            while i < len(line) and line[i] != '"':
                if line[i] in "$`":
                    raise Refused("variables and $(…) aren't supported (no shell): put the value in the line itself")
                if line[i] == "\\" and i + 1 < len(line) and line[i + 1] in '"\\':
                    i += 1
                word, i = word + line[i], i + 1
            if i >= len(line):
                raise Refused("a quote isn't closed")
            i += 1
            continue
        if char == "\\" and i + 1 < len(line):  # 2. an escaped character is just that character
            word, started, i = word + line[i + 1], True, i + 2
            quoted = True
            continue
        if char in "$`":  # 3. what a shell would do and this can't
            raise Refused("variables and $(…) aren't supported (no shell): put the value in the line itself")
        if char in "()":
            raise Refused("subshells ( … ) aren't supported: run the parts as separate lines")
        if char.isspace() or char in "|&;<>":
            if char == ">" and word == "2" and not quoted:  # 2> or 2>&1 written right after a 2
                word, started = "", False
                op = "2>&1" if line.startswith("2>&1", i - 1) else "2>"
                found.append(("op", op, False))
                i += 3 if op == "2>&1" else 1
                continue
            end_word()
            if char == "\n":
                found.append(("op", ";", False))
            elif not char.isspace():  # 4. an operator: the longest one that fits
                op = next(o for o in ("&&", "||", ">>", "&>", "|", ";", ">", "<", "&") if line.startswith(o, i))
                if op in ("&", "&>"):
                    raise Refused("running in the background (&) isn't supported")
                found.append(("op", op, False))
                i += len(op)
                continue
            i += 1
            continue
        word, started, i = word + char, True, i + 1
    end_word()
    return found


def parse(line: str) -> list[tuple[str, list[dict]]]:
    """The line as steps: [(joined_by, pipeline)], joined_by "" for the first, then "&&", "||" or ";". A pipeline is
    a list of commands {words: [(text, quoted)], out: (path, append) | None, err: "" | "out" | path, into: path}."""
    steps: list[tuple[str, list[dict]]] = []
    joined, pipeline, command, redirects = "", [], {"words": [], "out": None, "err": "", "into": ""}, 0
    items = tokens(line)
    i = 0
    while i < len(items):
        kind, text, quoted = items[i]
        if kind == "w":
            command["words"].append((text, quoted))
        elif text in (">", ">>", "2>", "<"):
            if i + 1 >= len(items) or items[i + 1][0] != "w":
                raise Refused(f"'{text}' needs a file name after it")
            target = items[i + 1][1]
            if text == "2>":
                command["err"] = target
            elif text == "<":
                command["into"] = target
            else:
                redirects += 1
                if redirects > 1:
                    raise Refused("only one redirect to a file in a line")
                command["out"] = (target, text == ">>")
            i += 2
            continue
        elif text == "2>&1":
            command["err"] = "out"
        else:  # | && || ;
            if not command["words"]:
                if text == ";" and not pipeline:  # an empty part ("a;;b" or a trailing newline) is skipped
                    i += 1
                    continue
                raise Refused(f"nothing before '{text}'")
            pipeline.append(command)
            command = {"words": [], "out": None, "err": "", "into": ""}
            if text != "|":
                steps.append((joined, pipeline))
                joined, pipeline = text, []
        i += 1
    if command["words"]:
        pipeline.append(command)
    elif pipeline:
        raise Refused("a pipe with nothing after it")
    if pipeline:
        steps.append((joined, pipeline))
    if not steps:
        raise Refused("empty command")
    return steps


def cwd() -> str:
    """The folder commands run in: the last `cd` for CWD_KEEP_S, otherwise the home folder."""
    if STATE["cwd"] and time.time() - STATE["at"] < CWD_KEEP_S and os.path.isdir(STATE["cwd"]):
        return STATE["cwd"]
    return str(Path.home())


def expand(words: list[tuple[str, bool]], here: str) -> list[str]:
    """~ and * ? [ ] in unquoted words, as a shell expands them (a pattern with no match stays as it is)."""
    out: list[str] = []
    for text, quoted in words:
        if quoted:
            out.append(text)
            continue
        if text == "~" or text.startswith("~/"):
            text = str(Path.home()) + text[1:]
        if any(c in text for c in "*?[") and (found := sorted(glob.glob(text, root_dir=here))):
            out.extend(found)
            continue
        out.append(text)
    return out


# ---------- judging ----------

def judge(line: str, here: str | None = None) -> tuple[str, str]:
    """(risk, why) for a whole line: the riskiest part decides. `cd` in the line moves where later parts are judged."""
    try:
        steps = parse(line)
    except Refused as error:
        return "deny", str(error)
    here = here or cwd()
    worst = ("read", "it only reads")
    for _joined, pipeline in steps:
        for command in pipeline:
            words = expand(command["words"], here)
            found = judge_words(words, here)
            if words and words[0] == "cd":
                here = _cd_target(words, here)
            if command["out"]:  # > or >>: a file written
                found = _worse(found, _written(command["out"][0], here, overwrite=not command["out"][1]))
            if command["err"] not in ("", "out"):  # 2> file
                found = _worse(found, _written(command["err"], here, overwrite=True))
            if command["into"] and any(marker in command["into"] for marker in KEY_FILES):  # < file: only read
                found = ("deny", "it touches files with your keys or passwords")
            worst = _worse(worst, found)
            if worst[0] == "deny":
                return worst
    return worst


def _worse(a: tuple[str, str], b: tuple[str, str]) -> tuple[str, str]:  # the riskier of two verdicts
    return b if RISKS.index(b[0]) > RISKS.index(a[0]) else a


def _path(word: str, here: str) -> Path:
    """A word as an absolute path (resolved against `here`, links not followed)."""
    return Path(os.path.normpath(os.path.join(here, os.path.expanduser(word))))


def _written(target: str, here: str, overwrite: bool) -> tuple[str, str]:
    """A file a redirect writes: key files never, system folders and ~/.jarvis always ask, overwriting is loss."""
    path = _path(target, here)
    if str(path) == "/dev/null":
        return "read", "output thrown away"
    if any(marker in str(path) for marker in KEY_FILES):
        return "deny", "it touches files with your keys or passwords"
    if _in(path, SYSTEM) or _in(path, (str(Path.home() / ".jarvis"),)):
        return "always", f"it writes {path}, in a system folder or Jarvis's own data, so it always asks"
    if overwrite and path.is_file() and path.stat().st_size > 0:
        return "loss", f"'>' would overwrite {path.name}"
    return "change", f"it writes {path.name}"


def _in(path: Path, folders: tuple) -> bool:
    """Is the path one of these folders or inside one?"""
    text = str(path)
    return any(text == folder or text.startswith(folder.rstrip("/") + "/") for folder in folders)


def _cd_target(words: list[str], here: str) -> str:  # where `cd` goes (no argument: home)
    return str(_path(words[1], here)) if len(words) > 1 else str(Path.home())


def judge_words(words: list[str], here: str) -> tuple[str, str]:
    """(risk, why) for one command's words (after ~ and * were expanded)."""
    if not words:
        return "deny", "an empty command"
    program = words[0].rsplit("/", 1)[-1]
    rest = words[1:]
    # 1. never, whatever the level
    if any(marker in word for word in rest for marker in KEY_FILES):  # D241
        return "deny", "it touches files with your keys or passwords"
    if program in UNINSTALL or any(word.rsplit("/", 1)[-1] in UNINSTALL for word in rest):  # v1.40
        return "deny", "only you can uninstall Jarvis, in your own terminal"
    if program.startswith("mkfs"):
        program = "mkfs"
    if program in DENY:
        return "deny", f"'{program}' never runs here: {DENY[program]}"
    if program in SHELLS and any(w.startswith("-") and "c" in w.lstrip("-") for w in rest):
        return "deny", f"'{program} -c' hides a command line: write the commands themselves"
    # 2. a program that runs another one: that one decides
    if program in WRAPPERS:
        inner = _wrapped(program, rest)
        if not inner:
            return "always", f"'{program}' alone shows your environment, so it asks"
        return judge_words(inner, here)
    if program == "sudo":
        inner = [w for w in rest if not w.startswith("-")]
        found = judge_words(inner, here) if inner else ("deny", "sudo with no command")
        return found if found[0] == "deny" else ("always", "sudo runs as the administrator, so it always asks")
    if "/" in words[0] and program in READ | CHANGE:  # D241: /tmp/x/ls is not the real ls
        return "loss", f"'{words[0]}' is named by a path, so it counts as unknown"
    # 3. what the program does with these words
    found = _program(program, rest, here)
    if found[0] in ("change", "loss"):  # a change in a system folder or Jarvis's own data always asks
        for word in rest:
            if not word.startswith("-") and ("/" in word or word.startswith(".")):
                path = _path(word, here)
                if _in(path, SYSTEM) or _in(path, (str(Path.home() / ".jarvis"),)):
                    return "always", f"it changes {path}, in a system folder or Jarvis's own data, so it always asks"
    return found


def _program(program: str, rest: list[str], here: str) -> tuple[str, str]:
    """The risk of one known program with its arguments; anything unknown is loss."""
    if program == "git" and rest[:1] == ["-C"]:  # git -C FOLDER status: the folder isn't the subcommand
        rest = rest[2:]
    options = [w for w in rest if w.startswith("-")]
    args = [w for w in rest if not w.startswith("-")]
    sub = args[0] if args else ""
    if program in OUTSIDE:
        if any(w in ("--version", "-V", "--help") for w in rest) or sub in ("list", "ls", "show", "status", "ps",
                                                                            "images", "freeze", "outdated"):
            return "read", f"'{program} {sub}' only reads"
        return "always", f"'{program}' reaches outside this computer (a download or a send), so it always asks"
    if program == "rm":  # never the home folder, the root or a top-level folder
        for word in args:
            path = _path(word, here)
            if path in (Path("/"), Path.home()) or len(path.parts) <= 2:
                return "deny", f"removing {path} would wipe far too much"
            if path.parent == Path.home() and path.is_dir():  # a whole folder of the home (Documents): always asked
                return "always", f"removing {path} takes a whole folder of your home, so it always asks"
        return "loss", "'rm' deletes, so it is said first"
    if program == "kill":
        if any(not (w.isdigit() or w.isupper()) for w in args) or any(w in ("1", "0") for w in args) or "-1" in rest:
            return "deny", "kill takes a process number (never a name, never -1 or 1); closing the window is better"
        return "loss", "'kill' stops a program, and its unsaved work is lost"
    if program in LOSS:
        if program == "gio" and sub != "trash":
            return "loss", f"'gio {sub}' isn't known here, so it counts as loss"
        return "loss", f"'{program}' can lose something, so it is said first"
    if program in ("cp", "mv", "ln", "install"):
        return _copy(program, options, args, here)
    if program == "tee":
        clobber = "-a" not in options and "--append" not in options
        lost = clobber and any(_path(w, here).is_file() and _path(w, here).stat().st_size for w in args)
        return ("loss", "'tee' would overwrite a file") if lost else ("change", "'tee' writes a file") if args \
            else ("read", "'tee' only passes the text on")
    if program in CHANGE:
        if program in ("tar", "unzip", "7z") and (any(o.lstrip("-").startswith("t") or o in ("-l", "--list")
                                                      for o in options) or sub == "l"):
            return "read", f"'{program}' only lists here"
        return "change", f"'{program}' makes an ordinary change"
    if program in READ:
        return _reader(program, options, args, sub)
    return "loss", f"'{program}' isn't a command Jarvis knows, so it counts as loss (said first)"


def _copy(program: str, options: list[str], args: list[str], here: str) -> tuple[str, str]:
    """cp / mv / ln / install: a change, or loss when it would replace a file that is there already."""
    if len(args) < 2:
        return "change", f"'{program}' makes an ordinary change"
    keep = any(o in ("-n", "--no-clobber", "--update=none") for o in options)
    target = _path(args[-1], here)
    sources = [_path(w, here) for w in args[:-1]]
    landing = [target / s.name for s in sources] if target.is_dir() else [target]
    if not keep and any(p.exists() and not p.is_dir() for p in landing):
        return "loss", f"'{program}' would replace {landing[0].name}, which is there already"
    if program == "mv" and any(_in(s, SYSTEM) for s in sources):
        return "always", "it moves something out of a system folder, so it always asks"
    return "change", f"'{program}' makes an ordinary change"


GIT_READ = {"status", "log", "diff", "show", "rev-parse", "ls-files", "blame", "describe", "shortlog", "reflog",
            "remote", "grep", "help", "version", "--version", ""}
GIT_LOSS = {"reset", "clean", "restore", "checkout", "rm", "stash", "rebase", "filter-branch"}
GIT_OUTSIDE = {"push", "pull", "fetch", "clone", "submodule", "send-email", "request-pull"}
HYPR_LOSS = {"closewindow", "killactive", "kill", "exec", "execr", "exit", "forcekillactive", "signal",
             "signalwindow"}


def _reader(program: str, options: list[str], args: list[str], sub: str) -> tuple[str, str]:
    """A program that usually only reads; some options or subcommands make it change something."""
    changing = {"ip": ("add", "del", "delete", "set", "flush", "change", "replace", "append", "prepend"),
                "ss": ("-K", "--kill"), "sensors": ("-s", "--set"), "date": ("-s", "--set"), "swapon": (),
                "find": ("-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"),
                "nvidia-smi": ("-pl", "--power-limit", "-r", "--gpu-reset", "-pm", "--persistence-mode", "-ac",
                               "--applications-clocks", "-rac", "-lgc", "-rgc", "-lmc", "-rmc", "-c",
                               "--compute-mode", "-e", "--ecc-config", "-am", "-acp", "-mig"),
                "sort": ("-o", "--output"), "sed": ("-i", "--in-place"),
                "journalctl": ("--vacuum", "--rotate", "--flush", "--sync", "--relinquish", "--smart-relinquish",
                               "--setup-keys", "--update-catalog"), "coredumpctl": ("-o", "--output")}
    for word in options + args:
        for flag in changing.get(program, ()):
            # "--vacuum-time=1d" starts with "--vacuum"; sed's -i may carry a suffix ("-i.bak")
            if word == flag or word.startswith(f"{flag}=") or (flag.startswith("--") and word.startswith(flag)) \
                    or (program == "sed" and flag == "-i" and word.startswith("-i")):
                return "loss", f"'{program}' changes something with those options"
    if program == "hostname" and args:
        return "always", "'hostname NAME' renames the computer"
    if program == "swapon" and args:
        return "always", "'swapon' with a device changes the system's swap"
    if program in ("awk", "gawk") and args and re.search(r"system\s*\(|getline|\|\s*\"|(?:print|printf)\b[^;}]*>\s*\"",
                                                         args[0]):
        return "loss", f"this '{program}' program runs commands or writes files"
    if program == "coredumpctl" and sub not in ("", "list", "info"):
        return "loss", f"'coredumpctl {sub}' does more than read"
    if program == "systemctl":
        if sub in ("", "status", "list-units", "list-unit-files", "list-timers", "is-active", "is-enabled",
                   "is-failed", "show", "cat", "list-dependencies"):
            return "read", "'systemctl' only reads here"
        return ("loss", f"'systemctl --user {sub}' starts or stops your own services") if "--user" in options \
            else ("always", f"'systemctl {sub}' changes the system, so it always asks")
    if program == "hyprctl":
        if sub == "dispatch":
            what = args[1] if len(args) > 1 else ""
            return ("loss", f"'hyprctl dispatch {what}' closes or starts something") if what in HYPR_LOSS \
                else ("change", "'hyprctl dispatch' moves the view or a window")
        if sub in ("keyword", "reload", "setcursor", "switchxkblayout", "output", "notify", "dismissnotify",
                   "seterror", "setprop", "plugin"):
            return "change", f"'hyprctl {sub}' changes the desktop"
        if sub == "kill":
            return "loss", "'hyprctl kill' kills the window clicked next"
        return "read", "'hyprctl' only reads here"
    if program == "git":
        if sub in GIT_OUTSIDE:
            return "always", f"'git {sub}' reaches another computer, so it always asks"
        if sub in GIT_LOSS or (sub == "branch" and any(o in ("-d", "-D", "--delete", "-f") for o in options)):
            return "loss", f"'git {sub}' can lose work, so it is said first"
        if sub in GIT_READ or (sub in ("branch", "tag", "config") and not args[1:] and not set(options) - {
                "-a", "-v", "-l", "--list", "-r", "--show-current", "--get", "--global", "--local"}):
            return "read", f"'git {sub}' only reads"
        return "change", f"'git {sub}' makes an ordinary change"
    if program in ("pactl", "wpctl", "playerctl", "brightnessctl", "nmcli") and sub not in (
            "", "list", "info", "status", "get-volume", "inspect", "metadata", "get", "device", "connection",
            "general", "radio", "-l", "position"):
        return "change", f"'{program} {sub}' changes a setting"
    if program == "nmcli" and any(w in ("connect", "disconnect", "up", "down", "delete", "add", "modify", "on", "off")
                                  for w in args):
        return "change", "'nmcli' changes the network"
    if program == "pacman" and not any(o.startswith(("-Q", "-F", "-T", "-V", "--query", "--files", "--version"))
                                       for o in options):
        return "always", "'pacman' installs or removes software, so it always asks"
    if program == "flatpak" and sub not in ("list", "info", "search", "--version", "remotes", "history"):
        return "always", "'flatpak' installs or removes software, so it always asks"
    if program == "crontab" and options != ["-l"]:
        return "always", "'crontab' changes scheduled jobs, so it always asks"
    if program in ("ping", "dig", "host", "nslookup", "tracepath"):
        return "change", f"'{program}' sends a small test to the network"
    return "read", f"'{program}' only reads"


def _wrapped(program: str, rest: list[str]) -> list[str]:
    """The command a wrapper runs: its own options, NAME=value settings and the first number are skipped.
    "timeout 5 rm -rf ~" -> ["rm", "-rf", "~"]."""
    words = list(rest)
    while words and (words[0].startswith("-") or "=" in words[0] or
                     (program in ("timeout", "nice", "ionice", "chrt", "taskset", "watch", "flock") and
                      words[0].replace(".", "").rstrip("smhd").isdigit())):
        word = words.pop(0)
        # an option that takes a value as the next word (nice -n 5, timeout -s KILL, ionice -c 3, watch -n 2)
        if word in ("-n", "-s", "-c", "-k", "-u", "-g", "-p", "--signal", "--kill-after", "--user") and words:
            words.pop(0)
    return words


# ---------- running ----------

def environment() -> dict:
    """The commands' environment: Jarvis's own, without anything that looks like a key, plain text only."""
    return {**{k: v for k, v in os.environ.items() if not KEY_NAMES.search(k)}, **PLAIN}


def run(line: str, timeout: float = TIMEOUT_S) -> tuple[int, str]:
    """Run a whole line: (exit code of the last step run, what it printed, stdout and stderr together). Raises Refused
    for a line that can't be read, TimeoutError when it takes longer than `timeout` (what ran is stopped)."""
    steps = parse(line)
    deadline = time.monotonic() + timeout
    here, code, printed = cwd(), 0, []
    for joined, pipeline in steps:
        if (joined == "&&" and code != 0) or (joined == "||" and code == 0):
            continue
        first = expand(pipeline[0]["words"], here)
        if len(pipeline) == 1 and first and first[0] == "cd":  # 1. cd is done here: there is no shell to keep it
            target = _cd_target(first, here)
            if not os.path.isdir(target):
                code = 1
                printed.append(f"cd: no such folder: {target}")
                continue
            here, code = target, 0
            STATE.update(cwd=here, at=time.time())
            continue
        code, text = _pipeline(pipeline, here, deadline)  # 2. the parts, joined by pipes
        if text:
            printed.append(text)
    return code, clip("\n".join(printed).strip())


def _pipeline(pipeline: list[dict], here: str, deadline: float) -> tuple[int, str]:
    """Start each command with the previous one's output as its input; wait for the last. (exit code, printed)."""
    env, processes, opened = environment(), [], []
    errors = tempfile.TemporaryFile()  # every part's error text, in order; a file, so a chatty part never blocks
    opened.append(errors)
    try:
        previous = subprocess.DEVNULL
        for index, command in enumerate(pipeline):
            words = expand(command["words"], here)
            if words[0] == "sudo" and "-n" not in words:  # never wait for a password nobody can type
                words.insert(1, "-n")
            source = previous
            if command["into"]:
                source = open(_path(command["into"], here), "rb")  # noqa: SIM115 (closed in finally)
                opened.append(source)
            last = index == len(pipeline) - 1
            target = subprocess.PIPE
            if command["out"]:
                target = open(_path(command["out"][0], here), "ab" if command["out"][1] else "wb")  # noqa: SIM115
                opened.append(target)
            err = subprocess.STDOUT if command["err"] == "out" else errors
            if command["err"] not in ("", "out"):
                err = open(_path(command["err"], here), "wb")  # noqa: SIM115
                opened.append(err)
            process = subprocess.Popen(words, stdin=source, stdout=target, stderr=err, cwd=here, env=env)
            if previous not in (subprocess.DEVNULL,) and hasattr(previous, "close"):
                previous.close()  # the next part owns it now: the earlier one gets SIGPIPE when it stops reading
            processes.append(process)
            previous = process.stdout if not last and process.stdout else subprocess.DEVNULL
        try:
            out, _ = processes[-1].communicate(timeout=max(0.1, deadline - time.monotonic()))
            for process in processes[:-1]:
                process.wait(timeout=max(0.1, deadline - time.monotonic()))
        except subprocess.TimeoutExpired as error:
            for process in processes:  # only the processes this line started, by their own handle
                process.kill()
            raise TimeoutError("the command took too long and was stopped") from error
        errors.seek(0)
        text = (out or b"").decode("utf-8", "replace") + errors.read().decode("utf-8", "replace")
        return processes[-1].returncode, text.strip()
    except TimeoutError:  # an OSError too, but never "not executable": said as it is
        raise
    except FileNotFoundError as error:  # a program that isn't installed, or a redirect into a missing folder
        return 127, f"{error.filename or 'that program'}: no such program or file"
    except OSError as error:  # not executable, a folder given as a program …
        return 126, str(error)
    finally:
        for handle in opened:
            handle.close()


def clip(text: str) -> str:
    """At most OUTPUT_CHARS: the start and the end of a long output, with how much was left out between them."""
    if len(text) <= OUTPUT_CHARS:
        return text
    head, tail = text[:OUTPUT_CHARS * 3 // 4], text[-OUTPUT_CHARS // 4:]
    return f"{head}\n… ({len(text) - len(head) - len(tail)} characters left out) …\n{tail}"


def _shell(args: dict) -> str:
    """The shell.run action: run the line; a read that ends with an error code still returns what it printed (grep
    finding nothing isn't a failure), a change that fails raises, so the gate records it as failed."""
    line = str(args["command"])
    try:
        code, output = run(line)
    except Refused as error:
        raise ValueError(str(error)) from error
    if code != 0:
        if judge(line)[0] == "read":
            return f"(exit code {code})\n{output}".strip()
        raise RuntimeError(f"exit code {code}: {output}".strip())
    return output or "Done (no output)."


register(Spec(
    kind="shell.run", title="Run a command line in the terminal", risk="floor",  # policy.py judges the line itself
    run=_shell,
    describe=lambda a: f"run the command: {a.get('command')}",
    args={"command": "a command line: pipes, && and ; and one > or >> allowed; no variables or $(…)"},
    example={"command": "uptime"},
))
