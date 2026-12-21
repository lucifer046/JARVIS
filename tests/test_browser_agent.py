"""The browser agent (v1.22): L2/L3 actions, the anti-stuck guards, risk and pinning, the screenshot's way to
Claude, and the ordinal rules. The page is faked at the browser-module level; no Chrome is touched."""

import time

import pytest

from jarvis.actions import browser, browser_agent, registry
from jarvis.actions.gate import Outcome
from jarvis.brain.claude import mcp_server
from jarvis.brain.claude import tools as claude_tools
from jarvis.brain.fastpath import rules
from jarvis.browser import act, look, obu, page
from jarvis.core import config, paths


class FakePage:
    """One Jarvis tab whose state changes when something is clicked (unless `stuck`)."""

    def __init__(self):
        self.state, self.stuck, self.clicked, self.typed, self.secret = 0, False, [], [], False

    def fingerprint(self, profile, tab):
        return f"state {self.state}"

    def touch(self, what):
        self.clicked.append(what)
        if not self.stuck:
            self.state += 1


@pytest.fixture
def fake(monkeypatch):
    """A Jarvis tab and a page with two buttons; the agent's budgets start fresh."""
    tab = FakePage()
    browser.CURRENT.update(profile="Default", tab=7)
    monkeypatch.setattr(browser, "_current", lambda: ("Default", 7))
    monkeypatch.setattr(look, "fingerprint", tab.fingerprint)
    monkeypatch.setattr(obu, "wait_ready", lambda *a, **k: True)
    monkeypatch.setattr(obu, "evaluate", lambda *a, **k: "Title")
    monkeypatch.setattr(act, "click", lambda p, t, node: tab.touch(node))
    monkeypatch.setattr(act, "secret_field", lambda p, t, node: tab.secret)
    monkeypatch.setattr(look, "click_point", lambda p, t, x, y: tab.touch((x, y)))
    monkeypatch.setattr(look, "point_of_mark", lambda p, t, n: (10.0 * n, 20.0))
    monkeypatch.setattr(browser_agent.time, "sleep", lambda s: None)
    browser_agent.TASK.update(last=0.0, l2=0, l3=0, previous=None, unchanged=0)
    page.snapshot([{"nodeId": "1", "role": {"value": "button"}, "name": {"value": "Send"}, "backendDOMNodeId": 12},
                   {"nodeId": "2", "role": {"value": "button"}, "name": {"value": "Next"}, "backendDOMNodeId": 13}],
                  "Default", 7)
    return tab


def ref(name):
    """The target for a button: its label words (Auren's way)."""
    return name


# ---------- acting and the progress detector ----------

def test_a_click_reports_whether_the_page_changed(fake):
    assert registry.get("browser.click").run({"target": ref("Next")}).startswith("Clicked. The page changed")
    fake.stuck = True
    result = registry.get("browser.click").run({"mark": 3})
    assert "NO CHANGE" in result and "browser look" in result  # forced escalation to L3


def test_the_same_step_twice_is_refused(fake):
    registry.get("browser.click").run({"target": ref("Next")})
    with pytest.raises(PermissionError, match="exactly that"):
        registry.get("browser.click").run({"target": ref("Next")})


def test_the_step_budget_ends_a_loop(fake):
    for n in range(browser_agent.L3_BUDGET):
        registry.get("browser.click").run({"mark": n + 1})
    with pytest.raises(PermissionError, match="budget"):
        registry.get("browser.click").run({"mark": 99})


def test_a_new_task_after_a_pause_gets_a_fresh_budget(fake, monkeypatch):
    # long enough ago on any machine (a runner that booted a minute ago has a small monotonic clock)
    browser_agent.TASK.update(l3=browser_agent.L3_BUDGET, last=time.monotonic() - browser_agent.TASK_GAP_S - 1)
    assert registry.get("browser.click").run({"mark": 1}).startswith("Clicked")


# ---------- safety ----------

def test_risky_clicks_always_ask_and_ordinary_ones_dont(fake):
    spec = registry.get("browser.click")
    assert spec.risk_of({"target": ref("Send")}) == "always" and spec.risk_of({"target": ref("Next")}) == "change"
    assert spec.describe({"target": ref("Send")}) == 'click button "Send"'


def test_a_click_on_an_unknown_point_asks(fake, monkeypatch):
    monkeypatch.setattr(look, "label_at", lambda *a: "")
    assert registry.get("browser.click").risk_of({"x": 5, "y": 5}) == "always"


def test_jarvis_never_types_into_a_password_field(fake, monkeypatch):
    monkeypatch.setattr(obu, "cdp", lambda *a, **k: {})
    fake.secret = True
    with pytest.raises(PermissionError, match="password"):
        registry.get("browser.type").run({"target": ref("Next"), "text": "hunter2"})


@pytest.mark.parametrize("label, risky", [('button "Send"', True), ('button "Place order"', True),
                                          ('link "Sending data"', False), ('button "Next"', False)])
def test_risky_words(label, risky):
    assert browser_agent._risky(label) is risky


# ---------- results and looking ----------

def test_the_nth_result_is_opened_in_the_same_tab(fake, monkeypatch):
    went = []
    monkeypatch.setattr(look, "results", lambda p, t: [{"text": "One", "href": "https://a"},
                                                       {"text": "Two", "href": "https://b"}])
    monkeypatch.setattr(obu, "navigate", lambda p, t, url: went.append(url))
    assert registry.get("browser.result").run({"n": 2}) == "Opened Two." and went == ["https://b"]
    assert registry.get("browser.result").run({"n": -1}) == "Opened Two."
    with pytest.raises(LookupError, match="only 2"):
        registry.get("browser.result").run({"n": 5})


def test_the_first_row_of_an_app_list_is_opened_by_a_click(fake, monkeypatch):
    """F81: Gmail and Drive lists are rows with no link; the first row is clicked, and double-clicked if a
    single click opened nothing (Drive)."""
    rows = [{"text": "Coding Club - meeting", "row": 0}, {"text": "Other", "row": 1}]
    monkeypatch.setattr(look, "results", lambda p, t: rows)
    monkeypatch.setattr(look, "row_point", lambda p, t, i: (300.0, 210.0 + 50 * i))
    monkeypatch.setattr(obu, "navigate", lambda *a: pytest.fail("a row has no address to go to"))
    assert registry.get("browser.result").run({"n": 1}) == "Opened Coding Club - meeting."
    assert fake.clicked == [(300.0, 210.0)]
    fake.stuck, doubled = True, []  # a Drive-like list: one click only selects the row
    def double(p, t, x, y):
        doubled.append((x, y))
        fake.state = 9  # the double click opened it
    monkeypatch.setattr(look, "double_click_point", double)
    assert registry.get("browser.result").run({"n": 2}) == "Opened Other." and doubled == [(300.0, 260.0)]


def test_look_sends_a_picture_claude_can_see_and_the_mcp_server_deletes_it(fake, monkeypatch):
    shot = look.Look(b"\xff\xd8jpeg", 800, 600, [{"n": 1, "role": "button", "text": "Send", "x": 5, "y": 6}])
    monkeypatch.setattr(look, "look", lambda p, t: shot)
    text = registry.get("browser.look").run({})
    assert '[1] button "Send" at (5, 6)' in text and browser_agent.LAST_MARKS[1] == 'button "Send"'
    wrapped, _ = claude_tools.result_text([Outcome("done", text, kind="browser.look")])
    assert '<untrusted source="web page">' in wrapped and wrapped.rstrip().endswith(".jpg]")
    clean, picture = mcp_server.take_picture(wrapped)
    assert picture and "[image:" not in clean
    assert not list((paths.runtime_dir() / "looks").glob("*.jpg"))  # read once, then gone


def test_the_mcp_server_never_reads_a_picture_from_anywhere_else(tmp_path):
    other = tmp_path / "look-abcdef.jpg"
    other.write_bytes(b"secret")
    clean, picture = mcp_server.take_picture(f"done\n[image: {other}]")
    assert picture is None and other.exists()


def test_no_pictures_when_the_privacy_setting_says_never(fake):
    config.set_value("privacy.screen_to_cloud", "never")
    with pytest.raises(PermissionError, match="privacy"):
        registry.get("browser.look").run({})


# ---------- rules and the brain tool ----------

@pytest.mark.parametrize("said, n", [("open the first result", 1), ("click the third link", 3),
                                     ("open the last result", -1), ("open the 2nd result", 2)])
def test_ordinal_rules(said, n):
    assert rules.match(said) == ("browser.result", {"n": n})


def test_the_brain_tool_reaches_the_agent_actions():
    found = claude_tools.to_actions("browser", {"op": "click", "target": "4"})
    assert [(a.kind, a.args) for a in found] == [("browser.click", {"target": "4"})]
    found = claude_tools.to_actions("browser", {"op": "type", "mark": 2, "text": "hi", "submit": True})
    assert found[0].args == {"mark": 2, "text": "hi", "submit": True}


def test_an_item_is_named_by_its_number_or_by_words_of_its_label(fake):
    """Auren's way: "2", an old-style "s9:2", the exact label, part of it or its words all find the same button."""
    for words in ("2", "s9:2", "Next", "ne", "next"):
        fake.clicked.clear()
        browser_agent.TASK.update(previous=None)
        registry.get("browser.click").run({"target": words})
        assert fake.clicked == [13], words


def test_a_number_means_the_latest_read_and_a_missing_item_is_said(fake):
    with pytest.raises(LookupError, match="no item 9"):
        registry.get("browser.click").run({"target": "9"})
    with pytest.raises(LookupError, match="nothing on the page matches"):
        registry.get("browser.click").run({"target": "checkout"})
    assert fake.clicked == []


def test_a_click_by_words_still_asks_when_the_label_is_risky(fake):
    assert registry.get("browser.click").risk_of({"target": "send"}) == "always"
    assert registry.get("browser.click").risk_of({"target": "2"}) == "change"


def test_a_covered_element_gets_a_script_click_not_a_click_on_what_covers_it(monkeypatch):
    """Auren's aim: a real click would press the cookie banner on top; the element is clicked from the page instead."""
    calls = []
    monkeypatch.setattr(act, "aim_points", lambda p, t, node: [(10.0, 20.0), (5.0, 10.0)])
    monkeypatch.setattr(act, "covered", lambda *a: True)
    monkeypatch.setattr(act, "script_click", lambda p, t, node: calls.append(("script", node)))
    monkeypatch.setattr(obu, "cdp", lambda *a, **k: calls.append(("mouse",)) or {})
    act.click("Default", 7, 12)
    assert calls == [("script", 12)]


def test_an_uncovered_element_gets_a_real_click(monkeypatch):
    calls = []
    monkeypatch.setattr(act, "aim_points", lambda p, t, node: [(10.0, 20.0)])
    monkeypatch.setattr(act, "covered", lambda *a: False)
    monkeypatch.setattr(obu, "cdp", lambda p, t, method, params=None, **k: calls.append(method) or {})
    act.click("Default", 7, 12)
    assert calls == ["Input.dispatchMouseEvent"] * 3


def test_a_partly_covered_element_gets_a_real_click_on_its_free_part(monkeypatch):
    """Meet's share button needs a real gesture: a badge over its middle must not turn it into a script click."""
    calls = []
    monkeypatch.setattr(act, "aim_points", lambda p, t, node: [(10.0, 20.0), (5.0, 10.0), (15.0, 10.0)])
    monkeypatch.setattr(act, "covered", lambda p, t, node, x, y: (x, y) == (10.0, 20.0))
    monkeypatch.setattr(act, "script_click", lambda *a: calls.append("script"))
    monkeypatch.setattr(obu, "cdp", lambda p, t, method, params=None, **k: calls.append((method, params["x"])) or {})
    assert act.click("Default", 7, 12) == (5.0, 10.0)
    assert calls == [("Input.dispatchMouseEvent", 5.0)] * 3


def test_aim_points_are_the_middle_then_the_quarters(monkeypatch):
    def cdp(p, t, method, params=None, **k):
        return {"model": {"content": [0, 0, 40, 0, 40, 20, 0, 20]}} if method == "DOM.getBoxModel" else {}

    monkeypatch.setattr(obu, "cdp", cdp)
    assert act.aim_points("Default", 7, 12) == [(20, 10), (10, 5), (30, 5), (30, 15), (10, 15)]


def test_whole_words_win_over_part_of_a_word(fake):
    """"send" picks "Send message", not "Resend code" (which comes first on the page)."""
    page.snapshot([{"nodeId": "1", "role": {"value": "button"}, "name": {"value": "Resend code"},
                    "backendDOMNodeId": 21},
                   {"nodeId": "2", "role": {"value": "button"}, "name": {"value": "Send message"},
                    "backendDOMNodeId": 22},
                   {"nodeId": "3", "role": {"value": "link"}, "name": {"value": "खोजें"}, "backendDOMNodeId": 23}],
                  "Default", 7)
    assert page.latest().labels[page.target("send")] == 'button "Send message"'
    assert page.latest().labels[page.target("खोजें")] == 'link "खोजें"'
    assert page.latest().labels[page.target("esend")] == 'button "Resend code"'  # parts still work last


def test_a_point_click_is_never_recorded_under_the_next_page_s_name(fake, monkeypatch):
    recorded = []
    monkeypatch.setattr(browser_agent, "_record", recorded.append)
    monkeypatch.setattr(look, "label_at", lambda *a: 'button "On the next page"')
    registry.get("browser.click").run({"x": 5, "y": 5})
    assert recorded == []


# ---------- closing a tab by its site, and the tab "the first result" means (F494, F497) ----------

def test_a_tab_fits_its_site_or_its_title_words_never_a_neighbouring_site():
    yt = {"url": "https://www.youtube.com/watch?v=x", "title": "Lofi beats - YouTube"}
    music = {"url": "https://music.youtube.com/watch?v=y", "title": "Song - YouTube Music"}
    assert browser_agent.tab_matches(yt, "youtube") == 2 and browser_agent.tab_matches(yt, "lofi beats") == 1
    assert browser_agent.tab_matches(music, "youtube") == 1  # only its title: YouTube Music is another site (F454)
    assert browser_agent.tab_matches({"url": "https://x.com/home", "title": "Home / X"}, "x.com") == 2


def test_close_tab_closes_every_fitting_tab_and_checks_they_are_gone(monkeypatch):
    """F497 (12-21 00:42): "close YouTube" was said done after one Ctrl+W that reached another window."""
    tabs = {"Default": [{"id": 1, "url": "https://www.youtube.com/watch?v=a", "title": "A - YouTube"},
                        {"id": 2, "url": "https://web.whatsapp.com/", "title": "WhatsApp"}],
            "Profile 2": [{"id": 5, "url": "https://youtube.com/watch?v=b", "title": "B - YouTube"}]}
    monkeypatch.setattr(obu, "connected", lambda: [{"directory": d} for d in tabs])
    monkeypatch.setattr(obu, "user_tabs", lambda d: list(tabs[d]))
    monkeypatch.setattr(browser_agent.time, "sleep", lambda s: None)

    def close(directory, tab, method, timeout=5):
        tabs[directory] = [t for t in tabs[directory] if t["id"] != tab]
        return {}
    monkeypatch.setattr(obu, "cdp", close)
    said = registry.get("browser.close_tab").run({"target": "youtube"})
    assert said.startswith("Closed 2 tabs") and [t["id"] for t in tabs["Default"]] == [2]  # WhatsApp stays
    with pytest.raises(LookupError, match="no open tab"):
        registry.get("browser.close_tab").run({"target": "youtube"})
    tabs["Default"].append({"id": 9, "url": "https://www.youtube.com/watch?v=c", "title": "C - YouTube"})
    monkeypatch.setattr(obu, "cdp", lambda *a, **k: {})  # the tab won't close: said as it is, never "closed"
    with pytest.raises(RuntimeError, match="still open"):
        registry.get("browser.close_tab").run({"target": "youtube"})


def test_the_first_result_means_the_page_jarvis_just_opened_not_chromes_blank_tab(monkeypatch):
    """F494 (12-21 00:41): YouTube opened on an empty workspace; the New Tab page in front was tried instead."""
    browser.CURRENT.update(profile="Default", tab=7, at=time.monotonic())
    monkeypatch.setattr(obu, "session_tabs", lambda p: [{"id": 7}])
    monkeypatch.setattr(browser, "front_tab", lambda: ("Default", 3, "chrome://newtab/"))
    assert browser_agent._results_tab() == ("Default", 7, False)
    browser.CURRENT.update(at=time.monotonic() - 600)  # long ago: the tab in front, but never Chrome's own page
    monkeypatch.setattr(browser_agent, "_tab", lambda: ("Default", 7))
    assert browser_agent._results_tab() == ("Default", 7, False)
    monkeypatch.setattr(browser, "front_tab", lambda: ("Default", 4, "https://www.youtube.com/results?q=x"))
    assert browser_agent._results_tab() == ("Default", 4, True)


def test_a_page_key_can_be_any_key_or_shortcut():
    """D331: the page agent knew seven keys; Delete, Ctrl+A, Shift+Tab, F5 … are keyboard facts, not choices."""
    assert act.key_event("Ctrl+A") == ("a", "KeyA", 65, 2)
    assert act.key_event("shift+tab") == ("Tab", "Tab", 9, 8)
    assert act.key_event("Delete")[:3] == ("Delete", "Delete", 46) and act.key_event("f5")[2] == 116
    with pytest.raises(ValueError):
        act.key_event("hyper+jump")


def test_jarvis_works_in_your_meet_tab_and_gives_it_back(monkeypatch):
    """F526 (12-21 19:10): asked to reply in the Meet chat, Claude read the chat but could not type in it: the page
    steps acted only on tabs Jarvis opened. browser.use claims the tab of yours that fits (site or title words), the
    page steps then act on it, and it is given back when the request ends. WhatsApp Web is never one (D204)."""
    from jarvis.browser import share as tab_lane

    tabs = {"Default": [{"id": 4, "url": "https://meet.google.com/abc-defg-hij", "title": "Meet - abc-defg-hij"},
                        {"id": 6, "url": "https://web.whatsapp.com/", "title": "WhatsApp"}]}
    claimed, released = [], []
    monkeypatch.setattr(obu, "connected", lambda: [{"directory": d} for d in tabs])
    monkeypatch.setattr(obu, "user_tabs", lambda d: list(tabs[d]))
    monkeypatch.setattr(obu, "session_tabs", lambda p: [])
    monkeypatch.setattr(tab_lane, "claim", lambda p, t: claimed.append(t))
    monkeypatch.setattr(tab_lane, "release", lambda p, t: released.append(t))
    said = registry.get("browser.use").run({"tab": "meet"})
    assert said.startswith('Working in your tab "Meet - abc-defg-hij"') and claimed == [4]
    assert (browser.CURRENT["profile"], browser.CURRENT["tab"]) == ("Default", 4)  # read, click and type act on it
    browser_agent.give_back()
    browser_agent.give_back()  # once only
    assert released == [4] and browser_agent.YOURS["tab"] == 0
    with pytest.raises(LookupError, match="no open tab"):
        registry.get("browser.use").run({"tab": "whatsapp"})  # never WhatsApp Web
    tabs["Default"].append({"id": 8, "url": "https://meet.google.com/xyz", "title": "Meet - xyz"})
    with pytest.raises(LookupError, match="several tabs"):
        registry.get("browser.use").run({"tab": "meet"})


def test_the_brain_can_name_your_tab_and_the_old_call_chat_reader_is_gone():
    """D338: browser op use (tab) reaches browser.use; the Meet-only chat reader (web.call_chat) is removed: the
    page steps read and write a call's chat like any page. The brain is told to try the other way before it gives up,
    and how to write for the user."""
    from jarvis.brain.claude import prompts
    from jarvis.brain.claude import tools as claude_tools

    action = claude_tools.to_actions("browser", {"op": "use", "tab": "meet"})[0]
    assert (action.kind, action.args) == ("browser.use", {"tab": "meet"})
    assert "web.call_chat" not in {spec.kind for spec in registry.specs()}
    text = " ".join(prompts.system_prompt().split())
    assert "try the other way before you give up" in text and "Never promise, accept, agree to plans" in text
