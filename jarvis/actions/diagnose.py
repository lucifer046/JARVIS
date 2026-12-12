"""System services, part 1 (v1.26): "why is my PC slow?", the status report, backups and background tasks.

    system.diagnose  {}       read-only checks (CPU, memory, swap, disk, I/O wait, heat, power profile, failed
                              services, out-of-memory kills, browser tabs, network), the worst first, with what to do;
                              the whole report is kept for the Diagnostics page (~/.jarvis/data/diagnosis.json)
    system.status    {}       how Jarvis itself is doing: memories, scenes, recipes, browser, backups, tasks, disk
    backup.now       {}       copy every Jarvis database with SQLite's online backup API (D61: never a file copy),
                              into ~/.jarvis/backups/<date>/, the last 7 days kept; also run daily by the routines loop
    task.list / task.cancel   the background tasks (research, backups): "what's running", "cancel the research"
Diagnosis only looks; any fix is a separate action through the gate (a power profile, closing an app: they ask).
F425 (12-12): a Mac has no /proc, systemd or journal; there the CPU, memory, swap, top programs and network are asked
of sysctl, vm_stat, ps and ping (Mac flags), Low Power Mode is a finding of its own, and what can't be checked there
(I/O wait, failed services) is named as skipped instead of quietly finding nothing.
"""

import json
import os
import re
import shutil
import sqlite3
import time
from datetime import datetime

from jarvis.actions import browser_recipes, memory, routines
from jarvis.actions.registry import Spec, register
from jarvis.browser import obu
from jarvis.core import paths, platform, tasks
from jarvis.hands import macos_system, tools

KEEP_BACKUPS = 7  # days of backups kept
LOAD_HIGH = 1.5  # load average per core above this = the CPU is the bottleneck
MEM_LOW, SWAP_HIGH = 10, 50  # % of memory still available / % of swap used
TABS_MANY = 80  # this many browser tabs is a memory hog in itself


# ---------- the checks (each returns findings: (weight 0-100, problem, what to do)) ----------

def _read(path: str) -> str:
    """A /proc file ('' if it can't be read)."""
    try:
        with open(path, encoding="utf-8", errors="replace") as file:  # cmdline may hold any bytes
            return file.read()
    except OSError:
        return ""


def _mac() -> bool:
    """Is this a Mac (no /proc, systemd or journal)?"""
    return platform.system() == "macos"


def _top(by: str) -> list[tuple[str, float]]:
    """The three busiest programs by "cpu" or "mem": [(name, percent)]; [] when ps can't be run."""
    if _mac():
        return _top_mac(by)
    try:
        out = tools.read(["ps", "-eo", f"pid=,%{by}=,comm=", f"--sort=-%{by}"], timeout=5)
    except (tools.Unavailable, RuntimeError):
        return []
    rows = []
    for line in out.splitlines()[:8]:
        parts = line.split(None, 2)  # pid, percent, then the name (it may have spaces: "Web Content")
        if len(parts) == 3 and parts[1].replace(".", "", 1).isdigit():
            rows.append((program_name(parts[2].strip(), _read(f"/proc/{parts[0]}/cmdline")), float(parts[1])))
    return rows[:3]


def _top_mac(by: str) -> list[tuple[str, float]]:
    """_top on a Mac: its ps sorts with -r (CPU) or -m (memory) and gives the whole command, not /proc's cmdline."""
    try:
        out = tools.read(["ps", "-Aww", "-o", f"%{by}=,args=", "-r" if by == "cpu" else "-m"], timeout=5)
    except (tools.Unavailable, RuntimeError):
        return []
    rows = []
    for line in out.splitlines()[:8]:
        parts = line.split(None, 1)
        if len(parts) == 2 and parts[0].replace(".", "", 1).isdigit():
            words = parts[1].split()
            rows.append((program_name(os.path.basename(words[0]), "\0".join(words)), float(parts[0])))
    return rows[:3]


def program_name(command: str, cmdline: str) -> str:
    """A process's name for people. F162 (11-24): the Tasks page listed "python · python": a Python program is
    named by what it runs ("Jarvis" for Jarvis itself, else "python <script>" or "python -m <module>").
    cmdline: /proc/<pid>/cmdline (arguments separated by NUL bytes); "" when it can't be read.
    F259: a JavaScript runtime is named by its script too ("node vite"): node's own name in /proc is its thread
    name "node-MainThread", which says nothing."""
    if command.startswith(("node", "bun", "deno")):
        words = [w for w in cmdline.split("\0") if w]
        if not words:
            return command
        script = next((w for w in words[1:] if not w.startswith("-")), "")
        runtime = os.path.basename(words[0])
        return f"{runtime} {os.path.basename(script)}" if script else runtime
    if not command.startswith("python"):
        return command
    words = [w for w in cmdline.split("\0") if w]
    if any("jarvis" in w.lower() for w in words[1:]):
        return "Jarvis"
    if "-m" in words[:-1]:
        return f"python -m {words[words.index('-m') + 1]}"
    script = next((w for w in words[1:] if w.endswith(".py")), "")
    return f"python {os.path.basename(script)}" if script else command


def check_cpu() -> list[tuple]:
    """Load average against the number of cores; the programs using the CPU."""
    load = _read("/proc/loadavg").split() if not _mac() else \
        tools.read(["sysctl", "-n", "vm.loadavg"], timeout=3).strip("{} \n").split()  # "{ 1.52 1.40 1.31 }"
    cores = os.cpu_count() or 1
    if not load:
        return []
    per_core = float(load[0]) / cores
    if per_core < LOAD_HIGH:
        return []
    top = ", ".join(f"{name} ({pct:.0f} %)" for name, pct in _top("cpu"))
    return [(min(100, int(per_core * 40)), f"the CPU is overloaded (load {load[0]} on {cores} cores)",
             f"busiest: {top or 'unknown'}; close or wait for the busiest one")]


def check_memory() -> list[tuple]:
    """Available memory and swap."""
    if _mac():
        return _memory_mac()
    info = {k: int(v.split()[0]) for k, v in (line.split(":", 1) for line in _read("/proc/meminfo").splitlines()
                                             if ":" in line) if v.split() and v.split()[0].isdigit()}
    found = []
    if info.get("MemTotal"):
        free = info.get("MemAvailable", 0) * 100 // info["MemTotal"]
        if free < MEM_LOW:
            top = ", ".join(f"{name} ({pct:.0f} %)" for name, pct in _top("mem"))
            found.append((90 - free * 3, f"memory is almost full ({free} % left)",
                          f"biggest: {top or 'unknown'}; close the biggest app or some browser tabs"))
    if info.get("SwapTotal"):
        used = (info["SwapTotal"] - info.get("SwapFree", 0)) * 100 // info["SwapTotal"]
        if used > SWAP_HIGH:
            found.append((60, f"{used} % of swap is in use (the PC is paging to disk)", "free some memory"))
    return found


def _memory_mac() -> list[tuple]:
    """check_memory on a Mac: vm_stat's available pages (macos_system) and sysctl's swap ("used = 1024.00M")."""
    used, total = macos_system._memory()
    found = []
    free = (total - used) * 100 // max(1, total)
    if free < MEM_LOW:
        top = ", ".join(f"{name} ({pct:.0f} %)" for name, pct in _top("mem"))
        found.append((90 - free * 3, f"memory is almost full ({free} % left)",
                      f"biggest: {top or 'unknown'}; close the biggest app or some browser tabs"))
    swap = dict(re.findall(r"(total|used) = ([\d.]+)M", tools.read(["sysctl", "-n", "vm.swapusage"], timeout=3)))
    if float(swap.get("total", 0)) > 0:
        swapped = int(float(swap.get("used", 0)) * 100 // float(swap["total"]))
        if swapped > SWAP_HIGH:
            found.append((60, f"{swapped} % of swap is in use (the Mac is paging to disk)", "free some memory"))
    return found


def check_disk() -> list[tuple]:
    """How full your home disk is."""
    usage = shutil.disk_usage(str(paths.home()))
    percent = usage.used * 100 // usage.total
    if percent < 90:
        return []
    return [(50 + (percent - 90) * 5, f"the disk is {percent} % full",
             "empty the trash, clear ~/.cache, or remove big downloads")]


def check_iowait(seconds: float = 0.5) -> list[tuple]:
    """Time the CPU spends waiting for the disk, over a short sample."""
    if _mac():  # macOS doesn't count I/O wait: said as skipped, never as "fine"
        raise tools.Unavailable("not checked on a Mac")

    def sample() -> tuple[int, int]:
        fields = [int(x) for x in _read("/proc/stat").split("\n", 1)[0].split()[1:]]
        return (fields[4] if len(fields) > 4 else 0), sum(fields)
    wait1, total1 = sample()
    time.sleep(seconds)
    wait2, total2 = sample()
    percent = (wait2 - wait1) * 100 // max(1, total2 - total1)
    if percent < 15:
        return []
    return [(55, f"the disk is the bottleneck ({percent} % of CPU time waiting for it)",
             "something is copying or indexing; wait, or find it with iotop")]


def check_heat_and_power() -> list[tuple]:
    """CPU temperature (throttling) and a power-saver profile."""
    found = []
    hot = routines.cpu_hot()
    if hot is not None and hot >= 85:
        found.append((70, f"the CPU is hot ({hot} °C) and may be slowing itself down", "check the fan and vents"))
    try:
        profile = tools.read(["powerprofilesctl", "get"], timeout=3).strip()
    except (tools.Unavailable, RuntimeError):
        profile = ""
    if profile == "power-saver":
        found.append((45, "the power profile is power-saver", "say \"performance mode\" to speed it up"))
    if _mac() and re.search(r"lowpowermode\s+1", tools.read(["pmset", "-g"], timeout=3)):
        # F425: the first Mac run was slow all morning with Low Power Mode on (F401's freezes)
        found.append((55, "Low Power Mode is on, which slows the Mac down",
                      "turn it off in System Settings, Battery"))
    level, draining = routines.battery()
    if level is not None and level < 20 and draining:
        found.append((30, f"the battery is low ({level} %)", "plug in: some laptops slow down on low battery"))
    return found


def check_services() -> list[tuple]:
    """Failed system and user services; out-of-memory kills in the last two hours."""
    if _mac():  # no systemd or journal: said as skipped, never as "fine"
        raise tools.Unavailable("not checked on a Mac")
    found = []
    for scope in ([], ["--user"]):
        try:
            failed = [line.split()[0] for line in tools.read(["systemctl", *scope, "--failed", "--no-legend",
                                                              "--plain"], timeout=5).splitlines() if line.strip()]
        except (tools.Unavailable, RuntimeError):  # no systemd here, or it refused: nothing to report
            failed = []
        if failed:
            found.append((25, f"{len(failed)} {'user ' if scope else ''}service(s) failed: {', '.join(failed[:3])}",
                          "look at them with systemctl status"))
    try:
        kills = tools.read(["journalctl", "-k", "--since", "-2h", "--no-pager", "-q", "--grep", "Out of memory"],
                           timeout=5)
        count = len([line for line in kills.splitlines() if "Out of memory" in line])
        if count:
            found.append((85, f"the system killed {count} program(s) for lack of memory in the last 2 hours",
                          "close big apps; consider more swap"))
    except (tools.Unavailable, RuntimeError):  # journalctl exits 1 when nothing matches: no kills
        pass
    return found


def check_browser() -> list[tuple]:
    """Very many browser tabs (each one costs memory)."""
    try:
        count = sum(len(obu.user_tabs(row["directory"])) for row in obu.connected())
    except obu.Unavailable:
        return []
    if count < TABS_MANY:
        return []
    return [(40, f"{count} browser tabs are open", "close the tabs you don't need")]


def check_network() -> list[tuple]:
    """Is the internet reachable, and how slowly?"""
    try:
        # a Mac's ping takes -W in milliseconds (2 would be 2 ms: never an answer); -t is its timeout in seconds
        wait = ["-t", "2"] if _mac() else ["-W", "2"]
        out = tools.read(["ping", "-c", "1", *wait, "1.1.1.1"], timeout=4)
    except RuntimeError:  # ping ran but got no answer
        return [(35, "the internet isn't reachable (no answer from 1.1.1.1)", "check Wi-Fi")]
    except tools.Unavailable:  # no ping on this machine: can't tell
        return []
    found = re.search(r"time=([\d.]+)", out)
    if found and float(found.group(1)) > 300:
        return [(30, f"the network is slow ({float(found.group(1)):.0f} ms)", "move closer to the router")]
    return []


CHECKS = [check_cpu, check_memory, check_disk, check_iowait, check_heat_and_power, check_services, check_browser,
          check_network]


def diagnose() -> dict:
    """Run every check (a failing check is skipped and named); the findings sorted, worst first."""
    findings, skipped = [], []
    for check in CHECKS:
        try:
            findings += check()
        except Exception as error:  # one broken check must never hide the others
            skipped.append(f"{check.__name__}: {error}")
    findings.sort(key=lambda f: -f[0])
    report = {"at": time.time(), "findings": [{"weight": w, "problem": p, "fix": f} for w, p, f in findings],
              "skipped": skipped, "cpu": _top("cpu"), "memory": _top("mem")}
    paths.write_text_atomic(paths.folder("data") / "diagnosis.json", json.dumps(report, indent=1))
    return report


def _diagnose(_args: dict) -> str:
    """system.diagnose: the two worst findings, spoken (all of them on the Diagnostics page)."""
    report = diagnose()
    found = report["findings"]
    if not found:
        return "I don't see anything slowing the PC down right now: CPU, memory, disk, heat and network look fine."
    first = found[0]
    text = f"The main reason: {first['problem']}. {first['fix'][:1].upper() + first['fix'][1:]}."
    if len(found) > 1:
        text += f" Also, {found[1]['problem']}."
    return text


# ---------- backups (D61) ----------

def backup() -> str:
    """Back up every database in ~/.jarvis/data with SQLite's online backup API; keep KEEP_BACKUPS days."""
    day = paths.folder("backups") / datetime.now().strftime("%Y-%m-%d")
    day.mkdir(exist_ok=True)
    count = 0
    for db in sorted(paths.folder("data").glob("*.db")):
        source, target = sqlite3.connect(db), sqlite3.connect(day / db.name)
        try:
            source.backup(target)  # consistent even while Jarvis writes (never a plain file copy, D61)
            count += 1
        finally:
            source.close()
            target.close()
    for old in sorted(p for p in paths.folder("backups").iterdir() if p.is_dir())[:-KEEP_BACKUPS]:
        shutil.rmtree(old, ignore_errors=True)
    return f"Backed up {count} database{'s' if count != 1 else ''} to {day.name}."


def last_backup() -> str:
    """The newest backup day, or ''."""
    days = sorted(p.name for p in paths.folder("backups").iterdir() if p.is_dir())
    return days[-1] if days else ""


def _backup(_args: dict) -> str:
    """backup.now, shown as a task while it runs."""
    task = tasks.start("Backup of Jarvis's data", kind="backup")
    try:
        result = backup()
        task.finish("done", result)
        return result
    except Exception as error:
        task.finish("failed", str(error)[:100])
        raise


# ---------- status and tasks ----------

def _status(_args: dict) -> str:
    """system.status: Jarvis's own state in a few short sentences."""
    remembered = len(memory.everything()["active"])
    parts = [f"I remember {remembered} thing{'s' if remembered != 1 else ''}",
             f"{len(routines.scenes())} scenes", f"{len(browser_recipes.load())} recipes"]
    try:
        live = [row.get("displayName") or row["directory"] for row in obu.connected()]
        browser = f"Chrome connected: {', '.join(live)}" if live else "no Chrome profile connected"
    except obu.Unavailable:
        browser = "browser control unavailable"
    running = tasks.running()
    usage = shutil.disk_usage(str(paths.home()))
    return (", ".join(parts) + f". {browser}. " + (f"{len(running)} task(s) running. " if running else "")
            + f"Last backup: {last_backup() or 'none yet'}. Disk {usage.used * 100 // usage.total} % full.")


def _task_list(_args: dict) -> str:
    """task.list: what is running (and what just finished)."""
    rows = tasks.listing()
    running = [r for r in rows if r["status"] == "running"]
    if not running:
        return "Nothing is running in the background." + (f" Last: {rows[0]['title']} ({rows[0]['status']})."
                                                          if rows else "")
    return "Running: " + "; ".join(f"{r['title']}" + (f" ({r['progress']})" if r["progress"] else "")
                                   for r in running) + "."


def _task_cancel(args: dict) -> str:
    """task.cancel: one task by id, or all of a kind (research, backup), or everything running."""
    if args.get("id"):
        return "Stopping it." if tasks.cancel(int(args["id"])) else "That task isn't running."
    count = tasks.cancel_kind(str(args.get("kind") or ""))
    return f"Stopping {count} task{'s' if count != 1 else ''}." if count else "Nothing is running."


register(Spec(kind="system.diagnose", title="Why is my PC slow? (diagnosis)", risk="read", run=_diagnose,
              describe=lambda a: "check why the PC is slow", example={}))
register(Spec(kind="system.status", title="Jarvis's status report", risk="read", run=_status,
              describe=lambda a: "give the status report", example={}))
register(Spec(kind="backup.now", title="Back up Jarvis's data now", risk="change", run=_backup,
              describe=lambda a: "back up my Jarvis data", example={}))
register(Spec(kind="task.list", title="What's running in the background", risk="read", run=_task_list,
              describe=lambda a: "list the background tasks", example={}))
register(Spec(kind="task.cancel", title="Cancel a background task", risk="view", run=_task_cancel,
              describe=lambda a: f"cancel the {a.get('kind') or 'background'} task",
              args={"id": "optional: task id", "kind": "optional: research, backup (empty = all)"}, example={}))
