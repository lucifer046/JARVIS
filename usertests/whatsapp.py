"""WhatsApp assistant check (v1.19): your private settings, community-name matching, and the extension.

  python usertests/whatsapp.py --settings          where your WhatsApp settings live, and what they hold
  python usertests/whatsapp.py --fold "𝐂𝐨𝐫𝐞 𝐓𝐞𝐚𝐦 ✨"  how Jarvis reads a fancy-font name (what a match compares)
  python usertests/whatsapp.py --health            is the extension connected, and is every part of the
                                                   WhatsApp page found? (needs Jarvis running, setup.py --whatsapp,
                                                   and the extension loaded in Chrome Profile 1)
  python usertests/whatsapp.py --probe [--out F]   how the WhatsApp page is built (ids, roles, button names;
                                                   never message text or chat names): to fix selectors.js
  python usertests/whatsapp.py --probe-search N    the probe, and how the search draws the results for the Nth group
                                                   Jarvis may read (counts every 250 ms for 10 s; no names, F447)
  python usertests/whatsapp.py --probe-kinds       how WhatsApp marks a group and a person (open a group, run; open a
                                                   person, run again; paste both; no names, no text)
  python usertests/whatsapp.py --groups            the groups Jarvis finds in each community you chose (nothing saved)
  python usertests/whatsapp.py --read N            group N of your confirmed groups: how many messages, from how
                                                   many people, which kinds (add --show-text to see the messages)
  python usertests/whatsapp.py --check [GROUP]     the spoken digest as text (every group with news), or what's
                                                   new in one group: Claude Haiku sorts the messages (read-only)
  python usertests/whatsapp.py --send N "TEXT"     send TEXT to confirmed group N through the safety gate: Jarvis
                                                   asks, you answer y/N here (for the first live send, part 5)
  python usertests/whatsapp.py --sent              what Jarvis sent today (from its memory)
  python usertests/whatsapp.py --mode N MODE       set confirmed group N to off | read | draft | auto (part 6)
  python usertests/whatsapp.py --dry-check         the whole check with NOTHING sent: the digest, what auto mode
                                                   would send or keep (and why), what would be offered
  python usertests/whatsapp.py --eval-save N       keep group N's latest messages as a sorting case (in ~/.jarvis,
                                                   never the repo), with the sorter's categories for you to correct
  python usertests/whatsapp.py --eval              how often the sorter agrees with your categories in those cases
  python usertests/whatsapp.py --style             how you write, as Jarvis measured it from your own messages (D298)
  python usertests/whatsapp.py --style "MESSAGE"   also three replies Jarvis would write to MESSAGE: in its language,
                                                   in English, in Hinglish (Claude Haiku; nothing is sent)

Trying sends on YOUR OWN test chat (never a community group; it is the only chat these may touch):
  python usertests/whatsapp.py --test-chat "NAME"  set your test chat (exactly as WhatsApp shows it; "" = none)
  python usertests/whatsapp.py --test-probe        which sending parts the page has, and a message menu's labels
                                                   (opened and closed again; no message text, no names)
  python usertests/whatsapp.py --test-dry "TEXT"   type TEXT in the test chat, check it, clear it: nothing is sent
  python usertests/whatsapp.py --test-send "TEXT"  send TEXT there for real (Jarvis asks; you answer y/N here)
  python usertests/whatsapp.py --test-edit "TEXT"  change that test message's words to TEXT in place (asks;
                                                   WhatsApp allows edits for about 15 minutes)
  python usertests/whatsapp.py --test-dry "TEXT" --tag "NAME"
                                                   also type @NAME first and pick it from WhatsApp's list (a
                                                   1:1 chat has no members list: there only --tag all works, as
                                                   the plain words "@all"); nothing is sent
  python usertests/whatsapp.py --test-delete       delete that test message for everyone (asks; within 2 minutes)
  python usertests/whatsapp.py --test-reload       make the extension re-read its files after an update
  python usertests/whatsapp.py --test-last         your newest message in the test chat (read only); the chat
                                                   is closed again afterwards (F237): watch it close in WhatsApp
  python usertests/whatsapp.py --at-start          where WhatsApp would open when Jarvis starts (D204), out of
                                                   sight; nothing is opened
  python usertests/whatsapp.py --test-clear        empty the test chat's message box (left by a stopped try)
In TEXT, "\n" starts a new line. v1.46: --chats --broadcast-dry --later --react-test --poll --media (whatsapp_more.py)
Nothing here sends or changes anything unless you use --send and answer y, or --mode (--read opens the group in
WhatsApp, which marks it read, and closes it again: F237).
Names and messages show only on your screen.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import os  # noqa: E402

from usertests import whatsapp_more  # noqa: E402
from usertests.harness import Report  # noqa: E402


def show_at_start(report: Report) -> None:
    """D204, read only: would Jarvis open WhatsApp at start, and on which workspace? Nothing is opened."""
    from jarvis.core import config
    from jarvis.services import whatsapp_window
    from jarvis.whatsapp import community

    report.details.append(f"whatsapp.open_at_start: {config.get('whatsapp.open_at_start')}")
    groups = [g for g in community.load()["groups"] if g["mode"] != "off"]
    report.details.append(f"assistant set up: {'yes, ' + str(len(groups)) + ' groups' if groups else 'no'}")
    try:
        with report.timer("look (Hyprland)"):
            already = whatsapp_window.whatsapp_window_open()
            where = whatsapp_window.far_workspace(int(config.get("whatsapp.start_workspace_from") or 5))
    except Exception as error:  # no Hyprland: say so
        report.fail(f"Hyprland unavailable: {error}")
        return
    report.details.append("WhatsApp window: open now (it would be left where it is)" if already
                          else f"WhatsApp window: none, so it would open on workspace {where}, out of sight")


def show_settings(report: Report) -> None:
    """Where whatsapp.toml is, whether it is private, and the community, groups, modes and limits."""
    from jarvis.whatsapp import community

    with report.timer("load"):
        settings = community.load()
    file = community.settings_file()
    if file.exists():
        mode = oct(os.stat(file).st_mode & 0o777)
        report.details.append(f"file: {file} ({mode})")
        if mode != "0o600":
            report.fail(f"{file} should be readable only by you (0600), not {mode}")
    else:
        report.details.append(f"file: {file} (not created yet: set up your community in the web UI)")
    report.details.append(f"community: {', '.join(settings['communities']) or '(not chosen yet)'}")
    for number, group in enumerate(settings["groups"], 1):
        extra = " (announcements: posts only with your yes)" if group["announcements"] else ""
        report.details.append(f"  group {number}: {group['name']}  mode={group['mode']}{extra}")
    limits = settings["limits"]
    periodic = settings["periodic"]
    report.details.append(f"context: up to {settings['context_messages']} messages per group; periodic checks "
                          + (f"every {periodic['minutes']} min" if periodic["enabled"] else "off"))
    report.details.append(f"auto limits: ≤ {limits['max_chars']} chars, last {limits['max_age_hours']} h, "
                          f"{limits['per_hour']} per hour, "
                          f"quiet {limits['quiet_from']}-{limits['quiet_to']}")
    report.details.append("always ask about: " + ", ".join(limits["always_ask_topics"]))


def show_fold(report: Report, text: str) -> None:
    """What a name looks like after folding (fancy font, case, emoji and invisible characters removed)."""
    from jarvis.whatsapp import community

    report.details.append(f"typed:  {text!r}")
    report.details.append(f"folded: {community.fold(text)!r}")
    if not community.fold(text):
        report.fail("nothing is left after folding: this name can only match exactly")


def show_health(report: Report) -> None:
    """Ask the running Jarvis to check the WhatsApp page through the extension."""
    from jarvis.ipc import socket as ipc

    try:
        status = ipc.request("whatsapp", timeout=5)
    except (ConnectionError, RuntimeError) as error:
        report.fail(f"Jarvis didn't answer: {error}")
        return
    connected = "yes, version " + status["extension"] if status["connected"] else "no"
    report.details.append(f"extension connected: {connected}")
    if not status["connected"]:
        report.fail("the extension isn't connected")
        report.next_step = ("run python setup.py --whatsapp and load the extension in Chrome Profile 1 "
                            "(it prints how); restart Jarvis if it started before v1.19 part 2")
        return
    try:
        with report.timer("health"):
            health = ipc.request("whatsapp_health", timeout=30)
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error))
        return
    report.details.append(f"page: {health['state']}  (a chat open: {'yes' if health['chatOpen'] else 'no'})")
    for name, found in health["parts"].items():
        report.details.append(f"  {'found  ' if found else 'MISSING'} {name}")
    if not health["ok"]:
        report.fail("logged out of WhatsApp" if health["state"] == "logged_out"
                    else "WhatsApp's page has changed: missing " + ", ".join(health["missing"]))


def show_probe(report: Report, out: str | None, search: int = 0) -> None:
    """Ask the running Jarvis for the page's structure; print a summary and save the whole answer as JSON.
    search=N (F447): also how WhatsApp's search draws the results for the Nth group Jarvis may read."""
    import json

    from jarvis.ipc import socket as ipc

    try:
        with report.timer("probe"):
            probe = ipc.request("whatsapp_probe", {"search": search} if search else None, timeout=50 if search else 30)
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error))
        return
    report.details.append(f"page: {probe['url']} ({probe['ready']}), {probe['elements']} elements, "
                          f"{probe['frames']} frames, {probe['shadowRoots']} shadow roots")
    report.details.append(f"window hidden: {probe.get('hidden')}; chat rows (yes/no counts only): {probe.get('rows')}")
    report.details.append("ids: " + ", ".join(probe["ids"][:30]))
    report.details.append("editable boxes: " + json.dumps(probe["editables"], ensure_ascii=False))
    for line in search_lines(probe.get("search")):
        report.details.append(line)
    if out:
        Path(out).write_text(json.dumps(probe, indent=2, ensure_ascii=False))
        report.details.append(f"saved: {out}")


def search_lines(search: dict | None) -> list[str]:
    """The search sample (F447) as lines: one per sample whose counts changed, then where the results are drawn."""
    if not search:
        return []
    if search.get("skipped"):
        return [f"search: skipped ({search['skipped']})"]
    lines = ["search (ms: list rows / old rows still there / side rows / exact title, loose title, exact row name,"
             " loose text / changed / hidden / mutations):"]
    shown = None
    for s in search.get("samples") or []:
        counts = (s["chatListRows"], s["oldRowsConnected"], s["sideRows"], s["exactTitle"], s["looseTitle"],
                  s["exactRowName"], s["looseText"], s["changed"], s["hidden"])
        if counts != shown:
            lines.append(f"  {s['ms']:>5}: {counts[0]} / {counts[1]} / {counts[2]} / {counts[3]}, {counts[4]}, "
                         f"{counts[5]}, {counts[6]} / {'changed' if counts[7] else 'same'} / "
                         f"{'hidden' if counts[8] else 'drawn'} / {s['mutations']}")
            shown = counts
    lines.append(f"  first result row's place: {' < '.join(search.get('hitPath') or []) or 'none'}")
    lines.append(f"  lists in the side panel: {search.get('grids')}")
    lines.append(f"  the name uses fancy letters: {search.get('nameHasFancyLetters')}")
    # F475: each row with exactly the group's name, and how its community labels compare (counts and yes/no only)
    keys = ("labels", "wantedKnown", "labelLengths", "wantedLength", "labelHasWanted", "wantedHasLabel", "counted")
    for row in search.get("twins") or []:
        lines.append("  a row with the name: " + ", ".join(f"{k} {row.get(k)}" for k in keys))
    return lines


def show_probe_kinds(report: Report) -> None:
    """Ask the running Jarvis how groups and people are marked: icon words per row, the open chat's header kind."""
    import json

    from jarvis.ipc import socket as ipc

    try:
        with report.timer("probe_kinds"):
            kinds = ipc.request("whatsapp_probe_kinds", timeout=30)
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error))
        return
    # count the rows by their icon words, so the output stays short
    counts: dict[str, int] = {}
    for row in kinds["rows"]:
        label = (f"{' '.join(row['icons']) or '(no icons)'} | community label: {row['has_community_label']}"
                 f" | picture: {row.get('has_picture', False)}")
        counts[label] = counts.get(label, 0) + 1
    report.details.append(f"{len(kinds['rows'])} chat rows drawn")
    report.details.extend(f"  {number} x {label}" for label, number in sorted(counts.items()))
    report.details.append("open chat's header: " + json.dumps(kinds["header"]))
    report.details.append("chat list filters: " + json.dumps(kinds.get("filters", [])))


def show_groups(report: Report) -> None:
    """The groups of each of your communities that the extension finds in your chat list (nothing is saved)."""
    from jarvis.ipc import socket as ipc
    from jarvis.whatsapp import community

    communities = community.load()["communities"]
    if not communities:  # the command needs a community name (v1.46 part 3)
        report.fail("no community chosen yet: add one in the web UI (Settings, WhatsApp)")
        return
    for number, name in enumerate(communities, 1):
        try:
            with report.timer(f"list_groups {number}"):
                found = ipc.request("whatsapp_groups", {"community": name}, timeout=180)
        except (ConnectionError, RuntimeError) as error:
            report.fail(str(error) or "no answer in time")
            return
        groups = found["groups"]
        report.details.append(f"community {number}: {len(groups)} groups found among {found['scanned']} chats")
        for count, group in enumerate(groups, 1):
            note = "  (announcements)" if group["announcements"] else ""
            report.details.append(f"  {count}. {group['name']}{note}")
        if not groups:
            report.fail(f"no groups of community {number} were found in the chat list")


def show_read(report: Report, number: int, show_text: bool) -> None:
    """Read one confirmed group; print a summary (and the messages only if asked)."""
    from jarvis.ipc import socket as ipc
    from jarvis.whatsapp import community

    groups = community.load()["groups"]
    if not 1 <= number <= len(groups):
        report.fail(f"confirm your groups in Settings first; there are {len(groups)} now")
        return
    try:
        with report.timer("read"):
            result = ipc.request("whatsapp_read", {"group": groups[number - 1]["name"]}, timeout=90)
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error))
        return
    messages = result["messages"]
    kinds: dict[str, int] = {}
    for message in messages:
        kinds[message["type"]] = kinds.get(message["type"], 0) + 1
    senders = {m["sender"] for m in messages if m["sender"] and not m["from_me"]}
    report.details.append(f"group {number}: {len(messages)} messages, {len(senders)} people besides you, "
                          f"{sum(m['from_me'] for m in messages)} from you, kinds {kinds}")
    if messages:
        report.details.append(f"oldest {messages[0]['time'] or '?'}, newest {messages[-1]['time'] or '?'}; "
                              f"{sum(bool(m['quoted']) for m in messages)} replies to a message, "
                              f"{sum(not m['time'] for m in messages)} without a time")
    if show_text:
        for m in messages:
            who = "you" if m["from_me"] else m["sender"] or "?"
            report.details.append(f"  [{m['time']}] {who}: {m['text'][:120]}" + (f"  (replying to: {m['quoted'][:40]})"
                                                                                 if m["quoted"] else ""))
    if not messages:
        report.fail("no messages came back")


def show_check(report: Report, group: str) -> None:
    """Run "check my WhatsApp" (or "what did I miss in GROUP") and print what Jarvis would say."""
    from jarvis.ipc import socket as ipc

    try:
        with report.timer("check"):
            said = ipc.request("whatsapp_check", {"group": group} if group else {}, timeout=600)
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error) or "no answer in time")
        return
    report.details.append(said)


def do_send(report: Report, number: int, text: str) -> None:
    """Send one message to confirmed group N through the gate; the question is answered here."""
    from jarvis.ipc import socket as ipc
    from jarvis.whatsapp import community

    groups = community.load()["groups"]
    if not 1 <= number <= len(groups):
        report.fail(f"confirm your groups in Settings first; there are {len(groups)} now")
        return
    try:
        send = {"group": groups[number - 1]["name"], "text": text}
        asked = ipc.request("do", {"kind": "whatsapp.send", "args": send}, timeout=70)
        if asked["status"] != "asked":
            report.fail(f"the gate didn't ask first: {asked['status']} {asked['message']}")
            return
        yes = input(f"   Jarvis asks: {asked['message']} [y/N] ").strip().lower().startswith("y")
        with report.timer("send"):
            said = ipc.request("yes" if yes else "no", {"token": asked["token"]}, timeout=90)
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error) or "no answer in time")
        return
    report.details.append(" ".join(said))
    if yes and not any(line.startswith(("Sent", "It's in")) for line in said):
        report.fail("not sent")


def set_mode(report: Report, number: int, mode: str) -> None:
    """Change one confirmed group's mode through the daemon, then list every group's mode."""
    from jarvis.ipc import socket as ipc
    from jarvis.whatsapp import community

    groups = community.load()["groups"]
    if not 1 <= number <= len(groups):
        report.fail(f"confirm your groups in Settings first; there are {len(groups)} now")
        return
    try:
        answer = ipc.request("whatsapp_mode", {"group": groups[number - 1]["name"], "mode": mode}, timeout=10)
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error))
        return
    for index, group in enumerate(answer["groups"], 1):
        report.details.append(f"group {index}: {group['mode']:<5} {group['name']}")


def test_chat(report: Report, op: str, value: str, tags: list | None = None) -> None:
    """The test-chat commands: chat (set it), probe, dry (with @mentions: tags), send, edit and delete (ask)."""
    import json

    from jarvis.ipc import socket as ipc

    args = {"op": op, "name": value} if op == "chat" else {"op": op, "text": value.replace("\\n", "\n")}
    if tags:
        args["tags"] = tags
    try:
        with report.timer(op):
            answer = ipc.request("whatsapp_test", args, timeout=90)
            if op in ("send", "edit", "delete"):
                if answer["status"] != "asked":
                    report.fail(f"the gate didn't ask first: {answer['status']} {answer['message']}")
                    return
                yes = input(f"   Jarvis asks: {answer['message']} [y/N] ").strip().lower().startswith("y")
                answer = ipc.request("yes" if yes else "no", {"token": answer["token"]}, timeout=120)
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error) or "no answer in time")
        return
    report.details.append(json.dumps(answer, ensure_ascii=False, indent=2) if isinstance(answer, dict)
                          else " ".join(answer))
    if op in ("send", "edit", "delete") and isinstance(answer, list) and any("didn't work" in line for line in answer):
        report.fail(" ".join(answer))


def dry_check(report: Report) -> None:
    """The whole check through the daemon, nothing sent; prints what would happen."""
    from jarvis.ipc import socket as ipc

    try:
        with report.timer("dry check"):
            found = ipc.request("whatsapp_dry_check", {}, timeout=600)
    except (ConnectionError, RuntimeError) as error:
        report.fail(str(error) or "no answer in time")
        return
    report.details.append(f"digest: {found['digest']}")
    for a in found["auto"]:
        report.details.append(f"auto, {a['group']}: {'WOULD SEND' if a['would_send'] else 'kept: ' + a['why_not']}: "
                              f"{a['draft']}")
    report.details.append(f"offer: {found['offer'] or '(nothing to offer)'}")
    for item in found["loop"]:
        report.details.append(f"  {item['kind']:<6} {item['group']}: {item['what']}" +
                              (f"  -> \"{item['draft']}\"" if item["draft"] else ""))


def eval_file():
    """~/.jarvis/data/whatsapp/eval.jsonl: the owner's sorting cases (private, never in the repo)."""
    from jarvis.core import paths

    return paths.folder("data") / "whatsapp" / "eval.jsonl"


def eval_save(report: Report, number: int) -> None:
    """Keep group N's latest messages as a case, with the sorter's categories as "expected" for the owner to fix."""
    import asyncio
    import json

    from jarvis.ipc import socket as ipc
    from jarvis.services import whatsapp
    from jarvis.whatsapp import community

    settings = community.load()
    groups = settings["groups"]
    if not 1 <= number <= len(groups):
        report.fail(f"confirm your groups in Settings first; there are {len(groups)} now")
        return
    messages = ipc.request("whatsapp_read", {"group": groups[number - 1]["name"], "count": 30}, timeout=90)["messages"]
    unread = min(10, len(messages))  # the last 10 count as new
    _, ids = whatsapp.messages_text(messages, unread)
    sorted_ = asyncio.run(whatsapp.sort_messages(settings, groups[number - 1]["name"], unread, messages))
    expected = {short: next((i["category"] for i in sorted_["items"] if i["message_id"] == m.get("id")), "ignore")
                for short, m in ids.items() if list(ids).index(short) >= len(ids) - unread}
    case = {"group": number, "unread": unread, "messages": messages, "expected": expected}
    file = eval_file()
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(file, "a", encoding="utf-8") as out:
        out.write(json.dumps(case, ensure_ascii=False) + "\n")
    file.chmod(0o600)
    report.details.append(f"saved a case of {len(messages)} messages ({unread} new) to {file}")
    report.details.append('now open it and correct each "expected" category to what YOU would say')


def show_style(report: Report, message: str) -> None:
    """D298: the style card from your own messages, a few of them, and (with a message) the replies Jarvis would
    write to it in each language. Reads only; nothing is sent or saved."""
    import asyncio

    from jarvis.services import whatsapp_compose, whatsapp_learn

    kept = whatsapp_learn.count_mine()
    report.details.append(f"{kept} of your messages kept in {whatsapp_learn.mine_file()}")
    found = whatsapp_learn.card()
    report.details += (found or f"no card yet: it needs {whatsapp_learn.CARD_MIN} of your messages (a check keeps "
                                "them, or: python run.py style import CHAT.txt)").splitlines()
    if not message:
        report.details += ["", "a few of them:"] + whatsapp_learn.examples_mine(count=5).splitlines()
        return
    # a made-up sender: only the words matter here
    item = {"group": "", "sender": "Rahul", "text": message, "question": message, "reason": ""}
    for language in ("", "english", "hinglish"):
        try:
            written = asyncio.run(whatsapp_compose.compose(item, "contextual", "", [f"Rahul: {message}"], "", language))
        except LookupError as error:
            report.fail(str(error))
            return
        report.details.append(f"{language or 'in the message’s language'}: {written}")


def eval_run(report: Report) -> None:
    """Sort every saved case again and count how often the sorter agrees with the owner's categories."""
    import asyncio
    import json

    from jarvis.services import whatsapp
    from jarvis.whatsapp import community

    file = eval_file()
    if not file.exists():
        report.fail(f"no cases yet: save some with --eval-save N (they go to {file})")
        return
    settings = community.load()
    agree = total = 0
    pairs: dict[str, int] = {}
    for line in file.read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        _, ids = whatsapp.messages_text(case["messages"], case["unread"])
        got = asyncio.run(whatsapp.sort_messages(settings, "", case["unread"], case["messages"]))
        found = {i["message_id"]: i["category"] for i in got["items"]}
        for short, wanted in case["expected"].items():
            mine = found.get(ids[short].get("id"), "ignore")
            total += 1
            agree += mine == wanted
            if mine != wanted:
                pairs[f"{wanted} -> {mine}"] = pairs.get(f"{wanted} -> {mine}", 0) + 1
    report.details.append(f"agreement: {agree} of {total} ({100 * agree // max(total, 1)} %)")
    for pair, n in sorted(pairs.items(), key=lambda p: -p[1]):
        report.details.append(f"  you said / sorter said: {pair}: {n}")
    if total and agree / total < 0.9:
        report.fail("under 90 %: keep groups in read or draft mode, not auto (whatsapp.md §8)")


def show_sent(report: Report) -> None:
    """What Jarvis sent today."""
    from jarvis.ipc import socket as ipc

    for s in ipc.request("whatsapp_sent", {}, timeout=10):
        report.details.append(f"{s['time']} {s['group']}: {s['text']}  ({'deleted' if s['deleted'] else s['status']})")
    if not report.details:
        report.details.append("nothing sent today")


def main() -> int:
    """Parse the options and run the chosen check."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--settings", action="store_true", help="show your WhatsApp settings (the default)")
    parser.add_argument("--fold", metavar="NAME", help="show how a community name is compared")
    parser.add_argument("--health", action="store_true", help="check the extension and the WhatsApp page")
    parser.add_argument("--probe", action="store_true", help="the WhatsApp page's structure (no text)")
    parser.add_argument("--out", help="--probe: save the whole answer to this JSON file")
    parser.add_argument("--probe-search", type=int, metavar="N", help="the probe, and the search for group N (F447)")
    parser.add_argument("--probe-kinds", action="store_true", help="how groups and people are marked (no names)")
    parser.add_argument("--groups", action="store_true", help="the groups found in each community (nothing saved)")
    parser.add_argument("--read", type=int, metavar="N", help="read confirmed group N (a summary)")
    parser.add_argument("--show-text", action="store_true", help="--read: also print the messages")
    parser.add_argument("--check", nargs="?", const="", metavar="GROUP", help="the digest (or one group's news)")
    parser.add_argument("--send", nargs=2, metavar=("N", "TEXT"), help="send TEXT to confirmed group N (asks first)")
    parser.add_argument("--sent", action="store_true", help="what Jarvis sent today")
    parser.add_argument("--mode", nargs=2, metavar=("N", "MODE"), help="set group N to off, read, draft or auto")
    parser.add_argument("--dry-check", action="store_true", help="the whole check, nothing sent")
    parser.add_argument("--eval-save", type=int, metavar="N", help="keep group N's messages as a sorting case")
    parser.add_argument("--eval", action="store_true", help="the sorter against your categories")
    parser.add_argument("--style", nargs="?", const="", metavar="MESSAGE", help="your style card (and replies)")
    parser.add_argument("--test-chat", metavar="NAME", help="set your own test chat (the only chat tests may touch)")
    parser.add_argument("--test-probe", action="store_true", help="sending parts of the page, in your test chat")
    parser.add_argument("--test-dry", metavar="TEXT", help="type TEXT in your test chat and clear it (no send)")
    parser.add_argument("--test-send", metavar="TEXT", help="send TEXT to your test chat (asks first)")
    parser.add_argument("--test-edit", metavar="TEXT", help="change the last test message's words (asks first)")
    parser.add_argument("--tag", action="append", metavar="NAME", help="--test-dry: @mention NAME first (or all)")
    parser.add_argument("--test-delete", action="store_true", help="delete the last test message for everyone")
    parser.add_argument("--test-reload", action="store_true", help="reload the extension from its files")
    parser.add_argument("--test-last", action="store_true", help="your newest message in the test chat (read only)")
    parser.add_argument("--test-clear", action="store_true", help="empty the test chat's message box")
    parser.add_argument("--at-start", action="store_true", help="where WhatsApp would open at start (read only)")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    whatsapp_more.add_arguments(parser)  # --chats, --broadcast-dry, --later, --react-test, ...
    options = parser.parse_args()
    tests = [("chat", options.test_chat), ("probe", "" if options.test_probe else None),
             ("dry", options.test_dry), ("send", options.test_send), ("edit", options.test_edit),
             ("delete", "" if options.test_delete else None),
             ("reload", "" if options.test_reload else None), ("last", "" if options.test_last else None),
             ("clear", "" if options.test_clear else None)]
    chosen = next(((op, value) for op, value in tests if value is not None), None)
    if whatsapp_more.chosen(options):
        report = whatsapp_more.run(options)
    elif options.at_start:
        report = Report("WhatsApp: opened out of sight at start (D204)", "Hyprland",
                        should_see="the first empty workspace from 5, or that the open window is left where it is",
                        next_step="restart Jarvis with WhatsApp closed: it opens there about 20 s later")
        show_at_start(report)
    elif options.dry_check:
        report = Report("WhatsApp: the whole check, nothing sent (v1.19 part 8)", "Jarvis running, groups confirmed",
                        should_see="the digest; what auto mode would send or keep and why; what would be offered")
        dry_check(report)
    elif options.eval_save is not None:
        report = Report("WhatsApp: save a sorting case (v1.19 part 8)", "Jarvis running, Claude available",
                        should_see="a case saved in ~/.jarvis/data/whatsapp/eval.jsonl for you to correct")
        eval_save(report, options.eval_save)
    elif options.style is not None:
        report = Report("WhatsApp: how you write (D298)", "some of your messages kept; Claude for a MESSAGE",
                        should_see="your habits as you know them: small letters, dots, your emojis and spellings")
        show_style(report, options.style)
    elif options.eval:
        report = Report("WhatsApp: the sorter against your judgement (v1.19 part 8)", "saved cases, Claude available",
                        should_see="agreement of 90 % or more before any group goes to auto")
        eval_run(report)
    elif chosen:
        report = Report(f"WhatsApp: test chat, {chosen[0]} (v1.19)",
                        "Jarvis running, WhatsApp open, your test chat set",
                        should_see={"chat": "the test chat saved", "probe": "sending parts found; the menu's items",
                                    "dry": "dry: true, the lines typed, the box emptied again",
                                    "send": "the question, then \"Sent to your test chat.\"",
                                    "edit": "the question, then \"Edited it.\" and the new words in WhatsApp",
                                    "delete": "the question, then \"Deleted it for everyone.\"",
                                    "reload": "reloading: the version; it reconnects within ~30 s",
                                    "last": "found: true, your newest message's words and time",
                                    "clear": "emptied: true"}[chosen[0]])
        test_chat(report, *chosen, tags=options.tag or [])
    elif options.send:
        report = Report("WhatsApp: one send through the gate (v1.19 part 5)", "your groups confirmed, Jarvis running",
                        should_see="the question first; after y, the message in the group with a tick, \"Sent to …\"")
        do_send(report, int(options.send[0]), options.send[1])
    elif options.mode:
        report = Report("WhatsApp: a group's mode (v1.19 part 6)", "Jarvis running, your groups confirmed",
                        should_see="the new mode on that group; the announcements group refuses auto")
        set_mode(report, int(options.mode[0]), options.mode[1])
    elif options.sent:
        report = Report("WhatsApp: sent today (v1.19 part 5)", "Jarvis running",
                        should_see="each send with its time and group; deleted ones marked")
        show_sent(report)
    elif options.check is not None:
        report = Report("WhatsApp: what's new (v1.19 part 4)", "your groups confirmed, Claude available",
                        should_see="a short digest: what needs you first, what Jarvis could answer, updates")
        show_check(report, options.check)
    elif options.groups:
        report = Report("WhatsApp: your communities' groups (v1.19)", "Jarvis running, the extension connected",
                        should_see="the groups of each community you chose, announcements groups marked")
        show_groups(report)
    elif options.read is not None:
        report = Report("WhatsApp: reading one group (v1.19)", "your groups confirmed in Settings",
                        should_see="up to 70 messages with times and senders; replies counted")
        show_read(report, options.read, options.show_text)
    elif options.probe or options.probe_search:
        report = Report("WhatsApp: how its page is built (v1.19)", "Jarvis running, the extension connected",
                        should_see="the page's ids and input boxes; no message text, no chat names; with "
                        "--probe-search, the search's results take over from the list and settle within 9 s")
        show_probe(report, options.out, options.probe_search or 0)
    elif options.probe_kinds:
        report = Report("WhatsApp: how a group differs from a person (v1.46)",
                        "Jarvis running, the extension connected",
                        should_see="icon words per chat row and the open chat's header kind; no names, no text")
        show_probe_kinds(report)
    elif options.health:
        report = Report("WhatsApp: the extension and the page (v1.19)",
                        "Jarvis running, the host registered, the extension loaded, WhatsApp open in Chrome",
                        should_see="connected, and every page part found (loginQr may be missing: you're logged in)")
        show_health(report)
    elif options.fold is not None:
        report = Report("WhatsApp: how a community name is matched (v1.19)",
                        should_see="the plain lowercase name, without its font or emoji")
        show_fold(report, options.fold)
    else:
        report = Report("WhatsApp: your private settings (v1.19)",
                        should_see="the file in ~/.jarvis/config with 0600, and the defaults you chose (§15)")
        show_settings(report)
    report.print(options.json)
    return 0 if report.result != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
