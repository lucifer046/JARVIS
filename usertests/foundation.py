"""Foundation check (v1.1): the data folder, config and doctor. Uses a throw-away data folder.

  python usertests/foundation.py            run all three
  python usertests/foundation.py doctor     run one (paths | config | doctor)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import stat  # noqa: E402

from jarvis import cli  # noqa: E402
from jarvis.core import config, paths  # noqa: E402
from usertests.harness import Report, temp_home  # noqa: E402

PROJECT = Path(__file__).resolve().parent.parent


def probe_paths() -> Report:
    """Create the data folder and check it is private and outside the project."""
    report = Report("Create the Jarvis data folder and check it is private and outside the project")
    before = set(PROJECT.iterdir())
    with report.timer("create folders"):
        paths.ensure()
    for path in [paths.home(), *(paths.folder(n) for n in paths.FOLDERS)]:
        mode = stat.S_IMODE(path.stat().st_mode)
        report.details.append(f"{oct(mode)}  {path}")
        if mode != 0o700:
            report.fail(f"{path} is {oct(mode)}, expected 0o700")
    if paths.home().is_relative_to(PROJECT):
        report.fail("data folder is inside the project folder")
    if set(PROJECT.iterdir()) != before:
        report.fail("something was written into the project folder")
    report.should_see = "seven folders, all 0o700, none inside the project"
    report.next_step = "run `python run.py paths` to see your real folder (~/.jarvis)"
    return report


def probe_config() -> Report:
    """Write the default config, change a setting, and read it back."""
    report = Report("Write the default config.toml, change a setting, read it back")
    paths.ensure()
    with report.timer("write default file"):
        config.write_default_file()
    with report.timer("set voice.name = F2"):
        config.set_value("voice.name", "F2")
    with report.timer("read it back"):
        value = config.get("voice.name")
    report.details.append(f"voice.name = {value!r}")
    report.details += ["--- config.toml ---", *paths.config_file().read_text().splitlines()]
    if value != "F2":
        report.fail(f"expected 'F2', got {value!r}")
    report.should_see = "voice.name = 'F2' and the file with its comments kept"
    report.next_step = "edit ~/.jarvis/config/config.toml yourself, then run doctor"
    return report


def probe_doctor() -> Report:
    """Run every doctor check; only tools for later steps may warn."""
    report = Report("Run every doctor check", requires="nothing (missing tools are only warnings)")
    with report.timer("start + all checks"):
        cli.start()
        checks = cli.doctor_checks()
    for status, what, detail in checks:
        report.details.append(f"[{status}] {what:<34} {detail}")
    failed = [what for status, what, _ in checks if status == cli.BAD]
    if failed:
        report.fail("failed: " + ", ".join(failed))
    report.should_see = "no [FAIL] lines; [warn] only for tools later steps need"
    report.next_step = "install anything marked missing for the step you are about to build"
    return report


PROBES = {"paths": probe_paths, "config": probe_config, "doctor": probe_doctor}

if __name__ == "__main__":
    names = sys.argv[1:] or list(PROBES)
    failed = 0
    for name in names:
        with temp_home():
            report = PROBES[name]()
        report.print()
        print()
        failed += report.result == "FAIL"
    sys.exit(1 if failed else 0)
