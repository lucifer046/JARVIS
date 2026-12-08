"""Phone app check (v1.31, D163): test and build the Android app in mobile/, and install it on your phone.

  python usertests/phone_app.py             the app's checks (flutter analyze + flutter test) and its size
  python usertests/phone_app.py --build     also build the release APK (mobile/build/app/outputs/flutter-apk/),
                                            for arm64 phones only (F151: 68 MB with three CPU types, ~25 MB with one),
                                            carrying Jarvis's version (D279: the app's update check compares it)
  python usertests/phone_app.py --install   build, then install it on the phone plugged in by USB (adb)

Needs the toolchain from v1.31: Flutter in ~/development/flutter, Java 21 in ~/development/jdk-21 and the Android
SDK in ~/Android/Sdk (or set JAVA_HOME / ANDROID_HOME / FLUTTER yourself). --install needs USB debugging on the
phone (Settings -> About phone -> tap "Build number" 7 times; then Developer options -> USB debugging) and a "yes"
on the phone the first time. Changes nothing on the PC beyond mobile/build/ unless asked.

On the phone afterwards (the checklist in docs/planning/phone-control.md §10): pair; talk on Wi-Fi; talk on mobile
data through Tailscale; airplane mode and back; a risky request needs your finger; revoke on the PC.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402

from usertests.harness import Report  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "mobile"
APK = APP / "build" / "app" / "outputs" / "flutter-apk" / "app-release.apk"


def tool_env() -> tuple[dict, str, str]:
    """(environment, flutter, adb): the v1.31 toolchain paths unless already set."""
    home = Path.home()
    java = os.environ.get("JAVA_HOME") or str(home / "development" / "jdk-21")
    sdk = os.environ.get("ANDROID_HOME") or str(home / "Android" / "Sdk")
    flutter = os.environ.get("FLUTTER") or str(home / "development" / "flutter" / "bin" / "flutter")
    env = {**os.environ, "JAVA_HOME": java, "ANDROID_HOME": sdk,
           "PATH": f"{java}/bin:{Path(flutter).parent}:{sdk}/platform-tools:{os.environ.get('PATH', '')}"}
    return env, flutter, f"{sdk}/platform-tools/adb"


def run(report: Report, stage: str, args: list[str], env: dict, timeout: int) -> str:
    """Run one step in mobile/ (an argument list, a timeout), time it, and fail the report if it fails."""
    with report.timer(stage):
        try:
            done = subprocess.run(args, cwd=APP, env=env, capture_output=True, text=True, timeout=timeout,
                                  check=False)
        except (FileNotFoundError, subprocess.TimeoutExpired) as error:
            report.fail(f"{stage}: {error}")
            return ""
    out = (done.stdout + done.stderr).strip()
    if done.returncode != 0:
        report.fail(f"{stage} failed: {out.splitlines()[-1] if out else done.returncode}")
    return out


def main() -> int:
    """Parse the options, run the steps, print the report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--build", action="store_true", help="build the release APK")
    parser.add_argument("--install", action="store_true", help="build, then install on the USB phone (adb)")
    args = parser.parse_args()
    report = Report("The Android app in mobile/: checks, build, install", requires="the v1.31 toolchain")
    report.should_see = "PASS, 'No issues found', all tests passed, the APK size (and 'Success' after --install)"
    report.next_step = "Open Jarvis on the phone and pair it (Devices page -> Pair a phone)"
    env, flutter, adb = tool_env()
    # 1. the app's own checks
    analysis = run(report, "flutter analyze", [flutter, "analyze"], env, 300)
    report.details.append(analysis.splitlines()[-1] if analysis else "analyze: no output")
    tests = run(report, "flutter test", [flutter, "test"], env, 600)
    report.details.append(tests.splitlines()[-1] if tests else "test: no output")
    # 2. the APK, 3. onto the phone
    if (args.build or args.install) and report.result == "PASS":
        # arm64 only: every phone Jarvis supports (Android 11+) has an arm64 CPU; the other two halved nothing.
        # D279: the app carries Jarvis's own version (0.1.40 -> name 0.1.40, code 140), so it can tell a newer release
        # on GitHub, and Android accepts that release as an upgrade
        version = app_version()
        run(report, "flutter build apk", [flutter, "build", "apk", "--release", "--target-platform", "android-arm64",
                                          "--build-name", version, "--build-number", str(version_code(version)),
                                          f"--dart-define=JARVIS_VERSION={version}"], env, 1800)
        report.details.append(f"version {version} (code {version_code(version)})")
        if APK.exists():
            report.details.append(f"APK: {APK.relative_to(ROOT)} ({APK.stat().st_size / 1e6:.1f} MB)")
    if args.install and report.result == "PASS":
        phones = run(report, "adb devices", [adb, "devices"], env, 30)
        if "\tdevice" not in phones:
            report.fail("no phone found: plug it in by USB with USB debugging on, and allow this PC on the phone")
        else:
            report.details.append(run(report, "adb install", [adb, "install", "-r", str(APK)], env, 300)[-200:])
    report.print()
    return 0 if report.result == "PASS" else 1


def app_version() -> str:
    """Jarvis's version from jarvis/__init__.py ("0.1.40"): the phone app is released with it (D279)."""
    text = (ROOT / "jarvis" / "__init__.py").read_text(encoding="utf-8")
    return text.split('__version__ = "', 1)[1].split('"', 1)[0]


def version_code(version: str) -> int:
    """Android's whole-number version: 0.1.40 -> 140, 1.2.3 -> 10203 (it grows with every release)."""
    major, minor, patch = (int(part) for part in version.split("."))
    return major * 10000 + minor * 100 + patch


if __name__ == "__main__":
    sys.exit(main())
