"""File tools check (v1.26, family H): find, recent work, disk space, duplicates, organize Downloads, and the file
changes (trash, move, rename, create, summarize, convert), timed.

  python usertests/files.py                      read only, on YOUR home folder: "what did I work on today",
                                                 the biggest folders, a find (--find words), duplicates in
                                                 Downloads, and what organize WOULD move (nothing is moved)
  python usertests/files.py --find "resume pdf"  the find to run (default: "pdf")
  python usertests/files.py --demo               organize + undo in a throw-away folder (changes nothing of yours)
  python usertests/files.py --changes            create, rename, move, trash, summarize, convert, each undone,
                                                 in a throw-away folder (changes nothing of yours)

Hidden folders (.config, .cache …) and tool folders (node_modules, .venv …) are never looked at.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import os  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402

from usertests.harness import Report, temp_home  # noqa: E402


def real(report: Report, words: str) -> None:
    """Every read-only file action on your real home folder, and organize's plan (not run)."""
    from jarvis.actions import files, registry
    from jarvis.brain.fastpath import system_rules

    for name, args in (("recent", {"days": 1}), ("space", {}), ("duplicates", {"where": "downloads"})):
        with report.timer(name):
            report.details.append(f"{name}: {registry.get('files.' + name).run(args)}")
    kind, args = system_rules.match(f"find my {words}") or system_rules.match(f"find my {words} files") or (
        "files.find", {"name": words})
    with report.timer("find"):
        report.details.append(f"find {args}: {registry.get(kind).run(args)}")
    try:
        moves = files.plan(files.where("downloads"))
        report.details.append(f"organize would move {len(moves)} files (NOT moved): "
                              + "; ".join(f"{s.name} -> {t.parent.name}/" for s, t in moves[:8]))
    except LookupError as error:
        report.details.append(f"organize: {error}")


def demo(report: Report) -> None:
    """Organize and undo in a temporary home folder (HOME is put back afterwards)."""
    from jarvis.actions import files, registry  # noqa: F401  (importing registers the file actions)

    real_home = os.environ.get("HOME", "")
    with tempfile.TemporaryDirectory() as folder:
        os.environ["HOME"] = folder
        down = Path(folder) / "Downloads"
        down.mkdir()
        old = time.time() - 600
        for name in ("report.pdf", "holiday.jpg", "song.mp3", "setup.deb", "unfinished.zip.part", "notes.xyz"):
            (down / name).write_text("x")
            os.utime(down / name, (old, old))
        spec = registry.get("files.organize")
        report.details.append(f"question: {spec.describe({})}?")
        moves = spec.snapshot({})
        with report.timer("organize"):
            report.details.append(spec.run({}))
        report.details.append("after: " + ", ".join(sorted(str(p.relative_to(down)) for p in down.rglob("*")
                                                            if p.is_file())))
        with report.timer("undo"):
            spec.undo({}, moves)
        back = sorted(p.name for p in down.iterdir() if p.is_file())
        report.details.append("after undo: " + ", ".join(back))
        if len(back) != 6:
            report.fail("undo should put all six files back")
    os.environ["HOME"] = real_home


def changes(report: Report) -> None:
    """Every file change of part 2 and its undo, in a temporary home folder (HOME is put back afterwards)."""
    from jarvis.actions import file_edit, registry  # noqa: F401  (importing registers the file actions)

    def step(kind: str, args: dict) -> None:
        """Run one change the way the gate does (snapshot first), say it, then undo it."""
        spec = registry.get(kind)
        saved = spec.snapshot(args) if spec.snapshot else None
        try:
            with report.timer(kind):
                report.details.append(f"{kind}: {str(spec.run(args))[:160]}")
        except Exception as error:  # a missing program (magick) is reported, not a crash
            report.details.append(f"{kind}: {error}")
            return
        if spec.undo:
            spec.undo(args, saved)
            report.details.append(f"  undone, files now: {', '.join(sorted(p.name for p in docs.iterdir()))}")

    real_home = os.environ.get("HOME", "")
    with tempfile.TemporaryDirectory() as folder:
        os.environ["HOME"] = folder
        docs = Path(folder) / "Documents"
        docs.mkdir()
        (Path(folder) / "Downloads").mkdir()
        (docs / "plan.md").write_text("# Plan\nFinish the lab report by Friday.")
        step("files.create", {"name": "Semester 5", "folder": True})
        step("files.rename", {"path": "Documents/plan.md", "new_name": "lab plan"})
        step("files.move", {"path": "Documents/plan.md", "to": "downloads"})
        step("files.trash", {"path": "Documents/plan.md"})
        step("files.summarize", {"path": "Documents/plan.md"})
        step("files.convert", {"path": "Documents/plan.md", "to": "txt"})  # LibreOffice: needs soffice
        if sorted(p.name for p in docs.iterdir()) != ["plan.md"]:
            report.fail("every undo should leave only plan.md")
    os.environ["HOME"] = real_home


def main() -> int:
    """Parse options, run, print the report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--find", default="pdf", help="words to find (default: pdf)")
    parser.add_argument("--demo", action="store_true", help="organize + undo in a throw-away folder")
    parser.add_argument("--changes", action="store_true", help="file changes + undo in a throw-away folder")
    args = parser.parse_args()
    report = Report("File tools (find, recent, space, duplicates, organize)", requires="nothing")
    with temp_home():  # a throw-away Jarvis data folder: yours is never touched
        if args.changes:
            changes(report)
        elif args.demo:
            demo(report)
        else:
            real(report, args.find)
    report.should_see = ("your newest work grouped by folder, your biggest folders, matches newest first, "
                         "duplicates (nothing deleted), and what organize would move")
    report.next_step = 'say "what did I work on today", "find my resume pdf" or "organize my downloads"'
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
