"""Phone app check (v1.31, D163): test and build the Android app in mobile/, and install it on your phone.

  python usertests/phone_app.py             the app's checks (flutter analyze + flutter test) and its size
  python usertests/phone_app.py --build     also build the release APK (mobile/build/app/outputs/flutter-apk/),
                                            for arm64 phones only (F151: 68 MB with three CPU types, ~25 MB with one),
                                            carrying Jarvis's version (D279: the app's update check compares it)
  python usertests/phone_app.py --install   build, then install it on the phone plugged in by USB (adb)
  python usertests/phone_app.py --build --new-key   a deliberate change of the release key: record the new one

F513 (12-21): a build caps Java's memory (android/gradle.properties) and stops Gradle when it ends, so a release
build can't starve the desktop. F516: Android updates the app only with an APK signed by the same key, so the APK's
certificate must match the release key's (mobile/release-cert.sha256, a public digest); a build signed otherwise
stops with what to do. The release key itself stays outside the repository (android/key.properties names it).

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
import re  # noqa: E402
import subprocess  # noqa: E402

from usertests.harness import Report  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "mobile"
APK = APP / "build" / "app" / "outputs" / "flutter-apk" / "app-release.apk"
CERT_FILE = APP / "release-cert.sha256"  # F516: the release key's certificate digest (public, not the key)
SIGNER = re.compile(r"Signer #1 certificate SHA-256 digest: ([0-9a-f]{64})")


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
    parser.add_argument("--new-key", action="store_true", help="record this build's signing key as the release key")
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
        try:
            run(report, "flutter build apk", [flutter, "build", "apk", "--release", "--target-platform",
                                              "android-arm64", "--build-name", version, "--build-number",
                                              str(version_code(version)), f"--dart-define=JARVIS_VERSION={version}"],
                env, 1800)
        finally:  # F513: Gradle's Java stays running (3 GB) after a build unless it is told to stop
            run(report, "stop Gradle", [str(APP / "android" / "gradlew"), "-p", str(APP / "android"), "--stop"],
                env, 120)
        report.details.append(f"version {version} (code {version_code(version)})")
        if APK.exists():
            report.details.append(f"APK: {APK.relative_to(ROOT)} ({APK.stat().st_size / 1e6:.1f} MB)")
            # F516: the release key, checked on every build (a changed key would leave every phone unable to update)
            problem = key_check(apk_cert(APK, env), CERT_FILE, args.new_key)
            if problem:
                report.fail(problem)
            else:
                report.details.append("signing key: the release key")
    if args.install and report.result == "PASS":
        phones = run(report, "adb devices", [adb, "devices"], env, 30)
        if "\tdevice" not in phones:
            report.fail("no phone found: plug it in by USB with USB debugging on, and allow this PC on the phone")
        else:
            report.details.append(run(report, "adb install", [adb, "install", "-r", str(APK)], env, 300)[-200:])
    report.print()
    return 0 if report.result == "PASS" else 1


def apk_cert(apk: Path, env: dict) -> str:
    """The SHA-256 digest of the APK's signing certificate (apksigner, from the newest Android build-tools); ''
    when it can't be read."""
    tools = sorted((Path(env["ANDROID_HOME"]) / "build-tools").glob("*/apksigner"))
    if not tools:
        return ""
    try:
        done = subprocess.run([str(tools[-1]), "verify", "--print-certs", str(apk)], env=env, capture_output=True,
                              text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    found = SIGNER.search(done.stdout)
    return found.group(1) if found else ""


def key_check(digest: str, recorded: Path, new_key: bool) -> str:
    """F516: '' when the APK is signed with the release key (or new_key records this one as it); else what to do."""
    if not digest:
        return "the APK's signing certificate couldn't be read (apksigner in the Android SDK's build-tools)"
    if new_key:
        recorded.write_text(digest + "\n", encoding="utf-8")
        return ""
    if not recorded.exists():
        return (f"no release key is recorded ({recorded.name}): if this build's key ({digest[:8]}…) is the release "
                "key, run again with --new-key")
    expected = recorded.read_text(encoding="utf-8").split()[0]
    if digest != expected:
        return (f"this APK is signed with another key ({digest[:8]}…, releases use {expected[:8]}…): phones on the "
                "last release couldn't update. Put the release key in mobile/android/key.properties, or pass "
                "--new-key if the change is meant (every phone then reinstalls once)")
    return ""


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
