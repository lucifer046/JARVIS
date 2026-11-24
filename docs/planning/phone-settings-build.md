# Phone Settings — Implementation Plan (v1.32 part 1)

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (native: built in this session).
> Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a Settings screen in the phone app that changes Jarvis's settings like the web UI's Settings page, plus
an Advanced list of every other setting; the safety level and WhatsApp's own-only controls need the fingerprint.

**Architecture:** the app reads `settings`, a new `settings_schema`, `brains`, `vocab` and `whatsapp` from the PC
and changes them with `set` (plain settings) or a new fingerprint-signed `POST /api/signed` (safety level and
WhatsApp mode / watching / limits, which the PC keeps for the owner alone). Native Flutter screens in the app's
own look; live updates through the `setting` events the app already receives.

**Tech Stack:** Python 3.13/3.14 + aiohttp (PC), Flutter/Dart (app), Android Keystore signing (existing Signer).

**Spec:** [phone-settings.md](phone-settings.md) (approved 2026-11-25: approach A, fingerprint for the safety
level, Advanced = every non-protected setting, Settings first as v1.32 part 1).

## Global Constraints

- `phone.*` settings and API keys are never changed from the phone; API keys are shown only as set / not set.
- WhatsApp "forget" and test sends stay PC-only.
- A signed change is valid only for the exact command and arguments signed, once (nonce), within 2 minutes.
- Python files ≤ 600 lines (aim 150–400); Dart files too; every file and function has its docstring / `///`.
- No new dependency on either side.
- Every change from the phone is logged with its origin (`remote:<id>` or `signed:<id>`).

## Review Focus

- The phone is offline or the link drops mid-change: the change fails with a note, the screen keeps the PC's
  value (no optimistic value left behind). → Task 3 test "a failed set keeps the old value".
- The fingerprint prompt is cancelled: nothing changes, the control snaps back. → Task 3 test "a cancelled
  signature changes nothing".
- A signature replayed or used for other arguments (free instead of task): refused. → Task 2 tests.
- A setting changed on the PC while the phone's screen is open: the phone shows it at once. → Task 3 test.
- Advanced gets a value of the wrong kind (text in a number): refused before sending, with a note. → Task 5.

---

### Task 1: The settings schema (PC)

**Files:** Create `jarvis/ipc/settings_schema.py`; Modify `jarvis/ipc/commands.py` (add `cmd_settings_schema`);
Test `tests/test_settings_schema.py`.

**Interfaces:** Produces `schema() -> list[dict]`: one row per setting key in `config.DEFAULTS` (dotted key,
e.g. `"stt.engine"`): `{"key", "section", "kind": "bool"|"int"|"float"|"choice"|"text"|"list", "choices"?: [..],
"min"?, "max"?, "help": str, "protected": bool}`. `cmd_settings_schema(args, origin) -> list[dict]` returns it.

- [ ] Test `test_every_setting_has_a_row_with_a_valid_kind`: the set of `key`s == every dotted key of
  `config.DEFAULTS`; each kind is one of the six; `choice` rows have ≥ 2 choices including the default value.
- [ ] Test `test_protected_rows_are_marked`: `safety.level` and every `phone.*` have `protected: True`.
- [ ] Implement: a table `ROWS = {key: (kind, help, extra)}` next to nothing else; kinds from the default's type
  unless listed (choices for `stt.engine`, `brain.model`, `brain.effort`, `brain.persona`,
  `privacy.screen_to_cloud`, `privacy.screen_agent`, `companion.character`, `companion.size`, `voice.name`,
  `stt.primary`, `log.level`); `protected` from `policy.protected`.
- [ ] Run `uv run pytest tests/test_settings_schema.py` → PASS.

### Task 2: The phone may read more and sign owner-only changes (PC)

**Files:** Modify `jarvis/ipc/phone.py` (allowlist, route `POST /api/signed`), `jarvis/actions/gate.py`
(`by_owner(origin) -> bool`), `jarvis/ipc/whatsapp_commands.py` (use `by_owner`),
`jarvis/services/conversation.py` (`set_level`: a signed origin is not asked again); Test `tests/test_phone.py`.

**Interfaces:**
- `PHONE_OK` += `settings_schema`, `vocab`, `handsfree`, `whatsapp`, `whatsapp_sent`, `whatsapp_check`.
- `SIGNED_OK = {"level", "whatsapp_mode", "whatsapp_periodic", "whatsapp_limits"}`.
- `POST /api/signed` body `{payload: str, nonce, at, signature}`; `payload` is the JSON text
  `{"command": …, "args": {…}}` the phone signed; the PC checks `devices.verify_approval(device, "signed",
  payload, nonce, at, signature)`, then runs `handlers[command](args, f"signed:{device.id}")`. Reply as `command`.
- `gate.by_owner(origin)`: `origin in LOCAL_ORIGINS or origin.startswith("signed:")`.
- App side (Task 3) signs `approvalMessage("signed", payload, nonce, at)`.

- [ ] Tests: a signed `level` free works and is not asked again; the same nonce twice → 403; a signature for
  `{"level": "task"}` with payload changed to `free` → 403; `whatsapp_mode` unsigned via `/api/whatsapp_mode`
  → 403; `set` of `phone.enabled` still 403; `set_secret` not on the allowlist.
- [ ] Implement, run `uv run pytest tests/test_phone.py tests/test_whatsapp*.py` → PASS.

### Task 3: The app's settings data, the Settings list and the gear (app)

**Files:** Create `mobile/lib/settings.dart` (`SettingsData`, `SettingsPage`), Modify `frame.dart` (gear knob in
`TopBar`, "Settings" in the menu sheet), `home.dart` (open it, feed `setting` events); Test
`mobile/test/settings_test.dart`.

**Interfaces:** `class SettingsData extends ChangeNotifier` with `Map<String, dynamic> values` (dotted keys),
`List<Map> schema`, `List voices`, `Map secrets`, `List brains`, `List<String> vocab`, `Map whatsapp`,
`Future<void> load()`, `Future<void> set(String key, Object? value)`,
`Future<void> signed(String command, Map<String, dynamic> args, String title)`, `void onEvent(Map e)`,
`String note` (the last "Saved" / error). `SettingsPage({required PcLink link, required SettingsData data})`.

- [ ] Tests (fake link): the list shows 9 sections with their one-line summaries; a `setting` event updates
  the value shown; a failed `set` keeps the old value and shows the error; a cancelled signature changes nothing.
- [ ] Implement, `flutter test test/settings_test.dart` → PASS.

### Task 4: Sections Voice, Hearing, Brain, Safety, Routines, Look, This phone (app)

**Files:** Create `mobile/lib/settings_pages.dart`; Test `mobile/test/settings_test.dart`.

- [ ] Tests: Voice tile tap sends `set voice.name M1`; Safety "Free" calls `signed("level", {"level":"free"}, …)`;
  Hearing adds a name (sends `vocab` with the full list); This phone keeps "Forget this PC".
- [ ] Implement with the existing `Seg`, `Tabs`, `Surface`, `PressButton`, `InfoChip`; ≤ 400 lines.

### Task 5: WhatsApp and Advanced (app)

**Files:** Create `mobile/lib/settings_more.dart`; Test `mobile/test/settings_test.dart`.

- [ ] Tests: a group's mode change is signed (`whatsapp_mode`); Advanced lists every schema row grouped by
  section; a protected row is read-only; a number out of range or text in a number field is refused with a note.
- [ ] Implement, `python usertests/phone_app.py` → analyze clean, all tests pass.

### Task 6: Build, install, docs

- [ ] `uv run pytest` and `uv run ruff check .` pass; `python usertests/phone_app.py --build --install` (asks the
  owner to connect the phone if it isn't).
- [ ] Docs in the same change: decisions.md (D175), phone-control.md, USER-MANUAL.md (phone Settings),
  BUILD-ORDER.md (v1.32 part 1), `updates/v1/v1.32.md`, status table in `updates/v1/README.md`.
