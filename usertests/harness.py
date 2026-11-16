"""Shared helpers for the usertest files: a temporary JARVIS_HOME, timers, and the fixed report format."""

import json
import os
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass, field


@dataclass
class Report:
    """The result of one usertest, printed in the same fixed shape by every file."""
    what: str
    requires: str = "nothing"
    result: str = "PASS"  # PASS | FAIL | SKIP
    reason: str = ""
    timings: dict[str, float] = field(default_factory=dict)  # stage -> milliseconds
    details: list[str] = field(default_factory=list)
    should_see: str = ""
    next_step: str = ""

    def fail(self, reason: str) -> None:
        """Mark the check as failed, with the reason."""
        self.result, self.reason = "FAIL", reason

    @contextmanager
    def timer(self, stage: str):
        """`with report.timer("stage"):` measures the block and stores it in milliseconds."""
        start = time.perf_counter()
        yield
        self.timings[stage] = round((time.perf_counter() - start) * 1000, 2)

    def print(self, as_json: bool = False) -> None:
        """Print WHAT / REQUIRES / RESULT / details / TIMINGS / what you should see / next step."""
        if as_json:
            print(json.dumps(self.__dict__, indent=2))
            return
        print(f"WHAT      {self.what}\nREQUIRES  {self.requires}")
        print(f"RESULT    {self.result}" + (f" — {self.reason}" if self.reason else ""))
        for line in self.details:
            print(f"          {line}")
        if self.timings:
            print("TIMINGS")
            for stage, ms in self.timings.items():
                print(f"          {stage:<28} {ms:>9.2f} ms")
        print(f"YOU SHOULD SEE  {self.should_see}\nNEXT STEP       {self.next_step}")


@contextmanager
def temp_home(real_data: bool = False):
    """Point JARVIS_HOME at a throw-away folder unless --real-data was given."""
    if real_data:
        print("!! --real-data: using your real Jarvis folder\n")
        yield None
        return
    old = os.environ.get("JARVIS_HOME")
    with tempfile.TemporaryDirectory(prefix="jarvis-usertest-") as folder:
        os.environ["JARVIS_HOME"] = folder
        try:
            yield folder
        finally:
            if old is None:
                os.environ.pop("JARVIS_HOME", None)
            else:
                os.environ["JARVIS_HOME"] = old
