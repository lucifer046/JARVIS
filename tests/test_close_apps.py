"""Closing every app with exceptions, on Linux and on a Mac (F452, F453).

F452 (the owner's log, 12-16 01:11): "close all the apps except the app in workspace 2" closed that app too: an
exception that wasn't an app's name was dropped. F453 (a friend's Mac, 12-17): "close all the apps" said there was
nothing to close, because the apps closed with their red button were still running in the Dock with no window.

Nothing here touches your desktop: windows, the Dock and quitting are faked. Every name is made up.
"""

import pytest

from jarvis.actions import desktop as desktop_actions  # noqa: F401  (importing registers the actions)
from jarvis.brain.fastpath import rules
from jarvis.core import platform
from jarvis.hands import apps, desktop, macos_apps
from jarvis.hands.desktop import Window


def window(address: str, app: str, workspace: str = "", title: str = "", pid: int = 0) -> Window:
    """One made-up window."""
    return Window(address, app, title or app, workspace, False, 0, False, 0, pid=pid)


@pytest.fixture
def linux(monkeypatch):
    """Three windows on three workspaces; Chrome is the app in front."""
    shown = [window("0xa", "google-chrome", "1"), window("0xb", "code", "2"), window("0xc", "spotify", "3")]
    monkeypatch.setattr(platform, "system", lambda: "linux")
    monkeypatch.setattr(desktop, "windows", lambda hidden=False: list(shown))
    monkeypatch.setattr(desktop, "active", lambda: shown[0])
    monkeypatch.setattr(apps, "installed", lambda: {
        "google-chrome": apps.App("google-chrome", "Google Chrome", "", {"google-chrome"}),
        "code": apps.App("code", "Visual Studio Code", "", {"code"}),
        "spotify": apps.App("spotify", "Spotify", "", {"spotify"})})
    return shown


def test_an_exception_can_be_a_workspace_this_app_or_an_app(linux):
    """F452: "the app in workspace 2", "workspace two", "this app" and an app's name are all kept."""
    for said in (["the app in workspace 2"], ["workspace two"], ["the apps on workspace 2"]):
        targets, kept = apps.everything(said)
        assert [w.address for w in kept] == ["0xb"] and [w.address for w in targets] == ["0xa", "0xc"], said
    assert [w.address for w in apps.everything(["this app"])[1]] == ["0xa"]  # Chrome is in front
    assert [w.address for w in apps.everything(["spotify", "workspace 1"])[1]] == ["0xa", "0xc"]


def test_an_exception_that_names_nothing_closes_nothing(linux):
    """F452: words that are no app, workspace or window stop the whole close, before anything is asked."""
    with pytest.raises(apps.UnknownKeep, match='"the blue one"'):
        apps.everything(["the blue one"])
    said = rules.match("close all the apps except the blue one")
    assert said[0] == "say" and "closed nothing" in said[1]["text"]
    assert rules.match("close all the apps except the app in workspace 2") == \
        ("windows.close_all", {"keep": ["the app in workspace 2"], "then": ""})


def test_the_read_back_says_what_stays_open(linux):
    """F452: the one question names what the exceptions keep."""
    said = desktop_actions._describe_close_all({"keep": ["workspace 2"]})
    assert said.startswith("close 2 windows on 2 workspaces") and "code stays open" in said.lower()


# ---------- F453: a Mac ----------

@pytest.fixture
def mac(monkeypatch):
    """A Mac: Notes has a window; Chrome, Music and Finder run in the Dock with none; quitting is written down."""
    shown = [window("41", "com.apple.Notes", pid=300)]
    dock = [{"name": "Notes", "app": "com.apple.Notes", "windows": 1},
            {"name": "Google Chrome", "app": "com.google.Chrome", "windows": 0},
            {"name": "Music", "app": "com.apple.Music", "windows": 0},
            {"name": "Finder", "app": "com.apple.finder", "windows": 0}]
    quit_, closed = [], []  # closing a window leaves its app in the Dock, as on a real Mac
    monkeypatch.setattr(platform, "system", lambda: "macos")
    monkeypatch.setattr(desktop, "windows", lambda hidden=False: [w for w in shown
                                                                  if w.app not in quit_ and w.address not in closed])
    monkeypatch.setattr(desktop, "running_apps", lambda: [a for a in dock if a["app"] not in quit_])
    monkeypatch.setattr(desktop, "active", lambda: shown[0])
    monkeypatch.setattr(desktop, "close", lambda w: closed.append(w.address))
    monkeypatch.setattr(macos_apps, "quit_app", quit_.append)
    monkeypatch.setattr(macos_apps, "installed", lambda: {
        "com.google.chrome": ("com.google.Chrome", "Google Chrome", "/Applications/Google Chrome.app"),
        "com.apple.music": ("com.apple.Music", "Music", "/System/Applications/Music.app"),
        "com.apple.notes": ("com.apple.Notes", "Notes", "/System/Applications/Notes.app")})
    monkeypatch.setattr(apps, "EVERYTHING_WAIT_S", 0.05)
    return quit_


def test_close_everything_on_a_mac_quits_the_apps_left_in_the_dock(mac):
    """F453: apps with no window (closed with the red button) are quit too; Finder never is (F388)."""
    said = desktop_actions._describe_close_all({"keep": []})
    assert "quit 3 apps in the Dock (Notes, Google Chrome, Music)" in said
    assert desktop_actions._close_all({"keep": []}) == "Closed 1 window. Quit Notes, Google Chrome, Music."
    assert "com.apple.finder" not in mac and "com.apple.Music" in mac


def test_except_chrome_on_a_mac_keeps_chrome_running(mac):
    """F453: "close all the apps except Chrome" quits everything else and leaves Chrome open."""
    assert desktop_actions._close_all({"keep": ["chrome"]}) == "Closed 1 window. Quit Notes, Music."
    assert "com.google.Chrome" not in mac


def test_close_an_app_with_no_window_on_a_mac_quits_it(mac):
    """F453: "close Music" with Music only in the Dock used to say it isn't open."""
    assert apps.close_app(apps.find("music")) == "Quit Music (it was still running in the Dock)."
    assert mac == ["com.apple.Music"]


def test_linux_has_no_dock_to_quit(linux):
    """F453 changes nothing on Linux: a window there is its app."""
    assert apps.dock_apps_to_quit([]) == [] and apps.quit_dock_apps([]) == []


# ---------- F454: YouTube tabs ----------

def test_youtube_means_youtube_not_youtube_music():
    """F454 (12-16 21:16): "close YouTube" closed the YouTube Music tab too; www. and m. still count."""
    from jarvis.actions import browser

    assert browser.on_site("https://www.youtube.com/watch?v=x", "youtube.com")
    assert browser.on_site("https://m.youtube.com/", "youtube.com")
    assert not browser.on_site("https://music.youtube.com/", "youtube.com")


def test_close_the_youtube_tab_is_a_rule_for_its_tabs(monkeypatch):
    """F454: "close the YouTube tab" went to Claude; now it closes the YouTube tabs in Chrome (a web app's site)."""
    monkeypatch.setattr(apps, "find", lambda name: apps.App("youtube", "YouTube", "", set(), "youtube.com")
                        if name == "youtube" else None)
    for said in ("close the youtube tab", "close youtube tab", "close all the youtube tabs"):
        assert rules.match(said) == ("app.close", {"name": "YouTube", "tabs": True}), said
    assert rules.match("close the shopping list tab") is None  # not a web app: Claude decides


def test_switch_to_the_youtube_tab_picks_youtube_over_youtube_music(monkeypatch):
    """F454 (12-16 21:15): "switch to YouTube tab" with YouTube Music open too said "several tabs match"; the tab on
    youtube.com itself is the one meant."""
    from jarvis.actions import browser
    from jarvis.browser import obu

    tabs = [{"id": 1, "title": "YouTube Music", "url": "https://music.youtube.com/"},
            {"id": 2, "title": "Relaxing music - YouTube", "url": "https://www.youtube.com/watch?v=x"}]
    brought = []
    monkeypatch.setattr(obu, "connected", lambda: [{"directory": "Profile 1"}])
    monkeypatch.setattr(obu, "user_tabs", lambda directory: tabs)
    monkeypatch.setattr(obu, "session_tabs", lambda directory: [])
    monkeypatch.setattr(obu, "cdp", lambda directory, tab, method, **kw: brought.append(tab))
    monkeypatch.setattr(browser.tab_lane, "claim", lambda *a: None)
    monkeypatch.setattr(browser.tab_lane, "release", lambda *a: None)
    with pytest.raises(LookupError, match="several tabs match"):
        browser.bring_tab(["youtube"])  # no site named: still never a guess
    assert browser.bring_tab(["youtube"], "youtube.com") == "Relaxing music - YouTube" and brought == [2]


# ---------- F455: the weather now (here with the other fixes from the 12-16 log) ----------

def test_the_temperature_is_said_not_searched(monkeypatch):
    """F455 (12-16 21:12): "what's the temperature right now in delhi" got "I can't read live weather" and a Google
    search. Now a rule asks Open-Meteo (faked here) and says it; the city is remembered for next time."""
    from jarvis.actions import research

    asked = []

    def fake(url, params):
        asked.append(params)
        if url == research.GEOCODE:
            return {"results": [{"name": "Delhi", "latitude": 28.6, "longitude": 77.2}]}
        return {"current": {"temperature_2m": 14.4, "apparent_temperature": 11.6, "weather_code": 0}}

    monkeypatch.setattr(research, "_get_json", fake)
    assert rules.match("what's the temperature right now in delhi") == ("weather.now", {"city": "delhi"})
    assert research._weather({"city": "delhi"}) == "In Delhi it's 14 degrees and clear; it feels like 12."
    assert research._weather({}).startswith("In Delhi")  # the last city asked
    assert asked[0] == {"name": "delhi", "count": 1}  # only the city's name is sent


# ---------- F456: minimized windows (a friend's Mac report, 12-17) ----------

def test_close_everything_counts_minimized_windows_but_not_the_scratchpad(monkeypatch):
    """F456: "close all the apps" said ok and left the minimized ones. On Linux a window Jarvis minimized is closed
    too; Omarchy's scratchpad and an already hidden Claude app window are left alone."""
    shown = [window("0xa", "code", "1")]
    hidden = shown + [window("0xb", "spotify", apps.MINIMIZED), window("0xc", "kitty", "special:scratchpad"),
                      window("0xd", "com.anthropic.claude", apps.MINIMIZED)]
    monkeypatch.setattr(platform, "system", lambda: "linux")
    monkeypatch.setattr(desktop, "windows", lambda hidden_=False, **kw: list(hidden if (hidden_ or kw.get("hidden"))
                                                                             else shown))
    assert [w.address for w in apps.everything([])[0]] == ["0xa", "0xb"]


def test_on_a_mac_finders_minimized_windows_are_closed_too(mac, monkeypatch):
    """F456: on a Mac every other app is quit (F453), but Finder never is: its minimized windows are closed."""
    finder = window("90", "com.apple.finder")
    real = desktop.windows
    monkeypatch.setattr(desktop, "windows", lambda hidden=False: real(hidden) + ([finder] if hidden else []))
    assert [w.address for w in apps.everything([])[0]] == ["41", "90"]


def test_a_minimized_mac_window_is_brought_back_before_its_close_button(monkeypatch):
    """F456: a minimized window's close button can't be pressed in the Dock: it is restored first."""
    from jarvis.hands import macos

    element = {"AXMinimized": True, "AXCloseButton": {}}
    done = []
    monkeypatch.setattr(macos, "_element", lambda w: element)
    monkeypatch.setattr(macos, "_ax_get", lambda e, a: e.get(a))
    monkeypatch.setattr(macos, "_ax_set", lambda e, a, v: done.append((a, v)) or e.__setitem__(a, v) or True)
    monkeypatch.setattr(macos, "_ax_press", lambda e, action: done.append(action) or True)
    macos.close(window("70", "com.apple.TextEdit"))
    assert done == [("AXMinimized", False), "AXPress"]


def test_quit_all_the_apps_is_the_same_instant_rule():
    """F457 (a friend's Mac, 12-17): "quit all the apps on my computer" went to Claude; it is close everything."""
    for said in ("quit all the apps", "quit all the apps on my computer", "exit everything"):
        assert rules.match(said) == ("windows.close_all", {"keep": [], "then": ""}), said


def test_close_everything_during_a_call_asks_instead_of_counting_down(linux, monkeypatch):
    """F459 (a friend's Mac, 12-17): close-all was counted down and done during a Meet call. While another app holds
    the mic, it asks yes or no even at "free"; with the mic free it counts down as before."""
    from jarvis.actions import policy, registry
    from jarvis.actions.registry import Action
    from jarvis.hands import media

    spec = registry.get("windows.close_all")
    monkeypatch.setattr(media, "mic_user", lambda: "Google Chrome input")
    verdict = policy.classify(Action("windows.close_all", {"keep": []}, "voice"), spec, "free")
    assert verdict.decision == "CONFIRM" and "microphone" in verdict.reason
    monkeypatch.setattr(media, "mic_user", lambda: "")
    assert policy.classify(Action("windows.close_all", {"keep": []}, "voice"), spec, "free").decision == "COUNTDOWN"


@pytest.mark.parametrize("said", ["Close", "close.", "Quit", "close please"])
def test_a_bare_close_asks_what_to_close(said):
    """F524 (12-21 18:41): a bare "Close" said on the phone went to Claude, which chose the PC's front window. With
    nothing named, Jarvis asks; "close this window" and "close <app>" are unchanged."""
    assert rules.match(said) == ("say", {"text": "Close what? Say the app's name, or close this window."})
    assert rules.match("close this window", last=None) != rules.match(said)
