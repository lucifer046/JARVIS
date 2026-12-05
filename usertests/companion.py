"""Desktop companion check (v1.18): the characters, the overlay in every state, the bar panel, and its cost.

  python usertests/companion.py --gallery [--out g.png]   every character in every pose, side by side
  python usertests/companion.py --cycle                   the real overlay walks through every Jarvis state
  python usertests/companion.py --panel [--out DIR]       the bar panel's six pages as pictures (off-screen)
  python usertests/companion.py --measure                 memory and CPU of the overlay: awake, faded, asleep,
                                                          speaking (companion.md §8 budget)

None of these needs Jarvis running, and none changes anything: a fake Jarvis (a socket in a temp folder)
feeds the overlay and the panel, the overlay's place is kept in that temp folder, and the panel runs in
its own off-screen Quickshell (your bar is not touched). --gallery and --cycle open windows on your
screen for a moment; nothing is sent anywhere.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402

from usertests.harness import Report  # noqa: E402

UI = Path(__file__).resolve().parents[1] / "ui" / "quickshell"
OMARCHY = Path("/usr/share/omarchy/shell")
COMPANION = {"enabled": True, "character": "jarvis", "bubble": True, "sleep_animation": False, "idle_opacity": 0.45,
             "fade_after_s": 12, "sleep_after_s": 240, "voice_follows": True, "calm": False}


# ---------- a fake Jarvis: jarvis.sock with canned answers ----------

class FakeJarvis:
    """Serves the jarvis.sock protocol (ipc/socket.py) from a temp folder: a snapshot, then whatever
    events the test publishes; commands get canned answers ("set" also sends the setting event)."""

    def __init__(self, folder: Path, snapshot: dict):
        """Listen at <folder>/jarvis.sock once start() runs; `snapshot` is what a new listener gets first."""
        self.path, self.snapshot, self.listeners = folder / "jarvis.sock", snapshot, set()

    async def start(self) -> None:
        """Open the socket."""
        self.server = await asyncio.start_unix_server(self.client, path=str(self.path))

    def publish(self, event: str, **data) -> None:
        """Send one event to every subscribed listener (the overlay, the panel)."""
        line = (json.dumps({"v": 1, "event": event, "at": time.time(), **data}) + "\n").encode()
        for writer in list(self.listeners):
            writer.write(line)

    async def client(self, reader, writer) -> None:
        """One connection: requests in, replies (and, after "subscribe", events) out."""
        try:
            while line := await reader.readline():
                request = json.loads(line)
                cmd, args = request.get("cmd"), request.get("args") or {}
                reply = {"v": 1, "id": request.get("id"), "ok": True, "result": self.answer(cmd, args)}
                writer.write((json.dumps(reply) + "\n").encode())
                if cmd == "subscribe":
                    writer.write((json.dumps({"v": 1, "event": "snapshot", **self.snapshot}) + "\n").encode())
                    self.listeners.add(writer)
        except (ConnectionError, json.JSONDecodeError):
            pass
        finally:
            self.listeners.discard(writer)

    def answer(self, cmd: str, args: dict):
        """Canned results for the commands the panel asks for."""
        if cmd == "settings":
            return {"settings": {"voice": {"name": "M1", "speed": 1.0, "steps": 4}, "stt": {"engine": "auto"},
                                 "brain": {"model": "haiku", "effort": "low", "persona": "jarvis"},
                                 "privacy": {"screen_to_cloud": "ask"}, "handsfree": {"follow_up_s": 6},
                                 "companion": self.snapshot["companion"]},
                    "voices": [f"{g}{n}" for g in "FM" for n in range(1, 6)]}
        if cmd == "panel":  # D202: the Home page's Today block, behind on study, something held, two agents
            now = time.time()
            return {"day": {"work_s": 7800, "study_s": 2400, "limit_s": 10800, "enabled": True, "on": True,
                            "reached": False},
                    "study": {"goal_s": 7200, "expected_s": 3900, "behind_s": 1500, "by": "22:00"},
                    "focus_until": 0, "held": 3, "next": {"text": "DBMS exam", "at": now + 3 * 86400},
                    "agents": [{"label": "Claude Code in Jarvis", "status": "working", "trust": False},
                               {"label": "Codex in site", "status": "blocked", "trust": False}]}
        if cmd == "brains":
            return [{"name": "claude", "label": "Claude Haiku", "ok": True, "why": None},
                    {"name": "sonnet", "label": "Claude Sonnet", "ok": True, "why": None},
                    {"name": "groq", "label": "Groq", "ok": False, "why": "no API key"},
                    {"name": "local", "label": "LM Studio", "ok": False, "why": "model not loaded"}]
        if cmd == "today":
            return {"requests": 14, "brains": {"rule": 6, "claude": 5, "classifier": 3}, "actions": 9,
                    "first_words_ms": 820}
        if cmd == "ram":
            return {"mb": 712}
        if cmd == "browser":  # D246: the Browser page: Chrome and browser control ready, one profile still to add
            return {"profiles": [{"browser": "Chrome", "name": "Personal", "folder": "Default", "obu": True,
                                  "connected": True},
                                 {"browser": "Chrome", "name": "Work", "folder": "Profile 1", "obu": True,
                                  "connected": False},
                                 {"browser": "Chrome", "name": "Study", "folder": "Profile 2", "obu": False,
                                  "connected": False}],
                    "default": "Personal", "tabs": [], "recipes": [], "bench": [],
                    "setup": {"chrome": True, "program": True, "linked": True, "store": "https://example.com",
                              "whatsapp_host": False, "whatsapp_folder": "/home/user/jarvis/extension/jarvis-whatsapp"}}
        if cmd == "whatsapp":
            return {"connected": False}
        if cmd == "updates":  # D244: an update is ready, so the footer's last button reads "Install update", lit
            return {"status": {"ok": True, "why": "", "behind": 3, "count": 3, "version": "0.1.29",
                               "new_version": "0.1.30", "changes": ["Faster replies"], "checked": time.time()},
                    "runs": []}
        if cmd == "devices":  # the Phone page (2026-12-01): access on, one phone connected, one not seen today
            return {"enabled": True, "addresses": {"lan": "192.168.1.7", "tailscale": "100.64.0.3"}, "port": 8766,
                    "firewall": "", "tailscale": "",
                    "devices": [{"id": "a1", "name": "Pixel 8", "model": "Google Pixel 8", "confirmed": True,
                                 "connected": True, "last_seen": time.time(), "paired": time.time() - 86400},
                                {"id": "b2", "name": "Tab S9", "model": "Samsung", "confirmed": True,
                                 "connected": False, "last_seen": time.time() - 3 * 86400, "paired": 0}]}
        if cmd == "set":
            key = str(args.get("key"))
            if key.startswith("companion."):
                self.snapshot["companion"][key[10:]] = args.get("value")
            self.publish("setting", key=key, value=args.get("value"))
        return "ok"


def snapshot(**extra) -> dict:
    """A snapshot like main.py's Daemon.snapshot(), idle unless `extra` says otherwise."""
    return {"rev": 1, "state": "idle", "reason": "ready", "muted": False, "standby": False, "dictating": False,
            "hands_free": False, "voice_enrolled": True, "safety_level": "task", "questions": [], "voice": "M1",
            "answering": None, "companion": dict(COMPANION), **extra}


# ---------- the checks ----------

def qml_problems(output: str) -> list[str]:
    """The lines of Quickshell's output that mean broken QML (a type not found, a script error)."""
    words = ("TypeError", "ReferenceError", "is not a type", "ERROR")
    return [line for line in output.splitlines() if any(word in line for word in words)]


def gallery(report: Report, out: str | None) -> None:
    """Every character in every pose (on screen, or saved as a picture with --out)."""
    env = {**os.environ, **({"GALLERY_OUT": str(Path(out).resolve())} if out else {})}
    with report.timer("gallery"):
        result = subprocess.run(["qs", "-p", str(UI / "gallery.qml")], env=env, capture_output=True, text=True,
                                timeout=None if not out else 30)
    problems = qml_problems(result.stdout + result.stderr)
    report.details += [f"QML problem: {line}" for line in problems[:10]] or ["no QML errors"]
    if problems:
        report.fail("the gallery has QML errors")
    if out:
        report.details.append(f"saved: {out}")


# every Jarvis state in turn: (seconds to show it, [events]) — the overlay must show each one
CYCLE = [
    (2.5, [("state", {"state": "starting"})]),
    (2.5, [("state", {"state": "idle"})]),
    (3, [("state", {"state": "listening"}), ("partial", {"text": "open firefox and"})]),
    (2.5, [("heard", {"text": "open firefox and play some music"}), ("state", {"state": "thinking"})]),
    (2.5, [("doing", {"kind": "app.open", "text": "open firefox"}), ("state", {"state": "working"})]),
    (2.5, [("doing", {"kind": "mouse.click", "text": "click at 400, 300"})]),
    (3.5, [("caption", {"text": "Firefox is open. Playing your music now.", "part": 0}),
           ("state", {"state": "speaking"})]),
    (4, [("state", {"state": "confirm"}), ("confirm", {"token": "t1", "question": "Close the window \"Notes\"?"})]),
    (2.5, [("confirm_done", {"token": "t1", "answer": "no"}), ("state", {"state": "idle"}),
           ("setting", {"key": "hands_free", "value": True})]),
    (4, [("follow_up", {"seconds": 4})]),
    (3, [("follow_up", {"seconds": 0}), ("speaker", {"verdict": "guest"})]),
    (3, [("setting", {"key": "dictating", "value": True})]),
    (3, [("setting", {"key": "dictating", "value": False}), ("brain", {"name": "sonnet"}),
         ("state", {"state": "thinking"})]),
    (3, [("brain", {"name": ""}), ("state", {"state": "idle"}), ("setting", {"key": "standby", "value": True})]),
    (3, [("setting", {"key": "standby", "value": False}), ("setting", {"key": "muted", "value": True}),
         ("caption", {"text": "Text only: this answer is not spoken.", "part": 0}), ("state", {"state": "speaking"})]),
    (3, [("setting", {"key": "muted", "value": False}),
         ("state", {"state": "error", "reason": "the brain is unavailable"})]),
    (3, [("state", {"state": "idle"}), ("setting", {"key": "hands_free", "value": False})]),
]


async def cycle(report: Report, character: str) -> None:
    """Run the real overlay against the fake Jarvis and walk it through every state (watch the screen)."""
    with tempfile.TemporaryDirectory() as tmp:
        fake = FakeJarvis(Path(tmp), snapshot(companion={**COMPANION, "character": character}))
        await fake.start()
        env = {**os.environ, "JARVIS_SOCKET": str(fake.path), "JARVIS_COMPANION_PLACE": str(Path(tmp) / "place.json")}
        overlay = subprocess.Popen(["qs", "-p", str(UI)], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True)
        await asyncio.sleep(2.5)  # it connects and places itself
        rev = 1
        for seconds, events in CYCLE:
            for name, data in events:
                if name == "state":
                    rev += 1
                    data = {"rev": rev, "reason": "", **data}
                fake.publish(name, **data)
            report.details.append(", ".join(f"{name} {data.get('state') or data.get('key') or ''}".strip()
                                            for name, data in events))
            await asyncio.sleep(seconds)
        overlay.terminate()
        output = overlay.communicate(timeout=5)[0]
    problems = qml_problems(output)
    report.details += [f"QML problem: {line}" for line in problems[:10]]
    if problems:
        report.fail("the overlay logged QML errors")


PREVIEW_SHELL = """import QtQuick
import Quickshell
import "plugin" as Plugin

// The bar panel off-screen (from usertests/companion.py --panel): each page in $SHOTS saved to $OUT.
ShellRoot {
  FloatingWindow {
    id: win
    implicitWidth: 760; implicitHeight: 900; color: "#05070a"
    QtObject { id: fakeBar; property color foreground: "#e6e6e6"; property color barForeground: "#e6e6e6"
               property color background: "#0b0d12"; property string fontFamily: "JetBrainsMono Nerd Font"
               property string position: "top" }
    Rectangle { id: stage; anchors.fill: parent; color: "#05070a"
                Plugin.Panel { id: p; bar: fakeBar; x: 700; y: 860 } }
    property var shots: Quickshell.env("SHOTS").split(",")
    property int i: 0
    Timer { id: tick; interval: 2500; running: true; onTriggered: win.next() }
    function next() {
      if (i >= shots.length) { Qt.quit(); return }
      var parts = shots[i].split(":")
      p.open(); p.refreshGlance(); p.showPage(Number(parts[0])); p.cursorActive = false
      if (parts[1] === "cursor") { p.cursorActive = true; p.inNav = false; p.cursorRow = 1; p.cursorCol = 1 }
      shot.name = shots[i].replace(":", "-"); i++; shot.restart()
    }
    Timer { id: shot; property string name: ""; interval: 1200
            onTriggered: stage.grabToImage(function(r) {
              r.saveToFile(Quickshell.env("OUT") + "/" + shot.name + ".png"); tick.restart() }) }
  }
}
"""
STUB_BUTTON = """import QtQuick
// Preview stand-in for the bar button.
Item { id: b; property QtObject bar: null; property string tooltipText: ""; property Component iconComponent: null
       property color foreground: "white"; signal pressed(int b); implicitWidth: 24; implicitHeight: 24
       Loader { anchors.fill: parent; sourceComponent: b.iconComponent } }
"""
STUB_PANEL = """import QtQuick
import Quickshell
import qs.Commons
// Preview stand-in: the popup's card drawn in place, without a layer-shell window or keyboard grab.
Rectangle {
  id: root
  property Item anchorItem: null; property var owner: null; property QtObject bar: null; property bool open: false
  property Item focusTarget: null; property int contentWidth: 280; property int contentHeight: 200
  property int padding: Style.spacing.popupPadding
  default property alias contentItem: holder.children
  function fittedContentWidth(w) { return Math.round(w) }
  function fittedContentHeight(h) { return Math.round(h + padding * 2) }
  parent: owner ? owner.parent : null
  x: 20; y: 20; width: contentWidth + padding * 2; height: contentHeight; visible: open
  color: "#0b0d12"; border.color: "#3fbf7f"; border.width: 2
  Item { id: holder; anchors.fill: parent; anchors.margins: root.padding }
}
"""


async def panel(report: Report, out: str | None) -> None:
    """The six panel pages as pictures, off-screen, in a Quickshell built from Omarchy's own UI parts."""
    if not (OMARCHY / "Ui").is_dir():
        report.result, report.reason = "SKIP", f"needs the Omarchy shell ({OMARCHY})"
        return
    out_dir = Path(out or tempfile.mkdtemp(prefix="jarvis-panel-")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        # 1. a shell folder: Omarchy's Commons and Ui (with the popup and bar button stubbed), the plugin
        cfg = Path(tmp) / "shell"
        (cfg / "Ui").mkdir(parents=True)
        (cfg / "Commons").symlink_to(OMARCHY / "Commons")
        (cfg / "services").symlink_to(OMARCHY / "services")
        for part in (OMARCHY / "Ui").iterdir():
            if part.name not in ("BarIconButton.qml", "KeyboardPanel.qml"):
                (cfg / "Ui" / part.name).symlink_to(part)
        (cfg / "Ui" / "BarIconButton.qml").write_text(STUB_BUTTON)
        (cfg / "Ui" / "KeyboardPanel.qml").write_text(STUB_PANEL)
        (cfg / "shell.qml").write_text(PREVIEW_SHELL)
        (cfg / "plugin").symlink_to(UI)
        # 2. a fake Jarvis that is waiting for a yes/no (the Home page shows it)
        fake = FakeJarvis(Path(tmp), snapshot(state="confirm", hands_free=True,
                                              questions=[{"token": "t1", "question": "Close the window \"Notes\"?"}]))
        await fake.start()
        env = {**os.environ, "JARVIS_SOCKET": str(fake.path), "JARVIS_PLUGIN_DIR": str(UI), "JARVIS_HOME": tmp,
               "SHOTS": "0,1,2,3,4,5,6,2:cursor", "OUT": str(out_dir), "QT_QPA_PLATFORM": "offscreen",
               "QT_QUICK_BACKEND": "software"}
        with report.timer("panel"):
            process = await asyncio.create_subprocess_exec("qs", "-p", str(cfg), env=env,
                                                           stdout=asyncio.subprocess.PIPE,
                                                           stderr=asyncio.subprocess.STDOUT)
            output = (await asyncio.wait_for(process.communicate(), timeout=90))[0].decode()
    problems = qml_problems(output)
    report.details += [f"QML problem: {line}" for line in problems[:12]]
    pictures = sorted(p.name for p in out_dir.glob("*.png"))
    report.details.append(f"pages saved in {out_dir}: {', '.join(pictures) or 'none'}")
    if problems or len(pictures) < 8:
        report.fail("the panel had QML errors or pages are missing")


def proc_numbers(pid: int) -> tuple[float, float]:
    """(private memory in MB, CPU seconds used so far) of a process, from /proc."""
    private = 0
    for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
        if line.startswith(("Private_Clean:", "Private_Dirty:")):
            private += int(line.split()[1])
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return private / 1024, (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


async def measure(report: Report, character: str) -> None:
    """Memory and CPU of the overlay in each idle phase and while speaking (companion.md §8 budget)."""
    with tempfile.TemporaryDirectory() as tmp:
        fake = FakeJarvis(Path(tmp), snapshot(companion={**COMPANION, "character": character, "fade_after_s": 600,
                                                         "sleep_after_s": 900}))
        await fake.start()
        env = {**os.environ, "JARVIS_SOCKET": str(fake.path), "JARVIS_COMPANION_PLACE": str(Path(tmp) / "place.json")}
        overlay = subprocess.Popen(["qs", "-p", str(UI)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        await asyncio.sleep(10)  # past start-up (loading the QML, the first frames, the "hello" hop)

        async def phase(name: str, budget: float, seconds: float = 10, speak: bool = False) -> None:
            """CPU % over `seconds` (and memory at the end) for one phase; compared with its budget."""
            _, before = proc_numbers(overlay.pid)
            start = time.monotonic()
            while time.monotonic() - start < seconds:
                if speak:  # the voice level comes ~20 times a second while Jarvis speaks
                    fake.publish("level", value=0.3 + 0.5 * abs((time.monotonic() * 3) % 2 - 1))
                await asyncio.sleep(0.05)
            memory, after = proc_numbers(overlay.pid)
            cpu = (after - before) / (time.monotonic() - start) * 100
            ok = cpu <= budget
            report.details.append(f"{name:<12} CPU {cpu:4.1f} % (budget {budget} %)  memory {memory:.0f} MB private"
                                  + ("" if ok else "  OVER BUDGET"))
            report.timings[f"{name}_cpu_pct"] = round(cpu, 2)
            report.timings[f"{name}_mem_mb"] = round(memory, 1)
            if not ok:
                report.fail(f"{name}: {cpu:.1f} % CPU is over the {budget} % budget")

        await phase("awake idle", 1.0)
        fake.publish("setting", key="companion.fade_after_s", value=1)
        await asyncio.sleep(2)
        await phase("faded", 0.6)
        fake.publish("setting", key="companion.sleep_after_s", value=2)
        await asyncio.sleep(2)
        await phase("asleep", 0.6)
        fake.publish("state", rev=2, state="speaking", reason="")
        fake.publish("caption", text="Measuring how much the companion costs while it speaks.", part=0)
        await phase("speaking", 15, speak=True)
        memory, _ = proc_numbers(overlay.pid)
        overlay.terminate()
        overlay.wait(timeout=5)
    # memory is reported, not judged: the same code measures 100-155 MB from run to run (graphics-driver
    # buffers count as private memory); Auren's own overlay measured 138 MB the same way (2026-11-16)
    report.details.append(f"memory at the end: {memory:.0f} MB private (budget ~110 MB; varies ±25 MB per run)")


def main() -> int:
    """Parse the options and run the chosen check."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gallery", action="store_true", help="every character in every pose")
    parser.add_argument("--cycle", action="store_true", help="the real overlay through every state (on screen)")
    parser.add_argument("--panel", action="store_true", help="the bar panel's pages as pictures (off-screen)")
    parser.add_argument("--measure", action="store_true", help="memory and CPU of the overlay (§8 budget)")
    parser.add_argument("--character", default="jarvis", choices=["jarvis", "panda", "owl", "penguin"],
                        help="for --cycle and --measure")
    parser.add_argument("--out", help="--gallery: a PNG file; --panel: a folder for the pictures")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    options = parser.parse_args()
    if not shutil.which("qs"):
        print("Quickshell (qs) is not installed: the companion needs it.")
        return 1
    if options.cycle:
        report = Report("Companion: the overlay walks through every Jarvis state (v1.18)", "a desktop session",
                        should_see="the character change pose for each line below, with its bubble; a few seconds each")
        asyncio.run(cycle(report, options.character))
    elif options.panel:
        report = Report("Companion: the bar panel's pages (v1.18, D202)", "the Omarchy shell installed",
                        should_see="eight pictures: 0 Home (Yes/No and the Today block), 1 Speaking up, 2 Character, "
                                   "3 Voice, 4 Brain, 5 Phone, 6 Browser (D246), and 2-cursor (the keyboard cursor "
                                   "on Character)")
        asyncio.run(panel(report, options.out))
    elif options.measure:
        report = Report("Companion: memory and CPU (v1.18, companion.md §8)", "a desktop session",
                        should_see="each phase within its budget")
        asyncio.run(measure(report, options.character))
    else:
        report = Report("Companion: every character in every pose (v1.18)", "a desktop session",
                        should_see="four rows (Jarvis, Panda, Owl, Penguin) × 26 poses (acting and head-crash too)",
                        next_step="close the window when done (or use --out to save a picture)")
        gallery(report, options.out)
    report.print(options.json)
    return 0 if report.result != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
