# updates/ — Log of every build

Each finished build step gets one file here, recording what was actually done. The plan for the steps is in [docs/overview/BUILD-ORDER.md](../docs/overview/BUILD-ORDER.md); this folder records what happened.

## Numbering
- **v1** = the whole first build (milestones M0–M7). Its steps are **v1.1, v1.2, v1.3 …** up to **v1.29**, in the order of BUILD-ORDER.md. Files: `updates/v1/v1.1.md`, `updates/v1/v1.2.md` …
- **v2** = phase 2 (M8). It starts only after v1.29 is done. Files: `updates/v2/v2.1.md` …
- **v3** and later follow the same pattern.
- A fix to a finished step is logged in a new step file, or under "Later fixes" in the step it fixes. The numbers never become v1.1.1.

## Every update file has the same sections
Copy [TEMPLATE.md](TEMPLATE.md).

## Index
| Update | Title | Milestone | Status | Date |
|---|---|---|---|---|
| [v1](v1/README.md) | First full build | M0–M7 | in progress (v1.1, v1.3–v1.9 done; v1.2 partly done) | 2026-11-15 → |
| [v2](v2/README.md) | Phase 2 | M8 | not started (after v1) | — |
