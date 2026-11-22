// Jarvis for WhatsApp: the content script inside web.whatsapp.com (v1.19, D103).
//
// It does what Jarvis asks (through worker.js) and answers with plain data. Every page part it uses comes
// from selectors.js. It stores nothing, and it never sends anything Jarvis didn't ask for.
//
// The boundary, the second time (whatsapp.md §4): any command that names a group is refused here unless
// that exact name is in the allowed list Jarvis sent (the daemon checked it once already). list_groups and
// unread only report what is already in the chat list; they open nothing.
//
// Built: health, probe, list_communities, list_groups, unread, read (part 3); open_group and close_chat (the
// owner's "open X group" / "close this chat", community groups only, D116); send and delete_own live in
// sending.js (part 5), loaded after this file into the same page context. react and poll answer "not built
// yet". No fixed sleeps: every wait is for the page to show the expected state, with a time limit (Kayra L8).
//
// Works while WhatsApp is in the background: waits are re-checked whenever the page changes (a
// MutationObserver, which Chrome keeps running for hidden windows), not on animation frames (Chrome pauses
// those for a window you can't see; that froze the first group search). Scrolling a list still needs WhatsApp to
// be drawn (F130): a hidden window gets no frames, so unread() then reads only the rows already drawn.

/* global SELECTORS, NEEDED_ALWAYS, NEEDED_IN_CHAT, send, deleteOwn, probeSend, lastOwn, clearChatBox, whoAmI,
   mentionsOf */

const GROUP_COMMANDS = ["read", "send", "react", "poll", "delete_own", "probe_send", "last_own", "clear_box",
  "open_group"];
const LATER = ["react", "poll"];
const MAX_CHATS = 600;      // how many chats the list scan goes through at most
const MAX_MESSAGES = 100;   // a read never returns more (whatsapp.md §6: 50-100)

chrome.runtime.onMessage.addListener((request, sender, reply) => {
  // Only the extension's own worker can send here (Chrome guarantees it); answer asynchronously.
  handle(request)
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
      throw new Error("that chat isn't one of your community's groups");
    }
  }
  // 2. the page must be ready for anything but health and the probes (they must also see a page in an odd state,
  // e.g. WhatsApp's "select messages" mode, where the message box is replaced by a toolbar)
  if (!["health", "probe", "probe_send"].includes(cmd)) {
    const state = health();
    if (!state.ok) {
      throw new Error(state.state === "logged_out" ? "WhatsApp is logged out"
                                                   : "WhatsApp changed its page: reading is paused");
    }
  }
  // 3. the command
  switch (cmd) {
    case "health": return health();
    case "probe": return Object.assign(probe(allowed), { frames_per_s: await framesPerSecond() });
    case "list_communities": return listCommunities();
    case "list_groups": return listGroups(String(args.community || ""));
    case "unread": return unread(allowed, Array.isArray(args.only) ? args.only.map(String) : []);
    case "fresh": return fresh(allowed);
    case "me": return { names: whoAmI().names };  // D131: the owner's WhatsApp name, read from the account
    case "read": return read(String(args.group), Math.min(MAX_MESSAGES, Number(args.count) || 70),
      String(args.since || ""), Number(args.unread) || 0, String(args.today || ""), String(args.after || ""));
    case "send": return send(String(args.group), String(args.text || ""), String(args.reply_to || ""), !!args.dry);
    case "probe_send": return probeSend(String(args.group));
    case "delete_own": return deleteOwn(String(args.group), String(args.message || ""), String(args.text || ""));
    case "last_own": return lastOwn(String(args.group));
    case "clear_box": return clearChatBox(String(args.group));
    case "open_group": await openChat(String(args.group)); return { open: String(args.group) };
    case "close_chat": return closeChat(allowed);
  }
  if (LATER.includes(cmd)) throw new Error(`${cmd} isn't built yet (v1.19 part 5)`);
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
  return $$(SELECTORS.chatRow).map((row) => rowInfo(row).name).join("\n");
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
    await until(() => $$(SELECTORS.chatRow).length > 0, 1500);
    for (const row of $$(SELECTORS.chatRow)) {
      const info = rowInfo(row);
      if (info.name && !chats.has(info.name)) chats.set(info.name, info);
    }
    if (scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 2) break; // the end of the list
    const drawn = rowNames();
    scroller.scrollTop += scroller.clientHeight * 0.8;
    await until(() => rowNames() !== drawn, 1500); // the list drew the next rows (or it can't scroll further)
  }
  scroller.scrollTop = before;
  return Array.from(chats.values());
}

async function listCommunities() {
  // The communities the owner is in, as WhatsApp spells them: the names on community groups' rows, plus
  // the announcements groups (which are named like their community). `scanned` = how many chats were seen.
  const chats = await scanChats();
  const names = new Map();
  for (const chat of chats) {
    for (const label of chat.communities) if (key(label)) names.set(key(label), label);
  }
  return { communities: Array.from(names.values()), scanned: chats.length };
}

async function listGroups(community) {
  // The groups of one community in the chat list: rows that carry its name, plus its announcements group
  // (a row named like the community itself). The owner confirms the list before Jarvis uses it.
  const wanted = key(community);
  if (!wanted) throw new Error("no community given");
  const chats = await scanChats();
  const groups = [];
  for (const chat of chats) {
    if (key(chat.name) === wanted) groups.push({ name: chat.name, announcements: true });
    else if (inCommunity(chat, wanted)) groups.push({ name: chat.name, announcements: false });
  }
  return { groups, scanned: chats.length };
}

async function unread(allowed, only) {
  // Unread counts and last-message times, for the allowed groups only (others are never reported): {groups,
  // partial}. only = [one group]: just that group's row ("what's new in X" needs no scan of every chat).
  // F130 (11-22 23:57): on a hidden workspace Chrome gives WhatsApp no frames (measured: 0 a second), so scrolling
  // draws no new rows: the scan of the whole list ran out its wait 53 times (80 s) and still saw only the 20 rows
  // drawn at the top. So when WhatsApp can't draw, only those rows are read (the most recent chats, where new
  // messages land) and partial = true says so.
  const inside = new Set((allowed && allowed.groups) || []);
  const wanted = (only || []).filter((name) => inside.has(name));
  const shape = (chats) => chats.filter((chat) => inside.has(chat.name))
    .map((chat) => ({ group: chat.name, unread: chat.unread, time: chat.time }));
  if (wanted.length) {
    const drawn = $$(SELECTORS.chatRow).map(rowInfo).filter((chat) => wanted.includes(chat.name));
    return { groups: shape(drawn.length ? drawn : await searchFor(wanted[0])), partial: false };
  }
  if ((await framesPerSecond(250)) > 0) return { groups: shape(await scanChats()), partial: false };
  return { groups: shape($$(SELECTORS.chatRow).map(rowInfo)), partial: true };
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

function fresh(allowed) {
  // D131 real-time checks: unread counts of the allowed groups among the rows already drawn, WITHOUT scrolling
  // the list (it may be in use). New messages move a chat to the top, so the top rows are where news shows up.
  // When the list is scrolled down, nothing is reported this time (the top rows aren't drawn).
  const scroller = $(SELECTORS.chatListScroller);
  if (!scroller || scroller.scrollTop > 4) return { groups: [], scrolled: !!scroller };
  const inside = new Set((allowed && allowed.groups) || []);
  return { groups: $$(SELECTORS.chatRow).map(rowInfo).filter((chat) => inside.has(chat.name) && chat.unread > 0)
    .map((chat) => ({ group: chat.name, unread: chat.unread, time: chat.time })), scrolled: false };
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
  // The drawn chat row with exactly this name, or null. Search results are drawn outside the chat list, so the
  // whole side panel is looked through too: an element titled exactly `name`, and the row around it.
  const row = $$(SELECTORS.chatRow).find((r) => rowInfo(r).name === name);
  if (row) return row;
  const scroller = $(SELECTORS.chatListScroller);
  const side = scroller ? scroller.parentElement : document;
  const titled = $$("[title]", side).find((e) => e.getAttribute("title") === name)
    || $$("span[dir='auto']", side).find((e) => text(e) === name);
  if (!titled) return null;
  return titled.closest(`[role='row'], [role='listitem'], [role='gridcell'], [role='button'], ${SELECTORS.chatRowClick}`)
    || titled;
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
  // afterwards that the open chat really is that group (target binding, safety.md §2).
  if (openChatName() === name) return;
  let row = findRow(name);
  let searched = false;
  if (!row) {
    typeInSearch(name);
    searched = true;
    row = await until(() => findRow(name), 4000);
  }
  if (!row) {
    if (searched) typeInSearch("");
    throw new Error("I can't find that group in WhatsApp (was it renamed?)");
  }
  click($(SELECTORS.chatRowClick, row) || row);
  const opened = await until(() => openChatName() === name, 5000);
  if (searched) typeInSearch("");
  if (!opened) throw new Error("WhatsApp didn't open that group");
  await until(() => $$(SELECTORS.message).length > 0, 5000); // its messages have drawn
}

function openWindow() {
  // A WhatsApp window (dialog) the owner can actually see: on the page, drawn with a size, not hidden, and with
  // at least one button. F3 (live 2026-11-17 and 11-19): the plain selector also matched an empty, invisible
  // popup layer WhatsApp keeps in the page, so "close this chat" always said a window was open.
  return $$(SELECTORS.dialog).find((d) => {
    if (!d.getClientRects().length || d.closest("[aria-hidden='true']")) return false;
    const style = getComputedStyle(d);
    return style.visibility !== "hidden" && style.display !== "none" && !!$("button, [role='button']", d);
  }) || null;
}

async function closeChat(allowed) {
  // Close the chat that is open (the owner's "close this chat"), only when it is one of the community's groups:
  // a private chat is never touched (the boundary, whatsapp.md §4). WhatsApp closes a chat on Escape, so Escape
  // is pressed as the owner would; never while a menu or window is open (Escape would close that instead).
  const name = $(SELECTORS.chat) ? openChatName() : "";
  if (!name) return { closed: false, why: "no chat is open" };
  if (!((allowed && allowed.groups) || []).includes(name)) {
    throw new Error("the open chat isn't one of your community's groups, so I leave it alone");
  }
  if (openWindow()) throw new Error("a WhatsApp window is open; close it first");
  const target = document.activeElement || document.body;
  for (const type of ["keydown", "keyup"]) {
    target.dispatchEvent(new KeyboardEvent(type, { key: "Escape", code: "Escape", keyCode: 27, which: 27,
      bubbles: true, cancelable: true }));
  }
  // closed = the chat panel is gone (its title alone may linger in the page for a moment)
  if (!(await until(() => !$(SELECTORS.chat) || openChatName() !== name, 3000))) {
    throw new Error("WhatsApp didn't close the chat");
  }
  return { closed: true, group: name };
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
  const body = text(textEl);
  const hasImage = !!$(SELECTORS.messageImage, element);
  const tags = mentionsOf(textEl, me || { names: [], number: "" });
  return {
    id,
    from_me: isOwn(element) === true,
    sender: match ? match[2] : text($(SELECTORS.messageAuthor, element)),
    time: match ? match[1] : "",
    text: body,
    quoted: quoteEl ? text(quoteEl).slice(0, 160) : "",
    type: hasImage ? "image" : body || header ? "text" : "other",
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

async function read(group, count, since, unread, today, after) {
  // The last `count` messages of a group, oldest first: open it, then scroll up for older ones until there are
  // enough or the chat's start is reached. With `since` ("YYYY-MM-DD", F9 / D125) it also stops at the first
  // message older than that day, and gives back only the messages from that day on, but never fewer than the
  // last `unread` (what the owner hasn't seen is always read, however old). With `after` (a message id: the
  // newest one Jarvis already summarised, F10) it stops there and gives back only the newer messages;
  // `after_found` false tells Jarvis that message is gone, so it reads the day fresh.
  await openChat(group);
  const panel = $(SELECTORS.messages);
  if (!panel) throw new Error("WhatsApp changed its page: the messages aren't there");
  const box = scrollerOf(panel);
  const seen = new Set();
  let all = [];
  for (let pass = 0; pass < 40; pass++) {
    const me = whoAmI();
    const fresh = $$(SELECTORS.message).map((m) => parseMessage(m, me)).filter((m) => m.id && !seen.has(m.id));
    fresh.forEach((m) => seen.add(m.id));
    all = pass === 0 ? fresh : fresh.concat(all); // scrolling up: newly drawn ones are older
    if (all.length >= count) break;
    if (after && seen.has(after) && all.length >= unread) break; // back to what was already summarised
    // the window is covered: the oldest drawn message is from before it, and every unread one is drawn
    if (since && all.length >= unread && all.length && olderThan(all[0], since, today)) break;
    const firstId = all.length ? all[0].id : "";
    box.scrollTop = 0;
    // wait for older messages to draw; none within the limit = the start of the chat
    const more = await until(() => {
      const first = $(SELECTORS.message);
      return first && first.getAttribute("data-id") !== firstId;
    }, 2500);
    if (!more) break;
  }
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
  if (at >= 0) { // only what came after the summarised message (still never fewer than the unread ones)
    const later = new Set(all.slice(at + 1).map((m) => m.id));
    const newer = kept.filter((m) => later.has(m.id));
    const least = Math.min(unread, kept.length);
    kept = newer.length >= least ? newer : kept.slice(kept.length - least);
  }
  return { group, messages: kept, after_found: !after || at >= 0 };
}

// ---------- health: is the page what Jarvis expects? ----------

function found(name) {
  // Is this page part on the page now?
  return document.querySelector(SELECTORS[name]) !== null;
}

function health() {
  // Which page parts are there: tells "logged out", "loading" and "WhatsApp changed its page" apart.
  const parts = {};
  for (const name of Object.keys(SELECTORS)) parts[name] = found(name);
  const loggedOut = parts.loginQr && !parts.chatList;
  const chatOpen = parts.chat;
  const needed = NEEDED_ALWAYS.concat(chatOpen ? NEEDED_IN_CHAT : []);
  const missing = loggedOut ? [] : needed.filter((name) => !parts[name]);
  return {
    ok: !loggedOut && missing.length === 0,
    state: loggedOut ? "logged_out" : missing.length ? "page_changed" : "ready",
    missing,
    parts,
    chatOpen,
    extension: chrome.runtime.getManifest().version,
  };
}

// ---------- probe: how the page is built, without anything you wrote or received ----------

// roles whose aria-label is a control's name ("Search", "New chat"), never a person or a message
const CONTROL_ROLES = ["button", "textbox", "search", "navigation", "region", "grid", "tablist", "tab", "application",
  "dialog", "toolbar", "menu", "list", "main", "complementary", "banner", "contentinfo"];
// inside these, labels and text belong to chats and messages: never reported
const PRIVATE_ROLES = ["row", "listitem", "gridcell", "option", "article"];

function inPrivate(element) {
  // Is this element inside a chat-list row or a message?
  for (let e = element.parentElement; e; e = e.parentElement) {
    if (PRIVATE_ROLES.includes(e.getAttribute("role"))) return true;
  }
  return false;
}

function count(map, name) { if (name) map[name] = (map[name] || 0) + 1; }

// a label's first words only: "Type a message to group <name>" must not report the group's name
function firstWords(label) { return String(label || "").split(/\s+/).slice(0, 4).join(" "); }

function rowsCheck(community) {
  // Yes/no counts about the drawn chat rows and the owner's community (never their text): for fixing the
  // group finder when it finds too little.
  const wanted = key(community);
  const rows = $$(SELECTORS.chatRow);
  const counts = { drawn: rows.length, withCommunityLabel: 0, withLabelLine: 0, labelEmptyText: 0,
                   labelHasImage: 0, labelHasTitle: 0, matchExact: 0, matchContains: 0, namedLikeCommunity: 0,
                   nameFromTitle: 0, nameWithUnreadText: 0 };
  for (const row of rows) {
    const label = $(SELECTORS.chatRowCommunity, row);
    if (label) {
      counts.withCommunityLabel++;
      if (!text(label)) counts.labelEmptyText++;
      if ($("img, svg", label)) counts.labelHasImage++;
      if ($("[title]", label) || label.getAttribute("title")) counts.labelHasTitle++;
    }
    if ($(SELECTORS.chatRowLabel, row)) counts.withLabelLine++;
    const info = rowInfo(row);
    const titleEl = $(SELECTORS.chatRowTitle, row);
    if (titleEl && (titleEl.getAttribute("title") || $("[title]", titleEl))) counts.nameFromTitle++;
    // a name holding its row's unread count would mean badge text leaked into it
    if (info.unread > 0 && new RegExp(`(^|\\D)${info.unread}(\\D|$)`).test(info.name)) counts.nameWithUnreadText++;
    if (wanted && info.communities.some((l) => key(l) === wanted)) counts.matchExact++;
    if (wanted && inCommunity(info, wanted)) counts.matchContains++;
    if (wanted && key(info.name) === wanted) counts.namedLikeCommunity++;
  }
  return counts;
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

function probe(allowed) {
  // Structure only: ids, roles, data-* names and a few safe values, control labels, editable boxes, and
  // yes/no counts about the chat rows and the owner's community.
  const all = document.querySelectorAll("*");
  const ids = [], roles = {}, testids = {}, tabs = {}, icons = {}, dataAttrs = {}, controls = [], editables = [];
  for (const e of all) {
    if (e.id) ids.push(`${e.tagName.toLowerCase()}#${e.id}`);
    count(roles, e.getAttribute("role"));
    // per-message test ids (conv-msg-<id>) are counted as one kind, not listed one by one
    count(testids, (e.getAttribute("data-testid") || "").replace(/^conv-msg-.*/, "conv-msg-*"));
    count(tabs, e.getAttribute("data-tab"));
    count(icons, e.getAttribute("data-icon"));
    for (const a of e.getAttributeNames()) if (a.startsWith("data-")) count(dataAttrs, a);
    const role = e.getAttribute("role");
    const label = e.getAttribute("aria-label");
    if (label && CONTROL_ROLES.includes(role) && !inPrivate(e) && controls.length < 80) {
      controls.push({ tag: e.tagName.toLowerCase(), role, label: firstWords(label), id: e.id || "" });
    }
    if (e.isContentEditable && e.getAttribute("contenteditable") === "true") {
      editables.push({ tag: e.tagName.toLowerCase(), role: role || "", label: firstWords(label),
                       tab: e.getAttribute("data-tab") || "", lexical: e.hasAttribute("data-lexical-editor") });
    }
  }
  // the left navigation bar (Chats, Status, Communities …): WhatsApp's own names for its sections
  const navbar = $$("[data-navbar-item]").map((e) => ({
    item: e.getAttribute("data-navbar-item"), label: firstWords(e.getAttribute("aria-label")),
    selected: e.getAttribute("data-navbar-item-selected") === "true" }));
  return {
    url: location.origin + location.pathname, ready: document.readyState, elements: all.length, navbar,
    hidden: document.hidden, rows: rowsCheck((allowed && allowed.community) || ""),
    frames: document.querySelectorAll("iframe").length,
    shadowRoots: Array.from(all).filter((e) => e.shadowRoot).length,
    ids: ids.slice(0, 120), roles, testids, tabs, icons, dataAttrs, controls, editables,
  };
}
