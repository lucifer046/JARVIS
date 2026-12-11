# P0 — The desktop layer (one door between Jarvis and the OS, for every platform)

Part of [the platforms plan](README.md). **Status: built as v1.44 (2026-12-11, D301)**; left: your usertests on
Arch, the first CI run and a week of normal use before P1. What was built and the choices made while building:
[updates/v1/v1.44.md](../../../updates/v1/v1.44.md).

**In one sentence:** every place where Jarvis talks to the operating system goes through one named door, shaped
for all four platforms (Hyprland, GNOME, macOS) **once, in this step**, with only today's Hyprland and Linux code
behind each door. After P0, Jarvis on your Arch machine behaves exactly as before, and P1, P2 and P3 add new files
behind the doors instead of changing the code that calls them.

| | |
|---|---|
| **Size** | ~450-550 new lines, ~1,300-1,600 changed (mostly `hyprland.` → `desktop.` renames and OS tool calls gathered into named helpers) |
| **New files** | `jarvis/hands/desktop.py`, `.github/workflows/tests.yml` |
| **New dependencies** | none |
| **Visible change for the user** | none; `jarvis doctor` shows two more lines (system and desktop) |
| **Risk to Arch** | the only step that touches code your machine runs: guarded by the checks in §8 |
| **Work** | about 3-4 sessions, then one week of normal use on your machine before P1 |

---

## 1. Why one layer for every platform, in one step (owner, 2026-12-11)

Today 35 files call `hyprland.*` directly (226 calls), and the Linux tools (`wtype`, `wl-copy`, `grim`, `pactl`,
`nmcli`, `gdbus` …) are called from about 20 files. If each platform changed the lines it needs when it is built,
the same call sites in your code would be edited three times (P1, P2, P3), and each edit could break Arch.

**The owner's choice:** change every such line **once**, in P0, with the shape the later platforms need (taken from
the P2 and P3 plans, so nothing is guessed). The later steps then only add backend files and installer branches.

**What P0 does not do:** no GNOME or Mac code, no PyObjC, no GNOME extension. They can't be tested on Arch, and
AGENTS §1 forbids code nobody runs yet. Behind every door there is exactly one implementation in P0: today's.

**Then one platform at a time (P1, P2, P3), never all at once:** each can only be tested on its own system (a VM,
friends' Macs); each step teaches the next (P1 settles the installer P2 reuses, P2 is the first non-Hyprland desktop
behind the layer before the Mac adds more); and separate branches mean separate rollbacks.

**Alternatives weighed:**

| Option | Verdict |
|---|---|
| **A. P0 makes every door once (windows, screen, input, system, apps, keys, paths); P1-P3 add backends one at a time** | **picked** (owner): your code paths change once; later steps are new files |
| B. P0 only for windows and workspaces (the first version of this plan); P2 and P3 change screen, input, system and apps when built | ~450 lines of your code changed twice more, later |
| C. All four platforms' code in one go | can't be tested on Arch; untested code waits for weeks; one rollback for everything |
| D. An abstract base class per desktop, or a plugin system | more code and harder to read (AGENTS §1) |

## 2. `hands/desktop.py`: windows, workspaces, screen, pointer

### 2.1 The choice of backend (once, at first use)

```python
BACKEND = {"module": None}  # the backend module, picked once (tests set it to a fake)

def backend():
    """The desktop backend module: hyprland, gnome or macos. Picked once from config `desktop.backend`
    ("auto": Hyprland's signature first, then GNOME, then macOS); imported only when picked."""
```

Order for `auto` (this order is what keeps Arch safe):
1. `HYPRLAND_INSTANCE_SIGNATURE` set → `hyprland` (exactly today's condition).
2. `XDG_CURRENT_DESKTOP` contains `GNOME` → `gnome` (P2; until then: none).
3. `sys.platform == "darwin"` → `macos` (P3; until then: none).
4. Nothing matched (a terminal, a test, CI) → `hyprland`, exactly as before P0: its calls say Hyprland isn't
   reachable. (Built this way in v1.44; GNOME and macOS sessions, and `desktop.backend = none`, get the `none`
   backend, whose every window call raises `tools.Unavailable("… isn't available on this desktop")`, so Jarvis
   still runs and says plainly what it can't do.)

### 2.2 The shared `Window`

`Window` (today in `hyprland.py`) moves to `desktop.py`, with the same fields. `hyprland.py` imports it from there,
so `hyprland.Window` still works for the test files that use it. Other backends fill the same fields: `address` (any
stable id), `app`, `title`, `workspace` ("" where there are none), `floating`, `fullscreen`, `pinned`, `recent`,
`box`, `pid`.

### 2.3 The functions (the whole interface)

The existing ones keep their names and meaning; the raw ones get a name for what they are used for; the last rows
are the doors P2 and P3 need, filled in P0 with today's code.

| Function | Hyprland/Linux today | Replaces | Needed by |
|---|---|---|---|
| `windows(hidden)`, `active()`, `find(id)`, `window_at(x, y)` | same | — | all |
| `focus(w)`, `close(w)`, `window_state(w, op)`, `state_of(w, op)` | same | — | all |
| `current_workspace()`, `empty_workspace()`, `go_to_workspace(n)`, `move_to_workspace(w, n)` | same | — | all |
| `locked()`, `wake_screen()`, `move_cursor(x, y)`, `cursor_pos()` | same | — | all |
| `monitors()` → list of `{name, box, scale, focused}` | `ask("monitors")` | 10 raw calls | all |
| `overlay_boxes()` → boxes of Jarvis's own layers (companion, bubble) | `ask("layers")` | 2 raw calls | all |
| `taken_keys()` → keys already bound by the desktop | `ask("binds")` | 1 raw call (`shortcuts.py`) | all |
| `place(w, box)` → move and resize a window | Lua `window.move` + `window.resize` | 2 raw dispatches | all |
| `minimise(w)` / `restore(w)` | the special workspace | 2 raw calls | all; the Mac's "out of sight" (P3) |
| `pause_animations()` / `resume_animations(saved)` | `workspace_slide` / `set_workspace_slide` | — | all |
| `share_rule(show)` | `show_in_shares` | — | all |
| `screenshot(box, file)`, `screenshot_window(w, file)` | `grim` (in `screen.py._grab` today) | the `grim` calls in `screen.py` | P2 (extension), P3 (`screencapture`) |
| `out_of_sight(w)` → put WhatsApp's window where you don't see it | move to a far empty workspace (D204) | the workspace logic in `whatsapp_window.py` | P2 (move without follow), P3 (minimise) |
| `can(feature)` → bool | — (new) | — | all |

**`can(feature)`** lets an action say up front that something doesn't exist on this desktop instead of failing
halfway: `"workspaces"`, `"move_window_to_workspace"`, `"peek_workspace"`, `"overlay"` (companion and Quickshell
reader), `"share_picker"`, `"night_light"`, `"dnd"`, `"clear_notifications"`, `"power_profiles"`,
`"exact_brightness"`, `"echo_cancel"`. Hyprland answers yes to all of them, so nothing changes on Arch. **In P0 the
callers already ask `can()`** where the P2 and P3 plans list a loss (the screen peek, study mode's workspace parts,
the companion, the share picker, night light, DND, power profiles), so a missing feature says "unavailable on this
desktop" the same way everywhere, and P2 and P3 don't touch those callers again.

The ~6 raw `ask("clients")` and 3 `ask("activewindow")` calls outside `hyprland.py` become `windows()` / `active()`
where they only need what `Window` holds; where they read a Hyprland-only field (for example `mapped`, or the full
`class` for Chrome app windows), that field is added to `Window` or the code moves into `hyprland.py` as a named
function. Each such case is listed in the step log.

## 3. The other doors: one named helper per OS tool, in the file that uses it

Not everything belongs in `desktop.py`: typing, sound and Wi-Fi are not "the desktop", and moving them would make
one huge file. Instead each file below keeps its public functions **unchanged** (so their callers never change) and
gathers its OS tool calls into a few named private helpers. P2 and P3 add a branch **only inside those helpers**
(or a new backend file they call), never in the public functions or their callers.

| File | Helpers made in P0 (today's code inside) | What P2 / P3 put behind them |
|---|---|---|
| `hands/keymouse.py` | `_send_text`, `_send_keys`, `_clipboard_get`, `_clipboard_set`, `_pointer_*`; and **`primary()`** = the app shortcut key (`ctrl` on Linux) | P2: the uinput keyboard and paste; P3: Quartz events, `pbcopy`, `primary()` = `cmd` |
| callers of shortcut keys (13 `"ctrl+…"` in 5 files) | use `primary()` now (`f"{primary()}+l"`) | nothing: they are right on a Mac already |
| `hands/screen.py` | grabs through `desktop.screenshot*`; OCR stays `tesseract` | nothing (the backends do it) |
| `hands/media.py`, `hands/system.py`, `audio/devices.py` | one `_tool(…)` choice point per file, in front of its `pactl`/`wpctl`/`nmcli`/`bluetoothctl`/`gdbus`/`loginctl` calls | P2: almost nothing (same Linux tools; night light and DND through `gsettings`); P3: `hands/macos_system.py` behind the choice point |
| `hands/apps.py` | `_installed_apps()`, `_launch(app)`, `_quit(app)` | P3: `.app` bundles, `open -b`, AppleScript `quit` |
| `hands/shortcuts.py` | `_writer()` → today's Lua writer | P1: the classic `hyprland.conf` writer; P2: `gsettings`; P3: the launcher's hotkeys |
| `core/config.py` (secrets) | `_keyring_get/set` around `secret-tool` | P3: the Keychain (`security`) |
| `core/paths.py` | `runtime_dir()` is already one function | P3: `$TMPDIR/jarvis` |
| `browser/profiles.py`, `setup.py` | `chrome_dir()` and `native_hosts_dirs()` as named functions | P1: Chromium, Brave; P3: `~/Library/Application Support/…` |
| `tts/engine.py` (voice model by CPU) | `_cpu_and_memory()` around `/proc` | P3: `sysctl` |

**As built (v1.44):** the helpers were made where a caller or a program call is involved: `keymouse.py`'s four
helpers and `primary()`, the screenshots (moved into the backend), `shortcuts.py`'s `taken_keys()` / `load_keys()`.
`media.py`, `system.py`, `audio/devices.py`, `apps.py`, the secrets and the CPU reading keep their Linux code as it
is: their callers never change in P3 either, and an empty choice point now would be code nobody runs (AGENTS §1).
P3 adds its Mac branch inside those files. `can()` / `need()` stand in front of what a desktop may lack.

Expected file sizes stay under the limits: `keymouse.py` 278 → ~310, `screen.py` 574 → ~560 (the `grim` code moves
to `hyprland.py`), `hyprland.py` 348 → ~460, `media.py` and `system.py` +~15 each.

## 4. `core/platform.py`: knowing the system

`detect()` gains three plain answers, shown by `jarvis doctor`:
- `system`: `linux` or `macos`.
- `distro`: from `/etc/os-release` (`ID`, `ID_LIKE`): `arch`, `debian`, `ubuntu` …; `macos` on a Mac.
- `session` (built under this name, since `desktop` already meant `XDG_CURRENT_DESKTOP`): `hyprland`, `gnome`, `kde`,
  `other` or `macos`, the same rule as `desktop.choose()`.

`TOOLS` today maps a tool to a `pacman` hint. It becomes a tool → `{pacman, apt, brew}` package name map, so
`doctor` says the right install command on each system. P0 makes the shape and keeps every `pacman` hint; P1 and P3
fill in the `apt` and `brew` names.

`omarchy()` → True when Omarchy's tools are present (`omarchy-shell` on PATH). Code that uses Omarchy scripts already
falls back to plain tools (`brightnessctl`, `loginctl`); P0 only names the check in one place.

## 5. Config

One new setting, `desktop.backend` = `auto` (default) | `hyprland` | `gnome` | `macos` | `none`, in `core/config.py`
defaults and `ipc/settings_schema.py` (shown under Settings → advanced). `auto` is what you'll always have; the others
exist for tests and for a machine where detection is wrong.

## 6. Continuous tests (GitHub Actions)

`.github/workflows/tests.yml`, on every push to `v1`/`main` and every pull request:
- `ubuntu-latest`: `uv sync`, `uv run pytest`, `uv run ruff check .` (Python 3.13 and 3.14).
- `macos-latest`: the same, added in P3 (until then it would fail on Linux-only tests).

Tests that need Linux itself (`/proc`, `/sys`, `/dev/uinput`, PipeWire) get `@pytest.mark.skipif(sys.platform !=
"linux")`; a test lists them so none is skipped by accident on Linux. The privacy check (`privacy_check.py`) does not
run in CI: it needs your `~/.jarvis`, and it already runs before every commit on your machine.

## 7. The order inside P0 (each commit passes the full suite)

1. **Renames only:** `hyprland.X` → `desktop.X` where the meaning is identical; `desktop.X` forwards straight to
   `hyprland.X`.
2. **Named window functions:** the 23 raw `ask` and 4 raw `dispatch` calls become §2.3's functions, one file at a
   time.
3. **Screen:** `screen.py`'s grabs go through `desktop.screenshot*`; `whatsapp_window.py` uses `out_of_sight()`.
4. **Input:** `keymouse.py`'s helpers and `primary()`; the 13 shortcut callers use `primary()`.
5. **System, media, audio, apps, keys, secrets, browser folders, CPU info:** the helpers of §3, one file per commit.
6. **`can()` at the callers** listed in §2.3.
7. `core/platform.py`, the `desktop.backend` setting, the CI workflow, the Linux-only test marks.

## 8. How Arch is kept safe in P0 (the checks that decide "done")

1. **Small commits in the order of §7**, each with the full suite green, so a problem points at one commit.
2. **A test pins the choice:** with `HYPRLAND_INSTANCE_SIGNATURE` set, `backend()` is `hyprland` even when
   `XDG_CURRENT_DESKTOP=GNOME` or anything else is set.
3. **A test pins the interface:** every function in §2.3 exists in `hyprland.py` (and later in each backend) with
   the same parameters, so a backend can't miss one.
4. **A test pins the commands:** for typing, a key press, a screenshot, volume and Wi-Fi, the exact command lines run
   on Arch are recorded before P0 and compared after (the tests already fake `tools.read` / `tools.change`).
5. **No new work on the voice path:** a door is one dictionary lookup and a call. The voice-path timings
   (`usertests/voice_loop.py`) are measured before and after; a slower result is a bug.
6. **Your usertests on Arch:** `usertests/hands.py` (windows, apps, keys, clicks, typing in a terminal and in Chrome),
   `screen.py` (read the screen, peek), `whatsapp.py --at-start` (WhatsApp out of sight), `system.py`, `study_mode.py`,
   `share.py`, `shortcuts.py`, `no_lock.py`, `gesture.py`, and `companion.py` / `reader.py` (shown and hidden).
7. **A one-week soak:** P0 is used on your machine for a week before P1 starts; any bug found in that week is fixed
   in P0.

## 9. Work list

1. `hands/desktop.py`: `Window`, `backend()`, the forwarding functions, `can()`, the `none` backend (~250 lines).
2. `hands/hyprland.py`: import `Window`; add `monitors`, `overlay_boxes`, `taken_keys`, `place`, `minimise`/`restore`,
   `screenshot`/`screenshot_window`, `out_of_sight`, `can`.
3. The call sites in the 35 files: renames, then the named functions (§7 steps 1-3).
4. The helpers of §3 and `primary()` (§7 steps 4-5); `can()` at the callers (step 6).
5. `core/platform.py`: `system`, `distro`, `desktop`, `omarchy()`; the package-name map.
6. `core/config.py`, `ipc/settings_schema.py`: `desktop.backend`.
7. `.github/workflows/tests.yml` (Ubuntu); Linux-only tests marked.
8. Tests: backend choice, interface completeness, the recorded commands, the `none` backend says "unavailable",
   every existing test green.
9. Docs: `docs/subsystems/hands.md` (the layer and the doors), decisions.md (the D-number for the platforms plan),
   the update log.

## 10. Pros, cons, alternatives

| | |
|---|---|
| **Pros** | your code paths change once; P1-P3 become new files and installer branches; the raw Hyprland commands get names that say what they do; CI starts catching mistakes before they reach your machine |
| **Cons** | a big diff for no visible feature (larger than the first version of this plan); a week of soak time; the doors' shape is fixed before GNOME and the Mac run it (taken from their plans, so small changes at most) |
| **What is lost** | nothing |
| **Alternative** | B or C in §1's table |
