"""Ship-it check (v1.29): the full doctor, the update check against GitHub, install.sh's dry run, and the shell
command safety. Changes nothing on the machine (the doctor uses your real folders read-only; install.sh only prints).

  python usertests/ship.py              all four
  python usertests/ship.py updates      one (doctor | updates | install | shell)
  python usertests/ship.py --container  also run install.sh for real in a clean Arch Linux container (podman; downloads
                                        an Arch image, its packages and Jarvis's libraries, no models: ~10 minutes)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402

from jarvis import firstrun  # noqa: E402
from jarvis.actions import policy  # noqa: E402
from jarvis.actions import update as update_actions  # noqa: E402
from usertests.harness import Report  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# install.sh for real, in a fresh Arch container: the clone of this folder, no desktop, no service, no wizard
CONTAINER_SCRIPT = ("pacman -Syu --noconfirm --needed sudo git >/dev/null && useradd -m tester && "
                    "echo 'tester ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/tester && "
                    "mkdir /home/tester/jarvis && tar -C /src --exclude=.venv --exclude=node_modules "
                    "--exclude=ui/web/dist -cf - . | tar -C /home/tester/jarvis -xf - && "
                    "chown -R tester /home/tester/jarvis && "
                    "su - tester -c 'cd ~/jarvis && bash install.sh --no-wizard --no-models' && "
                    "su - tester -c '~/.local/bin/jarvis doctor'; echo EXIT=$?")


def probe_doctor() -> Report:
    """Every doctor check on this machine; the v1.29 ones must be there."""
    report = Report("The full doctor on this machine", requires="nothing (read only)")
    with report.timer("doctor"):
        checks = firstrun.doctor_checks()
    for status, what, detail in checks:
        report.details.append(f"[{status}] {what:<34} {detail}")
    names = {what for _, what, _ in checks}
    missing = {"Claude (the brain)", "hearing keys", "microphone", "web UI built", "Jarvis service",
               "free disk space", "memory model", "updates"} - names
    if missing:
        report.fail(f"v1.29 checks missing: {', '.join(sorted(missing))}")
    report.should_see = "your checks; FAIL only for something really missing, each with its fix"
    report.next_step = "fix what failed, then: python run.py first-run"
    return report


def probe_updates() -> Report:
    """Ask GitHub (update.py --check) where this install stands."""
    report = Report("The update check against GitHub", requires="internet")
    with report.timer("fetch and compare"):
        found = update_actions.check(fetch=True)
    report.details += [f"{key}: {found.get(key)}" for key in ("ok", "why", "branch", "version", "new_version",
                                                                "behind", "count")]
    report.details += [f"  - {line}" for line in found.get("changes", [])]
    if "failed" in str(found.get("why")) or "didn't answer" in str(found.get("why")):
        report.fail(found["why"])
    report.should_see = "on your own checkout: ok False, 'you're on branch v1'; on an install: up to date or ready"
    report.next_step = "on an install: jarvis update"
    return report


def probe_install() -> Report:
    """install.sh --dry-run: what it would do here (nothing runs)."""
    report = Report("install.sh, dry run", requires="bash")
    with report.timer("dry run"):
        done = subprocess.run(["bash", str(ROOT / "install.sh"), "--dry-run", "--no-wizard"], capture_output=True,
                              text=True, timeout=120, check=False)
    report.details += done.stdout.splitlines()
    if done.returncode != 0:
        report.fail(f"exit code {done.returncode}: {done.stderr.strip()[:300]}")
    report.should_see = "each step with the commands it would run, and only the missing packages"
    report.next_step = "python usertests/ship.py --container: the real thing in a clean Arch Linux"
    return report


def probe_shell() -> Report:
    """D241: the holes closed in shell commands, as the policy sees them."""
    report = Report("Shell commands: wrappers, shells, key files, changing options", requires="nothing")
    cases = {"env rm -rf ~": "deny", "sh -c ls": "deny", "cat ~/.jarvis/config/secrets.env": "deny",
             "ip link set wlan0 down": "floor", "printenv": "floor", "uptime": "read", "ip addr": "read"}
    for command, expected in cases.items():
        risk, why = policy.shell_risk(command)
        report.details.append(f"{risk:<5} {command:<36} {why}")
        if risk != expected:
            report.fail(f"{command!r} is {risk}, expected {expected}")
    report.should_see = "deny for the hidden and key-reading commands, floor (asks) for the changing ones"
    return report


def probe_container() -> Report:
    """install.sh for real in a clean Arch Linux container, then doctor there."""
    report = Report("install.sh in a clean Arch Linux container", requires="podman, internet, ~10 minutes")
    if not shutil.which("podman"):
        report.result, report.reason = "SKIP", "podman isn't installed"
        return report
    with report.timer("install in the container"):
        done = subprocess.run(["podman", "run", "--rm", "-v", f"{ROOT}:/src:ro,Z", "docker.io/library/archlinux",
                               "bash", "-c", CONTAINER_SCRIPT], capture_output=True, text=True, timeout=3600,
                              check=False)
    report.details += done.stdout.splitlines()[-60:]  # the steps' headings, doctor's list and EXIT=
    report.details += [f"(stderr) {line}" for line in done.stderr.splitlines()[-10:]]
    if "EXIT=" not in done.stdout or "==> Done installing" not in done.stdout:
        report.fail("install.sh didn't finish in the container (see the lines above)")
    report.should_see = "every step, 'Done installing', then doctor's list (warnings for the desktop parts)"
    return report


PROBES = {"doctor": probe_doctor, "updates": probe_updates, "install": probe_install, "shell": probe_shell}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("which", nargs="?", choices=list(PROBES), help="run only this one")
    parser.add_argument("--container", action="store_true", help="also run install.sh in an Arch container")
    options = parser.parse_args()
    reports = [PROBES[options.which]()] if options.which else [probe() for probe in PROBES.values()]
    if options.container:
        reports.append(probe_container())
    for report in reports:
        report.print()
        print()
    sys.exit(1 if any(r.result == "FAIL" for r in reports) else 0)
