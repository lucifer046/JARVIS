"""T0 rules for the day at the PC (v1.35, D183): the work limit and "not now". Same contract as rules.py: a WHOLE
normalised request -> (action kind, args), or None, in well under a millisecond, never guessing.

    match("how long have i worked today")         -> ("day.status", {})
    match("how much did i study today")           -> ("day.status", {"what": "study"})
    match("tell me what's my current work time")  -> ("day.status", {})      (a "tell me" lead-in is dropped)
    match("give me twenty more minutes")          -> ("worktime.snooze", {})
    match("set my work limit to 4 hours")         -> ("jarvis.setting", {"key": "worktime.limit_minutes", "value": 240})
    match("turn off the work limit for today")    -> ("worktime.today_off", {})
    match("put my work away")                     -> ("worktime.put_away", {})
    match("reopen my work tabs")                  -> ("worktime.reopen", {})
    match("not now")                              -> ("proactive.quiet", {})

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
# F196: a question is often wrapped: "tell me …", "i need to know …"; the rest must still be a whole work question
_LEAD = re.compile(r"(?:(?:can|could) you |please )?(?:tell me|let me know|i (?:need|want) to know|do you know)"
                   r" (?:that |about )?")
_SO_FAR = r"(?: today| so far(?: today)?)?"
_HOW = r"how (?:long|much(?: time)?|many (?:hours|minutes))"
_I = r"(?:(?:have|did|was|am) i|i(?: have| was| am)?)"  # "how long did i …" and, after "tell me", "how long i was …"
_STATUS = re.compile(rf"{_HOW} {_I} (?:been )?(?:work(?:ed|ing)?|spen[dt] (?:on {_WORK}|working))"
                     rf"{_SO_FAR}|how much {_WORK} (?:have i done|did i do){_SO_FAR}|"
                     rf"(?:(?:what's|what is|whats) )?my (?:current |total )?work time{_SO_FAR}|"
                     rf"(?:current )?work time{_SO_FAR}|"
                     rf"how much (?:work )?time (?:is |do i have )?left(?: for (?:my )?work| of work)(?: today)?|"
                     rf"how much work time (?:is |do i have )?left(?: today)?")
_STUDY = re.compile(rf"{_HOW} {_I} (?:been )?stud(?:y|ied|ying){_SO_FAR}|"
                    rf"(?:(?:what's|what is|whats) )?my (?:current |total )?study time{_SO_FAR}|study time today")
_SNOOZE = re.compile(r"(?:give me |i need )?(?:20|twenty) more minutes(?: of work)?|"
                     r"(?:give me |i need )?(?:a (?:few|little) )?more (?:work )?time|"
                     r"snooze (?:the |my )?work (?:limit|reminder|timer)|extend (?:the |my )?work (?:time|limit)")
_LIMIT = r"(?:daily |day's |days )?work (?:limit|time limit|timer|reminder)"
_SET = re.compile(rf"(?:set|make|change|put) (?:the |my )?{_LIMIT} (?:to |at )?(.+)")
_ON_OFF = re.compile(rf"(?:turn|switch) (on|off) (?:the |my )?{_LIMIT}|(?:turn|switch) (?:the |my )?{_LIMIT} (on|off)|"
                     rf"{_LIMIT} (on|off)")
_TODAY_OFF = re.compile(rf"(?:turn|switch) (?:off )?(?:the |my )?{_LIMIT}(?: off)? (?:for )?today|"
                        rf"{_LIMIT} off (?:for )?today|no {_LIMIT} today")
_PUT_AWAY = re.compile(r"put (?:my |the )?work(?: tabs| windows| stuff)? away|"
                       r"put away (?:my |the )?work(?: tabs| windows)?|close (?:my |the )?work (?:tabs|windows)")
_REOPEN = re.compile(r"(?:reopen|re open|bring back) (?:my |the )?work(?: tabs| windows)?|"
                     r"open (?:my |the )?work (?:tabs|windows) again")
# "not now" arrives as "not" (normalise drops a trailing "now"), "not right now" as "not right"
_QUIET = {"not", "not right", "not today", "later", "maybe later", "stop reminding me", "don't remind me",
          "dont remind me", "i know"}


def minutes(words: str) -> int | None:
    """'4 hours' / 'three and a half hours' / '90 minutes' / 'half an hour' -> minutes; None when it isn't one."""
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
    t = _LEAD.sub("", t, count=1) if _LEAD.match(t) else t
    if _STUDY.fullmatch(t):
        return ("day.status", {"what": "study"})
    if _STATUS.fullmatch(t):
        return ("day.status", {})
    if _SNOOZE.fullmatch(t):
        return ("worktime.snooze", {})
    if _TODAY_OFF.fullmatch(t):  # before on/off: "turn off the work limit for today" is for today only
        return ("worktime.today_off", {})
    if found := _ON_OFF.fullmatch(t):
        word = next(g for g in found.groups() if g)
        return ("jarvis.setting", {"key": "worktime.enabled", "value": word == "on"})
    if (found := _SET.fullmatch(t)) and (amount := minutes(found.group(1))):
        return ("jarvis.setting", {"key": "worktime.limit_minutes", "value": amount})
    if _PUT_AWAY.fullmatch(t):
        return ("worktime.put_away", {})
    if _REOPEN.fullmatch(t):
        return ("worktime.reopen", {})
    return None
