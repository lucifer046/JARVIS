"""What kind of request is this, told from its words alone (no model, no state): hard, a study question, about the
screen, about the coding agents, or complex enough for more thinking. Split out of orchestrator.py (size limit), which
passes these on to the rest of Jarvis.

    is_study("explain the concept of promises")      -> True: a full answer goes to the reader
    needs_thought("why is my laptop so slow")        -> True: Haiku answers at medium effort (D224)
    needs_thought("ask codex why the tests fail")    -> False: a coding agent has its own model and effort
"""

import re

from jarvis.brain.fastpath import control

# T3 triggers you can say (brain.md §1); Haiku's escalate tool is the other way in
HARD = re.compile(r"\b(?:think (?:harder|hard|carefully|properly|it through)|step by step|solve (?:this|it|that|"
                  r"the|my|question|problem)|work (?:it|this|that) out|prove (?:that|it|this)|derive)\b")
# a hard request about what you are looking at: Sonnet may need a picture of the window
SCREEN = re.compile(r"\b(?:screen|this (?:question|assignment|problem|exercise|page|window|code|error|diagram)|"
                    r"assignment|on my (?:screen|page|window))\b")
# D182: a request about the coding agents goes to the coding desk, so Jarvis's own context never fills with code talk
CODING = re.compile(r"\b(?:claude code|cloud code|codex|anti ?gravity|agy|coding agents?|agents?)\b")


def is_coding(text: str) -> bool:
    """Is the request about the coding agents (the coding desk answers it)?"""
    return bool(CODING.search(control.normalise(text)))


def is_hard(text: str) -> bool:
    """Does the request ask for harder thinking (T3, Sonnet)?"""
    return bool(HARD.search(control.normalise(text)))


# F263: a study question (the answer reader should get the full explanation): "explain the concept", "this question",
# "how does the variance matter", "how to calculate", "what is the difference between"
STUDY = re.compile(r"\b(?:explain|concept|assignment|homework|quiz|exam|question|derive|calculate|intuition|"
                   r"(?:how|why) (?:does|do|is|are|did|the)\b.*\b(?:work|matter|matters|happen|differ)|"
                   r"what is the difference|difference between)\b")


def is_study(text: str) -> bool:
    """Does the request sound like a study question (a full answer in the reader is wanted)?"""
    return bool(STUDY.search(control.normalise(text)))


def wants_screen(text: str) -> bool:
    """Is this a hard request about what is on the screen (Sonnet may need a picture)?"""
    return is_hard(text) and bool(SCREEN.search(control.normalise(text)))


# D224: a request that is worth more thinking: something wrong with the computer ("which app crashed", "check the
# bugs", "why is it slow"), asked about; or an explicitly thorough one
TROUBLE = re.compile(r"\b(?:bugs?|errors?|crash(?:ed|es|ing)?|fail(?:s|ed|ing|ures?)?|broken|not working|"
                     r"command not found|slow|lag(?:s|gy|ging)?|fr(?:ee|o)z\w*|hang(?:s|ing)?|overheat\w*|logs?)\b")
ASKING = re.compile(r"\b(?:what|what s|whats|why|how|which|where|check|find|fix|see|look|tell|explain|answer|correct|"
                    r"wrong|right|solution)\b")
THOROUGH = re.compile(r"\b(?:analy[sz]e|analysis|compare|debug|diagnose|investigate|figure out|in detail)\b")
AGENT_APPS = re.compile(r"\bclaude (?:desktop|app)\b")  # a coding agent too, besides CODING's


def needs_thought(text: str) -> bool:
    """D224: does Haiku answer this at medium effort? A study or hard question, a question about what is on the
    screen, trouble with the computer, or a thorough request. Never for work handed to a coding agent (Claude Code,
    Codex, Claude Desktop …): it has its own model and effort, Jarvis only passes the words on."""
    words = control.normalise(text)
    if CODING.search(words) or AGENT_APPS.search(words):
        return False
    asked = bool(ASKING.search(words))
    return bool(HARD.search(words) or STUDY.search(words) or THOROUGH.search(words)
                or asked and (SCREEN.search(words) or TROUBLE.search(words)))
