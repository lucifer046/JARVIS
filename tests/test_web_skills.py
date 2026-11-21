"""Site skills and recipes (v1.23): search pages, the shopping stop, Gmail rows, YouTube and call controls,
recipes saved and replayed (and retired), and their rules. No real Chrome: the browser modules are faked."""

import pytest

from jarvis.actions import browser, browser_agent, browser_recipes, registry, web_skills
from jarvis.brain.fastpath import rules
from jarvis.browser import act, look, obu, page, skills
from jarvis.browser import share as call_site

# ---------- search pages and the shopping stop ----------


@pytest.mark.parametrize("site, query, sort, url", [
    ("youtube", "lofi beats", "", "https://www.youtube.com/results?search_query=lofi+beats"),
    ("flipkart", "earbuds", "price", "https://www.flipkart.com/search?q=earbuds&sort=price_asc"),
    ("amazon", "usb hub", "rating", "https://www.amazon.in/s?k=usb+hub&s=review-rank"),
    ("gmail", "from:rekha", "", "https://mail.google.com/mail/u/0/#search/from%3Arekha"),
])
def test_search_urls(site, query, sort, url):
    assert skills.search_url(site, query, sort) == url


def test_unknown_sites_and_sorts_are_refused_with_what_is_known():
    with pytest.raises(ValueError, match="youtube"):
        skills.search_url("myspace", "x")
    with pytest.raises(ValueError, match="sorted"):
        skills.search_url("wikipedia", "x", "price")


def test_the_shopping_stop_refuses_carts_and_buying_but_not_browsing():
    assert skills.shopping_stop("https://www.amazon.in/dp/x", 'button "Add to Cart"')
    assert skills.shopping_stop("https://www.flipkart.com/x", 'button "BUY NOW"')
    assert not skills.shopping_stop("https://www.flipkart.com/x", 'link "boAt Airdopes 141"')
    assert not skills.shopping_stop("https://example.com/", 'button "Buy now"')  # only on shopping sites


def test_a_click_on_add_to_cart_is_denied_whatever_the_level(monkeypatch):
    page.snapshot([{"nodeId": "1", "role": {"value": "button"}, "name": {"value": "Add to Cart"},
                    "backendDOMNodeId": 5}], "Default", 7, "Item", "https://www.amazon.in/dp/B0")
    assert registry.get("browser.click").risk_of({"target": "1"}) == "deny"


def test_gmail_rows_are_summarised_with_the_unread_count():
    rows = [{"from": "Rekha", "subject": "Lab report", "snippet": "due Friday", "when": "2:15 pm", "unread": True},
            {"from": "Bank", "subject": "OTP", "snippet": "Your OTP is 123456", "when": "1 pm", "unread": False}]
    text = skills.gmail_summary(rows)
    assert text.startswith("1 unread of the 2 shown.") and "• Rekha: Lab report (2:15 pm)" in text


def test_gmail_rows_lose_their_secrets(monkeypatch):
    monkeypatch.setattr(obu, "evaluate", lambda *a, **k: [{"from": "Bank", "subject": "x", "unread": False,
                                                             "snippet": "Your OTP is 482913", "when": "now"}])
    assert "482913" not in skills.gmail_rows("Default", 1)[0]["snippet"]


# ---------- YouTube and the call ----------

def test_youtube_steps_say_what_they_did_and_refuse_unknown_ones(monkeypatch):
    monkeypatch.setattr(obu, "evaluate", lambda p, t, script, **k: "Playing at 1.5x." if "playbackRate" in script
                        else None)
    assert skills.youtube("Default", 1, "speed", 1.5) == "Playing at 1.5x."
    with pytest.raises(LookupError, match="no video"):
        skills.youtube("Default", 1, "pause")
    with pytest.raises(ValueError):
        skills.youtube("Default", 1, "dance")


def snapshot_with(*names):
    """A call page with these buttons."""
    return page.snapshot([{"nodeId": str(i), "role": {"value": "button"}, "name": {"value": n},
                           "backendDOMNodeId": 100 + i} for i, n in enumerate(names)], "Default", 9)


@pytest.mark.parametrize("names, op, found", [
    (("Turn off microphone (ctrl + d)", "Leave call"), "mute", "Turn off microphone (ctrl + d)"),  # Meet
    (("Unmute", "Start Video"), "unmute", "Unmute"),  # Zoom web
    (("Turn camera off", "Leave"), "camera_off", "Turn camera off"),  # Teams
    (("Disconnect",), "leave", "Disconnect"),  # Discord
    (("Mute notifications",), "mute", None),  # not the call's mic
])
def test_call_controls_are_found_by_name_on_every_site(names, op, found):
    snap = snapshot_with(*names)
    ref = skills.call_control(snap, op)
    assert (snap.labels[ref].split(" ", 1)[1].strip('"') if ref else None) == found


def test_muting_checks_the_button_changed(monkeypatch):
    state = {"muted": False}
    monkeypatch.setattr(call_site, "call_tabs", lambda: [("Default", 9, "https://meet.google.com/x", "meet")])
    monkeypatch.setattr(obu, "session_tabs", lambda p: [])
    monkeypatch.setattr(call_site, "claim", lambda p, t: None)
    released = []
    monkeypatch.setattr(call_site, "release", lambda p, t: released.append(t))
    monkeypatch.setattr(obu, "cdp", lambda *a, **k: {"nodes": [
        {"nodeId": "1", "role": {"value": "button"}, "backendDOMNodeId": 7,
         "name": {"value": "Turn on microphone" if state["muted"] else "Turn off microphone"}}]})
    monkeypatch.setattr(act, "click", lambda p, t, n: state.update(muted=True))
    monkeypatch.setattr(web_skills.time, "sleep", lambda s: None)
    assert registry.get("web.call").run({"op": "mute"}) == "Muted." and released == [9]
    assert registry.get("web.call").run({"op": "mute"}) == "Already muted."


def test_leaving_the_call_asks():
    assert registry.get("web.call").risk_of({"op": "leave"}) == "loss"
    assert registry.get("web.call").risk_of({"op": "mute"}) == "change"


# ---------- recipes ----------

@pytest.fixture
def recorded(monkeypatch):
    """A finished browser task: typed into Search, then clicked Go, on a portal."""
    browser_agent.TASK.update(start="https://portal.example/", steps=[
        {"do": "type", "role": "searchbox", "name": "Search", "text": "attendance", "submit": False},
        {"do": "click", "role": "button", "name": "Go"}])
    return browser_agent.TASK


def fake_portal(monkeypatch, buttons=("Go",), changes=True):
    """A portal page with a search box and these buttons; returns what was done to it."""
    done = {"typed": [], "clicked": [], "state": 0}
    nodes = [{"nodeId": "1", "role": {"value": "searchbox"}, "name": {"value": "Search"}, "backendDOMNodeId": 1}]
    nodes += [{"nodeId": str(i + 2), "role": {"value": "button"}, "name": {"value": b}, "backendDOMNodeId": i + 2}
              for i, b in enumerate(buttons)]
    monkeypatch.setattr(browser, "_open", lambda a: browser.CURRENT.update(profile="Default", tab=4) or "Opened.")
    monkeypatch.setattr(obu, "cdp", lambda *a, **k: {"nodes": nodes})
    monkeypatch.setattr(obu, "wait_ready", lambda *a, **k: True)
    monkeypatch.setattr(obu, "evaluate", lambda *a, **k: "Attendance")
    monkeypatch.setattr(look, "fingerprint", lambda p, t: str(done["state"]))
    monkeypatch.setattr(act, "type_into", lambda p, t, n, text: done["typed"].append(text))

    def click(p, t, n):
        done["clicked"].append(n)
        done["state"] += 1 if changes else 0
    monkeypatch.setattr(act, "click", click)
    return done


def test_a_task_is_saved_and_replayed_by_role_and_name(recorded, monkeypatch):
    assert registry.get("browser.recipe_save").run({"name": "Check Attendance!"}) == \
        'Remembered "check attendance": 2 steps.'
    done = fake_portal(monkeypatch)
    assert registry.get("browser.recipe_run").run({"name": "check attendance"}).startswith('Done "check attendance"')
    assert done["typed"] == ["attendance"] and done["clicked"] == [2]
    assert "check attendance (2 steps, starts at portal.example/)" in registry.get("browser.recipes").run({})


def test_a_missing_control_stops_the_replay_and_two_failures_retire_it(recorded, monkeypatch):
    registry.get("browser.recipe_save").run({"name": "attendance"})
    fake_portal(monkeypatch, buttons=("Submit",))  # the site renamed "Go"
    with pytest.raises(RuntimeError, match="step 2 .* isn't on the page"):
        registry.get("browser.recipe_run").run({"name": "attendance"})
    with pytest.raises(RuntimeError, match="forgot it"):
        registry.get("browser.recipe_run").run({"name": "attendance"})
    assert browser_recipes.load() == {}


def test_a_step_that_changes_nothing_fails_the_replay(recorded, monkeypatch):
    registry.get("browser.recipe_save").run({"name": "attendance"})
    fake_portal(monkeypatch, changes=False)
    with pytest.raises(RuntimeError, match="changed nothing"):
        registry.get("browser.recipe_run").run({"name": "attendance"})


def test_nothing_to_remember_is_said():
    browser_agent.TASK.update(start="", steps=[])
    with pytest.raises(LookupError, match="no browser task"):
        registry.get("browser.recipe_save").run({"name": "x"})


def test_a_recipe_that_presses_send_asks_every_time(monkeypatch):
    browser_agent.TASK.update(start="https://mail.example/", steps=[{"do": "click", "role": "button", "name": "Send"}])
    registry.get("browser.recipe_save").run({"name": "mail it"})
    assert registry.get("browser.recipe_run").risk_of({"name": "mail it"}) == "always"


# ---------- rules ----------

@pytest.mark.parametrize("said, expected", [
    ("search lofi beats on youtube", ("web.search", {"site": "youtube", "query": "lofi beats"})),
    ("search flipkart for earbuds sorted by price", ("web.search", {"site": "flipkart", "query": "earbuds",
                                                                    "sort": "price"})),
    ("check my email", ("web.page", {"site": "gmail", "name": "inbox"})),
    ("what's on my calendar today", ("web.page", {"site": "calendar", "name": "today"})),
    ("play at 1.5x speed", ("web.youtube", {"op": "speed", "value": 1.5})),
    ("go back 30 seconds", ("web.youtube", {"op": "seek", "value": -30})),
    ("skip the ad", ("web.youtube", {"op": "skip_ad"})),
    ("mute me", ("web.call", {"op": "mute"})),
    ("leave the call", ("web.call", {"op": "leave"})),
    ("remember this as attendance", ("browser.recipe_save", {"name": "attendance"})),
    ("run recipe attendance", ("browser.recipe_run", {"name": "attendance"})),
    ("normal speed", ("jarvis.setting", {"key": "voice.speed", "value": 1.0})),  # Jarvis's voice, not the video
])
def test_skill_rules(said, expected):
    assert rules.match(said) == expected


# ---------- the Screen & browser page ----------

def test_the_page_data_says_plainly_when_browser_control_is_unavailable():
    from jarvis.services import browser as service

    found = service.page_status()  # tests block Open Browser Use
    assert "open-browser-use" in found["problem"] and found["tabs"] == [] and found["picker"] in (
        "installed", "not-installed", "no-portal")
