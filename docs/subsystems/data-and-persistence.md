# data-and-persistence.md — Your data lives outside the project, survives reinstall

Decisions D31, D77: **the repository/install directory contains code only.** Every file Jarvis creates at run time (config, learning, memory, logs, reports, backups, recordings) lives in per-user directories outside the project. Delete or reinstall the project and the next start finds the same data and carries on ("Welcome back — 214 memories, 37 recipes, 12 aliases loaded").

## 1. Where things live — one hidden folder: `~/.jarvis/` (D77)
Like Claude Code (`~/.claude/`) and most apps, Jarvis keeps **all your personal data in one hidden folder in your home directory**. It is created automatically on the first run (permissions `0700`, files `0600`). The project folder holds only code and its setup files (`setup.py`, `run.py`, `main.py`, `pyproject.toml`, `uv.lock`, `.venv/`), so deleting or re-cloning the project never touches your data.

```
~/.jarvis/
├─ config/    config.toml (your settings), secrets.env (API keys, 0600, if not in the keyring), instructions.md, vocab.txt, routines/,
│             whatsapp.toml + whatsapp-facts.md (v1.19, D94: community name, groups, modes, facts; 0600, never in the repo)
├─ data/      everything Jarvis learned or stored for you: chats.db (chat + voice history), memory.db, learning.db,
│             scenes.json, triggers.json, reports/, voice/ (speaker enrolment), eval/ (benchmark results, recordings)
│             as built (v1.13): turns.jsonl (every turn: History page, Timeline, `python run.py replay`),
│             corrections.jsonl ("no, I said …"), feedback.jsonl ("that was wrong"), learning.db `fastpath`,
│             answers/ (Sonnet's full worked answers, v1.14)
│             whatsapp/ (v1.19: corrections.jsonl = your rewritten replies, newest 200, D109; eval.jsonl = your
│             sorting test cases, D110; both 0600, created on first use)
├─ logs/      jarvis.log, audit.jsonl (every action), timing logs
├─ backups/   automatic backups of config + data (10 kept)
├─ cache/     rebuildable: phrase cache, temporary screenshots, notes index — safe to delete
├─ models/    downloaded models (Supertonic voice, wake word, voiceprint, embeddings) — re-downloadable
└─ bin/       programs setup.py installed (open-browser-use, D221) — re-downloadable
```
| Folder | Delete the project → | Back it up? |
|---|---|---|
| `config/` | kept | yes (small) |
| `data/` | kept | **yes — this is your history and "the learning"** |
| `logs/` | kept | optional |
| `backups/` | kept | copy it off this disk too |
| `cache/` | kept, safe to delete | no |
| `models/` | kept (saves a large re-download) | no |
| `bin/` | kept (setup.py installs it again if missing) | no |
Two things are **not** in `~/.jarvis/`: sockets and lock files go in `$XDG_RUNTIME_DIR/jarvis/` (wiped at logout, as Linux expects), and API keys go in the system keyring when available (`secrets.env` is the fallback).
Override: `JARVIS_HOME=/some/path` moves the whole folder (external drive, Syncthing folder, or a temp folder for tests).

## 2. What counts as "learning" (all in `learning.db`/`memory.db`, survives reinstall)
| Item | Store | Why it matters |
|---|---|---|
| Long-term memory ("remember this") | `memory.db` (SQLite, FTS5) | facts/preferences |
| Taught aliases ("which one?" answers, "no, the other one") | `learning.db` `aliases` | WhatsApp chats, files, profiles, apps |
| **Recipes** (replayable browser runs, keyed by site + role + accessible name) | `learning.db` `recipes` | repeat tasks run in ~3 s with no model |
| **Background tasks** (research, backups: title, status, progress; the last 20 finished) | `data/tasks.json` (0600, D162) | a restart keeps the list; a task cut off by it shows "interrupted" |
| **Paired phones** (id, name, model, token hash, approval key, confirmed, revoked, last seen; v1.28) | `data/devices.json` (0600, D163) | who may reach Jarvis from a phone; the token itself is never stored |
| ~~Clipboard to a phone, per phone~~ (removed D192) | `data/devices.json` | an old record's `clipboard_sync` field is ignored when it is read and dropped at the next save |
| **The phone's inbox** (the last 50 alerts: id, time, kind, title only; v1.32) | `data/phone-inbox.json` (0600, D179) | what happened while the phone app was closed; ids keep growing across restarts |
| **The proactive mind's memory** (its recent lines with your reactions, its own notes about you, today's look count; v1.47) | `data/mind.json` (0600, D325) | what it said and how you took it, so it doesn't repeat what you ignored; `python usertests/mind.py --notes` shows it |
| **Phone listener certificate** (self-signed EC, 10 years) | `config/phone-cert.pem` + `config/phone-key.pem` (key 0600) | the phone pins its fingerprint; deleting them means pairing again |
| **Files sent from a phone** before they are taken | `cache/uploads/` | `files.receive` moves each to `~/Downloads/From phone/` |
| **Deadlines** (study tools, D161) | `memory.db` as dated `event` memories + a reminder in the timers file | the briefing and recall see them; the reminder survives a restart |
| **Desktop notifications** for the one inbox (D161) | **memory only**: app, sender, time (never the text) | gone on restart |
| Name vocabulary usage & corrections (what STT misheard → what you meant) | `config/vocab.txt` + `data/corrections.jsonl` (as built, v1.6/v1.13) | feeds keyterms (corrected names first) and repair; fixes your accuracy over time |
| Habit model for proactive suggestions (time/day/context counts, cooldown history) | `learning.db` `habits` | proactive scoring |
| Match usage/recency for ties (semantic matcher) | `learning.db` `usage` | picks the chat/file you usually mean |
| User scenes ("study mode"), triggers/automations, saved layouts | `scenes.json`, `triggers.json` in data dir | |
| Reading list, tab sessions | `learning.db` | |
| **Learned fast path** (sentence → action, hit count, learned/blocked, uses) | `learning.db` `fastpath` (v1.13, D95) | commands get faster with use (D49); listed and removable on the Memory page |
| "That was wrong" verdicts | `data/feedback.jsonl` (v1.13) | the History page marks those turns; the sentence is never learned |
| Voice enrolment for speaker verification (an embedding, not audio) | `data/voice/owner.json` (0600; built v1.17: 192 numbers + the date, the recording count and how alike they were), excluded from export unless asked | hands-free safety (D67) |
| Notes search index over your documents | `~/.jarvis/cache/notes.db` (rebuildable, not backed up) | "find my notes on …" (D67) |
| Google API token (if the read lane is set up) | keyring only | never in files or backups (D56) |
| Preferences (voice gender/speed, level toggle, last brain mode) | `config.toml` | |
| Benchmark results and the ledger ticks | data dir `eval/` | tracks progress across versions |
"What have you learned about me / forget that / forget everything about WhatsApp" operate on these tables, with a visible list in the app (ui.md Memory screen).

## 3. What is deliberately NOT stored
Notifications (RAM only, last 50), conversation context (RAM), screenshots (temp, deleted right after use), typed text (length only in logs), passwords/secret fields (never), API keys (keyring, never in data files or backups), audio clips (**off by default**; if on: capped by days/size). Page text and mail/chat bodies are not persisted by Jarvis.
**WhatsApp (v1.19):** the messages read in a check, each group's recent lines for written replies, the reply loop, and today's "Sent today" list are kept **in memory only** (gone on restart). Logs name groups by number ("group 3"), never by name and never with message text; the audit log keeps argument names, not values. The only WhatsApp text written to disk is what you choose to keep: your corrections (rewritten replies) and your sorting test cases. Messages being sorted or answered go to Claude Haiku through your own `claude -p`.

## 4. Rules that make it hold (enforced, not hoped)
1. **One path authority** `core/paths.py` (Kayra's rule): resolves every folder from `~/.jarvis/` (or `JARVIS_HOME`), runtime sockets from `$XDG_RUNTIME_DIR`; **never** from the code's own location. No bare relative paths anywhere.
2. **AST test**: any `open()`/write/`mkdir` under the repo root, or any path built from `__file__` for data, fails the unit tier. `run_all` also fails if a suite changes the real data dir (Kayra pattern; tests use a temp `JARVIS_HOME`).
3. **Install is separate from data**: `install.sh` creates dirs with `0700`, files `0600`, never writes user data into the checkout; `git clean -fdx` or deleting the folder cannot touch your data.
4. **Schema versioning + migrations**: every DB has `schema_version`; startup runs forward-only migrations **after an automatic pre-migration backup** to `backups/`. A newer-than-code database opens **read-only** with a clear message (no silent downgrade).
5. **Atomic writes** for JSON/TOML (write temp + fsync + rename) and SQLite WAL; Kayra's backup-first pattern kept. **Database backups use SQLite's online backup API or `VACUUM INTO`, never a file copy** — copying a WAL database while it is open can produce a corrupt backup (D61).
6. **Forward-compatible data**: unknown fields preserved, so a newer Jarvis's data survives an older install being reinstalled temporarily.
7. **First-run detection**: if a data dir exists, Jarvis says what it found and what it migrated; it never "starts fresh" over existing data without asking.
8. **Corruption handling**: integrity check at start; on failure restore last good backup and tell you (not silent).

## 5. Uninstall, reinstall, move machines
| Action | Result |
|---|---|
| Delete the project folder / `git clone` again | data untouched; first start reconnects to it |
| `./install.sh` again | detects existing data, offers to keep (default), reuses models and keyring |
| `jarvis uninstall` | removes code/units/udev rule/keybind; **keeps data**; prints the path |
| `jarvis uninstall --purge` | lists exactly what will be deleted, requires typing a confirmation word; offers an export first |
| `jarvis export out.tar.zst` | config + data (+ optional state), **excludes keys, models, cache**; optional passphrase encryption (age/gpg) |
| `jarvis import out.tar.zst` | restores to new machine, runs migrations, asks about conflicts |
| Automatic backups | `jarvis backup` daily/weekly to `~/.jarvis/backups/` (10 kept, 0600); optional second copy to a path you choose (external disk/Syncthing). **A backup inside the same disk isn't disaster recovery** — set an off-disk target if the learning matters |
Keys: re-enter once on a new machine (or keep your keyring/dotfile manager); never exported.

## 6. Privacy of the learned data
It describes you (contacts, habits, sites). Dirs `0700`, files `0600`; kept out of any prompt except the minimal recalled block; "audio leaves machine" indicator unchanged; `memory off` and `forget` commands; `jarvis export` warns it contains personal data. At-rest encryption (SQLCipher or LUKS/home-dir encryption) is an **option, not default** — say if you want it on; it costs a passphrase prompt at start or a keyring-held key.

## 7. Importing what Kayra already learned (one-time)
`jarvis import-kayra ~/Documents/project-kayra` reads (read-only) Kayra's `data/` — conversation/memory JSON, learned aliases and recipes (`learning` store), user scenes/triggers — converts to Jarvis's schema, reports what was skipped. Kayra's form profile and meeting notes are deferred features, so they're not imported until those exist. Kayra's `logs/`, `Reports/` (copy reports if you want), `.env` secrets (re-enter in the keyring; not auto-imported) are separate.

## 8. Changes this decision makes to earlier docs
- ops.md §2 file paths → point here. memory.md store paths → `~/.jarvis/data/`. BLUEPRINT repo layout: `eval/` **recordings** move to the data dir (the harness code stays in the repo). Kayra's repo-root `data/ logs/ Reports/ backups/` pattern is **not** carried over.
- kayra-fixes-ledger ticks and benchmark results also live in the data dir so they survive.

## 9. Open items
1. Do you want an automatic off-disk backup target (path)? 2. At-rest encryption on or off by default? 3. Keep audio clips ever (default off)? ~~4. XDG or one folder?~~ — decided: one hidden folder `~/.jarvis/` (D77); `jarvis paths` prints it.

---

## 10. Comparison — where and how to store learning (added 2026-11-12)
Tags: **[doc]** your docs · **[judgment]** standard practice (XDG Base Directory spec, SQLite behaviour), not freshly searched.

### 10.1 Why this matters to you specifically
Kayra kept `data/ logs/ Reports/ backups/` beside the code, and an early bug showed bare relative paths **fragmenting its memory across several files** depending on the launch directory **[doc]**. Deleting the folder deletes the learning — exactly what you want to avoid.

### 10.2 Location options
| Option | Survives deleting the repo | Standard | Findable | Verdict |
|---|---|---|---|---|
| Inside the repo (`data/`) | ❌ | no | yes | **no** (Kayra) |
| `~/.jarvis/` single dotdir | ✅ | no | yes | acceptable, non-standard |
| **XDG dirs** (`~/.config`, `~/.local/share`, `~/.local/state`, `~/.cache`) | ✅ | **yes** | via `jarvis where` | was chosen first (D31); replaced by `~/.jarvis/` (D77) because one folder is easier to find, back up and move |
| `JARVIS_HOME` override | ✅ | custom | yes | supported for external drives/sync |
| Cloud sync built in | ✅ | — | — | no (privacy); use Syncthing/restic yourself |

### 10.3 Format options
| Format | Good for | Weakness | Verdict |
|---|---|---|---|
| JSON files (Kayra) | tiny config/scenes | no queries, corruption on crash unless atomic, grows | settings/scenes only |
| **SQLite (WAL, FTS5)** | memory, aliases, recipes, corrections | needs migrations | **chosen** for learning |
| Key-value stores (LMDB etc.) | speed | overkill | no |
| Vector DB | semantic recall | heavy | no; embeddings table in SQLite if ever needed |
| Plain markdown | human-readable notes/reports | no structure | reports, study notes |
Why others lose data: non-atomic writes, no schema versions, state next to code, secrets in plain config. Jarvis: atomic writes, pre-migration backup, schema versions, keyring for keys, export/import.
