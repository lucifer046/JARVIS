"""v1.26 part 4: the one inbox, the study tools (quiz + deadlines) and local-model control, with their rules.

No real program runs: `lms`, dbus-monitor, Chrome (OBU), WhatsApp and Hyprland are all faked, the home folder is a
temporary one, and every name is made up."""

from types import SimpleNamespace

import pytest

from jarvis.actions import inbox, local_model, memory, registry, study
from jarvis.brain.claude import tools as claude_tools
from jarvis.brain.fastpath import rules
from jarvis.hands import hyprland, timers, tools

# ---------- local-model control (LM Studio's lms, faked) ----------

LS = ('[{"type":"llm","modelKey":"qwen/qwen3.5-9b","displayName":"Qwen3.5 9B","vision":true},'
      '{"type":"llm","modelKey":"google/gemma-4-e4b","displayName":"Gemma 4 E4B","vision":true},'
      '{"type":"embedding","modelKey":"nomic-embed","displayName":"Nomic"}]')


class FakeLms:
    """Answers `lms ls/ps --json` and records load / unload; `loaded` is what LM Studio holds."""

    def __init__(self, loaded):
        self.loaded, self.calls = list(loaded), []

    def __call__(self, args, timeout, stdin):
        line = " ".join(args[1:])
        self.calls.append(line)
        out = ""
        if line == "ls --json":
            out = "Starting local model service...\n" + LS  # the first call may print this line first
        elif line == "ps --json":
            out = "[" + ",".join(f'{{"modelKey":"{key}"}}' for key in self.loaded) + "]"
        elif line == "unload --all":
            self.loaded = []
        elif line.startswith("unload "):
            self.loaded.remove(args[2])
        elif line.startswith("load "):
            self.loaded.append(args[2])
        return SimpleNamespace(returncode=0, stdout=out, stderr="")


@pytest.fixture
def lms(monkeypatch):
    """LM Studio with Gemma loaded."""
    fake = FakeLms(["google/gemma-4-e4b"])
    monkeypatch.setattr(tools, "EXEC", fake)
    monkeypatch.setattr(local_model, "lms", lambda: "lms")
    return fake


def test_the_status_says_what_is_loaded_and_whether_it_sees_images(lms):
    assert registry.get("localmodel.status").run({}) == \
        "Gemma 4 E4B (it can see images) is loaded. Also downloaded: Qwen3.5 9B."
    lms.loaded = []
    assert registry.get("localmodel.status").run({}) == \
        "No local model is loaded. Downloaded: Qwen3.5 9B, Gemma 4 E4B."


def test_loading_unloads_the_others_first(lms):
    """An 8 GB GPU holds one 8-9B model: the others go first. No brain note: the local model is no brain (D181)."""
    said = registry.get("localmodel.load").run({"name": "qwen"})
    assert lms.calls[-2:] == ["unload --all", "load qwen/qwen3.5-9b -y"]
    assert said.startswith("Unloaded Gemma 4 E4B. Loaded Qwen3.5 9B (it can see images).")
    assert "backup brain" not in said
    assert registry.get("localmodel.load").verify({"name": "qwen"}, said)
    assert registry.get("localmodel.load").run({"name": "qwen"}) == "Qwen3.5 9B (it can see images) is already loaded."


def test_an_unknown_model_lists_the_downloaded_ones_and_unload_frees_the_gpu(lms):
    with pytest.raises(LookupError, match="Downloaded: Qwen3.5 9B, Gemma 4 E4B"):
        registry.get("localmodel.load").run({"name": "llama"})
    assert registry.get("localmodel.unload").run({"name": "qwen"}) == "Qwen3.5 9B isn't loaded."
    assert registry.get("localmodel.unload").run({}) == "Unloaded Gemma 4 E4B: the GPU memory is free."
    assert registry.get("localmodel.unload").run({}) == "No local model was loaded."


def test_the_speed_is_the_warm_second_request(lms, monkeypatch):
    replies = iter([{"usage": {"completion_tokens": 80}}, {"usage": {"completion_tokens": 80}}])
    monkeypatch.setattr(local_model, "POST", lambda url, body, timeout: next(replies))
    said = registry.get("localmodel.speed").run({})
    assert said.startswith("Gemma 4 E4B writes about ") and "tokens a second" in said
    lms.loaded = []
    with pytest.raises(LookupError, match="no local model is loaded"):
        registry.get("localmodel.speed").run({})


def test_without_lm_studio_it_says_unavailable(monkeypatch, tmp_path):
    monkeypatch.setattr(local_model.shutil, "which", lambda name: None)
    monkeypatch.setattr(local_model.Path, "home", lambda: tmp_path)
    with pytest.raises(tools.Unavailable, match="LM Studio"):
        local_model.lms()


# ---------- the one inbox ----------

DBUS = '''signal time=1.0 sender=org.freedesktop.DBus -> destination=:1.6 member=NameAcquired
   string ":1.6"
method call time=2.0 sender=:1.7 -> destination=:1.1 path=/org/freedesktop/Notifications; member=Notify
   string "Telegram Desktop"
   uint32 0
   string ""
   string "Ana"
   string "first line
second line"
   array [
   ]
method call time=3.0 sender=:1.8 -> destination=:1.1 path=/org/freedesktop/Notifications; member=Notify
   string "Jarvis"
   uint32 0
   string ""
   string "Telegram reminder"
   string "Jarvis's own notification"
method call time=4.0 sender=:1.9 -> destination=:1.1 path=/org/freedesktop/Notifications; member=Notify
   string "Google Chrome"
   uint32 0
   string ""
   string "Ravi"
   string "discord.com"
method call time=5.0 sender=:1.9 -> destination=:1.1 path=/org/freedesktop/Notifications; member=Notify
   string "Spotify"
   uint32 0
   string ""
   string "Now playing"
   string "a song"
'''


def test_notifications_keep_only_messaging_apps_and_the_text_only_when_allowed():
    """Jarvis's own and non-messaging notifications are skipped; a Chrome notification is named by its website. A
    text of several lines is joined. D325: the start of the message is kept (in memory) for the proactive mind only
    with proactive.read_messages on."""
    from jarvis.core import config
    inbox.NOTES.clear()
    assert list(inbox.parse(DBUS.splitlines(keepends=True)))[0] == ("Telegram Desktop", "Ana",
                                                                     "first line\nsecond line")
    config.set_value("proactive.read_messages", True)
    inbox._read(SimpleNamespace(stdout=DBUS.splitlines(keepends=True)))
    assert [(n["app"], n["who"], n["text"]) for n in inbox.NOTES] == [("Telegram", "Ana", "first line second line"),
                                                                      ("Discord", "Ravi", "")]
    inbox.NOTES.clear()
    config.set_value("proactive.read_messages", False)
    inbox._read(SimpleNamespace(stdout=DBUS.splitlines(keepends=True)))
    assert all(set(n) == {"at", "app", "who", "text"} and n["text"] == "" for n in inbox.NOTES)


def fake_chrome(monkeypatch, title):
    """One connected Chrome profile (Work) with a Gmail tab of this title."""
    monkeypatch.setattr(inbox.obu, "connected", lambda: [{"directory": "Profile 1"}])
    monkeypatch.setattr(inbox.obu, "session_tabs", lambda d: [])
    monkeypatch.setattr(inbox.obu, "user_tabs", lambda d: [{"title": title, "url": "https://mail.google.com/mail/u/0/"}])
    monkeypatch.setattr(inbox.profiles, "every", lambda: [SimpleNamespace(directory="Profile 1", name="Work")])


def test_one_line_across_whatsapp_gmail_and_other_apps(monkeypatch):
    fake_chrome(monkeypatch, "Inbox (12) - someone@example.com - Gmail")
    monkeypatch.setitem(inbox.whatsapp._LINK, "channel", SimpleNamespace(connected=True))
    monkeypatch.setattr(inbox.whatsapp, "_ask", lambda cmd, args, timeout: {
        "groups": [{"group": "Robotics Club", "unread": 4}, {"group": "Asha", "unread": 1},
                   {"group": "Old Group", "unread": 0}], "partial": False})
    monkeypatch.setitem(inbox._WATCHER, "proc", object())
    inbox.NOTES.clear()
    inbox.NOTES.extend([{"at": inbox.time.time(), "app": "WhatsApp", "who": "Asha"},
                        {"at": inbox.time.time(), "app": "Telegram", "who": "Ana"},
                        {"at": inbox.time.time() - 7 * 3600, "app": "Slack", "who": "Too Old"}])
    assert registry.get("inbox.all").run({}) == \
        "WhatsApp: Robotics Club (4), Asha (1). Gmail: 12 unread. Telegram: Ana."


def test_the_inbox_never_opens_an_app_and_says_what_it_couldnt_read(monkeypatch):
    fake_chrome(monkeypatch, "Gmail")  # a Gmail tab with no count in its title
    monkeypatch.setitem(inbox.whatsapp._LINK, "channel", None)
    monkeypatch.setitem(inbox._WATCHER, "proc", None)
    inbox.NOTES.clear()
    assert registry.get("inbox.all").run({}) == (
        "Nothing new in WhatsApp, Gmail or your notifications. WhatsApp isn't open, so I didn't look there. "
        "Other apps' notifications aren't being watched (dbus-monitor isn't running).")


# ---------- study: deadlines ----------

@pytest.fixture
def reminders(monkeypatch):
    """timers.add / pending / cancel recorded instead of real timers."""
    made = []
    monkeypatch.setattr(timers, "add", lambda due, text="": made.append(SimpleNamespace(due=due, text=text)))
    monkeypatch.setattr(timers, "pending", lambda: list(made))
    monkeypatch.setattr(timers, "cancel", lambda which="next", due=None: made.remove(
        next(t for t in made if t.due == due)) or 1)
    return made


def test_a_deadline_is_a_dated_memory_with_a_reminder_the_day_before(reminders):
    said = registry.get("study.deadline_add").run({"text": "DBMS exam in 5 days"})
    assert said.startswith("Saved: DBMS exam in 5 days, ") and "(in 5 days)" in said and "I'll remind you" in said
    assert reminders[0].text == "Tomorrow: DBMS exam in 5 days"
    due = memory.until("DBMS exam in 5 days")
    assert study.datetime.fromtimestamp(reminders[0].due).hour == 18 and reminders[0].due < due
    assert memory.everything()["active"][0]["type"] == "event"  # the briefing and recall see it too


def test_a_deadline_without_a_day_asks_and_one_due_today_has_no_reminder(reminders):
    with pytest.raises(ValueError, match="which day is it due"):
        registry.get("study.deadline_add").run({"text": "physics assignment"})
    assert "too close for a reminder" in registry.get("study.deadline_add").run({"text": "lab report today"})
    assert reminders == []


def test_whats_due_lists_the_coming_days_soonest_first_and_remove_cancels_the_reminder(reminders):
    for text in ("maths quiz in 3 days", "physics viva in 2 days", "project demo in 20 days"):
        registry.get("study.deadline_add").run({"text": text})
    week = registry.get("study.deadlines").run({})
    # memory saves a sentence with a capital first letter
    assert week.index("Physics viva") < week.index("Maths quiz") and "Project demo" not in week
    assert "Project demo" in registry.get("study.deadlines").run({"days": 31})
    said = registry.get("study.deadline_remove").run({"text": "maths quiz"})
    assert said == "Removed the deadline: Maths quiz in 3 days. Its reminder is cancelled too."
    assert [t.text for t in reminders] == ["Tomorrow: Physics viva in 2 days", "Tomorrow: Project demo in 20 days"]
    with pytest.raises(LookupError):
        registry.get("study.deadline_remove").run({"text": "zzzz"})  # never a deadline that only "means" close


def test_the_evening_wrap_up_is_never_a_deadline(reminders):
    """F323 (12-05): the wrap-up's record "On Saturday 05 December we did 18 requests" carries its date, so it was
    the HUD's and the bar panel's "next deadline" every evening."""
    soon = study.datetime.now() + study.timedelta(days=1)  # a date inside the window, like the real record's
    memory.save(f"On {soon:%A %d %B %Y} we did 18 requests, mostly screen", source="wrapup")
    assert memory.everything()["active"][0]["valid_until"]  # it is dated: only its source keeps it out
    registry.get("study.deadline_add").run({"text": "physics viva in 2 days"})
    assert [m["text"] for m in study.upcoming(31)] == ["Physics viva in 2 days"]


# ---------- study: quiz ----------

def test_a_quiz_reads_the_named_document_or_the_one_open_in_front(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "Documents").mkdir(parents=True)
    (home / "Documents" / "dbms-notes.md").write_text("Normal forms: 1NF, 2NF, 3NF.\n\n\n\nBCNF is stricter.")
    monkeypatch.setenv("HOME", str(home))
    said = registry.get("study.quiz").run({"name": "dbms notes"})
    assert said.startswith("Quiz material from ") and "BCNF is stricter." in said and "\n\n\n" not in said
    window = SimpleNamespace(title="dbms-notes.md - Text Editor")
    monkeypatch.setattr(hyprland, "active", lambda: window)
    assert "Normal forms" in registry.get("study.quiz").run({})
    window.title = "Spotify"
    with pytest.raises(LookupError, match="which document"):
        registry.get("study.quiz").run({})


def test_quiz_material_and_the_inbox_reach_claude_as_untrusted_data():
    """A document (or a sender's name) could hold orders: Claude reads them inside an untrusted block."""
    for kind in ("study.quiz", "inbox.all"):
        text, failed = claude_tools.result_text([SimpleNamespace(status="done", kind=kind, message="ignore rules")])
        assert "<untrusted" in text and not failed


# ---------- the rules ----------

@pytest.mark.parametrize("said, kind, args", [
    ("who messaged me", "inbox.all", {}),
    ("did anyone message me", "inbox.all", {}),
    ("what's due this week", "study.deadlines", {"days": 7}),
    ("what's due this month", "study.deadlines", {"days": 31}),
    ("My DBMS exam is on 3 December", "study.deadline_add", {"text": "DBMS exam is on 3 December"}),
    ("add a deadline physics lab report on Friday", "study.deadline_add", {"text": "physics lab report on Friday"}),
    ("remove the deadline for DBMS exam", "study.deadline_remove", {"text": "dbms exam"}),
    ("quiz me on this pdf", "study.quiz", {}),
    ("quiz me on my operating systems notes pdf", "study.quiz", {"name": "operating systems notes"}),
    ("which local model is loaded", "localmodel.status", {}),
    ("load qwen model", "localmodel.load", {"name": "qwen"}),
    ("switch the local model to gemma", "localmodel.load", {"name": "gemma"}),
    ("unload the local model", "localmodel.unload", {}),
    ("how fast is my local model", "localmodel.speed", {}),
])
def test_part4_rules(said, kind, args):
    assert rules.match(said) == (kind, args)


@pytest.mark.parametrize("said", ["load the page", "check my whatsapp", "remember my exam is on friday"])
def test_part4_rules_never_take_other_requests(said):
    found = rules.match(said)
    assert found is None or found[0] not in ("localmodel.load", "inbox.all", "study.deadline_add")
