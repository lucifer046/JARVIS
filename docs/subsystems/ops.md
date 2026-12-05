# ops.md — Daemon, IPC, config, install, update, doctor

Decisions: D26 Python 3.13 asyncio daemon + systemd user unit + `install.sh` (Auren layout); D27 phased build (voice + fast path + safety first, then browser, then extras).

## 1. Processes
| Process | Role | Memory note |
|---|---|---|
| `jarvis daemon` | asyncio core: audio capture/VAD/AEC/wake, STT router, TTS, router, executor, policy, memory, services | target far below Kayra's; Auren peaks ~1.5 GB (mostly TTS) |
| `jarvis-mcp` | stdio MCP server spawned by `claude -p`, relays tools over `tools.sock` | tiny |
| `claude -p` (Haiku) | brain, spawned at key-down if not alive, exits after ~10 idle minutes (D47); Sonnet process on demand | cloud |
| LM Studio | local model server (external) | VRAM |
| `jarvis-ui` (Quickshell; overlay, bar panel and app window in one process, D48) | UI client | see ui.md |
| browser extension / OBU host | browser transport | per browser |
One instance enforced by `fcntl.flock` on `daemon.lock`. systemd `Restart=on-failure`.

## 2. IPC and files
**No runtime file is ever written inside the project directory** — full layout, learning tables, migrations, backup/export/uninstall rules are in [data-and-persistence.md](data-and-persistence.md) (config `~/.jarvis/config`, data `~/.jarvis/data`, state `~/.jarvis/logs`, cache `~/.jarvis/cache`, sockets `$XDG_RUNTIME_DIR/jarvis`, keys in the keyring).
Sockets: `jarvis.sock` (Quickshell/CLI), `tools.sock` (MCP relay); **plus a local HTTP + WebSocket server for the Web UI (D69–D71, [ui.md §10–§11](ui.md)), loopback by default, same event stream, own task so it can't stall the voice loop**; no `state.json` — the UI reads the socket only (D48). **`jarvis.sock` protocol is versioned, JSON-lines, transport-agnostic, request-id'd, and every request carries `origin`** so a future remote gateway can bridge it unchanged ([remote-control-future](../future/remote-control-future.md)). The daemon only listens on local sockets.

## 3. Config
TOML via `tomlkit` (comments preserved), live reload (`jarvis-ctl reload`), every setting read through one accessor; a **blank value means unset** (Kayra bug). Every setting change goes through one `settings_log` that announces once and only reports success after the runtime change is verified. Keys in keyring (`secret-tool`).

## 4. CLI
> **As built (v1.3, D82):** `python run.py` starts the daemon (main.py). `python run.py ctl status | watch | ask <text> | talk [start|stop] | cancel | set <key> <value> | shutdown | help | ping` is `jarvis-ctl`. `python run.py doctor | paths | version`. Systemd: `python setup.py --service`.
`jarvis daemon | chat | ask | doctor | update | voice audition | eval run | logs`; `jarvis-ctl talk | cancel | yes | no | brain <mode> | level <ask|task|free> | reload`.

> **As built (v1.29, 2026-12-05):** install = `install.sh` (D239), first run = `jarvis first-run` and the full doctor
> in `jarvis/firstrun.py` (D240), updates = `update.py` + `services/updates.py` + `actions/update.py` (D238: GitHub's
> `main`, asked before installing, rollback when the new version doesn't start), the HUD and About pages (D242). The
> plan is [ship-it.md](../planning/ship-it.md). Sections 5-7 below are the original design.

## 5. Install (`install.sh`)
Check Arch/Omarchy/Hyprland/PipeWire; install deps (`uv`, `pipewire` echo-cancel module, `grim slurp wtype wl-clipboard tesseract brightnessctl playerctl`, `quickshell`, Qt6); create venv (uv + lockfile); download Supertonic models at the pinned commit; **udev rule + group for `/dev/uinput`**; systemd user units; Hyprland keybind snippet (`Super+A`); optional LM Studio detection; browser extension instructions. Idempotent.

## 6. Doctor (`jarvis doctor`)
Per-check with fix: Python/venv, claude CLI login, MCP, LM Studio reachability + model loaded, GPU/VRAM, PipeWire + echo-cancel, mic access, uinput permission, Hyprland IPC + Lua dispatch version, Supertonic model files, STT keys, browser bridge per profile (**profile-aware**, fixes B1/B3/B5 diagnosis), extension version vs required, disk, logs writable.

## 7. Update
Release-based `jarvis update` with rollback (Auren's transient systemd unit pattern); `updates/` notes. Later phase.

## 8. Logging and diagnostics
`logbus` format `[TIME] [LEVEL] [SUBSYSTEM] message`, canonical subsystems, credential redaction, turn correlation, rotating file log **on by default** (Kayra B9), per-turn timing (capture→final, final→first token, first token→first audio, stop→silence), heard text + engine + confidence + action tokens at INFO (redacted).

## 9. Testing
Tier 1 unit: never reads host (no real battery/CPU/.env/memory store), fake compositor + recording runner, fake Claude CLI (stream-json stub), DMM matrix gate, AST guards (no `shell=True`, no kill-by-name, no import-time side effects, layering). Tier 2 integration (real headless Chrome). Tier 3 live (human voice). Eval harness for STT/TTS/barge-in/browser benchmark. Suites **fail** if they touch `data/ logs/ Reports/`.

## 9b. Approved reliability additions (2026-11-12, D42, D57, D59, D61)
| Area | Rule |
|---|---|
| **Suspend/resume (D57)** *(built v1.16: logind `PrepareForSleep` via `gdbus monitor`; before sleep the turn is cancelled, hands-free and the speaker closed; 2 s after waking the speaker reopens, Claude processes and rested brains start fresh, hands-free comes back if it was on — services/handsfree.py)* | Subscribe to logind's sleep signal. Before sleep: cancel the turn, close the STT socket. After resume: reopen capture and output streams, mark the Claude process and every browser bridge as dead until proven alive, refresh the vocabulary. No turn is accepted until capture is confirmed |
| **Audio device changes (D57)** *(built v1.16: `pactl subscribe`; while hands-free is on, a new default output or mic restarts it with the right echo setting; a Bluetooth mic is refused; the speaker stream is moved by PipeWire itself)* | Follow PipeWire default-device changes; reopen streams at the new rate; prefer the internal mic over a Bluetooth mic; AEC off on headphones |
| **Network change** | Wi-Fi change or loss closes cloud sockets at once and routes to fallbacks; no waiting on a TCP timeout |
| **Event loop (D59)** | Nothing that can take >10 ms runs on the asyncio loop: ONNX synthesis and recognition, OCR, image work and SQLite go to worker threads. A loop-lag monitor logs any stall >50 ms with the task name |
| **Supervision (D59)** | Each subsystem is a supervised task with restart, backoff and a health state shown in `doctor` and the UI. systemd unit: `Type=notify`, `WatchdogSec` (daemon pings only while the loop is responsive), `MemoryHigh`/`MemoryMax`, `Restart=on-failure` |
| **Backups (D61)** | SQLite online backup API or `VACUUM INTO` |
| **Machine facts (D42)** | `install.sh` installs `playerctl`; DND uses the detected backend (no `mako` here); Python version is whatever the user installs, pinned in the uv lockfile; `doctor` records Hyprland/portal/xdph/Quickshell/CLI versions |
| **Doctor additions** | mic health (level, clipping, noise), `sherpa-onnx` models present, Quickshell version, Google API token state (if set up), no-screen-share rule support |

## 10. Phase plan
See BLUEPRINT.md §10.

---

## 11. Comparison — operational choices (added 2026-11-12)
Tags: **[doc]** your docs · **[judgment]** mine (standard engineering practice; not freshly searched).

| Decision | Options | Chosen | Why / what failed before |
|---|---|---|---|
| Process model | single mega-process · **daemon + thin clients + MCP relay** · microservices | daemon + clients | UI/CLI crashes can't kill the voice loop; Kayra's in-process UI coupling [doc] |
| IPC | Unix socket JSON-lines · D-Bus · local HTTP · gRPC | **Unix sockets** only (Quickshell reads the socket, D48) | zero deps, permission by file mode, easy to bridge later for remote [judgment] |
| Config | **TOML** · JSON · `.env` · YAML | TOML (comments preserved) | Kayra's 48 KB `.env.example` and "blank means default" bugs [doc]; Auren TOML live-reload works [doc] |
| Secrets | keyring · `.env` · files 0600 | **keyring** (+0600 fallback) | keys never in data/backups [doc] |
| Packaging | `install.sh` · PKGBUILD · Flatpak · pip | `install.sh` first, PKGBUILD later | Auren's proven path [doc]; Flatpak sandbox blocks uinput/Hyprland IPC [judgment] |
| Service manager | systemd user unit · cron · autostart `.desktop` | systemd user | restart-on-failure, journald [doc] |
| Updates | self-update with rollback · package manager · manual | rollback updater (later) | Kayra's manual notes drift [doc] |
| Tests | unit only · + manual probes · + live | tiers + `usertests/` | "tests passed, still broken live" is Kayra's V1 problem [doc] |
Why others fail operationally: giant config surfaces nobody can reason about, no doctor, no rollback, runtime files in the repo. Jarvis: small TOML, `doctor` per component, data outside the repo ([data-and-persistence](data-and-persistence.md)).
