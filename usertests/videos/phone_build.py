"""A Linux build of the phone app for the phone video, made from a scratch copy of mobile/ (the app is not changed).

The copy gets: a Linux target (flutter create --platforms=linux), demo_main.dart (the real screens with a FakeLink),
demo_storage.dart in place of the secure storage (the sandbox has no keyring), a one-line hook so a demo_go event
switches tabs, and a phone-sized window. Needs the v1.31 toolchain (usertests/phone_app.py) plus clang, cmake, GTK 3
headers and ninja (the Android SDK's is used when none is installed). Turning on Flutter's Linux target is a global
Flutter setting (`flutter config --enable-linux-desktop`; undo with --no-enable-linux-desktop).
"""

import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
MOBILE = HERE.parents[1] / "mobile"
HOOK = (
    "    _subs.add(link.events.listen(jarvis.handle));\n",
    "    _subs.add(link.events.listen(jarvis.handle));\n"
    "    // the website's phone video only: the recorder switches tabs with a demo_go event\n"
    "    _subs.add(link.events.listen((e) { if (e['event'] == 'demo_go') _go(e['page'] as String); }));\n",
)
STORAGE = "import 'package:flutter_secure_storage/flutter_secure_storage.dart';"


def build(work: Path) -> Path:
    """Copy, patch and build; returns the app's binary. Raises RuntimeError with Flutter's last words on failure."""
    from usertests.phone_app import tool_env

    env, flutter, _ = tool_env()
    ninja = next(iter(sorted((Path(env["ANDROID_HOME"]) / "cmake").glob("*/bin/ninja"))), None)
    if not shutil.which("ninja") and ninja:
        env["PATH"] = f"{ninja.parent}:{env['PATH']}"
    copy = work / "phoneapp"

    # 1. a fresh copy of the app's sources (no build folders)
    shutil.rmtree(copy, ignore_errors=True)
    shutil.copytree(MOBILE, copy, ignore=shutil.ignore_patterns("build", ".dart_tool", ".gradle"))

    def flutter_run(*args: str) -> None:
        done = subprocess.run([flutter, *args], cwd=copy, env=env, capture_output=True, text=True, timeout=900)
        if done.returncode != 0:
            last = (done.stdout + done.stderr).strip().splitlines()
            raise RuntimeError(f"flutter {args[0]} failed: {last[-1] if last else done.returncode}")

    # 2. a Linux target and the demo's patches
    flutter_run("config", "--enable-linux-desktop")
    flutter_run("create", "--platforms=linux", "--project-name", "jarvis_phone", ".")
    lib = copy / "lib"
    shutil.copy(HERE / "demo_main.dart", lib / "demo_main.dart")
    shutil.copy(HERE / "demo_storage.dart", lib / "demo_storage.dart")
    for name in ("inbox.dart", "pairing.dart", "theme.dart"):
        file = lib / name
        file.write_text(file.read_text().replace(STORAGE, "import 'demo_storage.dart';"))
    home = lib / "home.dart"
    text = home.read_text()
    if HOOK[0] not in text:
        raise RuntimeError("home.dart changed: the demo_go hook no longer fits (update phone_build.py)")
    home.write_text(text.replace(HOOK[0], HOOK[1], 1))
    runner = copy / "linux" / "runner" / "my_application.cc"
    runner.write_text(
        runner.read_text()
        .replace("gtk_window_set_default_size(window, 1280, 720);", "gtk_window_set_default_size(window, 400, 840);")
        .replace("gboolean use_header_bar = TRUE;", "gboolean use_header_bar = FALSE;")
    )

    # 3. the release build of the demo entry point
    flutter_run("build", "linux", "--release", "-t", "lib/demo_main.dart")
    return copy / "build" / "linux" / "x64" / "release" / "bundle" / "jarvis_phone"
