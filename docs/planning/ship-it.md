# v1.29 Ship it: install, first run, updates, doctor, safety, HUD (plan, 2026-12-05)

The owner (2026-12-05): "go ahead with building v1.29 … I also need you to add the update thing also, so that
whenever I update the jarvis, it can automatically fetch on the other user system and ask to update it."
The binary is a separate, later step: nothing here builds one. This step makes a fresh install on another
Omarchy laptop work with one command, keeps it updated, and closes the last v1 gaps.

**Status:** built 2026-12-05 (updates/v1/v1.29.md). Decisions D238-D242. install.sh also takes --no-models.

## 1. How someone else gets Jarvis (D239)
One command on a fresh Omarchy laptop:

    curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash

`install.sh` (bash, safe to run again, `--dry-run` prints what it would do):
1. checks: Arch-based (pacman), not root, a Wayland session is not required (it may run from a TTY);
2. system packages with `sudo pacman -S --needed`: git, python, uv, nodejs, npm, and the tools doctor lists
   (libsecret, wireplumber, glib2, power-profiles-daemon, networkmanager, bluez-utils, brightnessctl, wtype,
   wl-clipboard, grim, slurp, tesseract, tesseract-data-eng); the password prompt is sudo's own;
3. the mouse and keyboard device (`/dev/uinput`): a udev rule giving the `input` group access, the `uinput`
   module loaded at boot, the user added to `input` (takes effect at the next login);
4. the code: `git clone` the `main` branch into `~/.local/share/jarvis` (or the clone it is run from);
5. `python setup.py --service --desktop`: libraries, the voice for this CPU (D237), models, web UI, the systemd
   service, the keys and the bar widget;
6. a `jarvis` command in `~/.local/bin` (`jarvis doctor`, `jarvis first-run`, `jarvis update` …);
7. starts the first-run wizard, then the service.

## 2. First run (`jarvis first-run`, D240)
A short terminal wizard; every step can be skipped and the wizard run again; done steps are remembered in
`~/.jarvis/data/first-run.json`:
1. **doctor**: the checks, failures first, each with its fix;
2. **Claude**: is the `claude` CLI there and signed in (Jarvis's brain uses your own plan); how to sign in;
3. **hearing keys**: AssemblyAI and Groq keys, typed hidden, saved to `secrets.env` (0600);
4. **microphone**: 4 seconds of speech, loudness and clipping, then what the speech engine heard;
5. **your name and your words**: how Jarvis greets you; names it must hear right (`stt.vocab`);
6. **voice**: which voice model this computer got and why, a sample of a few voices, pick one and a speed;
7. **safety level**: ask, task or free, explained;
8. **start**: enable and start the service.
Dropped from the old plan: the Kayra import (only the owner had Kayra, and it was imported long ago) and the
accent calibration as a separate step (step 4 shows what was heard; the names of step 5 are the calibration).

## 3. Updates (D238)
- **Where updates come from:** the `main` branch on GitHub. To ship an update the owner merges into `main` and
  pushes; `jarvis/__init__.__version__` says the version (0.1.N during v1).
- **Checking (the daemon):** 2 minutes after start and every 6 hours, `git fetch origin main` (60 s limit). If
  `main` has new commits Jarvis says so once per version, when the moment is right (the delivery router), and
  asks: "Sir, a Jarvis update is ready: version 0.1.30, 3 changes. Shall I install it?" The web UI's About page
  shows it too, with the list of changes and an Update now button. "Not now" waits a day.
- **Never offered (a developer's checkout):** another branch than `main`, local changes, or local commits that
  are not on `main`. The About page says why ("you're on branch v1").
- **Installing:** a yes runs `update.py` (project root, standard library only) in its own short systemd unit
  (`systemd-run --user`), so it survives Jarvis's restart: fast-forward to `origin/main` (never a merge or a
  reset of your changes), `setup.py` again (libraries, voice, models, web UI), restart the service, wait up to 2
  minutes for it to be ready. If it doesn't come up, it goes back to the old version (`git reset --keep`), sets
  up again and restarts. The result is kept in `~/.jarvis/data/updates.json`; the new Jarvis says "Updated to
  0.1.30" once.
- **By hand:** `jarvis update` (check and install now), `jarvis update --check`, `jarvis update --rollback`.
- **Setting:** `updates.check` (on), `updates.branch` (main).

## 4. Safer shell commands (D241)
Holes found in `actions/policy.shell_risk`: `env rm …`, `timeout 5 rm …`, `nice`, `xargs`, `sh -c` ran a hidden
command under an allowed or merely-asked name; `cat ~/.jarvis/config/secrets.env`, `~/.ssh/…` read keys without
asking; `ip link set … down`, `ss -K`, `nvidia-smi -pl` change things though the program is "read-only";
`/tmp/x/ls` passed as `ls`. Fixes: wrappers are looked through (the wrapped program is what counts), shells with
`-c` are refused, key files are refused, read-only programs lose that status with a changing option, a program
named by a path is never read-only, `env` and `printenv` ask (they print keys).

## 5. Doctor, fully (D240)
New checks: the Claude CLI, the hearing keys, a microphone, the web UI built, the service installed and running,
free disk space, the memory model, the updates state.

## 6. HUD and About pages (D242)
- **HUD** (`#/hud`): the arc reactor large in the middle with Jarvis's state and live words, and tiles around
  it: the time, today's work and study, focus, the next deadline, battery, CPU and memory, the last exchange. No
  top bar or tab bar: for a second screen or full screen. Opened from the Overview.
- **About** (Settings group): version, branch and commit, where the code and data are, the voice model; the
  update state with Check now, Update now, the changes, Undo the last update, and the update history.

## 7. Already there
systemd watchdog (`Type=notify`, `WatchdogSec=30`) and memory limits (`MemoryHigh=1500M`, `MemoryMax=2500M`).

## 8. Tests
Unit tests for every piece (git and systemd faked; a real throw-away git repo for the fast-forward and the
rollback); `usertests/ship.py` (doctor, update check against GitHub, install.sh --dry-run); install.sh run for
real in an Arch container (podman) up to the parts that need a desktop.
