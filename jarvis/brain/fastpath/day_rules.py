"""T0 rules for the day at the PC (v1.35, D183): the work limit and "not now". Same contract as rules.py: a WHOLE
normalised request -> (action kind, args), or None, in well under a millisecond, never guessing.

    match("how long have i worked today")         -> ("day.status", {})
    match("how much did i study today")           -> ("day.status", {"what": "study"})
    match("tell me what's my current work time")  -> ("day.status", {})      (a "tell me" lead-in is dropped)
    match("what's my today's work time")          -> ("day.status", {})
    match("how much did i study this week")       -> ("day.status", {"what": "week"})    (the last 7 days, D205)
    match("how long did i work yesterday")        -> ("day.status", {"day": "yesterday"})
    match("how much did i study on monday")       -> ("day.status", {"what": "study", "day": "monday"})
    match("give me twenty more minutes")          -> ("worktime.snooze", {})
    match("set my work limit to 4 hours")         -> ("jarvis.setting", {"key": "worktime.limit_minutes", "value": 240})
    match("turn off the work limit for today")    -> ("worktime.today_off", {})
    match("no study today")                       -> ("study.today_off", {})   (F321: "i'm not studying today" too)
    match("put my work away")                     -> ("worktime.put_away", {})
    match("reopen my work tabs")                  -> ("worktime.reopen", {})
    match("not now")                              -> ("proactive.quiet", {})
    match("focus for 45 minutes")                 -> ("focus.start", {"minutes": 45})       (v1.36 part 2, D198)
    match("focus mode until 6 pm")                -> ("focus.start", {"until": <epoch seconds>})
    match("stop focus mode"), match("how long is left on my focus")  -> focus.stop, focus.status
    match("study mode for 2 hours")               -> ("studymode.start", {"minutes": 120})   (v1.37, D203)
    match("start study mode"), match("study mode until 6 pm"), match("stop study mode"), match("am i in study mode")
    (a bare "study mode" is not a rule: it stays the name of a scene you may have saved)
    match("give me a 10 minute break")            -> ("studymode.break", {"minutes": 10})
    match("this is for study")                    -> ("studymode.allow", {})      ("this is a lecture" too, F241)
    match("this isn't study")                     -> ("studymode.not_study", {})  (F302)
    match("reopen my study tabs")                 -> ("studymode.reopen", {})
    match("got it")                               -> ("calendar.got_it", {})   (v1.41: only after a calendar reminder)
    match("remind me in 5 minutes")               -> ("calendar.snooze", {"minutes": 5})   (the same)
    match("stop reminding me about standup")      -> ("calendar.mute", {"title": "standup"})
    match("remind me about standup again")        -> ("calendar.mute", {"title": "standup", "off": True})

Every rule needs a work / study / limit word, except "not now" and its few friends, which only act on a nudge said
in the last two minutes (actions/day.py). A snooze is always twenty minutes, so "give me ten more minutes" is not a
rule (Claude answers it). `t` is the normalised text (control.normalise drops a trailing "now": "not now" -> "not").
"""

import re

_WORDS = {"one": 1, "an": 1, "a": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
          "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
          "forty five": 45, "fifty": 50, "sixty": 60, "ninety": 90}
_NUMBER = r"(\d+(?:\.\d+)?|" + "|".join(sorted(_WORDS, key=len, reverse=True)) + ")"
_AMOUNT = re.compile(rf"(?:{_NUMBER}(?: and a half)? (hours?|minutes?|mins?)|(half an hour))")

_WORK = r"(?:council )?work"
# v1.36 part 2 (D198): focus sessions. A focus rule always has a length, "until", or mode / session / time:
# "focus on chrome" and "focus the terminal" are window commands, never these
_FOCUS = r"focus(?: mode| session| time)?"
_FOCUS_LEAD = r"(?:(?:start|begin|turn on|switch on|enter|i need to|i want to|help me|let me) )?(?:a |the |my )?"
# F234: speech says "for till 4 pm" and "for 2 hours only": the "for" and the "only" are dropped
# F240 (11-29 23:50): "for next 2 hours" / "for the next hour" went to Claude, whose call failed: "next" is dropped
_NEXT = r"(?:the )?(?:next |coming )?"
_FOCUS_FOR = re.compile(rf"{_FOCUS_LEAD}{_FOCUS} (?:for|of) {_NEXT}(.+?)(?: only)?")
_FOCUS_UNTIL = re.compile(rf"{_FOCUS_LEAD}{_FOCUS} (?:for )?(?:until|till|til) (.+?)(?: only)?")
_FOCUS_ON = re.compile(r"(?:start|begin|turn on|switch on|enter) (?:a |the |my )?focus (?:mode|session|time)|"
                       r"focus mode(?: on)?")
_FOCUS_OFF = re.compile(rf"(?:stop|end|cancel|turn off|switch off|exit|quit|finish) (?:the |my )?{_FOCUS}|"
                        r"focus mode off")
_FOCUS_STATUS = re.compile(rf"how (?:long|much time) (?:is )?left (?:on|in|of) (?:my |the )?{_FOCUS}|"
                           r"am i (?:still )?in focus mode|is focus mode on|focus status")
# v1.37 (D203): study mode. Every rule says "study mode" / "study session", except a break and "this is for study".
# "take a break" is left alone: it is the standby control word (control.py)
_STUDY_MODE = r"study (?:mode|session)"
_SM_LEAD = r"(?:(?:start|begin|turn on|switch on|enter|put me in|i need|i want|let me) )?(?:a |the |my )?"
_SM_FOR = re.compile(rf"{_SM_LEAD}{_STUDY_MODE} (?:for|of) {_NEXT}(.+?)(?: only)?")
_SM_UNTIL = re.compile(rf"{_SM_LEAD}{_STUDY_MODE} (?:for )?(?:until|till|til) (.+?)(?: only)?")
# a bare "study mode" is left alone: a scene you saved under that name runs on it (routines.py)
_SM_ON = re.compile(rf"(?:start|begin|turn on|switch on|enter|put me in) (?:a |the |my )?{_STUDY_MODE}|"
                    r"study mode on")
_SM_OFF = re.compile(rf"(?:stop|end|cancel|turn off|switch off|exit|quit|finish) (?:the |my )?{_STUDY_MODE}|"
                     r"study mode off")
_SM_STATUS = re.compile(rf"how (?:long|much time) (?:is )?left (?:on|in|of) (?:my |the )?{_STUDY_MODE}|"
                        r"am i (?:still )?in study mode|is study mode on|study mode status|how is my study session")
_SM_BREAK = re.compile(r"(?:give me|i need|i want|let me have|can i have|can i take) a (?:short |quick |little )?"
                       r"(?:(.+?) )?(?:study )?break|study break(?: for (.+))?")
# F241 (11-30 01:23): "this is lecture which i am playing right" (the trailing "now" is dropped) went to Claude,
# which offered to pause the video; a lecture, a class or a tutorial said about what is in front is "this is study"
_SM_ALLOW = re.compile(r"(?:this|that|it) (?:is|counts as) (?:for )?(?:my )?study(?:ing)?|"
                       r"(?:this|that|it)'?s (?:for )?(?:my )?study(?:ing)?|"
                       r"(?:this|that|it)(?: video| tab| one)?(?: is|'s) (?:a |an |my |the )?(?:study |online )?"
                       r"(?:lecture|class|lesson|tutorial|course)(?: video)?"
                       r"(?: (?:which|that|what) i(?: am|'m) (?:playing|watching)(?: right)?)?|"
                       r"i(?: am|'m) (?:studying|watching a lecture|watching my lecture)(?: this| here)?")
# F302: the other way round, about what is in front: never study, whatever the rules or Claude said
_SM_DENY = re.compile(r"(?:this|that|it)(?: is not|'s not| isn't| is no|'s no) (?:for )?(?:my )?(?:study|studying|"
                      r"(?:a |an )?(?:lecture|class|lesson|tutorial|course))|"
                      r"(?:this|that|it) (?:doesn't|does not|shouldn't|should not) count (?:as|for) "
                      r"(?:my )?study(?:ing)?|"
                      r"i(?: am|'m) not studying(?: this| here)?|(?:this|that|it) is not study(?:ing)?")
_SM_REOPEN = re.compile(r"(?:reopen|re open|bring back) (?:my |the )?study(?: mode)? tabs|"
                        r"open (?:my |the )?study(?: mode)? tabs again")
# F196: a question is often wrapped: "tell me …", "i need to know …"; the rest must still be a whole work question
_LEAD = re.compile(r"(?:(?:can|could) you |please )?(?:tell me|let me know|i (?:need|want) to know|do you know)"
                   r" (?:that |about )?")
_SO_FAR = r"(?: today| so far(?: today)?)?"
_TODAYS = r"(?:today'?s )?"  # F218 (11-27 13:51): "what's my today's work time" went to Claude
_HOW = r"how (?:long|much(?: time)?|many (?:hours|minutes))"
_I = r"(?:(?:have|did|was|am) i|i(?: have| was| am)?)"  # "how long did i …" and, after "tell me", "how long i was …"
_STATUS = re.compile(rf"{_HOW} {_I} (?:been )?(?:work(?:ed|ing)?|spen[dt] (?:on {_WORK}|working))"
                     rf"{_SO_FAR}|how much {_WORK} (?:have i done|did i do){_SO_FAR}|"
                     rf"(?:(?:what's|what is|whats) )?my {_TODAYS}(?:current |total )?work time{_SO_FAR}|"
                     rf"(?:current )?work time{_SO_FAR}|"
                     rf"how much (?:work )?time (?:is |do i have )?left(?: for (?:my )?work| of work)(?: today)?|"
                     rf"how much work time (?:is |do i have )?left(?: today)?")
_STUDY = re.compile(rf"{_HOW} {_I} (?:been )?stud(?:y|ied|ying){_SO_FAR}|"
                    rf"(?:(?:what's|what is|whats) )?my {_TODAYS}(?:current |total )?study time{_SO_FAR}|"
                    rf"study time today")
# D205: the last 7 days, all of them or one ("yesterday", "on monday"); a study question answers study only
_DAYS = r"(yesterday|(?:on |last )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))"
_EACH = r"(?: (?:on )?(?:each|every) day| per day| daily| day by day)?"
_THIS_WEEK = r"(?:this week|in the (?:last|past) (?:week|7 days|seven days)|over the (?:last|past) week|for the week)"
_DID = rf"{_HOW} {_I} (?:been )?(?:(work(?:ed|ing)?)|stud(?:y|ied|ying))"  # group 1 set = a work question
_WEEK = re.compile(rf"{_DID}{_EACH} {_THIS_WEEK}{_EACH}|"
                   r"(?:show me |what's |what is |whats )?my (?:week|weekly (?:work and study |study and work )?"
                   r"(?:time|record|records|report|numbers))|"
                   r"(?:this |the )?week'?s (?:work and study|study and work|work|study)(?: time| record| records)?")
_ONE_DAY = re.compile(rf"{_DID} {_DAYS}")
_SNOOZE = re.compile(r"(?:give me |i need )?(?:20|twenty) more minutes(?: of work)?|"
                     r"(?:give me |i need )?(?:a (?:few|little) )?more (?:work )?time|"
                     r"snooze (?:the |my )?work (?:limit|reminder|timer)|extend (?:the |my )?work (?:time|limit)")
_LIMIT = r"(?:daily |day's |days )?work (?:limit|time limit|timer|reminder)"
_SET = re.compile(rf"(?:set|make|change|put) (?:the |my )?{_LIMIT} (?:to |at )?(.+)")
_ON_OFF = re.compile(rf"(?:turn|switch) (on|off) (?:the |my )?{_LIMIT}|(?:turn|switch) (?:the |my )?{_LIMIT} (on|off)|"
                     rf"{_LIMIT} (on|off)")
_TODAY_OFF = re.compile(rf"(?:turn|switch) (?:off )?(?:the |my )?{_LIMIT}(?: off)? (?:for )?today|"
                        rf"{_LIMIT} off (?:for )?today|no {_LIMIT} today")
# F321 (12-05 20:40 and 21:53, an exam day): "not studying today" was agreed to by Claude, but the push came back
# at 21:52. Every phrase says study and today; "not now" still only waits (D200)
_STUDY_OFF = re.compile(r"no (?:more )?study(?:ing)?(?: reminders?| push(?:es)?| nudges?)? (?:for )?today|"
                        r"(?:i'm|i am|i'll|i will|im) not (?:going to )?study(?:ing)?(?: anything)? today|"
                        r"(?:don't|dont|do not|stop|no need to) (?:remind|push|nag|ask) (?:me )?(?:again )?"
                        r"(?:to |about |for )?study(?:ing)?(?: again)? (?:for )?today(?: again)?|"
                        r"(?:turn|switch) off (?:the |my )?study (?:reminders?|push(?:es)?|nudges?) (?:for )?today|"
                        r"(?:don't|dont|do not|stop) (?:remind|push|nag|ask) me today(?: again)? (?:to |about |for )"
                        r"study(?:ing)?|"
                        r"(?:skip|cancel) (?:my |the )?study (?:for )?today|today is (?:a |my )?study day off")
_PUT_AWAY = re.compile(r"put (?:my |the )?work(?: tabs| windows| stuff)? away|"
                       r"put away (?:my |the )?work(?: tabs| windows)?|close (?:my |the )?work (?:tabs|windows)")
_REOPEN = re.compile(r"(?:reopen|re open|bring back) (?:my |the )?work(?: tabs| windows)?|"
                     r"open (?:my |the )?work (?:tabs|windows) again")
# "not now" arrives as "not" (normalise drops a trailing "now"), "not right now" as "not right"
_QUIET = {"not", "not right", "not today", "later", "maybe later", "stop reminding me", "don't remind me",
          "dont remind me", "i know", "don't remind me again", "dont remind me again", "no need to remind me"}
# v1.41 (D273): "got it" after a calendar reminder = no more reminders for that event. Only while a reminder is
# fresh (actions/calendar.recent), so a "got it" in an ordinary talk is still Claude's
_GOT_IT = {"got it", "i got it", "got it thanks", "thanks got it", "thank you got it", "i will remember",
           "i'll remember", "ill remember", "i will remember it", "i'll remember it", "noted"}
_CAL_LATER = re.compile(r"remind me (?:again |about it )?(?:in|after) (.+?)(?: again)?|remind me (?:again )?later")
_CAL_MUTE = re.compile(r"(?:stop|don't|dont|do not|never) remind(?:ing)? me (?:about|of) (?:the |my )?(.+?)"
                       r"(?: again| anymore| any more)?")
_CAL_UNMUTE = re.compile(r"(?:start reminding me|remind me) (?:about|of) (?:the |my )?(.+?) again")


def minutes(words: str) -> int | None:
    """'4 hours' / 'three and a half hours' / '90 minutes' / 'half an hour' -> minutes; None when it isn't one.
    A bare 'hour' (from "for the next hour") is one hour."""
    if words.strip() == "hour":
        return 60
    found = _AMOUNT.fullmatch(words.strip())
    if not found:
        return None
    if found.group(3):
        return 30
    number, unit = found.group(1), found.group(2)
    value = float(number) if number[0].isdigit() else float(_WORDS[number])
    if "and a half" in found.group(0):
        value += 0.5
    return round(value * 60) if unit.startswith("hour") else round(value)


def match(t: str):
    """(kind, args) for a work-limit, study-time or "not now" request, or None."""
    if t in _QUIET:
        return ("proactive.quiet", {})
    if found := _calendar(t):
        return found
    t = _LEAD.sub("", t, count=1) if _LEAD.match(t) else t
    if _WEEK.fullmatch(t):
        return ("day.status", {"what": "week"})
    if found := _ONE_DAY.fullmatch(t):
        named = re.sub(r"^(?:on|last) ", "", found.group(2))
        return ("day.status", {"day": named} if found.group(1) else {"what": "study", "day": named})
    if _STUDY.fullmatch(t):
        return ("day.status", {"what": "study"})
    if _STATUS.fullmatch(t):
        return ("day.status", {})
    if _SNOOZE.fullmatch(t):
        return ("worktime.snooze", {})
    if _TODAY_OFF.fullmatch(t):  # before on/off: "turn off the work limit for today" is for today only
        return ("worktime.today_off", {})
    if _STUDY_OFF.fullmatch(t):
        return ("study.today_off", {})
    if found := _CAL_UNMUTE.fullmatch(t):  # after study: "don't remind me about study today" is the study push's
        return ("calendar.mute", {"title": found.group(1), "off": True})
    if found := _CAL_MUTE.fullmatch(t):
        return ("calendar.mute", {"title": found.group(1)})
    if found := _ON_OFF.fullmatch(t):
        word = next(g for g in found.groups() if g)
        return ("jarvis.setting", {"key": "worktime.enabled", "value": word == "on"})
    if (found := _SET.fullmatch(t)) and (amount := minutes(found.group(1))):
        return ("jarvis.setting", {"key": "worktime.limit_minutes", "value": amount})
    if _PUT_AWAY.fullmatch(t):
        return ("worktime.put_away", {})
    if _REOPEN.fullmatch(t):
        return ("worktime.reopen", {})
    return _focus(t) or _study_mode(t)


def _calendar(t: str):
    """"got it" / "remind me in 5 minutes" right after a calendar reminder (v1.41), or None."""
    from jarvis.actions import calendar  # here: the rules load before the actions are needed

    if not calendar.recent():
        return None
    if t in _GOT_IT:
        return ("calendar.got_it", {})
    if found := _CAL_LATER.fullmatch(t):
        amount = minutes(found.group(1)) if found.group(1) else 5
        return ("calendar.snooze", {"minutes": amount}) if amount else None
    return None


def _study_mode(t: str):
    """The study-mode rules (v1.37), or None."""
    if (found := _SM_FOR.fullmatch(t)) and (amount := minutes(found.group(1))):
        return ("studymode.start", {"minutes": amount})
    if found := _SM_UNTIL.fullmatch(t):
        from jarvis.brain.fastpath.rules import clock_time  # late: rules.py imports this file
        if (end := clock_time(found.group(1))) is not None:
            return ("studymode.start", {"until": end})
    if _SM_ON.fullmatch(t):
        return ("studymode.start", {})
    if _SM_OFF.fullmatch(t):
        return ("studymode.stop", {})
    if _SM_STATUS.fullmatch(t):
        return ("studymode.status", {})
    if found := _SM_BREAK.fullmatch(t):
        said = found.group(1) or found.group(2)
        # "a 10 minute break" arrives as "10 minute": the unit gets its plural back for minutes()
        amount = minutes(re.sub(r"\b(minute|hour)\b", r"\1s", said)) if said else None
        if said and amount is None:
            return None  # "give me a coffee break": not a length, Claude answers it
        return ("studymode.break", {"minutes": amount} if amount else {})
    if _SM_DENY.fullmatch(t):  # first: "this is not for study" must never be "this is for study"
        return ("studymode.not_study", {})
    if _SM_ALLOW.fullmatch(t):
        return ("studymode.allow", {})
    if _SM_REOPEN.fullmatch(t):
        return ("studymode.reopen", {})
    return None


def _focus(t: str):
    """The focus-session rules (part 2), or None."""
    if (found := _FOCUS_FOR.fullmatch(t)) and (amount := minutes(found.group(1))):
        return ("focus.start", {"minutes": amount})
    if found := _FOCUS_UNTIL.fullmatch(t):
        from jarvis.brain.fastpath.rules import clock_time  # late: rules.py imports this file
        if (end := clock_time(found.group(1))) is not None:
            return ("focus.start", {"until": end})
    if _FOCUS_ON.fullmatch(t):
        return ("focus.start", {})
    if _FOCUS_OFF.fullmatch(t):
        return ("focus.stop", {})
    if _FOCUS_STATUS.fullmatch(t):
        return ("focus.status", {})
    return None
