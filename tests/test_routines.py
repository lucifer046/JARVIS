"""Routines (v1.25): scenes, the briefing, the wrap-up and the daily memory, proactive alerts, tone, the scheduler's
timing and deep research. The machine, the browser and the brain are faked."""

import json
import time

import pytest

from jarvis.actions import memory, registry, research, routines
from jarvis.brain import orchestrator
from jarvis.brain.fastpath import rules
from jarvis.core import config, paths
from jarvis.hands import system
from jarvis.services import routines as scheduler

# ---------- scenes ----------


@pytest.fixture
def instant(monkeypatch):
    """Scenes check their steps with the orchestrator, as the daemon sets it up."""
    monkeypatch.setattr(routines, "CHECK_STEP", orchestrator.is_instant)


def test_a_scene_keeps_only_instant_commands_and_runs_them_in_order(instant):
    assert registry.get("scene.save").run({"name": "Study Mode", "steps": "volume 30, do not disturb on"}) == \
        "Saved the study scene: 2 steps."
    with pytest.raises(ValueError, match="aren't instant commands"):
        registry.get("scene.save").run({"name": "x", "steps": ["volume 30", "write my essay"]})
    decision = orchestrator.decide("study mode")
    assert decision.tier == "rule" and [a.kind for a in decision.actions] == ["volume.set", "dnd.set"]
    assert orchestrator.decide("start the study scene").actions == decision.actions
    assert orchestrator.decide("party mode").tier != "rule"  # no such scene: not a guess


def test_a_scene_step_that_no_longer_works_is_said(instant):
    paths.write_text_atomic(paths.folder("data") / "scenes.json", json.dumps({"old": ["open the flux capacitor"]}))
    decision = orchestrator.decide("old mode")
    assert decision.action == "say" and "can't do now" in decision.args["text"]


def test_scenes_are_listed_and_deleted(instant):
    registry.get("scene.save").run({"name": "focus", "steps": ["do not disturb on"]})
    assert registry.get("scene.list").run({}) == "focus: do not disturb on"
    assert registry.get("scene.delete").run({"name": "focus scene"}) == "Deleted the focus scene."


# ---------- briefing, wrap-up, alerts ----------

def test_the_briefing_has_the_day_events_and_a_low_battery(monkeypatch):
    monkeypatch.setattr(system, "battery", lambda: "Battery is at 22 %, discharging.")
    memory.save("exam tomorrow at 10")
    text = routines.briefing()
    assert text.startswith(("Good morning", "Good afternoon", "Good evening")) and "Exam tomorrow at 10" in text
    assert "Battery is at 22 percent." in text


def test_the_wrapup_counts_the_day_and_keeps_it_as_a_memory():
    turns = [{"at": time.time(), "text": "volume up", "actions": [{"kind": "volume.set", "status": "done"}]},
             {"at": time.time(), "text": "open chrome", "actions": [{"kind": "app.open", "status": "done"}]},
             {"at": time.time() - 3 * 86400, "text": "old", "actions": []}]
    (paths.folder("data") / "turns.jsonl").write_text("\n".join(json.dumps(t) for t in turns) + "\n")
    assert routines.wrapup().startswith("Today: 2 requests, 2 things done, mostly")
    assert any(m["text"].startswith("On ") for m in memory.everything()["active"])


def test_alerts_come_once_an_hour(monkeypatch):
    monkeypatch.setattr(system, "battery", lambda: "Battery is at 9 %, discharging.")
    monkeypatch.setattr(routines, "cpu_hot", lambda: 95)
    state = {}
    first = routines.alerts(state, now=1000)
    assert "The battery is at 9 percent, sir. Please plug in the charger." in first
    assert any("95 degrees" in t for t in first)
    assert routines.alerts(state, now=1100) == [] and routines.alerts(state, now=1000 + 3600)


def test_a_routine_is_due_once_a_day_after_its_time():
    config.set_value("routines.briefing_at", "07:30")
    done = {}
    morning = time.strptime("2026-11-21 07:29", "%Y-%m-%d %H:%M")
    later = time.strptime("2026-11-21 07:31", "%Y-%m-%d %H:%M")
    assert not scheduler.due("routines.briefing_at", morning, done)
    assert scheduler.due("routines.briefing_at", later, done)
    assert not scheduler.due("routines.briefing_at", later, done)  # once a day
    config.set_value("routines.briefing_at", "first")
    assert not scheduler.due("routines.briefing_at", later, {})  # D201: "first" / "off" = no fixed time
    config.set_value("routines.briefing_at", "")
    assert config.clock("routines.briefing_at") == "09:00"  # blank = the default (D201: 09:00)
    config.set_value("routines.wrapup_at", "off")
    assert config.clock("routines.wrapup_at") == "" and not scheduler.due("routines.wrapup_at", later, {})


def test_a_routine_missed_by_more_than_two_hours_waits_for_tomorrow():
    """F436: a 09:00 briefing is due until 11:00; at 21:38 (a boot whose clock was set right afterwards) it isn't."""
    config.set_value("routines.briefing_at", "09:00")

    def at(clock: str) -> time.struct_time:
        return time.strptime(f"2026-12-14 {clock}", "%Y-%m-%d %H:%M")
    assert scheduler.due("routines.briefing_at", at("10:59"), {})
    assert scheduler.due("routines.briefing_at", at("11:00"), {})
    assert not scheduler.due("routines.briefing_at", at("11:01"), {})
    assert not scheduler.due("routines.briefing_at", at("21:38"), {})
    assert not scheduler.due("routines.briefing_at", at("03:06"), {})  # the wrong clock at the start


def test_a_restart_never_says_a_routine_twice_or_backs_up_twice():
    """F436: the day a routine was said and today's backup outlive a restart of Jarvis."""
    config.set_value("routines.briefing_at", "09:00")
    now = time.strptime("2026-12-14 09:01", "%Y-%m-%d %H:%M")
    done = scheduler.load_done()
    assert done == {} and scheduler.due("routines.briefing_at", now, done)
    scheduler.save_done(done)
    assert not scheduler.due("routines.briefing_at", now, scheduler.load_done())  # after a restart
    assert not scheduler.backed_up_today(now)
    (paths.folder("backups") / "2026-12-14").mkdir()
    assert scheduler.backed_up_today(now)


@pytest.mark.parametrize("said, hint", [("ugh it's still not working", "frustrated"),
                                        ("WHY IS THIS SO SLOW", "frustrated"), ("quick, open chrome", "hurry"),
                                        ("open chrome", "")])
def test_the_tone_hint(said, hint):
    assert hint in orchestrator.tone(said) and (hint or not orchestrator.tone(said))


# ---------- research ----------

def test_research_plans_reads_writes_and_announces(monkeypatch):
    asked = []

    def ask(system_prompt, text, model):
        asked.append(model)
        if model == "haiku":
            return "rag vs fine tuning\nrag latency"
        return ("# RAG\nIt retrieves documents [1].\n## Sources\n- [1] Doc - https://a.example/doc\n"
                "SPOKEN: RAG adds search.")
    monkeypatch.setattr(research, "ASK", ask)
    seen = {}
    monkeypatch.setattr(research, "gather", lambda searches, task=None: seen.update(searches=searches) or
                        [{"title": "Doc", "url": "https://a.example/doc", "text": "x" * 400}])
    monkeypatch.setattr(research.browser, "_close", lambda a: "Closed.")
    spoken = []
    monkeypatch.setattr(research, "ON_DONE", [spoken.append])
    name = research.research("what is RAG")
    assert seen["searches"] == ["what is RAG", "rag vs fine tuning", "rag latency"] and asked == ["haiku", "sonnet"]
    assert research.report(name).startswith("# RAG") and spoken == ["Research done: RAG adds search."]
    assert research.reports()[0]["question"] == "what is RAG"


def test_without_a_brain_the_report_lists_the_pages():
    report, spoken = research.write("q", [{"title": "Doc", "url": "https://a.example", "text": "x"}])
    assert "- [1] Doc - https://a.example" in report and "couldn't write" in spoken


def test_a_report_name_cannot_leave_the_research_folder():
    with pytest.raises(LookupError):
        research.report("../memory.db")


def test_one_research_at_a_time(monkeypatch):
    research._RUNNING.set()
    try:
        with pytest.raises(RuntimeError, match="already running"):
            registry.get("research.start").run({"question": "x"})
    finally:
        research._RUNNING.clear()


@pytest.mark.parametrize("said, kind", [("good morning", "routine.briefing"), ("wrap up my day", "routine.wrapup"),
                                        ("research the best budget earbuds", "research.start"),
                                        ("list my scenes", "scene.list")])
def test_routine_rules(said, kind):
    assert rules.match(said)[0] == kind
