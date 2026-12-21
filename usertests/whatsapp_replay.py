"""Replay your real WhatsApp chats through the reader and score it (D327): measure a change, don't guess.

  python usertests/whatsapp_replay.py --save 7 8 19     keep these confirmed groups' last 50 messages as cases
  python usertests/whatsapp_replay.py --list            the cases kept, with how many moments each has
  python usertests/whatsapp_replay.py --run             replay each group's newest save with whatsapp.model (Sonnet)
  python usertests/whatsapp_replay.py --run --model haiku   the same with Haiku, to compare (--moments N: per case)
                                                        (--repeat N: runs of each moment, default 3: one is noisy)
  python usertests/whatsapp_replay.py --forget          delete every case

A moment is a point in a chat where other people wrote and then you (ME) or Jarvis (JARVIS) answered, or, at the end,
where nobody answered yet. The reader gets the messages before it as the conversation and the others' messages since
the last ME or JARVIS line as new, the way a real check does, and says what it would do now. Scored:
  you answered   of the messages you answered yourself, how many it answers or reacts to (asking you counts apart)
  Jarvis lines   what it writes now where Jarvis replied before, side by side (read them: is it better?)
  quiet          replies it writes where nobody answered (not always wrong: read them)
  held           replies the check before sending keeps back as drafts (D336: one more request per reply)
Nothing is sent and nothing is saved but the cases. Cases hold your messages: they stay in
~/.jarvis/data/whatsapp/replay/ (0600), never in the repository. Each run of a moment is one request on your Claude
plan.
Needs Jarvis running for --save (it reads the chats; keep WhatsApp on screen for all 50, F482).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import time  # noqa: E402

from usertests.harness import Report  # noqa: E402

CONTEXT = 30  # messages before a moment the reader sees as the conversation so far (a check sends up to 40)
AT_ONCE = 8  # runs at the same time: 26 at once took 35 s on 12-19; three times that would load the PC


# ---------- the cases ----------

def folder() -> Path:
    """~/.jarvis/data/whatsapp/replay: one JSON file per saved chat."""
    from jarvis.core import paths
    return paths.folder("data") / "whatsapp" / "replay"


def cases() -> list[dict]:
    """The newest saved case of each group ({group, saved_at, messages}): a group saved again is replayed once, from
    its latest messages (an older save stays on disk until --forget)."""
    newest: dict = {}
    for file in sorted(folder().glob("*.json")) if folder().exists() else []:
        try:
            case = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if case["group"] not in newest or case["saved_at"] >= newest[case["group"]]["saved_at"]:
            newest[case["group"]] = case
    return sorted(newest.values(), key=lambda case: case["saved_at"])


def save(report: Report, numbers: list[int]) -> None:
    """Read each group's last 50 messages through Jarvis and keep them as a case. Jarvis's own sends today are
    marked, so the replay shows them as JARVIS (this process doesn't share the daemon's memory of them)."""
    from jarvis.ipc import socket as ipc
    from jarvis.whatsapp import community

    groups = community.load()["groups"]
    try:
        sent = ipc.request("whatsapp_sent", {}, timeout=20)
    except (ConnectionError, RuntimeError) as error:
        report.fail(f"Jarvis isn't answering: {error}")
        return
    folder().mkdir(parents=True, exist_ok=True)
    for number in numbers:
        if not 1 <= number <= len(groups):
            report.details.append(f"group {number}: no such confirmed group")
            continue
        name = groups[number - 1]["name"]
        try:
            messages = ipc.request("whatsapp_read", {"group": name, "count": 50}, timeout=90)["messages"]
        except (ConnectionError, RuntimeError) as error:
            report.details.append(f"group {number}: not read ({error})")
            continue
        key = hashlib.sha256(community.key(name).encode()).hexdigest()[:16]
        mark(messages, {s["text"].strip() for s in sent if s["group"] == name}, key)
        file = folder() / f"{key}-{time.strftime('%Y%m%d-%H%M')}.json"
        file.write_text(json.dumps({"group": name, "saved_at": time.time(), "messages": messages},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
        os.chmod(file, 0o600)
        report.details.append(f"group {number}: {len(messages)} messages kept, {len(moments(messages))} moments")


def mark(messages: list[dict], sent_today: set[str], key: str) -> None:
    """Mark the owner's lines Jarvis sent ("jarvis": True): today's sends the daemon still remembers (a restart
    forgets them), the ones Jarvis keeps a record of (whatsapp_learn.by_jarvis), and the ones an earlier save of
    this group marked (12-19: a save after a restart marked none, so Jarvis's replies counted as the owner's)."""
    from jarvis.services import whatsapp_learn
    before = set()
    for file in folder().glob(f"{key}-*.json"):
        try:
            before |= {m["id"] for m in json.loads(file.read_text(encoding="utf-8"))["messages"] if m.get("jarvis")}
        except (OSError, ValueError, KeyError):
            continue
    for message in messages:
        message["jarvis"] = bool(message.get("from_me") and (message.get("text", "").strip() in sent_today
                                                               or message.get("id") in before
                                                               or whatsapp_learn.by_jarvis(message)))


# ---------- the moments ----------

def moments(messages: list[dict]) -> list[dict]:
    """The points to replay: {start, end, answer}. messages[start:end] are the others' messages since the last ME or
    JARVIS line; answer is the ME or JARVIS line that came right after (None at the end: nobody answered yet)."""
    found, start = [], 0
    for index, message in enumerate(messages):
        if message.get("from_me"):
            if index > start:
                found.append({"start": start, "end": index, "answer": message})
            start = index + 1
    if start < len(messages):
        found.append({"start": start, "end": len(messages), "answer": None})
    return found


def answered_id(messages: list[dict], moment: dict) -> str | None:
    """The id of the message your (or Jarvis's) answer replied to: the one it quotes, else the last one before it.
    None when it quotes a message older than the saved ones (12-19: "Happy dhanteras..." quoted a wish from before
    the 50, and was scored against the last message instead): such a moment can't be scored."""
    from jarvis.services import whatsapp_transcript
    answer = moment["answer"]
    if not answer.get("quoted"):
        return messages[moment["end"] - 1]["id"]
    earlier = [(str(i), m) for i, m in enumerate(messages[:moment["end"]])]
    found = whatsapp_transcript.replied_to(answer, earlier)
    return messages[int(found)]["id"] if found else None


async def replay_one(settings: dict, group: str, messages: list[dict], moment: dict, model: str) -> dict:
    """What the reader does now at one moment (nothing sent, nothing saved), and what the check before sending
    says about each reply in words (D336)."""
    from jarvis.services import whatsapp_auto, whatsapp_sort
    shown = [{**m, "seen": True} for m in messages[max(0, moment["start"] - CONTEXT):moment["start"]]]
    shown += [{**m, "seen": False} for m in messages[moment["start"]:moment["end"]]]
    result = await whatsapp_sort.sort_messages(settings, group, moment["end"] - moment["start"], shown, save=False,
                                               model=model, today=when(messages[moment["end"] - 1]))
    for item in result["items"]:
        if item["category"] == "can_answer" and item.get("draft"):
            item["review_no"] = await whatsapp_auto.review(result, item)
    return result


def when(message: dict) -> float:
    """The time a message was sent ("18:15, 16/11/2026"), so the reader's "today" is the moment's, not now
    (12-19: a days-old "free at 7 pm today?" read as past, and got nothing). 0 when it can't be read."""
    try:
        return time.mktime(time.strptime(message.get("time", ""), "%H:%M, %d/%m/%Y"))
    except ValueError:
        return 0


def short(message: dict | None) -> str:
    """One message as a short line for the report."""
    if message is None:
        return "(nobody answered yet)"
    who = ("JARVIS" if message.get("jarvis") else "you") if message.get("from_me") else message.get("sender", "?")
    return f"{who}: {' '.join(str(message.get('text') or '[' + message.get('type', '?') + ']').split())[:90]}"


def now_did(items: list[dict], ids: set[str]) -> str:
    """What the reader would do now with these messages, as one short line."""
    parts = []
    for item in items:
        if item["message_id"] not in ids:
            continue
        if item["category"] == "can_answer" and (item.get("draft") or item.get("react")):
            words = f"\"{item['draft']}\"" if item.get("draft") else item["react"]
            held = f" [held: {item['review_no']}]" if item.get("review_no") else ""
            parts.append(f"reply to {item['sender']}: {words}{held}")
        elif item["category"] in ("needs_you", "needs_info"):
            parts.append(f"ask you about {item['sender']}'s message")
    return "; ".join(parts) or "nothing"


def judge(case: dict, moment: dict, result: dict) -> dict:
    """Score one run of one moment: {kind, hit, asked, replies, held, did}. kind is "you", "Jarvis" or "quiet"; hit:
    it answers (or reacts to) the message you answered; asked: it asks you about it; did: what it does, in words."""
    batch = case["messages"][moment["start"]:moment["end"]]
    items, ids = result["items"], {m["id"] for m in batch}
    replies = [i for i in items if i["category"] == "can_answer" and (i.get("draft") or i.get("react"))]
    answer = moment["answer"]
    kind = "quiet" if answer is None else "Jarvis" if answer.get("jarvis") else "you"
    target = answered_id(case["messages"], moment) if kind == "you" else ""
    if target is None:
        kind = "you, an older message"  # shown, not scored
    return {"kind": kind, "hit": any(i["message_id"] == target for i in replies),
            "asked": any(i["message_id"] == target and i["category"] in ("needs_you", "needs_info") for i in items),
            "replies": len(replies), "held": sum(bool(i.get("review_no")) for i in items),
            "did": now_did(items, ids)}


def run(report: Report, model: str, per_case: int, repeat: int) -> None:
    """Replay the last `per_case` moments of every case `repeat` times with `model`, and score them. One run of a
    moment is noisy (12-19: the same moment was answered in one run and asked about in the next), so each moment
    is counted as how many of its runs answer, not as one yes or no."""
    from jarvis.services import whatsapp_learn, whatsapp_sort
    from jarvis.whatsapp import community

    kept = cases()
    if not kept:
        report.fail(f"no cases yet: save some with --save N (they go to {folder()})")
        return
    settings = community.load()
    plain = whatsapp_learn.by_jarvis
    whatsapp_learn.by_jarvis = lambda m: bool(m.get("jarvis")) or plain(m)  # this process has no SENT of its own

    # 1. every run of every moment, AT_ONCE at a time (each is a claude process and a request on the plan)
    gate = asyncio.Semaphore(AT_ONCE)

    async def paced(job):
        async with gate:
            return await job

    async def everything():
        jobs = []
        for case in kept:
            whatsapp_sort.learn_names(case["messages"])
            for moment in moments(case["messages"])[-per_case:]:
                for _ in range(repeat):
                    job = replay_one(settings, case["group"], case["messages"], moment, model)
                    jobs.append((case, moment, paced(job)))
        return jobs, await asyncio.gather(*(job for _, _, job in jobs), return_exceptions=True)

    with report.timer("replay"):
        jobs, results = asyncio.run(everything())

    # 2. the runs of each moment together, in the order the moments came
    runs: dict = {}
    for (case, moment, _), result in zip(jobs, results, strict=True):
        runs.setdefault((id(case), moment["start"]), (case, moment, []))[2].append(result)
    score = {"you": 0, "hit": 0, "asked": 0, "jarvis": 0, "quiet": 0, "quiet_replies": 0, "held": 0, "failed": 0,
             "older": 0}
    for case, moment, outcomes in runs.values():
        good = [judge(case, moment, r) for r in outcomes if not isinstance(r, Exception)]
        score["failed"] += len(outcomes) - len(good)
        if not good:
            continue
        kind, n = good[0]["kind"], len(good)
        score[{"you": "you", "Jarvis": "jarvis", "quiet": "quiet"}.get(kind, "older")] += n
        score["hit"] += sum(g["hit"] for g in good)
        score["asked"] += sum(g["asked"] for g in good)
        score["held"] += sum(g["held"] for g in good)
        score["quiet_replies"] += sum(g["replies"] for g in good) if kind == "quiet" else 0
        batch = case["messages"][moment["start"]:moment["end"]]
        tally = f" answered {sum(g['hit'] for g in good)}/{n}" if kind == "you" else ""
        report.details.append(f"{community.label(settings, case['group'])} [{kind}{tally}] last: {short(batch[-1])}")
        report.details.append(f"    then: {short(moment['answer'])}")
        for did in dict.fromkeys(g["did"] for g in good):
            report.details.append(f"    now {sum(g['did'] == did for g in good)}/{n}: {did}")

    # 3. the scores first, counted in runs
    you = score["you"] or 1
    report.details[:0] = [
        f"model {model}: {len(runs)} moments in {len(kept)} chats, {repeat} run(s) each"
        + (f", {score['failed']} run(s) failed" if score["failed"] else ""),
        f"you answered: it answers the same message in {score['hit']} of {score['you']} runs "
        f"({100 * score['hit'] // you}%), asks you in {score['asked']}",
        f"Jarvis lines: {score['jarvis']} runs, compare 'then' and 'now' below",
        f"quiet: {score['quiet_replies']} replies in {score['quiet']} runs where nobody answered yet",
        f"held by the check before sending: {score['held']}"
        + (f"; not scored: {score['older']} runs where you answered a message older than the saved ones"
           if score["older"] else ""), ""]


def main() -> None:
    """Parse the options and run one of them."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--save", type=int, nargs="+", metavar="N", help="keep these groups' last 50 messages")
    parser.add_argument("--list", action="store_true", help="the cases kept")
    parser.add_argument("--run", action="store_true", help="replay every case")
    parser.add_argument("--model", choices=["sonnet", "haiku"], default="", help="the model to replay with")
    parser.add_argument("--moments", type=int, default=8, help="the last N moments of each case (default 8)")
    parser.add_argument("--repeat", type=int, default=3, help="runs of each moment (default 3: one run is noisy)")
    parser.add_argument("--forget", action="store_true", help="delete every case")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    options = parser.parse_args()
    if options.save:
        report = Report("WhatsApp replay: keep chats as cases (D327)", "Jarvis running, WhatsApp on screen",
                        should_see="each group with its messages and moments")
        save(report, options.save)
    elif options.run:
        from jarvis.core import config
        model = options.model or config.get("whatsapp.model") or "sonnet"
        report = Report(f"WhatsApp replay with {model} (D327)", "saved cases; your Claude plan (a request a run)",
                        should_see="the scores, then each moment: what came next, and what it would do now",
                        next_step="run again with the other --model and compare the scores and the 'now' lines")
        run(report, model, options.moments, max(1, options.repeat))
    elif options.forget:
        report = Report("WhatsApp replay: forget the cases", should_see="how many were deleted")
        files = list(folder().glob("*.json")) if folder().exists() else []
        for file in files:
            file.unlink()
        report.details.append(f"{len(files)} case(s) deleted")
    else:
        report = Report("WhatsApp replay: the cases kept", should_see="each case with its group number and moments")
        from jarvis.whatsapp import community
        settings = community.load()
        for case in cases():
            report.details.append(f"{community.label(settings, case['group'])}: {len(case['messages'])} messages, "
                                  f"{len(moments(case['messages']))} moments, saved "
                                  f"{time.strftime('%d %b %H:%M', time.localtime(case['saved_at']))}")
        report.details = report.details or [f"none yet: --save N (they go to {folder()})"]
    report.print(options.json)


if __name__ == "__main__":
    main()
