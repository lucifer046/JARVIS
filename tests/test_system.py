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
    assert registry.get("system.diagnose").run({}) == "The main reason: big thing. Do y. Also, minor thing."
    report = diagnose.diagnose()
    assert report["skipped"] and (paths.folder("data") / "diagnosis.json").exists()


def test_a_healthy_pc_says_so(monkeypatch):
    monkeypatch.setattr(diagnose, "CHECKS", [lambda: []])
    monkeypatch.setattr(diagnose, "_top", lambda by: [])
    assert registry.get("system.diagnose").run({}).startswith("I don't see anything slowing the PC down")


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


@pytest.mark.parametrize("said, kind", [("why is my pc so slow", "system.diagnose"), ("status report", "system.status"),
                                        ("back up my data", "backup.now"), ("what's running", "task.list"),
                                        ("cancel the research", "task.cancel")])
def test_system_rules(said, kind):
    assert rules.match(said)[0] == kind
