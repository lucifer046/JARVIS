"""Background tasks (v1.26): the long jobs Jarvis runs by itself (research, backups), so you can see and stop them.

    task = tasks.start("Research: best earbuds", kind="research")
    task.note("reading page 2 of 6")          # progress, shown on the Tasks page
    if task.cancelled: …                       # the job checks this between its steps and stops cleanly
    task.finish("done") / task.finish("failed", "no pages found")
    tasks.cancel(task_id) / tasks.cancel_kind("research")   # from "cancel the research" or the Tasks page
    tasks.listing()                            # for the page and "what's running"

The list is saved in ~/.jarvis/data/tasks.json on every change, so a restart doesn't forget it. A job itself
can't outlive the daemon: a task that was still running when Jarvis stopped is listed as "interrupted" after the
restart (ask again to run it again). The last 20 finished ones are kept for the page. Thread-safe: jobs run in
worker threads. Lives in core because research (actions), the routines loop (services) and the web UI (ipc) all
use it.
"""

import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from jarvis.core import paths

KEEP_FINISHED = 20  # finished tasks still listed
_LOCK = threading.RLock()  # re-entrant: finish() saves while it holds the lock
_TASKS: dict[int, "Task"] = {}
_STATE = {"file": None, "next": 1}  # which tasks.json is loaded (tests change JARVIS_HOME), the next id
# Called with task.view() when a task ends (from the job's thread): the phone listener's "Task finished" alert
ON_FINISH: list = []


@dataclass
class Task:
    """One background job: what it is, how far it got, and whether you asked it to stop."""
    id: int
    title: str
    kind: str
    started: float = field(default_factory=time.time)
    status: str = "running"  # running | done | failed | cancelled | interrupted (by a restart)
    progress: str = ""
    ended: float | None = None
    stop: threading.Event = field(default_factory=threading.Event)

    @property
    def cancelled(self) -> bool:
        """Did you ask this task to stop? (The job checks this between steps.)"""
        return self.stop.is_set()

    def note(self, progress: str) -> None:
        """Say how far the job is ("reading page 2 of 6"). Saved, so the page shows it after a restart too."""
        self.progress = progress[:120]
        _save()

    def finish(self, status: str = "done", progress: str = "") -> None:
        """Mark the job ended (done, failed or cancelled)."""
        with _LOCK:
            self.status = "cancelled" if self.cancelled and status != "failed" else status
            self.progress = (progress or self.progress)[:120]
            self.ended = time.time()
            ended = sorted((t for t in _TASKS.values() if t.ended), key=lambda t: t.ended)
            for old in ended[:-KEEP_FINISHED]:
                del _TASKS[old.id]
            _save()
        for hook in list(ON_FINISH):  # outside the lock: a hook may take its time
            hook(self.view())

    def view(self) -> dict:
        """The task as plain data (the Tasks page, "what's running")."""
        return {"id": self.id, "title": self.title, "kind": self.kind, "status": self.status,
                "progress": self.progress, "started": self.started, "ended": self.ended}


# ---------- saving (data/tasks.json) ----------

def _file() -> Path:
    """Where the task list is saved."""
    return paths.folder("data") / "tasks.json"


def _load() -> None:
    """Read the saved list once per data folder. A task saved as running was cut off by a restart: interrupted."""
    with _LOCK:
        if _STATE["file"] == _file():
            return
        _STATE["file"], _STATE["next"] = _file(), 1
        _TASKS.clear()
        try:
            rows = json.loads(_file().read_text())
        except (OSError, ValueError):
            rows = []  # no file yet, or a broken one: start an empty list rather than fail
        for row in rows if isinstance(rows, list) else []:
            try:
                task = Task(int(row["id"]), str(row["title"]), str(row.get("kind", "")), float(row["started"]),
                            str(row.get("status", "done")), str(row.get("progress", "")), row.get("ended"))
            except (KeyError, TypeError, ValueError):
                continue  # one bad row never hides the others
            if task.status == "running":
                task.status, task.ended = "interrupted", task.ended or time.time()
                task.progress = "stopped when Jarvis restarted"
            _TASKS[task.id] = task
            _STATE["next"] = max(_STATE["next"], task.id + 1)


def _save() -> None:
    """Write the whole list (it is at most ~20 rows). A failed write is not fatal: the list stays in memory."""
    with _LOCK:
        rows = [t.view() for t in _TASKS.values()]
        try:
            paths.write_text_atomic(_file(), json.dumps(rows, indent=1))
        except OSError:
            pass


# ---------- the registry ----------

def start(title: str, kind: str = "") -> Task:
    """Register a new running task and return it."""
    _load()
    with _LOCK:
        task = Task(_STATE["next"], title[:100], kind)
        _STATE["next"] += 1
        _TASKS[task.id] = task
        _save()
    return task


def cancel(task_id: int) -> bool:
    """Ask one running task to stop. False if there is no such running task."""
    _load()
    task = _TASKS.get(int(task_id))
    if not task or task.status != "running":
        return False
    task.stop.set()
    return True


def cancel_kind(kind: str = "") -> int:
    """Ask every running task (of one kind, or all) to stop. Returns how many were asked."""
    _load()
    running = [t for t in list(_TASKS.values()) if t.status == "running" and (not kind or t.kind == kind)]
    for task in running:
        task.stop.set()
    return len(running)


def listing() -> list[dict]:
    """Running tasks first, then the finished ones, newest first."""
    _load()
    rows = sorted(_TASKS.values(), key=lambda t: (t.status != "running", -t.started))
    return [t.view() for t in rows]


def running() -> list[dict]:
    """Only the running tasks."""
    _load()
    return [t.view() for t in _TASKS.values() if t.status == "running"]
