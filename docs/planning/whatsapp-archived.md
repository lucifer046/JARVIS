# WhatsApp: community groups kept in Archived (v1.46 part 15, D315)

The owner keeps some community groups in WhatsApp's **Archived** folder and wants Jarvis to work in them there:
find them, check them, read them and reply in them, **without ever moving them out of Archived**. Asked 2026-12-16.

## What the owner asked (binding)

1. **Community groups only.** Archived is looked through for groups of a confirmed community (and a community's
   announcements group). Groups in no community ("Other groups") are **never** looked for in Archived: not by Find
   groups, not by checks. (Asking about one by name keeps working as today, through WhatsApp's search.)
2. **In the background.** The owner does nothing: no unarchiving, no opening Archived by hand. The extension opens the
   Archived folder in the WhatsApp tab itself when it needs to, and puts the page back as it found it.
3. **They stay archived.** Reading, checking, replying, reacting, polls: afterwards the group is still in Archived. If
   WhatsApp moves it out (for example when a message is sent), Jarvis puts it back at once, as part of the same command.

Reading a group's messages still opens that chat in the WhatsApp tab, as for every group (others can see blue ticks).
That is unchanged and already documented; it never unarchives the group.

## Where it stands today

| | Today | After |
|---|---|---|
| Find groups for a community | scans only the main chat list: archived groups are missing | main list, then Archived: archived ones listed and marked "archived" |
| Checks ("check my WhatsApp", every 5 min) | unread counts come from the main list: archived groups are skipped | a confirmed community group not seen in the main list is looked for in Archived |
| Real-time check (about every minute) | reads the top rows only: never sees Archived | reads the number on the Archived entry **without opening it**; when it goes up and a confirmed group is archived, a normal check runs |
| "What's new in X", reply, react, poll, mute… | works: X is found through the search, which includes archived chats | same, and X is still archived afterwards |
| Archiving a group Jarvis checks | refused ("switch it off first") | allowed for a community group; still refused for a group in no community (checks don't look there) |

## Global constraints

- AGENTS.md is binding: comments §1b, files ≤ 600 lines §2 (`content.js` is at 576: new extension code goes in a new
  `archive.js`, listed in `manifest.json`'s content_scripts before `content.js`; any new request field must be forwarded
  by `worker.js`), privacy §4 (made-up names only), safety gate §5, tests §6, update log §7, docs in step §7c.
- **Fail closed.** The Archived entry, its Back button and its list are drawn by WhatsApp. They were probed on the real
  page on 2026-12-16 (three times; the drawer covering the chips once slid in, isolating its panel and the hidden window
  are still to be confirmed): Archived opens as a DRAWER laid over the main list (the main list's header, filter chips
  and rows stay in the page underneath), so the main list is proved by hit test, never by "drawn", and archived rows are
  read only inside the drawer's panel. **The drawer's header (its h2 "Archived") and Back button are ALWAYS in the page,
  also while the folder is closed** (third probe): "the folder is open" is a hit test too (the h2 on top,
  `archivedShown`), never "its header is in the page"; a header that isn't shown is ignored everywhere. Opening waits
  (about 3 s) until the heading is on top, the drawer's panel holds rows and no filter chip is on top; closing until the
  heading is no longer on top and the main list is proven. A proven main list whose rows can't be read while chat rows
  are drawn refuses with its reason (never a silent "nothing new"). When a part is missing the
  command says so clearly ("I couldn't find WhatsApp's Archived folder") and does nothing else; it never guesses, clicks
  only the entry and (to undo an open) Back or Escape, never counts a person as a group. The main list is PROVED (no Archived
  header on top, a filter chip hit-tested as uncovered, search box empty), never assumed from missing Archived parts; a failure to put a moved group back is said
  for a send and logged for other commands.
- **The group guard is unchanged** (R12, I3): every chat opened is still checked to be the confirmed group, twins refused.
- **The boundary is unchanged:** only confirmed groups are read or sent to. Archived rows that aren't confirmed are never
  reported, read or named in logs.
- **Leave the page as found.** After looking in Archived the main list is shown again, scrolled back to where it was. If
  the owner had Archived open before, it stays open. A hidden window that draws no frames (F130) reads only what is drawn
  and says `partial`, as the main scan does.
- Re-archiving a group WhatsApp moved out is restoring the owner's own state, not a new action: it needs no extra gate
  question, but it is logged and, if it fails, said ("WhatsApp moved Tech Wing out of Archived and I couldn't put it
  back").

## Tasks

### Task 1: the probe (structure only, no names)
`python usertests/whatsapp_more.py --probe-archived` (`usertests/whatsapp.py` is at 600 lines) asks the extension to
describe, without any chat name or message text: the Archived entry (found or not, which selector matched, whether it
shows an unread number), the Archived view after opening it (its list and Back button found, how many rows, how many
carry a community label, how many show an unread number), whether the search finds the first archived row's chat
(true/false, the name never leaves the extension), and that the page was put back. Opening Archived changes nothing in
WhatsApp. The probe's findings go in `selectors.js` and whatsapp.md §6 when the owner runs it.

### Task 2: reading Archived (`archive.js`)
`openArchived()`, `closeArchived()`, `inArchived()` (is the Archived view showing now), `withArchived(fn)` (open, run,
put back), `scanArchived()` (every archived row, like `scanChats()`), `archivedUnread()` (the number on the Archived
entry, read without opening it; 0 when it shows none; null when the entry isn't there).

### Task 3: Find groups includes archived community groups
`listGroups(community)` and `listCommunities()` scan the main list, then Archived. A group found only in Archived is
returned with `archived: true`. Rows in Archived count only when they carry a community label (or are the community's
announcements group). `listChats()` (Other groups) is unchanged. The web chooser marks an archived group; a confirmed
group keeps its `archived` flag (`community.py`), shown on its tile in the Groups card.

### Task 4: checks see archived community groups
- `unread(allowed)`: after the main scan, the confirmed **community** groups not seen there are looked for in Archived;
  their counts are returned with `archived: true`. Groups in no community are never looked for there. The daemon also
  drops any archived result that isn't a confirmed community group (two checks, one in each place).
- `fresh(allowed)` (real-time) also returns `archived_unread` from `archivedUnread()`, without opening anything. The
  daemon keeps the last value; when it goes **up** and at least one confirmed group is marked archived, it runs a normal
  check (only when `realtime_due`). A number that stays the same (someone else's archived chat left unread) never
  triggers again.
- The archived flags of confirmed groups are refreshed from each full check's results.

### Task 5: replies and every other command leave the group archived
Before a command opens a confirmed group, the extension notes whether it is archived (the daemon passes the flag; the
extension may confirm it). After the command, `leaveAsFound` also checks that an archived group is still archived (its
row isn't in the main list); if WhatsApp moved it out, it is archived again through the row menu (the part 10
housekeeping code), and the result says `rearchived: true`, or why it couldn't be. Covers send, reply, react, poll,
members, media, read, mark read.

### Task 6: the archive rule
`actions/whatsapp_chat.py` `_may_archive`: a community group in any mode may be archived; a group in no community in
read, draft or auto mode is still refused, with the reason in the owner's words ("Switch X off first: I don't check
archived groups outside a community").

### Task 7: tests, usertest, docs, review
- Fake page (`tests/whatsapp_page/fake.html`): an Archived entry with an unread number, an Archived view with a Back
  button, archived community groups and one archived group in no community, and a knob that makes a send move the chat
  out of Archived. Tests: Find groups lists the archived community group marked archived and never the standalone one;
  a check returns the archived group's count and not the standalone one; the real-time check reports the number without
  opening Archived; a send to an archived group leaves it archived (also when the send moved it out); the page is put
  back (main list, scroll; Archived left open if it was open); a missing Archived entry fails closed with its message.
  Daemon tests: the real-time trigger fires on a rise only; archived results outside the community groups are dropped;
  the archive rule. New page tests in a new file if `tests/test_whatsapp_chats_page.py` would pass 600.
- Usertest: `--probe-archived` (Task 1) in `usertests/whatsapp_more.py`.
- D315 in `docs/overview/decisions.md`; `updates/v1/v1.46.md` gets "Part 15: archived community groups"; status doc;
  README, USER-MANUAL (WhatsApp part and §18 if a troubleshooting line is learnt), FEATURES, CHANGELOG [Unreleased],
  whatsapp.md (§6 selectors marked unchecked), the website's Features card if it describes what is checked. Extension
  version bumped.
- Checks: `uv run pytest -q`, `uv run ruff check .`, `python privacy_check.py --all`, `npm run build` in `ui/web`.

## Checks only the owner can do (real page)
1. Reload the extension (`python usertests/whatsapp.py --test-reload`), then run `--probe-archived` with WhatsApp open.
2. Find groups for a community that has an archived group: it is listed, marked archived.
3. "Check my WhatsApp" with a new message in an archived group: it is read, and the group is still archived.
4. Reply in an archived group (from the draft offer): the reply is sent, the group is still archived.

## Not in this part
- Groups in no community kept in Archived (the owner's choice).
- Changing WhatsApp's own "Keep chats archived" setting (it decides whether a new message from someone else moves a
  chat out of Archived; the owner keeps it on).
