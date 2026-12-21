"""System services (v1.26): background tasks, the diagnosis, backups (D61), the status report, research that can be
cancelled, and the rules. /proc and programs are faked."""

import sqlite3

import pytest

from jarvis.actions import diagnose, registry, research
from jarvis.brain.fastpath import rules
from jarvis.core import paths, tasks
from jarvis.hands import tools

# ---------- tasks ----------


def test_a_task_runs_reports_progress_and_can_be_cancelled():
    task = tasks.start("Research: earbuds", kind="research")
    task.note("reading page 2 of 6")
    assert tasks.running()[0]["progress"] == "reading page 2 of 6"
    assert tasks.cancel_kind("research") == 1 and task.cancelled
    task.finish("done")
    assert task.status == "cancelled"  # it was asked to stop: that's what happened
    assert not tasks.cancel(task.id) and tasks.running() == []


def test_only_the_last_twenty_finished_tasks_are_kept():
    for n in range(25):
        tasks.start(f"t{n}").finish()
    assert len([t for t in tasks.listing() if t["status"] == "done"]) <= tasks.KEEP_FINISHED


def test_the_task_list_survives_a_restart_and_a_cut_off_task_is_interrupted():
    """Known issue from v1.26 (fixed 2026-11-24, v1.26 part 4): a restart forgot the Tasks list. Now it is saved in
    data/tasks.json; a task still running when Jarvis stopped comes back as "interrupted", and new ids go on."""
    done = tasks.start("Backup of Jarvis's data", kind="backup")
    done.finish("done")
    cut = tasks.start("Research: earbuds", kind="research")
    cut.note("reading page 2 of 6")
    tasks._STATE["file"] = None  # what a restart does: the next call reads tasks.json again
    rows = {row["title"]: row for row in tasks.listing()}
    assert rows["Backup of Jarvis's data"]["status"] == "done"
    assert rows["Research: earbuds"]["status"] == "interrupted"
    assert rows["Research: earbuds"]["progress"] == "stopped when Jarvis restarted"
    assert tasks.start("next").id > cut.id and not tasks.cancel(cut.id)
    assert (paths.folder("data") / "tasks.json").stat().st_mode & 0o777 == 0o600


def test_a_broken_task_file_starts_an_empty_list():
    (paths.folder("data") / "tasks.json").write_text("{not json")
    tasks._STATE["file"] = None
    assert tasks.listing() == []


def test_the_task_actions_say_whats_running_and_stop_it():
    task = tasks.start("Backup of Jarvis's data", kind="backup")
    assert "Backup of Jarvis's data" in registry.get("task.list").run({})
    assert registry.get("task.cancel").run({"kind": "backup"}) == "Stopping 1 task."
    task.finish()


def test_research_stops_between_pages_when_cancelled(monkeypatch):
    task = tasks.start("Research: x", kind="research")
    opened = []
    monkeypatch.setattr(research.browser, "_open", lambda a: research.browser.CURRENT.update(profile="Default", tab=1))
    monkeypatch.setattr(research.look, "results", lambda p, t: [{"href": f"https://e/{n}", "text": f"r{n}"}
                                                                for n in range(3)])

    def navigate(p, t, url):
        opened.append(url)
        task.stop.set()  # the owner presses Cancel while the first page loads
    monkeypatch.setattr(research.obu, "navigate", navigate)
    monkeypatch.setattr(research.obu, "wait_ready", lambda *a, **k: True)
    monkeypatch.setattr(research.obu, "evaluate", lambda *a, **k: {"title": "T", "text": "some words " * 60})
    pages = research.gather(["q1", "q2"], task)
    assert opened == ["https://e/0"] and len(pages) == 1


# ---------- diagnosis ----------

MEMINFO = "MemTotal: 16000000 kB\nMemAvailable: 800000 kB\nSwapTotal: 8000000 kB\nSwapFree: 2000000 kB\n"


def test_memory_pressure_and_swap_are_found(monkeypatch):
    monkeypatch.setattr(diagnose, "_read", lambda path: MEMINFO if path == "/proc/meminfo" else "")
    monkeypatch.setattr(diagnose, "_top", lambda by: [("chrome", 41.0), ("code", 12.0)])
    found = diagnose.check_memory()
    assert found[0][1] == "memory is almost full (5 % left)" and "chrome (41 %)" in found[0][2]
    assert found[1][1] == "75 % of swap is in use (the PC is paging to disk)"


def test_an_overloaded_cpu_names_the_busiest_program(monkeypatch):
    monkeypatch.setattr(diagnose, "_read", lambda path: "24.0 20.0 18.0 3/900 1" if path == "/proc/loadavg" else "")
    monkeypatch.setattr(diagnose.os, "cpu_count", lambda: 8)
    monkeypatch.setattr(diagnose, "_top", lambda by: [("ffmpeg", 380.0)])
    found = diagnose.check_cpu()
    assert "overloaded (load 24.0 on 8 cores)" in found[0][1] and "ffmpeg" in found[0][2]


def test_the_diagnosis_puts_the_worst_first_and_survives_a_broken_check(monkeypatch):
    def broken():
        raise OSError("no /proc")
    monkeypatch.setattr(diagnose, "CHECKS", [lambda: [(40, "minor thing", "do x")], lambda: [(90, "big thing", "do y")],
                                             broken])
    monkeypatch.setattr(diagnose, "_top", lambda by: [])
    report = diagnose.diagnose()  # v1.48 (D334): the Diagnostics page's report; the brain looks with the terminal
    assert [f["problem"] for f in report["findings"]] == ["big thing", "minor thing"]
    assert report["skipped"] and (paths.folder("data") / "diagnosis.json").exists()
    with pytest.raises(LookupError):  # F507: no longer the brain's action (it told the brain two findings only)
        registry.get("system.diagnose")


def test_a_healthy_pc_says_so(monkeypatch):
    monkeypatch.setattr(diagnose, "CHECKS", [lambda: []])
    monkeypatch.setattr(diagnose, "_top", lambda by: [])
    assert diagnose.diagnose()["findings"] == []


def test_missing_programs_never_break_the_checks():
    # tests can't run programs (tools.EXEC refuses): every check that needs one just finds nothing
    for check in (diagnose.check_services, diagnose.check_network, diagnose.check_heat_and_power):
        assert isinstance(check(), list)
    with pytest.raises(tools.Unavailable):
        tools.read(["ps"])


# ---------- backups and status ----------

def test_backups_use_sqlite_and_keep_seven_days():
    db = paths.folder("data") / "memory.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE t (x)")
        conn.execute("INSERT INTO t VALUES (42)")
    conn.close()
    for n in range(9):
        (paths.folder("backups") / f"2026-01-0{n + 1}").mkdir()
    result = registry.get("backup.now").run({})
    assert result.startswith("Backed up 1 database")
    copy = paths.folder("backups") / diagnose.last_backup() / "memory.db"
    with sqlite3.connect(copy) as conn:
        assert conn.execute("SELECT x FROM t").fetchone() == (42,)
    conn.close()
    assert len([p for p in paths.folder("backups").iterdir() if p.is_dir()]) == diagnose.KEEP_BACKUPS
    assert tasks.listing()[0]["title"] == "Backup of Jarvis's data"


def test_the_status_report_is_short_and_plain():
    text = registry.get("system.status").run({})
    assert text.startswith("I remember 0 things, 0 scenes, 0 recipes.") and "browser control unavailable" in text


@pytest.mark.parametrize("said, kind", [("why is my pc so slow", None), ("what's using my memory", None),
                                        ("status report", "system.status"),
                                        ("back up my data", "backup.now"), ("what's running", "task.list"),
                                        ("cancel the research", "task.cancel")])
def test_system_rules(said, kind):
    """v1.48 (D334): "why is my PC slow?" and "what's using my memory?" go to the AI and the terminal (F506)."""
    assert (rules.match(said) or (None,))[0] == kind


# ---------- part 3: system admin, security check, notes, phone, dry run (D152) ----------

def fake_programs(monkeypatch, answers: dict):
    """tools.EXEC answering by words in the command (the longest key that fits): {"checkupdates": (code, stdout)};
    records the calls."""
    calls = []

    def run(args, timeout, stdin):
        calls.append(args)
        key = next((k for k in sorted(answers, key=len, reverse=True) if k in " ".join(args)), None)
        code, out = answers.get(key, (127, ""))
        return type("R", (), {"returncode": code, "stdout": out, "stderr": "" if code == 0 else out})()
    monkeypatch.setattr(tools, "EXEC", run)
    return calls


def test_waiting_updates_are_counted_and_the_kernel_is_named(monkeypatch):
    from jarvis.actions import sysadmin  # noqa: F401  (registers the kinds)
    monkeypatch.setattr(tools, "have", lambda name: True)  # checkupdates and yay "installed" (D249: a clean box)
    fake_programs(monkeypatch, {"checkupdates": (0, "linux 6.1 -> 6.2\nfirefox 1 -> 2\n"),
                                "yay -Qua": (0, "voisu-bin 1 -> 2\n")})
    said = registry.get("sys.updates").run({})
    assert said.startswith("3 updates are waiting (1 from the AUR): linux, firefox, voisu-bin") and "restart" in said
    fake_programs(monkeypatch, {"checkupdates": (2, ""), "yay -Qua": (1, "")})  # exit 2 = nothing to update
    assert registry.get("sys.updates").run({}) == "Your system is up to date."


def test_root_work_opens_a_terminal_where_you_type_the_password(monkeypatch):
    """Jarvis never runs sudo itself; the package name is an argument, never part of the script."""
    from jarvis.actions import policy, sysadmin  # noqa: F401
    from jarvis.actions.registry import Action
    calls = fake_programs(monkeypatch, {"xdg-terminal-exec": (0, "")})
    monkeypatch.setattr(tools, "have", lambda program: program != "omarchy-update")
    registry.get("sys.install").run({"name": "htop"})
    assert calls[-1][:3] == ["xdg-terminal-exec", "bash", "-c"] and calls[-1][-4:] == ["sudo", "pacman", "-S",
                                                                                        "--", "htop"][-4:]
    with pytest.raises(ValueError):
        registry.get("sys.install").run({"name": "htop; rm -rf ~"})
    spec = registry.get("sys.update")
    assert policy.classify(Action("sys.update", {}, "voice"), spec, "task").decision == "CONFIRM"


def test_docker_and_git_are_read_and_said_plainly(monkeypatch, tmp_path):
    from jarvis.actions import sysadmin
    fake_programs(monkeypatch, {"docker ps": (0, "db\tpostgres:16\trunning\tUp 3 hours\nold\tnode\texited\tExited\n"),
                                "status --porcelain": (0, "# branch.head main\n# branch.ab +2 -0\n1 .M N... a\n? x\n"),
                                "log -1": (0, "Fix the parser (2 hours ago)")})
    assert registry.get("docker.status").run({}) == "1 running: db (postgres:16, Up 3 hours). 1 stopped: old."
    with pytest.raises(LookupError):
        registry.get("docker.stop").run({"name": "nothing"})
    (tmp_path / "Documents/parser/.git").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert sysadmin.repos() == [tmp_path / "Documents/parser"]
    assert registry.get("git.status").run({}) == ("parser on main: 2 files changed, 2 commits not pushed. "
                                                  "Last commit: Fix the parser (2 hours ago).")


def test_the_security_check_ranks_findings_and_names_what_it_couldnt_check(monkeypatch):
    from jarvis.actions import sysadmin

    def broken():
        raise tools.Unavailable("journalctl isn't installed")
    broken.__name__ = "check_logins"
    monkeypatch.setattr(sysadmin, "SECURITY_CHECKS", [lambda: [(40, "a port is open", "close it")],
                                                      lambda: [(70, "No firewall is running", "turn on ufw")],
                                                      broken])
    said = registry.get("system.security").run({})
    assert said.startswith("2 things to look at, the most important first: No firewall is running")
    assert "couldn't check: logins" in said and said.endswith("I haven't changed anything.")


def test_only_services_open_to_the_network_count_as_open_ports(monkeypatch):
    from jarvis.actions import sysadmin
    fake_programs(monkeypatch, {"ss": (0, "tcp LISTEN 0 4096 0.0.0.0:22 0.0.0.0:*\n"
                                          "tcp LISTEN 0 4096 127.0.0.1:8765 0.0.0.0:*\n"
                                          "udp UNCONN 0 0 [fe80::1]%wlp3s0:546 [::]:*\n"
                                          "udp UNCONN 0 0 192.168.1.5:48889 0.0.0.0:*\n")})
    assert sysadmin.check_ports()[0][1] == "1 port is open to your network (tcp 22)"


def test_notes_are_searched_but_code_projects_are_not_notes(monkeypatch, tmp_path):
    from jarvis.actions import files, notes  # noqa: F401
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "Documents/Study").mkdir(parents=True)
    (tmp_path / "Documents/Study/linear algebra.md").write_text("# Eigenvalues\nAn eigenvalue scales a vector.")
    (tmp_path / "Documents/app/.git").mkdir(parents=True)
    (tmp_path / "Documents/app/README.md").write_text("eigenvalue library")
    said = registry.get("notes.search").run({"query": "eigenvalue"})
    assert said.startswith("1 notes:\n1. Documents/Study/linear algebra.md: # Eigenvalues / An eigenvalue scales")
    assert files.LAST_FOUND == [tmp_path / "Documents/Study/linear algebra.md"]  # "open the first file"


def test_phone_push_needs_your_topic_and_sends_to_ntfy(monkeypatch):
    from jarvis.actions import notes
    from jarvis.core import config
    with pytest.raises(RuntimeError, match="unavailable"):
        registry.get("phone.push").run({"text": "hi"})
    monkeypatch.setattr(config, "secret", lambda name: "my-secret-topic" if name == "NTFY_TOPIC" else None)
    sent = []

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n):
            return b"{}"
    monkeypatch.setattr(notes.urllib.request, "urlopen", lambda request, timeout: sent.append(request) or Answer())
    assert registry.get("phone.push").run({"text": "Laundry is done", "title": "Reminder"}) == "Sent to your phone."
    assert sent[0].full_url == "https://ntfy.sh/my-secret-topic" and sent[0].data == b"Laundry is done"


def test_dry_run_describes_changes_but_still_reads():
    """v1.26 plan dry-run: a change is only described with what the policy would say; a read still runs."""
    import asyncio

    from jarvis.actions.gate import Gate
    from jarvis.actions.registry import Action
    from jarvis.core import config

    gate = Gate()
    gate.dry_run = True
    done = asyncio.run(gate.submit(Action("jarvis.setting", {"key": "voice.speed", "value": 1.5}, "voice")))
    assert done.status == "done" and done.message.startswith("DRY RUN, nothing done:")
    assert config.get("voice.speed") == 1.0
    read = asyncio.run(gate.submit(Action("files.recent", {"days": 1}, "voice")))
    assert not read.message.startswith("DRY RUN")
    from jarvis.brain.fastpath import control
    assert control.match("dry run on") == "dry_run_on" and control.match("preview mode off") == "dry_run_off"


@pytest.mark.parametrize("said, kind", [("check for updates", "sys.updates"), ("update my system", "sys.update"),
                                        ("is htop installed", "sys.packages"), ("docker status", "docker.status"),
                                        ("did i push my parser project", "git.status"),
                                        ("run a security check", "system.security"),
                                        ("what's listening on port 5173", "system.ports"),  # F259
                                        ("which ports are open", "system.ports"),
                                        ("search my notes for eigenvalues", "notes.search"),
                                        ("send buy milk to my phone", "phone.push"),
                                        ("reboot my laptop", "power.action")])  # F115
def test_admin_rules(said, kind):
    assert rules.match(said)[0] == kind


def test_python_programs_are_named_by_what_they_run():
    """F162 (11-24): the Tasks page's busiest programs read "python 10.4% · python 7.4%"."""
    assert diagnose.program_name("python3", "/usr/bin/python3\0/home/me/Jarvis/run.py\0") == "Jarvis"
    assert diagnose.program_name("python", "python\0-m\0http.server\0") == "python -m http.server"
    assert diagnose.program_name("python3", "python3\0/opt/tools/sync.py\0--fast\0") == "python sync.py"
    assert diagnose.program_name("python3", "") == "python3"  # cmdline unreadable (another user's process)
    assert diagnose.program_name("chrome", "chrome\0--type=renderer\0") == "chrome"
    # F259: node's /proc name is its thread name; the script says what it is
    assert diagnose.program_name("node-MainThread", "node\0/home/me/ui/node_modules/.bin/vite\0") == "node vite"
    assert diagnose.program_name("node-MainThread", "") == "node-MainThread"
