// Jarvis for WhatsApp: the content script inside web.whatsapp.com (v1.19, D103).
//
// It does what Jarvis asks (through worker.js) and answers with plain data. Every page part it uses comes
// from selectors.js. It stores nothing, and it never sends anything Jarvis didn't ask for.
//
// The boundary, the second time (whatsapp.md §4): any command that names a group is refused here unless
// that exact name is in the allowed list Jarvis sent (the daemon checked it once already). list_groups, list_chats
// and unread only report what is already in the chat list; they open nothing. v1.46 (D312, R12): the list may hold
// several communities' groups and standalone groups; openChat() opens a name only when one row carries it and the
// chat it opened is a group, never a person named like one (chats.js).
//
// v1.46 part 15 (D315): community groups kept in the Archived folder are found, checked and worked in there, and left
// archived (archive.js, loaded before this file); list_communities and list_groups live there now.
//
// Built: health, probe, list_communities, list_groups, unread, read (part 3); open_group and close_chat (the
// owner's "open X group" / "close this chat", community groups only, D116; every other command that opens a
// chat closes it again afterwards, F237; closing a chat lives in closing.js); send lives in sending.js (part 5),
// delete_own and edit_own in editing.js, react, poll and members in extras.js and media in media.js, all loaded after
// this file into the same page context. No fixed sleeps: every wait is for the page to show the expected state, with a time limit (Kayra L8).
//
// Works while WhatsApp is in the background: waits are re-checked whenever the page changes (a
// MutationObserver, which Chrome keeps running for hidden windows), not on animation frames (Chrome pauses
// those for a window you can't see; that froze the first group search). Scrolling a list still needs WhatsApp to
// be drawn (F130): a hidden window gets no frames, so unread() then reads only the rows already drawn.

/* global withEmoji, SELECTORS, NEEDED_ALWAYS, NEEDED_IN_CHAT, MENU_WORDS, send, deleteOwn, editOwn, probeSend, probeKinds, lastOwn, react, tidyChat, poll, members,
   archivedProbe, archivedCounts, archivedUnread, onMainList, rowsProblem, inMainList, keepArchived, archivedBefore, mainRows,
   clearChatBox, whoAmI, mentionsOf, menuItems, closeMenu, selectModeButton, leaveSelectMode, probe, closeChat,
   leaveAsFound, listChats, setTestChat, beforeOpening, mustBeGroup, searchProbe, isChatRow, otherCommunity,
   twinsResolved, unreadBelow */

const GROUP_COMMANDS = ["read", "send", "react", "poll", "members", "media", "delete_own", "edit_own", "probe_send", "last_own",
  "clear_box", "open_group"];
// F237: commands that open a chat only to do their work close it again, so a later message isn't marked read while
// nobody looks and the group's unread badge (what real-time checks count) comes back. "open_group" stays open
const LEAVE_AS_FOUND = ["read", "send", "react", "chat", "poll", "members", "media", "delete_own", "edit_own", "probe_send", "last_own", "clear_box"];
// v1.46 part 10: commands that name a confirmed group of any mode (a switched-off one too: it is how an archived group
// is brought back); the daemon sends `allowed.listed`, the whole confirmed list
const LISTED_COMMANDS = ["chat"];
const MAX_CHATS = 600;      // how many chats the list scan goes through at most
const MAX_MESSAGES = 100;   // a read never returns more (whatsapp.md §6: 50-100)

// F447: commands that use the page run one at a time. Two at once (a check by itself and one the owner asked for, or
// a probe) typed into the same search box and clicked rows the other had just drawn; one gave up with "I couldn't make
// sure ..." or opened nothing. Only health() (it only looks) runs at once.
let pageQueue = Promise.resolve();
const QUEUE_STALE_MS = 10000;  // a command that changes a chat and waited longer than this is refused, never run late
const CHANGING = ["send", "react", "delete_own", "edit_own", "chat", "clear_box"];

function oneAtATime(request) {
  // handle(request) once every command sent before it has finished. A command that would change a chat and had to
  // wait more than QUEUE_STALE_MS is refused: Jarvis may have stopped waiting for it, and it must not happen later.
  const queued = Date.now();
  const run = pageQueue.then(() => {
    if (CHANGING.includes(request.cmd) && Date.now() - queued > QUEUE_STALE_MS) {
      throw new Error("WhatsApp was busy with another task, so I did nothing; try again");
    }
    return handle(request);
  });
  pageQueue = run.catch(() => {});  // one command's failure never stops the ones after it
  return run;
}

chrome.runtime.onMessage.addListener((request, sender, reply) => {
  // Only the extension's own worker can send here (Chrome guarantees it); answer asynchronously.
  (request && request.cmd === "health" ? handle(request) : oneAtATime(request))
    .then((result) => reply({ result }))
    .catch((error) => reply({ error: String(error && error.message ? error.message : error) }));
  return true; // the reply comes later
});

async function handle({ cmd, args, allowed }) {
  args = args || {};
  // 1. the boundary: a group must be one of the allowed ones, exactly
  if (GROUP_COMMANDS.includes(cmd)) {
    const group = String(args.group || "");
    // the owner's test chat (their own number, for trying sends) counts as inside too; Jarvis lets only its
    // test commands name it (the daemon's check is the strict one)
    const isTest = !!(allowed && allowed.test && group === allowed.test);
    if (!allowed || !((allowed.groups || []).includes(group) || isTest)) {
      throw new Error("that chat isn't one of your chats");
    }
  }
  if (LISTED_COMMANDS.includes(cmd) && !((allowed && allowed.listed) || []).includes(String(args.group || ""))) {
    throw new Error("that chat isn't one of your chats");
  }
  setTestChat(allowed); // the test chat is the one chat openChat() doesn't need to be a group (chats.js)
  // 2. the page must be ready for anything but health and the probes (they must also see a page in an odd state,
  // e.g. WhatsApp's "select messages" mode, where the message box is replaced by a toolbar)
  if (!["health", "probe", "probe_send"].includes(cmd)) {
    const state = health();
    if (!state.ok) {
      throw new Error(state.state === "logged_out" ? "WhatsApp is logged out"
                      : state.state === "loading" ? "WhatsApp is still loading"
                        : "WhatsApp changed its page: reading is paused");
    }
  }
  // 3. the command; one that opens a chat closes it again (F237), whether it worked or failed
  if (!LEAVE_AS_FOUND.includes(cmd)) return run(cmd, args, allowed);
  const before = openChatName();
  const was = await archivedBefore(cmd, args, allowed);  // D315: was this group in Archived when the command began?
  let result;
  try {
    result = await run(cmd, args, allowed);
  } catch (error) {
    await leaveAsFound(before, allowed);
    const moved = was === "yes" ? await keepArchived(cmd, args, allowed, before, was) : {};  // an archived group stays so
    if (moved.rearchive_failed) error.message += ` (and I couldn't put it back in Archived: ${moved.rearchive_failed})`;
    throw error;
  }
  const leftOpen = await leaveAsFound(before, allowed);  // a chat that won't close is reported, never a failure
  const moved = await keepArchived(cmd, args, allowed, before, was);  // D315: put back in Archived if WhatsApp moved it out
  return result && typeof result === "object" ? Object.assign(result, moved, leftOpen ? { chat_left_open: leftOpen } : {})
    : result;
}

async function run(cmd, args, allowed) {
  // One command, after the boundary and page checks of handle().
  switch (cmd) {
    case "health": return health();
    case "probe": return Object.assign(probe(allowed), { frames_per_s: await framesPerSecond(),
      // F447: how the search draws a confirmed group's results (counts only); only when asked (--probe-search)
      ...(args.search ? { search: await searchProbe(((allowed && allowed.groups) || [])[Number(args.search) - 1] || "") } : {}) });
    case "probe_archived": return archivedProbe();  // structure only, no names (probe.js)
    case "list_communities": return listCommunities();
    case "list_groups": return listGroups(String(args.community || ""));
    case "list_chats": return listChats(allowed);  // groups in no community (chats.js)
    case "unread": return unread(allowed, Array.isArray(args.only) ? args.only.map(String) : []);
    case "fresh": return fresh(allowed);
    case "me": return { names: whoAmI().names };  // D131: the owner's WhatsApp name, read from the account
    case "read": return read(String(args.group), Math.min(MAX_MESSAGES, Number(args.count) || 70),
      String(args.since || ""), Number(args.unread) || 0, String(args.today || ""), String(args.after || ""),
      Math.min(MAX_MESSAGES, Number(args.context) || 0));
    case "send": return send(String(args.group), String(args.text || ""), String(args.reply_to || ""), !!args.dry,
      Array.isArray(args.tags) ? args.tags.map(String).slice(0, 10) : []);
    case "react": return react(String(args.group), String(args.message || ""), String(args.emoji || ""), !!args.remove);
    case "chat": return tidyChat(String(args.group), String(args.do || ""), Number(args.hours));
    case "poll": return poll(String(args.group));
    case "members": return members(String(args.group));
    case "media": return media(String(args.group), String(args.message || ""));
    case "probe_send": return probeSend(String(args.group));
    case "probe_kinds": return probeKinds();
    case "delete_own": return deleteOwn(String(args.group), String(args.message || ""), String(args.text || ""));
    case "edit_own": return editOwn(String(args.group), String(args.message || ""), String(args.text || ""),
      String(args.new || ""));
    case "last_own": return lastOwn(String(args.group));
    case "clear_box": return clearChatBox(String(args.group));
    case "open_group": await openChat(String(args.group)); return { open: String(args.group) };
    case "close_chat": return closeChat(allowed);
  }
  throw new Error(`unknown command ${cmd}`);
}

// ---------- small helpers ----------

function $(selector, root) { return (root || document).querySelector(selector); }
function $$(selector, root) { return Array.from((root || document).querySelectorAll(selector)); }
function text(element) { return element ? (element.innerText || element.textContent || "").trim() : ""; }
// WhatsApp draws its icons as words in an icon font ("ic-info", "wds-ic-send-filled"): they show up in a
// control's text, so they are taken out before comparing words, and read on their own to recognise a control
const ICON_WORD = /(wds-)?ic-[a-z0-9]+(-[a-z0-9]+)*/g;
function plain(element) { return text(element).replace(ICON_WORD, " ").replace(/\s+/g, " ").trim(); }
function icons(element) {
  return (text(element).match(ICON_WORD) || []).concat($$("[data-icon]", element).map((e) => e.getAttribute("data-icon")));
}

function key(name) {
  // The same comparison as jarvis/whatsapp/community.py key(): letters and digits after NFKC, lowercase,
  // so fancy fonts, emoji, spacing and dash styles don't matter. Only for matching the community's name.
  return String(name).normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
}

function until(check, timeoutMs) {
  // Wait for check() to give something truthy: checked now, again on every change to the page, and once
  // more at the time limit (then null). Never uses animation frames, so it also works in the background.
  return new Promise((resolve) => {
    let done = false;
    const finish = (value) => {
      if (done) return;
      done = true;
      observer.disconnect();
      clearTimeout(timer);
      resolve(value);
    };
    const look = () => { const value = check(); if (value) finish(value); };
    const observer = new MutationObserver(look);
    observer.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true });
    const timer = setTimeout(() => finish(check() || null), timeoutMs);
    look();
  });
}

function rowNames() {
  // The names of the chat rows drawn now, as one string: changes when the list draws other rows.
  return mainRows().map((row) => rowInfo(row).name).join("\n");
}

// ---------- the chat list ----------

function communityTexts(row) {
  // Every place a chat row may carry its community's name: the community label, the label line next to it,
  // and their hover titles (the label can be an icon with the name beside it).
  const texts = [];
  for (const selector of [SELECTORS.chatRowCommunity, SELECTORS.chatRowLabel]) {
    for (const element of $$(selector, row)) {
      texts.push(text(element), element.getAttribute("title") || "", element.getAttribute("aria-label") || "");
      for (const titled of $$("[title]", element)) texts.push(titled.getAttribute("title"));
    }
  }
  return texts.filter(Boolean);
}

function chatName(row) {
  // A chat's exact name. The row's name area also holds the unread badge and a hidden "17 unread messages"
  // line for screen readers, so its whole text is NOT the name (the owner saw "17 unread messages Creative
  // Core Team • 2026-27 17", counted as a new group each time a message came in). In order:
  //   1. a `title` attribute (WhatsApp puts the full name there);
  //   2. the name's own text element (span[dir=auto]), not the badge's;
  //   3. the area's text with the badge and hidden helper text taken out.
  const titleEl = $(SELECTORS.chatRowTitle, row);
  if (!titleEl) return "";
  const titled = titleEl.getAttribute("title") ? titleEl : $("[title]", titleEl);
  if (titled && titled.getAttribute("title").trim()) return titled.getAttribute("title").trim();
  const badge = $(SELECTORS.chatRowUnread, titleEl);
  const named = $$("span[dir='auto']", titleEl).find((span) => !(badge && badge.contains(span)) && text(span));
  if (named) return text(named);
  const copy = titleEl.cloneNode(true);
  const helpers = $$(`${SELECTORS.chatRowUnread}, [aria-hidden='true']`, copy);
  helpers.forEach((helper) => helper.parentNode && helper.parentNode.removeChild(helper));
  return (copy.textContent || "").trim();
}

function rowInfo(row) {
  // One chat row: its exact name (as WhatsApp shows it), its community's name if any, unread count, time.
  const unreadEl = $(SELECTORS.chatRowUnread, row);
  return {
    name: chatName(row),
    communities: communityTexts(row),
    unread: unreadEl ? parseInt(text(unreadEl), 10) || 1 : 0, // a badge without a number still means unread
    time: text($(SELECTORS.chatRowTime, row)),
  };
}

function ownChats() {
  // The drawn rows' info, without a chat that is labelled with another community than the confirmed group of the same
  // name (F475: its count or time must never stand in for the group's).
  return mainRows().map(rowInfo).filter((chat) => !otherCommunity(chat.name, chat));
}

function inCommunity(chat, wanted) {
  // Does this chat row carry the community's name? (`wanted` = key() of it.) A label may hold the name with
  // more around it ("<community> · 2 new"), so "contains" counts too.
  return chat.communities.some((label) => { const k = key(label); return k === wanted || (k && k.includes(wanted)); });
}

async function scanChats() {
  // Every chat in the list. The list only draws the rows on screen, so scroll through it top to bottom,
  // collecting rows by name, then put the scroll back where it was. Needs WhatsApp to be drawn (F130: unread()).
  const scroller = $(SELECTORS.chatListScroller);
  if (!scroller) throw new Error("WhatsApp changed its page: the chat list isn't there");
  const before = scroller.scrollTop;
  const chats = new Map();
  if (scroller.scrollTop !== 0) {
    const drawn = rowNames();
    scroller.scrollTop = 0;
    await until(() => rowNames() !== drawn, 1500); // the top rows have drawn
  }
  for (let step = 0; step < 200 && chats.size < MAX_CHATS; step++) {
    await until(() => mainRows().length > 0, 1500);
    for (const row of mainRows()) {
      const info = rowInfo(row);
      // F475: a same-named chat of another community must not stand in for a confirmed group (or hide its count)
      if (info.name && !chats.has(info.name) && !otherCommunity(info.name, info)) chats.set(info.name, info);
    }
    if (scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 2) break; // the end of the list
    const drawn = rowNames();
    scroller.scrollTop += scroller.clientHeight * 0.8;
    await until(() => rowNames() !== drawn, 1500); // the list drew the next rows (or it can't scroll further)
  }
  scroller.scrollTop = before;
  return Array.from(chats.values());
}

async function unread(allowed, only) {
  // Unread counts and last-message times, for the allowed groups only (others are never reported): {groups,
  // partial}. only = [one group]: just that group's row ("what's new in X" needs no scan of every chat).
  // F130 (11-22 23:57): on a hidden workspace Chrome gives WhatsApp no frames (measured: 0 a second), so scrolling
  // draws no new rows: the scan of the whole list ran out its wait 53 times (80 s) and still saw only the 20 rows
  // drawn at the top. So when WhatsApp can't draw, only those rows are read (the most recent chats, where new
  // messages land) and partial = true says so.
  // v1.46 part 15 (D315): a confirmed COMMUNITY group the main list doesn't show is looked for in the Archived folder
  // (archive.js) and comes back with archived: true; a group in no community never does.
  const inside = new Set((allowed && allowed.groups) || []);
  const wanted = (only || []).filter((name) => inside.has(name));
  const shape = (chats) => chats.filter((chat) => inside.has(chat.name))
    .map((chat) => ({ group: chat.name, unread: chat.unread, time: chat.time, ...(chat.archived ? { archived: true } : {}) }));
  if (wanted.length) {
    const seen = await inMainList(async () => ownChats());
    const drawn = seen.filter((chat) => wanted.includes(chat.name));
    return { groups: shape(drawn.length ? drawn : await searchFor(wanted[0])), partial: false,
             ...(seen.archived_left_closed ? { archived_left_closed: true } : {}) };
  }
  const draws = (await framesPerSecond(250)) > 0;
  const main = await inMainList(async () => (draws ? scanChats() : ownChats()));
  const extra = await archivedCounts(allowed, new Set(main.map((chat) => chat.name)), !draws);
  return { groups: shape(main.concat(extra.rows)), partial: !draws, ...(extra.problem ? { archived_problem: extra.problem } : {}),
    ...(main.archived_left_closed ? { archived_left_closed: true } : {}) };
}

async function searchFor(name) {
  // One chat's row found with the search box ([] when WhatsApp doesn't find it); the box is emptied afterwards.
  try {
    typeInSearch(name);
    const row = await until(() => findRow(name), 3000);
    return row ? [rowInfo(row)] : [];
  } finally {
    typeInSearch("");
  }
}

async function fresh(allowed) {
  // D131 real-time checks: unread counts of the allowed groups among the rows already drawn, WITHOUT scrolling
  // the list (it may be in use). New messages move a chat to the top, so the top rows are where news shows up;
  // D337: chats with news lower down come from WhatsApp's Unread filter (chats.js unreadBelow).
  // When the list is scrolled down, nothing is reported this time (the top rows aren't drawn).
  // F473: `times` is every drawn allowed row's time, read or not: a chat read on the phone has no badge, but its
  // time moves on when a message comes, so Jarvis still sees the news.
  const scroller = $(SELECTORS.chatListScroller);
  // D315: archived_unread = the number on the Archived entry, read without opening it (null: no entry)
  // C1: unless the main list is proven (no Archived heading on top, a chip uncovered) and its rows readable, the rows
  // drawn may not be the main list's: nothing is reported
  if (!onMainList() || rowsProblem()) return { groups: [], scrolled: false, archived_unread: null, view_unknown: true };
  const archived_unread = archivedUnread();
  if (!scroller || scroller.scrollTop > 4) return { groups: [], scrolled: !!scroller, archived_unread };
  const inside = new Set((allowed && allowed.groups) || []);
  const rows = ownChats();
  const below = (await unreadBelow(rows)).filter((chat) => !rows.some((row) => row.name === chat.name));
  const drawn = rows.concat(below).filter((chat) => inside.has(chat.name));
  return { groups: drawn.filter((chat) => chat.unread > 0)
    .map((chat) => ({ group: chat.name, unread: chat.unread, time: chat.time })),
    times: drawn.map((chat) => ({ group: chat.name, time: chat.time })), scrolled: false, archived_unread };
}

// ---------- opening a group and reading it ----------

function openChatName() {
  // The exact name of the chat that is open now ("" when none is). No chat panel = no chat: after a close the
  // title can linger in the page, and "open X" again would then think X was still open (found with F3).
  if (!$(SELECTORS.chat)) return "";
  const title = $(SELECTORS.chatTitle);
  return title ? (title.getAttribute("title") || text(title)) : "";
}

function findRow(name) {
  // The drawn chat row with exactly this name, or null. Never a search's section header or a message it found
  // (F447: those are titled with their chat's name). As a fallback, in case WhatsApp draws its results elsewhere
  // again, the whole side panel is looked through: an element titled exactly `name`, and the row around it.
  // F475: never the same-named chat of another community (chats.js otherCommunity)
  const row = $$(SELECTORS.chatRow).find((r) => isChatRow(r) && rowInfo(r).name === name
    && !otherCommunity(name, rowInfo(r)));
  if (row) return row;
  const scroller = $(SELECTORS.chatListScroller);
  const side = scroller ? scroller.parentElement : document;
  const around = (e) => e.closest(`[role='row'], [role='listitem'], [role='gridcell'], [role='button'], ${SELECTORS.chatRowClick}`) || e;
  const titled = $$("[title]", side).find((e) => e.getAttribute("title") === name && !$(SELECTORS.chatRowMessageHit, around(e)))
    || $$("span[dir='auto']", side).find((e) => text(e) === name && !$(SELECTORS.chatRowMessageHit, around(e)));
  return titled ? around(titled) : null;
}

function click(element) {
  // A real-looking click (WhatsApp listens for mousedown on chat rows).
  for (const type of ["mousedown", "mouseup", "click"]) {
    element.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
  }
}

function typeInSearch(value) {
  // Put text in the search box the way typing does (React reads the input event).
  const box = $(SELECTORS.search);
  if (!box) throw new Error("WhatsApp changed its page: the search box isn't there");
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
  box.focus();
  setter.call(box, value);
  box.dispatchEvent(new Event("input", { bubbles: true }));
}

async function openChat(name) {
  // Open the group with exactly this name: its row in the list, or found with the search box. Checks
  // afterwards that the open chat really is that group (target binding, safety.md §2), and a group at all (R12).
  // F475: a name with a twin in another community is clicked again (the open one could be the twin)
  if (openChatName() === name && !twinsResolved.has(name)) {
    await beforeOpening(name, false);
    return mustBeGroup(name, null);
  }
  let row = findRow(name);
  let searched = false;
  if (!row) {
    typeInSearch(name);
    searched = true;
    row = await until(() => findRow(name), 4000);
  }
  if (!row) {
    // F139 (11-23 15:50): a minute after WhatsApp opened, the search found nothing in 4 s; the same group was
    // found 50 s later. Search once more and wait longer before giving up (its chats may still be syncing)
    typeInSearch("");
    typeInSearch(name);
    row = await until(() => findRow(name), 8000);
  }
  if (!row) {
    typeInSearch("");
    throw new Error("I can't find that group in WhatsApp (it may still be loading its chats, or it was renamed)");
  }
  const earlier = await beforeOpening(name, searched); // two chats with this name, drawn or not: open neither
  // F447: WhatsApp reuses its row elements, so the row found before the count may show another chat now: find it again
  // as drawn now (in the results still showing, or in the list drawn again once the count's search was emptied)
  row = searched ? findRow(name) : await until(() => findRow(name), 3000);
  if (!row) {
    if (searched) typeInSearch("");
    throw new Error("I can't find that group in WhatsApp (it may still be loading its chats, or it was renamed)");
  }
  click($(SELECTORS.chatRowClick, row) || row);
  const opened = await until(() => openChatName() === name, 5000);
  if (searched) typeInSearch("");
  if (!opened) throw new Error("WhatsApp didn't open that group");
  await until(() => $$(SELECTORS.message).length > 0, 5000); // its messages have drawn
  await mustBeGroup(name, earlier); // a person named like the group is closed again and refused
}

// a tick's label (English, Hindi) and the names of the tick drawings: only the owner's messages have them
const TICK_WORDS = /^\s*(sent|delivered|read|भेजा गया|डिलीवर हुआ|पढ़ा गया)\s*$/i;
const PENDING_WORDS = /^\s*(pending|भेजा जा रहा है)\s*$/i;
const TICK_DRAWING = /msg-(dbl)?check|msg-time|ic-(read|delivered|sent|pending|check|double-check)\b/;

function tickMarks(element) {
  // What a message's time area says about its state: labels, drawings' titles and icon names (never its text).
  const meta = $("[data-testid='msg-meta']", element) || element;
  return $$("*", meta).flatMap((e) => [e.getAttribute("aria-label"), e.getAttribute("data-icon"),
    e.tagName.toLowerCase() === "title" ? e.textContent : null]).filter(Boolean).map((v) => String(v).trim());
}

function isOwn(element) {
  // Did the owner send this message? WhatsApp's ids used to start with "true_" for your own; now (2026-11-16) they
  // are bare hex, so the bubble is read instead. A tick or clock (labelled "Sent", "Delivered", "Read", "Pending")
  // is drawn only on your own messages; the outgoing tail only on the FIRST bubble of a run, so it is a second
  // sign. true, false (someone else's), or null when nothing says.
  const id = element.getAttribute("data-id") || "";
  if (id.startsWith("true_")) return true;
  if (id.startsWith("false_")) return false;
  const around = [element, element.parentElement, element.parentElement && element.parentElement.parentElement];
  if (around.some((e) => e && e.classList && e.classList.contains("message-out")) || $(".message-out", element)) return true;
  if (around.some((e) => e && e.classList && e.classList.contains("message-in")) || $(".message-in", element)) return false;
  if (tickMarks(element).some((m) => TICK_WORDS.test(m) || PENDING_WORDS.test(m) || TICK_DRAWING.test(m))) return true;
  const marks = icons(element);
  if (marks.some((i) => /tail-out|msg-(dbl)?check|msg-time/.test(i))) return true;
  if (marks.some((i) => /tail-in/.test(i))) return false;
  return null;
}

function parseMessage(element, me) {
  // One message as plain data (whatsapp.md §6). Anything we can't read becomes type "other", never a guess.
  // me (whoAmI): to tell whether the message @mentions the owner (D131).
  const id = element.getAttribute("data-id") || "";
  const header = $(SELECTORS.messageHeader, element);
  const match = header ? /^\[([^\]]+)\]\s*(.*?):\s*$/.exec(header.getAttribute("data-pre-plain-text") || "") : null;
  const quoteEl = $(SELECTORS.messageQuote, element);
  // the message's own text: a text part that isn't inside the quoted message
  const textEl = $$(SELECTORS.messageText, element).find((e) => !(quoteEl && quoteEl.contains(e)));
  const body = withEmoji(textEl);  // F489: its emojis too
  const tags = mentionsOf(textEl, me || { names: [], number: "" });
  return {
    id,
    from_me: isOwn(element) === true,
    sender: match ? match[2] : text($(SELECTORS.messageAuthor, element)),
    time: match ? match[1] : "",
    text: body,
    // the quoted message: its author's name on the first line, then its words (F385: enough to find it again)
    quoted: quoteEl ? withEmoji(quoteEl).slice(0, 300) : "",
    // "voice", "image" or "document" when the message holds a file (media.js), else text or other
    type: mediaKind(element) || (body || header ? "text" : "other"),
    mentions: tags.mentions,
    mentions_me: tags.mentions_me,
    // F112: the addresses of the links in the message's own text (a Canva or Drive link the owner wants opened);
    // the link's real href, not its shown words, which WhatsApp may shorten
    links: textEl ? [...textEl.querySelectorAll("a[href]")].map((a) => a.href).filter((h) => /^https?:/.test(h)) : [],
  };
}

function scrollerOf(panel) {
  // The element that actually scrolls the messages (the panel or one of its parents).
  for (let e = panel; e; e = e.parentElement) if (e.scrollHeight > e.clientHeight + 4) return e;
  return panel;
}

function possibleDays(time) {
  // The day a message's time ("10:05, 16/11/2026", maybe with am/pm) can mean, as "YYYY-MM-DD" strings. The page
  // writes the date in the computer's order (day/month or month/day), so both readings are kept while both are
  // possible; null when there is no date to read.
  const m = /(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})/.exec(time || "");
  if (!m) return null;
  const [a, b] = [Number(m[1]), Number(m[2])];
  const year = m[3].length === 2 ? 2000 + Number(m[3]) : Number(m[3]);
  const day = (month, date) => `${year}-${String(month).padStart(2, "0")}-${String(date).padStart(2, "0")}`;
  const days = [];
  if (b <= 12) days.push(day(b, a)); // day/month/year
  if (a <= 12 && a !== b) days.push(day(a, b)); // month/day/year
  return days;
}

function olderThan(message, since, today) {
  // Is this message from before `since` (F9)? Only when EVERY possible reading of its date is: a reading after
  // `today` is impossible and ignored. A message without a readable date never counts as old.
  const days = (possibleDays(message.time) || []).filter((d) => !today || d <= today);
  return days.length > 0 && days.every((d) => d < since);
}

async function read(group, count, since, unread, today, after, context = 0) {
  // The last `count` messages of a group, oldest first: open it, then scroll up for older ones until there are
  // enough or the chat's start is reached. With `since` ("YYYY-MM-DD", F9 / D125) it also stops at the first
  // message older than that day, and gives back only the messages from that day on, but never fewer than the
  // last `unread` (what the owner hasn't seen is always read, however old). With `after` (a message id: the
  // newest one Jarvis already summarised, F10) it stops there and gives back only the newer messages;
  // `after_found` false tells Jarvis that message is gone, so it reads the day fresh. With `context` too (F385,
  // D304) it goes on until that many messages up to and including `after` are read, and gives them back as well:
  // Jarvis then splits old from new itself, and the sorter sees the conversation, not only its last lines.
  // F387: only the open chat's own rows are read, and the chat's name is checked before and after every scroll; a
  // read whose chat changed on screen (someone using WhatsApp) is thrown away.
  await openChat(group);
  const panel = $(SELECTORS.messages);
  if (!panel) throw new Error("WhatsApp changed its page: the messages aren't there");
  const box = scrollerOf(panel);
  const rows = () => $$("[data-id]", panel);
  const stillHere = () => {
    if (!panel.isConnected || openChatName() !== group) {
      throw new Error("the chat on screen changed while it was being read (WhatsApp is in use); try again later");
    }
  };
  const before = (list) => { const at = list.findIndex((m) => m.id === after); return at < 0 ? 0 : at + 1; };
  const seen = new Set();
  let all = [];
  for (let pass = 0; pass < 40; pass++) {
    stillHere();
    const me = whoAmI();
    const fresh = rows().map((m) => parseMessage(m, me)).filter((m) => m.id && !seen.has(m.id));
    fresh.forEach((m) => seen.add(m.id));
    all = pass === 0 ? fresh : fresh.concat(all); // scrolling up: newly drawn ones are older
    if (all.length >= count) break;
    // back to what was already summarised (with `context`: and that many of the messages up to it)
    if (after && seen.has(after) && all.length >= unread && before(all) >= context) break;
    // the window is covered: the oldest drawn message is from before it, and every unread one is drawn
    if (since && all.length >= unread && all.length && olderThan(all[0], since, today)) break;
    const firstId = all.length ? all[0].id : "";
    box.scrollTop = 0;
    // wait for older messages to draw; none within the limit = the start of the chat
    const more = await until(() => {
      const first = rows()[0];
      return first && first.getAttribute("data-id") !== firstId;
    }, 2500);
    if (!more) break;
  }
  stillHere();
  box.scrollTop = box.scrollHeight; // back to the newest messages
  let kept = all.slice(-count);
  if (since) {
    // everything after the newest old message is in the window (a message without a date stays with its run)
    let lastOld = -1;
    kept.forEach((m, i) => { if (olderThan(m, since, today)) lastOld = i; });
    const windowed = kept.slice(lastOld + 1);
    const least = Math.min(unread, kept.length);
    kept = windowed.length >= least ? windowed : kept.slice(kept.length - least);
  }
  const at = after ? all.findIndex((m) => m.id === after) : -1;
  if (at >= 0 && context) { // F385: every newer message and up to `context` before them, the summarised one included
    kept = all.slice(Math.max(0, at + 1 - context));
  } else if (at >= 0) { // only what came after the summarised message (still never fewer than the unread ones)
    const later = new Set(all.slice(at + 1).map((m) => m.id));
    const newer = kept.filter((m) => later.has(m.id));
    const least = Math.min(unread, kept.length);
    kept = newer.length >= least ? newer : kept.slice(kept.length - least);
  }
  return { group, messages: kept, after_found: !after || at >= 0 };
}

function framesPerSecond(ms = 1000) {
  // How many animation frames Chrome gives the page in `ms` (60 a second when it is drawn; 0 when the window is on
  // a hidden workspace). Tells whether WhatsApp can redraw on scrolling right now (F130); the probe shows it too.
  return new Promise((resolve) => {
    let frames = 0;
    let done = false;
    const counting = () => { if (done) return; frames += 1; requestAnimationFrame(counting); };
    requestAnimationFrame(counting);
    setTimeout(() => { done = true; resolve(frames); }, ms);
  });
}

// ---------- health: is the page what Jarvis expects? ----------

function found(name) {
  // Is this page part on the page now?
  return document.querySelector(SELECTORS[name]) !== null;
}

function health() {
  // Which page parts are there: tells "logged out", "loading" and "WhatsApp changed its page" apart. F308 (12-03
  // 20:56): a WhatsApp still on its start screen (none of the main parts drawn yet) was called "changed its page";
  // a real change leaves some parts there and moves others.
  const parts = {};
  for (const name of Object.keys(SELECTORS)) parts[name] = found(name);
  const loggedOut = parts.loginQr && !parts.chatList;
  const chatOpen = parts.chat;
  const needed = NEEDED_ALWAYS.concat(chatOpen ? NEEDED_IN_CHAT : []);
  const missing = loggedOut ? [] : needed.filter((name) => !parts[name]);
  const loading = !loggedOut && NEEDED_ALWAYS.every((name) => !parts[name]);
  return {
    ok: !loggedOut && missing.length === 0,
    state: loggedOut ? "logged_out" : loading ? "loading" : missing.length ? "page_changed" : "ready",
    missing,
    parts,
    chatOpen,
    extension: chrome.runtime.getManifest().version,
  };
}
