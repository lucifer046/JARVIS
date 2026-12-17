"""WhatsApp assistant checks for v1.46 (more chats, more actions, more control). Run through whatsapp.py:

  python usertests/whatsapp.py --chats                 your chats as saved (communities, other groups, each mode, the
                                                       people rules, the media switch) and, if Jarvis runs, the other
                                                       groups WhatsApp's own "Groups" filter shows (nothing is saved)
  python usertests/whatsapp.py --broadcast-dry "A and B" [--text "TEXT"]
                                                       which groups a send to several would reach, and which names are
                                                       refused and why. Reads only your settings: nothing is sent
  python usertests/whatsapp.py --later                 the messages scheduled for later, and any that were missed
  python usertests/whatsapp.py --react-test [EMOJI]    reacts to your newest message in YOUR TEST CHAT ONLY (set it
                                                       with --test-chat), then takes the reaction back. Asks first
  python usertests/whatsapp.py --poll N                the newest poll in confirmed group N, and who hasn't voted
                                                       (opens the group, which marks it read; sends nothing)
  python usertests/whatsapp.py --media [N]             the voice-note, picture and document switch, and what one
                                                       check of group N would read. Nothing is fetched or sent
  python usertests/whatsapp.py --probe-archived        how WhatsApp's Archived folder is built (its entry, Back button,
                                                       rows as counts; no names). Opens the folder in the WhatsApp tab
                                                       and puts the page back; unarchives nothing (D315, part 15)

Each one changes nothing unless it says so: --broadcast-dry never sends, --later only lists, --react-test asks you
(y/N) and only touches the test chat, --poll, --media and --probe-archived read. Names and messages show only on
your screen.
"""

from usertests.harness import Report

MEDIA_KINDS = ("voice", "image", "document")  # the message types the extension reports for media
MEDIA_PER_CHECK = 5  # services/whatsapp_media.py: files read per group per check


def add_arguments(parser) -> None:
    """The new options, added to whatsapp.py's parser."""
    parser.add_argument("--chats", action="store_true", help="your chats and modes; the groups WhatsApp's filter shows")
    parser.add_argument("--broadcast-dry", metavar="NAMES", help="which groups a send to several would reach (no send)")
    parser.add_argument("--text", default="", help="--broadcast-dry: the words, only shown back")
    parser.add_argument("--later", action="store_true", help="messages scheduled for later (read only)")
    parser.add_argument("--react-test", nargs="?", const="👍", metavar="EMOJI",
                        help="react in YOUR TEST CHAT only, then take it back (asks first)")
    parser.add_argument("--poll", type=int, metavar="N", help="the newest poll in confirmed group N (read only)")
    parser.add_argument("--media", nargs="?", const=0, type=int, metavar="N",
                        help="the media switch; what a check of group N would read (nothing fetched)")
    parser.add_argument("--probe-archived", action="store_true",
                        help="how WhatsApp's Archived folder is built (structure only, no names; unarchives nothing)")


def chosen(options) -> bool:
    """Did the person pick one of the new sections?"""
    return bool(options.chats or options.broadcast_dry is not None or options.later
                or options.react_test is not None or options.poll is not None or options.media is not None
                or options.probe_archived)


def run(options) -> Report:
    """Run the chosen section and return its report (whatsapp.py prints it)."""
    if options.chats:
        report = Report("WhatsApp: your chats (v1.46)", "your settings; Jarvis running for the live list",
                        should_see="each community with its groups and modes, your other groups, then the groups "
                                   "WhatsApp's Groups filter shows that you have not confirmed")
        show_chats(report)
    elif options.broadcast_dry is not None:
        report = Report("WhatsApp: one message to several groups, dry (v1.46)", "your groups confirmed",
                        should_see="the groups that would get it, and every refused name with its reason; nothing sent")
        broadcast_dry(report, options.broadcast_dry, options.text)
    elif options.later:
        report = Report("WhatsApp: messages scheduled for later (v1.46)", "Jarvis running",
                        should_see="each scheduled message with its group, time and state; or that none is scheduled")
        show_later(report)
    elif options.react_test is not None:
        report = Report("WhatsApp: a reaction in your test chat (v1.46)",
                        "Jarvis running, WhatsApp open, your test chat set, a message of yours in it",
                        should_see="the question, then \"Reacted with 👍 and took it back.\"; the reaction appeared "
                                   "and went away in WhatsApp",
                        next_step="if it failed, run --test-probe: the reaction part shows what the page looks like")
        react_test(report, options.react_test)
    elif options.probe_archived:
        report = Report("WhatsApp: the Archived folder's structure (v1.46 part 15)", "Jarvis running, WhatsApp open",
                        should_see="the Archived entry found (and its number), the folder's Back button and heading, "
                                   "its rows as counts, and the page put back; no chat name anywhere",
                        next_step="send this output: its parts are fixed in selectors.js and whatsapp.md §6")
        probe_archived(report)
    elif options.poll is not None:
        report = Report("WhatsApp: a poll's results (v1.46)", "Jarvis running, WhatsApp open, a group with a poll",
                        should_see="the poll's options with counts; who hasn't voted when the card names its voters",
                        next_step="if the poll or members were not found, run --test-probe and send the poll part")
        show_poll(report, options.poll)
    else:
        report = Report("WhatsApp: voice notes, pictures and documents (v1.46)", "your settings; Jarvis running for N",
                        should_see="whether reading is on, whether a Groq key is set, and the media in group N")
        show_media(report, options.media)
    return report


# ---------- the sections ----------

def _group(report: Report, number: int) -> str | None:
    """The name of confirmed group N, or None (the report then says so)."""
    from jarvis.whatsapp import community

    groups = community.load()["groups"]
    if not 1 <= number <= len(groups):
        report.fail(f"confirm your groups in Settings first; there are {len(groups)} now")
        return None
    return groups[number - 1]["name"]


def show_chats(report: Report) -> None:
    """Saved chats offline; then the live list of groups not yet chosen (it presses WhatsApp's Groups filter and
    puts the filter back; nothing is saved)."""
    from jarvis.ipc import socket as ipc
    from jarvis.whatsapp import community

    settings = community.load()
    groups = settings["groups"]
    report.details.append(f"{len(settings['communities'])} communities, {len(groups)} chats confirmed")
    for number, group in enumerate(groups, 1):
        where = f"community {settings['communities'].index(group['community']) + 1}" \
            if group.get("community") in settings["communities"] else "other group"
        note = "  (announcements)" if group["announcements"] else ""
        report.details.append(f"  {number}. {group['mode']:<5} {group['name']}  [{where}]{note}")
    report.details.append(f"people rules: {len(settings.get('people', []))}; "
                          f"voice notes, pictures and documents: {'on' if settings.get('read_media') else 'off'}")
    try:
        with report.timer("list_chats"):
            found = ipc.request("whatsapp_chats", timeout=180)
    except (ConnectionError, RuntimeError) as error:
        report.details.append(f"live list not shown: {error or 'no answer in time'}")
        return
    report.details.append(f"{len(found['chats'])} other groups not yet chosen ({found['scanned']} chats scanned)")
    report.details.extend(f"  - {chat['name']}" for chat in found["chats"])


def broadcast_dry(report: Report, names: str, text: str) -> None:
    """Which groups "names" would reach and which parts are refused: the same function the voice send uses, with
    nothing submitted to the gate."""
    from jarvis.services import whatsapp_direct
    from jarvis.whatsapp import community

    settings = community.load()
    found, refused = whatsapp_direct.broadcast_targets({"groups": names}, settings)
    if text:
        report.details.append(f"words: {text}")
    for name in found:
        group = community.find_group(settings, name)
        note = "  (announcements: asked like any send)" if group["announcements"] else ""
        report.details.append(f"would send to: {name} [{group['mode']}]{note}")
    report.details.extend(f"refused: {why}" for why in refused)
    report.details.append("nothing was sent: this only reads your settings")
    if not found:
        report.fail("no confirmed group is named")


def show_later(report: Report) -> None:
    """The scheduled sends from the daemon (read only), soonest first."""
    from jarvis.ipc import socket as ipc

    try:
        with report.timer("later"):
            entries = ipc.request("whatsapp_later", timeout=10)
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error) or "no answer in time")
        return
    report.details.append(f"{len(entries)} scheduled")
    for entry in entries:
        report.details.append(f"  [{entry['id']}] {entry['state']:<8} {entry['when']}  {entry['group']}: "
                              f"{entry['text'][:80]}")


def react_test(report: Report, emoji: str) -> None:
    """React in the owner's test chat (the daemon allows nothing else), after a y/N here; then take it back."""
    from jarvis.ipc import socket as ipc
    from jarvis.whatsapp import community

    if not community.load()["test_chat"]:
        report.fail("no test chat set: python usertests/whatsapp.py --test-chat \"NAME\"")
        return
    try:
        with report.timer("react"):
            answer = ipc.request("whatsapp_test", {"op": "react", "emoji": emoji}, timeout=90)
            if answer["status"] != "asked":
                report.fail(f"the gate didn't ask first: {answer['status']} {answer['message']}")
                return
            yes = input(f"   Jarvis asks: {answer['message']} [y/N] ").strip().lower().startswith("y")
            said = ipc.request("yes" if yes else "no", {"token": answer["token"]}, timeout=120)
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error) or "no answer in time")
        return
    report.details.append(" ".join(said))
    if yes and any("didn't work" in line for line in said):
        report.fail(" ".join(said))


def show_poll(report: Report, number: int) -> None:
    """The newest poll in confirmed group N and who hasn't voted (the extension reads; nothing is sent)."""
    from jarvis.ipc import socket as ipc

    group = _group(report, number)
    if group is None:
        return
    try:
        with report.timer("poll"):
            answer = ipc.request("whatsapp_poll", {"group": group}, timeout=120)
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error) or "no answer in time")
        return
    report.details.append(f"poll: {answer['poll']}")
    report.details.append(f"silent: {answer['silent']}")
    if "NOT DONE" in answer["poll"] or answer["poll"].startswith(("error", "No poll")):
        report.fail("the poll was not read")


def show_media(report: Report, number: int) -> None:
    """The media switch and key, and (with N) how many media messages one check of group N would read."""
    from jarvis.core import config
    from jarvis.ipc import socket as ipc
    from jarvis.whatsapp import community

    on = bool(community.load().get("read_media"))
    report.details.append(f"reading voice notes, pictures and documents: {'on' if on else 'off (the default)'}")
    report.details.append(f"Groq key for voice notes: {'set' if config.secret('GROQ_API_KEY') else 'not set'}")
    if not number:
        return
    group = _group(report, number)
    if group is None:
        return
    try:
        with report.timer("read"):
            messages = ipc.request("whatsapp_read", {"group": group}, timeout=90)["messages"]
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error) or "no answer in time")
        return
    kinds = {k: sum(m["type"] == k for m in messages) for k in MEDIA_KINDS}
    report.details.append(f"group {number}: {len(messages)} messages, media {kinds}")
    would = min(sum(kinds.values()), MEDIA_PER_CHECK) if on else 0
    report.details.append(f"a check would read {would} (at most {MEDIA_PER_CHECK}, newest first, nothing over 8 MB); "
                          "nothing was fetched or sent now")


# what the owner can do when the probe can't prove WhatsApp's main chat list (archive.js mainListState)
STATE_HELP = {"not drawn": "WhatsApp isn't drawn now: bring its window to the front (not minimised, on this workspace) "
                           "and run this again",
              "search": "WhatsApp's search box has text in it: clear it and run this again",
              "archived": "WhatsApp's Archived folder is open: go back to the chat list and run this again",
              "covered": "something covers WhatsApp's chat filters (a menu or a dialog): close it and run this again"}


def probe_archived(report: Report) -> None:
    """Ask the extension to describe WhatsApp's Archived folder as structure only (it opens the folder in the WhatsApp
    tab, reads counts, and puts the page back; nothing is unarchived and no name leaves the page)."""
    from jarvis.ipc import socket as ipc

    try:
        with report.timer("probe_archived"):
            found = ipc.request("whatsapp_probe_archived", timeout=180)
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error) or "no answer in time")
        return
    report.details.append(f"Archived entry: {'found' if found['entry'] else 'NOT found'}"
                          + (f" (by its {found['entryBy']}; shape: {found['entryShape']}; number on it: "
                             f"{found['entryNumber']})" if found["entry"]
                             else " (WhatsApp shows none when nothing is archived)"))
    view = found.get("view")
    if view and "back" not in view:  # stopped before opening: main list not proven, nothing clicked
        state = found.get("state") or "?"  # archived / not drawn / search / covered (archive.js mainListState)
        report.details.append(f"nothing was opened: the main list could not be proven (what WhatsApp shows: {state}; "
                              f"Archived heading on top: {found.get('headerShownBefore')})")
        report.details.append(f"page put back as it was: {found['putBack']}")
        report.fail(STATE_HELP.get(state, "the main list could not be proven, so nothing was opened"))
        return
    if view:
        report.details.append(f"Archived view: Back button {view['back']} ({view['backShape']}), "
                              f"heading {view['header']} ({view['headerShape']}), {view['rows']} rows, "
                              f"{view['withCommunityLabel']} with a community label, {view['withUnread']} with an "
                              f"unread number, search finds the first row: {view['searchFindsFirst']}")
        report.details.append(f"main list proven before opening: {found.get('mainListProven')}; with the folder open: "
                              f"{view.get('mainListProven')} (must be False); filter chip on top before/open/after: "
                              f"{found.get('chipOnTopBefore')} / {view.get('chipOnTop')} / "
                              f"{found.get('chipOnTopAfter')} (must be True / False / True); chips drawn inside the "
                              f"folder: {view.get('chipsInView')}")
        report.details.append(f"drawer panel found: {view.get('drawerFound')}; rows inside it "
                              f"{view.get('rowsInDrawer')}, outside it {view.get('rowsOutside')}")
        trace = view.get("trace") or {}
        for up in trace.get("ancestors") or []:  # where the open folder's rows are: the header's ancestors
            report.details.append(f"  header ancestor {up['depth']}: {up['shape']}; chat rows {up['chatRows']}, "
                                  f"row-like {up['rowish']}; holds the main header {up['mainHeader']}, "
                                  f"the main scroller {up['scroller']}")
        for point in trace.get("points") or []:  # what is on top below the header
            report.details.append(f"  {point['below']} px below the header: hit {point['hit']}; row {point['row']}; "
                                  f"chat row {point['isChatRow']}; list {point['list']}; in the main scroller "
                                  f"{point['inScroller']}")
        for part in view.get("above") or []:  # the folder's header: where its Back button and heading are
            report.details.append(f"  above the rows, y={part['top']}: {part['shape']}; icons {part['icons']}; "
                                  f"label '{part['label']}'; says Archived: {part['saysArchived']}")
        report.details.append(f"Archived heading on top before/open/after: {found.get('headerShownBefore')} / "
                              f"{view.get('headerShown')} / {found.get('headerShownAfter')} (must be False / True / "
                              f"False); header in the page while closed: {found.get('headerInDomWhenClosed')} (seen "
                              f"True); kept after closing: {found.get('headerAfterClose')}; a closed panel holding "
                              f"rows: {found.get('drawerIsolatedAfterClose')}; waited for the drawer: "
                              f"{view.get('waitedMs')} ms")
        # the decisive facts the proof of the main list stands on: each wrong value says why it matters
        wrong = [(found.get("headerShownBefore") is not False or found.get("headerShownAfter") is not False,
                  "the Archived heading counts as on top while the folder is closed: every check would refuse"),
                 (view.get("headerShown") is not True, "the Archived heading was not on top with the folder open: "
                                                       "it can't be told open"),
                 (view.get("recognised") is not True, "the folder was not recognised (its header, Back button or "
                                                       "drawer panel): fix selectors.js"),
                 (view.get("drawerFound") is not True, "the drawer panel was not found: archived rows can't be told "
                                                       "from the main list's"),
                 (not view.get("rowsInDrawer"), "no rows were found inside the drawer"),
                 (view.get("chipOnTop") is not False, "a filter chip is still on top while the folder is open: the "
                                                      "hit test can't tell the two lists apart"),
                 (view.get("mainListProven") is not False, "the main list still counts as proven while the folder "
                                                           "is open"),
                 (found.get("chipOnTopBefore") is not True or found.get("chipOnTopAfter") is not True,
                  "a filter chip is not on top on the main list (before or after): the hit test can't run here"),
                 (found.get("mainListProven") is not True, "the main list was not proven before opening")]
        for failed, why in wrong:
            if failed:
                report.fail(why)
    report.details.append(f"page put back as it was: {found['putBack']}")
    if not found["putBack"]:
        report.fail("the page was not put back: close WhatsApp's Archived folder by hand")
