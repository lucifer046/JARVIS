"""Play a song by name on YouTube Music (or YouTube), in Jarvis's own Chrome tab (F333, F334).

    music.play  {query, site?}   "play Kesariya", "open YouTube Music and play Kesariya" -> it is found and playing

Why its own action: on 12-06 "open YouTube Music and play <song>" was taken for a file called "youtube music and
play …", "play <song>" made Claude try the player of a video that wasn't open, and when a search and a click did
load the song, it sat paused: Chrome doesn't start a video in a tab nobody has clicked. This does the whole thing in
one step and says so only when the song is really playing.

Steps: open the site's search page (a Jarvis tab, reused when one is on that site), take the first song's watch
link from the results, open it, then press play with a click's permission (obu.evaluate gesture) until the
player says it is playing.
"""

import time
from urllib.parse import quote_plus

from jarvis.actions import browser
from jarvis.actions.registry import Spec, progress, register
from jarvis.browser import obu

SEARCH = {"music": "https://music.youtube.com/search?q=", "youtube": "https://www.youtube.com/results?search_query="}
SITE_NAMES = {"music": "YouTube Music", "youtube": "YouTube"}
RESULTS_S = 8.0  # the results are drawn a moment after the page loads (YouTube Music's take 2-4 s)
PLAYING_S = 8.0  # how long the song may take to start after its page opens
# The first song's watch link on each site's results page, made absolute. YouTube Music lists the top result first;
# on YouTube the first video in the list (ads and Shorts are other elements, so they are passed over)
FIRST_LINK = {
    "music": "(() => { const a = document.querySelector('ytmusic-card-shelf-renderer a[href*=\"watch?v=\"], "
             "ytmusic-responsive-list-item-renderer a[href*=\"watch?v=\"]'); "
             "return a ? new URL(a.getAttribute('href'), location.href).href : null; })()",
    "youtube": "(() => { const a = document.querySelector('ytd-video-renderer a#video-title[href*=\"watch?v=\"]'); "
               "return a ? new URL(a.getAttribute('href'), location.href).href : null; })()",
}
# press play when paused; say whether the player is playing now
PLAY = ("(() => { const v = document.querySelector('video'); if (!v) return null; if (v.paused) v.play(); "
        "return v.paused ? 'paused' : 'playing'; })()")


SITE_TITLES = ("", "YouTube Music", "YouTube")  # a tab title that is only the site's name: no song in it yet


def site_of(args: dict) -> str:
    """"music" (YouTube Music, the default) or "youtube" from the action's site argument."""
    return "youtube" if str(args.get("site") or "").strip().lower() in ("youtube", "yt") else "music"


def _wait_for(profile: str, tab: int, script: str, seconds: float, gesture: bool = False, want=None):
    """Run `script` every 0.5 s until it returns something (or `want`, when given); the last answer, or None."""
    end, said = time.monotonic() + seconds, None
    while time.monotonic() < end:
        try:
            said = obu.evaluate(profile, tab, script, timeout=5, gesture=gesture)
        except obu.Unavailable:  # the page is still changing over
            said = None
        if said is not None and (want is None or said == want):
            return said
        time.sleep(0.5)
    return said


TITLE_WAIT_S = 2.0  # F426: the song's page sets its title a moment after the song starts


def title_of(profile: str, tab: int) -> str:
    """The song's name from the tab title, without the site's own suffix. F426 (12-12): "Playing YouTube Music.":
    right after the song starts the title can still be the site's own name, so that is waited out (up to
    TITLE_WAIT_S); still only the site's name then: '' (the caller says the song as asked)."""
    end = time.monotonic() + TITLE_WAIT_S
    while True:
        title = str(obu.evaluate(profile, tab, "document.title", timeout=5) or "").strip()
        for suffix in (" - YouTube Music", " - YouTube"):
            title = title.removesuffix(suffix)
        title = title.strip()
        if title not in SITE_TITLES or time.monotonic() >= end:
            return "" if title in SITE_TITLES else title
        time.sleep(0.25)


def _play(args: dict) -> str:
    """Find the song and start it. Raises LookupError when nothing is found, RuntimeError when it won't play."""
    query, site = str(args.get("query") or "").strip(), site_of(args)
    if not query:
        raise ValueError("which song should I play?")
    # 1. the search page, in a Jarvis tab of the chosen profile
    progress(f"Looking for {query} on {SITE_NAMES[site]}.")
    browser._open({"url": SEARCH[site] + quote_plus(query),
                   **({"profile": args["profile"]} if args.get("profile") else {})})
    profile, tab = browser.CURRENT["profile"], browser.CURRENT["tab"]
    # 2. the first song's own page
    link = _wait_for(profile, tab, FIRST_LINK[site], RESULTS_S)
    if not link:
        raise LookupError(f"I didn't find {query} on {SITE_NAMES[site]}")
    obu.navigate(profile, tab, str(link))
    obu.wait_ready(profile, tab)
    # 3. play, with a click's permission, until the player says so (it may need a moment to load the song)
    if _wait_for(profile, tab, PLAY, PLAYING_S, gesture=True, want="playing") != "playing":
        raise RuntimeError(f"I opened {title_of(profile, tab) or query}, but it didn't start. Say play to try again")
    return f"Playing {title_of(profile, tab) or query}."


register(Spec(kind="music.play", title="Play a song by name on YouTube Music", risk="change", run=_play,
              describe=lambda a: f"play {a.get('query', '')} on {SITE_NAMES[site_of(a)]}",
              args={"query": "the song (and singer), e.g. Kesariya Arijit Singh",
                    "site": "optional: music (YouTube Music, the default) or youtube",
                    "profile": "optional: Chrome profile name"},
              example={"query": "jarvis usertest no such song zzqx"}))
