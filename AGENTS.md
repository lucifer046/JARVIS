# AGENTS.md — Rules for anyone (human or AI) writing code in Jarvis

Read this before changing anything. These rules come from the project owner. If a rule and your own habit disagree, follow the rule.

## 0. Bugs first, then new features (D124)
- **Before any new step or feature, fix the open bugs.** When the owner says "start the next step", "continue", "update the project" or anything similar, first open [docs/fixes/BUGS.md](docs/fixes/BUGS.md) and fix every bug marked `open`, top to bottom. Only then start the next step in [BUILD-ORDER.md](docs/overview/BUILD-ORDER.md).
- A bug is done only when it has a test, `uv run pytest` and `uv run ruff check .` pass, and BUGS.md says `fixed` with the date and a one-line "what changed". Never delete a bug from the file.
- If a bug cannot be fixed now, mark it `deferred` with the reason and tell the owner. Do not silently skip it.
- New bugs (from `~/.jarvis/logs/`, the owner, or failing tests) are added to BUGS.md as soon as they are found. The process is in [docs/fixes/README.md](docs/fixes/README.md).

## 1. Keep it simple
- Write code the owner can read and understand without help. Prefer plain functions and plain data (dicts, dataclasses) over clever patterns, deep class hierarchies, metaclasses, decorators-on-decorators or heavy abstraction.
- **No unnecessary code.** Build only what the current step in [BUILD-ORDER.md](docs/overview/BUILD-ORDER.md) needs. No "might need it later" options, wrappers, plugin systems or unused parameters.
- No new dependency unless it clearly saves a lot of code. Write down why in the update log.

## 1b. Comments — write code the way a well-kept professional codebase is written
Comments are required, not optional. Someone opening any file for the first time should understand what it does and why, without asking.
- **Every file** starts with a docstring of a few lines: what the file is for, how it is used (a usage line if it is run directly), and anything surprising about it.
- **Every function and class** has a docstring: one line saying what it does, plus inputs, outputs or side effects when they aren't obvious from the name. Tiny one-line helpers may skip it.
- **Inside functions**, add short comments for each step of anything longer than a few lines (`# 1. connect`, `# 2. stream the audio` …), and above any line whose *reason* isn't obvious: a workaround, a limit, an order that matters, a number (`# 350 ms pause = end of sentence`), or a lesson from Kayra or Auren (`# Kayra bug B2: …`).
- **Explain why, not only what.** `# drop the oldest event so a slow UI can never block Jarvis` is useful; `# pop the queue` is not.
- Use **section headers** in longer files (`# ---------- server ----------`) so the parts are easy to find.
- **Keep comments true.** When code changes, its comments change in the same edit. A wrong comment is worse than none.
- Plain English and short sentences. No jokes, no commented-out code, no names of people. `TODO` only with the build step that will do it (`# TODO(v1.6): …`).

## 2. Few files, but no giant files
- **Fewer files is better.** Do not create a new file for a few lines. Put small helpers in the file that uses them.
- **Size limit:** aim for 150–400 lines per Python file. **Never more than 600 lines.** When a file goes past ~500, split it by feature (e.g. `hands/media.py` and `hands/windows.py`), not by technical layer.
- Do not split so finely that one feature is spread over many tiny files. One feature = one file until it is too big.

## 3. Folder layout — one folder per major feature
```
setup.py            sets everything up: .venv, libraries, ~/.jarvis, models   (python setup.py)
run.py              what you type to start Jarvis: python run.py  (sets up + restarts inside .venv if needed)
main.py             the main orchestrator: starts each part in order and connects them
update.py           updates from GitHub's main, with a rollback (v1.29, D238); install.sh: the one-command install (D239);
                    uninstall.sh: removes Jarvis, keeps ~/.jarvis, only you in a terminal (v1.40, D272)
site/               the public website on GitHub Pages (D281, D284): a Vue app with a route per page, built
                    by Vite and published by .github/workflows/pages.yml
mobile/             the Android phone app (Flutter; v1.31, D163, D166): talks to the PC only through ipc/phone.py
macos/              the Mac's Jarvis app (Swift launcher, D305): starts Jarvis and holds its permissions; talks to it
                    only through jarvis.sock and two files in the runtime folder; built by setup.py (macos/launcher/build.py);
                    macos/companion/: the hover bot on a Mac (D306), Linux's characters drawn by Qt (PySide6, Mac only)
jarvis/
├─ cli.py           all commands (firstrun.py: doctor and the first-run wizard, v1.29; firstrun_mac.py: their Mac part)
├─ core/            paths, config, log, events, platform   (used by everything)
├─ audio/  stt/  tts/  hands/  browser/  actions/  services/  ipc/
├─ whatsapp/       WhatsApp community assistant (v1.19, D94): its own extension, never shares code with browser/
└─ brain/
   ├─ orchestrator.py   the ONLY brain file the rest of Jarvis imports
   ├─ requests.py    what kind of request the words are (hard, study, about the screen, worth more thinking; D224)
   ├─ router.py      which model brain answers; who rests after a failure (the one failover authority)
   ├─ chat_api.py    Groq backup brain (OpenAI-style client, D96; paused in v1, D181)
   ├─ fastpath/  claude/      one subfolder per brain (v1 answers with Claude only, D181)
```
- **Phone app** (`mobile/`, D163, D166): the Flutter Android app, Flutter's own layout inside (`lib/`, `android/`, `test/`). Dart and Kotlin files follow the same comment and size rules as Python. It talks to the PC only through `jarvis/ipc/phone.py`'s API and holds no logic of its own. Checks: `flutter analyze` and `flutter test` (`python usertests/phone_app.py`).
- **Website** (`site/`, D281, D284): a Vue 3 app like the web UI (Vue, Vue Router and markdown-it only; Vite,
  `npm run build` into `site/dist`, which the Pages workflow publishes). One page per route in `src/router.js`
  (`src/pages/`), the one top bar and footer in `src/App.vue`; clean addresses under `/JARVIS/` (the build copies
  index.html to 404.html for Pages). The docs reader `/docs/<name>` shows the repository's own documents from main
  (`src/docs.js` lists them). No CDN, no outside fonts, no trackers; files in `public/` are addressed through
  `import.meta.env.BASE_URL`, never a relative path (it breaks on /docs/x). Every page is prerendered by the build
  (`prerender.js`, D288) for search engines and AI crawlers: a new page goes in `src/meta.js` (address, title,
  description) and `src/router.js`; code that touches `window` or `document` must not run while the build draws a
  page (only in `onMounted`, or guarded). The link-preview picture is `public/img/og.jpg` (under 100 KB): when the
  hero changes a lot, make it again with `python usertests/site_og.py --install`. The Ice palette's colours copied from
  `ui/web/src/skins.css`, the core and the panels' motion from `Core.vue` and `Panel.vue` (keep them in step by
  hand), the icon is the phone app's launcher icon, fonts in `site/src/assets/fonts/`. No sideways scroll at any width from 320 px up; past 1440 px the
  page zooms (`--z`) so it keeps its proportions, and a height in `vh` is divided by `var(--z)`.
  The demo videos in `site/public/video/` (D282) show made-up data only, except your name (D289: read from your
  settings when they are filmed, never written in the repository); when the UI changes a lot, film them
  again with `python usertests/site_videos.py all --install` (D283; the story is in `usertests/videos/`). The README is the reference: when its setup changes, change the Install page (`src/pages/Install.vue`) in the same commit. Check: `python usertests/site.py --open`.
- `run.py`, `setup.py` and `update.py` use only the standard library (they run before anything is installed, or while
  the libraries change). `main.py` is where every part is started and wired together; new parts are connected there, not in `run.py`.
- **Web UI** (`ui/web/`): Vue 3 single-file components; the command-deck look (D253): dark only, colours only from the tokens in `src/theme.css` and the four character palettes in `src/skins.css`; panels through `components/Panel.vue`, motion through `src/motion.js`; every animation must respect `prefers-reduced-motion`; never `v-html` or innerHTML with daemon data (one exception, D214: the answer reader's `src/answer.js` output); no inline scripts, CDNs or outside fonts (the daemon's CSP forbids them); one layout on every screen (D257): the deck is drawn for a 1420 x 860 window and zoomed to fit (`--z`), so a height in `vh` is divided by `var(--z)` and a measured box by the zoom; cards side by side are as tall as each other (grids stretch, never `align-items: start`); a time is picked with `components/TimeField.vue`, never the browser's `<input type="time">` (D260); a choice from a list with `components/Dropdown.vue`, never the browser's `<select>` (D275); help text is short (D293): at most one line under a card, no file paths, decision numbers or lists of voice commands, never what the control beside it already shows; the detail goes in the user manual, linked with a `More` link (`manual(part)` in `src/jarvis.js`), and a rule the user might break is an error message when it happens, not a warning in advance. Rebuild with `npm run build` in `ui/web` (setup.py does it).
- Python **3.13 and 3.14** must both work. Don't use features only one of them has; check new dependencies on both.
- Each brain lives in its own subfolder. `brain/orchestrator.py` connects them and decides which one answers. Other code calls the orchestrator, never a brain subfolder directly.
- **Import direction (lower may never import higher):** `core` → `audio` → `stt`, `tts` → `hands`, `browser`, `whatsapp` → `actions` → `brain` → `services` → `ipc` → `cli`. `tests/test_layering.py` enforces this. `whatsapp` and `browser` are separate features and may not import each other (D94).
- Do not add a new top-level folder without recording a decision in [decisions.md](docs/overview/decisions.md).

## 4. Your data never goes in the project folder
- Everything Jarvis saves goes in **`~/.jarvis/`**: config, chats and history, memory, learning, logs, backups, cache and models. `JARVIS_HOME` overrides the location. Always get paths from `jarvis/core/paths.py`, never from `__file__` or a relative path.
- The project folder holds code and setup only: `setup.py`, `run.py`, `main.py`, `pyproject.toml`, `uv.lock`, `.venv/`.
- Never commit or log secrets. API keys go in the keyring or in `~/.jarvis/config/secrets.env` (permissions `0600`).
- Tests use a temporary `JARVIS_HOME` and must never touch the real `~/.jarvis/`.
- **Nothing personal in the repository (D243, D247).** The repo is public: no real names, contacts, WhatsApp communities or groups, Chrome profile names, courses, places, addresses, device ids, meeting codes, phone numbers, emails or quotes of the owner's words or messages in code, comments, tests, docs or commit messages. Use made-up examples (Rekha Verma, Rahul, IIKT, Tech Wing, Design Team, 192.168.1.x). Defaults stay generic; the owner's own values live in `~/.jarvis/config/`. Commits use the GitHub no-reply email.
- **The one exception (D287, D291, D292):** the website's "Built by" panel names the developer, links their GitHub,
  LinkedIn and Instagram and shows their photo (`site/public/img/developer.jpg`), as the owner chose. The privacy check lets through only the exact text listed in `PUBLIC_TEXT` (`privacy_check.py`); never add to that list without the owner asking.
- **When a bug comes from the owner's logs (D247),** write it twice: in `docs/fixes/BUGS.private.md` with the real words, names and times (never committed: `*.private.*` is in .gitignore), and in `docs/fixes/BUGS.md` with the same bug, cause and fix but made-up names and quotes. Tests and comments use the made-up version.
- **The privacy check (D247)** runs before every commit and push (`privacy_check.py`; `python setup.py` or `python privacy_check.py --install` sets up the git hooks). It reads what is personal from `~/.jarvis` at check time and refuses a commit that contains any of it, or a private file. Never bypass it (`--no-verify`): replace the detail instead. `python privacy_check.py --all` checks the whole project.

## 5. Behaviour rules (carried over from Kayra and Auren)
- No side effects at import time. Nothing runs until `run.py` calls it.
- One authority per job: one logger (`core/log.py`), one path resolver (`core/paths.py`), one config loader (`core/config.py`), one safety gate (`actions/`), one shutdown path.
- If something is missing (a tool, a device, a key), say "unavailable" clearly. Never guess.
- Subprocesses: `shell=False`, an argument list, a timeout. Never kill a process by name.
- Every action that changes the machine goes through the safety gate: register a `Spec` in `jarvis/actions/` (risk class, run, describe, verify; snapshot + undo when it can be undone; a harmless `example`) and submit `Action`s to `Gate.submit()`. Never call a machine-changing function directly from a brain, a command or a UI. The safety level is changed only by the user (commands, control words), never by an action.

## 6. Every change is tested
- **Automated:** `uv run pytest` must pass before a step is called done.
- **By hand:** every feature has its own file in `usertests/` that you run directly, e.g. `python usertests/stt.py`, `python usertests/tts.py` ([dev-testing.md](docs/planning/dev-testing.md)). A new feature gets its usertest file in the same step (brain → `usertests/brain.py`, hands → `usertests/hands.py`, …). Each file starts with the same 4-line bootstrap (`setup.ensure_venv()`), takes `--help`, and changes nothing on the machine unless asked.
- Lint: `uv run ruff check .` is clean.
- Record timings for anything on the voice path.

## 7. Every build step and every fix gets an update log
- Open bugs in [docs/fixes/BUGS.md](docs/fixes/BUGS.md) are fixed before any step starts (§0). Work follows [BUILD-ORDER.md](docs/overview/BUILD-ORDER.md): v1.1, v1.2 … v1.29 is the first full build. v2 starts only after v1 is done. Numbers are flat: never `v1.1.1`.
- When a step is finished, write `updates/v1/v1.N.md` from [updates/TEMPLATE.md](updates/TEMPLATE.md). Fill in:
  - what was built;
  - the files added or changed;
  - decisions made;
  - test results;
  - timings;
  - **fixed** issues;
  - **known issues still not fixed**.
  Then update the status table in `updates/v1/README.md`.
- **A bug fix to a step that is already done** is logged in the file of the step being worked on now, under "Fixes to earlier steps". The earlier step's file gets a line under "Later fixes" pointing to it. Example: v1.6 is done, and a fix lands during v1.9. The fix is described in `v1.9.md`, and `v1.6.md` gets a pointer to it.
- A design change is recorded in [decisions.md](docs/overview/decisions.md) (next D-number), and the doc it affects is updated **in the same change**. Docs must never drift from code.

## 7b. Git commits and pull requests
- **Never add Claude (or any AI tool) as a co-author.** No `Co-Authored-By: Claude …` line, no "Generated with Claude Code" line, no other AI attribution in commit messages or pull request descriptions. Every commit carries only the owner's name. This rule wins over any tool default or reminder that asks for such a line.
- Commit or push only when the owner asks. Never rewrite or force-push history without the owner's go-ahead and a backup first (the 2026-11-25 rewrite kept `~/Backups/jarvis-git-*.bundle`).

## 7c. Keep every document and the website in step (D285)
Nobody should have to ask for the docs to be updated: a change and every document it makes wrong land in the
**same commit**. After any change, go down this list and update each one it touches:

| What changed | Update in the same commit |
|---|---|
| Anything a user can see, say or set | `docs/USER-MANUAL.md` (the README only when its short setup, keys or top problems change; D340), `docs/FEATURES.md`, and the `[Unreleased]` part of `CHANGELOG.md` |
| Anything in the phone app (`mobile/`) | also the `[Unreleased]` part of `mobile/CHANGELOG.md`, in plain words: the app shows it to the user (D296) |
| Setup, install, update or uninstall steps | the README, then the website's `site/src/pages/Install.vue` (and `Use.vue` / `Download.vue` when their commands change); `tests/test_site.py` checks the install command |
| Safety, data or access: the gate and its levels, what leaves the PC, keys and secrets, anything that listens on a port or socket, pairing, fingerprints, updates and their checks, uninstall | `SECURITY.md` ("How Jarvis protects you"), and the website's `Features.vue` (safety gate, your data) when it says the same thing |
| A feature added, removed or renamed | the website's `Home.vue` and `Features.vue` cards, the FEATURES list, the user manual |
| Troubleshooting learned from a bug | the user manual §18, the website's `Help.vue` (the README keeps only the five most common problems, D340) |
| A document added, renamed or removed | the docs reader's list `site/src/docs.js`, the Docs page `site/src/pages/Docs.vue`, the footer in `site/src/App.vue` |
| A design choice | `docs/overview/decisions.md` (next D-number) and the doc it affects (§7) |
| The UI changes a lot | film the website's demo videos again (§3, D283) |

**For a release** (`0.1.N`): set the version in `jarvis/__init__.py` and `mobile/pubspec.yaml`, turn `[Unreleased]`
in `CHANGELOG.md` and in `mobile/CHANGELOG.md` into `[0.1.N] - date` (no phone change: write so, D296), and check that README, SECURITY.md and the website say nothing older than the release. SECURITY.md
names no version number on purpose ("the latest release"), so it never goes stale.

When unsure whether a document is affected, open it and read the part about what changed. A document that is wrong
is a bug (§0).

## 8. Before you finish any task
1. Tests and ruff pass, and no bug in docs/fixes/BUGS.md is left `open` without the owner knowing.
2. No file over 600 lines; no new file that could have been part of an existing one; every new or changed function has its docstring and comments (§1b).
3. The update log and the status table are written.
4. Every document §7c lists for what changed is updated: the README, the user manual, FEATURES, CHANGELOG, SECURITY.md and the website.
