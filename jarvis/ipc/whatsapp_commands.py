"""The WhatsApp assistant's commands (v1.19), for the web UI's WhatsApp settings and the usertests.

Split out of commands.py (its size limit). `Commands` inherits these, so every `cmd_whatsapp_*` here is in the
same command table, with the same rules: commands only translate requests into calls on the WhatsApp services
and the conversation; the logic lives there.
"""

import asyncio
import time

from jarvis.actions import gate as gate_module
from jarvis.actions.registry import Action
from jarvis.core import log
from jarvis.whatsapp import community

logger = log.get("commands")
# going through the whole WhatsApp chat list (finding the community, its groups, unread counts) takes a while,
# longer while WhatsApp is in the background
SCAN_TIMEOUT_S = 150


def _respell(old: str, new: str) -> None:
    """Replace a community's typed name by WhatsApp's own spelling of it; its groups follow."""
    settings = community.load()
    settings["communities"] = [new if c == old else c for c in settings["communities"]]
    for group in settings["groups"]:
        if group["community"] == old:
            group["community"] = new
    community.save(settings)


class WhatsAppCommands:
    """The cmd_whatsapp_* handlers. Needs self.conv (the Conversation) and self.whatsapp (the extension link)."""


    async def cmd_whatsapp(self, args: dict, origin: str) -> dict:
        """the WhatsApp assistant's communities, its groups (each with its community, "" = other) and modes"""
        settings = community.load()
        return {"communities": settings["communities"], "groups": settings["groups"],
                "periodic": settings["periodic"], "limits": settings["limits"],
                "people": settings["people"], "context_messages": settings["context_messages"],
                "day_start_hour": settings["day_start_hour"], "summary_hours": settings["summary_hours"],
                "read_media": settings["read_media"], "join_send": settings["join_send"],
                "connected": self.whatsapp.connected, "extension": self.whatsapp.hello.get("version", "")}

    def _owner_only(self, origin: str, what: str) -> None:
        """Changing which chats are inside is the owner's alone (here, or signed on the phone)."""
        if not gate_module.by_owner(origin):
            raise PermissionError(f"{what} can only be changed on this computer")

    async def _saved(self, settings: dict, origin: str, what: str) -> dict:
        """After any change to the chats: the extension's own boundary follows at once; answer with the new lists."""
        await self.whatsapp.send_allowed()
        logger.info("WhatsApp %s (from %s)", what, origin)  # never a name (whatsapp.md §5)
        return {"communities": settings["communities"], "groups": settings["groups"]}

    async def cmd_whatsapp_add_community(self, args: dict, origin: str) -> dict:
        """name=… add this community to the WhatsApp assistant (it starts with no groups)"""
        self._owner_only(origin, "WhatsApp's chats")
        return await self._saved(community.add_community(str(args.get("name", ""))), origin, "community added")

    async def cmd_whatsapp_remove_community(self, args: dict, origin: str) -> dict:
        """name=… take this community and all its groups out (they are outside at once)"""
        self._owner_only(origin, "WhatsApp's chats")
        return await self._saved(community.remove_community(str(args.get("name", ""))), origin, "community removed")

    async def cmd_whatsapp_health(self, args: dict, origin: str) -> dict:
        """is WhatsApp open and connected, and does Jarvis still recognise every part of its page?"""
        return await self.whatsapp.request("health")

    async def cmd_whatsapp_find_community(self, args: dict, origin: str) -> dict:
        """name=… look for one of your typed communities in WhatsApp; one match is saved with WhatsApp's spelling"""
        typed = str(args.get("name", ""))
        if typed not in community.load()["communities"]:
            raise ValueError("add the community in Settings first")
        found = await self.whatsapp.request("list_communities", timeout=SCAN_TIMEOUT_S)
        matches = community.match_community(typed, found["communities"])
        if len(matches) == 1 and matches[0] != typed:
            _respell(typed, matches[0])  # the same community (same key): its groups are kept
            await self.whatsapp.send_allowed()
        logger.info("WhatsApp community search: %d communities, %d match (from %s)",
                    len(found["communities"]), len(matches), origin)  # never the names
        return {"matches": matches, "communities": found["communities"], "scanned": found["scanned"],
                "community": matches[0] if len(matches) == 1 else typed,
                **({"archived_left_closed": True} if found.get("archived_left_closed") else {})}  # D315: said by the UI

    async def cmd_whatsapp_groups(self, args: dict, origin: str) -> dict:
        """community=… that community's groups as WhatsApp lists them: {groups, scanned} (to confirm; nothing saved)"""
        name = str(args.get("community", ""))
        if name not in community.load()["communities"]:
            raise ValueError("choose one of your communities first")
        return await self.whatsapp.request("list_groups", {"community": name}, timeout=SCAN_TIMEOUT_S)

    async def cmd_whatsapp_confirm(self, args: dict, origin: str) -> dict:
        """community=… groups=[{name, announcements}] the groups you confirmed in it: only these are inside"""
        self._owner_only(origin, "WhatsApp's chats")
        groups = [{"name": str(g["name"]), "announcements": bool(g.get("announcements")),
                   **({"archived": bool(g["archived"])} if "archived" in g else {})}  # D315: found in Archived
                  for g in args.get("groups") or [] if isinstance(g, dict) and str(g.get("name", "")).strip()]
        settings = community.confirm(str(args.get("community", "")), groups)
        return await self._saved(settings, origin, f"groups confirmed: {len(groups)}")

    async def cmd_whatsapp_chats(self, args: dict, origin: str) -> dict:
        """your groups that are in no community and not yet confirmed: {chats, scanned} (nothing saved)"""
        found = await self.whatsapp.request("list_chats", timeout=SCAN_TIMEOUT_S)  # a refusal is passed on as the error
        taken = {g["name"] for g in community.load()["groups"]}
        return {"chats": [c for c in found["chats"] if c["name"] not in taken], "scanned": found["scanned"]}

    async def cmd_whatsapp_add_groups(self, args: dict, origin: str) -> dict:
        """groups=[{name}] confirm these standalone groups (each starts read-only)"""
        self._owner_only(origin, "WhatsApp's chats")
        groups = [{"name": str(g["name"]).strip()} for g in args.get("groups") or []
                  if isinstance(g, dict) and str(g.get("name", "")).strip()]
        return await self._saved(community.add_groups(groups), origin, f"other groups added: {len(groups)}")

    async def cmd_whatsapp_remove_group(self, args: dict, origin: str) -> dict:
        """group=… take one group out of the boundary (its community stays)"""
        self._owner_only(origin, "WhatsApp's chats")
        return await self._saved(community.remove_group(str(args.get("group", ""))), origin, "group removed")

    async def cmd_whatsapp_unread(self, args: dict, origin: str) -> list:
        """unread messages in each confirmed group: {groups, partial} (partial: WhatsApp was hidden, F130)"""
        return await self.whatsapp.request("unread", timeout=SCAN_TIMEOUT_S)

    async def cmd_whatsapp_read(self, args: dict, origin: str) -> dict:
        """group=… count=… [since=YYYY-MM-DD] the last messages of one confirmed group (opens it in WhatsApp)"""
        count = int(args.get("count") or community.load()["context_messages"])
        wanted = {"group": str(args.get("group", "")), "count": count}
        if args.get("since"):  # F9: only messages from this day on (the check's day window)
            wanted["since"] = str(args["since"])
        return await self.whatsapp.request("read", wanted, timeout=60)

    async def cmd_whatsapp_learn(self, args: dict, origin: str) -> dict:
        """read every switched-on group's last 100 messages again and keep your own lines, to learn how you write
        (D299; `python run.py style learn`). Groups with unread messages are skipped; nothing is sent"""
        from jarvis.services import whatsapp, whatsapp_readback

        if whatsapp.running():  # one WhatsApp page: a check or a read-back at a time
            raise RuntimeError("a WhatsApp check is running; try again in a minute")
        if self.conv.whatsapp is None or not self.conv.whatsapp.connected:
            raise RuntimeError("WhatsApp isn't open: open it, then try again")
        return await whatsapp_readback.run_read_back(self.conv, again=True)

    async def cmd_whatsapp_style(self, args: dict, origin: str) -> dict:
        """how Jarvis writes your WhatsApp replies (F451): the written summary of how you text, when it was written,
        and how many of your messages it learns from (a read; the summary is written after checks)"""
        from jarvis.services import whatsapp_learn

        written = whatsapp_learn.summary()
        return {"summary": written.get("text", ""), "made_at": written.get("made_at", 0),
                "messages": whatsapp_learn.count_mine(), "needs": whatsapp_learn.SUMMARY_MIN}

    async def cmd_whatsapp_style_forget(self, args: dict, origin: str) -> dict:
        """forget the written summary of how you text (F451); it is written again from your messages later"""
        from jarvis.services import whatsapp_learn

        return {"forgot": whatsapp_learn.forget_summary()}

    async def cmd_whatsapp_forget(self, args: dict, origin: str) -> dict:
        """[group=…] forget the saved WhatsApp summaries of one group, or of every chat (F10)"""
        from jarvis.services import whatsapp_notes

        if origin not in gate_module.LOCAL_ORIGINS:  # at this computer only (D175: not even signed on the phone)
            raise PermissionError("WhatsApp summaries can only be forgotten on this computer")
        group = str(args.get("group") or "")
        if group:
            community.find_group(community.load(), group)  # the exact name of a confirmed group, else Outside
        return {"forgotten": whatsapp_notes.forget(group)}

    async def cmd_whatsapp_dry_check(self, args: dict, origin: str) -> dict:
        """the whole check with nothing sent: the digest, what auto mode would send, what would be offered"""
        from jarvis.services import whatsapp_due

        return await whatsapp_due.dry_check(self.conv)

    async def cmd_whatsapp_check(self, args: dict, origin: str) -> str:
        """group=… (optional) the WhatsApp digest (every group with news), or what's new in one group, and the offer
        to reply; read-only (auto mode sends only from a spoken check)"""
        from jarvis.services import whatsapp, whatsapp_reply

        if args.get("group"):
            said = await whatsapp.summary(self.conv, str(args["group"]))
        else:
            said = await whatsapp.check(self.conv, held=True)  # F254: with what waits for the round-up
        return said + whatsapp_reply.offer(whatsapp.LAST.get("groups") or [])

    async def cmd_whatsapp_mode(self, args: dict, origin: str) -> dict:
        """group=… mode=off|read|draft|auto one group's mode (yours to change: the web UI; never a brain)"""
        if not gate_module.by_owner(origin):  # like the safety level: only you (here, or signed on your phone)
            raise PermissionError("a WhatsApp group's mode can only be changed on this computer")
        name, mode = str(args.get("group", "")), str(args.get("mode", ""))
        group = community.find_group(community.load(), name)
        if mode == "auto" and group["announcements"]:  # the owner's answer (D103 #5): never auto there
            raise ValueError("the announcements group never sends by itself")
        settings = community.set_mode(name, mode)
        logger.info("WhatsApp %s set to %s (from %s)", community.label(settings, name), mode, origin)
        await self.whatsapp.send_allowed()  # an "off" group is outside for the extension too, at once
        return {"groups": settings["groups"]}

    async def cmd_whatsapp_join(self, args: dict, origin: str) -> dict:
        """group=… on=true|false let Jarvis join that Auto group's conversations (D319; yours, never a brain's)"""
        if not gate_module.by_owner(origin):  # like a group's mode: only you
            raise PermissionError("Join in can only be changed by you")
        name, on = str(args.get("group", "")), bool(args.get("on"))
        settings = community.set_join(name, on)
        logger.info("WhatsApp %s join in %s (from %s)", community.label(settings, name), "on" if on else "off", origin)
        return {"groups": settings["groups"]}

    async def cmd_whatsapp_periodic(self, args: dict, origin: str) -> dict:
        """enabled=true|false minutes=5|15|30|60 watch my groups: check and reply by itself (yours only; default off).
        minutes left out keeps the interval you chose. Changing only the interval starts no check now."""
        from jarvis.services import whatsapp

        if not gate_module.by_owner(origin):  # like the modes: only you (here, or signed on your phone)
            raise PermissionError("WhatsApp's periodic checks can only be switched on this computer")
        was = community.load()["periodic"]
        settings = community.set_periodic(args.get("enabled") in (True, "true", 1, "on"),
                                          int(args.get("minutes", was.get("minutes", 5))))
        logger.info("WhatsApp periodic checks %s, every %d min (from %s)",
                    "on" if settings["periodic"]["enabled"] else "off", settings["periodic"]["minutes"], origin)
        if settings["periodic"]["enabled"] == bool(was.get("enabled")):
            return {"periodic": settings["periodic"]}  # only the interval changed: the next check simply waits for it
        await whatsapp.watch(settings["periodic"]["enabled"])  # on: starts within the minute; off: stops now
        if settings["periodic"]["enabled"]:
            # F244: a check by itself never opens WhatsApp (F38), so with no window open it would never run; switching
            # on opens it out of sight, as at start. In the background: the switch answers at once
            asyncio.create_task(self._open_whatsapp_for_watching())
        return {"periodic": settings["periodic"]}

    async def _open_whatsapp_for_watching(self) -> None:
        """F244: open WhatsApp out of sight after "Watch my groups" was switched on; log what happened."""
        from jarvis.services import whatsapp_window

        try:
            logger.info("WhatsApp for watching: %s", await whatsapp_window.open_at_start(self.conv))
        except Exception:  # no Hyprland, a broken settings file: the switch itself still worked
            logger.exception("WhatsApp for watching failed")

    async def cmd_whatsapp_limits(self, args: dict, origin: str) -> dict:
        """limits={…} change auto mode's limits, always-ask topics and people, messages read per group, whether
        voice notes and pictures are read (read_media) and whether join-ins go out by themselves (join_send)"""
        if not gate_module.by_owner(origin):  # like the modes: only you (here, or signed on your phone)
            raise PermissionError("WhatsApp limits can only be changed on this computer")
        settings = community.set_limits(dict(args.get("limits") or {}))
        logger.info("WhatsApp limits changed (from %s)", origin)  # never the topics or people themselves
        return {"limits": settings["limits"], "people": settings["people"],
                "context_messages": settings["context_messages"], "day_start_hour": settings["day_start_hour"],
                "summary_hours": settings["summary_hours"], "read_media": settings["read_media"],
                "join_send": settings["join_send"]}  # D319

    async def cmd_whatsapp_people(self, args: dict, origin: str) -> dict:
        """people=[{name, rule}] a rule per person: ask, draft or skip (yours only)"""
        if not gate_module.by_owner(origin):  # like the limits: only you (here, or signed on your phone)
            raise PermissionError("WhatsApp people rules can only be changed on this computer")
        settings = community.set_people(args.get("people"))
        logger.info("WhatsApp people rules changed (from %s)", origin)  # never the names themselves
        return {"people": settings["people"]}

    # ---------- Waiting and Later (v1.46 part 13, D314): the phone's and the web page's lists ----------

    async def cmd_whatsapp_waiting(self, args: dict, origin: str) -> list:
        """the replies ready to send (read only): [{index, group, sender, question, reply}]"""
        from jarvis.services import whatsapp_reply

        return whatsapp_reply.waiting_drafts()

    async def cmd_whatsapp_later(self, args: dict, origin: str) -> list:
        """the scheduled sends (read only): [{id, group, text, due, when, state}], the soonest first"""
        from jarvis.actions import whatsapp_later

        return [{"id": e["id"], "group": e["group"], "text": e["text"], "due": e["due"],
                 "when": whatsapp_later.when_words(e["due"]), "state": e.get("state", "pending")}
                for e in whatsapp_later.pending()]

    def _own_draft_call(self, args: dict, origin: str) -> tuple:
        """Who may send or skip a waiting draft (yours only: here, or signed on your phone) and which draft:
        (index, group, reply, message_id, the origin the gate sees, signed). A signed phone call goes to the gate as the
        phone ("remote:<id>": its rules for the level), and its signature is the yes."""
        if not gate_module.by_owner(origin):
            raise PermissionError("Waiting replies can only be sent or skipped here or signed on your phone")
        signed = origin.startswith(gate_module.SIGNED)
        gate_origin = f"remote:{origin[len(gate_module.SIGNED):]}" if signed else origin
        return (args.get("index"), str(args.get("group", "")), str(args.get("reply", "")),
                str(args.get("message_id", "")), gate_origin, signed)

    async def cmd_whatsapp_send_draft(self, args: dict, origin: str) -> dict:
        """index=… message_id=… group=… reply=… send one waiting reply through the safety gate (yours
        only; the message, group and reply words must still match the list you saw, or nothing is sent)"""
        from jarvis.services import whatsapp_reply

        index, group, reply, message_id, gate_origin, signed = self._own_draft_call(args, origin)
        try:
            message = await whatsapp_reply.send_one(self.conv, index, gate_origin, signed, group, reply, message_id)
        except LookupError as error:
            raise ValueError(str(error)) from error
        # M6: only that it went to the gate (it may have been asked, denied or failed); never its words or group
        logger.info("a waiting WhatsApp reply was put to the safety gate from %s", origin.split(":")[0])
        return {"message": message}

    async def cmd_whatsapp_skip_draft(self, args: dict, origin: str) -> dict:
        """index=… message_id=… group=… reply=… skip one waiting reply: nothing is sent (yours only)"""
        from jarvis.services import whatsapp_reply

        index, group, reply, message_id, _, _ = self._own_draft_call(args, origin)
        try:
            return {"message": whatsapp_reply.skip_one(index, group, reply, message_id)}
        except LookupError as error:
            raise ValueError(str(error)) from error

    async def cmd_whatsapp_cancel_later(self, args: dict, origin: str) -> dict:
        """id=… cancel one scheduled send, by the id the list shows (yours only)"""
        from jarvis.actions import whatsapp_later
        from jarvis.services import whatsapp_later as later_loop

        if not gate_module.by_owner(origin):
            raise PermissionError("Scheduled sends can only be cancelled on this computer or signed on your phone")
        which = str(args.get("id", "")).strip()
        if not whatsapp_later.get(which):  # an id only: never "all" or "next" from a screen
            raise ValueError("That scheduled send isn't there any more. Open the list again")
        await later_loop.cancel(self.conv, which)  # also withdraws its open question (I2)
        logger.info("a scheduled WhatsApp send was cancelled from %s", origin.split(":")[0])
        return {"message": "Cancelled."}

    async def cmd_whatsapp_test(self, args: dict, origin: str) -> dict:
        """op=chat|probe|dry|send|edit|delete|last|react|reload (name=…, text=…, tags=[…]) try sending on YOUR OWN
        test chat only (usertest); edit = change the last test send's words (F141); dry with tags = type the
        @mentions too (F142); react = react to your newest message there and take it back; reload = the extension
        re-reads its files after an update"""
        from jarvis.actions import whatsapp as whatsapp_actions

        if origin not in gate_module.LOCAL_ORIGINS:  # at this computer only (D175: not even signed on the phone)
            raise PermissionError("WhatsApp tests can only be run on this computer")
        op, settings = str(args.get("op", "")), community.load()
        if op == "chat":  # set the test chat: never one of the community's groups (those are never for tests)
            name = str(args.get("name", "")).strip()
            if name and any(g["name"] == name for g in settings["groups"]):
                raise ValueError("the test chat must not be one of your chats")
            settings["test_chat"] = name
            community.save(settings)
            await self.whatsapp.send_allowed()  # the extension learns it at once
            return {"test_chat": name}
        group, text = settings["test_chat"], str(args.get("text", ""))
        if op == "clear":  # empty the test chat's message box (a stopped try may leave text there)
            return await self.whatsapp.request("clear_box", {"group": group}, timeout=30, test=True)
        if op == "last":  # read only: your newest message there (what "delete the last message I sent" finds)
            return await self.whatsapp.request("last_own", {"group": group}, timeout=40, test=True)
        if op == "reload":  # the extension answers, then reloads itself (and reconnects within ~30 s)
            return await self.whatsapp.request("reload", timeout=10)
        if op == "react":  # the usertest's --react-test: react to your newest message there, then take it back
            return await self._test_react(group, args.get("emoji"), origin)
        if op == "probe":  # structure only: which sending parts are found; a message's menu opened and closed
            return await self.whatsapp.request("probe_send", {"group": group}, timeout=40, test=True)
        if op == "dry":  # typed, checked and cleared again: nothing is sent
            tags = [str(t) for t in args.get("tags") or []][:10]
            return await self.whatsapp.request("send", {"group": group, "text": whatsapp_actions.tidy(text),
                                                        "dry": True, "tags": tags}, timeout=60, test=True)
        async def tried(work, *given) -> str:
            """Run a test send/delete in a worker thread (it waits for WhatsApp); a failure is said, not raised."""
            try:
                return await asyncio.get_running_loop().run_in_executor(None, work, *given)
            except Exception as error:
                return f"That didn't work: {error}"

        if op == "send":  # a real send: through the gate, which asks you first
            async def send() -> str:
                return await tried(whatsapp_actions.test_send, text)
            outcome = self.conv.gate.ask([Action("whatsapp.test_send", {"text": text}, origin)],
                                         f"Send \"{whatsapp_actions.tidy(text)}\" to your test chat?", origin,
                                         "a test send to your own chat", on_yes=send)
        elif op == "edit":  # F141: the last test send's words, changed in place (asked first)
            async def edit() -> str:
                return await tried(whatsapp_actions.test_edit, text)
            outcome = self.conv.gate.ask([Action("whatsapp.test_edit", {"text": text}, origin)],
                                         f"Change your last test message to \"{whatsapp_actions.tidy(text)}\"?",
                                         origin, "editing a test send", on_yes=edit)
        elif op == "delete":
            async def delete() -> str:
                return await tried(whatsapp_actions.test_delete)
            outcome = self.conv.gate.ask([Action("whatsapp.test_delete", {}, origin)],
                                         "Delete your last test message for everyone?", origin,
                                         "deleting a test send", on_yes=delete)
        else:
            raise ValueError("op must be chat, probe, dry, send, edit, delete, last, react or reload")
        return {"status": outcome.status, "message": outcome.message, "token": outcome.token}

    async def _test_react(self, group: str, emoji, origin: str) -> dict:
        """The test chat only (the channel's test=True path): ask first, then react to your newest message there
        with one emoji from the short list and take the reaction back, so the chat is left as it was."""
        from jarvis.actions.whatsapp_chat import react_emoji

        wanted = react_emoji(emoji or "👍")
        if not wanted:
            raise ValueError("that emoji isn't one Jarvis reacts with")

        async def react() -> str:
            """Find the newest own message, add the emoji, remove it again (each step checked by the extension)."""
            last = await self.whatsapp.request("last_own", {"group": group}, timeout=40, test=True)
            if not last.get("found") or not last.get("id"):
                return "That didn't work: no message of yours in the test chat."
            args = {"group": group, "message": last["id"], "emoji": wanted}
            try:
                await self.whatsapp.request("react", args, timeout=45, test=True)
                await self.whatsapp.request("react", {**args, "remove": True}, timeout=45, test=True)
            except Exception as error:
                return f"That didn't work: {error}"
            return f"Reacted with {wanted} and took it back."

        outcome = self.conv.gate.ask([Action("whatsapp.test_react", {"emoji": wanted}, origin)],
                                     f"React {wanted} to your newest message in your test chat, then take it back?",
                                     origin, "a test reaction in your own chat", on_yes=react)
        return {"status": outcome.status, "message": outcome.message, "token": outcome.token}

    async def cmd_whatsapp_poll(self, args: dict, origin: str) -> dict:
        """group=… the newest poll's counts and who hasn't voted, from a confirmed group (read only; opens it, which
        marks it read): {poll, silent}. The usertest's --poll"""
        from jarvis.services import whatsapp, whatsapp_track

        given = {"group": str(args.get("group", "")), "about": "poll"}
        busy = whatsapp.running()  # M4: a running check owns the page; never open a second chat beside it
        poll, _ = await whatsapp_track.poll_op(self.conv, {**given, "op": "poll"}, busy)
        silent, _ = await whatsapp_track.poll_op(self.conv, {**given, "op": "unanswered"}, busy)
        return {"poll": poll, "silent": silent}

    async def cmd_whatsapp_sent(self, args: dict, origin: str) -> list:
        """what Jarvis sent in WhatsApp today (kept in memory only): [{time, group, text, status, deleted}]"""
        from jarvis.actions import whatsapp as whatsapp_actions

        return [{"time": time.strftime("%H:%M", time.localtime(s["at"])), "group": s["group"], "text": s["text"],
                 "status": s["status"], "deleted": s["deleted"]} for s in whatsapp_actions.sent_today()]

    async def cmd_whatsapp_probe(self, args: dict, origin: str) -> dict:
        """how the WhatsApp page is built (ids, roles, control names; never message text): to fix its selectors.
        search=N (F447): also type confirmed group N's name in the search and sample how the results are drawn"""
        search = int(args.get("search") or 0)
        if not search:
            return await self.whatsapp.request("probe")
        return await self.whatsapp.request("probe", {"search": search}, timeout=40)  # 10 s of samples, then the rest

    async def cmd_whatsapp_probe_kinds(self, args: dict, origin: str) -> dict:
        """how WhatsApp marks groups and people: each row's icon words and the open chat's header kind (no names)"""
        return await self.whatsapp.request("probe_kinds")

    async def cmd_whatsapp_probe_archived(self, args: dict, origin: str) -> dict:
        """how WhatsApp's Archived folder is built (D315): entry, view, Back button, rows as counts (no names)"""
        return await self.whatsapp.request("probe_archived", timeout=SCAN_TIMEOUT_S)


# ---------- how much memory Jarvis uses ----------

