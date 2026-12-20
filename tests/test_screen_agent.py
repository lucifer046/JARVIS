"""The screen agent (v1.30, D141) and the click / search fixes around it (F39, F41-F44): the vision loop with a
fake look, its privacy rules, the "click X" order of tries, finding page elements by spoken names, searching in
the tab in front, the unsure-words check, and moving Chrome to the asked workspace. No real screen, model or
Chrome: the hands, the brain call and Open Browser Use are faked."""

import asyncio

import pytest

from jarvis.actions import browser, registry, web_skills
from jarvis.actions.gate import Outcome
from jarvis.actions.registry import Action
from jarvis.brain.fastpath import rules
from jarvis.browser import act, obu, page, skills
from jarvis.browser import share as call_site
from jarvis.core import config
from jarvis.hands import hyprland, keymouse, screen, tools
from jarvis.hands.hyprland import Window
from jarvis.services import screen_agent
from tests.test_conversation import quiet_conversation


@pytest.fixture(autouse=True)
def fresh():
    """Screen looks are not yet allowed at the start of every test (as after a restart)."""
    screen_agent.ALLOWED["yes"] = False
    yield
    screen_agent.ALLOWED["yes"] = False


def shot(scale=1.0):
    """A fake picture of a 1280x800 screen at (0, 0)."""
    return screen.Shot(b"png" + str(id(object())).encode(), 0, 0, 1280, 800, scale, ["Meet - abc"])


@pytest.fixture
def screen_fakes(monkeypatch):
    """Fake pictures (each one different unless `same` is set), no private windows, and a dry-run pointer."""
    state = {"same": False, "pictures": 0}

    def take():
        state["pictures"] += 1
        return screen.Shot(b"same" if state["same"] else f"png{state['pictures']}".encode(), 0, 0, 1280, 800, 1.0,
                           ["Meet - abc"])

    monkeypatch.setattr(screen, "screen_shot", take)
    monkeypatch.setattr(screen_agent, "_private_on_screen", lambda: "")
    monkeypatch.setattr(screen_agent, "SETTLE_S", 0)
    monkeypatch.setattr(screen, "on_own_layer", lambda x, y: False)
    monkeypatch.setattr(tools, "DRY_RUN", [])
    return state


def scripted(monkeypatch, *answers):
    """The model's answers, in order; records which model looked each time."""
    models, queue = [], list(answers)

    async def look(seeing, text, image, media, hard=False, timeout=40):
        models.append("sonnet" if hard else "haiku")
        return queue.pop(0)

    monkeypatch.setattr(screen_agent.orchestrator, "look", look)
    return models


# ---------- one look ----------

def test_the_models_answer_becomes_one_step_and_anything_else_is_stuck():
    step = screen_agent.parse('Sure: {"do": "click", "x": 640, "y": 400, "label": "Join now", "why": "green"}')
    assert (step.do, step.x, step.y, step.label) == ("click", 640, 400, "Join now")
    assert screen_agent.parse("I think the button is at the bottom").do == "stuck"
    assert screen_agent.parse('{"do": "drag", "x": 1}').do == "stuck"
    assert screen_agent.parse('{"do": "click", "x": "left"}').do == "stuck"


def test_picture_points_become_screen_points_on_a_scaled_and_a_shrunk_screen():
    """A 2.25x laptop: the picture is taken in layout points, so a point is used as it is; a big screen's picture
    is taken PICTURE_WIDTH wide and its points are scaled back. Never outside the screen."""
    assert screen.Shot(b"", 0, 0, 1280, 800, 1.0, []).to_screen(640, 400) == (640, 400)
    big = screen.Shot(b"", 1280, 0, 2560, 1440, 1568 / 2560, [])
    assert big.to_screen(784, 441) == (1280 + 1280, 720)
    assert big.to_screen(99999, -5) == (1280 + 2559, 0)


def test_the_pointer_glides_in_small_steps_to_the_point(monkeypatch):
    moves = []
    monkeypatch.setattr(hyprland, "cursor_pos", lambda: (0, 0))
    monkeypatch.setattr(hyprland, "move_cursor", lambda x, y: moves.append((x, y)))
    monkeypatch.setattr(keymouse.time, "sleep", lambda s: None)
    keymouse.glide(120, 60)
    assert len(moves) == keymouse.GLIDE_STEPS and moves[-1] == (120, 60) and moves[0][0] < 10


def test_private_windows_are_named_and_ordinary_ones_are_not():
    win = lambda app, title: Window("0x1", app, title, "1", False, 0, False, 0)  # noqa: E731
    assert screen.private_window([win("google-chrome", "HDFC NetBanking - Google Chrome")]).startswith("HDFC")
    assert screen.private_window([win("org.keepassxc.KeePassXC", "Passwords.kdbx")])
    assert screen.private_window([win("google-chrome", "Sign in - Google Accounts")])
    assert not screen.private_window([win("google-chrome", "Meet - abc"), win("kitty", "Catalog index")])


# ---------- the loop ----------

def test_the_loop_clicks_through_the_gate_then_stops_when_the_goal_shows(monkeypatch, screen_fakes):
    config.set_value("privacy.screen_agent", "allow")
    models = scripted(monkeypatch, '{"do": "click", "x": 640, "y": 700, "label": "Join now"}',
                      '{"do": "done", "why": "the call is showing"}')

    async def scenario():
        conv = quiet_conversation()
        return await screen_agent.run(conv, "join the meet", "voice")

    outcome = asyncio.run(scenario())
    assert outcome.status == "done" and models == ["haiku", "haiku"]
    assert any("uinput click left" in line for line in tools.DRY_RUN)  # the click really went through the gate


def test_a_step_that_changed_nothing_makes_sonnet_look_next(monkeypatch, screen_fakes):
    """Owner's choice: Haiku first, Sonnet after a step that didn't change the screen (or when Haiku is stuck)."""
    config.set_value("privacy.screen_agent", "allow")
    screen_fakes["same"] = True
    models = scripted(monkeypatch, '{"do": "click", "x": 10, "y": 10, "label": "Search"}',
                      '{"do": "stuck", "why": "no box"}')

    async def scenario():
        return await screen_agent.run(quiet_conversation(), "click search", "voice")

    outcome = asyncio.run(scenario())
    assert models == ["haiku", "sonnet"] and outcome.status == "failed" and "no box" in outcome.message


def test_a_risky_click_stops_at_the_question_and_the_yes_clicks(monkeypatch, screen_fakes):
    config.set_value("privacy.screen_agent", "allow")
    scripted(monkeypatch, '{"do": "click", "x": 900, "y": 600, "label": "Share"}')

    async def scenario():
        conv = quiet_conversation()
        outcome = await screen_agent.run(conv, "share my screen", "voice")
        before = list(tools.DRY_RUN)
        answered = await conv.gate.answer(outcome.token, True, "voice")
        return outcome, before, answered

    outcome, before, answered = asyncio.run(scenario())
    assert outcome.status == "asked" and "Share" in outcome.message
    assert not any("click" in line for line in before) and answered[0].status == "done"


def test_inside_an_approved_leave_only_the_calls_own_buttons_click_unasked(monkeypatch, screen_fakes):
    """F467: the screen agent finishing a leave you approved clicks Leave call without asking again; "End the call
    for everyone" passes only for end_all, and nothing passes outside a running leave or without the call mark."""
    from jarvis.actions import calls
    from jarvis.actions.screen import point_risk

    monkeypatch.setitem(calls.LEAVING, "op", "leave")
    assert point_risk({"label": "Leave call", "call": True}) == "change"
    assert point_risk({"label": "Just leave the call", "call": True}) == "change"
    assert point_risk({"label": "End the call for everyone", "call": True}) == "always"  # a plain leave
    assert point_risk({"label": "Leave call"}) == "always"  # not the agent's leave click
    assert point_risk({"label": "Send", "call": True}) == "always"
    monkeypatch.setitem(calls.LEAVING, "op", "end_all")
    assert point_risk({"label": "End the call for everyone", "call": True}) == "change"
    monkeypatch.setitem(calls.LEAVING, "op", "")
    assert point_risk({"label": "Leave call", "call": True}) == "always"  # no leave running
    # the whole loop: its click is marked and goes through the gate without a question
    config.set_value("privacy.screen_agent", "allow")
    monkeypatch.setitem(calls.LEAVING, "op", "leave")
    scripted(monkeypatch, '{"do": "click", "x": 640, "y": 700, "label": "Leave call"}',
             '{"do": "done", "why": "you left the meeting"}')

    async def scenario():
        return await screen_agent.run(quiet_conversation(), calls.LEAVE_GOALS["leave"], "call", call=True)

    assert asyncio.run(scenario()).status == "done"
    assert any("uinput click left" in line for line in tools.DRY_RUN)


def test_the_agent_presses_any_key_and_a_key_nobody_knows_stops_it_honestly(monkeypatch, screen_fakes):
    """D331 (F499): Backspace, Delete, Ctrl+A … are the agent's choice now (it was 8 keys). F501: a step it can't do
    says what it was, not "words you didn't say"."""
    config.set_value("privacy.screen_agent", "allow")
    scripted(monkeypatch, '{"do": "key", "key": "backspace"}', '{"do": "key", "key": "ctrl+a"}', '{"do": "done"}')
    outcome = asyncio.run(screen_agent.run(quiet_conversation(), "clear the search box", "voice"))
    assert outcome.status == "done"
    scripted(monkeypatch, '{"do": "key", "key": "hyperjump"}')
    outcome = asyncio.run(screen_agent.run(quiet_conversation(), "clear the search box", "voice"))
    assert outcome.status == "failed" and "hyperjump" in outcome.message and "didn't say" not in outcome.message


def test_the_agents_own_writing_and_its_closing_keys_go_through_the_gate():
    """D331 (F499, F500): text that isn't in the goal is the agent's own writing: risk "loss" (a countdown at free,
    a question at task and ask). Its Ctrl+W, Alt+F4, Super … always ask; the same keys from you or the brain don't."""
    written = screen_agent._action(screen_agent.Step("type", text="def add(a, b):\n    return a + b"), shot(),
                                   "write an add function in the editor", "voice", False)
    assert written.args.get("written") and registry.get("input.type").risk_of(written.args) == "loss"
    said = screen_agent._action(screen_agent.Step("type", text="lofi beats"), shot(), "search lofi beats", "voice",
                                False)
    assert "written" not in said.args and registry.get("input.type").risk_of(said.args) == "change"
    keys = registry.get("input.keys").risk_of
    assert keys({"keys": "ctrl+w", "agent": True}) == keys({"keys": "Super+L", "agent": True}) == "always"
    assert keys({"keys": "alt+f4", "agent": True}) == "always"
    assert keys({"keys": "ctrl+a", "agent": True}) == keys({"keys": "backspace", "agent": True}) == "change"
    assert keys({"keys": "ctrl+w"}) == "change"  # you asked for it


def test_replace_selects_everything_before_typing(monkeypatch):
    """F500 (12-20 22:54): the code went under the editor's starter code and the function was there twice."""
    monkeypatch.setattr(tools, "DRY_RUN", [])
    monkeypatch.setattr(keymouse, "type_text", lambda text: tools.DRY_RUN.append(f"type {text}") or "Typed.")
    step = screen_agent.Step("replace", text="print(1)")
    action = screen_agent._action(step, shot(), "replace the code with print(1)", "voice", False)
    assert action.args == {"text": "print(1)", "replace": True}
    registry.get("input.type").run(action.args)
    assert tools.DRY_RUN[0] == "wtype -M ctrl -k a -m ctrl" and tools.DRY_RUN[-1] == "type print(1)"


def test_after_a_start_the_first_look_asks_once_and_never_is_off(monkeypatch, screen_fakes):
    """Owner's choice (web UI): "ask" = ask after each start; "allow" = don't ask. screen_to_cloud never = off."""
    scripted(monkeypatch, '{"do": "done"}', '{"do": "done"}')

    async def scenario():
        conv = quiet_conversation()
        first = await screen_agent.run(conv, "join the meet", "voice")
        await conv.gate.answer(first.token, True, "voice")  # yes: allowed until the next start, and it goes on
        second = await screen_agent.run(conv, "join the meet", "voice")
        config.set_value("privacy.screen_to_cloud", "never")
        third = await screen_agent.run(conv, "join the meet", "voice")
        return first, second, third

    first, second, third = asyncio.run(scenario())
    assert first.status == "asked" and "pictures of your screen" in first.message
    assert screen_agent.ALLOWED["yes"] and second.status == "done"
    assert third.status == "denied" and "privacy" in third.message


def test_a_private_window_on_screen_is_never_sent(monkeypatch, screen_fakes):
    config.set_value("privacy.screen_agent", "allow")
    monkeypatch.setattr(screen_agent, "_private_on_screen", lambda: "Bitwarden")
    models = scripted(monkeypatch)

    async def scenario():
        return await screen_agent.run(quiet_conversation(), "click ok", "voice")

    outcome = asyncio.run(scenario())
    assert outcome.status == "denied" and "Bitwarden" in outcome.message and models == []


def test_claude_cannot_make_a_screen_point_itself():
    from jarvis.brain.claude import tools as claude_tools

    with pytest.raises(ValueError, match="screen tool"):
        claude_tools.to_actions("run_action", {"kind": "screen.point", "args": {"x": 1, "y": 1, "share": True}})


# ---------- "click X": the page, then OCR, then the loop (F39) ----------

def test_a_click_tries_the_page_then_ocr_then_the_screen_agent(monkeypatch):
    """F39 (11-21 09:48): "click on join now" ended with "I can't see 'join'". Now each way that can't find it
    hands over quietly, and the last one is the screen agent, never a bare failure."""
    tried = []

    async def submit(action):
        tried.append(action.kind)
        message = {"web.click": "there's nothing called \"join now\" on the page",
                   "screen.click": "I can't see \"join now\" on the screen"}[action.kind]
        return Outcome("failed", message, kind=action.kind)

    async def run(conv, goal, origin, share=False, seeing=None):
        tried.append(goal)
        return Outcome("done", "Done.")

    monkeypatch.setattr(screen_agent, "_browser_in_front", lambda: True)
    monkeypatch.setattr(screen_agent, "run", run)

    async def scenario():
        conv = quiet_conversation()
        conv.gate.submit = submit
        return await screen_agent.click(conv, {"text": "join now"}, "voice")

    assert asyncio.run(scenario()).status == "done"
    assert tried == ["web.click", "screen.click", 'click the "join now"']


def test_a_chrome_page_that_cant_be_claimed_hands_over_to_ocr(monkeypatch):
    """F159 (11-24 22:53): "click on the Restore button" stopped at "Chrome internal tab … cannot be claimed";
    Chrome's "Restore pages?" bubble is Chrome's own, so OCR (here it finds the word) must still try."""
    tried = []

    async def submit(action):
        tried.append(action.kind)
        if action.kind == "web.click":
            return Outcome("failed", "browser: Chrome internal tab 1087564297 cannot be claimed", kind=action.kind)
        return Outcome("done", 'Clicked "Restore".', kind=action.kind)

    monkeypatch.setattr(screen_agent, "_browser_in_front", lambda: True)
    monkeypatch.setattr(screen_agent, "blocked", lambda: True)  # no look process in this test

    async def scenario():
        conv = quiet_conversation()
        conv.gate.submit = submit
        return await screen_agent.click(conv, {"text": "restore"}, "voice")

    assert asyncio.run(scenario()).status == "done" and tried == ["web.click", "screen.click"]


def test_a_click_that_asks_or_is_refused_ends_there(monkeypatch):
    async def submit(action):
        return Outcome("asked", 'Click "Send"?', "tok", action.kind)

    monkeypatch.setattr(screen_agent, "_browser_in_front", lambda: False)

    async def scenario():
        conv = quiet_conversation()
        conv.gate.submit = submit
        return await screen_agent.click(conv, {"text": "send"}, "voice")

    assert asyncio.run(scenario()).status == "asked"


def call_page(*items):
    """A page with these (role, name) elements."""
    return page.snapshot([{"nodeId": str(i), "role": {"value": role}, "name": {"value": name},
                           "backendDOMNodeId": 100 + i} for i, (role, name) in enumerate(items)], "Default", 9)


def test_elements_are_found_by_the_words_people_use():
    snap = call_page(("button", "Join now"), ("button", "Other ways to join"), ("searchbox", "Search"),
                     ("button", "Search"), ("link", "Home"))
    label = lambda ref: snap.labels[ref]  # noqa: E731
    assert [label(r) for r in skills.named(snap, "join now")] == ['button "Join now"']
    assert [label(r) for r in skills.named(snap, "join")] == ['button "Join now"']  # starts with the words first
    assert [label(r) for r in skills.named(snap, "search bar")] == ['searchbox "Search"']  # F41: no text to OCR
    assert [label(r) for r in skills.named(snap, "the search button")] == ['button "Search"']
    assert skills.named(snap, "settings") == []


def test_click_on_the_all_mail_section_finds_the_all_mail_link():
    """F82 (11-21 12:53): words naming the kind of place ("section", "tab") are not part of the label."""
    snap = call_page(("link", "Inbox"), ("link", "All Mail"), ("link", "Sent"), ("tab", "Mail settings"))
    label = lambda ref: snap.labels[ref]  # noqa: E731
    assert [label(r) for r in skills.named(snap, "all mail section")] == ['link "All Mail"']
    assert [label(r) for r in skills.named(snap, "the sent folder")] == ['link "Sent"']
    assert [label(r) for r in skills.named(snap, "settings mail")] == ['tab "Mail settings"']  # any word order


def test_click_join_now_presses_the_button_on_your_own_meet_tab(monkeypatch):
    """F39 + F46: the Meet tab the owner opened by hand is claimed for the click and given back."""
    clicked, released = [], []
    monkeypatch.setattr(browser, "front_tab", lambda: ("Default", 9, "https://meet.google.com/abc"))
    monkeypatch.setattr(obu, "session_tabs", lambda p: [])
    monkeypatch.setattr(call_site, "claim", lambda p, t: None)
    monkeypatch.setattr(call_site, "release", lambda p, t: released.append(t))
    monkeypatch.setattr(obu, "cdp", lambda *a, **k: {"nodes": [
        {"nodeId": "1", "role": {"value": "button"}, "name": {"value": "Join now"}, "backendDOMNodeId": 7}]})
    monkeypatch.setattr(act, "click", lambda p, t, n: clicked.append(n))
    monkeypatch.setattr(web_skills.time, "sleep", lambda s: None)
    assert registry.get("web.click").run({"name": "join now"}) == 'Clicked "Join now".' and clicked == [7]
    assert released == [9]
    assert registry.get("web.click").risk_of({"name": "join now"}) == "change"
    assert registry.get("web.click").risk_of({"name": "send"}) == "always"


def test_join_this_meet_is_the_calls_join_button():
    assert rules.match("join this meet") == ("web.call", {"op": "join"})
    snap = call_page(("button", "Join now"), ("button", "Present now"))
    assert snap.labels[skills.call_control(snap, "join")] == 'button "Join now"'


# ---------- searching (F41, F42) ----------

def test_click_the_search_button_and_search_is_one_search_not_one_click_target():
    """F41 (11-21 09:45): the whole sentence was one OCR target. D331 (F498): "search X on <site>" is the brain's
    (it names the site by its address), so no rule takes it."""
    assert rules.match("click on the search button and search singara song") == \
        ("web.search", {"query": "singara song", "here": True})
    assert rules.match("click on the first result") == ("browser.result", {"n": 1})
    assert rules.match("in youtube search tum hi ho") is None
    assert rules.match("search claude on twitter") is None


def test_a_search_on_the_site_in_front_uses_that_tab(monkeypatch):
    """F42 (11-21 09:45): "in YouTube search X" must search inside YouTube, in the tab in front. D331: the site is
    named by its address, and its search address is a learned one (F127: Hindi in English letters)."""
    from jarvis.browser import sites

    went, opened = [], []
    sites.remember("youtube.com", "https://www.youtube.com/results?search_query={q}")
    monkeypatch.setattr(browser, "front_tab", lambda: ("Default", 9, "https://www.youtube.com/watch?v=x"))
    monkeypatch.setattr(obu, "session_tabs", lambda p: [])
    monkeypatch.setattr(call_site, "claim", lambda p, t: None)
    monkeypatch.setattr(call_site, "release", lambda p, t: None)
    monkeypatch.setattr(obu, "navigate", lambda p, t, url: went.append((t, url)))
    monkeypatch.setattr(obu, "wait_ready", lambda p, t: True)
    monkeypatch.setattr(browser, "_open", lambda args: opened.append(args) or "Opened.")
    said = registry.get("web.search").run({"site": "youtube.com", "query": "tum hi ho"})
    assert went == [(9, "https://www.youtube.com/results?search_query=tum+hi+ho")] and opened == []
    assert said == "Searched youtube.com for tum hi ho in the tab in front."
    went.clear()
    registry.get("web.search").run({"site": "youtube.com", "query": "तू शायर है मैं तेरी शायरी"})
    assert went[-1][1].endswith("search_query=tu+shayar+hai+main+teri+shayri")


# ---------- unsure words (F43) ----------

def test_a_search_heard_unsurely_is_checked_first_and_a_sure_one_runs(monkeypatch):
    """F43 (11-21 09:45: "tom he who song" at 0.74 was searched). Below 0.80 the words are read back first."""
    ran = []

    async def scenario():
        conv = quiet_conversation()

        async def act(action):
            ran.append(action.kind)
            return Outcome("done", "Searched.")
        conv.act = act
        await conv.respond("google tom he who song", "voice", confidence=0.74)
        asked = list(conv.said_text)
        await conv.answer(True, "voice")
        await conv.respond("google lofi", "voice", confidence=0.93)
        return asked

    asked = asyncio.run(scenario())
    assert asked[0].startswith('I heard "tom he who song". Is that right?')
    assert ran == ["browser.open", "browser.open"]  # once after the yes, once at once (sure hearing)


# ---------- Chrome on the asked workspace (F44) ----------

def test_open_chrome_in_workspace_4_moves_its_window_there(monkeypatch):
    """F44 (11-21 09:46): the window stayed where Chrome put it."""
    assert rules.match("open chrome in workspace 4 with my work profile") == \
        ("browser.open", {"profile": "work", "workspace": "4"})  # F155: a plain window, no Google tab
    where = {"ws": "1"}
    window = lambda: Window("0xc", "google-chrome", "Google - Google Chrome", where["ws"], False, 0, False, 0)  # noqa: E731
    monkeypatch.setattr(hyprland, "windows", lambda hidden=False: [window()])
    monkeypatch.setattr(hyprland, "find", lambda address: window())
    monkeypatch.setattr(hyprland, "move_to_workspace", lambda w, ws: where.update(ws=ws))
    monkeypatch.setattr(hyprland, "go_to_workspace", lambda ws: None)
    browser._place("Google", "4")
    assert where["ws"] == "4"
    monkeypatch.setattr(hyprland, "move_to_workspace", lambda w, ws: None)  # a move that doesn't happen is said
    where["ws"] = "1"
    with pytest.raises(RuntimeError, match="didn't move"):
        browser._place("Google", "4")


def test_open_chrome_with_no_site_opens_only_a_window_never_a_google_tab(monkeypatch):
    """F155 (11-24 22:21): "open Chrome with my work profile" opened the window and a Google tab on top of it."""
    launched, tabs, moved = [], [], []
    shown = [Window("0xa", "google-chrome", "Old", "1", False, 0, False, 1)]
    class Work:  # a stand-in for the Work profile
        directory, browser, label, name = "Profile 1", "chrome", "Work", "Work"

    def launch(directory, kind="chrome"):
        launched.append(directory)
        address = f"0x{len(shown) + 10:x}"  # a new window each time
        shown.insert(0, Window(address, "google-chrome", "New Tab - Google Chrome", "1", False, 0, False, 0))
    monkeypatch.setattr(browser, "profile_for", lambda words, control=True: Work)
    monkeypatch.setattr(obu, "launch", launch)
    monkeypatch.setattr(obu, "open_tab", lambda directory, url: tabs.append(url))
    monkeypatch.setattr(hyprland, "windows", lambda hidden=False: list(shown))
    monkeypatch.setattr(hyprland, "move_to_workspace", lambda w, ws: moved.append((w.address, ws)))
    monkeypatch.setattr(hyprland, "go_to_workspace", lambda ws: None)

    assert browser._open({"profile": "work"}) == "Opened Chrome in Work."
    assert browser._open({"profile": "work", "workspace": "4"}) == "Opened Chrome in Work on workspace 4."
    assert launched == ["Profile 1", "Profile 1"] and tabs == []  # no tab, so no google.com
    assert moved == [("0xc", "4")] and browser._opened({"profile": "work"}, None)

    monkeypatch.setattr(obu, "launch", lambda directory, kind="chrome": None)  # Chrome never shows a window
    monkeypatch.setattr(browser.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError, match="didn't open a window"):
        browser._open({"profile": "work"})


def test_screen_point_is_a_registered_gate_action_that_names_what_it_clicks():
    spec = registry.get("screen.point")
    assert spec.describe({"label": "Join now"}) == 'click "Join now" on the screen'
    assert spec.risk_of({"label": "Join now"}) == "change" and spec.risk_of({"label": "Delete"}) == "always"
    assert Action("screen.point", {"x": 1, "y": 1}, "voice").kind == "screen.point"


def test_the_agents_picture_has_a_readable_grid_and_is_a_valid_png():
    """From Auren: a labelled grid every 50 px so the model reads positions instead of guessing (no image
    library: numpy draws it, zlib writes the PNG)."""
    import struct
    import zlib

    import numpy as np

    rgb = np.zeros((120, 260, 3), np.uint8)
    screen._draw_grid(rgb)
    assert rgb[60, 50].tolist() != [0, 0, 0] and rgb[60, 75].tolist() == [0, 0, 0]  # a line at 50, none at 75
    assert (rgb[0:14, 90:120] == [255, 230, 0]).all(axis=2).any()  # the "100" label is drawn near x = 100
    png = screen._png(rgb)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack(">II", png[16:24])
    idat = png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8]
    raw = zlib.decompress(idat)
    assert (width, height) == (260, 120) and len(raw) == 120 * (1 + 260 * 3)


# ---------- YouTube: "play the second result" (live 2026-11-21 11:25) ----------

def test_play_the_second_result_is_a_rule():
    for said in ("play the second result", "play the second result in youtube", "watch the second video"):
        assert rules.match(said) == ("browser.result", {"n": 2})


def test_youtube_results_are_real_videos_and_the_second_one_plays(monkeypatch):
    """Live: the generic list counted the first song's "Mix" playlist as result 2 (its link differs only in a
    tracking parameter), so "the second result" played the first song again. YouTube's own list is used now."""
    from jarvis.actions import browser_agent
    from jarvis.browser import look

    scripts = []

    def evaluate(profile, tab, script, timeout=15.0):
        scripts.append(script)
        if script == "location.href":
            return "https://www.youtube.com/results?search_query=tum+hi+ho"
        if script == "document.title":  # F83: the page Jarvis is on is noted after it opens
            return "Tum Hi Ho 8K - YouTube"
        assert script == look.YOUTUBE_RESULTS
        return [{"text": "Tum Hi Ho full song", "href": "https://www.youtube.com/watch?v=Umqb9KENgmk"},
                {"text": "Tum Hi Ho 8K", "href": "https://www.youtube.com/watch?v=81qmmlsIE3k"}]

    went = []
    monkeypatch.setattr(obu, "evaluate", evaluate)
    monkeypatch.setattr(obu, "navigate", lambda p, t, url: went.append(url))
    monkeypatch.setattr(obu, "wait_ready", lambda p, t: True)
    assert browser_agent._open_result("Default", 9, {"n": 2}) == "Playing Tum Hi Ho 8K."
    assert went == ["https://www.youtube.com/watch?v=81qmmlsIE3k"]
    assert "start_radio" in look.YOUTUBE_RESULTS  # a Mix (radio) lockup is never a result


def test_pause_the_video_pauses_youtube_when_no_media_player_shows(monkeypatch):
    """Live 11-21 11:42: "pause the video" failed with "no media player is open" while YouTube played."""
    from jarvis.hands import media

    monkeypatch.setattr(media, "players", lambda: [])
    assert rules.match("pause the video") == ("web.youtube", {"op": "pause"})
    monkeypatch.setattr(media, "players", lambda: ["chromium"])
    assert rules.match("pause the video") == ("media.control", {"op": "pause"})
