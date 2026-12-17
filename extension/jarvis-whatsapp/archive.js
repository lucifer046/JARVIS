// Jarvis for WhatsApp: community groups kept in WhatsApp's Archived folder (v1.46 part 15, D315).
//
// Loaded after selectors.js and before content.js (manifest.json), into the same page context. Everything here runs
// when a command calls it, never at load time, so content.js's helpers (scanChats, rowInfo, until, click ...) are
// there by then.
//
// What it does for the owner, who keeps some community groups in Archived and never wants them moved out:
//   - the extension opens the Archived folder in the WhatsApp tab itself, reads its rows, and puts the page back as
//     it found it (the main list showing again, scrolled where it was; Archived left open if the owner had it open);
//   - Find groups and checks look there, but ONLY for groups of a community. A group in no community is never looked
//     for in Archived (the owner's choice); the daemon passes `allowed.communityGroups` and checks the answer again;
//   - a command that POSTS in an archived group (send, react, delete, edit) leaves it archived: whether the group is in
//     Archived is looked at when the command starts (never trusted from the daemon's flag alone); if WhatsApp moved it
//     out (a sent message can do that), it is archived again through the chat row's menu (extras.js tidyChat), and the
//     answer says so. Where that can't be told (a hidden window draws only part of Archived) the answer says so too.
//   - Archived opens as a DRAWER laid over the main list (real page, 2026-12-16): the main list's header, chips and rows stay
//     in the page underneath. So "on top" is hit-tested (elementFromPoint), the drawer's rows are read only inside the
//     drawer's panel (archivedDrawer) and the main list's only outside it (mainRows); no drawer panel = fail closed.
//   - the drawer's header (its h2 "Archived" and its Back button) is ALWAYS in the page, also while the folder is
//     closed (real page, third probe). So "the folder is open" means its heading is ON TOP (archivedShown, a hit test),
//     never "its header is in the page": a header that isn't shown is ignored everywhere.
//   - the Archived view is never taken for the main list. Guessing "no heading, no Back, so it is the main list" failed
//     twice, and "the chips are drawn" failed on the real page (they stay drawn under the drawer), so the main list is
//     PROVED positively (onMainList: no Archived heading on top, a filter chip hit-tested as uncovered, the search box
//     empty). Every scan goes through inMainList, which closes a recognised Archived view the owner has open and
//     otherwise refuses with the reason and changes nothing; a proven list whose rows can't be read refuses too (never
//     a silent "nothing new"). A failed open of ours that couldn't be undone is remembered (archivedStuck) until the
//     main list is proven again.
//
// Checked on the real page 2026-12-16 (`python usertests/whatsapp_more.py --probe-archived`, three times): the entry,
// the drawer's header with its h2 and Back button (kept in the page while closed), and the drawer laid over the main
// list; selectors.js has them. FAIL CLOSED: when a part isn't found the command says "I couldn't find WhatsApp's
// Archived folder" and does nothing else; it clicks only the entry, and (to undo an open) Back or Escape, and never
// counts a person as a group.

/* global SELECTORS, ARCHIVED_ENTRY_WORDS, ARCHIVED_HEADER_WORDS, $, $$, plain, key, until, click, scanChats, rowInfo,
   inCommunity, listRow, tidyChat, framesPerSecond, openChatName, escape, typeInSearch, icons, MAX_CHATS */

const ARCHIVED_MISSING = "I couldn't find WhatsApp's Archived folder";
const ARCHIVED_UNKNOWN = "WhatsApp's Archived folder seems to be open but I can't recognise it, so I read nothing; " +
  "close it and try again";
const ARCHIVED_STUCK = "I opened WhatsApp's Archived folder and couldn't close it; close it and try again";
const ARCHIVED_UNRECOGNISED = "I couldn't recognise WhatsApp's Archived folder, so I read nothing there";
const ARCHIVED_NOT_MAIN = "WhatsApp's chat list isn't showing right now (a search, a menu or another panel is open), so I read " +
  "nothing";
const ARCHIVED_NOT_DRAWN = "WhatsApp isn't drawn now (its window may be hidden), so I can't tell which list is showing and " +
  "I read nothing";
const ARCHIVED_NO_ROWS = "WhatsApp's chat list is showing but I can't read its chats (WhatsApp may have changed its page), " +
  "so I read nothing";
const ARCHIVED_WAIT_MS = 4000;  // the list is drawn again within this after Back (or Escape)
const ARCHIVED_STEADY_MS = 400;  // a drawer state counts only once it has held this long (not one instant of its slide)
const ARCHIVED_OPEN_MS = 3000;  // the drawer slides in over the list and draws its rows within this (else: undo, fail closed)
let archivedStuck = false;  // an open of ours that wasn't recognised and couldn't be undone: said until the main list is proven
const POSTING = ["send", "react", "delete_own", "edit_own"];  // commands that may make WhatsApp move a chat out of Archived

// ---------- the Archived entry, its drawer and its Back button ----------

function sidePanel() {
  // The left panel that holds the chat list (and the Archived entry above it); the whole page when it isn't found.
  const scroller = $(SELECTORS.chatListScroller);
  return (scroller && scroller.parentElement) || document;
}

function topmost(element) {
  // Is this element what the owner sees at its centre, with nothing laid over it? Hit-tested with elementFromPoint (the
  // Archived drawer covers the main list but leaves its header and chips in the page WITH a size, and keeps its own
  // header in the page while closed, so "drawn" proves nothing). False for an element with no size or whose centre is
  // outside the window (not provable).
  if (!element) return false;
  const box = element.getBoundingClientRect();
  if (!box.width || !box.height) return false;
  const x = box.left + box.width / 2, y = box.top + box.height / 2;
  if (x < 0 || y < 0 || x >= window.innerWidth || y >= window.innerHeight) return false;
  const top = document.elementFromPoint(x, y);
  return !!top && (top === element || element.contains(top));
}

function waitFor(check, timeoutMs) {
  // Wait until check() holds STEADILY for ARCHIVED_STEADY_MS, looking every 100 ms; check()'s value, or null at the time
  // limit. Steady, not the first true look: the real drawer slides in over the list, and the sixth probe (0.1.68,
  // 2026-12-17) saw a single instant mid-slide where the heading hit-tested on top, so a wait that ended on the first
  // true look measured a folder that wasn't open. Looks are timed with Date.now(), so a hidden page that slows repeating
  // timers still needs the state to hold that long, and still ends at the time limit.
  return new Promise((resolve) => {
    const started = Date.now();
    let since = 0;
    const timer = setInterval(() => {
      const value = check();
      if (!value) since = 0;
      else if (!since) since = Date.now();
      if (value && Date.now() - since >= ARCHIVED_STEADY_MS) { clearInterval(timer); resolve(value); }
      else if (Date.now() - started >= timeoutMs) { clearInterval(timer); resolve(null); }
    }, 100);
  });
}

function archivedHeadings() {
  // Every "Archived" heading in the page, SHOWN OR NOT (WhatsApp keeps the drawer's header in the page while the folder
  // is closed). Not one inside the open chat.
  return $$(SELECTORS.archivedHeading).filter((h) => !h.closest(SELECTORS.chat) &&
    ARCHIVED_HEADER_WORDS.includes(plain(h).toLowerCase()));
}

function headerOf(heading) { return heading.closest("header") || heading; }

function archivedShown() {
  // Is the Archived folder OPEN: its heading has a size, inside the window, and is ON TOP (elementFromPoint at its
  // centre is the heading or a child). Never "its header is in the page": it is there while closed too.
  return archivedHeadings().some(topmost);
}

function archivedHeader() {
  // The SHOWN Archived folder's <header> (its <h2> says only "Archived"), or null: a header kept in the page while the
  // folder is closed is ignored.
  const heading = archivedHeadings().find(topmost);
  return heading ? headerOf(heading) : null;
}

function archivedBack() {
  // The "Back" button INSIDE the shown Archived header (the search box's own arrow, any other Back and the Back of a
  // header kept in the page while closed are never it), or null.
  const header = archivedHeader();
  if (!header) return null;
  const marked = $$(SELECTORS.archivedBack, header).map((e) => e.closest("button, [role='button']") || e)[0];
  return marked || $$("button, [role='button']", header).find((b) => icons(b).includes("ic-arrow-back")) || null;
}

function rowsIn(scope) {
  // The chat rows inside an element: the chat list's rows, and any other row that has a chat title (a drawer may draw its
  // list without the chat list's test id).
  const rows = new Set($$(SELECTORS.chatRow, scope).concat($$(SELECTORS.archivedRow, scope)));  // the drawer's own rows too
  for (const row of $$("[role='row']", scope)) if ($(SELECTORS.chatRowTitle, row)) rows.add(row);
  return Array.from(rows);
}

function drawerOf(header) {
  // The drawer panel around an Archived header: the nearest ancestor that holds chat rows, and never one that also holds
  // the main list's header or its scroller (then the rows could not be told apart: null, fail closed).
  // 1. its own panel, as the real page draws it (test id archived-drawer), when that holds rows and no main-list part
  const panel = header && header.closest(SELECTORS.archivedPanel);
  if (panel && !$(SELECTORS.mainHeader, panel) && !panel.contains($(SELECTORS.chatListScroller)) && rowsIn(panel).length) {
    return panel;
  }
  // 2. else the nearest ancestor that holds rows (a page without that test id)
  for (let element = header && header.parentElement; element && element !== document.body; element = element.parentElement) {
    if ($(SELECTORS.mainHeader, element) || element.contains($(SELECTORS.chatListScroller))) return null;
    if (rowsIn(element).length) return element;
  }
  return null;
}

function archivedDrawer() {
  // The SHOWN Archived folder's panel (drawerOf its header), or null.
  return drawerOf(archivedHeader());
}

function keptDrawers() {
  // The panels of every Archived header in the page, shown or kept there closed, that can be isolated: their rows are
  // never the main list's.
  return archivedHeadings().map((heading) => drawerOf(headerOf(heading))).filter(Boolean);
}

function mainRows() {
  // The main list's chat rows: those inside its scroller (#pane-side, where the main list scrolls), never one inside an
  // Archived drawer's panel, shown or kept closed in the page. While the folder is SHOWN and its panel can't be isolated
  // the rows could be read as the wrong list: none (rowsProblem and inMainList say why).
  if (archivedShown() && !archivedDrawer()) return [];
  const drawers = keptDrawers();
  return $$(SELECTORS.chatRow, $(SELECTORS.chatListScroller) || document)
    .filter((row) => !drawers.some((drawer) => drawer.contains(row)));
}

function rowsProblem() {
  // Why the main list's rows can't be read now, or "" (never silent): the folder is shown but its panel can't be
  // isolated, or the list is there but none of its rows is readable while chat rows ARE drawn in the page (WhatsApp
  // changed its page, or every row drawn is outside the main list): a check would otherwise report "nothing new".
  if (archivedShown() && !archivedDrawer()) return ARCHIVED_UNKNOWN;
  if (mainRows().length) return "";
  const drawers = keptDrawers();
  const drawn = rowsIn(document).filter((row) => !row.closest(SELECTORS.chat) &&
    !drawers.some((drawer) => drawer.contains(row)));
  return drawn.length ? ARCHIVED_NO_ROWS : "";
}

function drawerRows() {
  // The rows inside the shown Archived drawer ([] when the drawer isn't found).
  const drawer = archivedDrawer();
  return drawer ? rowsIn(drawer) : [];
}

function chipOnTop() {
  // Is one of the main list's filter chips on top (nothing laid over it)?
  return $$(SELECTORS.chatFilter).some(topmost);
}

function archivedEntry() {
  // The "Archived" entry above the chat list, or null (WhatsApp draws none when nothing is archived; it is not usable
  // while the folder covers it). Found by its test id first, then as a button or row whose words are only "Archived".
  if (archivedShown()) return null;
  return $(SELECTORS.archivedEntry) || $$("button, [role='button'], [role='listitem']", sidePanel())
    .find((e) => ARCHIVED_ENTRY_WORDS.test(plain(e)) && !e.closest("header")) || null;
}

function inArchived() {
  // Is the Archived folder showing AND recognised: its heading on top, its Back button, and its drawer panel found.
  return archivedShown() && !!archivedBack() && !!archivedDrawer();
}

function drawerOpen() {
  // The folder has finished opening: recognised (inArchived), and no filter chip of the main list is on top any more.
  return inArchived() && !chipOnTop();
}

function mainListState() {
  // What the owner sees: "archived" (the Archived heading is on top), "not drawn" (no filter chip has a size, or a hit
  // test can't run: no layout, elementFromPoint gives nothing), "search" (the search box holds text), "covered" (a chip
  // has something laid over it) or "main". A chip that elementFromPoint finds uncovered is the proof of the main list
  // (the Archived drawer leaves the chips drawn underneath); never "no Archived part was found".
  const box = $(SELECTORS.search);
  if (archivedShown()) return "archived";
  const chips = $$(SELECTORS.chatFilter).filter((chip) => {
    const rect = chip.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  });
  const hit = (chip) => {
    const rect = chip.getBoundingClientRect();
    return document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
  };
  if (!box || !chips.length || !chips.some((chip) => hit(chip))) return "not drawn";
  if (box.value !== "") return "search";
  return chips.some(topmost) ? "main" : "covered";
}

function onMainList() {
  // PROOF that the main list is what the owner sees (see mainListState).
  return mainListState() === "main";
}

function whyNotMain() {
  // The error for a scan that can't prove the main list: what happened, in plain words. Nothing is changed. The folder
  // is called open only while its heading is on top; our own open that couldn't be undone says so (archivedStuck) while
  // something still covers the list.
  const state = mainListState();
  if (archivedStuck && (state === "archived" || state === "covered")) return new Error(ARCHIVED_STUCK);
  if (state === "archived") return new Error(ARCHIVED_UNKNOWN);
  return new Error(state === "not drawn" ? ARCHIVED_NOT_DRAWN : ARCHIVED_NOT_MAIN);
}

async function mainListReady() {
  // For a POSTING command only (it needs the answer): make the main list positively showing: an empty search box (the
  // owner's own search is cleared, as openChat does), no focus in it. True when onMainList() is proven within a moment.
  // A scan never does this: it refuses instead of touching the owner's search.
  const box = $(SELECTORS.search);
  if (box && box.value !== "") typeInSearch("");
  if (box && document.activeElement === box) box.blur();
  const proven = !!(await until(onMainList, 2000));
  if (proven) archivedStuck = false;
  return proven;
}

function archivedUnread() {
  // The number on the Archived entry, read WITHOUT opening it: 0 when it shows none, null when there is no entry.
  const entry = archivedEntry();
  if (!entry) return null;
  const number = /(\d+)\s*$/.exec(plain(entry));
  return number ? parseInt(number[1], 10) : 0;
}

// ---------- opening it and putting the page back ----------

async function undoOpen() {
  // The folder opened but wasn't recognised: put the page back with the shown header's Back control, else Escape
  // (WhatsApp's own way back; only while the Archived heading is on top and no chat is open: it would close that chat).
  // Never any other click. True only when the main list is PROVED showing again (onMainList), never because "rows are
  // drawn" (the folder has rows too).
  const back = archivedBack();
  if (back) click(back.closest("button, [role='button']") || back);
  else if (archivedShown() && !openChatName()) escape();
  return !!(await waitFor(onMainList, ARCHIVED_WAIT_MS));
}

async function openArchived() {
  // Open the Archived folder. Returns false when it was showing already. Throws, having clicked nothing else, when the
  // entry isn't there. After the click it waits (ARCHIVED_OPEN_MS) until the drawer has slid in ON TOP (its heading on
  // top, its panel found holding rows, no main filter chip on top): its header is in the page before that, so "there"
  // is never "open". When it doesn't get there it is closed again (the plan's message), and when that fails the failure
  // is remembered (archivedStuck) and a distinct message asks the owner to close it.
  if (inArchived()) return false;
  if (!onMainList()) throw whyNotMain();
  archivedStuck = false;  // the main list is proven: an earlier failure is over
  const entry = archivedEntry();
  if (!entry) throw new Error(ARCHIVED_MISSING);
  click(entry);
  if (await waitFor(drawerOpen, ARCHIVED_OPEN_MS)) return true;
  if (!archivedShown() && onMainList()) throw new Error("I couldn't open WhatsApp's Archived folder");  // nothing changed
  if (await undoOpen()) throw new Error(ARCHIVED_MISSING);
  archivedStuck = true;
  throw new Error(ARCHIVED_STUCK);
}

async function closeArchived() {
  // Back from the Archived view to the main chat list, and wait until the folder is no longer on top AND the main list
  // is proven again (the drawer slides out: its header stays in the page).
  const back = archivedBack();
  if (!back) throw new Error(ARCHIVED_MISSING);
  click(back.closest("button, [role='button']") || back);
  const listed = await waitFor(() => !archivedShown() && onMainList(), ARCHIVED_WAIT_MS);
  if (!listed) throw new Error("I couldn't get back to WhatsApp's chat list from its Archived folder");
}

async function withArchived(work) {
  // Run work() with the Archived view showing, then put the page back: the main list, scrolled where it was. When the
  // owner had Archived open already it is left open. A page that can't be put back is an error (said clearly).
  const startedIn = inArchived();
  const scroller = $(SELECTORS.chatListScroller);
  const top = scroller ? scroller.scrollTop : 0;
  if (!startedIn) await openArchived();
  let result, failure = null;
  try {
    result = await work();
  } catch (error) {
    failure = error;
  }
  if (!startedIn) {
    try {
      await closeArchived();
      const list = $(SELECTORS.chatListScroller);
      if (list) list.scrollTop = top;  // the list is drawn again at the top: scroll back to where the owner was
    } catch (error) {
      failure = failure || error;
    }
  }
  if (failure) throw failure;
  return result;
}

async function inMainList(work) {
  // Run work() only after PROVING the main chat list is what is showing (C1) and that its rows can be read (never a
  // silent "nothing new": rowsProblem). If it isn't showing: a recognised Archived view (the owner's) is closed first and
  // opened again afterwards, scrolled where it was; anything else REFUSES with the reason (an Archived view we can't
  // recognise, a search or menu in use, a window that isn't drawn) and changes nothing: a background scan never clears
  // the owner's search or presses a key. A reopen that fails is said in the answer (archived_left_closed).
  const readable = () => {
    const why = rowsProblem();
    if (why) throw new Error(why);
    return work();
  };
  if (!inArchived()) {
    if (!onMainList()) throw whyNotMain();
    archivedStuck = false;
    return readable();
  }
  const scroller = $(SELECTORS.chatListScroller);
  const top = scroller ? scroller.scrollTop : 0;
  await closeArchived();
  let result, reopened = true;
  try {
    result = await readable();
  } finally {
    try {
      await openArchived();
      const list = $(SELECTORS.chatListScroller);
      if (list) list.scrollTop = top;
    } catch (error) {
      reopened = false;
    }
  }
  return !reopened && result && typeof result === "object" ? Object.assign(result, { archived_left_closed: true }) : result;
}

function scrollParent(row, limit) {
  // The element that scrolls a list of rows: the nearest ancestor of a row (up to `limit`) that has more to show.
  for (let element = row && row.parentElement; element && element !== limit.parentElement; element = element.parentElement) {
    if (element.scrollHeight > element.clientHeight + 4) return element;
  }
  return limit;
}

async function scanDrawer() {
  // Every row in the Archived drawer, read only INSIDE the drawer's panel (never the main list's rows beneath it): like
  // scanChats, it scrolls through the list collecting rows by name. Fail closed when the panel isn't found.
  const drawer = archivedDrawer();
  if (!drawer) throw new Error(ARCHIVED_UNRECOGNISED);
  const names = () => rowsIn(drawer).map((row) => rowInfo(row).name).join("\n");
  const chats = new Map();
  let scroller = scrollParent(rowsIn(drawer)[0], drawer);
  for (let step = 0; step < 200 && chats.size < MAX_CHATS; step++) {
    await until(() => rowsIn(drawer).length > 0, 1500);
    for (const row of rowsIn(drawer)) {
      const info = rowInfo(row);
      if (info.name && !chats.has(info.name)) chats.set(info.name, info);
    }
    scroller = scrollParent(rowsIn(drawer)[0], drawer);
    if (scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 2) break;  // the end of the list
    const drawn = names();
    scroller.scrollTop += scroller.clientHeight * 0.8;
    await until(() => names() !== drawn, 1500);  // the list drew the next rows (or it can't scroll further)
  }
  return Array.from(chats.values());
}

async function scanArchived(drawnOnly) {
  // Every row in the Archived folder, like scanChats(), each marked archived: true. drawnOnly: WhatsApp can't draw
  // (a hidden window, F130), so only the rows already drawn are read.
  const rows = await withArchived(async () => (drawnOnly ? drawerRows().map(rowInfo) : scanDrawer()));
  return rows.map((row) => ({ ...row, archived: true }));
}

// ---------- Find groups: the main list, then Archived ----------

async function scanWithArchived() {
  // The main list's chats, then the Archived folder's (when there is one). A chat found in both is the main list's.
  // [{name, communities, unread, time, archived?}] and `entry`: was there an Archived entry to look in.
  return inMainList(async () => {
    const main = await scanChats();
    const entry = !!archivedEntry();
    if (!entry) return { chats: main, entry };
    const seen = new Set(main.map((chat) => chat.name));
    return { chats: main.concat((await scanArchived(false)).filter((chat) => !seen.has(chat.name))), entry };
  }).then((found) => (found.archived_left_closed ? { ...found, left_closed: true } : found));
}

async function listCommunities() {
  // The communities the owner is in, as WhatsApp spells them: the names on community groups' rows, plus
  // the announcements groups (which are named like their community). `scanned` = how many chats were seen.
  // v1.46 part 15: archived community groups carry their label too.
  const { chats, left_closed } = await scanWithArchived();
  const names = new Map();
  for (const chat of chats) {
    for (const label of chat.communities) if (key(label)) names.set(key(label), label);
  }
  return { communities: Array.from(names.values()), scanned: chats.length, ...(left_closed ? { archived_left_closed: true } : {}) };
}

async function listGroups(community) {
  // The groups of one community: rows that carry its name, plus its announcements group (a row named like the
  // community itself). `archived` says where each was found (true only in the Archived folder); a row in Archived counts
  // only by that same rule (its label, or the announcements name), so a group in no community is never listed from there.
  // archived_missing: there was no Archived entry, so nothing archived could be listed (a hint, not an error).
  const wanted = key(community);
  if (!wanted) throw new Error("no community given");
  const { chats, entry, left_closed } = await scanWithArchived();
  const groups = [];
  for (const chat of chats) {
    const mark = { archived: !!chat.archived };
    if (key(chat.name) === wanted) groups.push({ name: chat.name, announcements: true, ...mark });
    else if (inCommunity(chat, wanted)) groups.push({ name: chat.name, announcements: false, ...mark });
  }
  return { groups, scanned: chats.length, ...(entry ? {} : { archived_missing: true }),
           ...(left_closed ? { archived_left_closed: true } : {}) };
}

// ---------- checks: the confirmed community groups the main list doesn't show ----------

function archivedRowOk(row, allowed) {
  // A row read in Archived counts for a check only when it is a community group by the same rule as Find groups: it
  // carries one of the owner's communities' labels, or is that community's announcements group (M4).
  return ((allowed && allowed.communities) || []).map(key).some((wanted) => wanted && (inCommunity(row, wanted) ||
    key(row.name) === wanted));
}

async function archivedCounts(allowed, seen, drawnOnly) {
  // For a check: the rows of confirmed COMMUNITY groups that the main list did not show (`seen` = the names it did),
  // read from Archived. {rows, problem}: problem says why Archived couldn't be looked in, only when a group the daemon
  // knows to be archived is missing (no entry otherwise just means nothing is archived), or the folder misbehaved.
  // drawnOnly (WhatsApp can't draw): Archived is read as far as it is drawn, for every missing community group.
  const inside = new Set((allowed && allowed.groups) || []);
  const flagged = new Set((allowed && allowed.archived) || []);
  const missing = ((allowed && allowed.communityGroups) || []).filter((name) => inside.has(name) && !seen.has(name));
  if (!missing.length) return { rows: [], problem: "" };
  if (!archivedEntry() && !inArchived()) {
    return { rows: [], problem: missing.some((name) => flagged.has(name)) ? ARCHIVED_MISSING : "" };
  }
  try {
    const rows = await scanArchived(drawnOnly);
    return { rows: rows.filter((row) => missing.includes(row.name) && archivedRowOk(row, allowed)), problem: "" };
  } catch (error) {
    return { rows: [], problem: String(error && error.message ? error.message : error) };  // the main list's answer stands
  }
}

// ---------- commands leave an archived group archived ----------

async function inArchivedFolder(group) {
  // Is this group in the Archived folder? "yes", "no" or "unknown" (the main list can't be proven, or a hidden window
  // draws only part of the folder and the group wasn't in that part). Decided with the search box empty and the main
  // list proven; then no Archived entry at all means nothing is archived: "no".
  if (!inArchived()) {
    if (!(await mainListReady())) return "unknown";
    if (!archivedEntry()) return "no";
  }
  const draws = (await framesPerSecond(250)) > 0;
  return withArchived(async () => {
    if (drawerRows().some((row) => rowInfo(row).name === group)) return "yes";
    if (!draws) return "unknown";
    return (await scanDrawer()).some((chat) => chat.name === group) ? "yes" : "no";
  });
}

async function archiveState(group) {
  // Where the group is right now: "yes" (in Archived), "no" (positively in the main list, or Archived holds nothing) or
  // "unknown". Used at a command's start and end alike.
  try {
    if (!inArchived()) {
      if (!(await mainListReady())) return "unknown";
      if (listRow(group)) return "no";
      if (rowsProblem()) return "unknown";  // the main list's rows can't be read: "not in it" proves nothing
    }
    return await inArchivedFolder(group);
  } catch (error) {
    return "unknown";
  }
}

async function archivedBefore(cmd, args, allowed) {
  // When a posting command starts in a confirmed community group: "skip" (not such a command), or archiveState. Looked
  // at, never taken from the daemon's flag (a stale flag must not make the extension archive a group the owner took
  // out, I1).
  const group = String(args.group || "");
  if (!POSTING.includes(cmd) || !((allowed && allowed.communityGroups) || []).includes(group)) return "skip";
  return archiveState(group);
}

function plainWhy(said) {
  // A reason with no chat name in it (logs name groups by number only): the one message that carries a name is mapped.
  return /named/.test(said) ? "I couldn't make sure the chat was the only one with its name" : said;
}

async function keepArchived(cmd, args, allowed, before, was) {
  // After a posting command (`was` = archivedBefore's answer). A positive "no" at the start (the owner took the group
  // out by hand) is never re-archived: {archived_now: false} so the daemon clears its stale flag. Otherwise ("yes" or
  // "unknown") the END state is looked at: still archived: {}; in the main list: archived again through the row's menu
  // (extras.js tidyChat; a chat the owner has open stays open) when it was archived at the start, or the daemon says it
  // is and the start state was not a positive "no" -> {rearchived: true} or {rearchive_failed: why} (no name in it);
  // anything that can't be told: {archived_unchecked: true}. Unknown never changes the daemon's flag.
  const group = String(args.group || "");
  const flagged = ((allowed && allowed.archived) || []).includes(group);
  if (was === "skip" || cmd === "chat") return {};
  if (was === "no") return flagged ? { archived_now: false } : {};
  const end = await archiveState(group);
  if (end === "yes") return {};
  if (end === "unknown" || (was === "unknown" && !flagged)) return { archived_unchecked: true };
  try {
    await tidyChat(group, "archive", 0, openChatName() === group);
    return { rearchived: true };
  } catch (error) {
    const said = String(error && error.message ? error.message : error);
    return /already archived/.test(said) ? {} : { rearchive_failed: plainWhy(said) };
  }
}
