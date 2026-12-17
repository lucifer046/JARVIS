"""archive.js on the fake WhatsApp page, against the real page's Archived DRAWER (v1.46 part 15, D315, rounds 3-5).

The real page (three probes, 2026-12-16) opens Archived as a drawer laid over the main list (whose header, chips and
rows stay in the page underneath) and keeps the drawer's header and Back button in the page while it is closed. So
"open" is a hit test (archivedShown), the drawer's rows are read only inside its panel, the main list's only outside.
Split out of tests/test_whatsapp_archived_page.py (the 600-line limit), whose helpers it uses. Made-up names only.
"""

import pytest

from tests.test_whatsapp_archived_page import (
    ARCH,
    CHROME,
    NOT_DRAWN,
    NOT_MAIN,
    UNKNOWN,
    as_found,
    names,
    run_page,
    start,
)

pytestmark = pytest.mark.skipif(CHROME is None, reason="Chrome isn't installed")
NO_ROWS = ("WhatsApp's chat list is showing but I can't read its chats (WhatsApp may have changed its page), so I read "
           "nothing")


# ---------- fix round 3: the real page's drawer ----------

def test_with_archived_open_the_main_list_is_not_proven_although_its_chips_are_drawn(tmp_path):
    """(a) Archived is a drawer over the main list: the chips stay drawn with a size, but are covered. The proof is the
    hit test, so it fails while the drawer is open and holds again when it is closed."""
    async def steps(page):
        await start(page)
        assert await page.evaluate("onMainList()") is True
        await page.evaluate("fakeView = 'archived'; fakeDraw(); true")
        drawn = "$$(SELECTORS.chatFilter).every((chip) => chip.getClientRects().length > 0)"
        state = await page.evaluate(f"[{drawn}, onMainList(), inArchived(), archivedShown()]")
        assert state == [True, False, True, True]
        await page.evaluate("fakeView = ''; fakeDraw(); true")
        assert await page.evaluate("onMainList()") is True

    run_page(tmp_path, steps)


def test_main_rows_and_drawer_rows_are_never_mixed_up(tmp_path):
    """(b)+(d) The drawer's list may carry the chat list's own test id. The drawer's rows are read inside the drawer,
    the main list's outside it: a check reads Events Team as a main group and Quiet Club as an archived one, and never
    the other way round, whether the owner has the drawer open or not."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.fakeDrawerTestId = true; fakeView = 'archived'; fakeDraw(); true")
        names = "(rows) => rows.map((row) => rowInfo(row).name)"
        assert sorted(await page.evaluate(f"({names})(drawerRows())")) == ["Late Club", "Old Notes", "Quiet Club"]
        assert "Quiet Club" not in await page.evaluate(f"({names})(mainRows())")
        assert "Events Team" in await page.evaluate(f"({names})(mainRows())")
        scanned = await page.evaluate("scanDrawer()")
        assert sorted(c["name"] for c in scanned) == ["Late Club", "Old Notes", "Quiet Club"]
        for opened in ("archived", ""):  # the owner has the drawer open, and not
            await page.evaluate(f"fakeView = '{opened}'; fakeDraw(); true")
            found = (await page.ask("unread", allowed=ARCH))["result"]
            by = {g["group"]: g for g in found["groups"]}
            assert set(by) == {"Events Team", "Tech Wing", "Quiet Club", "Late Club"}, found
            assert by["Quiet Club"]["archived"] is True and "archived" not in by["Events Team"]
        await as_found(page)

    run_page(tmp_path, steps)


def test_a_group_in_no_community_in_the_drawer_is_never_reported(tmp_path):
    """(c) Old Notes is in the drawer and confirmed, even listed (wrongly) among the community groups: it carries no
    community label, so it is not reported by a check, by Find groups or as a community."""
    async def steps(page):
        await start(page)
        wrong = {**ARCH, "communityGroups": ARCH["communityGroups"] + ["Old Notes"]}
        found = (await page.ask("unread", allowed=wrong))["result"]
        assert "Old Notes" not in {g["group"] for g in found["groups"]}, found
        listed = await page.result("list_groups", community="Demo Council")
        assert "Old Notes" not in names(listed)
        await page.evaluate("fakeView = 'archived'; fakeDraw(); true")
        found = (await page.ask("unread", allowed=wrong))["result"]
        assert "Old Notes" not in {g["group"] for g in found["groups"]}, found

    run_page(tmp_path, steps)


def test_a_drawer_whose_panel_cannot_be_found_reads_nothing(tmp_path):
    """The Archived header is on top but no panel with rows can be isolated (here the drawer holds no rows): the view is
    not recognised: Back is tried once (here it does nothing), then nothing is read from the drawer or the main list,
    and no group in no community comes back."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.fakeHidden = ['Quiet Club', 'Old Notes', 'Late Club']; window.fakeBackStuck = true;"
                            "fakeView = 'archived'; fakeDraw(); true")
        state = await page.evaluate("[inArchived(), archivedShown(), !!archivedDrawer(), onMainList()]")
        assert state == [False, True, False, False]
        answer = await page.ask("unread", allowed=ARCH)
        assert answer["error"] == UNKNOWN, answer
        assert (await page.ask("fresh", allowed=ARCH))["result"]["groups"] == []

    run_page(tmp_path, steps)


# ---------- fix round 4 ----------

def test_a_closed_drawer_kept_in_the_page_is_never_read_as_the_main_list(tmp_path):
    """Rule 1: WhatsApp keeps the closed drawer in the page WITH its rows (here even carrying the chat list's test id),
    in its own panel or loose beside the main list. Those rows are never read as the main list's: a check, Find groups
    and Other groups read the main list, archived groups only from the opened folder, and never a group in no
    community."""
    async def steps(page):
        await start(page)
        wrong = {**ARCH, "communityGroups": ARCH["communityGroups"] + ["Old Notes"]}
        for kept in ("true", "'loose'"):
            await page.evaluate(f"window.fakeKeepDrawer = {kept}; window.fakeDrawerTestId = true; fakeDraw(); true")
            found = (await page.ask("unread", allowed=wrong))["result"]
            by = {g["group"]: g for g in found["groups"]}
            assert set(by) == {"Events Team", "Tech Wing", "Quiet Club", "Late Club"}, (kept, found)
            assert by["Quiet Club"]["archived"] is True and "archived" not in by["Events Team"]
            listed = await page.result("list_groups", community="Demo Council")
            assert "Old Notes" not in names(listed) and listed["groups"][3] == {
                "name": "Quiet Club", "announcements": False, "archived": True}, listed
            others = await page.result("list_chats")
            assert {c["name"] for c in others["chats"]} == {"Study Circle"}, others  # never Old Notes
            main = await page.evaluate("mainRows().map((row) => rowInfo(row).name)")
            assert "Events Team" in main and not {"Quiet Club", "Old Notes", "Late Club"} & set(main), main
            await as_found(page)

    run_page(tmp_path, steps)


def test_rows_that_draw_after_the_drawers_header_are_waited_for(tmp_path):
    """The header shows, the rows come 300 ms later: the folder is recognised once they are there (no false
    "couldn't find")."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.fakeRowsLate = 300; true")
        found = (await page.ask("unread", allowed=ARCH))["result"]
        assert "archived_problem" not in found and "Quiet Club" in {g["group"] for g in found["groups"]}, found
        await as_found(page)

    run_page(tmp_path, steps)


def test_a_background_scan_never_touches_the_owners_search_or_presses_a_key(tmp_path):
    """The main list can't be proved for a reason Jarvis didn't cause (the owner's search holds text, or a panel covers
    the list): the scan refuses with the reason and leaves the search text alone and presses no Escape."""
    async def steps(page):
        await start(page)
        escapes = await page.evaluate("window.escapes")
        await page.evaluate("document.querySelector('input').value = 'tech'; true")
        answer = await page.ask("unread", allowed=ARCH)
        assert answer["error"] == NOT_MAIN, answer
        assert await page.evaluate("document.querySelector('input').value") == "tech"
        await page.evaluate("document.querySelector('input').value = ''; true")
        await page.evaluate("window.fakeNoChips = true; fakeDraw(); true")
        assert (await page.ask("unread", allowed=ARCH))["error"] == NOT_DRAWN
        assert await page.evaluate("window.escapes") == escapes

    run_page(tmp_path, steps)


def test_find_community_and_the_one_group_check_report_a_folder_left_closed(tmp_path):
    """M7: the `only` path of unread says it too."""
    async def steps(page):
        await start(page)
        await page.evaluate("fakeView = 'archived'; window.fakeNoReopen = true; window.fakeArchivedOpens = 1;"
                            "fakeDraw(); true")
        found = (await page.ask("unread", allowed=ARCH, only=["Tech Wing"]))["result"]
        assert found["archived_left_closed"] is True, found

    run_page(tmp_path, steps)


# ---------- fix round 5: the header is always in the page; "open" is a hit test ----------

def test_a_closed_folder_whose_header_stays_in_the_page_does_not_hide_the_main_list(tmp_path):
    """(a) The regression on the real page: the Archived header and its Back button are in the page while the folder is
    closed (under the main list, or off the screen). A normal check still reads the main list's rows and finds its
    groups (and the archived ones from the opened folder); the real-time look reports the main list's news."""
    async def steps(page):
        await start(page)
        for closed in ("", "off"):
            await page.evaluate(f"window.fakeClosedDrawer = '{closed}'; fakeDraw(); true")
            found = (await page.ask("unread", allowed=ARCH))["result"]
            by = {g["group"]: g for g in found["groups"]}
            assert set(by) == {"Events Team", "Tech Wing", "Quiet Club", "Late Club"}, (closed, found)
            assert "archived" not in by["Events Team"] and by["Quiet Club"]["archived"] is True
            assert "archived_problem" not in found
            fresh = (await page.ask("fresh", allowed=ARCH))["result"]
            assert [g["group"] for g in fresh["groups"]] == ["Events Team"] and "view_unknown" not in fresh, fresh
            await as_found(page)
            in_page = "!!q('#fake-drawer h2') && !!q('#fake-drawer [aria-label=Back]')"
            shown = "archivedShown(), !!archivedHeader(), !!archivedBack(), onMainList()"
            state = await page.evaluate(f"[{in_page}, {shown}]")
            assert state == [True, False, False, False, True], (closed, state)

    run_page(tmp_path, steps)


def test_opening_waits_for_the_drawer_to_slide_in_and_reads_only_its_rows(tmp_path):
    """(b) After the click the drawer stays under the list for 200 ms, then slides in, and its rows draw 300 ms after
    that (carrying the chat list's test id too). The open waits for all of it; only the drawer's rows are read as
    archived."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.fakeSlideMs = 200; window.fakeRowsLate = 300; window.fakeDrawerTestId = true; true")
        found = (await page.ask("unread", allowed=ARCH))["result"]
        by = {g["group"]: g for g in found["groups"]}
        assert set(by) == {"Events Team", "Tech Wing", "Quiet Club", "Late Club"}, found
        assert "archived_problem" not in found
        assert by["Quiet Club"]["archived"] is True and by["Late Club"]["archived"] is True
        assert "archived" not in by["Events Team"] and "archived" not in by["Tech Wing"]
        await as_found(page)
        opened = await page.evaluate("openArchived().then((r) => [r, archivedShown(), drawerRows().length, chipOnTop(),"
                                     " mainRows().some((row) => rowInfo(row).name === 'Quiet Club')])")
        assert opened == [True, True, 3, False, False], opened
        await page.evaluate("closeArchived().then(() => true)")
        await as_found(page)

    run_page(tmp_path, steps)


def test_a_proven_main_list_whose_rows_cannot_be_read_refuses(tmp_path):
    """(d) Never silent: the list is proven (chips on top, empty search) and chat rows are drawn, but none of them is
    readable as the main list's (here WhatsApp draws them in a list without the chat list's test id). Checks and Find
    groups refuse with the reason instead of reporting nothing new; the real-time look reports nothing and says the view
    is unknown; Archived is not opened."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.fakeRowsElsewhere = true; fakeDraw(); true")
        assert await page.evaluate("[onMainList(), mainRows().length]") == [True, 0]
        for cmd, args in (("unread", {}), ("unread", {"only": ["Tech Wing"]}),
                          ("list_groups", {"community": "Demo Council"}), ("list_chats", {})):
            answer = await page.ask(cmd, allowed=ARCH, **args)
            assert answer.get("error") == NO_ROWS, (cmd, answer)
        fresh = (await page.ask("fresh", allowed=ARCH))["result"]
        assert fresh["groups"] == [] and fresh["view_unknown"] is True, fresh
        assert await page.evaluate("window.fakeArchivedOpens || 0") == 0

    run_page(tmp_path, steps)


def test_an_open_is_not_fooled_by_one_instant_of_the_drawer_on_top(tmp_path):
    """Sixth real probe (0.1.68, 2026-12-17): mid-slide the Archived heading hit-tested on top for one instant, and a
    wait that ended on the first true look measured a folder that wasn't open (heading not on top, chips on top). The
    open and the probe now wait for the state to hold steadily: with a 120 ms flicker at 80 ms and the slide ending at
    900 ms, the probe measures the folder fully open."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.fakeFlickerMs = 80; window.fakeSlideMs = 900; true")
        probe = await page.result("probe_archived")
        assert probe["view"]["headerShown"] is True and probe["view"]["chipOnTop"] is False, probe
        assert probe["view"]["recognised"] is True and probe["view"]["waitedMs"] >= 900, probe
        assert probe["putBack"] is True and probe["chipOnTopAfter"] is True
        await as_found(page)

    run_page(tmp_path, steps)


def test_the_probe_reports_the_folder_shown_only_while_open(tmp_path):
    """(e) probe_archived waits for the drawer as an open does (slide 200 ms, rows 300 ms later) and reports whether the
    Archived heading is on top before, while open and after (False / True / False) and that its header is in the page
    while closed."""
    async def steps(page):
        await start(page)
        await page.evaluate("window.fakeSlideMs = 200; window.fakeRowsLate = 300; true")
        probe = await page.result("probe_archived")
        shown = [probe["headerShownBefore"], probe["view"]["headerShown"], probe["headerShownAfter"]]
        assert shown == [False, True, False], probe
        assert probe["headerInDomWhenClosed"] is True and probe["headerAfterClose"] is True
        assert probe["view"]["recognised"] is True and probe["view"]["rowsInDrawer"] == 3, probe
        assert probe["view"]["chipOnTop"] is False and probe["chipOnTopAfter"] is True and probe["putBack"] is True
        assert probe["drawerIsolatedAfterClose"] is False  # the closed drawer holds no rows here
        await as_found(page)

    run_page(tmp_path, steps)
