"""Sending, deleting and editing in your own words (v1.19, D105–D108; F141, F142): Claude's `whatsapp` tool ops
send (with @mentions: `tag`), delete and edit, and "undo that" right after a send.

    text, failed = await whatsapp_direct.direct(conv, given, groups, "claude")   # "reply that …", "send … to X"
    text, failed = await whatsapp_direct.delete_last(conv, given, "claude")      # "delete the last message I sent"
    text, failed = await whatsapp_direct.edit_last(conv, given, "claude")        # "edit it: Rahul, not Hush"
    if await whatsapp_direct.undo_send(conv, origin): …                          # "undo that" after a send

Claude passes the message exactly as it should be sent (D335: the user's words, or their content rewritten properly,
written by Claude itself; never re-worded here), or a style for a reply Jarvis writes from the chat
(services/whatsapp_compose.py); the daemon finds the group and the message, and the ONE gate reads it back and asks.
The text read out is always told back to Claude, even when the send was stopped.
Claude never sees the messages, never handles message ids and never answers the question. A delete only ever
touches the owner's own messages (typed by them or sent by Jarvis), within their delete time. Split from
services/whatsapp_reply.py (the reply loop), which this file uses for the loop's state and the shared helpers.
"""


import asyncio
import re
import time

from jarvis.actions import whatsapp as wa_actions
from jarvis.actions import whatsapp_chat
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.hands import keymouse
from jarvis.services import whatsapp_compose, whatsapp_later, whatsapp_offer, whatsapp_reply
from jarvis.whatsapp import community
from jarvis.whatsapp.community import spoken_name

# ---------- in your own words (Claude's `whatsapp` tool, op send) ----------

def _target(given: dict, groups: list[dict]) -> tuple[str, dict | None] | str:
    """(group, the message answered or None) for a send in your own words, or a question for Claude to ask.
    group = the words said for a group; to = who it answers. Messages come from the last check (`groups`)."""
    settings = community.load()
    named = community.find_groups(settings, str(given.get("group") or "")) if given.get("group") else []
    if given.get("group") and len(named) != 1:
        found = ", ".join(spoken_name(n) for n in named)
        return f"Which group: {found}?" if named else community.not_found(settings, str(given["group"]))
    to = community.key(str(given.get("to") or ""))
    seen = [(g["name"], i) for g in groups for i in g["items"] if i["category"] != "ignore"
            and (not named or g["name"] == named[0]) and (not to or to in community.key(i["sender"]))]
    if to and not seen:
        if named:  # nobody of that name in the last check: a plain message to the group
            return named[0], None
        return f"I don't have a recent message from {given['to']}; which group should it go to?"
    if to:
        if len({name for name, _ in seen}) > 1:
            return "Which group: " + ", ".join(sorted({spoken_name(name) for name, _ in seen})) + "?"
        name, item = seen[-1]  # the newest message from them in that group
        return name, whatsapp_reply.loop_item(name, item, "needs")
    if named:
        return named[0], None  # "send a message to X saying …": a new message, not a reply
    if whatsapp_reply.active() and whatsapp_reply.STATE.get("stage") in ("reply", "confirm"):
        # "reply that …" while the loop is on an item
        return whatsapp_reply.current()["group"], whatsapp_reply.current()
    if len(seen) == 1:
        # the only message from the last check
        return seen[0][0], whatsapp_reply.loop_item(seen[0][0], seen[0][1], "needs")
    if focus := whatsapp_reply.focus_group():  # F2: the chat just worked on ("send them a message saying …")
        return focus, None
    return "Which group should it go to, and is it a reply to someone?"


def broadcast_targets(given: dict, settings: dict) -> tuple[list[str], list[str]]:
    """The groups of a send to several: (confirmed names found, one refusal sentence for each part that isn't
    one). `given["groups"]` is the owner's words ("Events Team and Tech Wing"). A switched-off group, a name that
    fits no confirmed chat and a name that fits several are refused BY NAME and never become an action, so the
    rest can still go out. Each name appears once."""
    # a confirmed name may hold "and", "&" or a comma ("Press & Alumni"): split into words at those, then take the
    # longest run of adjacent parts that names exactly ONE chat, so such a name stays whole
    spoken = str(given.get("groups") or "")
    parts = [p.strip() for p in re.split(r"(,|&|\band\b|\baur\b)", spoken, flags=re.IGNORECASE)]
    words = [p for p in parts[0::2]]
    joins = parts[1::2]
    # everything off-limits is told apart from "not one of your chats" with a copy that has nothing off
    everything = {**settings, "groups": [{**g, "mode": "read"} for g in settings["groups"]]}
    off = {g["name"] for g in settings["groups"] if g["mode"] == "off"}
    found: list[str] = []
    refused: list[str] = []
    start = 0
    while start < len(words):
        # 1. the longest run words[start:end] that resolves to exactly one confirmed chat by its full name
        for end in range(len(words), start + 1, -1):
            run = "".join(f"{words[i]} {joins[i]} " for i in range(start, end - 1)) + words[end - 1]
            named = community.find_groups(everything, run)
            if len(named) == 1 and community.key(named[0]) == community.key(run):
                break
        else:
            end = start + 1
            run = words[start]
        start = end
        if not run.strip():
            continue
        # 2. that one part: found, ambiguous, switched off or unknown
        named = community.find_groups(settings, run)
        if len(named) > 1:  # never a guess between two look-alikes
            refused.append(f"{run} could be {' or '.join(spoken_name(n) for n in named)}")
        elif named:
            if named[0] not in found:
                found.append(named[0])
        elif switched_off := [n for n in community.find_groups(everything, run) if n in off]:
            refused.append(f"{spoken_name(switched_off[0])} is switched off")
        else:
            refused.append(community.not_found(settings, run).rstrip("."))
    return found, refused


async def _broadcast(conv, names: list[str], refused: list[str], text: str, given: dict,
                     origin: str) -> tuple[str, bool]:
    """One message to several groups as ONE step (Gate.submit_all): at "free" one countdown line, otherwise one
    question that names every group and the text once. The spoken result names each group: sent, failed (with
    the reason) or refused. Returns (text for Claude, is_error)."""
    # 1. one send per group, the same words and @mentions in each
    tags = tag_list(str(given.get("tag") or ""))
    actions = [Action("whatsapp.send", {"group": name, "text": text, **({"tags": tags} if tags else {})}, origin)
               for name in names]
    # M9: one group left after the refusals is named alone, never " and Events Team"
    where = (spoken_name(names[0]) if len(names) == 1
             else ", ".join(spoken_name(n) for n in names[:-1]) + f" and {spoken_name(names[-1])}")
    await whatsapp_reply.withdraw_sends(conv)
    # 2. through the gate: one group is a plain send, several are one step
    if len(actions) == 1:
        outcomes = [await conv.gate.submit(actions[0])]
    else:
        outcomes = await conv.gate.submit_all(actions, f"Send \"{text}\" to {where}?", "WhatsApp: one message to "
                                              f"{len(actions)} groups", f"Sending \"{text}\" to {where}")
    skipped = f" Not included: {'; '.join(refused)}." if refused else ""
    if not outcomes:  # the owner said "stop" in the countdown: nothing ran
        return "NOT SENT: the user said stop." + skipped, False
    if len(outcomes) != len(actions) or any(o.status not in ("done", "failed") for o in outcomes):
        result, failed = orchestrator.tool_result(outcomes)  # asked or denied as one: told the usual way
        if outcomes[0].status == "asked":
            orchestrator.focus("whatsapp_draft", f"A WhatsApp message waits for the user's yes, to {where}: "
                               f"{orchestrator.untrusted(text, 'draft')}", 300)
        return result + skipped, failed
    # 3. each group: sent, or failed with the reason the gate gave
    sent = [spoken_name(a.args["group"]) for a, o in zip(actions, outcomes, strict=True) if o.status == "done"]
    lost = [f"{spoken_name(a.args['group'])} ({o.message})" for a, o in zip(actions, outcomes, strict=True)
            if o.status != "done"]
    lines = ([f"Sent to {', '.join(sent)}."] if sent else []) + ([f"Failed: {'; '.join(lost)}."] if lost else [])
    return " ".join(lines) + skipped, bool(lost) and not sent


async def direct(conv, given: dict, groups: list[dict], origin: str) -> tuple[str, bool]:
    """Send in the owner's own words (from Claude's tool): find where it goes, tidy it, and let the gate ask.
    from_clipboard=true sends the text on the owner's clipboard as it is (F121). Returns (text for Claude,
    is_error)."""
    clipped = ""
    if given.get("from_clipboard"):
        # F121: read the clipboard now, so the gate's read-back shows (and its yes is bound to) this exact text
        clipped = (await asyncio.to_thread(keymouse.clipboard)).strip()
        if not clipped:
            return "NOT SENT: tell the user: your clipboard has no text (an image can't be sent yet).", True
    text = clipped or whatsapp_reply.reply_words(str(given.get("text") or ""))
    # D298: the language the owner named, for a reply Jarvis writes (style); Claude writes its own text in it
    language = {"english": "english", "hindi": "hinglish", "hinglish": "hinglish"}.get(
        str(given.get("language") or "").lower(), "")
    style = "" if clipped else str(given.get("style") or "")
    style = style if style in ("funny", "contextual") else ""
    if not text and not style:
        return "error: what should the message say?", True
    if not style and whatsapp_compose.DEVANAGARI.search(text):  # D298: never Devanagari in a message
        return "NOT SENT: write the Hindi words in English letters (Hinglish) and call op send again.", True
    # D313: "at 6" / "in 30 minutes": saved after one yes now, sent at the time (services/whatsapp_later.py)
    try:
        later = whatsapp_later.due_of(given)
    except ValueError as error:
        return f"error: {error}", True
    if later and (given.get("groups") or given.get("tag")):
        return "NOT SCHEDULED: tell the user: a scheduled message goes to one group, and without @mentions.", True
    # several groups at once ("tell Events Team and Tech Wing that we start at 6")
    several = str(given.get("groups") or "").strip()
    if several:
        names, refused = broadcast_targets(given, community.load())
        if len(names) <= 1 and len(refused) == 0:  # one group named: exactly today's single send
            given = {**given, "group": names[0] if names else given.get("group")}
        elif not names:  # every group refused: nothing is submitted
            return "NOT SENT: tell the user: " + "; ".join(refused) + ".", True
        else:
            if style:
                return "NOT SENT: tell the user: I can't write one message for several groups; say the words.", True
            return await _broadcast(conv, names, refused, text, given, origin)  # Claude's words, as they are
    found = _target(given, groups)
    if isinstance(found, str):
        return f"NOT SENT: ask the user: {found}", True
    group, item = found
    whatsapp_reply.set_focus(group)  # F2: the next "that group" means this one
    if whatsapp_reply.active():
        whatsapp_reply.STATE["stage"] = "idle"  # this send replaces whatever the loop was waiting for
    if style:  # Jarvis writes it (D108), from that group's recent messages
        context = next((g.get("context") or [] for g in groups if g["name"] == group), [])
        try:
            polished = await whatsapp_compose.compose(item, style, text, context, group, language)
        except LookupError as error:
            return f"NOT SENT: tell the user: {error}.", True
    else:  # D335: Claude's text (or the owner's copied text) goes as it is: never re-worded behind their back
        polished = text
    action = (whatsapp_reply.action(item, polished, origin) if item
              else Action("whatsapp.send", {"group": group, "text": polished}, origin))
    if tags := tag_list(str(given.get("tag") or "")):  # F142: @mentions, picked from WhatsApp's own members list
        action.args["tags"] = tags
    if later:  # the yes now is the only yes; the gate's read-back says the time
        action = whatsapp_later.schedule_action(action, later)
    await whatsapp_reply.withdraw_sends(conv)
    whatsapp_offer.read_out(group, polished)  # D335: Claude knows what was read out
    outcome = await conv.gate.submit(action)
    if outcome.status == "asked":  # F28: a correction by voice changes THIS message instead of starting a new one
        orchestrator.focus("whatsapp_draft", "A WhatsApp message waits for the user's yes, to "
                           f"{spoken_name(group)}: {orchestrator.untrusted(polished, 'draft')} If the user corrects "
                           "a word (\"it's X not Y\", letters spelled out), call op send again with the WHOLE "
                           "corrected message for the same group; the old question is withdrawn.", 300)
    result, failed = orchestrator.tool_result([outcome])
    # D335: the exact words read out go back to Claude, even after a "stop" (it once denied writing them)
    return f"The message read out: {orchestrator.untrusted(polished, 'draft')}\n{result}", failed


EVERYONE = {"all", "everyone", "everybody", "sab", "sabko", "sabhi"}  # "tag everyone" = WhatsApp's @all


def tag_list(spoken: str) -> list[str]:
    """F142: the people to @mention, from Claude's `tag` ("Rahul, Riya", "all", "@Rahul and Riya"): names in the
    order said, "all" once for everyone, at most 10."""
    found: list[str] = []
    for part in spoken.replace(" and ", ",").replace("&", ",").split(","):
        name = " ".join(part.strip().lstrip("@").split())
        name = "all" if name.lower() in EVERYONE else name
        if name and name.lower() not in (f.lower() for f in found):
            found.append(name)
    return found[:10]


# ---------- a reaction (Claude's op react, D313) ----------

async def react(conv, given: dict, groups: list[dict], origin: str) -> tuple[str, bool]:
    """Claude's op react ("react with a thumbs up to Asha's message"): the emoji must be one of the short list; the
    message is found like a reply's (who wrote it, in which group, from the last check); the ONE gate reads it back
    and asks. Returns (text for Claude, is_error)."""
    # 1. the emoji, from the owner's words: only the short list
    emoji = whatsapp_chat.emoji_named(given.get("emoji"))
    if not emoji:
        return f"NOT DONE: tell the user: I only react with {', '.join(whatsapp_chat.REACTIONS)}.", True
    # 2. the message: the same search a reply uses; a reaction needs a message, not just a group
    found = _target(given, groups)
    if isinstance(found, str):
        return f"NOT DONE: ask the user: {found}", True
    group, item = found
    if item is None:
        return "NOT DONE: ask the user: Who wrote the message to react to?", True
    # 3. through the gate, one WhatsApp question at a time
    whatsapp_reply.set_focus(group)
    await whatsapp_reply.withdraw_sends(conv)
    action = Action("whatsapp.react", {"group": group, "message": item["message_id"], "emoji": emoji,
                                       "sender": item["sender"]}, origin)
    return orchestrator.tool_result([await conv.gate.submit(action)])


# ---------- housekeeping on a chat row (Claude's op chat, D313) ----------

async def housekeeping(conv, given: dict, origin: str) -> tuple[str, bool]:
    """Claude's op chat ("mute Events Team for a week", "pin it", "archive it", "mark it unread"): one confirmed
    group, any mode (a switched-off group is how an archived one is brought back), one of the eight `do` words. The
    gate runs it (a `change`: no question at the usual levels) and its refusal, such as the archive rule, comes back
    in words. Returns (text for Claude, is_error)."""
    do = str(given.get("do") or "").lower()
    kind = next((k for k, (on, off) in whatsapp_chat.HOUSEKEEPING.items() if do in (on, off)), "")
    if not kind:
        return "NOT DONE: do must be one of mute, unmute, pin, unpin, archive, unarchive, read or unread.", True
    settings = community.load()
    spoken = str(given.get("group") or "")
    named = community.find_groups(settings, spoken, include_off=True) if spoken else []
    if len(named) != 1:
        found = ", ".join(spoken_name(n) for n in named)
        return ("NOT DONE: ask the user: " + (f"Which group: {found}?" if named else "Which group?")), True
    args = {"group": named[0], "on": do == whatsapp_chat.HOUSEKEEPING[kind][0]}
    if do == "mute" and given.get("hours") not in (None, ""):
        args["hours"] = int(given["hours"]) if str(given["hours"]).lstrip("-").isdigit() else given["hours"]
    return orchestrator.tool_result([await conv.gate.submit(Action(f"whatsapp.{kind}", args, origin))])


# ---------- "undo that" ----------

async def undo_send(conv, origin: str) -> bool:
    """'Undo that' right after a WhatsApp send means deleting it for everyone (asked first, within the owner's
    time). True when it was about a send; False lets the gate's usual undo answer."""
    newest = wa_actions.last_send()
    if newest is None or conv.gate.cannot_undo != newest["described"]:  # something else changed since
        return False
    sent, why = wa_actions.deletable(newest["group"])
    if sent is None:
        await conv.speak(why[:1].upper() + why[1:] + ".")
        return True
    outcome = await conv.gate.submit(_delete_action(sent, origin))
    await conv.report(outcome)
    return True


def _delete_action(sent: dict, origin: str) -> Action:
    """The delete for one of Jarvis's sends: its group and id, and its text for the question."""
    return Action("whatsapp.delete_own", {"group": sent["group"], "message": sent["message_id"], "text": sent["text"]},
                  origin)


async def delete_last(conv, given: dict, origin: str) -> tuple[str, bool]:
    """Claude's op delete ("delete the last message I sent (in X)"): the owner's newest message in that group,
    typed by them or sent by Jarvis (D107), read from WhatsApp, within the owner's time, asked and read back first.
    Never anyone else's. Claude never handles message ids. Returns (text for Claude, is_error)."""
    # 1. the group, and the newest message of yours there as WhatsApp shows it (read back before anything happens)
    mine = await _last_own(conv, given)
    if isinstance(mine, str):
        return mine, True
    group, found = mine
    if why := wa_actions.own_message_too_old(str(found.get("time", ""))):
        return f"NOT DONE: tell the user: {why}.", True
    whatsapp_reply.set_focus(group)
    args = {"group": group, "message": str(found["id"]), "text": str(found.get("text", "")),
            "message_time": str(found.get("time", "")), "own": True}
    await whatsapp_reply.withdraw_sends(conv)  # one WhatsApp question at a time
    return orchestrator.tool_result([await conv.gate.submit(Action("whatsapp.delete_own", args, origin))])


async def _last_own(conv, given: dict) -> tuple[str, dict] | str:
    """(group, the owner's newest message there as WhatsApp shows it: {id, text, time}) for a delete or an edit,
    or a "NOT DONE: …" line for Claude. The group: the one named, else the chat in focus (F2), else where Jarvis
    last sent."""
    if given.get("group"):
        settings = community.load()
        named = community.find_groups(settings, str(given["group"]))
        if len(named) != 1:
            found = ", ".join(spoken_name(n) for n in named)
            return (f"NOT DONE: ask the user: Which group: {found}?" if named else
                    f"NOT DONE: tell the user: {community.not_found(settings, str(given['group']))}")
        group = named[0]
    elif whatsapp_reply.focus_group():
        group = whatsapp_reply.focus_group()
    elif wa_actions.last_send():
        group = wa_actions.last_send()["group"]
    else:
        return "NOT DONE: ask the user which group the message is in."
    found = await conv.whatsapp.request("last_own", {"group": group}, timeout=40)
    if not found or not found.get("found"):
        return f"NOT DONE: tell the user: I can't see a message of yours in {spoken_name(group)}."
    return group, found


def edited_words(old_text: str, given: dict) -> str:
    """F141: the message's new words. `text` = the whole new message; else `old` -> `new` replaces those words
    (every time they appear, any capitals: "Hush" -> "Rahul"). "" when `old` isn't in the message."""
    if str(given.get("text") or "").strip():
        return wa_actions.tidy(str(given["text"]))
    old, new = str(given.get("old") or "").strip(), str(given.get("new") or "").strip()
    if not old or not new:
        return ""
    pattern = re.compile(r"(?<!\w)" + re.escape(old) + r"(?!\w)", re.IGNORECASE)
    changed = pattern.sub(lambda _: new, old_text)
    return wa_actions.tidy(changed) if changed != old_text else ""


async def edit_last(conv, given: dict, origin: str) -> tuple[str, bool]:
    """Claude's op edit ("edit my last message, it's Rahul not Hush"), F141: the owner's newest message in that
    group is changed IN PLACE with WhatsApp's own Edit, never deleted and sent again. Read back (old -> new) and
    asked first; only within WhatsApp's 15 minutes. Returns (text for Claude, is_error)."""
    mine = await _last_own(conv, given)
    if isinstance(mine, str):
        return mine, True
    group, found = mine
    old_text = str(found.get("text", ""))
    if why := wa_actions.edit_too_old(str(found.get("time", ""))):
        return f"NOT DONE: tell the user: {why}. Don't delete or resend unless they say yes to that.", True
    new_text = edited_words(old_text, given)
    if not new_text:
        return ("NOT DONE: ask the user which words to change: their last message there says "
                f"{orchestrator.untrusted(old_text, 'message')}"), True
    whatsapp_reply.set_focus(group)
    args = {"group": group, "message": str(found["id"]), "text": old_text, "new": new_text,
            "message_time": str(found.get("time", ""))}
    await whatsapp_reply.withdraw_sends(conv)  # one WhatsApp question at a time
    return orchestrator.tool_result([await conv.gate.submit(Action("whatsapp.edit", args, origin))])


# ---------- opening and closing a group chat (D116; split out of services/whatsapp.py) ----------

async def open_or_close(conv, op: str, spoken: str, origin: str) -> tuple[str, bool]:
    """Claude's ops open (group: the words said for it) and close (the chat that is open), D116. Only the
    community's groups: a private chat is never opened or closed. Returns (text for Claude, is_error)."""
    if op == "open":
        settings = community.load()
        matches = community.find_groups(settings, spoken) if spoken else []
        if len(matches) != 1:
            found = ", ".join(spoken_name(n) for n in matches)
            return ("NOT DONE: ask the user which group: " + found if matches else
                    f"NOT DONE: tell the user: {community.not_found(settings, spoken or 'that')}"), True
        action = Action("whatsapp.open", {"group": matches[0]}, origin)
        whatsapp_reply.set_focus(matches[0])
    else:
        action = Action("whatsapp.close", {}, origin)
        whatsapp_reply.set_focus("")  # closed: no chat is "that group" any more
    outcome = await conv.gate.submit(action)
    if outcome.status == "asked":  # F19: "NOT DONE YET …", so a later step of the request waits for the answer
        return orchestrator.tool_result([outcome])
    return outcome.message, outcome.status != "done"


# ---------- what was sent today (moved from services/whatsapp.py, size limit) ----------

def sent_today() -> str:
    """What Jarvis sent in WhatsApp today, as plain lines for Claude to read out."""
    sent = wa_actions.sent_today()
    if not sent:
        return "Jarvis sent nothing in WhatsApp today."
    lines = [f"{time.strftime('%H:%M', time.localtime(s['at']))} to {spoken_name(s['group'])}: \"{s['text']}\""
             + (" (by itself, auto mode)" if s.get("auto") else "") + (" (deleted)" if s["deleted"] else "")
             for s in sent]
    auto = sum(1 for s in sent if s.get("auto"))  # D131: the day's summary says what went out by itself
    groups = len({s["group"] for s in sent})
    return (f"Sent today ({len(sent)}, in {groups} group{'s' if groups != 1 else ''}; {auto} by itself, "
            f"{len(sent) - auto} you approved):\n" + "\n".join(lines))
