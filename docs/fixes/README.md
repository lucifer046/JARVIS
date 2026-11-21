# Fixes — the bug list that is always worked on first

**Rule (D124): bugs first, then new features.** When the owner says "start the next step", "continue the build" or "update the project", do this in order:

1. Open [BUGS.md](BUGS.md). Work every bug whose status is `open`, top to bottom (the order is the priority).
2. For each bug: reproduce it (or confirm from the log line given), fix it, add or update a test, run `uv run pytest` and `uv run ruff check .`.
3. Mark the bug `fixed` in BUGS.md with the date and a one-line "what changed". Never delete a bug; fixed bugs stay as history.
4. Log the fixes in the update log of the step being worked on, under "Fixes to earlier steps" (AGENTS.md §7).
5. Only when no bug is `open` (or the owner says to skip one, and BUGS.md says `deferred` with the reason) start the next step in [BUILD-ORDER.md](../overview/BUILD-ORDER.md).

## How to add a bug
Add a new `F<number>` block at the bottom of the right priority group in BUGS.md with: status, where it was seen (log file and time), what happens, the likely cause, the planned fix, the files to look at, and how to test it. Take bugs from `~/.jarvis/logs/jarvis.log`, `~/.jarvis/logs/audit.jsonl`, the owner's reports and failing tests. Numbers are flat and never reused.
