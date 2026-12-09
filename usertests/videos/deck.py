"""The fake daemon side of the videos, and the live run that films them.

The deck (ui/web) is served by the real WebUI server (jarvis/ipc/web.py) and the character and the phone by
usertests/companion.py's FakeJarvis socket; both get made-up data and the daemon's real events (state, partial,
heard, caption, level, confirm …), so they react exactly as they do live. The web server runs with JARVIS_HOME and
XDG_RUNTIME_DIR in the work folder, so its token and port files never touch the running Jarvis.

Show is one recording: it publishes events to the deck and the character, logs when each voice clip starts, marks
waits to cut, and streams the sandbox screen into ffmpeg 30 times a second (no frame files).
"""

import asyncio
import json
import os
import subprocess
import threading
import time
from pathlib import Path

NOW = time.time()
FPS = 30
DAY = {
    "date": time.strftime("%Y-%m-%d"),
    "work_s": 9300,
    "study_s": 5400,
    "other_s": 3600,
    "limit_s": 14400,
    "enabled": True,
    "on": True,
    "reached": False,
    "snoozes_left": 2,
    "week": [
        {"date": "", "day": d, "work_s": w, "study_s": s, "other_s": 1800}
        for d, w, s in [
            ("Wed", 12600, 3600),
            ("Thu", 10800, 5400),
            ("Fri", 14400, 1800),
            ("Sat", 3600, 7200),
            ("Sun", 1800, 9000),
            ("Mon", 13500, 4500),
            ("Tue", 9300, 5400),
        ]
    ],
}
# the Coding agents page: made-up jobs (the owner's choice: no real agent accounts in a public video)
AGENTS = [
    {
        "key": "claude-1",
        "kind": "Claude Code",
        "label": "Claude Code in jarvis",
        "status": "working",
        "state": "is working",
        "folder": "~/Projects/jarvis",
        "title": "Dark mode for the phone app",
        "waiting_for": "",
        "own": True,
    },
    {
        "key": "agy-1",
        "kind": "Antigravity",
        "label": "Antigravity in shop-api",
        "status": "blocked",
        "state": "is waiting for you",
        "folder": "~/Projects/shop-api",
        "title": "Database migration",
        "waiting_for": "Allow: npm run migrate",
        "own": False,
    },
    {
        "key": "codex-1",
        "kind": "Codex",
        "label": "Codex in site",
        "status": "idle",
        "state": "is ready for the next task",
        "folder": "~/Projects/site",
        "title": "Menu fixed on phones",
        "waiting_for": "",
        "own": True,
    },
    {
        "key": "oc-1",
        "kind": "OpenCode",
        "label": "OpenCode in demo-app",
        "status": "working",
        "state": "is working",
        "folder": "~/Projects/demo-app",
        "title": "Unit tests for parse_duration",
        "waiting_for": "",
        "own": True,
    },
]
PROMPTS = [
    {"at": "21:40", "agent": "OpenCode", "text": "Add tests for the parser in demo app", "answer": ""},
    {
        "at": "20:55",
        "agent": "Codex",
        "text": "Fix the menu on phones",
        "answer": "Done: the menu button shows under 1000 px.",
    },
    {"at": "20:12", "agent": "Claude Code", "text": "Add a dark mode to the phone app settings", "answer": ""},
]

DAY_S = 86400
# the Memory page: things you asked Jarvis to remember, learned shortcuts, corrected names (all made up)
MEMORIES = {
    "active": [
        {"id": 3, "type": "preference", "text": "Likes short spoken replies", "created": NOW - 9 * DAY_S},
        {"id": 2, "type": "fact", "text": "Rekha Verma leads the Design Team", "created": NOW - 6 * DAY_S},
        {"id": 1, "type": "fact", "text": "The demo-app project is in ~/Projects", "created": NOW - 2 * DAY_S},
    ],
    "past": [{"id": 0, "type": "event", "text": "IIKT quiz on Monday", "created": NOW - 12 * DAY_S}],
    "replaced": [{"id": -1, "type": "fact", "text": "Rekha leads the Tech Wing", "created": NOW - 20 * DAY_S}],
}
# the one the desktop demo adds by voice ("remember that …")
NEW_MEMORY = {"id": 4, "type": "event", "text": "Design Team review moved to Thursday at 4", "created": NOW,
              "valid_until": NOW + 2 * DAY_S}
LEARNED = [
    {"sentence": "open my notes", "kind": "app.open", "args": {"name": "obsidian"}, "learned": True, "blocked": False,
     "hits": 3, "needed": 3, "uses": 14, "last_at": NOW - 3600},
    {"sentence": "make it quieter", "kind": "volume.set", "args": {"level": "-10"}, "learned": True, "blocked": False,
     "hits": 3, "needed": 3, "uses": 9, "last_at": NOW - 7200},
    {"sentence": "focus music please", "kind": "media.play", "args": {"query": "focus"}, "learned": False,
     "blocked": False, "hits": 2, "needed": 3, "uses": 0, "last_at": 0},
]
CORRECTIONS = [{"at": NOW - 5 * DAY_S, "heard": "Reka", "meant": "Rekha", "origin": "voice"}]
# the Research page: earlier reports, and the one the demo asks for (made-up products and sites)
REPORTS = [
    {"name": "quiet-keyboard.md", "question": "a quiet mechanical keyboard", "at": NOW - 2 * DAY_S, "pages": 9,
     "seconds": 71},
    {"name": "learn-rust.md", "question": "the best way to learn Rust", "at": NOW - 5 * DAY_S, "pages": 14,
     "seconds": 103},
]
NEW_REPORT = {"name": "budget-earbuds.md", "question": "the best budget wireless earbuds", "at": NOW, "pages": 12,
              "seconds": 94}
REPORT_TEXT = {
    "budget-earbuds.md": """# The best budget wireless earbuds
Three picks under 50 dollars, from 12 review pages.
## Picks
- Aurora Buds Lite: the best sound for the money, 28 hours with the case.
- Pulse Air 2: the best for calls, two microphones in each bud.
- Nimbus One: the lightest, and water resistant for workouts.
## What to look for
- At least 24 hours of battery with the case.
- Bluetooth 5.3 or newer, for a steady connection.
## Sources
- [1] Budget earbuds, tested - https://reviews.example.com/budget-earbuds
- [2] How to choose earbuds - https://audio.example.org/guide""",
    "quiet-keyboard.md": "# A quiet mechanical keyboard\nSilent linear switches and a foam-filled case.",
    "learn-rust.md": "# The best way to learn Rust\nThe free book first, then small projects.",
}

# ---------- made-up history ----------


def turn(at: float, text: str, reply: str, tier: str = "rule", first: float = 700) -> dict:
    """One finished turn, shaped like the daemon's history entries."""
    return {
        "id": str(int(at * 1000)),
        "at": at,
        "origin": "voice",
        "kind": "voice",
        "text": text,
        "tier": tier,
        "action": "",
        "reply": reply,
        "engine": "both",
        "confidence": 0.9,
        "repaired": [],
        "tools": None,
        "actions": [],
        "status": "done",
        "ms": {"heard": 420.0, "decided": 450.0, "first_words": first, "total": first + 1800},
    }


def history(name: str) -> list:
    """Today's earlier turns (made up; `name` in the greeting) and a few from yesterday, for the Overview's numbers
    and charts."""
    morning = time.mktime(time.strptime(time.strftime("%Y-%m-%d") + " 09:05", "%Y-%m-%d %H:%M"))
    said = [
        ("good morning", f"Good morning, {name}. Three things on today's list.", "claude", 980),
        ("what's on my calendar", "Design Team review at 4, and a call with Rekha at 6.", "claude", 1120),
        ("volume 30", "Volume 30.", "rule", 610),
        ("open chrome in work profile", "Chrome is open in Work.", "rule", 700),
        ("switch to workspace 2", "Workspace 2.", "rule", 560),
        ("play some focus music", "Playing focus music.", "rule", 690),
        ("how long have I worked today", "Two hours and ten minutes of work so far.", "rule", 640),
        ("summarise this page", "It's a guide to setting up Tailscale on Arch, in five steps.", "claude", 1340),
        ("brightness 60", "Brightness 60.", "rule", 590),
        ("remind me to drink water at 3", "I'll remind you at 3.", "rule", 720),
        ("check my WhatsApp", "Two messages need you in Tech Wing.", "claude", 1210),
        ("open Files", "Files is open.", "rule", 600),
        ("what's the weather", "Clear, 24 degrees, cooler after sunset.", "claude", 1050),
    ]
    span = max(3600.0, NOW - 900 - morning)
    today = [turn(morning + span * i / len(said), *row) for i, row in enumerate(said)]
    return [turn(morning - 86400 + 3600 * i, "volume 40", "Volume 40.", first=900 + 40 * i) for i in range(6)] + today


def audit() -> list:
    """Today's gate entries (made up)."""
    kinds = [
        "app.open",
        "volume.set",
        "workspace.switch",
        "media.play",
        "brightness.set",
        "reminder.add",
        "browser.open",
    ]
    return [
        {
            "at": NOW - 3000 + 300 * i,
            "kind": k,
            "origin": "rule",
            "decision": "RAN",
            "reason": "ok",
            "result": "done",
            "args": [],
        }
        for i, k in enumerate(kinds)
    ]


# ---------- the deck's server ----------


class Deck:
    """The real WebUI server with made-up answers, a snapshot that follows the state, and the updater's states."""

    def __init__(self, work: Path, name: str):
        """Point the server's files at the work folder, then build the bus and the answers (`name`: the person's)."""
        os.environ["JARVIS_HOME"] = str(work / "home")
        os.environ["XDG_RUNTIME_DIR"] = str(work / "run")
        (work / "run").mkdir(mode=0o700, exist_ok=True)
        from jarvis.core.events import Bus
        from jarvis.ipc import web

        self.web, self.bus, self.port, self.server = web, Bus(), 0, None
        self.turns, self.audit = history(name), audit()
        self.update = {"ok": True, "why": "", "behind": 0, "version": "0.1.42"}
        self.snap = {
            "rev": 1,
            "state": "idle",
            "reason": "ready",
            "facts": {"running": True},
            "muted": False,
            "standby": False,
            "dictating": False,
            "camera": False,
            "hands_free": False,
            "hands_free_output": "",
            "voice_enrolled": True,
            "safety_level": "task",
            "assistant_name": "Jarvis",
            "questions": [],
            "user_name": name,
            "voice": "M1",
            "version": "0.1.42",
            "answering": None,
            "companion": {"character": "jarvis"},
            "uptime_s": 15300.0,
            "listeners": 1,
            "update_waiting": False,
        }

    def handlers(self) -> dict:
        """name -> async handler(args, origin) for every command the filmed pages ask."""
        answers = {
            "history": lambda a: self.turns[-int(a.get("count", 50)) :],
            "audit": lambda a: self.audit[-int(a.get("count", 30)) :],
            "day": lambda a: DAY,
            "updates": lambda a: {"status": self.update, "runs": []},
            "update_install": lambda a: {"status": "done", "message": "Installing 0.1.43: Jarvis restarts by itself"},
            "settings_schema": lambda a: [],
            "agents": lambda a: {"agents": AGENTS, "prompts": PROMPTS},
            "memories": lambda a: MEMORIES,
            "learned": lambda a: LEARNED,
            "corrections": lambda a: CORRECTIONS,
            "research_list": lambda a: REPORTS,
            "research_get": lambda a: REPORT_TEXT.get(a.get("name", ""), ""),
            "restart": lambda a: "ok",
        }

        def wrap(fn):
            async def handler(args, origin):
                return fn(args)

            return handler

        return {name: wrap(fn) for name, fn in answers.items()}

    async def start(self) -> str:
        """Serve (on the same port again after a restart); returns the deck's login address."""
        self.server = self.web.WebUI(self.handlers(), self.bus, lambda: dict(self.snap), self.port)
        self.port = await self.server.start()
        return f"http://127.0.0.1:{self.port}/#token={self.web.ui_token()}"

    async def stop(self) -> None:
        """Stop serving (the page shows Jarvis offline and keeps retrying)."""
        if self.server:
            await self.server.stop()

    def publish(self, name: str, data: dict) -> None:
        """One event to the page; the snapshot and the history keep up."""
        if name == "state":
            self.snap.update(rev=data["rev"], state=data["state"])
        if name == "turn_done":
            self.turns.append(data)
        self.bus.publish(name, **data)


# ---------- the deck window: DevTools and a drawn cursor ----------

CURSOR_JS = """(() => {
  if (window.__cur) return 'ok';
  const c = document.createElement('div');
  c.style.cssText = 'position:fixed;z-index:2147483647;left:1500px;top:900px;width:26px;height:26px;'
    + 'pointer-events:none;'
    + 'transition:left .9s cubic-bezier(.2,.8,.2,1),top .9s cubic-bezier(.2,.8,.2,1),transform .15s';
  c.innerHTML = '<svg viewBox="0 0 24 24" width="26" height="26"><path d="M3 2 L3 19 L8 14.5 L11.5 22 L14.5 20.6 '
    + 'L11 13.3 L17.5 13.3 Z" fill="#ffffff" stroke="#05070a" stroke-width="1.4"/></svg>';
  document.body.appendChild(c); window.__cur = c; return 'ok';
})()"""


async def devtools(http, port: int):
    """The deck window's DevTools connection; returns (socket, js) where js(expression) evaluates in the page."""
    for _ in range(80):
        try:
            targets = await (await http.get(f"http://127.0.0.1:{port}/json")).json()
            page = next(t for t in targets if t["type"] == "page" and "127.0.0.1" in t["url"])
            break
        except Exception:  # Chrome is still starting
            await asyncio.sleep(0.25)
    ws = await http.ws_connect(page["webSocketDebuggerUrl"], max_msg_size=0)
    counter = iter(range(1, 10**9))

    async def js(expression: str):
        i = next(counter)
        await ws.send_json(
            {
                "id": i,
                "method": "Runtime.evaluate",
                "params": {"expression": expression, "awaitPromise": True, "returnByValue": True},
            }
        )
        async for message in ws:
            data = json.loads(message.data)
            if data.get("id") == i:
                return (data.get("result") or {}).get("result", {}).get("value")

    return ws, js


async def click(js, words: str) -> None:
    """Move the drawn cursor to the visible button whose text has `words`, then click it, as a person would."""
    find = (f"[...document.querySelectorAll('button')]"
            f".find(b => b.offsetParent && b.textContent.includes({json.dumps(words)}))")
    await js(CURSOR_JS)
    await js(f"""(() => {{ const b = {find}; if (!b) return false; const r = b.getBoundingClientRect();
      window.__cur.style.left = (r.left + r.width / 2) + 'px'; window.__cur.style.top = (r.top + r.height / 2) + 'px';
      return true; }})()""")
    await asyncio.sleep(1.1)
    await js(f"""(() => {{ window.__cur.style.transform = 'scale(.8)';
      setTimeout(() => window.__cur.style.transform = '', 160); const b = {find}; b && b.click(); }})()""")


# ---------- one recording ----------


class Show:
    """The live run: events to the deck and the character, voice clips logged, the screen streamed into ffmpeg."""

    def __init__(self, info: dict, desk, deck: Deck | None, bot):
        """`info`: the rendered lines; `deck` and `bot` may be None (a scene without them)."""
        self.info, self.desk, self.deck, self.bot = info, desk, deck, bot
        self.t0, self.rev, self.frames = 0.0, 1, 0
        self.clips, self.cuts = [], []
        self.stop_grab, self.grabber = threading.Event(), None

    def now(self) -> float:
        """Seconds since the recording started."""
        return time.time() - self.t0

    def begin(self, master: Path) -> None:
        """Start the clock and the grabber, which writes `master` (a 30 fps video, no sound)."""
        self.t0 = time.time()
        self.grabber = threading.Thread(target=self._grab, args=(master,))
        self.grabber.start()

    def _grab(self, master: Path) -> None:
        """Frame k is the screen at k/30 s: a late grab is written twice, so the master's timing stays exact."""
        encoder = subprocess.Popen(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "image2pipe",
                "-c:v",
                "ppm",
                "-framerate",
                str(FPS),
                "-i",
                "-",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "14",
                "-pix_fmt",
                "yuv420p",
                str(master),
            ],
            stdin=subprocess.PIPE,
        )
        k = 0
        while not self.stop_grab.is_set():
            shot = self.desk.grab()
            if not shot:
                continue
            while k <= (time.time() - self.t0) * FPS:
                encoder.stdin.write(shot)
                k += 1
            time.sleep(max(0.0, self.t0 + k / FPS - time.time()))
        self.frames = k
        encoder.stdin.close()
        encoder.wait()

    async def end(self) -> float:
        """Stop filming (waits for the master to be written); returns the length in seconds."""
        length = self.now()
        self.stop_grab.set()
        await asyncio.get_running_loop().run_in_executor(None, self.grabber.join)
        return length

    def pub(self, ev: str, **data) -> None:
        """One daemon event to the deck and the character (state events get the next revision)."""
        if ev == "state":
            self.rev += 1
            data = {"rev": self.rev, "reason": "", **data}
        if self.deck:
            self.deck.publish(ev, data)
        if self.bot:
            self.bot.publish(ev, **data)

    def clip(self, key: str) -> None:
        """A voice clip or earcon starts now."""
        self.clips.append((self.now(), key))

    def cut(self, start: float, end: float) -> None:
        """Leave [start, end) out of the video: a wait nobody needs to watch."""
        if end - start > 0.2:
            self.cuts.append((start, end))

    async def listen(self, key: str) -> None:
        """You talk: the mic opens, your words appear as you say them, the mic closes, Jarvis thinks."""
        line = self.info[key]
        self.pub("state", state="listening")
        self.clip("earcon_listen")
        await asyncio.sleep(0.35)
        start = time.time()
        self.clip(key)
        words = line["text"].split()
        for i in range(1, len(words) + 1):  # the live words, as fast as they are said
            await asyncio.sleep(max(0.0, start + line["dur"] * (i / len(words)) * 0.92 - time.time()))
            self.pub("partial", text=" ".join(words[:i]))
        await asyncio.sleep(max(0.0, start + line["dur"] - time.time()) + 0.1)
        self.clip("earcon_stop")
        await asyncio.sleep(0.15)
        self.pub("heard", text=line["text"])
        self.pub("state", state="thinking")

    async def speak(self, key: str, then: str = "idle") -> None:
        """Jarvis says a line: its caption, the speaking state, the loudness every frame; then the state `then`."""
        line = self.info[key]
        self.pub("caption", text=line["text"], part=0)
        self.pub("state", state="speaking")
        self.clip(key)
        start = time.time()
        for i, value in enumerate(line["env"]):
            await asyncio.sleep(max(0.0, start + i / FPS - time.time()))
            self.pub("level", value=value)
        await asyncio.sleep(max(0.0, start + line["dur"] - time.time()))
        self.pub("level", value=0)
        if then:
            self.pub("state", state=then)

    def done(self, you: str, reply: str, tier: str = "rule", first: float = 700) -> None:
        """A finished turn for the history (the deck's numbers, the phone's chat)."""
        self.pub("turn_done", **turn(time.time(), self.info[you]["text"], self.info[reply]["text"], tier, first))

    def save(self, folder: Path, length: float) -> None:
        """Keep what encode.py needs beside the master: the length and the cuts, and the soundtrack."""
        from usertests.videos import voices

        (folder / "take.json").write_text(json.dumps({"length": length, "frames": self.frames, "cuts": self.cuts}))
        voices.mix(folder.parent, self.clips, length, folder / "audio.wav")
