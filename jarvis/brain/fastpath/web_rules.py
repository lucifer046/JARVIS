"""T0 rules for the web (v1.20-v1.23): pages in the right Chrome profile, searches, tabs, results, site skills
(Gmail, Calendar, YouTube, the call), recipes and screen sharing. Split out of rules.py (its size limit); same
contract: a WHOLE normalised request -> (action kind, args), or None, in well under a millisecond, never guessing.

    match("open github com", "open github.com in work profile")  -> ("browser.open", {"url": "github.com", …})
    match("share my screen", "share my screen")                   -> ("share.start", {"surface": "screen"})

`t` is the normalised text (control.normalise), `text` the raw words: addresses come from the raw text because
normalise() turns "github.com" into "github com".
"""

import re

from jarvis.hands import apps  # F454: "close the YouTube tab" names a web app

_DOMAIN = re.compile(r"\b((?:https?://)?[\w\-]+(?:\.[\w\-]+)*\.[a-z]{2,}(?:/\S*)?)", re.I)
_PROFILE = r"(?: (?:in|on|with) (?:my |the )?(.+?) (?:profile|chrome))?"
# endings that are files, not websites, even when they are also country domains (.md = Moldova, .py = Paraguay)
_FILE_ENDINGS = {"md", "txt", "py", "pdf", "json", "toml", "sh", "js", "ts", "png", "jpg", "jpeg", "csv", "docx",
                 "xlsx", "pptx", "zip", "mp3", "mp4", "log", "yaml", "yml", "html", "rs", "go", "c", "cpp"}
_MEETING = r"(?:meeting|meet|lecture|class|session|call|standup|stand up)"  # v1.41: what a join names


def _browser(t: str, text: str):
    """Rule group 3c (v1.20): web pages in the right Chrome profile, searches, tabs and profiles.
    The address comes from the raw text (normalise() turns "github.com" into "github com")."""
    if found := re.fullmatch(rf"(?:open|go to|visit|show me) (?:the )?(?:website |site |page )?(.+?){_PROFILE}", t):
        domain = _DOMAIN.search(text)
        if domain and domain.group(1).split("/")[0].rsplit(".", 1)[-1].lower() in _FILE_ENDINGS:
            domain = None  # "open the readme.md" is a file
        if domain and re.sub(r"\W", "", found.group(1)) in re.sub(r"\W", "", domain.group(1).lower()):
            return "browser.open", {"url": domain.group(1), **({"profile": found.group(2)} if found.group(2) else {})}
    if found := re.fullmatch(r"(?:open|launch|start) (?:a )?(?:new )?(?:google )?chrome(?: window)?(?: (?:in|on) "
                             r"workspace (\w+))?(?: (?:in|on|with) (?:my |the )?(.+?) profile)?(?: (?:in|on) workspace "
                             r"(\w+))?", t):  # F44: the window must end up on that workspace
        from jarvis.brain.fastpath.rules import _ws  # here, not at the top: rules.py imports this file
        place = found.group(1) or found.group(3)
        workspace = _ws(place) if place else None
        if workspace or found.group(2):
            # F155: no url = a plain Chrome window (it used to open google.com in a tab nobody asked for)
            return "browser.open", {**({"profile": found.group(2)} if found.group(2) else {}),
                                    **({"workspace": workspace} if workspace else {})}
    if found := re.fullmatch(rf"(?:google|search google for|search the web for|look up online) (.+?){_PROFILE}", t):
        return "browser.open", {"query": found.group(1), **({"profile": found.group(2)} if found.group(2) else {})}
    if re.fullmatch(r"(?:list|show|what are) (?:me )?(?:my |the )?(?:browser |chrome )?profiles"
                    r"|which (?:browser |chrome )?profiles do i have", t):
        return "browser.profiles", {}
    if re.fullmatch(r"(?:list|show) (?:me )?(?:my |the )?(?:open )?(?:browser |chrome )?tabs"
                    r"|what tabs (?:are|do i have) open|which tabs are open", t):
        return "browser.tabs", {}
    if found := re.fullmatch(r"(?:switch|go|take me) to (?:the |my )?(.+?) tab", t):  # F36: even behind other tabs
        return "window.focus_title", {"title": found.group(1)}
    # F454 (12-16 21:16): "close the YouTube tab" went to Claude; a web app's name + "tab(s)": its tabs in Chrome
    if found := re.fullmatch(r"close (?:the |my |all (?:the |my )?)?(.+?) tabs?(?: in chrome)?", t):
        if (app := apps.find(found.group(1))) is not None and app.site:
            return "app.close", {"name": app.name, "tabs": True}
    if re.fullmatch(r"close (?:the |all )?(?:tabs|browser tabs) you opened|close your (?:browser )?tabs", t):
        return "browser.close", {}
    # F367: "close my work profile", "close chrome in the work profile": every tab of it, so its window closes
    if found := re.fullmatch(r"close (?:all (?:the )?tabs in )?chrome (?:in|on|with) (?:my |the )?(.+?) profile"
                             r"|close (?:all (?:the )?tabs (?:in|of|on) )?(?:my |the )?(.+?) (?:chrome )?profile", t):
        return "browser.close", {"profile": found.group(1) or found.group(2), "all": True}
    # live 11-21 11:25: "play the second result" went to Claude, which asked instead of playing it
    if found := re.fullmatch(r"(?:open|click|go to|show me|play|watch|start)(?: on)? (?:the )?(first|second|third|"
                             r"fourth|fifth|last|1st|2nd|3rd|4th|5th) (?:search )?(?:result|link|video|song|one)"
                             r"(?: (?:on|in|from) (?:youtube|the results|the list|this page))?", t):
        n = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "last": -1}.get(found.group(1))
        return "browser.result", {"n": n or int(found.group(1)[0])}
    return None


_SITES = "youtube|amazon|flipkart|wikipedia|github|maps|google maps|gmail|drive|google drive|images|news"


def _skills(t: str):
    """Rule group 3e (v1.23): site skills: searches on your usual sites, Gmail and Calendar, YouTube, the call."""
    from jarvis.brain.fastpath.rules import NUM, number  # here, not at the top: rules.py imports this file
    sort = r"(?: sorted by (price high|price|rating|newest|views))?"
    # F41: the search box has no words for OCR; F42: "in YouTube search X" searches in the YouTube tab in front
    if found := re.fullmatch(r"(?:click|tap|go)(?: on| to)? (?:the )?search (?:bar|box|button|field)(?: and)? "
                             r"(?:search|type|look up)(?: for)? (.+)", t):
        return "web.search", {"query": found.group(1), "here": True}
    if found := re.fullmatch(r"search (?:for )?(.+?) (?:here|on this page|in this (?:page|site|tab))", t):
        return "web.search", {"query": found.group(1), "here": True}
    if found := re.fullmatch(rf"(?:in|on) ({_SITES})(?:,)? (?:search|look up|find)(?: for)? (.+?){sort}", t):
        site, words, how = found.groups()
        return "web.search", {"site": site.replace("google ", ""), "query": words, **({"sort": how} if how else {})}
    if found := re.fullmatch(rf"(?:search|look up|find) (.+?) (?:on|in) ({_SITES}){sort}", t):
        words, site, how = found.groups()
        return "web.search", {"site": site.replace("google ", ""), "query": words, **({"sort": how} if how else {})}
    if found := re.fullmatch(rf"(?:search|look up) ({_SITES}) for (.+?){sort}", t):
        site, words, how = found.groups()
        return "web.search", {"site": site.replace("google ", ""), "query": words, **({"sort": how} if how else {})}
    if re.fullmatch(r"(?:check|open|show|read) (?:my )?(?:gmail|email|emails|mail|inbox)", t):
        return "web.page", {"site": "gmail", "name": "inbox"}
    if re.fullmatch(r"(?:check|read|show) (?:my )?unread (?:emails|mail|gmail)|any new (?:emails|mail)", t):
        return "web.page", {"site": "gmail", "name": "unread"}
    # F108: "check my scheduled mails", "show my sent emails", "open starred mail"
    if found := re.fullmatch(r"(?:check|open|show|read) (?:my )?(sent|starred|drafts?|scheduled|spam|snoozed|"
                             r"important|all) (?:emails|mails|mail|gmail)", t):
        view = found.group(1)
        return "web.page", {"site": "gmail", "name": "drafts" if view == "draft" else view}
    # v1.41 (D273): said from your calendars' secret addresses (Chrome's Calendar page when none is set)
    if re.fullmatch(r"what(?:'s| s|s| is)? on my calendars?(?: today)?|(?:show|check|read) my calendars?(?: today)?|"
                    r"what do i have today|what(?:'s| s|s| is)? my (?:schedule|agenda)(?: for)?(?: today)?", t):
        return "calendar.agenda", {"day": "today"}
    if re.fullmatch(r"what(?:'s| s|s| is)? on my calendars? (?:for )?tomorrow|what do i have tomorrow|"
                    r"what(?:'s| s|s| is)? my (?:schedule|agenda) (?:for )?tomorrow", t):
        return "calendar.agenda", {"day": "tomorrow"}
    if re.fullmatch(r"what(?:'s| s|s| is)? next(?: on my calendars?)?|what(?:'s| s|s| is)? my next (?:meeting|class|"
                    r"lecture|session|event)|when(?:'s| s|s| is)? my next (?:meeting|class|lecture|session|event)", t):
        return "calendar.agenda", {"day": "next"}
    if re.fullmatch(r"skip (?:the |this )?ad", t):
        return "web.youtube", {"op": "skip_ad"}
    # "play at 1.5x speed" arrives as "play at 1 5x speed" (normalise drops the dot)
    if found := re.fullmatch(r"(?:play at|set (?:the )?(?:video |youtube )?speed to|speed|(?:video|youtube) speed) "
                             r"(\d)(?: (\d+))? ?x?(?: times)?(?: speed)?", t):
        return "web.youtube", {"op": "speed", "value": float(f"{found.group(1)}.{found.group(2) or 0}")}
    if re.fullmatch(r"(?:play at )?normal (?:video|youtube) speed|reset (?:the )?(?:video|youtube) speed", t):
        return "web.youtube", {"op": "speed", "value": 1.0}
    if found := re.fullmatch(rf"(?:skip|go) (forward|ahead|back|backward) {NUM} seconds", t):
        seconds = number(found.group(2))
        if seconds is not None:
            return "web.youtube", {"op": "seek", "value": -seconds if found.group(1).startswith("back") else seconds}
    if found := re.fullmatch(r"remember (?:this|that|this task|these steps) as (.+)", t):
        return "browser.recipe_save", {"name": found.group(1)}
    if found := re.fullmatch(r"(?:run|do|replay) (?:the |my )?recipe (.+)", t):
        return "browser.recipe_run", {"name": found.group(1)}
    if re.fullmatch(r"(?:what|which) recipes do i have|list (?:my )?recipes|show (?:my )?recipes", t):
        return "browser.recipes", {}
    calls = {"mute me|mute (?:the |my )?(?:call|mic in the call)|mute myself": "mute",
             "unmute me|unmute (?:the |my )?call|unmute myself": "unmute",
             "turn off (?:my )?camera|camera off|stop (?:my )?video": "camera_off",
             "turn on (?:my )?camera|camera on|start (?:my )?video": "camera_on",
             # F114: "end the call for everyone". F276 (12-02): only those words end it for everyone, which can't be
             # undone; "end this meet (for me)" is leaving it (F168 had taken it as ending it for everyone)
             "(?:end|close) (?:the |this |my )?(?:call|meeting|meet) for (?:everyone|everybody|all)|"
             "end (?:it )?for (?:everyone|everybody|all)": "end_all",
             "(?:just |only )?(?:leave|end|close) (?:the |this |my )?(?:call|meeting|meet)(?: for me)?(?: only)?|"
             "hang up": "leave",
             "admit (?:them|him|her|everyone)|let (?:them|him|her) in": "admit", "raise (?:my )?hand": "hand"}
    if re.fullmatch(r"join (?:this |the )?(?:meet|meeting|call|google meet)(?: now)?|join now", t):  # F39
        return "web.call", {"op": "join"}
    # v1.41 (D273): a meeting from your calendars, joined in its calendar's Chrome profile
    if re.fullmatch(rf"join (?:my |the )?(?:next )?{_MEETING}|join my {_MEETING} now", t):
        return "calendar.join", {}
    if found := re.fullmatch(rf"join (?:my |the )(.+?) {_MEETING}(?: now)?", t):
        return "calendar.join", {"which": found.group(1)}
    for pattern, op in calls.items():
        if re.fullmatch(pattern, t):
            return "web.call", {"op": op}
    return None


def _share(t: str):
    """Rule group 3d (v1.21): screen sharing in the open call ("share my screen", "stop sharing", "am I sharing")."""
    # F102 (11-21 16:34): "turn off screen share" wasn't a rule, so it went to Claude (and was misheard there)
    # F435 (12-12, a Mac): "turn off the screen share in the meet" matched nothing (the call's name after it), went
    # to Claude, and was refused there; the call's name may follow now, as for share.start
    meet = r"(?: (?:on|in|from) (?:this |the |my )?(?:google )?(?:meet|meeting|call|zoom|teams|discord))?"
    if re.fullmatch(r"(?:stop|end|turn off|switch off|close) (?:my |the )?(?:sharing|presenting|screen ?shar(?:e|ing)"
                    rf"|share screen)(?: my screen| the screen)?{meet}", t):
        return "share.stop", {}
    if re.fullmatch(r"(?:set up|setup|install) (?:the )?(?:screen ?shar(?:e|ing)|share picker)(?: helper)?", t):  # F40
        return "share.setup", {}
    if re.fullmatch(r"am i (?:sharing|presenting)(?: my screen)?|is my screen (?:being )?shared", t):
        return "share.status", {}
    # F58 (11-21 10:48): "share my entire screen on this meet" went to Claude (12.6 s) for the call's name
    call = r"(?: (?:on|in|to|with) (?:this |the |my )?(?:google )?(?:meet|meeting|call|zoom|teams|discord))?"
    # D149: only the entire screen for now, so plain "share my screen" is that again (D147 asked which one);
    # a tab or a window still maps to share.start, which says it is switched off
    found = re.fullmatch(rf"(?:share|present|start sharing) (?:my |the )?"
                         rf"(?:(?:entire |whole |full )?(?P<second>second |other )?screen"
                         rf"|(?P<other>second |other )screen"
                         rf"|(?P<tab>this tab|my tab|current tab|tab)){call}(?P<sound> with (?:sound|audio))?"
                         rf"(?P<instead> instead)?{call}", t)
    if found:
        args = {"surface": "tab" if found["tab"] else "screen"}
        if found["second"] or found["other"]:
            args["monitor"] = "second"
        return "share.start", {**args, **({"audio": True} if found["sound"] else {}),
                               **({"instead": True} if found["instead"] else {})}
    if found := re.fullmatch(r"(?:share|present) (?:the |my )?(.+?) window( with (?:sound|audio))?( instead)?", t):
        extra = {**({"audio": True} if found.group(2) else {}), **({"instead": True} if found.group(3) else {})}
        return "share.start", {"surface": "window", "app": found.group(1), **extra}
    return None


# ---------- songs (F333) ----------

# words after "play" that mean the player, not a song's name: they stay media controls (rules.MEDIA) or go to Claude
_NOT_A_SONG = re.compile(r"(?:the |a |this |that |some |my )?(?:music|song|songs|video|it|something|anything)"
                         r"|(?:the |a )?(?:next|previous|last|same|another|other|new|this|that|any|some|my|the|a)"
                         r"|(?:the )?(?:first|second|third|fourth|fifth|last|\d\w*) (?:search )?(?:result|link|video|"
                         r"song|one).*")


def _song(query: str, site: str):
    """("music.play", …) for a real song name, or None (the player, a result number, nothing)."""
    query = re.sub(r"^(?:the )?song ", "", query).removesuffix(" songs").removesuffix(" song").strip()
    if not query or _NOT_A_SONG.fullmatch(query):
        return None
    return "music.play", {"query": query, **({"site": "youtube"} if site == "youtube" else {})}


def _music(t: str):
    """F333 (12-06 13:19): "open YouTube Music and play <song>" was read as a file called "youtube music and play
    …". YouTube Music opens as a site; a song by name is music.play. A bare "play <name>" without "song" or a site
    is left to Claude, which has the same action (it could be a game or a video)."""
    if re.fullmatch(r"(?:open|launch|start|go to) (?:the )?youtube music(?: app)?", t):
        return "browser.open", {"url": "music.youtube.com"}
    if found := re.fullmatch(r"(?:open|launch|go to) (?:the )?(youtube music|youtube)(?: app)? and play (.+)", t):
        return _song(found.group(2), "music" if found.group(1) == "youtube music" else "youtube")
    if found := re.fullmatch(r"play (.+?) (?:on|in|from) (youtube music|youtube)", t):
        return _song(found.group(1), "music" if found.group(2) == "youtube music" else "youtube")
    if found := re.fullmatch(r"play (?:the )?song (.+)|play (.+?) songs?", t):
        return _song(found.group(1) or found.group(2), "music")
    return None


# F455 (12-16 21:12): "what's the temperature right now in delhi" got "I can't read live weather"
_WHEN = r"(?: (?:right now|now|today|outside|currently))?"
_WEATHER = re.compile(r"(?:what(?:'s| is) (?:the )?(?:current |live )?(?:temperature|weather)(?: like)?"
                      rf"|how (?:hot|cold) is it|is it (?:raining|hot|cold)){_WHEN}"
                      rf"(?: (?:in|at|for) ([a-z][a-z .'-]{{1,40}}?))?{_WHEN}")


def _weather(t: str):
    """'what's the temperature right now in delhi' -> weather.now {city}; no city: the last one asked."""
    if found := _WEATHER.fullmatch(t):
        return "weather.now", ({"city": found.group(1).strip()} if found.group(1) else {})
    return None


def match(t: str, text: str):
    """The first web rule that fits: browser, songs, site skills, screen sharing, then the weather (F455)."""
    return _browser(t, text) or _music(t) or _skills(t) or _share(t) or _weather(t)
