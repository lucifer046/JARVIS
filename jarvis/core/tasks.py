"""Background tasks (v1.26): the long jobs Jarvis runs by itself (research, backups), so you can see and stop them.

    task = tasks.start("Research: best earbuds", kind="research")
    task.note("reading page 2 of 6")          # progress, shown on the Tasks page
    if task.cancelled: …                       # the job checks this between its steps and stops cleanly
    task.finish("done") / task.finish("failed", "no pages found")
    tasks.cancel(task_id) / tasks.cancel_kind("research")   # from "cancel the research" or the Tasks page
    tasks.listing()                            # for the page and "what's running"

In memory only (a task never outlives the daemon); the last 20 finished ones are kept for the page. Thread-safe:
jobs run in worker threads. Lives in core because research (actions), the routines loop (services) and the web
UI (ipc) all use it.
"""

import itertools
import threading
import time
from dataclasses import dataclass, field

KEEP_FINISHED = 20  # finished tasks still listed
_LOCK = threading.Lock()
_TASKS: dict[int, "Task"] = {}
_IDS = itertools.count(1)


@dataclass
class Task:
    """One background job: what it is, how far it got, and whether you asked it to stop."""
    id: int
    title: str
    kind: str
    started: float = field(default_factory=time.time)
    status: str = "running"  # running | done | failed | cancelled
    progress: str = ""
    ended: float | None = None
    stop: threading.Event = field(default_factory=threading.Event)

    @property
    def cancelled(self) -> bool:
        """Did you ask this task to stop? (The job checks this between steps.)"""
        return self.stop.is_set()

    def note(self, progress: str) -> None:
        """Say how far the job is ("reading page 2 of 6")."""
        self.progress = progress[:120]

    def finish(self, status: str = "done", progress: str = "") -> None:
        """Mark the job ended (done, failed or cancelled)."""
        with _LOCK:
            self.status = "cancelled" if self.cancelled and status != "failed" else status
            self.progress = (progress or self.progress)[:120]
            self.ended = time.time()
            ended = sorted((t for t in _TASKS.values() if t.ended), key=lambda t: t.ended)
            for old in ended[:-KEEP_FINISHED]:
                del _TASKS[old.id]

    def view(self) -> dict:
        """The task as plain data (the Tasks page, "what's running")."""
        return {"id": self.id, "title": self.title, "kind": self.kind, "status": self.status,
                "progress": self.progress, "started": self.started, "ended": self.ended}


def start(title: str, kind: str = "") -> Task:
    """Register a new running task and return it."""
    with _LOCK:
        task = Task(next(_IDS), title[:100], kind)
        _TASKS[task.id] = task
    return task


def cancel(task_id: int) -> bool:
    """Ask one running task to stop. False if there is no such running task."""
    task = _TASKS.get(int(task_id))
    if not task or task.status != "running":
        return False
    task.stop.set()
    return True


def cancel_kind(kind: str = "") -> int:
    """Ask every running task (of one kind, or all) to stop. Returns how many were asked."""
    running = [t for t in list(_TASKS.values()) if t.status == "running" and (not kind or t.kind == kind)]
    for task in running:
        task.stop.set()
    return len(running)


def listing() -> list[dict]:
    """Running tasks first, then the finished ones, newest first."""
    rows = sorted(_TASKS.values(), key=lambda t: (t.status != "running", -t.started))
    return [t.view() for t in rows]


def running() -> list[dict]:
    """Only the running tasks."""
    return [t.view() for t in _TASKS.values() if t.status == "running"]
