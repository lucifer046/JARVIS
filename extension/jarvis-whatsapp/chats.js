// Jarvis for WhatsApp: chats beyond one community, and the group-only guard (v1.46 part 2, D312).
//
// Loaded after content.js into the same page context, so it uses that file's helpers. Two jobs:
//   - list_chats: the owner's groups that are in no community, for them to confirm (standalone groups). A chat row
//     shows nothing that tells a group from a person (found on the real page, 2026-12-15), so WhatsApp's own
//     "Groups" filter above the chat list is pressed while the list is read, and the filter that was on before is
//     always put back. People never appear in the answer, so their names never reach Jarvis.
//   - the guard content.js's openChat() calls: a confirmed name is opened only when exactly one chat in the list
//     carries it, and the chat it opened is checked to be a GROUP (a person can be called "Events Team" too). A
//     chat that isn't is closed again and refused before anything is read or sent (fail closed). The owner's test
//     chat (their own number, usertest only) is exempt: it is a one-to-one chat on purpose.
// Opening a person's chat once to check it marks it read in WhatsApp: accepted (the owner named that chat).

/* global SELECTORS, FILTER_WORDS, GROUP_HEADER_WORDS, $, $$, text, plain, key, until, click, rowInfo, rowNames,
   findRow, scanChats, openChatName, typeInSearch, closeChat, inMainList, inCommunity, ownChats */

const FILTER_WAIT_MS = 3000;   // a filter button turns on as soon as WhatsApp takes the click
const SEARCH_SETTLE_MS = 1500; // the search's results must stay the same this long before they are counted
const SEARCH_WAIT_MS = 12000;  // and must have settled within this (F139: a slow search took over 8 s)
const SETTLE_SLACK_MS = SEARCH_SETTLE_MS - 50;  // a timer may fire a few ms early
const GROUP_WAIT_MS = 2500;    // the header and the first messages of an opened chat draw within this

// ---------- the chat list's filters (All, Unread, Favourites, Groups, then the owner's own lists) ----------

function filterButton(filter) {
  // The pressable button of one filter (the test id sits on a div around it).
  return filter.matches("button") ? filter : $("button", filter) || filter;
}

function filterIsOn(filter) {
  // Is this filter on? WhatsApp marks it with aria-pressed="true" on its button.
  return [filter, filterButton(filter)].some((e) => e.getAttribute("aria-pressed") === "true");
}

function filterWords(filter) {
  // A filter's words without the unread count WhatsApp draws after some of them (F448, the real page 2026-12-17: the
  // chip reads "Groups 3" while 3 groups have unread messages, and "Unread 12").
  return plain(filter).toLowerCase().replace(/[\s\d,.]+$/, "");
}

function filterNamed(kind) {
  // The first filter whose words (count taken off) are exactly one of FILTER_WORDS[kind], or null. Exact on purpose:
  // the owner's own list "Groups of friends" may hold people, so it must never be taken for WhatsApp's "Groups".
  const words = FILTER_WORDS[kind] || [];
  return $$(SELECTORS.chatFilter).find((filter) => words.includes(filterWords(filter))) || null;
}

async function pressFilter(find) {
  // Press the filter find() gives (it is found again each time: WhatsApp may draw the buttons anew) and wait
  // until it is on and the list has drawn again. Throws when it doesn't turn on. Returns true when the list is
  // known to show that filter (it was on already, or the rows changed), false when the rows stayed the same.
  const filter = find();
  if (!filter) throw new Error("WhatsApp changed its page: a chat list filter isn't there");
  if (filterIsOn(filter)) return true;
  const drawn = rowNames();
  click(filterButton(filter));
  if (!(await until(() => { const now = find(); return now && filterIsOn(now); }, FILTER_WAIT_MS))) {
    throw new Error("WhatsApp didn't switch its chat list filter");
  }
  return !!(await until(() => rowNames() !== drawn, 1500)); // the list drew its new rows
}

// ---------- the 30-second look: chats with news lower in the list (D337) ----------

function chipCount(filter) {
  // The number WhatsApp draws after a filter's words ("Unread 12"), or null when it draws none.
  const found = plain(filter).match(/(\d+)\s*$/);
  return found ? Number(found[1]) : null;
}

function ownerUsingPage() {
  // Is someone using this WhatsApp tab right now (it has the keyboard)? Then its list is never switched.
  return document.hasFocus();
}

async function unreadBelow(drawn) {
  // D337 (12-21: 405 new messages came in 52 reads over 5 hours; a group lower in the list waited for the 5-minute
  // check): the chats WhatsApp's Unread filter shows, when some chat with news isn't among the rows drawn now
  // (`drawn`: every drawn row's info). Never while the owner uses this tab or has a filter of their own on; the
  // filter that was on is always put back. [] when there is nothing to add or it can't tell.
  const unread = filterNamed("unread"), all = filterNamed("all"), scroller = $(SELECTORS.chatListScroller);
  if (!unread || !all || !filterIsOn(all) || !scroller || ownerUsingPage()) return [];
  const count = chipCount(unread);  // chats with news; without a number, a list longer than the screen may hide some
  const badged = drawn.filter((chat) => chat.unread > 0).length;
  if (count === null ? scroller.scrollHeight <= scroller.clientHeight + 8 : count <= badged) return [];
  try {
    await pressFilter(() => filterNamed("unread"));
    const rows = ownChats();
    const on = filterNamed("unread");
    return on && filterIsOn(on) ? rows.filter((chat) => chat.unread > 0) : [];
  } catch (error) {
    return [];  // the filter didn't switch: this look keeps the rows it had
  } finally {
    await pressFilter(() => filterNamed("all")).catch(() => {});
  }
}

// ---------- list_chats: groups in no community ----------

async function listChats(allowed) {
  // D315: only while the main chat list is showing (an Archived view must never be read as the owner's groups)
  return inMainList(() => listChatsMain(allowed));
}

async function listChatsMain(allowed) {
  // {chats: [{name, kind: "group"}], scanned}: the groups in WhatsApp's Groups filter that carry no community's
  // label. A community's announcements group carries none either, but is named like its community: it is left out
  // too (it is confirmed with its community, read-only, never as a standalone group). Without a Groups filter this
  // refuses: listing every row would list people. So does a Groups filter that says it is on while the rows never
  // changed, or that is off again after the scan: the rows read may then hold people (fail closed). The cost: when
  // every drawn row is already a group, pressing Groups changes nothing on screen and the list is refused too.
  if (!filterNamed("groups")) throw new Error("WhatsApp's Groups filter isn't there, so I can't list your groups");
  // 1. remember which filter was on (normally All), by its place: the buttons may be drawn again meanwhile
  const before = $$(SELECTORS.chatFilter).findIndex(filterIsOn);
  try {
    // 2. only groups in the list, then every row of it
    // (checked before the scan, when the rows never changed, and after it, in case the filter went off meanwhile)
    const notApplied = "WhatsApp's Groups filter didn't apply, so I won't list your chats";
    if (!(await pressFilter(() => filterNamed("groups")))) throw new Error(notApplied);
    const chats = await scanChats();
    const groups = filterNamed("groups");
    if (!groups || !filterIsOn(groups)) throw new Error(notApplied);
    // 3. the communities' names: every label seen in the list, and the owner's own communities
    const communities = new Set(((allowed && allowed.communities) || []).map(key));
    for (const chat of chats) for (const label of chat.communities) communities.add(key(label));
    const standalone = chats.filter((chat) => chat.communities.length === 0 && !communities.has(key(chat.name)));
    return { chats: standalone.map((chat) => ({ name: chat.name, kind: "group" })), scanned: chats.length };
  } finally {
    // 4. always put the owner's filter back, also after a failure (none was on = All)
    await pressFilter(() => (before >= 0 ? $$(SELECTORS.chatFilter)[before] : filterNamed("all")))
      .catch(() => {}); // a filter that won't switch back must not hide the list's own answer or error
  }
}

// ---------- the guard: one chat with that name, and it is a group ----------

let testChat = ""; // the owner's test chat in the current request's allowed list ("" = none)

function setTestChat(allowed) {
  // content.js handle() passes each request's allowed list: its test chat is the one chat exempt from isGroupChat.
  // F475: and each group's community, to tell it from a chat of the same name in another community.
  testChat = String((allowed && allowed.test) || "");
  groupCommunity = (allowed && allowed.groupCommunity) || {};
}

let groupCommunity = {}; // F475: {group: its community}, from the allowed list (setTestChat)
const twinsResolved = new Set(); // F475: names whose twin was told apart by its community (openChat re-clicks them)

function otherCommunity(name, chat) {
  // F475: is this row a chat called `name` that is labelled with ANOTHER community than the confirmed group's? A row
  // with no community label can't be told apart, so it never counts as other (fail closed: it stays a twin).
  const wanted = groupCommunity[name];
  return !!wanted && chat.communities.length > 0 && !inCommunity(chat, key(wanted));
}

function ownRows(name) {
  // F475: the chat rows drawn now called exactly `name`, without those labelled with another community.
  return $$(SELECTORS.chatRow).filter((row) => isChatRow(row) && rowInfo(row).name === name
    && !otherCommunity(name, rowInfo(row)));
}

function isChatRow(row) {
  // Is this chat-list row a chat? Not a section header of the search's results ("Chats", "Messages": no title), and
  // not a message the search found (titled with its chat's name, F447).
  return !!$(SELECTORS.chatRowTitle, row) && !$(SELECTORS.chatRowMessageHit, row);
}

function searchShowing() {
  // Is the chat list showing the search's results? On the real page (F447, 2026-12-17) they are drawn in the list
  // itself, under section headers; the plain list never has one (every row of it has a title).
  return $$(SELECTORS.chatRow).some((row) => !$(SELECTORS.chatRowTitle, row));
}

function rowsNamed(name) {
  // How many CHAT rows drawn in the chat list carry exactly this name: the list's own rows, or the search's results
  // (drawn in the same list). Section headers and the messages a search found are not chats (F447: a message row is
  // titled with its chat's name, so each one looked like a second chat with that name).
  return $$(SELECTORS.chatRow).filter((row) => isChatRow(row) && rowInfo(row).name === name).length;
}

function resultNames() {
  // The search's results as one string of names: what has to stop changing before they are counted (F447). Names
  // only, never the rows' other text: in a busy list a row's preview, "typing…" or time changes every few seconds,
  // and that must not keep the results from settling.
  return $$(SELECTORS.chatRow).map((row) => (isChatRow(row) ? rowInfo(row).name : "#")).join("\n");
}

function resultsSettled(name) {
  // true once the search's results for `name` are on screen and their names have stayed the same for
  // SEARCH_SETTLE_MS; else, at SEARCH_WAIT_MS, why not ("no results showed", "the results kept changing"): the caller
  // refuses, since a count taken from the plain list or from half-drawn results could miss a twin.
  // F447, from the real page (2026-12-17): the results are drawn INSIDE the chat list (it never empties, and its row
  // elements are reused), so "the results are showing" = the box holds the name and the list holds a section header
  // (searchShowing). Driven by page changes, like until(), never by a chain of timers: Chrome slows a hidden
  // window's chained timers to one a minute, which could run out the wait.
  // F449: every judgement goes by the clock (`since`), never by a timer having fired on time: Chrome may hold a timer
  // of a window out of sight until both timers fire together, and the limit used to win (one group, 12-17 15:26).
  return new Promise((resolve) => {
    let last = null, quiet = null, done = false, since = Date.now(), seen = false;
    const box = $(SELECTORS.search);
    const finish = (value) => {
      if (done) return;
      done = true;
      observer.disconnect();
      clearTimeout(quiet);
      clearTimeout(limit);
      resolve(value);
    };
    const look = () => {
      // the names drawn now, or null while the results aren't showing; any change starts the quiet time again
      const now = searchShowing() && (!box || box.value === name) ? resultNames() : null;
      if (now === last) return;
      last = now;
      since = Date.now();
      seen = seen || now !== null;
      clearTimeout(quiet);
      if (now !== null) quiet = setTimeout(steady, SEARCH_SETTLE_MS);
    };
    // the results are counted once they have showed unchanged for SEARCH_SETTLE_MS of real time
    const steady = () => { look(); if (last !== null && Date.now() - since >= SETTLE_SLACK_MS) finish(true); };
    const observer = new MutationObserver(look);
    observer.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true });
    const limit = setTimeout(() => {
      steady();  // a late limit still sees results that have long been steady
      finish(seen ? "the results kept changing" : "no results showed");
    }, SEARCH_WAIT_MS);
    look();
  });
}

async function twinsAfterSearch(name) {
  // I3: how many chats carry exactly this name, counted in WhatsApp's own search's results. The chat list draws only
  // the rows on screen, so a same-named chat far down it is never seen there; the search brings chats with that name
  // up. Types the name, waits for the settled results, counts, clears the box. When they never settled: why (a word).
  // Returns {all, ours}: ours (F475) leaves out a chat labelled with another community than the group's.
  typeInSearch(name);
  try {
    const settled = await resultsSettled(name);
    return settled === true ? { all: rowsNamed(name), ours: ownRows(name).length } : { all: settled, ours: 0 };
  } finally {
    typeInSearch("");
  }
}

async function beforeOpening(name, searched) {
  // Called by openChat() just before it clicks a row (and when the chat is open already). Two chats called `name`
  // could be the wrong one (another group, or a person): refused before anything is opened. Counted in the drawn
  // list and in the search's settled results (I3); results that never settled refuse too (fail closed).
  // searched = the search box holds the name already (openChat searched to find the row): the results are counted
  // and LEFT showing, so openChat can click the row in them; on a refusal the box is emptied here.
  // Limit (D312): only drawn rows are counted. WhatsApp's search matches single words, so a long name can find more
  // chats than are drawn; a same-named chat below them isn't seen. The group check after opening still applies.
  // Returns the message elements on screen now, so a chat that was open before can't lend its senders to the one
  // being opened. Elements, not ids: a chat opened again draws its messages anew, with the same ids as before.
  const drawn = searched ? 0 : rowsNamed(name);  // the plain list's rows, before any search
  const drawnOurs = searched ? 0 : ownRows(name).length;  // F475: of those, the ones not of another community
  let found, foundOurs = 0;
  if (searched) {
    const settled = await resultsSettled(name);
    found = settled === true ? rowsNamed(name) : settled;
    foundOurs = settled === true ? ownRows(name).length : 0;
  } else {
    ({ all: found, ours: foundOurs } = await twinsAfterSearch(name));
  }
  const refuse = (message) => {
    if (searched) typeInSearch("");
    throw new Error(message);
  };
  // never settled: refused, with why (F449: the log said only "couldn't make sure", so a rare failure couldn't be told)
  if (typeof found === "string") refuse(`I couldn't make sure there's only one group named ${name} (${found})`);
  if (Math.max(found, drawn) >= 2) {
    // F475 (12-18: one confirmed group was never read): its twin was the same-named group of the owner's other
    // community, both drawn in the plain list (WhatsApp's search finds nothing for a name in fancy letters). When
    // exactly one of them is not labelled with another community, that one is the group: counted in the list as
    // drawn and in the search's results, whichever saw more.
    if (Math.max(drawnOurs, foundOurs) !== 1) refuse("two of your chats are called that; rename one in WhatsApp");
    twinsResolved.add(name);
  }
  return new Set($$(SELECTORS.message));
}

function headerLabelKinds() {
  // How many of the open chat's header labels (aria-label, title) say "group" and how many say "contact". A label
  // that holds the chat's own name is skipped: a person called "Group Leader Ravi" or a group called "Contact Desk"
  // must not be judged by their name.
  const header = $(SELECTORS.groupHeader);
  const own = key(openChatName());
  const seen = { group: 0, contact: 0 };
  for (const element of header ? $$("[aria-label], [title]", header) : []) {
    for (const label of [element.getAttribute("aria-label"), element.getAttribute("title")]) {
      if (!label || (own && key(label).includes(own))) continue;
      const words = label.toLowerCase();
      if (GROUP_HEADER_WORDS.group.test(words)) seen.group += 1;
      if (GROUP_HEADER_WORDS.contact.test(words)) seen.contact += 1;
    }
  }
  return seen;
}

function showsMembers() {
  // Does the header's subtitle list members ("You, Asha, Ravi")? A person's says "online" or "last seen ...".
  const line = plain($(SELECTORS.chatSubtitle, $(SELECTORS.groupHeader) || document)).toLowerCase();
  return /[,،]/.test(line) && !/last seen|online|typing|ऑनलाइन|आखिरी/.test(line);
}

function showsSenders(earlier) {
  // Does a message show its sender's name outside a quote? Only a group's do (a quote shows its author anywhere).
  // Message elements already on screen before the chat was opened (`earlier`) are not counted: they may still be
  // the previous chat's, drawn a moment longer than its header.
  return $$(SELECTORS.message).filter((row) => !earlier.has(row))
    .some((row) => $$(SELECTORS.messageAuthor, row).some((author) => !author.closest(SELECTORS.messageQuote)));
}

function isGroupChat(name, earlier) {
  // Is the open chat `name`, and a group? Yes when its header's labels say "group" and none says "contact", or its
  // subtitle lists members, or a new message shows its sender. Anything else is not a group (fail closed).
  if (!$(SELECTORS.chat) || openChatName() !== name) return false;
  const labels = headerLabelKinds();
  return (labels.group > 0 && labels.contact === 0) || showsMembers() || showsSenders(earlier);
}

async function mustBeGroup(name, earlier) {
  // After openChat(name): refuse unless the open chat is a group (or the owner's test chat). earlier = what
  // beforeOpening() gave when openChat() opened it now; null when the owner had it open already. A chat opened just
  // for this is closed again first; one the owner had open is left as it was. Waits a moment for the header and
  // first messages to draw, since a group may show none of its signs at the first look.
  if (testChat && name === testChat) return;
  if (await until(() => isGroupChat(name, earlier || new Set()), GROUP_WAIT_MS)) return;
  if (earlier) {
    // the name is on the allowed list (checked before), so closeChat may press Escape on it; a close that fails is
    // left to handle()'s leaveAsFound, the refusal stands either way
    await closeChat({ groups: [name] }).catch(() => {});
  }
  throw new Error("that chat isn't a group, so I won't touch it");
}
