"""System administration and a defensive security check (v1.26, D152): updates, packages, Docker, git.

    sys.updates      {}                 how many updates are waiting (pacman + AUR), the biggest names; read-only
    sys.update       {}                 opens a terminal running Omarchy's updater (you type your password there)
    sys.packages     {name?}            is a package installed (and which version), how many, how many orphans
    sys.install      {name}             opens a terminal: sudo pacman -S <name>
    sys.remove       {name}             opens a terminal: sudo pacman -Rs <name>
    docker.status    {}                 running and stopped containers
    docker.start / docker.stop {name}   one container (undo does the opposite)
    git.status       {name?}            one project's branch, changes, ahead / behind, last commit; with no name,
                                        every project that has changes not committed or not pushed
    system.security  {}                 read-only: firewall, ports open to the network, SSH server, failed logins,
                                        waiting updates, disk encryption, screen lock, Jarvis's secrets file
    system.ports     {port?}            read-only: which program listens on a port (F259; "what's on 5173?")

Jarvis never runs sudo itself: anything that needs root opens a terminal where YOU see the command and type your
password, so a model can't change the system on its own (safety.md §1). Everything else is shell=False, an argument
list and a timeout through hands/tools.py. A missing tool is said as "unavailable".
"""

import os
import re
import stat
import time
from pathlib import Path

from jarvis.actions import diagnose
from jarvis.actions.registry import Spec, register
from jarvis.core import paths, platform
from jarvis.hands import apps, macos_system, tools

SLOW_S = 60  # checkupdates and yay ask the mirrors: they can take this long
PACKAGE = re.compile(r"^[a-z0-9@._+-]{1,100}$")  # a pacman package name (nothing a shell could read as code)
CONTAINER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")  # a Docker container name or id


# ---------- updates and packages ----------

def pending_updates() -> tuple[list[str], list[str]]:
    """(official, aur) package names with an update waiting. tools.Unavailable when checkupdates is missing."""
    try:
        official = tools.read(["checkupdates"], timeout=SLOW_S).splitlines()
    except RuntimeError as error:
        if "exit code 2" not in str(error):  # checkupdates exits 2 when there is nothing to update
            raise
        official = []
    aur: list[str] = []
    if tools.have("yay"):
        try:
            aur = tools.read(["yay", "-Qua"], timeout=SLOW_S).splitlines()
        except RuntimeError:
            aur = []  # yay exits 1 when the AUR has nothing new
    return [line.split()[0] for line in official if line.strip()], [line.split()[0] for line in aur if line.strip()]


def _updates(_args: dict) -> str:
    """'12 updates are waiting (2 from the AUR): linux, firefox, mesa …'."""
    official, aur = pending_updates()
    total = len(official) + len(aur)
    if not total:
        return "Your system is up to date."
    kernel = " The kernel is among them, so restart after updating." if any(
        name.startswith("linux") and name.split("-")[0] == "linux" for name in official) else ""
    names = ", ".join((official + aur)[:6])
    return (f"{total} updates are waiting{f' ({len(aur)} from the AUR)' if aur else ''}: {names}"
            f"{' …' if total > 6 else ''}.{kernel} Say 'update my system' to open the updater.")


def _terminal(command: list[str], title: str) -> None:
    """Open your terminal running the command and keep it open afterwards, so you can read what happened. The
    command's words are passed as arguments to bash, never pasted into its script (no injection)."""
    if not tools.have("xdg-terminal-exec"):
        raise tools.Unavailable("xdg-terminal-exec isn't installed, so I can't open a terminal for this")
    script = 'echo "Jarvis: $0"; "$@"; echo; read -rp "Done. Press Enter to close." _'
    apps.launch(["xdg-terminal-exec", "bash", "-c", script, title, *command])


def _update(_args: dict) -> str:
    """Open a terminal running Omarchy's updater (or pacman -Syu where there is none)."""
    updater = ["omarchy-update"] if tools.have("omarchy-update") else ["sudo", "pacman", "-Syu"]
    _terminal(updater, "updating the system")
    return "I've opened the updater in a terminal. Type your password there; I don't see it."


def _package(args: dict) -> str:
    """The package name from args, checked."""
    name = str(args.get("name") or "").strip().lower()
    if not PACKAGE.match(name):
        raise ValueError("say the package's name (letters, digits, - . _ + only)")
    return name


def _packages(args: dict) -> str:
    """'firefox 133.0-1 is installed.' or the counts of installed, explicitly installed and orphan packages."""
    if args.get("name"):
        name = _package(args)
        try:
            return f"{tools.read(['pacman', '-Q', name])} is installed."
        except RuntimeError:
            return f"{name} isn't installed."
    every = tools.read(["pacman", "-Qq"], timeout=15).splitlines()
    explicit = tools.read(["pacman", "-Qqe"], timeout=15).splitlines()
    try:
        orphans = tools.read(["pacman", "-Qqdt"], timeout=15).splitlines()
    except RuntimeError:
        orphans = []  # pacman exits 1 when there are no orphans
    return (f"{len(every)} packages are installed, {len(explicit)} of them by you. "
            + (f"{len(orphans)} {'is' if len(orphans) == 1 else 'are'} no longer needed by anything "
               f"({', '.join(orphans[:4])})." if orphans else "None are left over."))


def _install(args: dict) -> str:
    """Open a terminal that installs the package (you confirm with your password)."""
    name = _package(args)
    _terminal(["sudo", "pacman", "-S", "--", name], f"installing {name}")
    return f"I've opened a terminal to install {name}. Type your password there."


def _remove(args: dict) -> str:
    """Open a terminal that removes the package and what only it needed."""
    name = _package(args)
    _terminal(["sudo", "pacman", "-Rs", "--", name], f"removing {name}")
    return f"I've opened a terminal to remove {name}. Type your password there."


# ---------- Docker ----------

def containers() -> list[dict]:
    """Every container: name, image, state ('running', 'exited' …), status words. Unavailable without Docker."""
    try:
        out = tools.read(["docker", "ps", "-a", "--format", "{{.Names}}\t{{.Image}}\t{{.State}}\t{{.Status}}"],
                         timeout=10)
    except RuntimeError as error:
        if "permission denied" in str(error).lower() or "cannot connect" in str(error).lower():
            raise tools.Unavailable("Docker isn't running (or you aren't in the docker group)") from error
        raise
    rows = [line.split("\t") for line in out.splitlines() if line.count("\t") == 3]
    return [{"name": r[0], "image": r[1], "state": r[2], "status": r[3]} for r in rows]


def _docker_status(_args: dict) -> str:
    """'2 containers running: db (postgres, Up 3 hours) … 1 stopped: old-api.'"""
    found = containers()
    if not found:
        return "You have no Docker containers."
    running = [c for c in found if c["state"] == "running"]
    stopped = [c for c in found if c["state"] != "running"]
    parts = [f"{len(running)} running" + (": " + "; ".join(f"{c['name']} ({c['image']}, {c['status']})"
                                                            for c in running[:5]) if running else "")]
    if stopped:
        parts.append(f"{len(stopped)} stopped: {', '.join(c['name'] for c in stopped[:5])}")
    return ". ".join(parts) + "."


def _container(args: dict) -> str:
    """The container name from args, checked against the real list."""
    name = str(args.get("name") or "").strip()
    if not CONTAINER.match(name):
        raise ValueError("which container?")
    if name not in {c["name"] for c in containers()}:
        raise LookupError(f"there's no container called {name}")
    return name


def _docker(op: str):
    """docker start / stop as an action function (and the opposite, for undo)."""
    def run(args: dict) -> str:
        name = _container(args)
        tools.change(["docker", op, name], timeout=30)
        return f"{'Started' if op == 'start' else 'Stopped'} {name}."
    return run


# ---------- git ----------

REPO_PLACES = ("", "Documents", "Projects", "projects", "code", "Code", "src", "dev", "repos", "git", "work")


def repos() -> list[Path]:
    """Your git projects: folders holding .git, in your home folder and one level inside the usual places."""
    home, found = Path(os.environ.get("HOME") or Path.home()), []
    for place in REPO_PLACES:
        folder = home / place
        try:
            children = sorted(p for p in folder.iterdir() if p.is_dir() and not p.name.startswith("."))
        except OSError:
            continue
        found += [child for child in children if (child / ".git").exists() and child not in found]
    return found


def repo_status(repo: Path) -> dict:
    """branch, changed (count), ahead, behind, last (subject, age) of one project, from git itself."""
    out = tools.read(["git", "-C", str(repo), "status", "--porcelain=v2", "--branch"], timeout=10)
    info = {"name": repo.name, "branch": "?", "changed": 0, "ahead": 0, "behind": 0, "last": ""}
    for line in out.splitlines():
        if line.startswith("# branch.head "):
            info["branch"] = line.split(" ", 2)[2]
        elif line.startswith("# branch.ab "):
            ahead, behind = line.split()[2:4]
            info["ahead"], info["behind"] = int(ahead), -int(behind)
        elif line and not line.startswith("#"):
            info["changed"] += 1
    try:
        info["last"] = tools.read(["git", "-C", str(repo), "log", "-1", "--format=%s (%cr)"], timeout=10)
    except RuntimeError:
        info["last"] = ""  # a new project with no commits yet
    return info


def _say_repo(info: dict) -> str:
    """'Jarvis on main: 129 files changed, 2 commits not pushed. Last commit: … (3 hours ago).'"""
    parts = [f"{info['changed']} files changed" if info["changed"] else "nothing changed"]
    if info["ahead"]:
        parts.append(f"{info['ahead']} commits not pushed")
    if info["behind"]:
        parts.append(f"{info['behind']} new commits to pull")
    last = f" Last commit: {info['last']}." if info["last"] else ""
    return f"{info['name']} on {info['branch']}: {', '.join(parts)}.{last}"


def _git(args: dict) -> str:
    """One project's state, or every project with unsaved work when no name is given."""
    every = repos()
    if not every:
        return "I didn't find any git projects in your home folder or Documents."
    words = re.findall(r"[a-z0-9]+", str(args.get("name") or "").lower())
    if words:
        hits = [r for r in every if all(w in r.name.lower() for w in words)]
        if not hits:
            raise LookupError(f"no project called {' '.join(words)} (I know {', '.join(r.name for r in every[:8])})")
        return _say_repo(repo_status(hits[0]))
    busy = [info for info in map(repo_status, every) if info["changed"] or info["ahead"]]
    if not busy:
        return f"All {len(every)} projects are committed and pushed."
    return " ".join(_say_repo(info) for info in busy[:4])


# ---------- defensive security check ----------

def _active(unit: str) -> bool:
    """Is this systemd system service running?"""
    try:
        return tools.read(["systemctl", "is-active", unit]) == "active"
    except (RuntimeError, tools.Unavailable):
        return False


def _mac() -> bool:
    """Is this a Mac? (F425: no systemd, ss, /proc, journal or lsblk; macos_system answers there.)"""
    return platform.system() == "macos"


def check_firewall() -> list[tuple]:
    """No firewall service running is a finding."""
    if _mac():
        on = macos_system.firewall_on()
        if on is None:
            raise tools.Unavailable("the firewall can't be asked")
        return [] if on else [(50, "The Mac's firewall is off", "turn it on in System Settings, Network, Firewall")]
    if any(_active(unit) for unit in ("ufw", "firewalld", "nftables", "iptables")):
        return []
    return [(70, "No firewall is running", "turn on ufw: sudo ufw enable (Omarchy sets it up)")]


# addresses no other computer can reach: this machine, link-local, multicast, Docker's own bridge
LOCAL = ("127.", "[::1]", "::1", "localhost", "[fe80", "224.", "[ff0", "172.17.")
WILDCARD = ("0.0.0.0", "[::]", "*")
EPHEMERAL = 32768  # a UDP socket on a port above this is a program's reply socket, not a service


def check_ports() -> list[tuple]:
    """Services listening to the whole network: TCP listeners not bound to this computer only, and UDP sockets on
    every address with a service port (DHCP clients and reply sockets are not services)."""
    open_ports = set()
    if _mac():  # TCP only there (lsof shows your own programs' sockets)
        open_ports = {f"tcp {port}" for port in macos_system.listening()}
    out = "" if _mac() else tools.read(["ss", "-tulnH"])
    for line in out.splitlines():
        cols = line.split()
        if len(cols) < 5:
            continue
        address, _, port = cols[4].rpartition(":")
        if address.startswith(LOCAL) or not port.isdigit():
            continue
        if cols[0] == "tcp" or (address in WILDCARD and int(port) < EPHEMERAL and port not in ("68", "546")):
            open_ports.add(f"{cols[0]} {port}")
    if not open_ports:
        return []
    listed = ", ".join(sorted(open_ports)[:8]) + ("; 5353 is the normal device finder" if "udp 5353" in open_ports
                                                   else "")
    count = "1 port is" if len(open_ports) == 1 else f"{len(open_ports)} ports are"
    return [(40, f"{count} open to your network ({listed})",
             "fine at home behind a firewall; on public Wi-Fi close what you don't use")]


# ---------- who is listening on a port (F259) ----------
# Read from /proc, not `ss -p`: no tool needed and it is the same view the security watcher has
# (services/watch_jobs.py says "something new is listening on port 5173" from these helpers).

NET_TABLES = (Path("/proc/net/tcp"), Path("/proc/net/tcp6"))  # tests point these at fake tables


def listening(include_local: bool = False) -> dict[int, tuple[str, bool]]:
    """port -> (socket inode, open to the network) for every TCP port listening. Ports bound to this computer only
    (localhost) are left out unless include_local. On a Mac the first part is "pid:<pid>" (F425)."""
    if _mac():
        return macos_system.listening(include_local)
    found: dict[int, tuple[str, bool]] = {}
    for table in NET_TABLES:
        try:
            rows = table.read_text().splitlines()[1:]
        except OSError:
            continue
        for row in rows:
            cells = row.split()
            if len(cells) < 10 or cells[3] != "0A":  # 0A = LISTEN
                continue
            address, port = cells[1].rsplit(":", 1)
            local = _loopback(address)
            if local and not include_local:
                continue
            # the same port on IPv4 and IPv6: keep "open to the network" if either one is
            number = int(port, 16)
            known = found.get(number)
            found[number] = (cells[9], not local or bool(known and known[1]))
    return found


def open_ports() -> dict[int, str]:
    """port -> socket inode, for TCP ports listening on all addresses or a LAN one (never localhost only)."""
    return {port: inode for port, (inode, _open) in listening().items()}


def _loopback(address: str) -> bool:
    """Is a /proc/net/tcp address (hex, IPv4 bytes reversed) on this machine only: any 127.x (127.0.0.53 is the
    local DNS resolver), ::1, or an IPv4 127.x written as IPv6 (::ffff:127.x)?"""
    if len(address) == 8:
        return address.upper().endswith("7F")
    upper = address.upper()
    return upper == "00000000000000000000000001000000" or (upper[16:24] == "FFFF0000" and upper.endswith("7F"))


def owner(inode: str) -> tuple[int, str]:
    """(pid, readable program name) of the process holding a socket inode, or (0, '') when it can't be seen
    (another user's, root's). On a Mac listening() already knows the process: "pid:<pid>"."""
    if inode.startswith("pid:"):
        pid = int(inode[4:]) if inode[4:].isdigit() else 0
        return (pid, program(pid)) if pid else (0, "")
    target = f"socket:[{inode}]"
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if any(os.readlink(fd) == target for fd in (proc / "fd").iterdir()):
                return int(proc.name), program(int(proc.name))
        except OSError:
            continue
    return 0, ""


def program(pid: int) -> str:
    """A name a person understands: "node vite in ~/Documents/Jarvis/ui/web", not node's thread name
    "node-MainThread" that /proc/<pid>/comm gives. '' when the process is gone."""
    if _mac():  # F425: ps and lsof instead of /proc
        words = macos_system.command_of(pid).split()
        if not words:
            return ""
        name = diagnose.program_name(os.path.basename(words[0]), "\0".join(words))
        folder = macos_system.cwd(pid).replace(str(Path.home()), "~", 1)
        return f"{name} in {folder}" if folder and folder != "/" else name
    proc = Path(f"/proc/{pid}")
    try:
        comm = (proc / "comm").read_text().strip()
        cmdline = (proc / "cmdline").read_bytes().decode(errors="replace")
    except OSError:
        return ""
    name = diagnose.program_name(comm, cmdline)  # one namer for people: the Tasks page uses it too
    # where it was started: a dev server says which project it serves
    try:
        folder = str((proc / "cwd").readlink()).replace(str(Path.home()), "~", 1)
    except OSError:
        folder = ""
    return f"{name} in {folder}" if folder and folder != "/" else name


def _ports(args: dict) -> str:
    """What is listening on one port (or on every port open to the network), said; nothing is changed."""
    found = listening(include_local=True)
    wanted = str(args.get("port") or "").strip()
    if wanted:
        if not wanted.isdigit():
            return f"{wanted} isn't a port number."
        if int(wanted) not in found:
            return f"Nothing is listening on port {wanted} now."
        inode, public = found[int(wanted)]
        pid, name = owner(inode)
        reach = "open to your network" if public else "on this computer only"
        who = f"{name}, process {pid}" if pid else "a program I can't see (another user's or the system's)"
        return f"Port {wanted}: {who}, {reach}."
    public = sorted(port for port, (_inode, is_open) in found.items() if is_open)
    if not public:
        return "Nothing is listening to your network; only programs on this computer can connect to its ports."
    lines = []
    for port in public[:8]:
        pid, name = owner(found[port][0])
        lines.append(f"{port} ({name or 'a program I cannot see'})")
    more = f", and {len(public) - 8} more" if len(public) > 8 else ""
    return f"Listening to your network: {', '.join(lines)}{more}."


def check_ssh() -> list[tuple]:
    """An SSH server that accepts passwords or root logins."""
    if _mac():  # Remote Login: its settings are an administrator's to read
        return [(25, "Remote Login (SSH) is on", "turn it off in System Settings, General, Sharing if you don't "
                 "use it")] if macos_system.remote_login_on() else []
    if not _active("sshd"):
        return []
    try:
        text = Path("/etc/ssh/sshd_config").read_text()
    except OSError:
        return [(30, "The SSH server is running", "turn it off if you don't log in from elsewhere")]
    found = []
    if re.search(r"^\s*PasswordAuthentication\s+yes", text, re.M | re.I):
        found.append((60, "The SSH server accepts passwords", "use keys only: PasswordAuthentication no"))
    if re.search(r"^\s*PermitRootLogin\s+yes", text, re.M | re.I):
        found.append((80, "The SSH server lets root log in", "set PermitRootLogin no"))
    return found or [(20, "The SSH server is running (keys only)", "turn it off if you don't use it")]


def check_logins() -> list[tuple]:
    """Wrong passwords for sudo or SSH in the last 24 hours (from the journal you can read)."""
    out = tools.read(["journalctl", "--since", "-24h", "-q", "--no-pager", "-o", "cat", "_COMM=sudo", "_COMM=sshd"],
                     timeout=15)
    failed = len(re.findall(r"incorrect password|authentication failure|Failed password", out, re.I))
    if failed < 3:
        return []
    return [(50 if failed < 20 else 85, f"{failed} failed logins in the last 24 hours",
             "if those weren't you, check who has access")]


def check_updates() -> list[tuple]:
    """Many waiting updates = known holes left open."""
    official, aur = pending_updates()
    total = len(official) + len(aur)
    if total < 20:
        return []
    return [(45 if total < 100 else 65, f"{total} updates are waiting", "say 'update my system'")]


def check_encryption() -> list[tuple]:
    """A disk without encryption is readable by anyone who takes the laptop."""
    if _mac():
        on = macos_system.filevault_on()
        if on is None:
            raise tools.Unavailable("FileVault can't be asked")
        return [] if on else [(35, "FileVault is off: your disk isn't encrypted",
                               "turn it on in System Settings, Privacy & Security, FileVault")]
    if "crypt" in tools.read(["lsblk", "-n", "-o", "TYPE"]).split():
        return []
    return [(35, "Your disk isn't encrypted", "only a reinstall can change that; keep backups")]


def check_lock() -> list[tuple]:
    """No idle daemon = the screen never locks by itself."""
    if _mac():  # macOS locks by itself as its own settings say; hypridle is Hyprland's
        raise tools.Unavailable("not checked on a Mac")
    try:
        tools.read(["pgrep", "-x", "hypridle"])
        return []
    except RuntimeError:
        return [(40, "The screen doesn't lock by itself (hypridle isn't running)", "start hypridle")]


def check_secrets() -> list[tuple]:
    """Jarvis's own API keys must be readable by you only (0600)."""
    file = paths.secrets_file()
    if file.exists() and stat.S_IMODE(file.stat().st_mode) & 0o077:
        return [(75, "Jarvis's secrets file can be read by other users", f"chmod 600 {file}")]
    return []


SECURITY_CHECKS = [check_firewall, check_ports, check_ssh, check_logins, check_updates, check_encryption, check_lock,
                   check_secrets]


def security() -> tuple[list[tuple], list[str]]:
    """Every finding (weight, problem, what to do), the worst first, and the checks that couldn't run."""
    findings, skipped = [], []
    for check in SECURITY_CHECKS:
        try:
            findings += check()
        except (RuntimeError, OSError) as error:  # tools.Unavailable is a RuntimeError
            skipped.append(f"{check.__name__.removeprefix('check_')} ({error})")
    return sorted(findings, key=lambda f: -f[0]), skipped


def _security(_args: dict) -> str:
    """The security check, said: the worst findings with what to do; nothing is changed."""
    started = time.monotonic()
    findings, skipped = security()
    note = f" I couldn't check: {'; '.join(skipped)}." if skipped else ""
    if not findings:
        return f"Nothing worrying found in {time.monotonic() - started:.0f} s.{note}"
    worst = "; ".join(f"{problem} ({advice})" for _w, problem, advice in findings[:4])
    return f"{len(findings)} things to look at, the most important first: {worst}.{note} I haven't changed anything."


# ---------- registration ----------

NAME = {"name": "the package name, e.g. htop"}
register(Spec(kind="sys.updates", title="Check for system updates", risk="read", run=_updates,
              describe=lambda a: "check for updates", example={}))
# "floor": a terminal that changes the system; you still type your password, so nothing runs without you
register(Spec(kind="sys.update", title="Update the system (opens the updater)", risk="floor", run=_update,
              describe=lambda a: "open the system updater in a terminal", example={}))
register(Spec(kind="sys.packages", title="Installed packages", risk="read", run=_packages,
              describe=lambda a: f"check whether {a['name']} is installed" if a.get("name") else "count packages",
              args={"name": "optional: one package"}, example={"name": "jarvis-usertest-no-such-package"}))
# the examples name a package that doesn't exist: pacman just says "target not found"
register(Spec(kind="sys.install", title="Install a package (opens a terminal)", risk="floor", run=_install,
              describe=lambda a: f"install {a.get('name', '')} in a terminal", args=NAME,
              example={"name": "jarvis-usertest-no-such-package"}))
register(Spec(kind="sys.remove", title="Remove a package (opens a terminal)", risk="floor", run=_remove,
              describe=lambda a: f"remove {a.get('name', '')} in a terminal", args=NAME,
              example={"name": "jarvis-usertest-no-such-package"}))
register(Spec(kind="docker.status", title="Docker containers", risk="read", run=_docker_status,
              describe=lambda a: "list Docker containers", example={}))
register(Spec(kind="docker.start", title="Start a Docker container", risk="change", run=_docker("start"),
              describe=lambda a: f"start the container {a.get('name', '')}", args={"name": "container name"},
              snapshot=lambda a: True, undo=lambda a, _s: _docker("stop")(a),
              example={"name": "jarvis-usertest-no-such-container"}))
# stopping ends whatever the container was doing (a database mid-write): "loss"
register(Spec(kind="docker.stop", title="Stop a Docker container", risk="loss", run=_docker("stop"),
              describe=lambda a: f"stop the container {a.get('name', '')}", args={"name": "container name"},
              snapshot=lambda a: True, undo=lambda a, _s: _docker("start")(a),
              example={"name": "jarvis-usertest-no-such-container"}))
register(Spec(kind="git.status", title="Git projects: changes, unpushed commits", risk="read", run=_git,
              describe=lambda a: f"check the git project {a.get('name', '')}".strip(),
              args={"name": "optional: words of the project's folder name"}, example={}))
register(Spec(kind="system.security", title="Defensive security check", risk="read", run=_security,
              describe=lambda a: "run a security check", example={}))
register(Spec(kind="system.ports", title="What is listening on a port", risk="read", run=_ports,
              describe=lambda a: f"check what is listening on port {a['port']}" if a.get("port")
              else "list what is listening to the network",
              args={"port": "optional: one port number; empty = every port open to the network"}, example={}))
