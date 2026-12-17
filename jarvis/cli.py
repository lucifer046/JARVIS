"""All Jarvis commands. Run them with:  python run.py <command>

  (no command)  start Jarvis (the daemon) — handled by main.py
  version       print the version
  paths         show where Jarvis keeps your data
  doctor        check this machine and the data folder, and say how to fix problems (jarvis/firstrun.py)
  first-run     the setup wizard after install.sh: keys, microphone, your name, then start (v1.29; --full: all, D252)
  update        install the newest Jarvis from GitHub: update [--check | --rollback] (update.py, D238)
  uninstall     remove Jarvis and keep your data: uninstall [--dry-run] (uninstall.sh; asks you and your password)
  ui            open the web UI in your browser, already logged in (--print-url to just show the address)
  enrol         teach Jarvis your voice for hands-free (reads 6 sentences; --test shows your scores)
  replay        decide saved turns again with today's rules and learned shortcuts, and show what changed:
                replay [last | <how many> | all | <turn id>] [--run]   (--run asks the running Jarvis again)
  phone         phone access (v1.28): phone pair | list | revoke <id> | on | off
  style         how Jarvis writes your WhatsApp replies (D298): style show | learn | import <chat.txt> [--me NAME]
                | forget   (learn: read your groups back once more, D299)
  ctl           control the running Jarvis: ctl status | watch | ask <text> | say <text> | talk [start|stop]
                | cancel | set <key> <value> | do <kind> name=value … | yes | no | undo | level [ask|task|free]
                | actions | audit [count] | handsfree [on|off] | shutdown | help
"""

import argparse
import json
import os
import time
from pathlib import Path

from jarvis import __version__
from jarvis.core import config, log, paths, platform

# doctor moved to firstrun.py (v1.29, size limit); kept importable from here for the usertests and tests
from jarvis.firstrun import BAD, OK, WARN, cmd_doctor, cmd_first_run, doctor_checks  # noqa: F401
from jarvis.ipc import socket as ipc


def main(argv: list[str] | None = None) -> int:
    """Parse `python run.py <command> …` and run it. Returns the exit code."""
    parser = argparse.ArgumentParser(prog="jarvis", description="Jarvis voice assistant")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("version", help="print the version")
    sub.add_parser("paths", help="show where Jarvis keeps your data")
    sub.add_parser("doctor", help="check the machine and the data folder")
    first = sub.add_parser("first-run", help="the setup wizard: keys, microphone, your name, then start")
    first.add_argument("--full", action="store_true", help="ask about everything: also the voice and safety level")
    upd = sub.add_parser("update", help="install the newest Jarvis from GitHub (or --check, --rollback)")
    upd.add_argument("--check", action="store_true", help="only say whether there is an update")
    upd.add_argument("--rollback", action="store_true", help="go back to the version before the last update")
    gone = sub.add_parser("uninstall", help="remove Jarvis, keep your data (asks you, then your password; v1.40)")
    gone.add_argument("--dry-run", action="store_true", help="show what it would remove, change nothing")
    ui = sub.add_parser("ui", help="open the web UI in your browser")
    ui.add_argument("--print-url", action="store_true", help="print the address instead of opening it")
    enrol = sub.add_parser("enrol", help="teach Jarvis your voice (hands-free speaker check)")
    enrol.add_argument("--test", action="store_true", help="say a few things and see how sure the check is")
    replay = sub.add_parser("replay", help="decide saved turns again and show what changed")
    replay.add_argument("which", nargs="?", default="last", help="last | how many | all | a turn id")
    replay.add_argument("--run", action="store_true", help="send the turn to the running Jarvis again (one turn only)")
    share = sub.add_parser("share", help="screen-share setup: the portal picker helper and the last trace (v1.21)")
    share.add_argument("what", choices=["status", "setup", "remove", "trace"],
                       help="status | setup (asks first) | remove | trace (the last attempt, step by step)")
    sub.add_parser("restart", help="restart the running Jarvis so it uses updated code (F54)")
    phone = sub.add_parser("phone", help="pair, list or remove phones; phone access on or off (v1.28)")
    phone.add_argument("what", choices=["pair", "list", "revoke", "on", "off"], help="pair | list | revoke | on | off")
    phone.add_argument("id", nargs="?", default="", help="the phone to remove (revoke), from `phone list`")
    style = sub.add_parser("style", help="your WhatsApp writing style: show it, learn it, import a chat, forget")
    style.add_argument("what", choices=["show", "learn", "import", "forget"],
                       help="show | learn (read your groups back) | import <chat.txt> | forget")
    style.add_argument("file", nargs="?", default="", help="a chat exported from WhatsApp (import)")
    style.add_argument("--me", default="", help="your name as the export shows it (import)")
    ctl = sub.add_parser("ctl", help="control the running Jarvis (ctl help for the list)")
    ctl.add_argument("cmd", help="status | watch | ask | talk | cancel | set | shutdown | help | ping")
    ctl.add_argument("rest", nargs="*", help="words for the command, e.g. ctl ask open chrome")
    args = parser.parse_args(argv)

    if args.command == "version":
        print(f"jarvis {__version__}")
        return 0
    if args.command == "uninstall":
        return cmd_uninstall(args.dry_run)
    start()
    if args.command == "paths":
        return cmd_paths()
    if args.command == "ctl":
        return cmd_ctl(args.cmd, args.rest)
    if args.command == "ui":
        return cmd_ui(args.print_url)
    if args.command == "replay":
        return cmd_replay(args.which, args.run)
    if args.command == "enrol":
        return cmd_enrol(args.test)
    if args.command == "first-run":
        return cmd_first_run(full=args.full)
    if args.command == "update":
        return cmd_update(args.check, args.rollback)
    if args.command == "share":
        return cmd_share(args.what)
    if args.command == "restart":
        return cmd_restart()
    if args.command == "phone":
        return cmd_phone(args.what, args.id)
    if args.command == "style":
        return cmd_style(args.what, args.file, args.me)
    return cmd_doctor()


def start() -> None:
    """First thing every command does: make sure ~/.jarvis exists, then set up logging."""
    created = paths.ensure()
    if config.write_default_file():
        created.append(paths.config_file())
    log.setup(level=str(config.get("log.level")), to_console=False)
    logger = log.get("cli")
    for path in created:
        logger.info("created %s", path)


def cmd_restart() -> int:
    """F54: restart Jarvis's systemd service (the only way it runs in the background), so new code is used.
    On a Mac (D305) there is no systemd: Jarvis is asked over its socket, stops, and the Jarvis app starts it again."""
    import subprocess

    if platform.system() == "macos":
        try:
            print(ipc.request("restart"))
            return 0
        except (ConnectionError, RuntimeError, TimeoutError) as error:
            print(f"Jarvis isn't running ({error}). Open Jarvis from ~/Applications.")
            return 1

    def systemctl(*words: str) -> subprocess.CompletedProcess:
        """One `systemctl --user` command, with a time limit."""
        # F199: longer than systemd's own stop limit (90 s), so a slow stop is never reported as a failed restart
        return subprocess.run(["systemctl", "--user", *words, "jarvis.service"], capture_output=True, text=True,
                              timeout=120)
    try:
        if systemctl("is-active").stdout.strip() != "active":
            print("Jarvis isn't running as a service. Start it with: python run.py")
            return 1
        done = systemctl("restart")
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"Couldn't restart Jarvis: {error}")
        return 1
    print("Jarvis restarted." if done.returncode == 0 else f"Couldn't restart Jarvis: {done.stderr.strip()}")
    return done.returncode


def cmd_paths() -> int:
    """Print where Jarvis keeps your data."""
    print(f"Jarvis data folder: {paths.home()}")
    for name in paths.FOLDERS:
        print(f"  {name:<8} {paths.folder(name)}")
    print(f"  {'sockets':<8} {paths.runtime_dir()}")
    return 0


def cmd_update(check: bool, back: bool) -> int:
    """D238: run update.py here, in this terminal (the same updater Jarvis starts after your yes)."""
    import subprocess

    from jarvis.actions import update

    command = [update.python(), str(update.ROOT / "update.py"), *(["--check"] if check else []),
               *(["--rollback"] if back else [])]
    return subprocess.run(command, cwd=update.ROOT, check=False).returncode


def cmd_uninstall(dry_run: bool) -> int:
    """v1.40 (D272): hand over to uninstall.sh in the project folder, which asks you to type "uninstall jarvis" and
    for your sudo password, and refuses to run inside Jarvis's service or without a terminal. It keeps ~/.jarvis.
    Replaces this process (exec), so the script's questions reach your terminal as they are."""
    script = Path(__file__).resolve().parents[1] / "uninstall.sh"
    if not script.exists():
        print(f"uninstall.sh is missing from {script.parent}")
        return 1
    os.execvp("bash", ["bash", str(script), *(["--dry-run"] if dry_run else [])])
    return 0  # not reached: exec replaced this process


def cmd_ui(print_only: bool) -> int:
    """Open the web UI logged in, as a Chrome app window (D101). The token rides in the #fragment, which
    browsers never send to servers."""
    import subprocess

    from jarvis.ipc import web  # loaded only here: the web server library is slow to import

    try:
        url = web.ui_url()
    except ConnectionError as error:
        print(f"error: {error}")
        return 1
    if print_only:
        print(url)
        return 0
    subprocess.Popen(web.open_command(url), stdout=subprocess.DEVNULL, stderr=web.ui_errors(),
                     start_new_session=True)  # Chrome keeps running after this command ends (errors: a Mac's log)
    print(f"Opening {url.split('#')[0]} …")
    return 0


ENROL_SENTENCES = [  # varied sounds, at a normal speaking pace (~4 s each)
    "Jarvis, what's the weather like this afternoon?",
    "The quick brown fox jumps over the lazy dog near the riverbank.",
    "Please open my calendar and remind me about the meeting at five.",
    "I usually work late on Thursdays, so keep the music low.",
    "Hey Jarvis, move this window to workspace three and turn the volume down.",
    "Numbers like forty two, seventeen and ninety nine are easy to say.",
]


def cmd_enrol(test: bool) -> int:
    """Record your voice: Enter starts, Enter stops, one sentence at a time. Only an average voice
    vector is kept (~/.jarvis/data/voice/owner.json, 0600); the recordings are never saved."""
    import asyncio

    from jarvis.audio import voiceprint
    from jarvis.audio.capture import Mic, health

    if not voiceprint.model_path().exists():
        print("The voice model is missing: run  python setup.py  (it downloads it, 40 MB).")
        return 1
    if test and not voiceprint.enrolled():
        print("Enrol first:  python run.py enrol")
        return 1

    async def record(prompt: str) -> bytes:
        """One recording between two presses of Enter."""
        loop, audio, mic = asyncio.get_running_loop(), bytearray(), Mic()
        await loop.run_in_executor(None, input, f"\n{prompt}\n  press Enter, read it, then press Enter again ")
        await loop.run_in_executor(None, mic.start, audio.extend, loop)
        print("  recording …", flush=True)
        await loop.run_in_executor(None, input)
        mic.stop()
        return bytes(audio)

    async def session() -> int:
        """Enrol (6 sentences) or test (3 free sentences)."""
        from jarvis.audio import devices

        try:  # F4: enrol through the same mic (and noise filter) hands-free will use, or the scores stay low
            print(f"Recording from: {devices.defaults()[1]}  (hands-free uses this same default microphone)")
        except RuntimeError:
            print("Recording from the default microphone (the sound system didn't say which).")
        if test:
            for n in range(3):
                pcm = await record(f"Test {n + 1}/3: say anything, e.g. 'Jarvis, what time is it?'")
                who, value = voiceprint.verdict(pcm)
                print(f"  score {value}  ->  {who}   (you >= {config.get('handsfree.voice_accept')}, "
                      f"someone else <= {config.get('handsfree.voice_reject')})")
            return 0
        recordings = []
        for n, sentence in enumerate(ENROL_SENTENCES, 1):
            while True:
                pcm = await record(f"{n}/{len(ENROL_SENTENCES)}: {sentence}")
                check = health(pcm)
                if len(pcm) / 32000 >= 1.5 and check["verdict"] == "ok":
                    recordings.append(pcm)
                    break
                print(f"  that didn't come through well ({check['verdict']}, {len(pcm) / 32000:.1f} s): again, please")
        summary = voiceprint.enrol(recordings)
        print(f"\nEnrolled: {summary['recordings']} recordings, {summary['seconds']} s of speech. How alike your "
              f"own recordings are: {summary['self_scores']}.\nTry it:  python run.py enrol --test")
        return 0

    return asyncio.run(session())


def cmd_share(what: str) -> int:
    """`share status|setup|remove|trace`: the screen-share picker helper (changes xdph.conf only after you say
    yes, with a backup) and the last share attempt's trace."""
    import json

    from jarvis.browser import share

    if what == "trace":
        file = paths.folder("logs") / "share-trace.json"
        if not file.exists():
            print("No share attempt yet.")
            return 0
        data = json.loads(file.read_text(encoding="utf-8"))
        print(f"Last share attempt: {data['at']}  ->  {data.get('result') or '(no result recorded)'}")
        for step in data["steps"]:
            print(f"  {step['t']:6.2f} s  {step['state']:<9} {step['note']}")
        history = paths.folder("logs") / "share-traces.jsonl"
        if history.exists():  # the pattern across attempts (logs/share-traces.jsonl keeps the last 20)
            print("\nRecent attempts:")
            for line in history.read_text(encoding="utf-8").splitlines()[-10:]:
                old = json.loads(line)
                print(f"  {old['at']}  {old.get('result', '')[:100]}")
        return 0
    if what == "status":
        print({"installed": "Jarvis's share picker is set.",
               "no-portal": "xdg-desktop-portal-hyprland isn't installed.",
               "not-installed": f"Not set. The portal uses: {share.configured_picker() or 'its default picker'}."}
              [share.picker_status()])
        for problem in share.precheck():
            print(f"  ! {problem}")
        return 0
    if what == "setup":
        print(f"This points the screen-share portal at Jarvis's helper:\n  {share.HELPER}\nin {share.xdph_file()} "
              "(backed up first; `python run.py share remove` puts it back). Manual sharing still shows your picker.")
        if input("Go ahead? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Nothing changed.")
            return 0
        print(share.setup())
    else:
        print(share.remove())
    print("Portal restarted." if share.restart_portal() else "Restart the portal (or log out and in) to apply it.")
    return 0


def cmd_replay(which: str, run: bool) -> int:
    """Re-decide saved voice/typed turns (nothing is done) and show which brain would answer now.

    Used after changing rules or after the fast path learned something: a turn whose decision changed
    is marked CHANGED. --run sends one turn's words to the running Jarvis, which really answers it.
    """
    from jarvis.brain import orchestrator
    from jarvis.services import history

    # 1. pick the turns (only things you said or typed: an action from `ctl do` has no sentence)
    turns = [t for t in history.read_jsonl("turns.jsonl") if t.get("text") and t.get("kind") in ("voice", "typed")]
    if which == "all":
        chosen = turns
    elif which == "last" or which.isdigit() and int(which) < 10_000:  # turn ids are millisecond times
        chosen = turns[-(1 if which == "last" else int(which)):]
    else:
        chosen = [t for t in turns if t.get("id") == which]
    if not chosen:
        print("no saved turns match (only spoken and typed turns can be replayed)")
        return 1
    # 2. --run: ask Jarvis again, for real
    if run:
        if len(chosen) != 1:
            print("--run replays one turn at a time")
            return 1
        return cmd_ctl("ask", [chosen[0]["text"]])
    # 3. decide each again; compare with what happened then
    changed = 0
    for turn in chosen:
        now = orchestrator.decide(turn["text"])
        then_said = f"{turn.get('tier')} {turn.get('action') or ''}".strip()
        now_said = f"{now.tier} {now.action}".strip() + (f" {json.dumps(now.args)}" if now.args else "")
        if now.tier == "agent" and turn.get("tier") in ("claude", "sonnet", "coding", "groq", "agent"):
            same = (now.action == "sonnet") == (turn.get("tier") == "sonnet")  # which model answered isn't a change
        else:
            same = (turn.get("tier"), turn.get("action") or "") == (now.tier, now.action)
        changed += not same
        stamp = time.strftime("%m-%d %H:%M", time.localtime(turn.get("at", 0)))
        print(f"{stamp}  {turn['text']!r}\n    then: {then_said}\n    now:  {now_said}{'' if same else '   CHANGED'}")
    print(f"\n{len(chosen)} turn(s), {changed} decided differently now")
    return 0


def ctl_args(cmd: str, rest: list[str]) -> dict:
    """Turn the words after `ctl <cmd>` into the command's arguments."""
    if cmd in ("ask", "say"):
        return {"text": " ".join(rest)}
    if cmd == "earcon":
        return {"name": rest[0] if rest else "done"}
    if cmd == "do":  # ctl do shell.run command="uptime"   /   ctl do jarvis.setting key=voice.speed value=1.2
        if not rest:
            raise SystemExit("usage: ctl do <kind> name=value …   (ctl actions lists the kinds)")
        return {"kind": rest[0], "args": dict(_pair(word) for word in rest[1:])}
    if cmd in ("yes", "no"):
        return {"token": rest[0]} if rest else {}
    if cmd == "level":
        return {"level": rest[0]} if rest else {}
    if cmd == "audit":
        return {"count": int(rest[0])} if rest else {}
    if cmd == "handsfree":  # ctl handsfree on | off   (nothing: say which)
        return {"on": rest[0].lower() in ("on", "true", "yes", "1")} if rest else {}
    if cmd == "talk":
        return {"action": rest[0] if rest else "toggle"}
    if cmd == "reader":  # ctl reader toggle: the reader key (D236) closes an open reader; plain ctl reader opens
        return {"toggle": True} if rest[:1] == ["toggle"] else {}
    if cmd == "set":
        if len(rest) != 2:
            raise SystemExit("usage: ctl set <key> <value>   e.g. ctl set voice.name F2")
        # F217: "ctl set key=worktime.study_words value=[…]" (the `ctl do` style) was refused as the unknown
        # setting 'key=worktime.study_words' (11-21 and 11-26); the names are dropped so both styles work
        key, raw = rest[0].removeprefix("key="), rest[1].removeprefix("value=")
        try:
            value = json.loads(raw)  # 1.2 -> number, true -> bool, otherwise text
        except json.JSONDecodeError:
            value = raw
        return {"key": key, "value": value}
    return {}


def _pair(word: str) -> tuple[str, object]:
    """name=value -> (name, value); the value is read as JSON when it can be (1.2, true), else as text."""
    if "=" not in word:
        raise SystemExit(f"expected name=value, got {word!r}")
    name, value = word.split("=", 1)
    try:
        return name, json.loads(value)
    except json.JSONDecodeError:
        return name, value


def cmd_style(what: str, file: str, me: str) -> int:
    """`python run.py style …` (D298): the style card Jarvis writes your WhatsApp replies from; teach it from a
    chat you exported (WhatsApp > a chat > Export chat > Without media); read your groups back through the running
    Jarvis (learn, D299); or forget every message it kept.
    Works on the files in ~/.jarvis directly: the running Jarvis reads them again for every reply."""
    from jarvis.services import whatsapp_learn

    if what == "forget":
        print(f"Forgot {whatsapp_learn.forget_mine()} of your messages (and the summary written from them) and "
              f"{whatsapp_learn.forget()} corrections.")
        return 0
    if what == "learn":  # the running Jarvis reads the groups (it knows which messages it sent itself)
        try:
            found = ipc.request("whatsapp_learn", timeout=900)
        except (ConnectionError, RuntimeError, TimeoutError) as error:
            print(f"error: {error}")
            return 1
        print(f"Read {found['groups']} groups, kept {found['kept']} new messages of yours ({found['total']} in all)."
              + (f" Skipped {found['skipped']} with unread messages: they are read later." if found["skipped"] else "")
              + (f" {found['missing']} not found in WhatsApp (renamed or still loading)." if found["missing"] else ""))
    if what == "import":
        if not file or not Path(file).expanduser().is_file():
            print("Give the exported chat: python run.py style import ~/Downloads/chat.txt [--me \"Your Name\"]")
            return 1
        try:
            added = whatsapp_learn.import_export(Path(file).expanduser(), [me] if me else [config.user_name()])
        except LookupError as error:
            print(error)
            return 1
        # only your lines are kept, each with the message just before it when someone else wrote it
        print(f"Kept {added} new messages of yours ({whatsapp_learn.count_mine()} in all).")
    found = whatsapp_learn.card()
    kept = whatsapp_learn.count_mine()
    if written := whatsapp_learn.summary().get("text"):  # F451: the summary Haiku wrote (after a check makes it due)
        print(f"How you text, in a few words:\n{written}\n")
    print(found or f"Only {kept} of your messages are kept so far; the card needs {whatsapp_learn.CARD_MIN}.")
    return 0


def cmd_phone(what: str, device_id: str) -> int:
    """`python run.py phone …`: pair a phone (QR here, then the 6-digit check), list, remove, access on/off."""
    from jarvis.hands import tools

    try:
        if what in ("on", "off"):
            print(ipc.request("phone_access", {"on": what == "on"}, timeout=20))
            return 0
        if what == "revoke":
            print(ipc.request("device_revoke", {"id": device_id}))
            return 0
        if what == "list":
            found = ipc.request("devices")
            print(f"phone access: {'on' if found['enabled'] else 'off'}  (LAN {found['addresses']['lan']}, "
                  f"Tailscale {found['addresses']['tailscale'] or 'off (optional)'}, port {found['port']})")
            if found.get("firewall"):  # F146: ufw drops the phones' connections
                print(f"  !! {found['firewall']}")
            if found.get("tailscale"):  # F149: no phone on Tailscale, so only the home Wi-Fi works
                print(f"  !! {found['tailscale']}")
            for row in found["devices"]:
                seen = time.strftime("%Y-%m-%d %H:%M", time.localtime(row["last_seen"])) if row["last_seen"] \
                    else "never"
                state = "confirmed" if row["confirmed"] else "NOT confirmed"
                print(f"  {row['id']}  {row['name']} ({row['model']})  {state}  last seen {seen}"
                      f"{'  connected' if row['connected'] else ''}")
            return 0
        # pair: 1. the QR (the code is valid 2 minutes, once)
        started = ipc.request("phone_pair")
        if not started["enabled"]:
            print("Phone access is off; turn it on first:  python run.py phone on")
            return 1
        print(tools.read(["qrencode", "-t", "ANSIUTF8", "-o", "-"], stdin=started["payload"]))
        print("Scan this with the Jarvis app (valid 2 minutes). Waiting for the phone …")
        # 2. wait for the phone to send the code, then compare the 6 digits on both screens
        deadline = time.monotonic() + started["expires_in"]
        for event in ipc.watch(timeout=started["expires_in"]):
            if event.get("event") == "phone_pairing":
                answer = input(f"{event['name']} ({event['model']}) shows {event['check']}? Same number here: "
                               f"{event['check']}. Let it in? [y/N] ")
                if answer.strip().lower() in ("y", "yes"):
                    print(ipc.request("device_confirm", {"id": event["device_id"]}))
                    return 0
                print(ipc.request("device_revoke", {"id": event["device_id"]}))
                return 1
            if time.monotonic() > deadline:
                break
        print("No phone paired in time; run it again.")
        return 1
    except TimeoutError:  # nothing arrived while waiting for the phone
        print("No phone paired in time; run it again.")
        return 1
    except (ConnectionError, RuntimeError, tools.Unavailable) as error:
        print(f"error: {error}")
        return 1


def cmd_ctl(cmd: str, rest: list[str]) -> int:
    """Send one command to the running daemon and print the answer (or watch events)."""
    if cmd == "watch":
        return ctl_watch()
    try:
        result = ipc.request(cmd, ctl_args(cmd, rest))
    except (ConnectionError, RuntimeError, TimeoutError) as error:
        print(f"error: {error}")
        return 1
    print(result if isinstance(result, str) else json.dumps(result, indent=2))
    return 0


def ctl_watch() -> int:
    """Print every event as it happens. Reconnects by itself if Jarvis restarts. Ctrl+C to stop."""
    waiting = False
    try:
        while True:
            try:
                for event in ipc.watch():
                    waiting = False
                    kind = event.pop("event")
                    event.pop("v", None)
                    stamp = time.strftime("%H:%M:%S", time.localtime(event.pop("at", time.time())))
                    print(f"{stamp} {kind:<9} {json.dumps(event)}", flush=True)
                print("-- Jarvis stopped; waiting for it to come back (Ctrl+C to quit)", flush=True)
            except ConnectionError:
                if not waiting:
                    print("-- Jarvis is not running; waiting for it (Ctrl+C to quit)", flush=True)
                    waiting = True
            time.sleep(1)
    except KeyboardInterrupt:
        return 0
