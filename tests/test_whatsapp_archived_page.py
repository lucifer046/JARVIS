"""The extension's archive.js on the fake WhatsApp page (v1.46 part 15, D315): community groups kept in Archived are
found, checked and worked in there, and stay archived.

Uses tests/test_whatsapp_page.py's headless Chrome and fake page (tests/whatsapp_page/fake.html: an Archived entry with
a number, the folder's view with a Back button, archived chats, and knobs); skipped where Chrome isn't installed.
The tests against the real page's drawer (its header kept in the page while closed, "open" as a hit test) are in
tests/test_whatsapp_archived_drawer.py. Made-up names only.
"""

import json

import pytest

from tests.test_whatsapp_page import ALLOWED, CHROME, run_page

pytestmark = pytest.mark.skipif(CHROME is None, reason="Chrome isn't installed")

# Quiet Club: an archived group of Demo Council (confirmed, the daemon says it is archived). Old Notes: an archived
# group in no community (confirmed too, but never looked for in Archived). Late Club: archived, a community group the
# daemon does not know to be archived yet.
ARCHIVE = """CHATS['Quiet Club'] = { kind: 'group', community: 'Demo Council', unread: 3, archived: true, messages: [
  { id: 'Q1', own: false, sender: 'Mia', text: 'Poster draft is up' } ] };
CHATS['Old Notes'] = { kind: 'group', community: '', unread: 2, archived: true, messages: [
  { id: 'N1', own: false, sender: 'Rahul', text: 'Old notes' } ] };
CHATS['Late Club'] = { kind: 'group', community: 'Demo Council', unread: 1, archived: true, messages: [
  { id: 'L1', own: false, sender: 'Mia', text: 'Hello' } ] };
fakeDraw(); true"""
GROUPS = ["Events Team", "Tech Wing", "Quiet Club", "Old Notes", "Late Club"]
ARCH = {**ALLOWED, "groups": GROUPS, "listed": GROUPS, "archived": ["Quiet Club"],
        "communityGroups": ["Events Team", "Tech Wing", "Quiet Club", "Late Club"]}
MISSING = "I couldn't find WhatsApp's Archived folder"


async def start(page):
    """The page with the archived chats drawn."""
    await page.evaluate(ARCHIVE)


async def as_found(page, view=""):
    """Is the page as the owner had it: the folder open or not, no search text, no chat open, nothing unarchived?"""
    assert await page.evaluate("fakeView") == view
    assert await page.evaluate("document.querySelector('input').value") == "" and await page.evaluate("openName") == ""
    assert await page.evaluate("['Quiet Club', 'Old Notes', 'Late Club'].every((n) => CHATS[n].archived)")


def names(answer):
    return [g["name"] for g in answer["groups"]]


# ---------- Find groups ----------

def test_find_groups_lists_archived_community_groups_marked_and_never_a_standalone_one(tmp_path):
    """Find groups looks in the main list, then in Archived: an archived group of the community comes back marked
    archived (also the one the daemon doesn't know yet); a group in no community in Archived never does."""
    async def steps(page):
        await start(page)
        found = await page.result("list_groups", community="Demo Council")
        assert names(found) == ["Events Team", "Tech Wing", "Demo Council", "Quiet Club", "Late Club"], found
        assert [g["archived"] for g in found["groups"]] == [False, False, False, True, True]
        assert found["groups"][2]["announcements"] is True  # the announcements group, named like the community
        assert "Old Notes" not in names(found)  # a group in no community is never listed from Archived
        assert await page.evaluate("fakeArchivedOpens") == 1
        await as_found(page)  # still archived, the main list is showing again

    run_page(tmp_path, steps)


def test_find_communities_sees_a_community_whose_groups_are_all_archived(tmp_path):
    """A community with every group in Archived is still found: its label is on the archived rows."""
    async def steps(page):
        await start(page)
        await page.evaluate("CHATS['Design Team'].archived = true; fakeDraw(); true")
        found = await page.result("list_communities")
        assert sorted(found["communities"]) == ["Core Team", "Demo Council"], found
        groups = await page.result("list_groups", community="Core Team")
        assert groups["groups"] == [{"name": "Design Team", "announcements": False, "archived": True}]

    run_page(tmp_path, steps)


def test_the_page_is_put_back_after_looking_in_archived(tmp_path):
    """The main list shows again, scrolled where it was; with Archived open before, it is left open and the main
    list is looked through meanwhile."""
    async def steps(page):
        await start(page)
        filler = "".join(f"CHATS['Filler {i}'] = {{kind: 'person', community: '', unread: 0, messages: []}};"
                         for i in range(40))
        await page.evaluate(filler + "fakeDraw(); true")
        scroll = "document.querySelector('#pane-side').scrollTop"
        await page.evaluate(f"{scroll} = 120; true")
        assert await page.evaluate(scroll) == 120
        await page.result("list_groups", community="Demo Council")
        assert await page.evaluate(scroll) == 120
        await as_found(page)
        # the owner has Archived open: the main list is read, and Archived is open again afterwards
        await page.evaluate(f"{scroll} = 0; fakeView = 'archived'; fakeDraw(); true")
        found = await page.result("list_groups", community="Demo Council")
        assert names(found) == ["Events Team", "Tech Wing", "Demo Council", "Quiet Club", "Late Club"], found
        await as_found(page, view="archived")
        counts = (await page.ask("unread", allowed=ARCH))["result"]
        assert {u["group"] for u in counts["groups"]} == {"Events Team", "Tech Wing", "Quiet Club", "Late Club"}
        await as_found(page, view="archived")

    run_page(tmp_path, steps)


# ---------- checks ----------

def test_a_check_counts_archived_community_groups_and_never_a_standalone_one(tmp_path):
    """unread: the confirmed community groups the main list doesn't show are read from Archived (archived: true); a
    confirmed group in no community is not looked for there, and an older daemon (no communityGroups) gets none."""
    async def steps(page):
        await start(page)
        found = (await page.ask("unread", allowed=ARCH))["result"]
        by = {g["group"]: g for g in found["groups"]}
        assert set(by) == {"Events Team", "Tech Wing", "Quiet Club", "Late Club"}, found  # never Old Notes
        assert by["Quiet Club"] == {"group": "Quiet Club", "unread": 3, "time": "10:00", "archived": True}
        assert "archived" not in by["Events Team"] and found["partial"] is False and "archived_problem" not in found
        await as_found(page)
        older = {k: v for k, v in ARCH.items() if k not in ("communityGroups", "archived")}
        plain = (await page.ask("unread", allowed=older))["result"]["groups"]
        assert {g["group"] for g in plain} == {"Events Team", "Tech Wing"}
        assert await page.evaluate("fakeArchivedOpens") == 1  # one visit, for the missing groups only

    run_page(tmp_path, steps)


def test_a_check_in_a_hidden_window_looks_only_for_groups_known_to_be_archived(tmp_path):
    """No frames (F130): only the rows drawn are read, in the main list and in Archived; a community group not yet
    flagged archived is found there too (I2); the answer says partial."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.framesPerSecond = async () => 0; true")
        found = (await page.ask("unread", allowed=ARCH))["result"]
        assert found["partial"] is True
        assert {g["group"] for g in found["groups"]} == {"Events Team", "Tech Wing", "Quiet Club", "Late Club"}, found
        await as_found(page)

    run_page(tmp_path, steps)


def test_a_missing_archived_entry_fails_closed_with_its_message(tmp_path):
    """The entry isn't on the page: opening it says so and clicks nothing; a check with a group known to be archived
    still returns the main list's groups and says why Archived was skipped; with none flagged it says nothing."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.fakeNoArchived = true; fakeDraw(); true")
        said = await page.evaluate("openArchived().then(() => 'opened', (e) => e.message)")
        assert said == MISSING and await page.evaluate("fakeView") == ""
        found = (await page.ask("unread", allowed=ARCH))["result"]
        assert {g["group"] for g in found["groups"]} == {"Events Team", "Tech Wing"}
        assert found["archived_problem"] == MISSING
        quiet = (await page.ask("unread", allowed={**ARCH, "archived": []}))["result"]
        assert "archived_problem" not in quiet
        listed = await page.result("list_groups", community="Demo Council")  # nothing archived is normal: no error
        assert names(listed) == ["Events Team", "Tech Wing", "Demo Council"]
        assert await page.evaluate("window.fakeArchivedOpens || 0") == 0

    run_page(tmp_path, steps)


def test_a_folder_that_does_not_open_is_an_error_and_the_page_is_left_alone(tmp_path):
    """The entry is there but WhatsApp doesn't open the folder: said clearly, no guess."""
    async def steps(page):
        await start(page)
        entry = 'document.querySelector("[data-testid=\\"chatlist-panel-archived-button\\"]")'
        await page.evaluate(f"{entry}.onclick = () => {{}}; true")
        answer = (await page.ask("unread", allowed=ARCH))["result"]  # the main list's groups still come back
        assert answer["archived_problem"] == "I couldn't open WhatsApp's Archived folder", answer
        assert {g["group"] for g in answer["groups"]} == {"Events Team", "Tech Wing"}
        assert await page.evaluate("fakeView") == ""

    run_page(tmp_path, steps)


def test_the_realtime_look_reads_the_archived_number_without_opening_archived(tmp_path):
    """fresh gives archived_unread (the number on the entry: here 3 archived chats with news) and opens nothing."""
    async def steps(page):
        await start(page)
        fresh = (await page.ask("fresh", allowed=ARCH))["result"]
        assert fresh["archived_unread"] == 3 and [g["group"] for g in fresh["groups"]] == ["Events Team"]
        assert await page.evaluate("window.fakeArchivedOpens || 0") == 0 and await page.evaluate("fakeView") == ""
        await page.evaluate("window.fakeArchivedBadge = 9; fakeDraw(); true")
        assert (await page.ask("fresh", allowed=ARCH))["result"]["archived_unread"] == 9
        await page.evaluate("window.fakeArchivedBadge = 0; fakeDraw(); true")
        assert (await page.ask("fresh", allowed=ARCH))["result"]["archived_unread"] == 0  # an entry with no number
        await page.evaluate("window.fakeNoArchived = true; fakeDraw(); true")
        assert (await page.ask("fresh", allowed=ARCH))["result"]["archived_unread"] is None  # no entry

    run_page(tmp_path, steps)


# ---------- commands leave an archived group archived ----------

def test_a_send_to_an_archived_group_leaves_it_archived(tmp_path):
    """The reply is sent, the chat is closed, and the group is still in Archived (the folder isn't left open)."""
    async def steps(page):
        await start(page)
        sent = (await page.ask("send", allowed=ARCH, group="Quiet Club", text="On it"))["result"]
        assert sent["status"] == "sent" and "rearchived" not in sent and "rearchive_failed" not in sent, sent
        await as_found(page)
        assert await page.evaluate("CHATS['Quiet Club'].messages.length") == 2

    run_page(tmp_path, steps)


def test_a_send_that_moves_the_group_out_of_archived_puts_it_back(tmp_path):
    """WhatsApp moves a chat out of Archived when a message is sent: the group is archived again in the same command,
    through the row's menu, and the answer says rearchived."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.fakeSendUnarchives = true; true")
        sent = (await page.ask("send", allowed=ARCH, group="Quiet Club", text="On it"))["result"]
        assert sent["status"] == "sent" and sent["rearchived"] is True, sent
        await as_found(page)
        # the same with that group the only archived chat: the entry disappears with it, and it is still put back
        await page.evaluate("['Old Notes', 'Late Club'].forEach((n) => { CHATS[n].archived = false; });"
                            "fakeDraw(); true")
        again = (await page.ask("send", allowed=ARCH, group="Quiet Club", text="Again"))["result"]
        assert again["rearchived"] is True and await page.evaluate("CHATS['Quiet Club'].archived") is True

    run_page(tmp_path, steps)


def test_a_group_that_cannot_be_put_back_is_said(tmp_path):
    """The row's menu does nothing: the send stands, and the answer says why the group couldn't be put back."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.fakeSendUnarchives = true; window.fakeMenuBroken = true; true")
        sent = (await page.ask("send", allowed=ARCH, group="Quiet Club", text="On it"))["result"]
        assert sent["status"] == "sent" and "rearchived" not in sent, sent
        assert "can't see the change" in sent["rearchive_failed"]
        assert await page.evaluate("CHATS['Quiet Club'].archived") is False and await page.evaluate("openName") == ""

    run_page(tmp_path, steps)


def test_reading_an_archived_group_keeps_it_archived_and_other_groups_cost_no_visit(tmp_path):
    """read works in Archived and leaves it there; a group in the main list never makes the extension open Archived;
    the owner's own unarchive is not undone."""
    async def steps(page):
        await start(page)
        read = (await page.ask("read", allowed=ARCH, group="Quiet Club", count=70))["result"]
        assert [m["text"] for m in read["messages"]] == ["Poster draft is up"] and "rearchive_failed" not in read
        await as_found(page)
        before = await page.evaluate("window.fakeArchivedOpens || 0")
        await page.ask("send", allowed=ARCH, group="Tech Wing", text="Hello")
        assert await page.evaluate("window.fakeArchivedOpens || 0") == before
        # housekeeping: the owner unarchives it on purpose: it stays unarchived
        done = (await page.ask("chat", allowed=ARCH, group="Quiet Club", do="unarchive"))["result"]
        assert done["done"] is True and "rearchived" not in done
        assert await page.evaluate("CHATS['Quiet Club'].archived") is False

    run_page(tmp_path, steps)


# ---------- the probe ----------

def test_the_archived_probe_describes_structure_and_names_nothing(tmp_path):
    """probe_archived: the entry, the folder's Back button and heading, row counts, and whether the search finds the
    first row; the page is put back; no chat name is in the answer."""
    async def steps(page):
        await start(page)
        probe = await page.result("probe_archived")
        assert probe["entry"] is True and probe["entryBy"] == "test id" and probe["entryNumber"] == 3
        assert probe["view"]["recognised"] and probe["view"]["back"] and probe["view"]["header"]
        assert probe["view"]["rows"] == 3
        assert probe["view"]["withCommunityLabel"] == 2 and probe["view"]["withUnread"] == 3
        assert probe["view"]["searchFindsFirst"] is True and probe["putBack"] is True
        # the chips stay DRAWN under the drawer but are covered: only a hit test proves the list
        assert probe["mainListProven"] is True and probe["view"]["mainListProven"] is False
        assert probe["view"]["chipsInView"] is True and probe["view"]["chipOnTop"] is False
        assert probe["chipOnTopBefore"] is True and probe["chipOnTopAfter"] is True
        assert probe["view"]["drawerFound"] is True and probe["view"]["rowsInDrawer"] == 3
        assert probe["view"]["rowsOutside"] == 6
        text = json.dumps(probe)
        assert not any(name in text for name in ("Quiet Club", "Old Notes", "Late Club", "Mia", "Poster"))
        await as_found(page)
        await page.evaluate("window.fakeNoArchived = true; fakeDraw(); true")
        assert (await page.result("probe_archived"))["entry"] is False

    run_page(tmp_path, steps)


# ---------- review fixes (fix round 1) ----------

NOT_DRAWN = ("WhatsApp isn't drawn now (its window may be hidden), so I can't tell which list is showing and I read "
             "nothing")
NOT_MAIN = ("WhatsApp's chat list isn't showing right now (a search, a menu or another panel is open), so I read "
            "nothing")
UNRECOGNISED = "I couldn't recognise WhatsApp's Archived folder, so I read nothing there"
UNKNOWN = ("WhatsApp's Archived folder seems to be open but I can't recognise it, so I read nothing; "
           "close it and try again")
STUCK = "I opened WhatsApp's Archived folder and couldn't close it; close it and try again"


def test_an_unrecognised_folder_is_closed_again_and_reads_nothing_from_it(tmp_path):
    """C1: the folder opens but its heading (or Back control) isn't what the extension looks for. It is closed again
    with Back (or Escape), the answer says Archived could not be read, and the main list's groups still come back:
    never a group in no community, and the page is as found."""
    async def steps(page):
        await start(page)
        # Back not recognised, heading is: the folder is known to be open, so Escape undoes it; the plan's message
        await page.evaluate("window.fakeUnrecognised = 'back'; fakeDraw(); true")
        found = (await page.ask("unread", allowed=ARCH))["result"]
        assert {g["group"] for g in found["groups"]} == {"Events Team", "Tech Wing"}, found
        assert found["archived_problem"] == MISSING, found
        await as_found(page)
        # heading not recognised: nothing says the folder is open, so NO key is pressed (a background check never closes
        # the owner's menus); it is refused and remembered, and the answer says what happened (we opened it)
        escapes = await page.evaluate("window.escapes")
        await page.evaluate("window.fakeUnrecognised = 'heading'; fakeDraw(); true")
        found = (await page.ask("unread", allowed=ARCH))["result"]
        assert {g["group"] for g in found["groups"]} == {"Events Team", "Tech Wing"}, found
        assert found["archived_problem"] == STUCK, found
        assert await page.evaluate("window.escapes") == escapes

    run_page(tmp_path, steps)


def test_a_folder_that_cannot_be_closed_is_never_read_as_the_main_list(tmp_path):
    """C1: the folder is left open and unrecognised (nothing closes it): this scan says so, and every later scan
    (unread, the real-time look, Find groups, Other groups) refuses or reports nothing instead of reading the folder's
    rows as the owner's list. No standalone archived group is ever reported."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.fakeUnrecognised = 'heading'; window.fakeBackStuck = true; fakeDraw(); true")
        first = (await page.ask("unread", allowed=ARCH))["result"]
        assert first["archived_problem"] == STUCK
        assert {g["group"] for g in first["groups"]} == {"Events Team", "Tech Wing"}
        assert await page.evaluate("fakeView") == "archived"
        again = await page.ask("unread", allowed=ARCH)
        assert again["error"] == STUCK, again
        fresh = (await page.ask("fresh", allowed=ARCH))["result"]
        assert fresh["groups"] == [] and fresh["view_unknown"] is True and fresh["archived_unread"] is None
        for cmd, args in (("list_chats", {}), ("list_groups", {"community": "Demo Council"}), ("list_communities", {})):
            assert (await page.ask(cmd, **args))["error"] == STUCK, cmd

    run_page(tmp_path, steps)


def test_a_flagged_group_the_owner_took_out_of_archived_is_not_archived_again(tmp_path):
    """I1: the daemon's flag is stale (the group is in the main list). A send does not archive it, and the answer says
    it was not archived so the daemon clears the flag."""
    async def steps(page):
        await start(page)
        await page.evaluate("CHATS['Quiet Club'].archived = false; fakeDraw(); true")
        sent = (await page.ask("send", allowed=ARCH, group="Quiet Club", text="On it"))["result"]
        assert sent["status"] == "sent" and "rearchived" not in sent and sent["archived_now"] is False, sent
        assert await page.evaluate("CHATS['Quiet Club'].archived") is False
        read = (await page.ask("read", allowed=ARCH, group="Quiet Club", count=70))["result"]
        assert "rearchived" not in read and await page.evaluate("CHATS['Quiet Club'].archived") is False

    run_page(tmp_path, steps)


def test_a_group_not_yet_flagged_is_still_put_back_in_a_hidden_window(tmp_path):
    """I2: no frames, and the daemon has no flag yet. The start state is looked at (the group is drawn in Archived), so
    a send that moves it out still ends with it archived again. Where the group is in neither drawn part, the answer
    says it could not be checked."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.framesPerSecond = async () => 0; window.fakeSendUnarchives = true; true")
        unflagged = {**ARCH, "archived": []}
        sent = (await page.ask("send", allowed=unflagged, group="Quiet Club", text="On it"))["result"]
        assert sent.get("rearchived") is True and await page.evaluate("CHATS['Quiet Club'].archived") is True, sent
        await page.evaluate("window.fakeHidden = ['Quiet Club']; fakeDraw(); true")  # in neither drawn part
        sent = (await page.ask("send", allowed=unflagged, group="Quiet Club", text="Again"))["result"]
        assert sent["archived_unchecked"] is True and "rearchived" not in sent, sent

    run_page(tmp_path, steps)


def test_a_group_the_owner_has_open_is_put_back_without_closing_their_chat(tmp_path):
    """M5: the chat is open on screen; the group is archived again and the chat is not closed by Jarvis first."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.fakeSendUnarchives = true; fakeOpen('Quiet Club'); true")
        sent = (await page.ask("send", allowed=ARCH, group="Quiet Club", text="On it"))["result"]
        assert sent.get("rearchived") is True and await page.evaluate("CHATS['Quiet Club'].archived") is True, sent

    run_page(tmp_path, steps)


def test_an_archived_row_without_a_community_label_is_not_taken_for_the_community_group(tmp_path):
    """M4: a same-named chat in Archived with no community label (a person, a standalone group) is not counted."""
    async def steps(page):
        await start(page)
        await page.evaluate("CHATS['Quiet Club'].community = ''; fakeDraw(); true")
        found = (await page.ask("unread", allowed=ARCH))["result"]
        assert "Quiet Club" not in {g["group"] for g in found["groups"]}, found

    run_page(tmp_path, steps)


def test_find_groups_hints_when_there_is_no_archived_folder(tmp_path):
    """M6: no Archived entry: the answer says so (the chooser shows a short line)."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.fakeNoArchived = true; fakeDraw(); true")
        assert (await page.result("list_groups", community="Demo Council"))["archived_missing"] is True

    run_page(tmp_path, steps)


# ---------- fix round 2: the main list is proved, not guessed ----------

def _stuck_both(page):
    """Both guessed parts of the folder miss (heading and Back not recognised) and nothing closes it."""
    return page.evaluate("window.fakeUnrecognised = 'both'; window.fakeBackStuck = true; fakeDraw(); true")


def test_a_folder_with_nothing_recognised_that_cannot_be_closed_reads_nothing(tmp_path):
    """C1 (the reviewer's case): neither heading nor Back is recognised and Escape doesn't close the folder. The scan
    says so, no group in no community comes back, and a LATER scan refuses (the folder's rows are never read as the main
    list) until the main list is proved again."""
    async def steps(page):
        await start(page)
        await _stuck_both(page)
        first = (await page.ask("unread", allowed=ARCH))["result"]
        assert first["archived_problem"] == STUCK
        assert {g["group"] for g in first["groups"]} == {"Events Team", "Tech Wing"}
        assert await page.evaluate("fakeView") == "archived" and await page.evaluate("archivedStuck") is True
        for cmd, args in (("unread", {}), ("list_chats", {}), ("list_groups", {"community": "Demo Council"}),
                          ("list_communities", {})):
            answer = await page.ask(cmd, allowed=ARCH, **args)
            assert answer["error"] == STUCK, (cmd, answer)
        fresh = (await page.ask("fresh", allowed=ARCH))["result"]
        assert fresh["groups"] == [] and fresh["view_unknown"] is True
        # the owner closes the folder: the main list is proved again and scans work
        await page.evaluate("window.fakeBackStuck = false; window.fakeUnrecognised = '';"
                            "fakeView = ''; fakeDraw(); true")
        again = (await page.ask("unread", allowed=ARCH))["result"]
        assert "Quiet Club" in {g["group"] for g in again["groups"]} and "archived_problem" not in again
        assert await page.evaluate("archivedStuck") is False

    run_page(tmp_path, steps)


def test_the_filter_chips_prove_the_main_list_on_the_normal_path(tmp_path):
    """E: with nothing archived and with archived groups, checks work; without the chips (the proof) they refuse."""
    async def steps(page):
        found = (await page.ask("unread", allowed={**ARCH, "archived": []}))["result"]  # nothing archived
        assert {g["group"] for g in found["groups"]} == {"Events Team", "Tech Wing"} and "archived_problem" not in found
        await start(page)
        found = (await page.ask("unread", allowed=ARCH))["result"]
        assert "Quiet Club" in {g["group"] for g in found["groups"]}
        await page.evaluate("window.fakeNoChips = true; fakeDraw(); true")
        assert (await page.ask("unread", allowed=ARCH))["error"] == NOT_DRAWN  # no chip has a size: no hit test can run

    run_page(tmp_path, steps)


def test_a_send_while_the_search_arrow_is_showing_still_keeps_the_group_archived(tmp_path):
    """N2: the search box is in use and draws its own back arrow. The group is found archived at the start, put back
    when the send moves it out, and its flag is not cleared."""
    async def steps(page):
        await start(page)
        await page.evaluate("document.querySelector('[data-testid=\"chat-list-search-container\"]').insertAdjacentHTML("
                            "'afterbegin', '<span data-icon=\"back\"></span>');"
                            "window.fakeSendUnarchives = true; document.querySelector('input').focus(); true")
        sent = (await page.ask("send", allowed=ARCH, group="Quiet Club", text="On it"))["result"]
        assert sent["rearchived"] is True and "archived_now" not in sent, sent
        assert await page.evaluate("CHATS['Quiet Club'].archived") is True

    run_page(tmp_path, steps)


def test_an_unknown_start_never_clears_the_flag_and_a_flagged_group_is_put_back(tmp_path):
    """D: the start state can't be told (hidden window, group in neither drawn part): no archived_now, so the daemon's
    flag stays. When the end state shows the flagged group in the main list, it is archived again."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.framesPerSecond = async () => 0; window.fakeHidden = ['Quiet Club'];"
                            "fakeDraw(); true")
        sent = (await page.ask("send", allowed=ARCH, group="Quiet Club", text="On it"))["result"]
        assert sent["archived_unchecked"] is True and "archived_now" not in sent, sent
        # unknown at the start, but the end state is plain: the group sits in the main list and the daemon says archived
        await page.evaluate("window.fakeHidden = []; CHATS['Quiet Club'].archived = false; fakeDraw(); true")
        call = f"keepArchived('send', {{group: 'Quiet Club'}}, {json.dumps(ARCH)}, '', 'unknown')"
        probe = await page.evaluate(call)
        assert probe == {"rearchived": True} and await page.evaluate("CHATS['Quiet Club'].archived") is True

    run_page(tmp_path, steps)


def test_a_folder_that_cannot_be_opened_again_is_reported(tmp_path):
    """M7: the owner had Archived open; after looking in the main list it can't be reopened. Find groups and a check
    say so."""
    async def steps(page):
        await start(page)
        await page.evaluate("fakeView = 'archived'; window.fakeNoReopen = true; fakeDraw(); true")
        found = await page.result("list_groups", community="Demo Council")
        assert found["archived_left_closed"] is True, found
        await page.evaluate("fakeView = 'archived'; window.fakeArchivedOpens = 1; fakeDraw(); true")
        checked = (await page.ask("unread", allowed=ARCH))["result"]
        assert checked["archived_left_closed"] is True, checked

    run_page(tmp_path, steps)
