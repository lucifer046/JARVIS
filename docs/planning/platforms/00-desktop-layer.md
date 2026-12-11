# P0 — The desktop layer (one door between Jarvis and the OS)

Part of [the platforms plan](README.md). **Status: planned, for later.** Nothing here is built yet.

**In one sentence:** put one small module, `jarvis/hands/desktop.py`, between the rest of Jarvis and Hyprland,
with today's Hyprland code behind it unchanged, so that later steps can add GNOME and macOS next to it. After P0,
Jarvis on your Arch machine behaves exactly as before.

| | |
|---|---|
| **Size** | ~300 new lines, ~800-1,000 changed (mostly `hyprland.` → `desktop.` renames in 37 files) |
| **New files** | `jarvis/hands/desktop.py`, `.github/workflows/tests.yml` |
| **New dependencies** | none |
| **Visible change for the user** | none; `jarvis doctor` shows two more lines (system and desktop) |
| **Risk to Arch** | the only step that touches code your machine runs: guarded by the checks in §6 |

---

## 1. Why a layer first

Today 37 files call `hyprland.*` directly: ~230 calls. Some ask Hyprland raw questions (`ask("monitors")`, 10 times;
`ask("clients")`, 6; `ask("activewindow")`, 3; `ask("layers")`, 2; `ask("cursorpos")`, `ask("binds")`) or send raw
Lua (`dispatch("hl.dsp.window.move(…)")`, 4 times). A GNOME or Mac version would have to change every one of those
call sites, and each change could break Arch. With a layer, the call sites change once (P0), and every later step
only adds a backend file.

**Alternatives weighed:**

| Option | Verdict |
|---|---|
| **A. `hands/desktop.py`: plain functions that forward to the backend module picked once** | **picked**: simple, readable, one place to look |
| B. An abstract base class with one subclass per desktop | more code, harder to read (AGENTS §1); no gain for three backends |
| C. Leave the callers on `hyprland.*` and make `hyprland.py` itself branch to GNOME/Mac | confusing (a file called hyprland doing GNOME work), and the file would pass 600 lines |
| D. A plugin system that loads backends by name | "might need it later" code (AGENTS §1) |

## 2. What `desktop.py` holds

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
4. Nothing matched → a `none` backend whose every call raises `tools.Unavailable("… isn't available on this
   desktop")`, so Jarvis still runs (voice, brain, WhatsApp, web UI) and says plainly what it can't do.

### 2.2 The shared `Window`

`Window` (today in `hyprland.py`) moves to `desktop.py`, with the same fields. `hyprland.py` imports it from there,
so `hyprland.Window` still works for the 31 test files that use it. Other backends fill the same fields:
`address` (any stable id), `app`, `title`, `workspace` ("" where there are none), `floating`, `fullscreen`, `pinned`,
`recent`, `box`, `pid`.

### 2.3 The functions (the whole interface)

The existing ones keep their names and meaning; the raw ones get a name for what they are used for.

| Function | Hyprland today | Replaces |
|---|---|---|
| `windows(hidden)`, `active()`, `find(id)`, `window_at(x, y)` | same | — |
| `focus(w)`, `close(w)`, `window_state(w, op)`, `state_of(w, op)` | same | — |
| `current_workspace()`, `empty_workspace()`, `go_to_workspace(n)`, `move_to_workspace(w, n)` | same | — |
| `locked()`, `wake_screen()`, `move_cursor(x, y)`, `cursor_pos()` | same | — |
| `monitors()` → list of `{name, box, scale, focused}` | `ask("monitors")` | 10 raw calls |
| `overlay_boxes()` → boxes of Jarvis's own layers (companion, bubble) | `ask("layers")` | 2 raw calls |
| `taken_keys()` → keys already bound by the desktop | `ask("binds")` | 1 raw call (`shortcuts.py`) |
| `place(w, box)` → move and resize a window | Lua `window.move` + `window.resize` | 2 raw dispatches |
| `minimise(w)` / `restore(w)` | the special workspace (`hide_special`, `toggle_special`) | 2 raw calls |
| `pause_animations()` / `resume_animations(saved)` | `workspace_slide` / `set_workspace_slide` | — |
| `share_rule(show)` | `show_in_shares` | — |
| `can(feature)` → bool | — (new) | — |

**`can(feature)`** lets an action say up front that something doesn't exist on this desktop instead of failing
halfway: `"workspaces"`, `"overlay"` (companion and Quickshell reader), `"share_picker"`, `"night_light"`, `"dnd"`,
`"power_profiles"`. Hyprland answers yes to all of them, so nothing changes on Arch.

The ~6 raw `ask("clients")` and 3 `ask("activewindow")` calls outside `hyprland.py` become `windows()` / `active()`
where they only need what `Window` holds; where they read a Hyprland-only field (for example `mapped`, or the full
`class` for Chrome app windows), that field is added to `Window` or the code moves into `hyprland.py` as a named
function. Each such case is listed in the step log.

### 2.4 What stays where

- `hands/hyprland.py` keeps all its code: the socket, `_send`, `ask`, Lua dispatch with the legacy fallback. It gains
  the few named functions above (moved out of the callers) and nothing else. Expected size: 348 → ~420 lines.
- `hands/apps.py`, `keymouse.py`, `screen.py` call `desktop.*` instead of `hyprland.*`. Their own Linux tools
  (`wtype`, `grim`, `tesseract` …) stay; P2 and P3 add their own versions where needed.
- `hands/media.py`, `hands/system.py`, `audio/devices.py` are not touched in P0: they are Linux tools, shared by
  P1 and P2. P3 adds the Mac branch.

## 3. `core/platform.py`: knowing the system

`detect()` gains three plain answers, shown by `jarvis doctor`:
- `system`: `linux` or `macos`.
- `distro`: from `/etc/os-release` (`ID`, `ID_LIKE`): `arch`, `debian`, `ubuntu` …; `macos` on a Mac.
- `desktop`: `hyprland`, `gnome`, `kde`, `other` or `macos`, the same rule as `desktop.backend()`.

`TOOLS` today maps a tool to a `pacman` hint. It becomes a tool → `{pacman, apt, brew}` package name map, so
`doctor` says the right install command on each system (P1 and P3 fill in the `apt` and `brew` names; P0 only
changes the shape and keeps every `pacman` hint as it is).

`omarchy()` → True when Omarchy's tools are present (`omarchy-shell` on PATH). Code that uses Omarchy scripts already
falls back to plain tools (`brightnessctl`, `loginctl`); P0 only names the check in one place.

## 4. Config

One new setting, `desktop.backend` = `auto` (default) | `hyprland` | `gnome` | `macos` | `none`, in `core/config.py`
defaults and `ipc/settings_schema.py` (shown under Settings → advanced). `auto` is what you'll always have; the others
exist for tests and for a machine where detection is wrong.

## 5. Continuous tests (GitHub Actions)

`.github/workflows/tests.yml`, on every push to `v1`/`main` and every pull request:
- `ubuntu-latest`: `uv sync`, `uv run pytest`, `uv run ruff check .` (Python 3.13 and 3.14).
- `macos-latest`: the same, added in P3 (until then it would fail on Linux-only tests).

Tests that need Linux itself (`/proc`, `/sys`, `/dev/uinput`, PipeWire) get `@pytest.mark.skipif(sys.platform !=
"linux")`; a test lists them so none is skipped by accident on Linux. The privacy check (`privacy_check.py`) does not
run in CI: it needs your `~/.jarvis`, and it already runs before every commit on your machine.

## 6. How Arch is kept safe in P0 (the checks that decide "done")

1. **Mechanical first, then named functions.** Commit 1 only renames `hyprland.X` → `desktop.X` for functions whose
   meaning is identical; `desktop.X` forwards straight to `hyprland.X`. Commit 2 replaces the raw calls with the
   named functions, one file at a time. Each commit passes the full suite.
2. **A test pins the choice:** with `HYPRLAND_INSTANCE_SIGNATURE` set, `backend()` is `hyprland` even when
   `XDG_CURRENT_DESKTOP=GNOME` or anything else is set.
3. **A test pins the interface:** every function in §2.3 exists in `hyprland.py` (and later in each backend) with
   the same parameters, so a backend can't miss one.
4. **No new work on the voice path:** `desktop.X(…)` is one dictionary lookup and a call. The voice-path timings
   (`usertests/voice_loop.py`) are measured before and after; a slower result is a bug.
5. **Your usertests on Arch:** `usertests/hands.py` (windows, apps, keys, clicks), `usertests/screen.py` (read the
   screen, peek), `usertests/whatsapp.py --at-start` (WhatsApp out of sight), `study_mode.py`, `share.py`,
   `shortcuts.py`, `no_lock.py`, `gesture.py`, and `companion.py` / `reader.py` (shown and hidden).
6. **A one-week soak:** P0 is used on your machine for a week before P1 starts; any Hyprland bug found in that week
   is fixed in P0.

## 7. Work list

1. `hands/desktop.py`: `Window`, `backend()`, the forwarding functions, `can()`, the `none` backend (~200 lines).
2. `hands/hyprland.py`: import `Window`; add `monitors`, `overlay_boxes`, `taken_keys`, `place`, `minimise`/`restore`,
   `can`.
3. Rename the call sites in the 37 files (list in README §2); replace the 23 raw `ask` and 4 raw `dispatch` calls.
4. `core/platform.py`: `system`, `distro`, `desktop`, `omarchy()`; the package-name map.
5. `core/config.py`, `ipc/settings_schema.py`: `desktop.backend`.
6. `.github/workflows/tests.yml` (Ubuntu); Linux-only tests marked.
7. Tests: backend choice, interface completeness, the `none` backend says "unavailable", every existing test green.
8. Docs: `docs/subsystems/hands.md` (the layer), decisions.md (the D-number for the platforms plan), the update log.

## 8. Pros, cons, alternatives

| | |
|---|---|
| **Pros** | every later step is a new file, not a change to 37 files; the raw Hyprland commands get names that say what they do; CI starts catching mistakes before they reach your machine |
| **Cons** | a big diff for no visible feature; a week of soak time; `hyprland.py` grows by ~70 lines |
| **What is lost** | nothing |
| **Alternative** | skip P0 and add `if gnome: … elif mac: …` at each call site as each step needs it. Cheaper at first, but every later step would touch your code paths in 37 files, which is exactly the risk the owner ruled out |
