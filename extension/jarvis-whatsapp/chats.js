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
   scanChats, openChatName, typeInSearch, closeChat */

const FILTER_WAIT_MS = 3000;   // a filter button turns on as soon as WhatsApp takes the click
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

function filterNamed(kind) {
  // The first filter whose plain words are exactly one of FILTER_WORDS[kind], or null. Exact on purpose: the owner's
  // own list "Groups of friends" may hold people, so it must never be taken for WhatsApp's "Groups".
  const words = FILTER_WORDS[kind] || [];
  return $$(SELECTORS.chatFilter).find((filter) => words.includes(plain(filter).toLowerCase())) || null;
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

// ---------- list_chats: groups in no community ----------

async function listChats(allowed) {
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
  testChat = String((allowed && allowed.test) || "");
}

function rowsNamed(name) {
  // How many drawn chat-list rows carry exactly this name. Only rows drawn now are seen: the list draws the rows
  // on screen, and search results (which also hold message hits) are not counted.
  return $$(SELECTORS.chatRow).filter((row) => rowInfo(row).name === name).length;
}

function beforeOpening(name, searched) {
  // Called by openChat() just before it clicks a row (and when the chat is open already). Two chats called `name`
  // could be the wrong one (another group, or a person): refused before anything is opened. Returns the message
  // elements on screen now, so a chat that was open before can't lend its senders to the one being opened.
  // Elements, not ids: a chat opened again draws its messages anew, with the same ids as nodes left from before.
  if (rowsNamed(name) >= 2) {
    if (searched) typeInSearch("");
    throw new Error("two of your chats are called that; rename one in WhatsApp");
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
