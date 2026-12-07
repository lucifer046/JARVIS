"""Updating Jarvis from its screens (v1.29, D238; v1.40, D272): the update state, and Install pressed.

    ctl updates [check=true]   -> {status, runs}      the state (check: ask GitHub now) and the last runs
    ctl update_install         install the update now: your click on Install is the yes

Mixed into ipc/commands.py's Commands, like PanelCommands. The install still goes through the safety gate (it is the
action jarvis.update, audited as always); a click in the web UI or the bar panel only answers the gate's question at
once, because pressing Install is already you saying yes (v1.40: it used to ask "Install the update?" a second time).
A phone's Install is not a click at the PC: it keeps the question under the bell, answered with your fingerprint.
update.py then installs and restarts Jarvis by itself (and goes back if the new version doesn't come up).
"""

import asyncio

from jarvis.actions.registry import Action


class UpdateCommands:
    """The update commands; self.conv is the Conversation (set by Commands)."""

    async def cmd_updates(self, args: dict, origin: str) -> dict:
        """v1.29 (D238): the update state (check=true: ask GitHub now, a few seconds) and the last runs, newest
        first. Installing goes through `update_install`; undoing through `do` (jarvis.update_undo): the gate decides"""
        from jarvis.actions import update

        loop = asyncio.get_running_loop()
        found = await loop.run_in_executor(None, update.check, bool(args.get("check")))
        runs = (await loop.run_in_executor(None, update.history)).get("runs", [])
        return {"status": found, "runs": list(reversed(runs))[:10]}

    async def cmd_update_install(self, args: dict, origin: str) -> dict:
        """v1.40: Install pressed in the web UI or the bar panel: install now and restart, without asking again"""
        outcome = await self.conv.gate.submit(Action("jarvis.update", {}, origin))
        # the gate asked (task / ask level): the click was the yes, so answer it here, at the PC, before the question
        # is said. A phone or an unrecognised voice is never answered for: its question stays open for the
        # fingerprint or a key
        if outcome.status == "asked" and not origin.startswith("remote:") and origin != "guest":
            outcome = (await self.conv.gate.answer(outcome.token, True, origin))[0]
        await self.conv.report(outcome)  # "Installing the update: Jarvis restarts in a minute or two."
        return {"status": outcome.status, "message": outcome.message, "token": outcome.token}
