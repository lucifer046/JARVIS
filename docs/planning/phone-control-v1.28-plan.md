# v1.28 Phone access, PC side — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Everything the phone app needs on the PC (secure listener, pairing, fingerprint approvals, voice in and out,
live events, files, screen, quick buttons, alerts), proven end to end with a fake phone before any app exists.

**Architecture:** A second aiohttp server inside the daemon (`ipc/phone.py`), HTTPS with a pinned self-signed
certificate, bound only to the LAN and Tailscale addresses and only while `phone.enabled` is on. Devices, tokens and
approval keys live in `ipc/devices.py`. Phone requests reuse the daemon's command handlers, Bus events, `Tap` audio
source and the Speech pipeline (through a new output router in `audio/network.py`), with origin `remote:<id>`, so the
existing gate and policy apply.

**Tech Stack:** Python 3.13/3.14, aiohttp (already a dependency), `ssl`/`hmac`/`hashlib` (standard library), numpy
(already used), the `openssl`, `qrencode`, `grim` and `tailscale` programs (argument lists, timeouts).

**Spec:** [phone-control.md](phone-control.md) (D163). Read it first; this plan only adds what the spec leaves open.

**Commits:** the harness rule is "commit only when the owner asks". Each task ends at green tests; a task's commit step
is done only if the owner has said to commit.

## Global Constraints
- AGENTS.md: every file and function has its docstring and step comments; 150–400 lines a file, never over 600; no new
  Python dependency; `uv run pytest` and `uv run ruff check .` clean after every task; a usertest file
  (`usertests/phone.py`); the update log `updates/v1/v1.28.md` and the status table at the end.
- Import direction: `core → audio → stt, tts → hands, browser, whatsapp → actions → brain → services → ipc → cli`.
  `audio/network.py` imports only core/numpy; `ipc/devices.py` and `ipc/phone.py` may import anything below ipc.
- Off by default: `phone.enabled = false`. Port `phone.port = 8766`. Never bind 0.0.0.0, never a public address.
- Data: `~/.jarvis/data/devices.json` (0600), certificate `~/.jarvis/config/phone-cert.pem` + `phone-key.pem` (0600).
  Paths only from `core/paths.py`. Tests use the temporary `JARVIS_HOME` and never start real programs.
- Pairing code valid **120 s**, one use. Approval signatures valid **120 s**, each nonce once.
- Origin of every phone request: `remote:<device-id>`. The policy already turns "free" into "task" for it.
- Voice in: 16 kHz mono 16-bit PCM. Voice out: 24 kHz mono 16-bit PCM. Binary WebSocket frames start with one tag
  byte: `M` = mic audio (phone → PC), `A` = reply audio (PC → phone).
- Push alerts: titles only; never message text, file names or page content.
- Never sent to a phone: keys/secrets, other devices' data, the audit log's argument values.
- Spec deviation (my call, simpler): the screen live view is the app polling `GET /screen` every ~2 s while that screen
  is open, instead of a `screen_watch` WebSocket message; it stops by itself when the app stops asking.

## Review Focus
1. A phone's spoken "yes" (voice turn) must never confirm a gate question: only `POST /api/answer` with a valid
   signature can. Test in Task 2 (`test_a_spoken_yes_from_the_phone_never_confirms`).
2. A device that is revoked while its WebSocket is open is cut off at once, not at the next connect. Test in Task 4
   (`test_revoking_closes_the_live_connection`).
3. File paths with `..`, an absolute path, a symlink pointing out of the folder, a hidden folder or `~/.jarvis` are
   refused. Test in Task 6 (`test_paths_that_escape_the_folders_are_refused`).
4. The PC is in "text only" (muted) and the phone asked for the reply on the phone: the phone still hears it, the PC
   stays silent. Test in Task 3 (`test_text_only_mutes_the_pc_but_the_phone_still_hears`).
5. The phone disconnects mid-reply or mid-talk: the turn's audio stops cleanly, nothing waits forever, the output goes
   back to "pc". Test in Task 5 (`test_a_phone_that_drops_mid_turn_leaves_nothing_hanging`).

---

### Task 1: Settings, device registry, pairing and the certificate

**Files:**
- Create: `jarvis/ipc/devices.py`
- Modify: `jarvis/core/config.py` (the `phone` section), `jarvis/actions/policy.py` (`PROTECTED_SETTINGS`)
- Test: `tests/test_phone.py` (new; all phone tests live here, split by feature if it passes ~500 lines)

**Interfaces:**
- Produces (in `jarvis/ipc/devices.py`):
  - `@dataclass Device: id: str; name: str; model: str; token_hash: str; key: str; paired: float; confirmed: bool;
    revoked: bool; last_seen: float`
  - `certificate() -> tuple[Path, Path, str]` — (cert, key, SHA-256 fingerprint `"AB:CD:…"`), made once with
    `openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 3650 -subj /CN=jarvis-phone`
    and read with `openssl x509 -noout -fingerprint -sha256`, through `hands.tools.change/read`.
  - `start_pairing() -> str` — a new one-time code (`secrets.token_urlsafe(6)`), replacing any earlier one.
  - `finish_pairing(code: str, name: str, model: str) -> dict` — `{"device_id", "token", "approval_key", "check"}`;
    `PermissionError` for a wrong, used or expired code. The device is saved with `confirmed=False`.
  - `check_number(code: str, device_id: str) -> str` — 6 digits: `int(hmac_sha256(code, device_id)[:8], 16) % 10**6`,
    zero-padded (the phone computes the same).
  - `confirm(device_id: str) -> None`, `revoke(device_id: str) -> bool`, `listing() -> list[dict]` (no token hash,
    no key).
  - `authenticate(token: str) -> Device | None` — confirmed, not revoked, constant-time hash compare; updates
    `last_seen` (saved at most once a minute).
  - `approval_message(question_token: str, question: str, nonce: str, at: int) -> bytes` —
    `f"{question_token}\n{sha256_hex(question)}\n{nonce}\n{at}"`.
  - `verify_approval(device: Device, question_token: str, question: str, nonce: str, at: int, signature: str,
    now: float | None = None) -> bool` — hex HMAC-SHA256 with `bytes.fromhex(device.key)`; false when
    `abs(now - at) > 120` or the nonce was seen before for that device.
  - `REVOKED: list[Callable[[str], None]]` — called with the device id on revoke (Task 4 closes sockets).
- Config `phone` section becomes: `{"ntfy_server": "https://ntfy.sh", "enabled": False, "port": 8766,
  "file_folders": ["Documents", "Downloads", "Pictures", "Desktop"], "quick_buttons": [...]}` with the defaults from
  spec §6.11 as `{"label", "command", "args"}` rows (`ask` with a text for the spoken ones, e.g. `{"label": "What's
  running", "command": "ask", "args": {"text": "what's running"}}`; `say`-free).
- `PROTECTED_SETTINGS = {"safety.level", "phone.enabled"}`.

- [ ] **Step 1: Write the failing tests**
  - `test_a_pairing_code_works_once_and_expires` — `finish_pairing` with the code returns token, key and a 6-digit
    check equal to `check_number(code, device_id)`; the same code again raises `PermissionError`; a new code after
    monkeypatching time +121 s raises `PermissionError`.
  - `test_only_a_confirmed_unrevoked_device_logs_in` — `authenticate(token)` is `None` before `confirm`, a `Device`
    after, `None` after `revoke`; `authenticate("wrong")` is `None`; `devices.json` mode is `0o600` and holds no plain
    token; `listing()` rows have no `key` / `token_hash`.
  - `test_an_approval_needs_the_right_key_a_fresh_time_and_a_new_nonce` — a signature made with
    `hmac.new(bytes.fromhex(key), approval_message(...), "sha256").hexdigest()` verifies; the same nonce again fails;
    `at` 121 s old fails; a different question text fails; another device's key fails.
  - `test_the_certificate_is_made_once_with_openssl` — with a fake `tools.EXEC` that writes the two files and answers
    the fingerprint line, `certificate()` returns the fingerprint and a second call runs no program.
  - `test_phone_access_is_protected_from_actions` — `policy.classify(Action("jarvis.setting", {"key":
    "phone.enabled", "value": True}, "claude"), …)` is `DENY`.
- [ ] **Step 2:** `uv run pytest tests/test_phone.py -q` → fails (module missing).
- [ ] **Step 3:** Implement `jarvis/ipc/devices.py`, the config section and the protected setting.
- [ ] **Step 4:** `uv run pytest tests/test_phone.py -q && uv run ruff check .` → pass.
- [ ] **Step 5:** Commit (if the owner said so): `git add jarvis/ipc/devices.py jarvis/core/config.py
  jarvis/actions/policy.py tests/test_phone.py && git commit -m "v1.28: phone devices, pairing, approvals"`.

### Task 2: Signed answers in the gate; phone turns keep their origin

**Files:**
- Modify: `jarvis/actions/gate.py` (`Gate.answer`), `jarvis/services/controls.py` (`answer`),
  `jarvis/services/conversation.py` (`answer`, `talk`, `_voice_turn`)
- Test: `tests/test_phone.py`

**Interfaces:**
- Consumes: nothing from Task 1 (the signature is checked in Task 4; the gate only learns "signed").
- Produces:
  - `Gate.answer(token: str | None, yes: bool, origin: str, signed: bool = False) -> list[Outcome]` — for an origin
    starting `remote:`: a yes without `signed` → `Outcome("denied", "A yes from the phone needs your fingerprint.")`;
    with `signed` it may answer any open question (the PC's too); a no is allowed unsigned. Local origins unchanged.
  - `controls.answer(conv, yes, origin, token=None, signed=False)` and
    `Conversation.answer(yes, origin, token=None, signed=False)` pass `signed` through.
  - `Conversation.talk(action, origin, source=None)`: when `origin` starts with `remote:`, the turn is begun with
    that origin (not "voice") and `_voice_turn` calls `respond(text, origin)`; hands-free's speaker check is skipped
    for it.

- [ ] **Step 1: Write the failing tests**
  - `test_a_phone_yes_needs_a_signature_but_a_no_does_not` — a pending question from origin `voice`;
    `answer(token, True, "remote:abc")` is denied and the question stays; `signed=True` runs it;
    a second question answered `False` by `remote:abc` unsigned is declined.
  - `test_a_spoken_yes_from_the_phone_never_confirms` — a phone voice turn whose words are "yes" (fake listener
    result) leaves a pending gate question pending (Review Focus 1).
  - `test_phone_voice_and_typed_turns_carry_the_phone_origin` — a typed and a voice turn from `remote:abc` that
    trigger a rule action submit `Action(…, origin="remote:abc")` (spy on `gate.submit`); a `loss` action at level
    "free" comes back `asked`, not counted down.
- [ ] **Step 2:** run → fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** `uv run pytest -q tests/test_phone.py tests/test_conversation.py tests/test_conversation_live.py
  tests/test_actions.py && uv run ruff check .` → pass.
- [ ] **Step 5:** Commit (if asked).

### Task 3: Where the reply plays — the output router and the phone sink

**Files:**
- Create: `jarvis/audio/network.py`
- Modify: `jarvis/services/conversation.py` (`start`: `self.outputs = Outputs(self.speaker)`),
  `jarvis/services/speaking.py` (`load_voice`: `Speech(voice, conv.outputs)`; `say`/`say_stream`: set
  `conv.outputs.pc_muted = conv.muted` and skip synthesis only when `conv.outputs.silent()`), `stop`/`cancel` paths
  that call `speaker.stop()` for speech also call `outputs.stop()`
- Test: `tests/test_phone.py`

**Interfaces:**
- Produces (in `jarvis/audio/network.py`):
  - `PHONE_RATE = 24000`, `FRAME_MS = 40`
  - `to_phone_pcm(samples: np.ndarray, rate: int = 44100) -> bytes` — float −1..1 → resampled with `np.interp` →
    int16 little-endian.
  - `class PhoneSink(send: Callable[[bytes], None])` with `play(samples) -> asyncio.Future` (sends `b"A" + pcm` in
    `FRAME_MS` frames; the future becomes True after the audio's length, False if `stop()` came first), `stop()`,
    `busy: bool`.
  - `class Outputs(pc: Speaker | None)` with attributes `phone: PhoneSink | None = None`, `target: str = "pc"`
    (`pc | phone | both`), `pc_muted: bool = False`; `play(samples) -> asyncio.Future` (plays on each destination
    that is on; resolves when all have finished, False if any was stopped), `stop()`, `busy`, `silent() -> bool`
    (no destination would play).

- [ ] **Step 1: Write the failing tests**
  - `test_phone_pcm_is_24k_int16` — one second of 44.1 kHz float gives 48,000 bytes; full scale clips to ±32767.
  - `test_the_router_plays_where_it_is_told` — fakes for the PC speaker and the phone `send`: target `pc` → only the
    PC; `phone` → only frames starting `b"A"`; `both` → both; `stop()` resolves pending futures False.
  - `test_text_only_mutes_the_pc_but_the_phone_still_hears` — `pc_muted=True`, target `both`: phone frames, no PC
    play; target `pc`: `silent()` is True (Review Focus 4).
- [ ] **Step 2:** run → fail. **Step 3:** implement. **Step 4:** `uv run pytest -q tests/test_phone.py
  tests/test_tts.py tests/test_conversation.py && uv run ruff check .` → pass. **Step 5:** commit (if asked).

### Task 4: The phone server — listener, login, commands, live events

**Files:**
- Create: `jarvis/ipc/phone.py`
- Test: `tests/test_phone.py` (aiohttp test client against `PhoneServer.app()` without TLS; TLS context tested
  separately with the fake certificate)

**Interfaces:**
- Consumes: `devices.*` (Task 1), `Conversation.answer(…, signed=)` (Task 2), `Outputs`/`PhoneSink` (Task 3).
- Produces (in `jarvis/ipc/phone.py`):
  - `addresses() -> dict[str, str | None]` — `{"tailscale": tools.read(["tailscale", "ip", "-4"]) first line or None,
    "lan": the source IP of a UDP socket "connected" to 192.0.2.1 (nothing is sent) or None}`.
  - `PC_ONLY = {"level", "set_secret", "shutdown", "open_ui", "tool", "whatsapp_mode", "whatsapp_periodic",
    "whatsapp_limits", "whatsapp_test", "whatsapp_probe", "whatsapp_confirm", "whatsapp_find_community", "phone_pair",
    "devices", "device_confirm", "device_revoke", "phone_access", "yes", "no", "answer"}`; `set` is refused for keys
    in `PROTECTED_SETTINGS` or starting `phone.`.
  - `class PhoneServer(handlers: dict, bus: Bus, snapshot: Callable[[], dict], conv)`:
    `app() -> web.Application`; `async start() -> list[str]` (binds `phone.port` on each address from `addresses()`
    with an `ssl` context from `devices.certificate()`; returns the bound addresses; nothing when `phone.enabled` is
    off); `async stop()`; a 60 s loop that rebinds when the Tailscale IP appears, changes or goes.
  - Routes: `POST /api/pair` (no login: `{code, name, model}` → `finish_pairing`; publishes `phone_pairing` with the
    device id and check number so the PC can show it); `GET /api/hello` → `{snapshot, lan, tailscale, quick_buttons}`;
    `POST /api/answer` → `{token, yes, nonce, at, signature}` → `verify_approval` (question text from
    `conv.gate.pending[token].question`) → `conv.answer(yes, origin, token, signed=ok)`; `POST /api/<command>` →
    `handlers[name](args, origin)` unless refused; `GET /ws` → the Bus events as JSON (same as the web UI) plus Task 5's
    messages.
  - Guard: `Authorization: Bearer <token>` → `devices.authenticate`; origin `f"remote:{device.id}"`; 401 otherwise;
    at most 120 requests a minute per device (429 after).
  - `connected() -> set[str]` — device ids with an open WebSocket (Task 7 uses it).

- [ ] **Step 1: Write the failing tests**
  - `test_pairing_over_the_network_then_hello` — `/api/pair` with a code from `start_pairing()` returns the token;
    `/api/hello` is 401 until `confirm`, then returns the snapshot and quick buttons.
  - `test_commands_run_with_the_phone_origin_and_pc_only_ones_are_refused` — `/api/ask` reaches the handler with
    `origin="remote:<id>"`; `/api/level`, `/api/set_secret`, `/api/yes` and `/api/set {"key": "phone.enabled"}` are 403.
  - `test_answer_checks_the_fingerprint_signature` — wrong signature → the question stays and the reply says the
    fingerprint is needed; right one → done.
  - `test_revoking_closes_the_live_connection` — an open `/ws` closes within a second of `devices.revoke` (Review
    Focus 2); a request after that is 401.
  - `test_the_server_binds_only_lan_and_tailscale_and_only_when_enabled` — `addresses()` faked; `start()` returns `[]`
    with `phone.enabled` off and exactly the two addresses with it on; `0.0.0.0` never appears.
  - `test_too_many_requests_are_slowed_down` — the 121st request in a minute is 429.
- [ ] **Step 2:** run → fail. **Step 3:** implement. **Step 4:** `uv run pytest -q tests/test_phone.py && uv run ruff
  check .` → pass. **Step 5:** commit (if asked).

### Task 5: Voice over the phone's WebSocket

**Files:**
- Modify: `jarvis/ipc/phone.py`
- Test: `tests/test_phone.py`

**Interfaces:**
- Consumes: `audio.handsfree.Tap` (push-style source), `Conversation.talk(action, origin, source)`, `conv.cancel`,
  `conv.outputs` (Task 3).
- Produces (WebSocket messages, JSON unless noted):
  - phone → PC: `{"type": "audio_start", "rate": 16000}` → `talk("start", origin, source=Tap())`, output target set
    for this phone; binary `b"M" + pcm` → re-cut into 1,600-byte (50 ms) chunks → `tap.push`;
    `{"type": "audio_end"}` → `talk("stop", origin)`; `{"type": "cancel"}` → `conv.cancel(origin)`;
    `{"type": "say_on", "where": "phone" | "pc" | "both"}` (kept per connection, default `phone`);
    `{"type": "stop_speaking"}` → `conv.outputs.stop()` (only silences); `{"type": "ping"}` → `{"type": "pong"}`.
  - PC → phone: binary `b"A" + pcm24k` from the connection's `PhoneSink`.
  - While a turn from this phone runs (from `audio_start` or `/api/ask`), `conv.outputs.phone` is this connection's sink
    and `target` its `say_on`; on the Bus's `turn_done` for that turn, or when the socket closes, `target` goes back to
    `"pc"` and `phone` to `None`; a socket closing while the mic is open ends the turn with `talk("stop")` and an empty
    result is dropped quietly.

- [ ] **Step 1: Write the failing tests**
  - `test_a_phone_voice_turn_reaches_the_listener_and_the_reply_comes_back` — fake Listener/Speech: audio_start, 0.5 s
    of frames, audio_end → the listener got 10 chunks of 1,600 bytes; a reply spoken during the turn arrives as `b"A"`
    frames; target back to `pc` after `turn_done`.
  - `test_say_on_pc_keeps_the_reply_on_the_pc` — `say_on pc`: no `b"A"` frames, the PC fake played.
  - `test_a_phone_that_drops_mid_turn_leaves_nothing_hanging` — close the socket after audio_start: the listener is
    stopped, outputs back to `pc`, no task left pending (Review Focus 5).
- [ ] **Step 2:** run → fail. **Step 3:** implement. **Step 4:** pass + ruff. **Step 5:** commit (if asked).

### Task 6: Files, screen and quick buttons

**Files:**
- Create: `jarvis/ipc/phone_files.py` (routes added to `PhoneServer.app()` by a `routes(server) -> list` function)
- Modify: `jarvis/hands/screen.py` (`phone_picture`), `jarvis/actions/file_edit.py` (`files.receive` Spec)
- Test: `tests/test_phone.py`

**Interfaces:**
- Produces:
  - `phone_files.folders() -> dict[str, Path]` — `phone.file_folders` names → `home()/name` that exist.
  - `phone_files.resolve(folder: str, relative: str) -> Path` — `PermissionError` unless the real path is inside the
    folder's real path, not hidden (no part starting with "."), not under `paths.home()`.
  - Routes: `GET /files` → `{"folders": [...]}`; `GET /files/{folder}?path=` → rows `{name, dir, size, modified}`;
    `GET /files/{folder}/download?path=` → `web.FileResponse` (ranges built in); `POST /files/upload` (multipart, at most
    200 MB) → saved to `paths.folder("cache")/"uploads"/<random>` then
    `gate.submit(Action("files.receive", {"temp": str, "name": str}, origin))`.
  - `files.receive` (risk `change`): moves the temp file to `~/Downloads/From phone/<name>` (a free name, `_free` in
    file_edit.py), undo moves it back to the cache; example `{"temp": "", "name": ""}` stops at "nothing to receive".
  - `hands.screen.phone_picture(width: int = 1080) -> bytes` — the focused monitor via `grim -t jpeg -q 70`, scaled to
    `width`, read from a file in `paths.runtime_dir()` that is deleted after.
  - Routes: `POST /api/screen_unlock` `{nonce, at, signature}` → `verify_approval(device, "screen", "see the screen",
    …)` → this device may look for 10 minutes; `GET /screen` → JPEG, 403 without the unlock, 409 with the title when
    `screen.private_window(screen.screen_windows()[1])` finds a private window; the first picture of an unlock publishes
    `phone_viewing` on the Bus and shows `notify-send "Jarvis" "Your phone is viewing the screen"`.
  - Quick buttons: already in `/api/hello` (Task 4); each is run as `handlers[command](args, origin)`.

- [ ] **Step 1: Write the failing tests** (fake home under `tmp_path`)
  - `test_files_are_listed_and_downloaded_only_inside_the_chosen_folders`.
  - `test_paths_that_escape_the_folders_are_refused` — `..`, `/etc/passwd`, a symlink to `/etc`, `.ssh`, a path into
    `JARVIS_HOME` → 403 (Review Focus 3).
  - `test_an_upload_lands_in_from_phone_through_the_gate` — spy on `gate.submit`: one `files.receive` with origin
    `remote:<id>`; the file is in `Downloads/From phone/`; undo moves it out.
  - `test_the_screen_needs_the_fingerprint_once_and_never_shows_a_private_window` — 403 before unlock; 200 JPEG after;
    409 naming the window when a fake private window is shown; one `phone_viewing` event for two pictures.
- [ ] **Step 2:** run → fail. **Step 3:** implement. **Step 4:** pass + ruff. **Step 5:** commit (if asked).

### Task 7: Alerts with the app closed, phone access words, daemon wiring

**Files:**
- Modify: `jarvis/actions/notes.py` (`send_push(text: str, title: str) -> None`, used by `_push` too),
  `jarvis/core/tasks.py` (`ON_FINISH: list[Callable[[dict], None]]` called by `Task.finish` with `view()`),
  `jarvis/ipc/phone.py` (`alerts()` loop), `jarvis/services/controls.py` + `jarvis/brain/fastpath/control.py`
  (control words), `main.py`
- Test: `tests/test_phone.py`

**Interfaces:**
- Consumes: `PhoneServer.connected()` (Task 4), `devices.listing()` (Task 1).
- Produces:
  - `PhoneServer.alerts()` — Bus subscriber: `confirm` → "Jarvis needs your yes"; `timer` → "Reminder" (title only,
    never its text); task finished (via `tasks.ON_FINISH`) → "Task finished" / "Task failed"; `phone_pairing` → "A new
    phone is pairing". Sent with `notes.send_push(title, "Jarvis")` only when a confirmed device exists, no phone is
    connected (`connected()` empty) and `NTFY_TOPIC` is set; at most one alert per kind every 30 s.
  - Control words (PC only; a `remote:` origin is refused): "turn off phone access" / "phone access off" →
    `phone_access_off`; "turn on phone access" → `phone_access_on`. They set `phone.enabled` (config) and call
    `controls.PHONE_SWITCH["fn"](on: bool)` (set by main.py to start/stop the server). "forget my phone" →
    `phone_forget`: every device revoked (spec §6.2), said back with how many.
  - `main.py`: create `PhoneServer` after the web UI; `await phone.start()` when enabled; stop it in the single shutdown
    path before the web UI.

- [ ] **Step 1: Write the failing tests**
  - `test_alerts_are_titles_only_and_only_when_the_app_is_closed` — a `confirm` with question "Send 'secret plan' to
    Asha?": one push whose text is exactly "Jarvis needs your yes"; none while `connected()` is non-empty; none twice in
    30 s; none without a topic.
  - `test_phone_access_words_work_only_at_the_pc` — from `voice`: config off and the switch hook called with False;
    from `remote:abc`: refused, config unchanged; "forget my phone" from `voice` revokes both of two devices.
- [ ] **Step 2:** run → fail. **Step 3:** implement. **Step 4:** full `uv run pytest -q && uv run ruff check .` →
  pass. **Step 5:** commit (if asked).

### Task 8: Pairing from the PC — Devices page, commands, CLI

**Files:**
- Modify: `jarvis/ipc/devices.py` (a `DeviceCommands` mixin, mixed into `Commands` in `jarvis/ipc/commands.py` like
  `WhatsAppCommands`), `jarvis/cli.py` (`phone pair`, `phone list`, `phone revoke <id>`)
- Create: `ui/web/src/pages/Devices.vue`; Modify: `ui/web/src/App.vue` (the page in the tab bar)
- Test: `tests/test_phone.py`

**Interfaces:**
- Produces:
  - `cmd_phone_pair(args, origin) -> dict` — `{"payload": json_text, "qr": list[str], "expires_in": 120}`; payload =
    `{"v": 1, "lan", "ts", "port", "fp", "code"}`; `qr` = rows of `"1"`/`"0"` from `qrencode -t ASCII -m 0` (each module
    is two characters wide there). Refused from a `remote:` origin.
  - `cmd_devices(args, origin) -> list[dict]` (`listing()` + `"connected": bool`), `cmd_device_confirm({"id"})`,
    `cmd_device_revoke({"id"})`, `cmd_phone_access({"on"})` — all PC only.
  - `Devices.vue`: phone access switch (with "Tailscale: on / not running" from `/api/hello`-like `addresses()` in
    `cmd_devices`), "Pair a phone" draws `qr` as SVG `<rect>`s (no `v-html`), shows the check number from the
    `phone_pairing` event with Confirm / Cancel, then the device list with last seen, connected dot and Revoke. Colours
    from `theme.css` / `skins.css` tokens only; reduced motion respected.
  - CLI `python run.py phone pair`: prints the QR with `qrencode -t ANSIUTF8`, waits for `phone_pairing`, shows the
    check number, asks `y/N`, sends `device_confirm`.

- [ ] **Step 1: Write the failing tests**
  - `test_the_pair_command_gives_a_qr_and_refuses_the_phone` — fake `qrencode` output → square `qr` matrix; payload
    holds code, port and fingerprint; from `remote:abc` it raises `PermissionError`.
  - `test_devices_can_be_confirmed_and_revoked_from_the_pc`.
- [ ] **Step 2:** run → fail. **Step 3:** implement; `cd ui/web && npm run build`. **Step 4:** pass + ruff; open the
  Devices page in the built-in browser at 1280 px and 400 px wide (no console errors). **Step 5:** commit (if asked).

### Task 9: The fake phone usertest, docs and the update log

**Files:**
- Create: `usertests/phone.py`, `updates/v1/v1.28.md`
- Modify: `updates/v1/README.md`, `docs/subsystems/ui.md` §11, `docs/subsystems/safety.md` (phone answers),
  `docs/subsystems/data-and-persistence.md` (devices.json, certificate), `docs/USER-MANUAL.md`, `docs/FEATURES.md`,
  `README.md`, `docs/planning/phone-control.md` ("as built" notes where the build differs)

**Interfaces:**
- `usertests/phone.py` (4-line bootstrap, `--help`, changes nothing unless asked): connects to the running daemon's
  phone listener as a fake phone over real TLS (pinning the fingerprint from the QR payload); `--pair` (runs
  `phone_pair`, pairs, asks you to confirm on the PC), then by default: hello, a text turn ("what time is it"), a voice
  turn from a WAV in `eval/` (16 kHz), reply audio received (bytes, first-audio time), files list of Documents, one
  screenshot after a signed unlock; `--risky` also asks for a harmless risky action and approves it with a computed
  signature; timings printed (pairing, text reply, voice → first reply audio).

- [ ] **Step 1:** write `usertests/phone.py`; run `python usertests/phone.py --help`.
- [ ] **Step 2:** with the owner's OK: `phone.enabled` on, restart, `python usertests/phone.py --pair` then
  `python usertests/phone.py --risky`; record the timings.
- [ ] **Step 3:** write `v1.28.md` from the template (built, files, D163, tests, timings, known issues: the app itself is
  v1.31; Tailscale only after the owner installs it), update the status table and the docs listed.
- [ ] **Step 4:** `uv run pytest -q && uv run ruff check .`; no file over 600 lines.
- [ ] **Step 5:** Commit (if asked).
