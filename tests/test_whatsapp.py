"""The WhatsApp assistant (v1.19): private settings, finding the community by name, the boundary, and the
link to the extension (the daemon's channel and the real Native Messaging host).

Every name here is made up (whatsapp.md §5: nothing personal in tests). No test touches WhatsApp.
"""

import asyncio
import base64
import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

import setup
from jarvis.core import paths
from jarvis.whatsapp import channel as channel_module
from jarvis.whatsapp import community
from jarvis.whatsapp.channel import Channel, Unavailable

GROUPS = [{"name": "Tech Wing"}, {"name": "Events"}, {"name": "Announcements", "announcements": True}]


# ---------- settings ----------

def test_defaults_are_the_owners_answers_when_nothing_is_saved():
    settings = community.load()
    assert settings["communities"] == [] and settings["groups"] == []
    assert settings["context_messages"] == 70 and settings["periodic"] == {"enabled": False, "minutes": 5}
    limits = settings["limits"]
    assert (limits["max_chars"], limits["max_age_hours"], limits["per_check"], limits["per_hour"]) == (300, 6, 3, 10)
    assert (limits["quiet_from"], limits["quiet_to"]) == ("23:00", "08:00")
    assert "money" in limits["always_ask_topics"] and settings["people"] == []


def test_settings_live_in_a_private_file_in_jarvis_home():
    community.confirm("Demo Council", GROUPS)
    file = community.settings_file()
    assert file == paths.folder("config") / "whatsapp.toml"
    assert oct(os.stat(file).st_mode & 0o777) == "0o600"
    assert str(paths.home()) in str(file)  # outside the project folder, never committed


def test_confirm_starts_every_group_in_read_and_keeps_modes_on_reconfirm():
    settings = community.confirm("Demo Council", GROUPS)
    assert [g["mode"] for g in settings["groups"]] == ["read", "read", "read"]
    community.set_mode("Events", "draft")
    again = community.confirm("Demo Council", GROUPS[:2] + [{"name": "Finance"}])
    assert [(g["name"], g["mode"]) for g in again["groups"]] == [("Tech Wing", "read"), ("Events", "draft"),
                                                                 ("Finance", "read")]


def test_a_changed_setting_survives_a_reload_and_unknown_keys_are_ignored():
    settings = community.confirm("Demo Council", GROUPS)
    settings["limits"]["per_hour"] = 4
    settings["people"] = [{"name": "Prof. Example", "rule": "draft"}]
    community.save(settings)
    community.settings_file().write_text(community.settings_file().read_text() + 'surprise = "x"\n')
    loaded = community.load()
    assert loaded["limits"]["per_hour"] == 4 and loaded["limits"]["max_chars"] == 300  # the rest keep their defaults
    assert loaded["people"] == [{"name": "Prof. Example", "rule": "draft"}] and "surprise" not in loaded


def test_set_mode_refuses_unknown_modes_and_unknown_groups():
    community.confirm("Demo Council", GROUPS)
    with pytest.raises(ValueError):
        community.set_mode("Events", "yolo")
    with pytest.raises(community.Outside):
        community.set_mode("Family", "auto")


# ---------- finding the community by name ----------

def test_fancy_fonts_emoji_and_invisible_characters_fold_away():
    assert community.fold("𝐂𝐨𝐫𝐞 𝐓𝐞𝐚𝐦 ✨") == "core team"
    assert community.fold("Ｃｏｒｅ​  Team 🚀️") == "core team"


def test_exact_match_wins_then_folded_match():
    names = ["𝐂𝐨𝐫𝐞 𝐓𝐞𝐚𝐦 ✨", "Core Team", "Creative Core"]
    assert community.match_community("Core Team", names) == ["Core Team"]       # exact
    assert community.match_community("𝐂𝐨𝐫𝐞 𝐓𝐞𝐚𝐦 ✨", names) == ["𝐂𝐨𝐫𝐞 𝐓𝐞𝐚𝐦 ✨"]  # exact, pasted with its font
    assert community.match_community("core team", names) == ["𝐂𝐨𝐫𝐞 𝐓𝐞𝐚𝐦 ✨", "Core Team"]  # two: ask the owner
    assert community.match_community("Sports", names) == [] and community.match_community("✨", names) == []


# ---------- the boundary ----------

def test_only_confirmed_groups_are_inside_and_lookalikes_are_not():
    settings = community.confirm("Demo Council", GROUPS)
    assert community.check_target(settings, "Events")["name"] == "Events"
    for outside in ("Family", "events", "Events ", "𝐄𝐯𝐞𝐧𝐭𝐬"):  # a look-alike name is a different chat
        with pytest.raises(community.Outside):
            community.check_target(settings, outside)


def test_an_off_group_is_untouchable():
    community.confirm("Demo Council", GROUPS)
    settings = community.set_mode("Events", "off")
    with pytest.raises(community.Outside):
        community.check_target(settings, "Events")
    assert community.send_rule(settings, "Events") == "never"


def test_send_rules_follow_the_mode_and_announcements_always_ask():
    community.confirm("Demo Council", GROUPS)
    for mode, expected in (("read", "ask"), ("draft", "ask"), ("auto", "auto")):
        assert community.send_rule(community.set_mode("Tech Wing", mode), "Tech Wing") == expected
    assert community.send_rule(community.set_mode("Announcements", "auto"), "Announcements") == "ask"  # never auto
    with pytest.raises(community.Outside):
        community.send_rule(community.load(), "Family")


def test_kill_switch_puts_every_auto_group_back_to_draft():
    community.confirm("Demo Council", GROUPS)
    community.set_mode("Tech Wing", "auto")
    community.set_mode("Events", "read")
    settings = community.all_to_draft()
    assert [g["mode"] for g in settings["groups"]] == ["draft", "read", "read"]


def test_logs_name_groups_by_number_only():
    settings = community.confirm("Demo Council", GROUPS)
    assert community.label(settings, "Events") == "group 2"
    assert community.label(settings, "Family") == "a chat outside the community"


def test_quiet_hours_wrap_past_midnight():
    settings = community.load()
    assert community.in_quiet_hours(settings, 23, 30) and community.in_quiet_hours(settings, 7, 59)
    assert not community.in_quiet_hours(settings, 8, 0) and not community.in_quiet_hours(settings, 22, 59)
    settings["limits"].update(quiet_from="13:00", quiet_to="14:00")  # a window inside one day
    assert community.in_quiet_hours(settings, 13, 15) and not community.in_quiet_hours(settings, 14, 0)


def test_spacing_and_dash_styles_do_not_matter_in_the_loose_match():
    names = ["𝘛𝘩𝘦 𝘕𝘰𝘳𝘵𝘩𝘸𝘪𝘯𝘥 𝘊𝘰𝘶𝘯𝘤𝘪𝘭|2026–27", "The Northwind Club"]  # italic letters, no spaces, an en dash
    assert community.match_community("The Northwind Council | 2026-27", names) == names[:1]


def test_removing_a_community_takes_its_groups_out():
    community.confirm("Demo Council", GROUPS)
    same = community.add_community("demo   council")  # the same community, typed differently: nothing changes
    assert len(same["groups"]) == 3 and same["communities"] == ["Demo Council"]
    other = community.add_community("Other Club")
    assert other["communities"] == ["Demo Council", "Other Club"] and len(other["groups"]) == 3
    gone = community.remove_community("Demo Council")
    assert gone["groups"] == [] and gone["communities"] == ["Other Club"]
    with pytest.raises(community.Outside):
        community.check_target(gone, "Events")  # nothing is inside until the groups are confirmed again
    with pytest.raises(ValueError):
        community.add_community("  ✨ ")


def test_old_single_community_file_loads_unchanged():
    community.settings_file().write_text('community = "Core Team"\n[[groups]]\nname = "Events Team"\nmode = "auto"\n')
    s = community.load()
    assert s["communities"] == ["Core Team"]
    assert s["groups"][0] == {"name": "Events Team", "mode": "auto", "announcements": False, "community": "Core Team"}
    community.save(s)
    text = community.settings_file().read_text()
    assert "communities" in text and "community =" not in text.split("[[groups]]")[0]
    assert community.load() == s


def test_two_communities_keep_their_own_groups():
    community.confirm("Core Team", [{"name": "Events Team"}])
    community.add_community("Demo Council")
    community.confirm("Demo Council", [{"name": "Tech Wing"}])
    assert [g["community"] for g in community.load()["groups"]] == ["Core Team", "Demo Council"]
    community.confirm("Core Team", [{"name": "Events Team"}])  # re-confirming the same names is fine
    assert len(community.load()["groups"]) == 2


def test_confirm_refuses_a_name_already_confirmed_elsewhere():
    community.confirm("Core Team", [{"name": "Events Team"}])
    with pytest.raises(ValueError, match="already one of your chats"):
        community.add_groups([{"name": "Events Team"}])
    with pytest.raises(ValueError, match="already one of your chats"):
        community.confirm("Demo Council", [{"name": "Events Team"}])
    community.add_groups([{"name": "Design Team"}])
    with pytest.raises(ValueError, match="already one of your chats"):
        community.confirm("Demo Council", [{"name": "Design Team"}])
    assert [g["name"] for g in community.load()["groups"]] == ["Events Team", "Design Team"]


def test_confirm_without_a_community_is_refused():
    with pytest.raises(ValueError):
        community.confirm("", [{"name": "Events Team"}])
    with pytest.raises(ValueError):
        community.confirm("  ✨ ", [{"name": "Events Team"}])
    assert community.load()["groups"] == [] and community.load()["communities"] == []


def test_the_confirm_command_needs_a_community():
    from tests.test_web import HEADERS, login, run_with_web, session

    async def check(base):
        async with session() as s:
            await login(s, base)
            async with s.post(f"{base}/api/whatsapp_confirm", json={"community": "", "groups": [{"name": "Events"}]},
                              headers=HEADERS) as r:
                assert r.status == 400
    run_with_web(check)
    assert community.load()["groups"] == []


def test_removing_a_community_takes_its_groups_out_of_the_boundary():
    community.confirm("Core Team", [{"name": "Events Team"}])
    community.remove_community("Core Team")
    with pytest.raises(community.Outside):
        community.check_target(community.load(), "Events Team")


def test_a_standalone_group_follows_the_same_modes_and_limits():
    community.add_groups([{"name": "Design Team"}])
    assert community.send_rule(community.load(), "Design Team") == "ask"  # starts in read
    community.set_mode("Design Team", "auto")
    assert community.send_rule(community.load(), "Design Team") == "auto"
    community.remove_group("Design Team")
    with pytest.raises(community.Outside):
        community.check_target(community.load(), "Design Team")


def test_the_web_ui_can_read_and_switch_the_community(capsys):
    from tests.test_web import HEADERS, login, run_with_web, session

    community.confirm("Demo Council", GROUPS)

    async def check(base):
        async with session() as s:
            await login(s, base)
            async with s.post(f"{base}/api/whatsapp", json={}, headers=HEADERS) as r:
                result = (await r.json())["result"]
                assert result["communities"] == ["Demo Council"] and len(result["groups"]) == 3
            async with s.post(f"{base}/api/whatsapp_add_community", json={"name": "Other Club"}, headers=HEADERS) as r:
                result = (await r.json())["result"]
                assert result["communities"] == ["Demo Council", "Other Club"]
                assert len(result["groups"]) == 3  # adding a community keeps the others' groups
            async with s.post(f"{base}/api/whatsapp_add_community", json={"name": " "}, headers=HEADERS) as r:
                assert r.status == 400

    run_with_web(check)
    assert "Other Club" not in capsys.readouterr().out  # the name never reaches the output or logs


# ---------- the link to the extension (part 2) ----------

EXTENSION = Path(__file__).resolve().parents[1] / "extension" / "jarvis-whatsapp"


async def fake_host(answer):
    """Connect to the channel like host.py does; answer each request with answer(request). Returns
    (reader, writer, task) so a test can also send lines of its own."""
    reader, writer = await asyncio.open_unix_connection(str(Channel.socket_path()))

    async def serve():
        while line := await reader.readline():
            request = json.loads(line)
            if request["cmd"] == "allow":
                serve.allowed = request["args"]
                continue
            writer.write((json.dumps(answer(request)) + "\n").encode())
            await writer.drain()

    serve.allowed = None
    return reader, writer, asyncio.create_task(serve()), serve


def test_a_request_goes_out_and_its_answer_comes_back():
    community.confirm("Demo Council", GROUPS)

    async def scenario():
        link = Channel()
        await link.start()
        _, writer, task, served = await fake_host(lambda r: {"id": r["id"], "ok": True, "result": {"cmd": r["cmd"]}})
        writer.write(b'{"hello": true, "version": "0.1.19"}\n')
        await writer.drain()
        for _ in range(50):
            if served.allowed is not None:
                break
            await asyncio.sleep(0.01)
        result = await link.request("read", {"group": "Events", "count": 70})
        version = link.hello["version"]
        task.cancel()
        writer.close()
        await link.stop()
        return result, served.allowed, version

    result, allowed, version = asyncio.run(scenario())
    assert result == {"cmd": "read"} and version == "0.1.19"
    assert allowed == {"community": "Demo Council", "communities": ["Demo Council"], "test": "",
                       "groups": ["Tech Wing", "Events", "Announcements"],
                       "listed": ["Tech Wing", "Events", "Announcements"]}


def test_nothing_leaves_for_a_group_outside_or_another_community():
    community.confirm("Demo Council", GROUPS)
    sent = []

    async def scenario():
        link = Channel()
        await link.start()
        _, writer, task, _ = await fake_host(lambda r: sent.append(r) or {"id": r["id"], "ok": True})
        await asyncio.sleep(0.05)
        for cmd, args in (("send", {"group": "Family", "text": "hi"}), ("read", {"group": "events"}),
                          ("list_groups", {"community": "Other Club"})):
            with pytest.raises(community.Outside):
                await link.request(cmd, args)
        with pytest.raises(ValueError):
            await link.request("delete_all")
        task.cancel()
        writer.close()
        await link.stop()

    asyncio.run(scenario())
    assert sent == []  # refused before anything reached the extension


def test_the_extension_can_only_answer_never_ask():
    community.confirm("Demo Council", GROUPS)

    async def scenario():
        link = Channel()
        await link.start()
        _, writer, task, _ = await fake_host(lambda r: {"id": r["id"], "ok": False, "error": "page changed"})
        # an unasked line, as an injected message might try: dropped, nothing happens
        writer.write(b'{"id": "w999", "ok": true, "result": "x"}\n'
                     b'{"cmd": "do", "args": {"kind": "power.off"}}\nnot json\n')
        await writer.drain()
        await asyncio.sleep(0.05)
        with pytest.raises(RuntimeError, match="page changed"):
            await link.request("health")
        task.cancel()
        writer.close()
        await link.stop()

    asyncio.run(scenario())


def test_not_connected_and_disconnecting_say_unavailable():
    async def scenario():
        link = Channel()
        await link.start()
        with pytest.raises(Unavailable):
            await link.request("health")
        _, writer, task, _ = await fake_host(lambda r: None)  # never answers …
        await asyncio.sleep(0.05)
        waiting = asyncio.create_task(link.request("health"))
        await asyncio.sleep(0.05)
        task.cancel()
        writer.close()  # … and goes away: the open request fails at once instead of timing out
        with pytest.raises(Unavailable):
            await waiting
        await link.stop()

    asyncio.run(scenario())


def test_a_closed_whatsapp_app_is_opened_and_the_request_then_goes_through():
    """F17: Chrome closed (not connected) and Chrome open without a WhatsApp window both start the app, once."""
    async def scenario():
        link = Channel()
        await link.start()
        opened, hosts = [], []

        async def opener():
            opened.append(1)
            if not hosts:  # starting the app brings the extension's connection with it
                hosts.append(await fake_host(lambda r: {"id": r["id"], "ok": True, "result": "hi"}))
                await asyncio.sleep(0.05)
            return ""

        link.opener = opener
        assert await link.request("health") == "hi"  # 1. not connected: opened, then answered
        assert opened == [1]
        assert await link.request("health") == "hi"  # 2. now open: no second launch
        assert opened == [1]
        hosts[0][2].cancel()
        hosts[0][1].close()
        await link.stop()

    asyncio.run(scenario())


def test_connected_but_no_whatsapp_window_opens_the_app_and_retries():
    """F17; F376: the channel remembers that the extension found no page (the periodic loop opens it again)."""
    async def scenario():
        link = Channel()
        await link.start()
        closed = {"ok": False, "error": "WhatsApp isn't open in this Chrome profile"}
        answers = iter([closed, closed, {"ok": True, "result": 7}])
        _, writer, task, _ = await fake_host(lambda r: {"id": r["id"], **next(answers)})
        await asyncio.sleep(0.05)
        calls = []
        link.opener = lambda: calls.append(1) or asyncio.sleep(0, result="")  # counts the launch; "" = it opened
        with pytest.raises(Unavailable, match="background"):
            await link.request("health", open_if_needed=False)
        assert link.no_page and calls == []
        assert await link.request("health") == 7
        assert calls == [1] and not link.no_page  # it answered from a page again
        task.cancel()
        writer.close()
        await link.stop()

    asyncio.run(scenario())


def test_a_whatsapp_page_still_loading_after_the_connect_is_waited_for(monkeypatch):
    """F86 (11-21 12:46): "open whatsapp and then open design team group": the group step ran 1.8 s after the
    extension connected and failed "WhatsApp changed its page". Right after a connect that answer means "still
    loading": the step waits for the chat list; a page that never loads gives one plain failure."""
    from jarvis.whatsapp import channel

    monkeypatch.setattr(channel.asyncio, "sleep", _fast_sleep)

    async def scenario():
        link = Channel()
        await link.start()
        answers = iter([{"ok": False, "error": "WhatsApp changed its page: reading is paused"}] * 2
                       + [{"ok": True, "result": "opened"}])
        _, writer, task, _ = await fake_host(lambda r: {"id": r["id"], **next(answers)})
        await _real_sleep(0.05)
        assert await link.request("health") == "opened"  # waited through two "not drawn yet" answers
        task.cancel()
        writer.close()
        _, writer, task, _ = await fake_host(lambda r: {"id": r["id"], "ok": False,
                                                         "error": "WhatsApp changed its page: reading is paused"})
        await _real_sleep(0.05)
        monkeypatch.setattr(channel, "LOADING_S", 0.3)
        with pytest.raises(RuntimeError, match="still loading"):
            await link.request("health")
        link.connected_at -= 10  # long after the connect the same answer is a real page change: said at once
        with pytest.raises(RuntimeError, match="changed its page"):
            await link.request("health")
        task.cancel()
        writer.close()
        await link.stop()

    asyncio.run(scenario())


_real_sleep = asyncio.sleep


async def _fast_sleep(seconds):
    """The channel's one-second waits, shortened so the test is quick (real time still passes)."""
    await _real_sleep(min(seconds, 0.05))


def test_a_refused_launch_says_why_and_a_real_error_never_launches():
    async def scenario():
        link = Channel()
        await link.start()

        async def refuse():
            return "it needs your OK first"

        link.opener = refuse
        with pytest.raises(Unavailable, match="needs your OK"):
            await link.request("health")
        _, writer, task, _ = await fake_host(lambda r: {"id": r["id"], "ok": False, "error": "the box is broken"})
        await asyncio.sleep(0.05)
        calls = []
        link.opener = lambda: calls.append(1) or asyncio.sleep(0, result="")  # counts the launch; "" = it opened
        with pytest.raises(RuntimeError, match="box is broken"):
            await link.request("health")
        assert calls == []  # only "not open" starts the app
        task.cancel()
        writer.close()
        await link.stop()

    asyncio.run(scenario())


def test_the_real_host_pipes_chrome_framing_to_the_daemon_and_back(monkeypatch):
    """host.py as Chrome starts it: framed JSON on stdin/stdout, JSON lines to the daemon's socket."""
    monkeypatch.setattr(channel_module, "TIMEOUT_S", 5)

    def frame(message: dict) -> bytes:
        data = json.dumps(message).encode()
        return struct.pack("=I", len(data)) + data

    async def scenario():
        link = Channel()
        await link.start()
        host = await asyncio.create_subprocess_exec(sys.executable, str(EXTENSION / "host.py"),
                                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        host.stdin.write(frame({"hello": True, "version": "test"}))
        await host.stdin.drain()
        for _ in range(100):
            if link.connected and link.hello:
                break
            await asyncio.sleep(0.02)
        asking = asyncio.create_task(link.request("health"))
        # read what Chrome would get: first the allowed list, then the request; answer the request
        while True:
            (length,) = struct.unpack("=I", await host.stdout.readexactly(4))
            message = json.loads(await host.stdout.readexactly(length))
            if message["cmd"] == "health":
                break
        host.stdin.write(frame({"id": message["id"], "ok": True, "result": {"state": "ready"}}))
        await host.stdin.drain()
        result = await asking
        host.kill()
        await host.wait()
        await link.stop()
        return result

    assert asyncio.run(scenario()) == {"state": "ready"}


def test_the_host_says_so_when_jarvis_is_not_running():
    result = subprocess.run([sys.executable, str(EXTENSION / "host.py")], input=b"", capture_output=True, timeout=10)
    (length,) = struct.unpack("=I", result.stdout[:4])
    assert json.loads(result.stdout[4:4 + length]) == {"error": "Jarvis isn't running"} and result.returncode == 1


def test_the_extension_id_comes_from_its_key_and_only_it_may_start_the_host():
    manifest = json.loads((EXTENSION / "manifest.json").read_text())
    digest = hashlib.sha256(base64.b64decode(manifest["key"])).hexdigest()[:32]
    extension_id = "".join(chr(ord("a") + int(c, 16)) for c in digest)  # Chrome's rule for an ID
    assert extension_id == setup.WHATSAPP_EXTENSION_ID
    host = setup.host_manifest()
    assert host["allowed_origins"] == [f"chrome-extension://{extension_id}/"] and host["path"].endswith("host.py")
    # no tabs, history or storage; scripting only puts our own script into a WhatsApp page that lacks it
    assert manifest["permissions"] == ["nativeMessaging", "alarms", "scripting"]
    assert manifest["host_permissions"] == ["https://web.whatsapp.com/*"]


# ---------- the gap: general tools never click or type in WhatsApp ----------

def window(app: str, title: str):
    """A fake Hyprland window."""
    from jarvis.hands.hyprland import Window
    return Window("0xabc", app, title, "6", False, 0, False, 0)


def test_typing_or_clicking_in_whatsapp_is_refused_by_the_gate(monkeypatch):
    from jarvis.actions import builtin, desktop, screen  # noqa: F401  (registers the actions)
    from jarvis.actions.gate import Gate
    from jarvis.actions.registry import Action
    from jarvis.hands import hyprland, keymouse

    typed = []
    monkeypatch.setattr(keymouse, "type_text", lambda text: typed.append(text))
    monkeypatch.setattr(keymouse, "press_keys", lambda keys: typed.append(keys))
    monkeypatch.setattr(hyprland, "active", lambda: window("chrome-web.whatsapp.com__-Profile_1", "WhatsApp"))
    gate = Gate()
    for kind, args in (("input.type", {"text": "ok, done"}), ("input.keys", {"keys": "enter"}),
                       ("mouse.click", {"button": "left"}), ("screen.copy_text", {})):
        outcome = asyncio.run(gate.submit(Action(kind, args, "claude")))
        assert outcome.status == "denied" and "WhatsApp" in outcome.message, kind
    assert typed == []  # nothing reached the keyboard
    # another window: typing works as before
    monkeypatch.setattr(hyprland, "active", lambda: window("code", "notes.md - Code"))
    assert asyncio.run(gate.submit(Action("input.type", {"text": "hi"}, "claude"))).status == "done"
    assert typed == ["hi"]


def test_whatsapp_windows_are_recognised():
    from jarvis.actions.gate import is_whatsapp

    assert is_whatsapp("chrome-web.whatsapp.com__-Profile_1", "WhatsApp")
    assert is_whatsapp("google-chrome", "(12) WhatsApp - Google Chrome")  # a WhatsApp tab in a normal window
    assert not is_whatsapp("code", "whatsapp.md - Code")  # an editor with a file about WhatsApp
    assert not is_whatsapp("google-chrome", "YouTube Music - Google Chrome")


def test_find_confirm_and_read_go_through_the_daemon(capsys):
    from tests.test_web import HEADERS, login, run_with_web, session

    community.add_community("Demo Council")
    groups = [{"name": "Events", "announcements": False}, {"name": "Demo Council", "announcements": True}]
    answers = {"list_groups": {"groups": groups, "scanned": 40},
               "list_communities": {"communities": ["𝘋𝘦𝘮𝘰 𝘊𝘰𝘶𝘯𝘤𝘪𝘭", "Other Club"], "scanned": 40},
               "read": {"group": "Events", "messages": [{"id": "x", "text": "hi"}]}}

    async def check(base):
        _, writer, task, served = await fake_host(lambda r: {"id": r["id"], "ok": True, "result": answers[r["cmd"]]})
        async with session() as s:
            await login(s, base)

            async def call(name, args):
                async with s.post(f"{base}/api/{name}", json=args, headers=HEADERS) as r:
                    return r.status, await r.json()

            status, searched = await call("whatsapp_find_community", {"name": "Demo Council"})
            # the typed name matched WhatsApp's fancy spelling: that spelling is saved, so later checks are exact
            fancy = "𝘋𝘦𝘮𝘰 𝘊𝘰𝘶𝘯𝘤𝘪𝘭"
            assert searched["result"]["matches"] == [fancy] and searched["result"]["community"] == fancy
            status, found = await call("whatsapp_groups", {"community": fancy})
            assert found["result"] == answers["list_groups"]
            # before confirming, nothing is inside: reading is refused by the daemon itself
            status, _ = await call("whatsapp_read", {"group": "Events"})
            assert status == 400
            status, saved = await call("whatsapp_confirm", {"community": fancy, "groups": groups})
            assert [g["mode"] for g in saved["result"]["groups"]] == ["read", "read"]
            await asyncio.sleep(0.05)
            assert served.allowed == {"community": "𝘋𝘦𝘮𝘰 𝘊𝘰𝘶𝘯𝘤𝘪𝘭", "communities": ["𝘋𝘦𝘮𝘰 𝘊𝘰𝘶𝘯𝘤𝘪𝘭"], "test": "",
                                      "groups": ["Events", "Demo Council"],
                                      "listed": ["Events", "Demo Council"]}
            status, read = await call("whatsapp_read", {"group": "Events", "count": 5})
            assert read["result"]["messages"][0]["text"] == "hi"
            status, _ = await call("whatsapp_read", {"group": "Family"})
            assert status == 400  # outside, refused before reaching the extension
        task.cancel()
        writer.close()

    run_with_web(check)


def test_a_request_that_gets_no_answer_says_how_long_it_waited():
    async def go():
        link = Channel()

        class Writer:  # connected, but the extension never answers
            def write(self, data):
                pass

            async def drain(self):
                pass

            def is_closing(self):
                return False

        link.writer = Writer()
        with pytest.raises(TimeoutError, match="didn't answer within 0 s"):
            await link.request("health", timeout=0.01)
        assert not link.pending  # the open request is forgotten

    asyncio.run(go())


def test_background_work_never_opens_whatsapp_but_a_request_you_made_does():
    """F38 (11-21 09:43-09:50): the real-time look and periodic checks opened WhatsApp right after the owner closed
    it. With no WhatsApp page, background work gets Unavailable and the app is NOT launched; a request the owner
    made (the default) still opens it."""
    from jarvis.whatsapp import channel as channel_module

    async def scenario():
        link = Channel()
        await link.start()
        opened = []

        async def opener():
            opened.append(1)
            return "refused in this test"

        link.opener = opener
        with pytest.raises(Unavailable, match="background"):  # 1. the real-time look passes open_if_needed=False
            await link.request("fresh", open_if_needed=False)

        async def periodic():  # 2. a periodic check runs with BACKGROUND set in its own task
            channel_module.BACKGROUND.set(True)
            await link.request("unread")

        with pytest.raises(Unavailable, match="background"):
            await asyncio.create_task(periodic())
        assert opened == []
        with pytest.raises(Unavailable, match="couldn't open it"):  # 3. "check my WhatsApp": the app is opened
            await link.request("unread")
        assert opened == [1]
        await link.stop()

    asyncio.run(scenario())
