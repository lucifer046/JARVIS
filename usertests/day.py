"""The day at the PC check (v1.35, D183): what the window in front counts as, today's work and study time, and the
work limit, on your real desktop and Chrome. Read only: nothing is counted, said, closed or changed.

  python usertests/day.py                     one look: work / study / other, the Chrome profile, how long it took;
                                              today's numbers from your ~/.jarvis
  python usertests/day.py --watch 5           a look every 30 s for 5 minutes (switch windows and profiles meanwhile)
  python usertests/day.py --week              D205: each of the last 7 days from your ~/.jarvis, and what Jarvis says
  python usertests/day.py --put-away          which windows "put my work away" would close and which tabs it keeps
  python usertests/day.py --lines break       Jarvis's written lines for one kind (warn, limit, again, welcome, break,
                                              late, failing)
  python usertests/day.py --say "give me twenty more minutes"   which rule a sentence becomes (runs nothing)
  python usertests/day.py --proactive         v1.36 (D198): the moment as the delivery router sees it now (in a
                                              call? a film full screen?) and a sample of a held-items summary;
                                              F271: which app has the mic, and whether that is really a call
  python usertests/day.py --calendar          v1.41 (D273): your calendars and profiles, the next 24 hours, today as
                                              the briefing says it, which reminders are due (marks nothing)
  python usertests/day.py --calendar --mail   and each chosen profile's important-mail line (opens Gmail's unread
                                              list in Chrome, reads it, closes the tab)
  python usertests/day.py --screen-error      v1.36 part 19: OCR of the window in front now (this terminal: print a
                                              traceback first) and what Jarvis would ask about it (nothing is kept)

Needs Hyprland, and Chrome with the Open Browser Use extension for telling profiles apart.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import time  # noqa: E402

from jarvis.actions import builtin, day  # noqa: E402, F401  (builtin registers jarvis.setting)
from jarvis.brain.fastpath import rules  # noqa: E402
from jarvis.hands import media  # noqa: E402
from jarvis.services import delivery, proactive  # noqa: E402
from usertests.harness import Report  # noqa: E402


def calendar_check(report: Report, mail: bool) -> None:
    """v1.41 (D273): each calendar (its profile, whether its address is set, never the address), the next 24 hours,
    today's agenda as the briefing says it, and which reminders would be due; with mail, each profile's mail line."""
    from jarvis.actions import calendar, routines
    from jarvis.core import config
    from jarvis.services import day_ahead
    for cal in calendar.calendars():
        how = "address set: reminders on" if cal.url else "no address: read in Chrome, briefing only"
        report.details.append(f"calendar {cal.slot}: profile {calendar.profile_label(cal.profile) or 'default'}, {how}")
    now = time.time()
    with report.timer("fetch and read every calendar"):
        soon = calendar.events(now, now + 86400, fresh=True)
    for event in soon[:8]:
        flags = [w for w, on in (("link", event.link), ("free", event.free), ("declined", event.declined),
                                 ("muted", calendar.muted(event.title))) if on]
        report.details.append(f"  {time.strftime('%H:%M', time.localtime(event.start))} {event.title} "
                              f"({calendar.profile_label(event.profile) or 'default'})" +
                              (f" [{', '.join(flags)}]" if flags else ""))
    report.details.append("briefing would say: " + (calendar.agenda_text("today") or "nothing (no address)"))
    lead = day_ahead._lead_s()
    due = [(e.title, day_ahead.remind_at(e, now, lead)) for e in calendar.events(now - 180, now + lead + 60)]
    report.details.append("reminders due now: " + (", ".join(f"{t} ({w})" for t, w in due if w) or "none")
                          + f"; lead {lead / 60:.0f} min")
    if mail:
        for profile in config.get("routines.mail_profiles") or []:
            with report.timer(f"read {profile} mail"):
                report.details.append(routines._mail_line(str(profile)))


def one_look(report: Report) -> None:
    """What the window in front counts as, and how long the look took (a fresh lookup, not the cached one)."""
    day.forget_loaded()
    with report.timer("look (Hyprland + Chrome tabs)"):
        seen = day.look()
    with report.timer("look again (same window)"):
        day.look()
    report.details.append(f"in front: {seen.kind:<6} app {seen.app or '-'}  profile {seen.profile or '-'}  "
                          f"title {seen.key[1][:60] if seen.key else '-'}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--watch", type=float, metavar="MINUTES", help="look every 30 s for this long")
    parser.add_argument("--week", action="store_true", help="the last 7 days' work and study (D205)")
    parser.add_argument("--put-away", action="store_true", help="what putting the work away would close and keep")
    parser.add_argument("--lines", metavar="KIND", help="Jarvis's written lines for one kind")
    parser.add_argument("--say", metavar="WORDS", help="which rule a sentence becomes")
    parser.add_argument("--proactive", action="store_true", help="the delivery router's view of this moment")
    parser.add_argument("--screen-error", action="store_true", help="read the window in front for an error (part 19)")
    parser.add_argument("--calendar", action="store_true", help="v1.41: your calendars, today, what would be reminded")
    parser.add_argument("--mail", action="store_true", help="with --calendar: the briefing's mail line per profile "
                        "(opens Gmail's unread list in Chrome, reads it, closes the tab)")
    args = parser.parse_args()
    report = Report("The day at the PC: work, study and the work limit (read only)",
                    requires="Hyprland; Chrome with Open Browser Use for the profiles")
    try:
        if args.say:
            report.details.append(f"{args.say!r} -> {rules.match(args.say)}")
        elif args.week:  # D205: the saved day files, oldest first, then the spoken answer
            for found in day.week():
                report.details.append(f"{found['date']} {found['day']}  work {day.spoken(found['work_s']):<22} "
                                      f"study {day.spoken(found['study_s'])}")
            report.details.append("Jarvis says: " + day._week_text({}))
        elif args.proactive:
            with report.timer("the moment (mic, call tabs and windows, full screen)"):
                user, call, film = media.mic_user(), delivery.call_with(), delivery._fullscreen_media()
            # F271: the mic in use is a call only when it is one (not the Claude app's dictation, not a stray tab)
            report.details.append(f"on the mic: {user or 'nothing'}; in a call: {call or 'no'}")
            report.details.append(f"in a call: {bool(call)}; a film full screen: {film} -> a normal item would be "
                                  f"{'held' if call or film else 'said now'} (a share or focus is the daemon's own "
                                  f"state)")
            sample = [delivery.Item("timer", "x", "urgent", brief="your reminder: drink water"),
                      delivery.Item("agents", "x", brief="Claude Code finished in Jarvis"),
                      delivery.Item("jobs", "x", "low", brief="the download of ubuntu.iso finished")]
            from jarvis.actions import agents, focus  # part 2: your real focus session, if one runs (read only)
            from jarvis.services import watch_jobs
            report.details.append(f"focus session: {focus._status({})}")
            for agent in agents.live():  # part 4: what the supervisor would watch
                edited = watch_jobs.changed_at(agent)
                quiet = f"{(time.time() - edited) / 60:.0f} min since its file changed" if edited else "no file yet"
                report.details.append(f"agent {agent.label}: {agent.status}, {quiet}")
            from jarvis.actions import routines  # part 6: the battery's rate, as the watcher reads it
            drain = routines.battery_drain()
            report.details.append("battery: " + (f"{drain[0] / drain[1] * 60:.0f} minutes left at this moment's rate"
                                                 if drain else "not discharging (or no rate known)"))
            from jarvis.actions import sysadmin  # F257 moved the port reading there
            ports = sysadmin.open_ports()  # part 8: what the security watch would learn at its first look
            report.details.append(f"security: {len(watch_jobs.usb_devices())} USB devices; ports open to the "
                                  f"network: {', '.join(map(str, sorted(ports))) or 'none'}; failed unlocks in the "
                                  f"last day: {watch_jobs.failed_unlocks(time.time() - 86400)}")
            from jarvis.actions import calendar  # part 10 (v1.41): the calendars (fetched only when an address is set)
            from jarvis.core import config
            report.details.append(calendar.agenda_text("next") or "calendar: no address set (Settings → Day → "
                                                                 "Calendars): reminders are off; --calendar shows more")
            from jarvis.services import care  # part 13: the nights in your day files (read only)
            files = [day.today(), *day.past(care.NIGHTS - 1)]
            nights = [f"{f['date'][5:]} {h:.1f} h" for f in files if f.get("date") and (h := care.night_of(f))
                      is not None]
            week = care.sleep_week(files)
            report.details.append(f"sleep, last {care.NIGHTS} nights: {', '.join(nights) or 'none known yet'} -> "
                                  + (f"about {care.hours_words(week[0])} a night, best {week[1]} night" if week
                                     else f"fewer than {care.NIGHTS_MIN} known: nothing said"))
            meals = care.meal_times(day.past(care.MEAL_LOOK_DAYS))  # part 14: the usual meals, learned or written
            eyes = int(config.get("proactive.eyes_minutes") or 0)
            report.details.append("meals: " + (", ".join(f"{m // 60:02d}:{m % 60:02d}" for m in meals) or
                                               f"none known yet (needs {care.MEAL_DAYS} days of breaks)")
                                  + f"; eye break: {f'every {eyes} minutes' if eyes else 'off'}")
            from jarvis.actions import agent_jobs, study  # part 15: this week's review, as it would be written now
            past = day.past(13)
            start = time.strftime("%Y-%m-%d 00:00", time.localtime(time.time() - 6 * 86400))
            done = sum(1 for p in agent_jobs.prompts_since(start) if p.get("answer"))
            line, _facts, page = care.review([day.today(), *past[:6]], past[6:13], done, study.upcoming(7))
            report.details += ["weekly review (Sunday from 18:00): " + line, *page.splitlines()]
            facts = care.leaving_facts("power.action", {"op": "shutdown"}, [])  # part 16: as if you said shut down
            note = f"Before you go, sir: {care._joined(facts)}." if facts else "nothing (all quiet)"
            report.details.append(f"before a shutdown Jarvis would add: {note}")
            from datetime import date  # part 17: the mornings kept so far and the routine learned (read only)

            from jarvis.services import suggest
            kept = suggest.load()
            past = [m for d, m in sorted(kept["days"].items(), reverse=True) if d != date.today().isoformat()]
            sentences, covered = suggest.steps(suggest.routine(past[:suggest.LOOK_DAYS]))
            report.details.append(f"mornings kept: {len(kept['days'])}; setup runs: {kept['runs']}; routine: "
                                  + (f"{suggest._names(covered)} -> {'; '.join(sentences)}" if covered else
                                     f"none yet (needs {suggest.ROUTINE_DAYS} mornings with the same steps)"))
            from jarvis.services import history  # part 18: the repeats in your turns file (read only)
            found = suggest.repeats(suggest.command_runs(history.read_jsonl("turns.jsonl"),
                                                         time.time() - suggest.REPEAT_LOOK_DAYS * 86400))
            report.details.append("repeated commands: " + ("; ".join(
                f"{care._joined([s['said'] for s in e['steps']])} ({e['days']} days)" for e in found[:3]) or
                f"none on {suggest.REPEAT_DAYS}+ days of the last week"))
            from jarvis.services import study_push  # D200: today's study against the goal's pace (nothing said)
            studied = float(day.today().get("study") or 0)
            found = study_push.pace(studied, time.time())
            report.details.append("study: " + (f"{day.spoken(studied)} done, {day.spoken(found[0])} expected by now, "
                                               f"goal {day.spoken(found[1])} by "
                                               f"{time.strftime('%H:%M', time.localtime(found[2]))}" if found else
                                               "no goal set (worktime.study_goal_minutes is 0)"))
            from jarvis.services import presence  # part 20: the phone on the home Wi-Fi (one probe; never its address)
            home = presence.any_answers()
            report.details.append("phone: " + ("no home address kept yet (open the app once on your home Wi-Fi, with "
                                               "the presence kind on)" if home is None else
                                               "answers on the home network" if home else "doesn't answer now"))
            report.details.append("after a call Jarvis would say: "  # F272: which call, and from when to when
                                  + delivery.summary(sample, delivery.opening_for("in a call", sample))[0])
        elif args.calendar:
            calendar_check(report, args.mail)
        elif args.screen_error:
            from jarvis.hands import hyprland, screen
            from jarvis.services import screen_errors
            front = hyprland.active()
            said_where = screen_errors.where(front.app if front else "")
            if not said_where:
                report.details.append(f"{front.app if front else 'no window'} is not a terminal or editor: never read")
            else:
                with report.timer("OCR of the window in front"):
                    words, title = screen.read_window(paragraphs=True)
                found = screen_errors.find_error(screen.lines(words, reading_order=True))
                report.details.append(f"{said_where}: " + (f'{found[0]}: "{found[1]}" -> would offer it to the coding '
                                                          f"agent (folder: {screen_errors.project_of(title) or 'home'})"
                                                          if found else "no error seen"))
        elif args.lines:
            watch, now = proactive.Watch(), time.time()
            facts = {"limit": "3 hours", "due": " Next up: DBMS exam, on Friday.", "over": "40 minutes",
                     "news": " While you were away, 2 messages came in, on WhatsApp.", "span": "1 hour 30 minutes",
                     "clock": "one", "n": 3, "what": "open an app"}
            for _ in proactive.LINES[args.lines]:
                report.details.append(proactive._line(watch, args.lines, now, **facts))
        elif args.put_away:
            windows = day._work_windows()
            report.details.append(f"would close {len(windows)} window(s): " + "; ".join(w.title[:50] for w in windows))
            for directory, pages in day._work_tabs({}).items():
                report.details.append(f"would keep {len(pages)} tab(s) of {directory}: "
                                      + "; ".join(p["title"][:30] for p in pages[:8]))
        elif args.watch:
            end = time.monotonic() + args.watch * 60
            while time.monotonic() < end:
                seen = day.look()
                print(f"{time.strftime('%H:%M:%S')}  {seen.kind:<6} {seen.app:<18} {seen.profile or '-':<10} "
                      f"{seen.key[1][:50] if seen.key else ''}", flush=True)
                time.sleep(proactive.TICK_S)
        else:
            one_look(report)
        status = day.status()
        report.details.append(f"today: work {day.spoken(status['work_s'])}, study {day.spoken(status['study_s'])}, "
                              f"other {day.spoken(status['other_s'])}; limit {day.spoken(status['limit_s'])} "
                              f"({'on' if status['on'] else 'off'}{', reached' if status['reached'] else ''})")
    except Exception as error:  # Hyprland or Chrome not reachable: say so
        report.fail(str(error))
    report.should_see = ("your Work profile's window as 'work', WhatsApp as 'other', a Study window as 'study'; "
                         "a look in a few ms")
    report.next_step = "restart Jarvis (python run.py restart), switch the limit on: say \"turn on the work limit\""
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
