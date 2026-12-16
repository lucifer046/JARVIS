"""The extension's chats.js on the fake WhatsApp page (v1.46 part 2, D312, R12): list_chats through WhatsApp's own
Groups filter, and the group-only guard in openChat() (one row with the name, and the opened chat is a group).

Uses tests/test_whatsapp_page.py's headless Chrome and fake page (tests/whatsapp_page/fake.html); skipped where Chrome
isn't installed. Made-up names only.
"""

import json

import pytest

from tests.test_whatsapp_page import ALLOWED, CHROME, run_page

pytestmark = pytest.mark.skipif(CHROME is None, reason="Chrome isn't installed")

# v1.46 (D312): a second community's group and a standalone group are inside too
MORE = {**ALLOWED, "communities": ["Demo Council", "Core Team"],
        "groups": ["Events Team", "Tech Wing", "Design Team", "Study Circle"]}

FILTER_ON = """Array.from(document.querySelectorAll("[data-testid='filter-button'] button"))
  .filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.textContent)"""


def test_list_chats_returns_standalone_groups_only(tmp_path):
    """list_chats lists groups through WhatsApp's own Groups filter: never a person (Family), never a community's
    group (they carry its label), never a community's announcements group (named like the community). The filter
    that was on before (All) is put back."""
    async def steps(page):
        listed = await page.result("list_chats")
        assert listed["chats"] == [{"name": "Study Circle", "kind": "group"}], listed
        assert listed["scanned"] == 5  # only the groups were drawn while it looked
        assert await page.evaluate(FILTER_ON) == ["All"] and await page.evaluate("fakeFilter") == "All"
        assert await page.evaluate("openName") == ""  # it opens nothing

    run_page(tmp_path, steps)


def test_list_chats_puts_back_the_owners_filter_even_when_it_fails(tmp_path):
    """The owner's own filter (here Unread) is on again afterwards, also when the scan fails; with no Groups filter
    on the page it refuses instead of listing every chat (people would be in it)."""
    async def steps(page):
        unread = "document.querySelectorAll(\"[data-testid='filter-button'] button\")[1]"
        await page.evaluate(f"click({unread}); true")
        assert (await page.result("list_chats"))["chats"] == [{"name": "Study Circle", "kind": "group"}]
        assert await page.evaluate(FILTER_ON) == ["Unread"]
        await page.evaluate("window.scanChats = async () => { throw new Error('the list broke'); }; true")
        assert "the list broke" in (await page.ask("list_chats"))["error"]
        assert await page.evaluate(FILTER_ON) == ["Unread"]
        await page.evaluate("document.querySelector('#fake-filters').remove(); true")
        answer = await page.ask("list_chats")
        assert answer.get("error") == "WhatsApp's Groups filter isn't there, so I can't list your groups", answer

    run_page(tmp_path, steps)


PERSON_EVENTS = """CHATS['Events Team'] = { kind: 'person', community: '', unread: 1, messages: [
  { id: 'P1', own: false, sender: 'Events Team', text: 'a private note', quote: 'earlier', quoteAuthor: 'You' } ] };
fakeDraw(); true"""


def test_a_person_named_like_a_group_is_never_read(tmp_path):
    """Review focus 1: a private contact named exactly like a confirmed group. The chat is opened, seen not to be a
    group, closed again, and nothing is read or sent; a chat the owner had open stays open but is not read."""
    async def steps(page):
        await page.evaluate(PERSON_EVENTS)
        for cmd in ("read", "send", "open_group"):
            answer = await page.ask(cmd, group="Events Team", text="hi", count=70)
            assert answer.get("error") == "that chat isn't a group, so I won't touch it", answer
            assert await page.evaluate("openName") == ""  # closed what it opened
        assert await page.evaluate("CHATS['Events Team'].messages.length") == 1  # nothing was sent there
        await page.evaluate("openName = 'Events Team'; fakeDraw(); true")  # the owner has it open
        answer = await page.ask("read", group="Events Team", count=70)
        assert answer.get("error") == "that chat isn't a group, so I won't touch it", answer
        assert await page.evaluate("openName") == "Events Team"

    run_page(tmp_path, steps)


def test_two_rows_with_one_confirmed_name_open_nothing(tmp_path):
    """Review focus 2: two chats in WhatsApp's list carry a confirmed name. Nothing is opened (Tech Wing's unread
    count stays), and the owner is told how to fix it."""
    async def steps(page):
        await page.evaluate("window.fakeTwins = ['Tech Wing']; CHATS['Tech Wing'].unread = 4; fakeDraw(); true")
        for cmd in ("read", "send", "open_group"):
            answer = await page.ask(cmd, group="Tech Wing", text="hi", count=70)
            assert answer.get("error") == "two of your chats are called that; rename one in WhatsApp", answer
        assert await page.evaluate("openName") == "" and await page.evaluate("CHATS['Tech Wing'].unread") == 4
        assert await page.evaluate("CHATS['Tech Wing'].messages.length") == 1

    run_page(tmp_path, steps)


def test_second_community_group_is_inside(tmp_path):
    """D312: a group of a second community and a standalone group are read like the first community's."""
    async def steps(page):
        design = await page.ask("read", allowed=MORE, group="Design Team", count=70)
        assert [m["text"] for m in design["result"]["messages"]] == ["Posters are ready"], design
        study = await page.ask("read", allowed=MORE, group="Study Circle", count=70)
        assert [m["sender"] for m in study["result"]["messages"]] == ["Rahul"], study
        assert "isn't one of your chats" in (await page.ask("read", group="Design Team"))["error"]  # not in ALLOWED

    run_page(tmp_path, steps)


def test_labels_holding_the_chats_own_name_are_skipped_and_the_test_chat_is_exempt(tmp_path):
    """R12: a person called "Group Leader Ravi" is not a group because of their name, and a group called "Contact
    Desk" is not a person because of its name. The owner's test chat (their own number) is not a group and is
    still opened for the usertest's test commands."""
    async def steps(page):
        await page.evaluate("""CHATS['Group Leader Ravi'] = { kind: 'person', community: '', unread: 0, messages: [
            { id: 'G1', own: false, sender: 'Group Leader Ravi', text: 'hello' } ] };
          CHATS['Contact Desk'] = { kind: 'group', community: '', unread: 0, messages: [
            { id: 'H1', own: false, sender: 'Asha', text: 'desk open' } ] }; fakeDraw(); true""")
        both = {**ALLOWED, "groups": ["Group Leader Ravi", "Contact Desk"]}
        answer = await page.ask("read", allowed=both, group="Group Leader Ravi", count=70)
        assert answer.get("error") == "that chat isn't a group, so I won't touch it", answer
        desk = await page.ask("read", allowed=both, group="Contact Desk", count=70)
        assert [m["text"] for m in desk["result"]["messages"]] == ["desk open"], desk
        # a group whose header has no "group" label is still known by its member list, then by a sender's name
        for header in ("subtitle", "none"):
            await page.evaluate(f"window.fakeHeader = {json.dumps(header)}; true")
            assert (await page.result("read", group="Tech Wing", count=70))["messages"], header
        tested = await page.ask("read", allowed={**ALLOWED, "test": "Family"}, group="Family", count=70)
        assert [m["text"] for m in tested["result"]["messages"]] == ["Dinner?"], tested

    run_page(tmp_path, steps)


def test_a_groups_filter_that_does_not_filter_lists_nothing(tmp_path):
    """Review fix: a Groups button that turns on while the list stays as it was (people still in it) is refused, so
    no person's name can reach Jarvis; the owner's filter is put back."""
    async def steps(page):
        await page.evaluate("window.fakeFilterBroken = true; true")
        answer = await page.ask("list_chats")
        assert answer == {"error": "WhatsApp's Groups filter didn't apply, so I won't list your chats"}, answer
        assert await page.evaluate(FILTER_ON) == ["All"]

    run_page(tmp_path, steps)


def test_the_previous_chats_senders_do_not_make_a_person_a_group(tmp_path):
    """Review fix: a group's messages still drawn from the chat open before (a slow redraw) don't count as senders
    of the person's chat that was just opened."""
    async def steps(page):
        await page.result("open_group", group="Tech Wing")  # a group, its sender (Mia) on screen
        await page.evaluate("window.fakeLeftover = true; " + PERSON_EVENTS)
        answer = await page.ask("read", group="Events Team", count=70)
        assert answer.get("error") == "that chat isn't a group, so I won't touch it", answer

    run_page(tmp_path, steps)


def test_probe_send_never_works_in_a_person_chat_named_like_a_group(tmp_path):
    """Review fix: probe_send on a person's chat the owner has open, named like a confirmed group, is refused by the
    guard (it used to skip openChat when the chat was open, and went on to open a message's menu)."""
    async def steps(page):
        await page.evaluate(PERSON_EVENTS.replace("fakeDraw(); true", "CHATS['Events Team'].messages.push("
                                                  "{ id: 'P2', own: true, text: 'mine' }); openName = 'Events Team';"
                                                  " fakeDraw(); true"))
        answer = await page.ask("probe_send", group="Events Team")
        assert answer.get("error") == "that chat isn't a group, so I won't touch it", answer
        assert await page.evaluate("openName") == "Events Team"  # the owner's open chat is left as it was

    run_page(tmp_path, steps)


# ---------- reactions (v1.46 part 7, D313) ----------

REACTION_OF = "CHATS['Events Team'].messages.find((m) => m.id === 'A2').reaction || null"
SHOWN = "(document.querySelector(\"[data-id='A2'] [data-testid='msg-reactions']\") || {}).textContent || ''"


def test_react_adds_the_reaction(tmp_path):
    """The postcondition: after the click the emoji shows under the message (the message was drawn again by the
    page, so it is found again by its id). The chat the command opened is closed again."""
    async def steps(page):
        done = await page.result("react", group="Events Team", message="A2", emoji="👍")
        assert done == {"id": "A2", "emoji": "👍", "reacted": True}, done
        assert await page.evaluate(REACTION_OF) == "👍" and await page.evaluate(SHOWN) == "👍"
        assert await page.evaluate("openName") == ""  # left as found (F237)
        # a heart is written with or without its variation selector: the same emoji
        again = await page.result("react", group="Events Team", message="A2", emoji="❤")
        assert again["reacted"] and await page.evaluate(REACTION_OF) == "❤️"

    run_page(tmp_path, steps)


def test_react_refuses_an_emoji_not_in_the_list(tmp_path):
    """Only the short list: a fire, an empty emoji and a word are refused here, the second boundary, before any
    chat is opened."""
    async def steps(page):
        for emoji in ("🔥", "", "thumbs up"):
            answer = await page.ask("react", group="Events Team", message="A2", emoji=emoji)
            assert answer.get("error") == "that emoji isn't one I react with", answer
        assert await page.evaluate(REACTION_OF) is None and await page.evaluate("openName") == ""

    run_page(tmp_path, steps)


def test_undo_removes_the_reaction(tmp_path):
    """remove=true takes the reaction back; reacting twice never toggles it off by accident, and removing one that
    isn't there says so."""
    async def steps(page):
        await page.result("react", group="Events Team", message="A2", emoji="🙏")
        twice = await page.result("react", group="Events Team", message="A2", emoji="🙏")
        assert twice == {"id": "A2", "emoji": "🙏", "reacted": True, "already": True}, twice
        assert await page.evaluate(REACTION_OF) == "🙏"  # still there: the second try did not toggle it
        gone = await page.result("react", group="Events Team", message="A2", emoji="🙏", remove=True)
        assert gone == {"id": "A2", "emoji": "🙏", "reacted": False}, gone
        assert await page.evaluate(REACTION_OF) is None and await page.evaluate(SHOWN) == ""
        nothing = await page.ask("react", group="Events Team", message="A2", emoji="🙏", remove=True)
        assert nothing.get("error") == "I haven't reacted to that message with that emoji", nothing

    run_page(tmp_path, steps)


def test_react_says_so_when_it_cannot_find_its_parts(tmp_path):
    """R14: the real page's reaction parts are a guess. With no button, no emoji in the picker, or a click the page
    doesn't take, it says what it could not find, and nothing else is clicked."""
    async def steps(page):
        await page.evaluate("window.fakeNoReact = true; true")  # read when the chat is drawn
        answer = await page.ask("react", group="Events Team", message="A2", emoji="👍")
        assert answer.get("error") == "I couldn't find WhatsApp's reaction button", answer
        await page.evaluate("window.fakeNoReact = false; true")
        missing = await page.ask("react", group="Events Team", message="A2", emoji="✅")  # not in the fake picker
        assert missing.get("error") == "I couldn't find that emoji in WhatsApp's reaction picker", missing
        await page.evaluate("window.fakeReactBroken = true; true")
        broken = await page.ask("react", group="Events Team", message="A2", emoji="👍")
        assert broken.get("error") == "I clicked the reaction but can't see it on the message", broken
        assert await page.evaluate(REACTION_OF) is None
        gone = await page.ask("react", group="Events Team", message="Z9", emoji="👍")
        assert gone.get("error") == "I can't find the message to react to in that chat", gone

    run_page(tmp_path, steps)


def test_a_raised_count_is_a_reaction_that_shows(tmp_path):
    """Review fix: someone else already reacted 👍 (the message shows "👍"); adding mine makes it "👍 2". That is a
    change, not a false "can't see it" (the emoji alone reads the same before and after)."""
    async def steps(page):
        await page.evaluate("CHATS['Events Team'].messages.find((m) => m.id === 'A2').others = { '👍': 1 }; true")
        done = await page.result("react", group="Events Team", message="A2", emoji="👍")
        assert done == {"id": "A2", "emoji": "👍", "reacted": True}, done
        assert await page.evaluate(SHOWN) == "👍 2"
        gone = await page.result("react", group="Events Team", message="A2", emoji="👍", remove=True)
        assert gone["reacted"] is False and await page.evaluate(SHOWN) == "👍"

    run_page(tmp_path, steps)


def test_a_picker_that_does_not_mark_the_chosen_emoji_never_removes_one(tmp_path):
    """Review fix: when the picker shows no state, an add of an emoji that already shows under the message is refused
    and nothing is clicked (it may be the owner's own, and choosing it again would remove it); a new emoji is added."""
    async def steps(page):
        await page.evaluate("window.fakePickerNoState = true; "
                            "CHATS['Events Team'].messages.find((m) => m.id === 'A2').others = { '👍': 1 }; true")
        answer = await page.ask("react", group="Events Team", message="A2", emoji="👍")
        assert "you may already have reacted" in answer.get("error", ""), answer
        assert await page.evaluate(REACTION_OF) is None and await page.evaluate(SHOWN) == "👍"
        added = await page.result("react", group="Events Team", message="A2", emoji="🙏")
        assert added["reacted"] is True and await page.evaluate(REACTION_OF) == "🙏"
        gone = await page.result("react", group="Events Team", message="A2", emoji="🙏", remove=True)
        assert gone["reacted"] is False and await page.evaluate(REACTION_OF) is None

    run_page(tmp_path, steps)


def test_react_in_a_person_named_like_a_group_does_nothing(tmp_path):
    """The group-only guard of openChat() covers reactions too."""
    async def steps(page):
        await page.evaluate(PERSON_EVENTS)
        answer = await page.ask("react", group="Events Team", message="P1", emoji="👍")
        assert answer.get("error") == "that chat isn't a group, so I won't touch it", answer
        assert await page.evaluate("CHATS['Events Team'].messages[0].reaction || null") is None

    run_page(tmp_path, steps)


def test_probe_send_describes_the_reaction_button_without_picking_anything(tmp_path):
    """So the owner can confirm the guess on the real page: structure only (test id, icon words, label words,
    counts), never message text; the picker is closed again and no reaction is made."""
    async def steps(page):
        found = await page.result("probe_send", group="Events Team")
        react = found["react"]
        assert react["button"]["testId"] == "msg-react-btn" and react["opened"] is True, react
        assert react["pickerButtons"] == 6 and react["pickerStateMarked"] is True, react
        text = json.dumps(react, ensure_ascii=False)  # structure only: no label words, no message words, no names
        assert "A2" not in text and "Asha" not in text and "label" not in text and "words" not in text, react
        assert {p["glyph"] for p in react["pickerParts"]} >= {"👍", "🙏"}
        assert await page.evaluate("!document.querySelector('#react-picker')")
        assert await page.evaluate(REACTION_OF) is None

    run_page(tmp_path, steps)


# ---------- polls and members (v1.46 part 8, D313): reads only; the page's parts are a guess (R17) ----------

POLL = {"question": "Which day for the trip?", "options": [{"name": "Saturday", "votes": 12},
                                                          {"name": "Sunday", "votes": 5}]}


def add_poll(poll=POLL, chat="Tech Wing"):
    """JS that adds a poll message (made-up question) at the end of a chat and draws the page again."""
    message = {"id": "P9", "own": False, "sender": "Rekha Verma", "text": poll["question"], "poll": poll}
    return f"CHATS[{chat!r}].messages.push({json.dumps(message)}); fakeDraw(); true"


def test_poll_reads_options_and_counts(tmp_path):
    """The newest poll's question and options with their vote counts; voters' names when the card shows them. The
    chat the command opened is closed again, and nothing was clicked."""
    async def steps(page):
        await page.evaluate(add_poll())
        found = (await page.result("poll", group="Tech Wing"))["poll"]
        assert found["question"] == "Which day for the trip?" and found["id"] == "P9", found
        counted = [(o["name"], o["votes"], o["voters"]) for o in found["options"]]
        assert counted == [("Saturday", 12, []), ("Sunday", 5, [])]
        # an older poll is never taken when a newer one is there; voters' names come along when shown
        newer = {"question": "Lunch?", "options": [{"name": "Pizza", "votes": 2, "voters": ["Asha", "Mia"]},
                                                  {"name": "Rice", "votes": 0}]}
        await page.evaluate(add_poll(newer))
        again = (await page.result("poll", group="Tech Wing"))["poll"]
        assert again["question"] == "Lunch?" and again["options"][0]["voters"] == ["Asha", "Mia"], again
        assert await page.evaluate("openName") == ""  # the chat is left as found

    run_page(tmp_path, steps)


def test_no_poll_says_so(tmp_path):
    """A group with no poll among its messages answers poll: null (never a guess), and a poll card whose options
    can't be read is an error, not an empty poll."""
    async def steps(page):
        assert (await page.result("poll", group="Events Team")) == {"poll": None}
        await page.evaluate(add_poll({"question": "Empty?", "options": []}))
        answer = await page.ask("poll", group="Tech Wing")
        assert answer.get("error") == "I found a poll but couldn't read its options", answer

    run_page(tmp_path, steps)


def test_poll_and_members_refuse_a_chat_outside_the_list_and_a_person_named_like_a_group(tmp_path):
    """The boundary: a group not on the list is refused before anything opens; a person named like a group is never
    read, and no info panel is opened in it."""
    async def steps(page):
        for cmd in ("poll", "members"):
            answer = await page.ask(cmd, group="Family")
            assert answer.get("error") == "that chat isn't one of your chats", answer
        await page.evaluate(PERSON_EVENTS)
        for cmd in ("poll", "members"):
            answer = await page.ask(cmd, group="Events Team")
            assert answer.get("error") == "that chat isn't a group, so I won't touch it", answer
        assert await page.evaluate("!document.querySelector('#info-panel')")

    run_page(tmp_path, steps)


def test_members_closes_the_panel(tmp_path):
    """The member names come from the group info panel (the owner's own row left out); the panel the command opened
    is closed again and the chat is left as found."""
    async def steps(page):
        found = await page.result("members", group="Events Team")
        assert found["members"] == ["Rahul Kumar", "Rahulika Rao", "Asha Singh", "Ravi Mehta", "Ravi Shah"], found
        assert "panel_left_open" not in found
        assert await page.evaluate("!document.querySelector('#info-panel')") and await page.evaluate("openName") == ""

    run_page(tmp_path, steps)


def test_members_closes_the_panel_when_it_fails_and_says_when_it_cannot(tmp_path):
    """An empty panel is an error naming the problem, and its panel is closed all the same; a close button that does
    nothing is reported; no group info button is a clear error."""
    async def steps(page):
        await page.evaluate("window.fakeNoMembers = true; true")
        answer = await page.ask("members", group="Events Team")
        assert answer.get("error") == "I couldn't read the group's members", answer
        assert await page.evaluate("!document.querySelector('#info-panel')")
        await page.evaluate("window.fakeNoMembers = false; window.fakeNoInfo = true; true")
        assert (await page.ask("members", group="Events Team")).get("error") == "I couldn't read the group's members"
        await page.evaluate("window.fakeNoInfo = false; window.fakeStuckPanel = true; true")
        stuck = await page.result("members", group="Events Team")
        assert stuck["panel_left_open"] is True and "Asha Singh" in stuck["members"], stuck

    run_page(tmp_path, steps)


def test_members_never_takes_a_drawer_or_unmarked_rows_for_the_member_list(tmp_path):
    """R17: a drawer that isn't the group info, or a panel whose rows carry no member marker ("Media, links and docs",
    "Exit group"), is an error, never a list of members; the panel the command opened is closed again."""
    async def steps(page):
        for flag in ("fakeOtherDrawer", "fakeGenericRows"):
            await page.evaluate(f"window.{flag} = true; true")
            answer = await page.ask("members", group="Events Team")
            assert answer.get("error") == "I couldn't read the group's members", (flag, answer)
            assert await page.evaluate("!document.querySelector('#info-panel')"), flag
            await page.evaluate(f"window.{flag} = false; true")

    run_page(tmp_path, steps)


def test_members_leaves_a_panel_the_owner_opened_open(tmp_path):
    """A group info panel that was already open is read but its close button is never clicked."""
    async def steps(page):
        await page.evaluate("openName = 'Events Team'; fakeDraw(); fakeInfoPanel(); window.fakeCloses = 0; true")
        found = await page.result("members", group="Events Team")
        assert "Asha Singh" in found["members"] and "panel_left_open" not in found, found
        assert await page.evaluate("window.fakeCloses") == 0

    run_page(tmp_path, steps)


def test_probe_send_describes_the_newest_poll_and_the_info_panel_without_names(tmp_path):
    """Structure only (test ids, counts, icon words), never a question, an option or a member's name; the panel the
    probe opened is closed again."""
    async def steps(page):
        await page.evaluate(add_poll(chat="Events Team"))
        found = await page.result("probe_send", group="Events Team")
        poll, info = found["poll"], found["groupInfo"]
        assert poll["found"] is True and poll["byTestId"] is True and poll["options"] == 2, poll
        assert poll["optionParts"][0]["countPart"] is True and poll["optionParts"][0]["parsedVotes"] is True
        assert info["opened"] is True and info["memberRows"] == 6 and info["byTestId"] is True, info  # 5 and "You"
        text = json.dumps([poll, info], ensure_ascii=False)
        for secret in ("Saturday", "Which day", "Asha", "Rahul", "Ravi", "Rekha"):
            assert secret not in text, secret
        assert await page.evaluate("!document.querySelector('#info-panel')")
        no_poll = (await page.result("probe_send", group="Tech Wing"))["poll"]
        assert no_poll == {"found": False}

    run_page(tmp_path, steps)
