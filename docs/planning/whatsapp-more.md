# WhatsApp: more chats, more actions, more control — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or
> superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Jarvis's WhatsApp assistant works across several communities and chosen standalone groups. It also learns
new actions: one message to several groups, scheduled sends, reactions, poll results, reading voice notes and
pictures, mute, pin and archive, and tracking across groups. You control all of it from the web UI, the phone and by
voice.

**Architecture:** The boundary stays what it is today: "a chat is touched only if its exact name is on your confirmed
list". It is still checked twice, by the daemon (`jarvis/whatsapp/community.py`) and by the extension (`content.js`).
Only the list grows: several communities, plus standalone groups. Every new action is a `Spec` behind the one gate,
so the safety levels (ask, task, free) treat it like `whatsapp.send` does today. New features go in new files by
feature, because `content.js` (558 lines), `whatsapp_reply.py` (599) and `services/whatsapp.py` (570) are near the
600-line limit.

**Tech stack:** Python 3.13/3.14 daemon, the Chrome extension (plain JS), Vue 3 web UI, Flutter phone app. No new
dependency.

**Spec:** this file. It records the owner's choice of 2026-12-15: options A1 and A2 together, all of B and all of C,
from the options answer in the session that fixed F445.

**Build step:** `v1.46 WhatsApp: more chats, more actions, more control` (new row in BUILD-ORDER.md). It starts once
F445 (branch `fix/whatsapp-send-all-one-ask`) is committed, because Task 5 builds on its `Gate.submit_all()`.
Decisions: **D312** (the chats model), **D313** (the new actions and their risks), **D314** (control: the phone
and per-person rules), each written into decisions.md in the task that first needs it.

## Global constraints

- AGENTS.md applies in full. In particular: 150–400 lines per file and never over 600; a docstring on every file
  and function; comments explain why; tests use a temporary `JARVIS_HOME`.
- Nothing personal in the repository. Examples use made-up names only: Demo Council, Core Team, Events Team,
  Tech Wing, Design Team, Rahul, Rekha Verma.
- Logs name a chat only by `community.label()` ("group 3"), never by name (whatsapp.md §5).
- A private one-to-one chat is never opened, read or sent to (D116 stays). Standalone **groups** only.
- Claude never acts. The sorting and composing requests stay tool-less (`orchestrator.ask_once`). Everything that
  changes WhatsApp is an `Action` submitted to the gate.
- The safety level is changed only by the owner. No new action may lower another action's risk.
- Every part ships with its docs in the same commit (AGENTS.md §7c): README, USER-MANUAL, FEATURES, CHANGELOG
  `[Unreleased]`, `mobile/CHANGELOG.md` for phone changes, SECURITY.md for anything about the boundary or what
  leaves the PC, the website's `Features.vue` and `Home.vue` cards, whatsapp.md §17 "As built".
- Each extension change bumps `manifest.json`'s version, so the extension reloads (`reload()`).
- Checks before each commit: `uv run pytest`, `uv run ruff check .`, the privacy check (never `--no-verify`); for
  phone changes `flutter analyze` and `flutter test`; for web changes `npm run build` in `ui/web`.

## Review focus

The five inputs most likely to hurt a real user that no feature test covers by default. Each line names the task
that pins it with a test.

1. **A private contact named exactly like a confirmed group** ("Events Team" as a person). The extension must refuse
   to treat it as the group: it opens the chat, sees that it isn't a group, closes it and says why. Never reads or
   sends. (Task 2: `test_a_person_named_like_a_group_is_never_read`.)
2. **Two chats with the same exact name** (in two communities, or a community group and a standalone group). Confirming
   the second one is refused with a clear message, and if WhatsApp's list holds two rows with a confirmed name,
   nothing is opened. (Task 1: `test_confirm_refuses_a_name_already_confirmed_elsewhere`; Task 2:
   `test_two_rows_with_one_confirmed_name_open_nothing`.)
3. **An old `whatsapp.toml`** with `community = "Core Team"` and its groups. It loads as one community with every
   mode kept, and the first save writes the new form. (Task 1: `test_old_single_community_file_loads_unchanged`.)
4. **A scheduled send whose moment passed while the PC was off or asleep**, or whose group was switched off, or
   whose words changed since the yes. It is not sent by itself; Jarvis asks again when you are back. (Task 6:
   `test_a_late_scheduled_send_asks_instead`, `test_a_scheduled_send_to_a_switched_off_group_is_dropped`.)
5. **One message to several groups where one is off, the announcements group, or fails half-way.** The off one is
   refused by name, the announcements one is asked about even at "free", and the result names each group
   (sent, failed, refused). (Task 5: `test_broadcast_reports_each_group`.)

---

## Part A — More chats

### Task 0: Probe how WhatsApp marks groups and people (owner-run, no code shipped to users)

Why first: standalone groups (Task 2) and the person guard (review focus 1) need a reliable "is this a group?"
signal, and the WhatsApp page can't be checked from here.

**Files:**
- Modify: `extension/jarvis-whatsapp/probe.js` (add `probeKinds()`)
- Modify: `extension/jarvis-whatsapp/content.js` (one `case "probe_kinds"`)
- Modify: `usertests/whatsapp.py` (`--probe-kinds`)

**Interfaces:**
- Produces: `probe_kinds()` returning `{rows: [{icon, has_community_label, header_words}], ...}`. It returns no
  names and no message text (the same rule as `probe()`).

- [ ] **Step 1:** Add `probeKinds()`. For each drawn chat row it reports the avatar's `data-icon` value
  (`default-group`, `default-user` …), whether a community label is present, and for the open chat the header's
  subtitle kind (a member list, "click here for group info", a "last seen" or "online" line). No names.
- [ ] **Step 2:** The owner runs `python usertests/whatsapp.py --probe-kinds` with a group and a person chat open
  in turn, and pastes the result.
- [ ] **Step 3:** Write the signals found into `selectors.js` as `SELECTORS.groupAvatar` and
  `SELECTORS.groupHeader`, and record them in whatsapp.md §6. If no row-level signal is reliable, Task 2 uses the
  header check only (open, check, close). That is slower but just as safe.
- [ ] **Step 4:** Commit: `WhatsApp probe: how a group row and header differ from a person's (v1.46 part 0)`.

### Task 1: The chats model — several communities, standalone groups, unique names (D312)

**Files:**
- Modify: `jarvis/whatsapp/community.py`
- Test: `tests/test_whatsapp.py`
- Docs: `docs/overview/decisions.md` (D312), whatsapp.md §4 and §5, SECURITY.md (the boundary paragraph)

**Interfaces:**
- Produces, in `community.py`:
  - settings keys: `communities: list[str]` (replaces `community: str`); each group is
    `{name, mode, announcements, community}`, where `community` is the community's name or `""` for a standalone group
  - `add_community(name: str) -> dict`: adds to `communities` (no groups yet); `ValueError` if no letters or digits
  - `remove_community(name: str) -> dict`: removes it **and its groups**
  - `confirm(name: str, groups: list[dict]) -> dict`: keeps its meaning for one community (modes kept, new groups
    start in `read`, gone groups dropped); raises `ValueError("<group> is already one of your chats in <other>")`
    when a group's exact name is already confirmed under another community or as standalone
  - `add_groups(groups: list[dict]) -> dict`: standalone groups (`community = ""`), the same uniqueness rule, each
    starting in `read`
  - `remove_group(name: str) -> dict`
  - unchanged signatures: `find_group`, `check_target`, `send_rule`, `set_mode`, `label`, `all_to_draft`, `find_groups`
- Removed: `set_community` (replaced by `add_community`); its two callers move to `add_community` in this task.

- [ ] **Step 1: Write the failing tests**

```python
def test_old_single_community_file_loads_unchanged(home):
    write_toml('community = "Core Team"\n[[groups]]\nname = "Events Team"\nmode = "auto"\n')
    s = community.load()
    assert s["communities"] == ["Core Team"]
    assert s["groups"][0] == {"name": "Events Team", "mode": "auto", "announcements": False, "community": "Core Team"}
    community.save(s)
    assert "communities" in read_toml() and "community =" not in read_toml().split("[[groups]]")[0]

def test_two_communities_keep_their_own_groups(home):
    community.confirm("Core Team", [{"name": "Events Team"}])
    community.add_community("Demo Council")
    community.confirm("Demo Council", [{"name": "Tech Wing"}])
    assert [g["community"] for g in community.load()["groups"]] == ["Core Team", "Demo Council"]

def test_confirm_refuses_a_name_already_confirmed_elsewhere(home):
    community.confirm("Core Team", [{"name": "Events Team"}])
    with pytest.raises(ValueError, match="already one of your chats"):
        community.add_groups([{"name": "Events Team"}])

def test_removing_a_community_takes_its_groups_out_of_the_boundary(home):
    community.confirm("Core Team", [{"name": "Events Team"}])
    community.remove_community("Core Team")
    with pytest.raises(community.Outside):
        community.check_target(community.load(), "Events Team")

def test_a_standalone_group_follows_the_same_modes_and_limits(home):
    community.add_groups([{"name": "Design Team"}])
    assert community.send_rule(community.load(), "Design Team") == "ask"  # starts in read
```

- [ ] **Step 2:** Run `uv run pytest tests/test_whatsapp.py -k "community or standalone" -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. `load()` turns an old `community = "X"` into `communities = ["X"]` and gives each old
  group `community = "X"`. `save()` writes only the new keys. `confirm()` for a community that isn't in
  `communities` yet adds it. The uniqueness check compares exact names (no folding), the same rule as the boundary.
- [ ] **Step 4:** Run the whole suite (`uv run pytest`). Every existing WhatsApp test must pass without changing what
  it asserts. Only the fixture's `community` key may become `communities`.
- [ ] **Step 5:** Write D312 (several communities and standalone groups; names unique across all chats, because the
  extension finds a chat by its name; private chats still never; alternative rejected: keys of
  (community, group) everywhere, which needs the extension to tell two same-named rows apart). Update whatsapp.md
  §4/§5 and SECURITY.md. Commit.

### Task 2: The extension and the channel for the new list, and the group-only guard

**Files:**
- Create: `extension/jarvis-whatsapp/chats.js` (`listChats()`, `isGroupChat()`, `rowsNamed()`)
- Modify: `extension/jarvis-whatsapp/content.js` (boundary uses the new `allowed`; `openChat` calls the guard;
  `case "list_chats"`), `worker.js` (`allowed = {communities, groups, test}`), `manifest.json` (loads `chats.js`;
  version bump)
- Modify: `jarvis/whatsapp/channel.py` (`send_allowed` sends `communities`; `list_groups` allowed for any name in
  `communities`; `list_chats` added to the known commands)
- Modify: `tests/whatsapp_page/fake.html` (a second community, a standalone group, a person named "Events Team",
  two rows named "Tech Wing" for one case)
- Test: `tests/test_whatsapp_page.py`, `tests/test_whatsapp_safety.py`

**Interfaces:**
- Consumes: Task 0's `SELECTORS.groupAvatar`, `SELECTORS.groupHeader`; Task 1's settings.
- Produces:
  - extension command `list_chats()` → `{chats: [{name, kind: "group"}], scanned}`: groups that are **not** in a
    community. People are left out of the list entirely, so their names never reach the daemon.
  - `openChat(name)` refuses (and closes what it opened) when the open chat isn't a group, with the message "that
    chat isn't a group, so I won't touch it". It also refuses when two rows carry the exact name: "two of your
    chats are called that; rename one in WhatsApp".

- [ ] **Step 1: Failing tests** on the fake page:
  `test_list_chats_returns_standalone_groups_only` (no person, no community group in the result),
  `test_a_person_named_like_a_group_is_never_read` (`read("Events Team")` with only the person row present raises
  and no messages come back), `test_two_rows_with_one_confirmed_name_open_nothing`,
  `test_second_community_group_is_inside` (`read` works in a group of the second community).
  In `test_whatsapp_safety.py`: `test_channel_refuses_list_groups_for_an_unknown_community`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. `content.js` only gains the `case` lines and the guard call, so it stays under 600 lines;
  the logic lives in `chats.js`.
- [ ] **Step 4:** Run `uv run pytest tests/test_whatsapp_page.py tests/test_whatsapp_safety.py -v`. Expected: PASS
  (skipped where Chrome isn't installed; run it on the owner's PC).
- [ ] **Step 5:** whatsapp.md §6 (command table), SECURITY.md (the person guard). Commit.

### Task 3: Choosing chats — web UI, IPC and voice

**Files:**
- Create: `ui/web/src/components/WhatsAppChats.vue` (the communities list with add and remove, groups under their
  community, "Add a group" from `list_chats`, standalone groups under "Other groups")
- Modify: `ui/web/src/pages/SettingsWhatsApp.vue` (uses the component in place of today's single-community card)
- Modify: `jarvis/ipc/whatsapp_commands.py`: `cmd_whatsapp_add_community`, `cmd_whatsapp_remove_community`,
  `cmd_whatsapp_chats` (standalone groups not yet confirmed), `cmd_whatsapp_add_groups`, `cmd_whatsapp_remove_group`;
  `cmd_whatsapp_confirm` takes `community`
- Modify: `mobile/lib/settings_more.dart` (groups under a heading per community; "Other groups")
- Test: `tests/test_whatsapp.py` (command tests), `mobile/test/` (one widget test for the headings)

**Interfaces:**
- Consumes: Task 1's functions; Task 2's `list_chats`.
- Produces: `cmd_whatsapp` result gains `communities: list[str]`; each group carries `community`.

- [ ] **Step 1: Failing tests:** `test_add_and_remove_community_commands`,
  `test_add_groups_command_refuses_a_duplicate_name` (returns the error, saves nothing),
  `test_removing_a_community_resends_the_allowed_list` (the channel's `send_allowed` is called).
- [ ] **Step 2:** Run. FAIL.
- [ ] **Step 3:** Implement the commands, the component and the phone headings. Removing a community asks first in
  the web UI (D262). Help text is one line at most (D293), with the detail in the manual.
- [ ] **Step 4:** `uv run pytest`, `npm run build` in `ui/web`, `flutter analyze && flutter test`. PASS.
- [ ] **Step 5:** README and USER-MANUAL (WhatsApp setup: several communities, other groups), FEATURES, CHANGELOG,
  mobile/CHANGELOG, the website's WhatsApp card. Commit.

### Task 4: Spoken and digest changes for several sources

**Files:**
- Modify: `jarvis/services/whatsapp_sort.py` (`digest`), `jarvis/whatsapp/community.py` (`not_found` says "your
  chats", not "your community's groups")
- Test: `tests/test_whatsapp_flows.py`

**Interfaces:** no new names.

- [ ] **Step 1: Failing tests:** `test_digest_covers_groups_of_two_communities_and_standalone`,
  `test_not_found_wording_for_any_chat` ("None of your chats is called …").
- [ ] **Step 2–4:** Run (FAIL), implement, run the suite (PASS).
- [ ] **Step 5:** Commit. Part A is complete here, and can be released alone.

---

## Part B — More actions

### Task 5: One message to several groups

**Files:**
- Modify: `jarvis/brain/claude/schemas.py` (op `send` takes `groups`: comma-separated words for several groups)
- Modify: `jarvis/services/whatsapp_direct.py` (`direct` builds one `whatsapp.send` per group and submits them with
  `conv.gate.submit_all`)
- Test: `tests/test_whatsapp_flows.py`

**Interfaces:**
- Consumes: `Gate.submit_all(actions, question, reason, said="") -> list[Outcome]` (F445).
- Produces: `whatsapp_direct.broadcast_targets(given: dict, settings: dict) -> tuple[list[str], list[str]]`
  (found group names, and refusals as sentences).

- [ ] **Step 1: Failing tests:** `test_broadcast_one_question_for_all_groups` (at "task": one question, which names
  every group and the text once), `test_broadcast_reports_each_group` (one off group refused by name; one send
  fails; the spoken result names sent, failed and refused groups), `test_broadcast_at_free_counts_down_once`,
  `test_broadcast_with_announcements_group_still_asks_at_free`.
- [ ] **Step 2–4:** Run (FAIL), implement, run (PASS). The announcements group's send stays `floor` with
  `countdown=None`, so `submit_all` asks for the whole batch: one question, never one per group.
- [ ] **Step 5:** The manual's "Sending in your words" part with an example ("tell Events Team and Tech Wing that we
  start at 6"). CHANGELOG. Commit.

### Task 6: Scheduled sends (D313, part 1)

**Files:**
- Create: `jarvis/services/whatsapp_later.py` (the list in `~/.jarvis/data/whatsapp-later.json`, the loop that
  sends at the time, list and cancel)
- Modify: `jarvis/actions/whatsapp.py` (`_send_risk`: a send carrying `later_id` whose id, group and text match a
  saved, approved entry is `change`; anything else stays as today)
- Modify: `jarvis/brain/claude/schemas.py` (op `send` takes `in_minutes` or `at` as `HH:MM`, the same shape as the
  timer tool; op `later` lists, op `cancel_later` cancels)
- Modify: `main.py` (starts `whatsapp_later.loop(conv)`)
- Test: `tests/test_whatsapp_later.py`

**Interfaces:**
- Produces:
  - `whatsapp_later.add(group: str, text: str, due: float, reply_to: str = "") -> dict`; the entry is
    `{id, group, text, reply_to, due, approved_at}`
  - `whatsapp_later.pending() -> list[dict]`, `whatsapp_later.cancel(which: str) -> int` (an id, or "next"/"all")
  - `async whatsapp_later.loop(conv) -> None`: checks every 20 s
  - `LATE_S = 1800`: an entry more than 30 minutes past its time is not sent; it is offered again

The rule: the yes is given once, when you schedule it. The gate's read-back says the time ("Send 'we start at 6' to
Events Team at 9:00 tomorrow?"). At the time, Jarvis sends it without asking and then says what it sent. Each
limit is checked again at send time: the group is still confirmed and not off, it is not the announcements group
(that one is asked about at the time), and the text matches the approved text exactly.

- [ ] **Step 1: Failing tests:** `test_scheduling_asks_once_with_the_time`, `test_due_entry_is_sent_without_a_question`,
  `test_a_late_scheduled_send_asks_instead`, `test_a_scheduled_send_to_a_switched_off_group_is_dropped` (and said
  so), `test_cancel_next_and_all`, `test_a_later_id_with_changed_text_is_floor_again`.
- [ ] **Step 2–4:** Run (FAIL), implement, run (PASS). The time is turned into a moment by `brain/claude/tools.py`'s `_due()`, the
  timer tool's own (the next such time, at most a week ahead).
- [ ] **Step 5:** D313 part 1 in decisions.md; safety.md (approval at scheduling time); the manual; CHANGELOG;
  SECURITY.md (a send that goes later on an earlier yes). Commit.

### Task 7: Reactions (D313, part 2)

**Files:**
- Create: `extension/jarvis-whatsapp/extras.js` (`react`, and later Tasks 8 and 10's commands)
- Create: `jarvis/actions/whatsapp_chat.py` (`whatsapp.react`; Task 10 adds the housekeeping specs)
- Modify: `content.js` (`case "react"`), `manifest.json`, `channel.py` (known command), `schemas.py` (op `react`:
  `emoji`, and which message by the user's words, found like a reply's `reply_to`),
  `jarvis/services/whatsapp_direct.py` (`react(conv, given, groups, origin)`),
  `jarvis/services/whatsapp_auto.py` (an acknowledgement the sorter marks `react` is sent as a reaction)
- Modify: `jarvis/services/whatsapp_sort.py` (`SORT_SYSTEM`: an item may carry `"react": "👍"` instead of a reply,
  for pure acknowledgements only)
- Test: `tests/test_whatsapp_page.py`, `tests/test_whatsapp_addons.py`

**Interfaces:**
- Produces: `whatsapp.react` with args `{group, message, emoji}`. Its risk follows `whatsapp.send`: `floor`, or
  `change` from the auto runner within every auto limit except length. Emojis are allowed from a short list
  (`REACTIONS = ("👍", "✅", "❤️", "😂", "🙏", "🎉")`) and nothing else. Undo removes the reaction.

- [ ] **Step 1: Failing tests:** fake page `test_react_adds_the_reaction` (postcondition: it shows);
  `test_react_refuses_an_emoji_not_in_the_list`; `test_auto_acknowledgement_goes_out_as_a_reaction`;
  `test_react_in_a_read_group_asks_first`; `test_undo_removes_the_reaction`.
- [ ] **Step 2–4:** Run (FAIL), implement, run (PASS).
- [ ] **Step 5:** Docs (manual, whatsapp.md §6 and §8, FEATURES). Commit.

### Task 8: Poll results and "who hasn't answered"

**Files:**
- Modify: `extension/jarvis-whatsapp/extras.js` (`poll(group, message)` → options and vote counts, with voters'
  names when WhatsApp shows them; `members(group)` → member names from the group info panel, then the panel closed)
- Create: `jarvis/services/whatsapp_track.py` (Task 9 adds to it)
- Modify: `schemas.py` (op `poll`: read the latest poll in a group; op `unanswered`: who hasn't voted, or who hasn't
  replied since the owner's last question)
- Test: `tests/test_whatsapp_page.py`, `tests/test_whatsapp_track.py`

**Interfaces:**
- Produces: `async whatsapp_track.poll_text(group: str) -> str` ("Saturday 12, Sunday 5; 8 haven't voted");
  `async whatsapp_track.unanswered(group: str) -> list[str]` (members minus voters, or minus senders after the
  owner's last question). Both are reads (`read` risk), so they never ask.

- [ ] **Step 1: Failing tests:** `test_poll_reads_options_and_counts` (fake page), `test_members_closes_the_panel`,
  `test_unanswered_after_my_question_lists_the_silent_members`, `test_no_poll_says_so` (never a guess).
- [ ] **Step 2–4:** Run (FAIL), implement, run (PASS).
- [ ] **Step 5:** Docs. Commit.

### Task 9: Tracking across groups — decisions log and repeated questions

**Files:**
- Modify: `jarvis/services/whatsapp_track.py` (the decisions log in `~/.jarvis/data/whatsapp-decisions.jsonl`;
  matching the same question across groups within one check)
- Modify: `jarvis/services/whatsapp_sort.py` (`SORT_SYSTEM` returns `decisions: [{what, who, when}]` per group;
  `parse_sorting` keeps them, and drops a malformed list rather than guessing)
- Modify: `jarvis/services/whatsapp.py` (after a check: `whatsapp_track.keep_decisions(...)`, then
  `whatsapp_track.same_questions(groups)`, so a draft written for one group is offered for the others. It stays
  under 600 lines by calling one function each.)
- Modify: `schemas.py` (op `decisions`: "what did we decide about the fest budget?", searched locally, never
  re-read from WhatsApp)
- Test: `tests/test_whatsapp_track.py`

**Interfaces:**
- Produces: `whatsapp_track.keep_decisions(group: str, decisions: list[dict]) -> int`;
  `whatsapp_track.find_decisions(words: str, days: int = 30) -> list[dict]`;
  `whatsapp_track.same_questions(groups: list[dict]) -> list[list[tuple[str, dict]]]`, groups of
  `(group name, item)` asking the same thing, matched by the sorter's question text with `community.key`-style
  folding and a `difflib` ratio of at least `SAME_QUESTION = 0.8`.
- A reused draft still goes through the reply loop as one draft per group. "Send all" then covers them with one
  step (F445). A reused draft is never auto-sent in a group where the original wasn't allowed.

- [ ] **Step 1: Failing tests:** `test_decisions_are_kept_and_found_by_words`, `test_malformed_decisions_are_dropped`,
  `test_same_question_in_three_groups_gets_one_draft_offered_three_times`,
  `test_reused_draft_respects_each_groups_mode`, `test_decisions_log_keeps_90_days` (older lines dropped on write).
- [ ] **Step 2–4:** Run (FAIL), implement, run (PASS).
- [ ] **Step 5:** Docs (manual, FEATURES). Commit.

### Task 10: Housekeeping — mute, pin, archive, mark read (D313, part 3)

**Files:**
- Modify: `extension/jarvis-whatsapp/extras.js` (`mute(group, hours)`, `pin(group, on)`, `archive(group, on)`,
  `mark_read(group, on)`, each through the chat row's menu, each with a postcondition)
- Modify: `jarvis/actions/whatsapp_chat.py` (four specs: risk `change`, each with an undo: unmute, unpin,
  unarchive, mark unread)
- Modify: `schemas.py` (op `chat`: `do` = mute | unmute | pin | unpin | archive | unarchive | read | unread)
- Test: `tests/test_whatsapp_page.py`, `tests/test_whatsapp_addons.py`

**Interfaces:**
- Produces: specs `whatsapp.mute`, `whatsapp.pin`, `whatsapp.archive`, `whatsapp.mark_read` with args
  `{group, on, hours?}`. They change only your own view, never what others see, so they are `change` and follow the
  level like any other `change` action.
- Rule: archiving a group that is in read, draft or auto mode is refused with "Switch Events Team off first: I can't
  check an archived group". The chat list scan doesn't see archived chats, so a silent archive would stop the
  checks.

- [ ] **Step 1: Failing tests:** fake page `test_mute_pin_archive_postconditions`;
  `test_archive_refused_while_the_group_is_checked`; `test_undo_after_mute_unmutes`;
  `test_housekeeping_outside_the_boundary_is_refused`.
- [ ] **Step 2–4:** Run (FAIL), implement, run (PASS).
- [ ] **Step 5:** Docs. Commit.

### Task 11: Reading voice notes, pictures and documents (D313, part 4)

**Files:**
- Create: `extension/jarvis-whatsapp/media.js` (`media(group, message)` → the message's blob as base64, its kind and
  type; it refuses above `MAX_MEDIA = 8 MB`)
- Create: `jarvis/services/whatsapp_media.py` (voice → text, picture or document → a short description; the results
  are added to the message's text before sorting, marked as untrusted like every message)
- Modify: `jarvis/stt/whisper.py` (`transcribe_file(data: bytes, filename: str, key: str, timeout: float = 30) -> dict`:
  sends the `.ogg` as it is; Groq accepts it, so no ffmpeg)
- Modify: `jarvis/whatsapp/community.py` (setting `read_media: bool = False`)
- Modify: `jarvis/services/whatsapp_sort.py` (`messages_text` uses the added text when present)
- Test: `tests/test_whatsapp_media.py`, `tests/test_whatsapp_page.py`

**Interfaces:**
- Produces: `async whatsapp_media.enrich(group: str, messages: list[dict]) -> list[dict]`: for each voice, image or
  document message, `{..., "media_text": "..."}`, at most `MEDIA_PER_CHECK = 5` per group per check. Pictures use
  `orchestrator.look`. A document is read as text if it is a PDF under 20 pages; otherwise it is named only.
- Rule: off by default (`read_media = false`). It is a switch in the WhatsApp settings, because voice notes go to
  Groq and pictures to Claude. Off, or with no Groq key: "a voice note (not transcribed)", never a guess.

- [ ] **Step 1: Failing tests:** `test_media_off_by_default_sends_nothing_out`, `test_voice_note_text_is_added`
  (Groq faked), `test_no_groq_key_says_not_transcribed`, `test_media_limit_per_check`, fake page
  `test_media_refuses_over_8_mb`.
- [ ] **Step 2–4:** Run (FAIL), implement, run (PASS).
- [ ] **Step 5:** SECURITY.md (what now leaves the PC, only when switched on); the manual; the website's "your data"
  card. Commit.

---

## Part C — More control

### Task 12: Per-person rules (D314, part 1)

**Files:**
- Modify: `jarvis/whatsapp/community.py`: `people: list[{name, rule}]` with
  `PEOPLE_RULES = ("ask", "draft", "skip")`, replacing `always_ask_people`. Loading migrates each old name to rule
  `ask`.
  - `ask`: always "needs you", no draft
  - `draft`: a draft is fine, but never sent by itself
  - `skip`: left out of digests (still read for context)
- Modify: `jarvis/actions/whatsapp.py` (`auto_refusal`: `ask` and `draft` both refuse auto),
  `jarvis/services/whatsapp_sort.py` (the instructions and the digest), `jarvis/ipc/whatsapp_commands.py`
  (`cmd_whatsapp_people`), the web UI's people card, the phone's limits group
- Test: `tests/test_whatsapp_modes.py`

**Interfaces:**
- Produces: `community.person_rule(settings: dict, sender: str) -> str` ("" when no rule). It matches the way
  `auto_refusal` matches today: the listed name contained in the sender, case ignored.

- [ ] **Step 1: Failing tests:** `test_old_always_ask_people_become_ask_rules`,
  `test_draft_rule_drafts_but_never_auto_sends`, `test_skip_rule_leaves_the_digest`,
  `test_person_rule_change_needs_fingerprint_from_the_phone`.
- [ ] **Step 2–4:** Run (FAIL), implement, run (PASS). `cmd_whatsapp_people` goes into `phone.py`'s `SIGNED_OK`.
- [ ] **Step 5:** Docs. Commit.

### Task 13: WhatsApp on the phone (D314, part 2)

**Files:**
- Create: `mobile/lib/whatsapp_page.dart`, reached from the PC tab:
  - **Waiting:** the reply loop's drafts. Each shows the group, who asked and the reply, with Send and Skip; Send
    needs the fingerprint at "task" and "ask".
  - **Later:** scheduled sends, each with Cancel.
  - **Chats:** what `settings_more.dart` shows today, moved here.
- Modify: `jarvis/ipc/phone.py` (read commands `whatsapp_waiting` and `whatsapp_later`; signed `whatsapp_send_draft`,
  `whatsapp_skip_draft` and `whatsapp_cancel_later`), `jarvis/services/whatsapp_reply.py` (`waiting_drafts()` and
  `send_one(conv, index, origin)`, the latter through the gate with origin "phone". The file is at 599 lines, so
  `_batch_done` and the offer text helpers first move to `whatsapp_sort.py`, or into a new `whatsapp_offer.py` if
  that is clearer.)
- Modify: the web UI (the same Waiting and Later lists on the WhatsApp page), `mobile/lib/settings_more.dart`
  (shrinks to a link)
- Test: `tests/test_phone.py`, `tests/test_whatsapp_reply.py`, `mobile/test/whatsapp_page_test.dart`

**Interfaces:**
- Consumes: Task 6's `whatsapp_later.pending()` and `cancel()`.
- Produces: `whatsapp_reply.waiting_drafts() -> list[dict]` (`{index, group, sender, question, reply}`);
  `async whatsapp_reply.send_one(conv, index: int, origin: str) -> str`.

- [ ] **Step 1: Failing tests:** `test_phone_lists_waiting_drafts`, `test_phone_send_draft_goes_through_the_gate`
  (at "task": the phone's fingerprint is the yes; at "free": a countdown), `test_phone_cancel_later`,
  `test_send_one_moves_the_reply_loop_on` (the spoken loop doesn't offer the sent draft again).
- [ ] **Step 2–4:** Run (FAIL), implement, run (PASS); `flutter analyze`, `flutter test`.
- [ ] **Step 5:** mobile/CHANGELOG, manual (phone part), README. Commit.

### Task 14: Close the step

- [ ] **Step 1:** `usertests/whatsapp.py` gains a section per new feature: `--chats`, `--broadcast-dry`, `--later`,
  `--react-test` (test chat only), `--poll`, `--media`. Each changes nothing unless asked.
- [ ] **Step 2:** `uv run pytest`, `uv run ruff check .`, `python privacy_check.py --all`; no file over 600 lines
  (`tests/test_layering.py`).
- [ ] **Step 3:** Write `updates/v1/v1.46.md` from the template (built, files, D312–D314, tests, timings for
  anything on the voice path, known issues). Add the status row in `updates/v1/README.md` and the BUILD-ORDER row.
- [ ] **Step 4:** Check §7c once more: README, USER-MANUAL, FEATURES, CHANGELOG, mobile/CHANGELOG, SECURITY.md, the
  website (Home, Features, Help), whatsapp.md §17. If the WhatsApp settings page changed a lot, film the demo
  videos again.
- [ ] **Step 5:** Commit, only when the owner asks.

---

## Order and what can ship alone

| Part | Tasks | Ships alone? | Rough size |
|---|---|---|---|
| A. More chats | 0 → 1 → 2 → 3 → 4 | yes (a release on its own) | the largest: the extension, the settings, two UIs |
| B. More actions | 5, 6, 7, 8, 9, 10, 11 | each task alone, after A | 5 is small; 6, 9 and 11 medium; 7, 8 and 10 need the extension |
| C. More control | 12, then 13 | after 6 (13 lists scheduled sends) | 12 small; 13 medium (phone page) |

Task 0 needs you once (a 2-minute probe run with WhatsApp open). Everything else can be built and tested here on the
fake page. Your live try comes at the end of each part.

## Not in this plan (on purpose)

- Private one-to-one chats (D116 stays; a separate step if you want it later).
- Creating polls and voting in them.
- A weekly report (it can be built on Task 9's log later).
