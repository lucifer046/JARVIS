# The terminal loop: Jarvis works in the terminal the way Claude Code does (v1.48, D334)

**Status:** built 2026-12-21 ([v1.48](../../updates/v1/v1.48.md)). Bugs F506 to F515 and F517 to F519 are fixed; F516's
release key waits for the owner's answer (Part F). The short README (below) is not part of this build.

The owner's request, 2026-12-21 (in short): for anything that can be done in a terminal and isn't an everyday
command, Jarvis should work like Claude Code: run commands, read what they print, decide the next step, and tell
the owner the result. No new hand-written script per feature. Fast scripts stay only for everyday things (volume,
brightness, media and the like) and for what a terminal can't do (Chrome pages, WhatsApp, the screen). Slower and
more expensive is fine. Model mistakes will happen, so every step checks its own result.

Two examples of the behaviour wanted:
- "Which apps are using a lot of memory?" The AI runs `free -h`, a `ps` that adds up each app's processes, and a
  look at the system log for anything killed for memory, then says the figures in a sentence or two. No offer of "a
  fuller check" first, no question: it only reads.
- "Except Claude, close the rest." The AI knows the heavy apps from the step before, understands "accept" (as the
  speech engine heard it) as "except", closes the others like clicking their X (announced once at the Free level,
  "stop" cancels), checks they are gone, and says how much memory is free now.

## The rule for whoever builds this: break nothing else

- **Change only what this plan names.** Every other feature (WhatsApp, the browser, the screen agent, the phone app,
  hands-free, study and work time, the web UI, the release and update path) must behave exactly as before.
- **Run the whole test suite before and after** (`uv run pytest`, `uv run ruff check .`); a test that fails after the
  change is a regression to fix, not a test to delete. Only the tests of the scripts Part B removes go, and each is
  replaced by a test of the new way.
- **The safety gate keeps working for everything else.** Only the terminal action's rules change, as written in
  Part A. The proactive mind, WhatsApp and guests never get the terminal.
- **Files stay within the size limits** (AGENTS.md §2: never over 600 lines; conversation.py and services/whatsapp.py
  are at the edge already, so new code goes in the files named below).
- **Real checks on the owner's machine never touch the owner's own windows, files or tabs** without asking first:
  test files and test windows only.
- Docs, the update log and the website change in the same commit (AGENTS.md §7c).

## Bugs this step fixes (all `open` in BUGS.md)

| # | What happened (2026-12-21) | Cause |
|---|---|---|
| F506 | "Which apps use my memory?" got one Chrome process's 4.7 %, then an offer of "a fuller diagnosis" | `hands/system.top_process` reports the single biggest process, not per app; the AI offered a harmless read instead of doing it |
| F507 | After "yes", "I can't see the per-app breakdown" | `system.diagnose` hands the AI only its two worst findings |
| F508 | "Except Claude, close the rest" closed nothing, and the AI promised a second confirmation | the speech engine heard "accept"; the AI didn't consider the sound-alike, and asked although the gate asks when it must |
| F509 | The terminal action is too limited to use | `shell.run`: only the read-only list (policy.SHELL_ALLOW) runs freely; every other command asks even at Free; one command, no pipes; short output |
| F510 | The Claude app was killed for memory at 03:06 and Jarvis said nothing | the mind's report (services/senses.py `_machine`) has no memory or swap; nothing tells the mind an app was killed |
| F511 | No word about the late hour or the long session at 03:30 | "at the PC" restarts after 5 idle minutes (a video counts as away); today's totals restart at midnight; the mind's prompt leans to silence; its own note says the owner uses the PC late |
| F512 | 03:25 "left with the phone: locked the PC" while the owner was working | unknown; probably the phone's connection dropped (services/presence.py) |
| F513 | A release build's Java process (3.2 GB) helped trigger the memory kill | the phone-app build doesn't cap Java's memory or stop the build process afterwards |
| F514 | WhatsApp group 13 reads "0 messages" at every check | unknown: counted as having news, nothing read |
| F515 | The event loop is blocked about 350 ms every 30 s (seen 23:58 to 00:00) | probably the WhatsApp settings file read inside the loop; to confirm |
| F516 | The phone app's Update to 0.1.47 fails: "app not installed, the package conflicts with an existing package" | the APKs are signed with Android's per-computer debug key (`signingConfig = debug`); 0.1.45 was signed by the old computer's key, 0.1.47 by a new one created during the 0.1.47 build, and Android only updates an app signed with the same key. The old key is not on this computer |

## Part A: the terminal loop (the core)

1. **The terminal tool** (`shell.run`, jarvis/actions/builtin.py and policy.py):
   - **Command lines:** a line may use pipes (`|`), `&&`, `;` and one redirect (`>`, `>>`).
   - **Running:** each part runs as an argument list with a timeout, chained by Jarvis: never `shell=True` (AGENTS.md
     §5).
   - **Output:** the AI gets up to about 8,000 characters.
2. **Each command judged by what it does;** in a chain the riskiest part decides:
   - **read** runs freely: `ps`, `free`, `df`, `du`, `ls`, `cat`, `grep`, `find`, `journalctl` (no write options),
     `systemctl status`, `hyprctl clients`, and the rest of today's list;
   - **change** runs at Free like any change: `cp`, `mv` to a name that doesn't exist yet, `mkdir`, `touch`, `git`,
     extracting an archive, `xdg-open`;
   - **loss** is announced first at Free ("stop" cancels) and asked at the other levels: `rm`, a move or redirect that
     overwrites a file, `kill`, closing a window (`hyprctl dispatch closewindow`);
   - **always asks:** `sudo`, anything under the system folders, anything that downloads or sends data out;
   - **anything not recognised** counts as loss.
3. **Only for requests the owner starts:** voice, typed in the web UI, or the paired phone. Never the proactive mind
   (origin `proactive`), WhatsApp (`whatsapp`) or a guest: their calls are refused with a reason.
4. **The loop** (in the brain turn the owner started):
   - at most 20 steps and about 3 minutes;
   - a short "working on it" line on the screens while it runs;
   - one spoken summary at the end, never raw output;
   - out of time or steps: it says how far it got and offers to hand the task to a Claude Code session.
5. **It checks its own work:** the last step confirms the result (the file is there, the app is gone) before it says
   "done" (the rule that a tool result must show it, F497).

## Part B: remove the scripts the terminal replaces

- **Removed:** the `top_memory` and `top_cpu` topics of `device.info` (hands/system.py, brain/claude/schemas.py, the
  fast-path rule in brain/fastpath/rules.py), and the `system.diagnose` action as the brain's tool. The web UI's
  Diagnostics page keeps `diagnose()` for itself.
- **Kept:** the fast scripts for everyday things (volume, brightness, media, battery, windows, apps, Wi-Fi) and
  everything a terminal can't do (Chrome pages, WhatsApp, the screen).
- **Routing:** "what's using my memory" goes to the AI and the terminal, not an instant rule.
- **Tests:** each removed tool's tests go, replaced by tests of the new way.

## Part C: the AI's instructions (brain/claude/prompts.py)

- Do read-only checks without offering them first; never ask before a tool (the gate asks when it must); ask only
  when what the owner wants is unclear.
- The words are speech-to-text: when a word doesn't fit, take the sound-alike that does ("accept" -> "except").
- Close apps like clicking their X (through the window manager); force-kill only an app that doesn't respond, and say
  so. Never kill a process by name.
- Bigger work (installing software, fixing a project, many edits) goes to a Claude Code session the owner can watch.

## Part D: the proactive mind, with facts instead of scripts

- **Memory facts:** each report (senses.py `_machine`) gets memory, swap and the three heaviest apps, in one line.
- **Kill event:** when systemd-oomd or the kernel kills an app (read from the system log), the mind gets an event at
  once (a sensor in services/watch_jobs.py, which only notices; the mind decides).
- **Session facts:**
  - how long the owner has really been on, across midnight, with a video playing counting as being there;
  - the real breaks (15 minutes or more);
  - the owner's usual time to stop, from Jarvis's own day history.
- **The mind's prompt:** the owner's health matters. Well past the usual time, or many hours on, say it once and
  kindly; a "no" means leave it for the night. The mind still decides when and how.
- **Its notes:** remove the line saying the owner usually uses the PC late (the owner's data in ~/.jarvis, done once).

## Part E: investigate and fix

- **F512:** why presence decided the owner had left with the phone; require more than one sign before locking.
- **F514:** why group 13 is counted as having news but nothing is read.
- **F515:** confirm and remove the event-loop stall.

## Part F: release builds (F513, F516)

- `usertests/phone_app.py --build` caps Java's memory (Gradle's `org.gradle.jvmargs`) and stops the build process
  when it finishes, so a release build can't starve the computer again.
- **A real release key (F516).**
  - **Ask first:** whether the old computer's `~/.android/debug.keystore` survives in a backup. If it does, keep it
    as the release key, and phones on 0.1.45 can update without reinstalling.
  - **Otherwise make one key for releases:** a release keystore kept outside the repository (in `~/.jarvis/config/`,
    0600, with a backup copy the owner keeps), and `mobile/android/app/build.gradle.kts` signs release builds with
    it through a git-ignored `key.properties`. A local build without that file keeps the debug key.
- **The build refuses a key change:** `--build` compares the new APK's signing certificate (`apksigner verify
  --print-certs`) with the latest release's, and stops if they differ, so a release can't change keys by accident.
- **Phones already on 0.1.45 (only if the old key is lost):**
  - **The app explains:** when Android refuses the update, the update card says why (a new signing key) and what to
    do: uninstall once, install the new version, pair again.
  - **The release says so:** the next release's notes say the same.
- **Tests:**
  - the build script's certificate check, both a match and a mismatch;
  - the app's update card text when an install is refused;
  - real: installing the new APK over the previous release on the owner's phone with `adb install -r`, then using
    the Update button.

## Carried over (not part of this step unless there is time)

- "Open the first result" can't pick out Wikipedia's results list (known issue in updates/v1/v1.47.md).
- The screen agent typing into an editor is not yet tried live.
- For the owner: the Groq key is still refused; make a new one at console.groq.com and paste it in Settings ›
  API keys.

## Docs and records

- BUGS.md and BUGS.private.md: F506 to F516 marked `fixed` with the date and what changed.
- decisions.md: D334, the terminal loop (it updates the shell rules of D62 and D241).
- BUILD-ORDER.md: the v1.48 row; the update log updates/v1/v1.48.md and the status table.
- User-facing:
  - the user manual: asking about the system, files by voice, what is announced;
  - FEATURES, CHANGELOG `[Unreleased]`, the README's troubleshooting.
- SECURITY.md and the website's safety card: the terminal's new rules.

## Tests

- **Automated:**
  - how each command is judged: pipes, `rm` inside a chain, redirects, `sudo`, `hyprctl` close, unknown programs;
  - the proactive mind, WhatsApp and guests refused the terminal;
  - the step and time limits;
  - the new report lines (memory, time on since before midnight, a video counting);
  - reading a memory kill from the system log;
  - the prompt texts;
  - the whole suite before and after, to show nothing else changed.
- **Real, on the owner's machine:**
  - "which apps are using a lot of memory" through `python run.py ctl ask`;
  - copying a test file from Downloads to Documents;
  - closing two test windows Jarvis opened (the owner's real apps only with their yes);
  - the mind's report text;
  - a full test run and `python privacy_check.py --all`.

## Also tomorrow: a short README (the owner's request, 2026-12-21)

- **Why:** the README is 482 lines; the user manual already has the details.
- **Keep:** what Jarvis is (a few lines), the one-line install, the setup steps in brief (Claude Code, the two keys,
  install, the wizard), starting and updating, a short troubleshooting list, and links to the user manual, FEATURES,
  SECURITY, CHANGELOG and CONTRIBUTING.
- **Move into the manual:** the long per-step setup details (browser, WhatsApp, the phone app and Tailscale,
  firewall), the macOS beta details, first five minutes, and the developer section (or CONTRIBUTING).
- **Keep in step:**
  - `tests/test_site.py` checks that the README's install command matches the website's: keep that line as it is;
  - the website's Install page follows the README (AGENTS.md §7c);
  - every link out of the README still resolves.
