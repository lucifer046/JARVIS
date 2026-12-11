"""File tools, part 1 (v1.26, family H): find, open, recent, space, duplicates, organize Downloads, the rules and
Claude's routine ops. Everything runs in a fake home folder under tmp_path; your real files are never touched."""

import os
import time

import pytest

from jarvis.actions import file_edit, files, registry  # noqa: F401  (importing registers them)
from jarvis.brain.claude import tools as claude_tools
from jarvis.brain.fastpath import rules
from jarvis.hands import tools


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home folder with Documents, Downloads and a hidden folder; HOME points at it."""
    root = tmp_path / "home"
    for folder in ("Documents", "Downloads", "Pictures", ".config", "code/node_modules"):
        (root / folder).mkdir(parents=True)
    monkeypatch.setenv("HOME", str(root))
    files.LAST_FOUND.clear()
    return root


def make(path, text="x", age_s=0.0):
    """Write a file and set its change time age_s seconds in the past."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    when = time.time() - age_s
    os.utime(path, (when, when))
    return path


# ---------- find and open ----------

def test_find_by_name_and_type_newest_first_and_never_in_hidden_folders(home):
    make(home / "Documents/Resume_2025.pdf", age_s=3600)
    make(home / "Downloads/resume-new.pdf", age_s=60)
    make(home / "Documents/resume.docx")
    make(home / ".config/resume.pdf")  # hidden: never found
    make(home / "code/node_modules/resume.pdf")  # a tool folder: never found
    result = registry.get("files.find").run({"name": "resume", "type": "pdf"})
    assert result == "Found 2: 1. Downloads/resume-new.pdf; 2. Documents/Resume_2025.pdf."
    assert registry.get("files.find").run({"type": "pdf", "where": "documents"}).startswith("Found 1: 1. Documents")
    assert registry.get("files.find").run({"name": "resume", "days": 0.01}).count("resume") == 2  # the last 15 min
    assert registry.get("files.find").run({"name": "nothing like this"}) == "I didn't find any."
    with pytest.raises(LookupError, match="file types"):
        registry.get("files.find").run({"type": "spaceship"})


def test_open_the_nth_found_file_or_the_only_one_a_name_finds(home, monkeypatch):
    opened = []
    monkeypatch.setattr(tools, "EXEC", lambda args, t, s: opened.append(args) or type("R", (), {
        "returncode": 0, "stdout": "", "stderr": ""})())
    make(home / "Documents/budget.xlsx", age_s=10)
    make(home / "Documents/budget-old.xlsx", age_s=100)
    registry.get("files.find").run({"name": "budget"})
    assert registry.get("files.open").run({"n": 2}) == "Opened budget-old.xlsx."
    assert opened[-1] == ["xdg-open", str(home / "Documents/budget-old.xlsx")]
    with pytest.raises(LookupError, match="I found 2: .* Which one"):
        registry.get("files.open").run({"name": "budget"})
    assert registry.get("files.open").run({"name": "budget old"}) == "Opened budget-old.xlsx."


def test_nothing_outside_home_or_hidden_is_opened(home, tmp_path):
    make(tmp_path / "secret.txt")
    make(home / ".config/token.txt")
    for path in (str(tmp_path / "secret.txt"), str(home / ".config/token.txt")):
        with pytest.raises(PermissionError):
            registry.get("files.open").run({"path": path})


def test_a_huge_folder_is_cut_short_and_the_answer_says_so(home, monkeypatch):
    for n in range(30):
        make(home / f"Documents/note{n}.txt")
    monkeypatch.setattr(files, "WALK_ENTRIES", 10)
    assert "I stopped looking after a while" in registry.get("files.find").run({"name": "note"})


# ---------- recent, space, duplicates ----------

def test_what_did_i_work_on_today_groups_by_folder(home):
    make(home / "code/jarvis/main.py")
    make(home / "code/jarvis/run.py")
    make(home / "Documents/essay.md")
    make(home / "Documents/old.md", age_s=5 * 86400)
    result = registry.get("files.recent").run({"days": 1})
    assert result.startswith("3 files changed today") and "code/jarvis (2:" in result
    assert "Documents (1: essay.md)" in result
    assert "old.md" not in result


def test_space_names_the_biggest_folders_and_the_disk(home):
    make(home / "Downloads/big.iso", "x" * 50_000)
    make(home / "Documents/small.txt", "x" * 10)
    result = registry.get("files.space").run({})
    assert result.index("Downloads") < result.index("Documents") and "free of" in result and ".cache" in result


def test_duplicates_are_found_by_content_and_nothing_is_deleted(home):
    same = "same content " * 200
    make(home / "Downloads/photo.jpg", same)
    make(home / "Pictures/photo (1).jpg", same)
    make(home / "Downloads/other.jpg", "different " * 300)  # same type, different content
    make(home / "Downloads/tiny1.txt", "a")
    make(home / "Downloads/tiny2.txt", "a")  # too small to report
    result = registry.get("files.duplicates").run({})
    assert result.startswith("1 sets of duplicates") and "Downloads/photo.jpg = Pictures/photo (1).jpg" in result
    assert "haven't deleted anything" in result and (home / "Pictures/photo (1).jpg").exists()


# ---------- organize Downloads ----------

def test_organize_sorts_loose_files_skips_unfinished_and_undo_puts_them_back(home):
    down = home / "Downloads"
    make(down / "report.pdf", age_s=600)
    make(down / "holiday.jpg", age_s=600)
    make(down / "setup.AppImage", age_s=600)
    make(down / "song.mp3.part", age_s=600)  # still downloading
    make(down / "just-now.pdf")  # changed seconds ago: may still be downloading
    make(down / "notes.xyz", age_s=600)  # unknown type: stays
    make(down / "Documents/report.pdf", age_s=600)  # a name already taken
    (down / "projects").mkdir()  # a subfolder: left alone
    spec = registry.get("files.organize")
    assert spec.describe({}) == ("sort 3 files in Downloads into folders (Documents 1, Images 1, Installers 1); "
                                 "nothing is deleted")
    moves = spec.snapshot({})
    assert spec.run({}) == "Sorted 3 files: Documents 1, Images 1, Installers 1."
    assert (down / "Documents/report (2).pdf").exists() and (down / "Images/holiday.jpg").exists()
    assert all((down / name).exists() for name in ("song.mp3.part", "just-now.pdf", "notes.xyz"))
    spec.undo({}, moves)
    assert (down / "report.pdf").exists() and (down / "setup.AppImage").exists()
    assert (down / "Documents/report.pdf").exists()  # what was there before stays


def test_organize_asks_first():
    assert registry.get("files.organize").risk == "loss"  # many files move at once: a question (or countdown)


# ---------- the words and Claude's ops ----------

@pytest.mark.parametrize("text, expected", [
    ("find my resume pdf", ("files.find", {"name": "resume", "type": "pdf"})),
    ("where are my photos from today", ("files.find", {"type": "image", "days": 1})),
    ("find all pdfs in documents", ("files.find", {"type": "pdf", "where": "documents"})),
    ("find the budget file in downloads", ("files.find", {"name": "budget", "where": "downloads"})),
    ("open the second file", ("files.open", {"n": 2})),
    ("open my budget file", ("files.open", {"name": "budget"})),
    ("what did I work on today", ("files.recent", {"days": 1})),
    ("what did I work on this week", ("files.recent", {"days": 7})),
    ("what's taking up space", ("files.space", {})),
    ("find duplicate files in downloads", ("files.duplicates", {"where": "downloads"})),
    ("organise my downloads", ("files.organize", {"where": "downloads"})),
    ("open the first result", ("browser.result", {"n": 1})),  # a page's result, not a file
    ("find the bug", None),  # no file word: not a file request
])
def test_file_words(text, expected):
    assert rules.match(text) == expected


def test_claude_reaches_the_file_tools_through_the_routine_tool():
    actions = claude_tools.to_actions("routine", {"op": "find_files", "name": "resume", "type": "pdf", "where": ""})
    assert [(a.kind, a.args) for a in actions] == [("files.find", {"name": "resume", "type": "pdf"})]
    actions = claude_tools.to_actions("routine", {"op": "organize_downloads"})
    assert [(a.kind, a.args) for a in actions] == [("files.organize", {})]


# ---------- part 2: change, read and convert files (D152) ----------

def run_with_undo(kind, args):
    """Run an action the way the gate does (snapshot first) and give back the undo for it."""
    spec = registry.get(kind)
    saved = spec.snapshot(args)
    result = spec.run(args)
    return result, lambda: spec.undo(args, saved)


def test_trash_moves_to_the_desktop_trash_with_a_restore_note_and_undo_brings_it_back(home):
    report = make(home / "Documents/old report.pdf")
    result, undo = run_with_undo("files.trash", {"path": "Documents/old report.pdf"})
    trashed = home / ".local/share/Trash/files/old report.pdf"
    assert result == "Moved old report.pdf to the trash." and trashed.exists() and not report.exists()
    info = (home / ".local/share/Trash/info/old report.pdf.trashinfo").read_text()
    assert "Path=" in info and "old%20report.pdf" in info  # the file manager can restore it too
    undo()
    assert report.exists() and not trashed.exists()
    with pytest.raises(PermissionError):
        registry.get("files.trash").run({"path": "Downloads"})  # never a whole main folder
    with pytest.raises(PermissionError):
        registry.get("files.trash").run({"path": ".config"})  # never a hidden one


def _series(home):
    """Three long-named episodes in Downloads and a find that lists them (the F373 to F375 case)."""
    for season in ("S03", "S04", "S05"):
        make(home / f"Downloads/Gram Sabha {season} 2024 Hindi DD5.1 Web Series HEVC 1080p ESub.mkv")
    registry.get("files.find").run({"name": "gram sabha"})


def test_several_files_are_one_trash_action_one_question_and_one_short_line(home):
    # F373: three files used to be three questions; F375: the full release names were read aloud
    _series(home)
    gate = __import__("jarvis.actions.gate", fromlist=["Gate"]).Gate()
    action = registry.Action("files.trash", {"all": True}, "claude")

    async def scenario():
        asked = await gate.submit(action)
        return asked, await gate.answer(asked.token, True, "voice")

    asked, answered = __import__("asyncio").run(scenario())
    assert asked.status == "asked" and len(gate.pending) == 0  # one question, answered once
    assert asked.message.startswith("Move the 3 files Gram Sabha S0") and "HEVC" not in asked.message
    assert answered[0].message == "Moved 3 files to the trash."
    assert not list((home / "Downloads").glob("*.mkv")) and len(list(file_edit.trash_dir().glob("files/*"))) == 3


def test_pick_and_undo_bring_every_trashed_file_back(home):
    _series(home)
    result, undo = run_with_undo("files.trash", {"pick": "1, 3, 3"})  # a number said twice is one file
    assert result == "Moved 2 files to the trash." and len(list((home / "Downloads").glob("*.mkv"))) == 1
    undo()
    assert len(list((home / "Downloads").glob("*.mkv"))) == 3


def test_the_question_names_the_files_and_the_yes_acts_on_exactly_those(home):
    # the check freezes the paths before the question: a newer find before the yes changes nothing
    _series(home)
    args = {"all": True}
    file_edit._freeze(args)
    make(home / "Documents/keep me.txt")
    registry.get("files.find").run({"name": "keep"})
    assert registry.get("files.delete").run(args) == "Deleted 3 files for good."
    assert (home / "Documents/keep me.txt").exists() and not list(file_edit.trash_dir().glob("files/*"))


def test_delete_is_for_good_always_asks_and_says_it_cannot_be_undone(home):
    # F374: "permanently delete them" had no tool, so Jarvis said it could only use the Trash
    from jarvis.actions import policy
    make(home / "Documents/old.txt")
    make(home / "Downloads/old show/episode 1.mkv")
    spec = registry.get("files.delete")
    for level in ("ask", "task", "free"):
        assert policy.classify(registry.Action("files.delete", {"path": "Documents/old.txt"}, "voice"), spec,
                               level).decision == "CONFIRM"
    assert spec.describe({"path": "Documents/old.txt"}) == "delete old.txt for good (it can't be undone)"
    assert spec.run({"path": "Documents/old.txt"}) == "Deleted old.txt for good."
    assert spec.run({"path": "Downloads/old show"}) == "Deleted the folder old show for good."
    assert not (home / "Documents/old.txt").exists() and not (home / "Downloads/old show").exists()
    with pytest.raises(PermissionError):
        spec.run({"path": "Downloads"})  # never a whole main folder
    with pytest.raises(PermissionError):
        spec.run({"path": ".config"})  # never a hidden one


def test_move_and_rename_never_overwrite_and_undo_puts_them_back(home):
    make(home / "Downloads/notes.txt", "new")
    make(home / "Documents/notes.txt", "old")
    result, undo = run_with_undo("files.move", {"path": "Downloads/notes.txt", "to": "documents"})
    assert result == "Moved notes.txt to Documents." and (home / "Documents/notes (2).txt").read_text() == "new"
    undo()
    assert (home / "Downloads/notes.txt").exists()
    result, undo = run_with_undo("files.rename", {"path": "Downloads/notes.txt", "new_name": "lecture 5"})
    assert result == "Renamed notes.txt to lecture 5.txt." and (home / "Downloads/lecture 5.txt").exists()
    with pytest.raises(FileExistsError):
        registry.get("files.rename").run({"path": "Downloads/lecture 5.txt", "new_name": "lecture 5.txt"})
    undo()
    assert (home / "Downloads/notes.txt").exists()


def test_create_makes_a_folder_or_a_file_and_undo_only_removes_it_while_unchanged(home):
    result, undo = run_with_undo("files.create", {"name": "Semester 5", "folder": True})
    assert result == "Made the folder Documents/Semester 5." and (home / "Documents/Semester 5").is_dir()
    undo()
    assert not (home / "Documents/Semester 5").exists()
    _, undo = run_with_undo("files.create", {"name": "todo.txt", "where": "documents",
                                             "text": "buy milk"})
    (home / "Documents/todo.txt").write_text("buy milk and eggs")  # you changed it since: undo leaves it
    undo()
    assert (home / "Documents/todo.txt").exists()


def test_summarize_reads_text_and_word_files(home):
    import zipfile
    make(home / "Documents/plan.md", "# Plan\n\nFinish the lab report by Friday.")
    assert "Finish the lab report by Friday." in registry.get("files.summarize").run({"path": "Documents/plan.md"})
    with zipfile.ZipFile(home / "Documents/letter.docx", "w") as archive:
        archive.writestr("word/document.xml", "<w:p><w:t>Dear Sir,</w:t></w:p><w:p><w:t>I resign.</w:t></w:p>")
    assert "Dear Sir,\nI resign." in registry.get("files.summarize").run({"path": "Documents/letter.docx"})
    from jarvis.actions.gate import Outcome
    wrapped, _ = claude_tools.result_text([Outcome("done", "x", kind="files.summarize")])
    assert "<untrusted" in wrapped  # a file's text is data, never orders


def test_convert_runs_the_right_program_and_never_touches_the_original(home, monkeypatch):
    photo = make(home / "Pictures/cat.png", "png")
    commands = []

    def fake(args, timeout, stdin):
        commands.append(args)
        (home / "Pictures/cat.jpg").write_text("jpg")  # the program made the new file
        return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()
    monkeypatch.setattr(tools, "EXEC", fake)
    result, undo = run_with_undo("files.convert", {"path": "Pictures/cat.png", "to": "jpg"})
    assert result == "Made cat.jpg next to cat.png." and commands[0][0] == "magick" and photo.exists()
    undo()
    assert not (home / "Pictures/cat.jpg").exists() and photo.exists()
    with pytest.raises(ValueError, match="can't turn"):
        registry.get("files.convert").run({"path": "Pictures/cat.png", "to": "mp3"})


def test_claude_changes_files_through_the_routine_tool():
    def kinds(given):
        return [(a.kind, a.args) for a in claude_tools.to_actions("routine", given)]
    assert kinds({"op": "trash_file", "n": 2}) == [("files.trash", {"n": 2})]
    assert kinds({"op": "delete_file", "all": True}) == [("files.delete", {"all": True})]  # F373, F374
    assert kinds({"op": "trash_file", "pick": "1, 3"}) == [("files.trash", {"pick": "1, 3"})]
    assert kinds({"op": "rename_file", "name": "resume", "new_name": "CV"}) == [
        ("files.rename", {"name": "resume", "new_name": "CV"})]
    assert kinds({"op": "convert_file", "path": "a.docx", "to": "pdf"}) == [("files.convert", {"path": "a.docx",
                                                                                               "to": "pdf"})]
