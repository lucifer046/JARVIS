"""The sandbox desktop the videos are filmed on: a nested Hyprland with Omarchy's own look, never on your screen.

It is started through your Hyprland but silently on a hidden scratch workspace (special:jarvisrec), with a private
D-Bus session and a made-up home folder, and it films a headless 1920 x 1080 screen it creates (DEMO) with grim.
Apps are started through it, so they inherit its sandbox: a single-instance app (Files) can never open its window on
your desktop, and nothing reads your settings or accounts. Its Lua config is written here: Omarchy's looknfeel.lua
plus the screen, the workspaces and any window rules a scene needs.

Needs Hyprland with the Lua config (hl.*), Quickshell (qs), grim, dbus-run-session and Omarchy's looknfeel.lua.
"""

import os
import shutil
import subprocess
import time
from pathlib import Path

ASSETS = Path(__file__).parent
REAL_ENV = dict(os.environ)  # taken at import: the deck's web server later points XDG_RUNTIME_DIR at a sandbox
RUNTIME = Path(REAL_ENV.get("XDG_RUNTIME_DIR", "/tmp"))
LOOKNFEEL = Path("/usr/share/omarchy/default/hypr/looknfeel.lua")


def missing() -> list[str]:
    """What the sandbox desktop needs and this machine doesn't have (empty = ready)."""
    gone = [
        tool for tool in ("Hyprland", "hyprctl", "qs", "grim", "dbus-run-session", "ffmpeg") if not shutil.which(tool)
    ]
    if not LOOKNFEEL.exists():
        gone.append(str(LOOKNFEEL))
    return gone


def make_home(home: Path, name: str) -> None:
    """A made-up home folder: the usual folders with a few files, a demo project for OpenCode, terminal colours, and
    a prompt with `name` in it."""
    shutil.rmtree(home, ignore_errors=True)
    for folder in ("Documents", "Downloads", "Music", "Pictures", "Videos", "Projects"):
        (home / folder).mkdir(parents=True)
    for name in ("Design Team notes.md", "Budget 2027.ods", "Trip to Goa.pdf"):
        (home / "Documents" / name).write_text("made up\n")
    for name in ("Screenshot 2026-12-01 10-14.png", "setup-guide.pdf"):
        (home / "Downloads" / name).write_text("made up\n")
    app = home / "Projects" / "demo-app"
    app.mkdir()
    (app / "parser.py").write_text('''"""Small helpers for reading durations like "1h 30m" or "45s"."""

UNITS = {"h": 3600, "m": 60, "s": 1}


def parse_duration(text: str) -> int:
    """Return the number of seconds in a duration such as "1h 30m", "90s" or "2h"."""
    total = 0
    for part in text.lower().split():
        number, unit = part[:-1], part[-1]
        if unit not in UNITS or not number.isdigit():
            raise ValueError(f"not a duration: {part!r}")
        total += int(number) * UNITS[unit]
    return total
''')
    (app / "README.md").write_text("# demo-app\n\nA tiny example project for the Jarvis demo.\n")
    git = ["git", "-c", "user.name=Demo", "-c", "user.email=demo@example.com"]
    subprocess.run(["git", "init", "-q"], cwd=app, check=True, timeout=30)
    subprocess.run([*git, "add", "."], cwd=app, check=True, timeout=30)
    subprocess.run([*git, "commit", "-qm", "First"], cwd=app, check=True, timeout=30)
    foot = home / ".config" / "foot"
    foot.mkdir(parents=True)
    (foot / "foot.ini").write_text(
        "[main]\nfont=JetBrainsMono Nerd Font:size=12\npad=14x12\n[colors-dark]\n"
        "background=0b0f14\nforeground=d8e3ea\nregular6=6fe3ff\n"
    )
    (home / ".bashrc").write_text(f'PS1="\\[\\e[36m\\]{name.lower()}@jarvis-demo\\[\\e[0m\\] \\w \\$ "\n')


def lua_config(path: Path, scale: float, gaps_top: int = 6, rules: str = "") -> None:
    """The nested Hyprland's config: Omarchy's look, the DEMO screen at `scale`, workspaces 1-6 on it, a short slide
    between workspaces (Omarchy turns it off; on camera a switch should read), a hidden cursor and no warnings."""
    path.write_text(f'''-- Written by usertests/videos/desk.py: the sandbox desktop's config.
dofile("{LOOKNFEEL}")
hl.monitor({{ output = "DEMO", mode = "1920x1080@30", position = "0x0", scale = {scale} }})
hl.monitor({{ output = "WAYLAND-1", mode = "preferred", position = "6000x0", scale = 1 }})
for i = 1, 6 do
  hl.workspace_rule({{ workspace = tostring(i), monitor = "DEMO", default = (i == 1) }})
end
hl.config({{
  cursor = {{ inactive_timeout = 0.5, no_hardware_cursors = true }},
  misc = {{ disable_hyprland_logo = true, disable_splash_rendering = true, background_color = "rgb(05070a)",
           disable_watchdog_warning = true }},
  ecosystem = {{ no_update_news = true, no_donation_nag = true }},
  general = {{ gaps_out = {{ top = {gaps_top}, right = 12, bottom = 12, left = 12 }} }},
}})
hl.animation({{ leaf = "workspaces", enabled = true, speed = 4, bezier = "easeOutQuint", style = "slide" }})
{rules}
''')


class Desk:
    """One running sandbox desktop."""

    def __init__(self, work: Path):
        """Keep the work folder; nothing runs until start()."""
        self.work, self.sig, self.wayland = work, "", ""
        self.home = work / "sandbox-home"
        self.env = {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / ".config"),
            "XDG_DATA_HOME": str(self.home / ".local/share"),
            "XDG_CACHE_HOME": str(self.home / ".cache"),
            "XDG_STATE_HOME": str(self.home / ".local/state"),
            "GTK_THEME": "Adwaita:dark",
            # GIO's plain volume monitor: your drives never show in the Files sidebar
            "GIO_USE_VOLUME_MONITOR": "unix",
            "GIO_USE_VFS": "local",
            "QT_QPA_PLATFORM": "wayland",
            "DEMO_ICON": str(work / "icon.png"),
            "DEMO_CURTAIN": str(work / "curtain"),
            "PHONE_CAPTION": str(work / "caption"),
        }

    def start(self, config: Path, stage: str, stage_env: dict | None = None) -> None:
        """Start the nested Hyprland hidden, create the DEMO screen, start the stage (ASSETS/<stage>, a QML file)."""
        # 1. the nested Hyprland, silently on a hidden scratch workspace of your desktop
        (self.work / "curtain").write_text("0")
        before = set(os.listdir(RUNTIME / "hypr"))
        sockets = {p.name for p in RUNTIME.glob("wayland-*")}
        env = " ".join(f"{k}={v}" for k, v in {**self.env, **(stage_env or {})}.items())
        cmd = f"cd {self.home} && dbus-run-session -- env {env} Hyprland -c {config}"
        subprocess.run(
            ["hyprctl", "dispatch", f'hl.dsp.exec_cmd("{cmd}", {{ workspace = "special:jarvisrec silent" }})'],
            check=True,
            capture_output=True,
            env=REAL_ENV,
            timeout=10,
        )
        # 2. find its instance and its Wayland socket
        for _ in range(100):
            time.sleep(0.1)
            new = set(os.listdir(RUNTIME / "hypr")) - before
            if new:
                self.sig = new.pop()
                break
        if not self.sig:
            raise RuntimeError("the sandbox Hyprland did not start")
        time.sleep(1.5)
        self.wayland = next(
            p.name for p in RUNTIME.glob("wayland-*") if p.name not in sockets and ".lock" not in p.name
        )
        # 3. the headless screen that is filmed, then the stage on it
        self.ctl("output", "create", "headless", "DEMO")
        time.sleep(1)
        self.lua('hl.dsp.focus({ monitor = "DEMO" })')
        self.lua('hl.dsp.focus({ workspace = "1" })')
        self.exec(f"qs -p {ASSETS / stage}")
        time.sleep(1.5)

    def ctl(self, *args: str) -> str:
        """hyprctl against the sandbox Hyprland."""
        return subprocess.run(
            ["hyprctl", *args],
            env={**REAL_ENV, "HYPRLAND_INSTANCE_SIGNATURE": self.sig},
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout

    def lua(self, dispatcher: str) -> str:
        """Run a dispatcher (its Lua form) in the sandbox Hyprland."""
        return self.ctl("dispatch", dispatcher)

    def exec(self, cmd: str, workspace: str | None = None) -> None:
        """Start a program on the sandbox desktop, in the sandbox home, optionally on a workspace. `cmd` must not
        contain double quotes (it goes inside a Lua string)."""
        rules = f', {{ workspace = "{workspace}" }}' if workspace else ""
        self.lua(f'hl.dsp.exec_cmd("cd {self.home} && {cmd}"{rules})')

    def go(self, workspace: int) -> None:
        """Switch the DEMO screen to a workspace (it slides)."""
        self.lua(f'hl.dsp.focus({{ workspace = "{workspace}" }})')

    def grab(self) -> bytes:
        """One frame of the DEMO screen, as PPM bytes."""
        return subprocess.run(
            ["grim", "-o", "DEMO", "-t", "ppm", "-"],
            capture_output=True,
            timeout=10,
            env={**REAL_ENV, "WAYLAND_DISPLAY": self.wayland},
        ).stdout

    def curtain(self, value: int) -> None:
        """0 clear, 1 fade to black, 2 black with Jarvis's name (desk.qml watches the file)."""
        (self.work / "curtain").write_text(str(value))

    def stop(self) -> None:
        """End the sandbox Hyprland; its apps and private bus go with it."""
        if self.sig:
            self.lua("hl.dsp.exit()")
            time.sleep(1.5)
        found = subprocess.run(
            ["pgrep", "-f", f"Hyprland -c {self.work}"], capture_output=True, text=True, env=REAL_ENV, timeout=10
        ).stdout.split()
        for pid in found:  # only the Hyprland started with this work folder's config, if exit() did not end it
            subprocess.run(["kill", pid], check=False, timeout=10)
