"""The three videos' stories, each filmed on the sandbox desktop in real time. Each writes <work>/<scene>/:
master.mkv (30 fps, no sound), audio.wav and take.json (length and the waits to cut).

  desktop  the deck and the character on an Omarchy-style desktop: a greeting, the battery, GitHub on workspace 4,
           Files and a terminal, OpenCode doing a real task, the Coding agents page, a memory, a research report,
           the updater, closing everything
  phone    the real phone app in a phone frame: talk, approve, Chat, PC, Files
  bot      the character alone over a dimmed deck: hello, the mouse pose, a reminder, a Yes / No question
"""

import asyncio
import json
import shutil
import sqlite3
import subprocess
import time
from pathlib import Path

from usertests.videos import deck as fake
from usertests.videos.desk import Desk, lua_config, make_home

ROOT = Path(__file__).resolve().parents[2]
COMPANION_UI = ROOT / "ui" / "quickshell"
DEVTOOLS_PORT = 9361
PROMPT = (
    "Add unit tests for parse_duration in parser.py, in a new file test_parser.py using unittest, "
    "then run them with python -m unittest."
)
GITHUB = "https://github.com/lucifer046/JARVIS"


def browser() -> str:
    """The Chromium-family browser to film the deck and GitHub with."""
    return next((b for b in ("chromium", "google-chrome-stable", "google-chrome") if shutil.which(b)), "")


def character(work: Path, scene: Path, place: tuple[int, int], name: str, **snapshot_extra):
    """A FakeJarvis socket for the character (and the phone), its place file, and the companion's start command.
    `name` is the person's name (the phone's greeting)."""
    from usertests.companion import COMPANION, FakeJarvis, snapshot

    (scene / "place.json").write_text(json.dumps({"x": place[0], "y": place[1]}))
    bot = FakeJarvis(
        scene,
        snapshot(
            user_name=name,
            companion={**COMPANION, "size": "large", "fade_after_s": 900, "sleep_after_s": 900},
            **snapshot_extra,
        ),
    )
    command = (
        f"env JARVIS_SOCKET={bot.path} JARVIS_COMPANION_PLACE={scene / 'place.json'} "
        f"JARVIS_HOME={work / 'home'} qs -p {COMPANION_UI}"
    )
    return bot, command


def opencode_done(home: Path, since: float) -> bool:
    """True once OpenCode has finished its turn: its session database (in the sandbox home) holds an "idle" message
    written after `since` (epoch seconds). The database is OpenCode's own (v2.4); if it is missing or its layout
    changed, this stays False and the caller's time limit ends the wait."""
    db = home / ".local" / "share" / "opencode" / "opencode.db"
    if not db.exists():
        return False
    try:
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=1) as con:
            row = con.execute(
                "SELECT 1 FROM session_message WHERE type = 'idle' AND time_created >= ? LIMIT 1", (since * 1000,)
            ).fetchone()
        return row is not None
    except sqlite3.Error:  # busy, or a newer OpenCode with another layout
        return False


def fresh(work: Path, name: str) -> Path:
    """An empty folder for one scene."""
    folder = work / name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    return folder


# ---------- the desktop demo ----------


async def desktop(work: Path, info: dict) -> None:
    """Film the desktop demo (about 2 minutes 20 seconds once its waits are cut)."""
    import aiohttp

    scene = fresh(work, "desktop")
    name = info["_name"]
    desk = Desk(work)
    make_home(desk.home, name)
    app = desk.home / "Projects" / "demo-app"
    lua_config(scene / "hypr.lua", 1)
    server = fake.Deck(work, name)
    url = await server.start()
    bot, bot_cmd = character(work, scene, (1720, 900), name, version="0.1.42")
    await bot.start()
    show = fake.Show(info, desk, server, bot)
    chrome = browser()
    try:
        desk.start(scene / "hypr.lua", "desk.qml")
        # 1. the deck in its own window on workspace 1, the character over the desktop
        desk.exec(
            f"{chrome} --ozone-platform=wayland --user-data-dir={work / 'chrome-deck'} "
            f"--remote-debugging-port={DEVTOOLS_PORT} --no-first-run --no-default-browser-check "
            f"--password-store=basic --app='{url}'",
            "1",
        )
        desk.exec(bot_cmd)
        async with aiohttp.ClientSession() as http:
            ws, js = await fake.devtools(http, DEVTOOLS_PORT)
            await asyncio.sleep(4.0)  # the deck loads and its panels settle
            show.pub("day", **fake.DAY)
            await js(fake.CURSOR_JS)
            show.begin(scene / "master.mkv")

            # 2. a greeting and a quick one
            await asyncio.sleep(1.5)
            await show.speak("d0_j")
            await asyncio.sleep(0.8)
            await show.listen("d1_you")
            await asyncio.sleep(0.4)
            await show.speak("d1_j")
            show.done("d1_you", "d1_j", first=620)

            # 3. GitHub on workspace 4 (its loading is cut)
            await asyncio.sleep(1.0)
            await show.listen("d2_you")
            show.pub("state", state="working")
            show.pub("doing", kind="browser.open", text="open github.com on workspace 4")
            desk.go(4)
            desk.exec(
                f"{chrome} --ozone-platform=wayland --user-data-dir={work / 'chrome-gh'} --no-first-run "
                f"--no-default-browser-check --password-store=basic {GITHUB}",
                "4",
            )
            await asyncio.sleep(2.0)
            wait = show.now()
            await asyncio.sleep(3.0)
            show.cut(wait, show.now())
            show.clip("earcon_done")
            await show.speak("d2_j")
            show.done("d2_you", "d2_j", first=680)

            # 4. Files and a terminal side by side on workspace 2
            await asyncio.sleep(1.2)
            await show.listen("d3_you")
            show.pub("state", state="working")
            show.pub("doing", kind="app.open", text="open Files and a terminal")
            desk.go(2)
            await asyncio.sleep(0.3)
            desk.exec("nautilus --new-window", "2")
            await asyncio.sleep(0.6)
            desk.exec("foot", "2")
            await asyncio.sleep(1.6)
            show.clip("earcon_done")
            await show.speak("d3_j")
            show.done("d3_you", "d3_j", first=660)

            # 5. OpenCode on workspace 3, doing a real task (a free built-in model, no account); its work is cut
            await asyncio.sleep(1.2)
            await show.listen("d4_you")
            show.pub("state", state="working")
            show.pub("doing", kind="agent.start", text="start OpenCode in demo-app")
            desk.go(3)
            started = time.time()
            desk.exec(f"foot --working-directory={app} opencode --standalone --auto --prompt '{PROMPT}'", "3")
            # Jarvis says OpenCode is on it only once OpenCode shows the task and has started on it
            await asyncio.sleep(3.0)
            await show.speak("d4_j")
            show.done("d4_you", "d4_j", tier="claude", first=900)
            await asyncio.sleep(4.0)
            wait = show.now()
            # its work is cut, up to its real end: OpenCode's own "idle" (a quiet test file is not enough, it was
            # still running the tests and writing its answer when Jarvis said it had finished); at most 3 minutes
            for _ in range(180):
                await asyncio.sleep(1)
                if opencode_done(desk.home, started):
                    break
            show.cut(wait, show.now() - 1.5)  # keep its last moments, then its answer on screen
            await asyncio.sleep(3.0)
            ran = subprocess.run(
                ["python3", "-m", "unittest", "-q"], cwd=app, capture_output=True, text=True, timeout=60
            )
            passed = ran.returncode == 0 and "Ran 0 tests" not in ran.stderr
            fake.AGENTS[3].update(status="idle", state="is ready for the next task")
            fake.PROMPTS[0]["answer"] = "Added test_parser.py; the tests pass." if passed else "Added test_parser.py."
            show.clip("earcon_done")
            await show.speak("d4_done" if passed else "d4_fail")  # only says they pass when they do
            print(f"OpenCode's tests pass: {passed}")

            # 6. the coding agents on the deck
            await asyncio.sleep(1.0)
            await show.listen("d5_you")
            desk.go(1)
            await js("location.hash = '#/agents'")
            await asyncio.sleep(1.2)
            await show.speak("d5_j")
            show.done("d5_you", "d5_j", tier="claude", first=820)

            # 7. a memory, by voice: it shows on the Memory page with the things learned from you
            await asyncio.sleep(1.0)
            await show.listen("d8_you")
            fake.MEMORIES["active"].insert(0, fake.NEW_MEMORY)
            await js("location.hash = '#/memory'")
            await asyncio.sleep(0.8)
            await show.speak("d8_j")
            show.done("d8_you", "d8_j", tier="claude", first=760)

            # 8. a research report: asked by voice, announced when ready, opened on the Research page
            await asyncio.sleep(1.0)
            await show.listen("d9_you")
            await js("location.hash = '#/research'")
            await asyncio.sleep(0.8)
            await show.speak("d9_j")
            show.done("d9_you", "d9_j", tier="claude", first=820)
            await asyncio.sleep(1.2)
            fake.REPORTS.insert(0, fake.NEW_REPORT)
            show.done("d9_you", "d9_done", tier="claude", first=820)  # a new turn: the page reloads its list
            show.clip("earcon_done")
            await fake.click(js, fake.NEW_REPORT["question"])
            await asyncio.sleep(0.5)
            await show.speak("d9_done")
            await asyncio.sleep(1.5)

            # 9. the updater: check, Install, Jarvis restarts (offline a moment), back on the new version
            await asyncio.sleep(0.6)
            await js("location.hash = '#/home'")
            await asyncio.sleep(1.2)
            await show.listen("d6_you")
            server.update = {
                "ok": True,
                "why": "",
                "behind": 6,
                "count": 6,
                "version": "0.1.42",
                "new_version": "0.1.43",
                "changes": ["Faster replies"],
                "checked": time.time(),
            }
            await fake.click(js, "Check for updates")
            await asyncio.sleep(1.2)
            await show.speak("d6_j")
            show.done("d6_you", "d6_j", first=700)
            await asyncio.sleep(0.6)
            await fake.click(js, "Install 0.1.43")
            await asyncio.sleep(0.4)
            await show.speak("d6_inst", then="")
            await server.stop()
            bot.server.close()
            for writer in list(bot.listeners):
                writer.close()
            bot.listeners.clear()
            await asyncio.sleep(4.5)
            show.rev += 1
            server.snap.update(version="0.1.43", state="idle", rev=show.rev)
            server.update = {"ok": True, "why": "", "behind": 0, "version": "0.1.43"}
            await server.start()
            bot.path.unlink(missing_ok=True)
            bot.snapshot.update(version="0.1.43", rev=show.rev)
            await bot.start()
            await asyncio.sleep(3.0)
            show.clip("earcon_done")
            await show.speak("d6_back")

            # 10. close every app, ask first, then the shutdown (shown, not done) and the end card
            await asyncio.sleep(1.2)
            await show.listen("d7_you")
            show.pub("confirm", token="t9", question=info["d7_q"]["text"], origin="voice")
            show.clip("earcon_question")
            await asyncio.sleep(0.3)
            await show.speak("d7_q", then="confirm")
            await asyncio.sleep(0.8)
            await show.listen("d7_yes")
            show.pub("confirm_done", token="t9", answer="yes")
            show.pub("state", state="working")
            show.pub("doing", kind="window.close", text="close 5 windows")
            for workspace in (4, 3, 2, 2):
                desk.go(workspace)
                await asyncio.sleep(0.7)
                desk.lua("hl.dsp.window.close()")
                await asyncio.sleep(0.7)
            desk.go(1)
            await asyncio.sleep(0.6)
            desk.lua("hl.dsp.window.close()")  # the deck last
            await asyncio.sleep(0.6)
            await show.speak("d7_j", then="")
            await asyncio.sleep(1.0)
            desk.curtain(1)
            await asyncio.sleep(2.0)
            desk.curtain(2)
            await asyncio.sleep(3.5)
            length = await show.end()
            await ws.close()
    finally:
        desk.stop()
        await server.stop()
    show.save(scene, length)


# ---------- the phone app ----------


class PhoneJarvis:
    """Made-up answers for every command the phone app asks (wraps a FakeJarvis's own answer())."""

    ROWS = {
        "Documents": [("Design Team notes.md", 2400), ("Budget 2027.ods", 18300), ("Trip to Goa.pdf", 412000)],
        "Downloads": [("setup-guide.pdf", 980000), ("Screenshot 2026-12-03 18-40.png", 220000)],
        "Pictures": [("Jarvis", 0), ("Wallpapers", 0)],
        "Projects": [("demo-app", 0), ("site", 0), ("shop-api", 0)],
    }

    @classmethod
    def answer(cls, original, cmd: str, args: dict, name: str):
        """The phone's commands; anything else as the companion's fake answers it (`name`: the person's)."""
        now = fake.NOW
        known = {
            "history": lambda: fake.history(name)[-12:],
            "inbox": lambda: [
                {"id": 1, "at": now - 900, "kind": "reminder", "title": "Design Team review at 4"},
                {"id": 2, "at": now - 300, "kind": "agent", "title": "OpenCode finished in demo-app"},
            ],
            "modes": lambda: {"study_until": 0, "focus_until": 0},
            "quick_state": lambda: {"speaker_muted": False, "mic_muted": False, "playing": True},
            "pc_status": lambda: {
                "battery": 84,
                "charging": False,
                "cpu": 14,
                "heat": 52,
                "memory": 41,
                "playing": "Lo-fi beats",
                "tasks": 1,
                "level": "task",
                "day": fake.DAY,
            },
            "agents": lambda: {"agents": fake.AGENTS, "prompts": fake.PROMPTS},
        }
        if cmd in known:
            return known[cmd]()
        if cmd == "files":
            folder = args.get("folder", "")
            if not folder:
                return {"folders": sorted(cls.ROWS)}
            return [
                {"name": n, "dir": size == 0, "size": size, "modified": round(now - 3600 * (i + 1))}
                for i, (n, size) in enumerate(cls.ROWS.get(folder, []))
            ]
        return original(cmd, args)


async def phone(work: Path, info: dict, app_binary: Path) -> None:
    """Film the phone video (about 42 s)."""
    scene = fresh(work, "phone")
    name = info["_name"]
    desk = Desk(work)
    make_home(desk.home, name)
    # the place and size phone.qml draws the bezel around; no border, rounding or shadow, or they show at its edge
    rule = (
        'hl.window_rule({ match = { class = "^(local.jarvis.jarvis_phone)$" }, float = true, size = "392 790", '
        'move = "960 70", border_size = 0, rounding = 0, no_shadow = true })'
    )
    lua_config(scene / "hypr.lua", 1.2, rules=rule)
    bot, _ = character(work, scene, (0, 0), name, version="0.1.43")
    original = bot.answer
    bot.answer = lambda cmd, args: PhoneJarvis.answer(original, cmd, args, name)
    await bot.start()
    show = fake.Show(info, desk, None, bot)

    def caption(text: str) -> None:
        (work / "caption").write_text(text)

    caption("The real Jarvis phone app, talking to a made-up PC.")
    try:
        desk.start(scene / "hypr.lua", "phone.qml")
        desk.exec(f"env JARVIS_SOCKET={bot.path} {app_binary}", "1")
        await asyncio.sleep(6.0)
        show.begin(scene / "master.mkv")
        await asyncio.sleep(3.5)  # 1. home
        caption("Hold the talk knob and speak: the Jarvis on your PC hears you and answers out loud.")
        await asyncio.sleep(1.2)
        await show.listen("p1_you")  # 2. talk
        await asyncio.sleep(0.5)
        show.clip("earcon_done")
        await show.speak("p1_j")
        show.done("p1_you", "p1_j", first=640)
        await asyncio.sleep(1.2)  # 3. a question the phone approves
        caption("Anything risky waits for your yes, and you can give it from the phone.")
        await asyncio.sleep(0.8)
        await show.listen("p2_you")
        show.pub("confirm", token="q1", question=info["p2_q"]["text"], origin="remote:demo-phone")
        show.clip("earcon_question")
        await asyncio.sleep(0.3)
        await show.speak("p2_q", then="confirm")
        await asyncio.sleep(2.2)
        show.pub("confirm_done", token="q1", answer="yes")
        show.pub("state", state="working")
        await asyncio.sleep(0.6)
        show.clip("earcon_done")
        await show.speak("p2_j")
        show.done("p2_you", "p2_j", first=700)
        for page, words, seconds in (  # 4. the tabs (the demo build's demo_go event switches them)
            ("chat", "Chat: every request and every reply, spoken or typed.", 4.5),
            ("pc", "PC: battery, processor and memory, what's playing, and a screenshot whenever you want.", 5.0),
            ("files", "Files: your PC's folders, to browse and download from anywhere.", 4.5),
            ("home", "At home over Wi-Fi, anywhere else through Tailscale. Never the open internet.", 5.0),
        ):
            await asyncio.sleep(1.0 if page == "chat" else 0)
            caption(words)
            bot.publish("demo_go", page=page)
            await asyncio.sleep(seconds)
        length = await show.end()
    finally:
        desk.stop()
    show.save(scene, length)


# ---------- the hover bot ----------


async def bot(work: Path, info: dict) -> None:
    """Film the character alone (about 35 s), 3x larger, over a dimmed frame of the deck when the desktop demo
    has been filmed (else over the grid). The backdrop is its first second, before that
    video's own character says anything."""
    scene = fresh(work, "bot")
    desk = Desk(work)
    make_home(desk.home, info["_name"])
    backdrop = scene / "backdrop.jpg"
    master = work / "desktop" / "master.mkv"
    if master.exists():
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-y", "-ss", "1", "-i", str(master), "-frames:v", "1", str(backdrop)],
            check=False,
            timeout=60,
        )
    lua_config(scene / "hypr.lua", 3, gaps_top=12)
    fake_bot, bot_cmd = character(work, scene, (380, 205), info["_name"])
    await fake_bot.start()
    show = fake.Show(info, desk, None, fake_bot)
    try:
        desk.start(
            scene / "hypr.lua",
            "desk.qml",
            {"DEMO_BAR": "0", "DEMO_BACKDROP": str(backdrop) if backdrop.exists() else ""},
        )
        desk.exec(bot_cmd)
        await asyncio.sleep(3.0)
        show.begin(scene / "master.mkv")
        show.pub("state", state="starting")
        await asyncio.sleep(1.4)
        show.pub("state", state="idle")
        await asyncio.sleep(0.6)
        await show.speak("b0_j")
        # 1. a browser and a click with the mouse pose
        await asyncio.sleep(1.6)
        await show.listen("b1_you")
        await asyncio.sleep(0.7)
        show.pub("doing", kind="browser.open", text="open youtube.com")
        show.pub("state", state="working")
        await asyncio.sleep(1.0)
        show.pub("doing", kind="mouse.click", text="click Play")
        await asyncio.sleep(0.8)
        show.clip("earcon_done")
        await asyncio.sleep(0.2)
        await show.speak("b1_j")
        show.pub("doing", kind="", text="")
        # 2. a reminder
        await asyncio.sleep(1.6)
        await show.listen("b2_you")
        await asyncio.sleep(0.8)
        show.clip("earcon_done")
        await asyncio.sleep(0.2)
        await show.speak("b2_j")
        # 3. a Yes / No question, answered by voice
        await asyncio.sleep(1.6)
        await show.listen("b3_you")
        await asyncio.sleep(0.6)
        show.clip("earcon_question")
        await asyncio.sleep(0.2)
        await show.speak("b3_q", then="confirm")
        show.pub("confirm", token="t1", question=info["b3_q"]["text"])
        await asyncio.sleep(1.8)
        await show.listen("b3_yes")
        show.pub("confirm_done", token="t1", answer="yes")
        show.pub("state", state="working")
        show.pub("doing", kind="window.close", text="close 6 windows")
        await asyncio.sleep(0.8)
        show.clip("earcon_done")
        await asyncio.sleep(0.2)
        await show.speak("b3_j")
        show.pub("doing", kind="", text="")
        await asyncio.sleep(2.5)
        length = await show.end()
    finally:
        desk.stop()
    show.save(scene, length)
