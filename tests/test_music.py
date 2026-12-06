"""music.play (F333, F334): a song by name on YouTube Music, found, opened and really playing; the rules that send
"open YouTube Music and play …" there instead of to files; YouTube Music tabs counted by the player controls."""

import pytest

from jarvis.actions import music, registry
from jarvis.brain import orchestrator
from jarvis.brain.claude import tools as claude_tools
from jarvis.browser import obu, skills


@pytest.fixture
def ytmusic(monkeypatch):
    """A fake Chrome tab: the search page has a first result, the song page's player starts paused."""
    state = {"url": "", "plays": 0, "start_after": 1, "results": True}

    def fake_open(args):
        state["url"] = args["url"]
        music.browser.CURRENT.update(profile="Default", tab=5)
        return "Opened."

    def fake_evaluate(profile, tab, script, timeout=15.0, gesture=False):
        if script == music.FIRST_LINK["music"] or script == music.FIRST_LINK["youtube"]:
            return "https://music.youtube.com/watch?v=abc" if state["results"] else None
        if script == music.PLAY:
            state["plays"] += 1
            assert gesture  # F334: without a click's permission Chrome keeps it paused
            return "playing" if state["plays"] > state["start_after"] else "paused"
        if script == "document.title":
            return "Kesariya - YouTube Music"
        raise AssertionError(script)

    monkeypatch.setattr(music.browser, "_open", fake_open)
    monkeypatch.setattr(obu, "evaluate", fake_evaluate)
    monkeypatch.setattr(obu, "navigate", lambda p, t, url: state.update(url=url))
    monkeypatch.setattr(obu, "wait_ready", lambda p, t, timeout=15.0: True)
    monkeypatch.setattr(music.time, "sleep", lambda s: None)
    return state


def test_a_song_is_found_opened_and_really_playing(ytmusic):
    """F334 (12-06 13:20): the song loaded but sat paused; it is pressed until the player says it plays."""
    assert registry.get("music.play").run({"query": "kesariya"}) == "Playing Kesariya."
    assert ytmusic["url"] == "https://music.youtube.com/watch?v=abc" and ytmusic["plays"] == 2


def test_a_song_that_isnt_found_or_wont_start_is_said(ytmusic, monkeypatch):
    ytmusic["results"] = False
    monkeypatch.setattr(music, "RESULTS_S", 0.2)
    with pytest.raises(LookupError, match="didn't find"):
        registry.get("music.play").run({"query": "zzqx"})
    ytmusic.update(results=True, start_after=10**9)  # it never starts
    monkeypatch.setattr(music, "PLAYING_S", 0.2)
    with pytest.raises(RuntimeError, match="didn't start"):
        registry.get("music.play").run({"query": "kesariya"})


def test_the_rules_send_songs_to_music_and_files_stay_files():
    """F333 (12-06 13:19): "open YouTube Music and play <song> song" became a file search."""
    def rule(text):
        decision = orchestrator.decide(text)
        return decision.action, decision.args

    assert rule("open youtube music") == ("browser.open", {"url": "music.youtube.com"})
    assert rule("open youtube music and play kesariya song") == ("music.play", {"query": "kesariya"})
    assert rule("play kesariya on youtube music") == ("music.play", {"query": "kesariya"})
    assert rule("open youtube and play believer") == ("music.play", {"query": "believer", "site": "youtube"})
    assert rule("play arijit singh songs") == ("music.play", {"query": "arijit singh"})
    assert rule("play the music") == ("media.control", {"op": "play"})  # the player, not a song
    assert orchestrator.decide("play the song").tier in ("agent", "placeholder")  # Claude (no rule)
    assert orchestrator.decide("play the next song").action != "music.play"
    assert rule("open my budget pdf") == ("files.open", {"name": "budget"})


def test_claude_can_play_a_song_and_youtube_music_tabs_count_as_the_player(monkeypatch):
    """F333: Claude's web tool has op play; F334: "play the music" on a YouTube Music tab found no video."""
    assert claude_tools._web({"op": "play", "query": "kesariya"}) == ("music.play", {"query": "kesariya"})
    monkeypatch.setattr(obu, "connected", lambda: [{"directory": "Default"}])
    monkeypatch.setattr(obu, "user_tabs", lambda d: [{"id": 4, "url": "https://music.youtube.com/watch?v=abc"}])
    assert skills.youtube_tab() == ("Default", 4)
