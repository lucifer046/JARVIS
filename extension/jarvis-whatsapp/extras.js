// Jarvis for WhatsApp: more things to do in a chat (v1.46 part 7, D313). Loaded after editing.js into the same page
// context, so it uses the helpers of content.js and sending.js (openChat, findMessage, until, click, $, $$ …).
//
// Commands, each asked by Jarvis only after the safety gate agreed (a read-back, or auto mode's own limits):
//   react(group, message, emoji, remove)  react to one message with an emoji from the short list REACTIONS, or take
//                                  that reaction back (remove). Answers {id, emoji, reacted, already?}.
//   reactProbe(message)            for probe_send: describes the reaction button and picker (structure only)
//   poll(group)                    the newest poll in the chat's drawn messages: {poll: {id, question, options:
//                                  [{name, votes, voters}]}}, or {poll: null} when there is none (v1.46 part 8)
//   members(group)                 the member names from the group info panel, then the panel closed: {members}
//   pollProbe(rows), infoProbe()   for probe_send: the newest poll's parts and the info panel's member list
//
//   tidyChat(group, do, hours)     housekeeping on the chat's row through its menu (v1.46 part 10): do = mute | unmute |
//                                  pin | unpin | archive | unarchive | read | unread; hours for mute (8, 168 or 0 =
//                                  always). Answers {group, do, done}.
//   rowMenuProbe(group)            for probe_send: describes the row's menu (structure only)
//
// Rules: the chat is opened through openChat() (the group-only guard); the message is found by its id, and nothing
// is clicked unless the reaction button, the picker and the emoji in it were all found (R14: the real page's parts
// are a guess, selectors.js says so). The picker is found as the buttons that are NEW after the reaction button is
// clicked, never by searching the whole page for an emoji. Choosing the emoji you already chose REMOVES it in WhatsApp, so a reaction
// that is already there is never clicked again. A window Jarvis opened is closed by clicking an empty part of the
// message panel, never with Escape (in WhatsApp Escape also closes the chat). Nothing is picked by the probe.

/* global withEmoji, PointerEvent, menuItems, dialogs, cancelDialog, ROW_MENU_WORDS, MUTE_CHOICES, MUTE_CONFIRM, closeChat, findRow, typeInSearch,
   rowInfo, SELECTORS, REACT_WORDS, REACTIONS, POLL_WORDS, INFO_WORDS, VIEW_ALL_WORDS, YOU_WORDS, openChat, findMessage,
   messageRows, until, click, hoverMessage, closeMenu, inPrivate, $, $$, text, plain, icons, shape, insideOf, key, isChatRow,
   searchShowing */

const PICKER_WAIT_MS = 3000;  // the picker draws within this after the button is clicked

// ---------- finding the parts ----------

const STATE_ATTRS = ["aria-pressed", "aria-selected", "aria-checked"];  // how a picker may mark the chosen emoji
// F490: the owner's own entry in a message's reactions (English, Hindi)
const REMOVE_WORDS = /\b(click|tap|select) to remove\b|हटाने के लिए/i;

function plainEmoji(value) {
  // An emoji without its variation selector, so "❤" and "❤️" are the same.
  return String(value || "").replace(/\uFE0F/g, "").trim();
}

function allowedEmoji(value) {
  // The emoji from the short list that this is, or "" (the daemon checked once; this is the second time).
  const wanted = plainEmoji(value);
  return REACTIONS.includes(wanted) ? wanted : "";
}

function reactionButton(message) {
  // The message's reaction button: by its test id or icon, else a button whose label or icon word says "react".
  const byId = $(SELECTORS.reactButton, message);
  if (byId) return byId.closest("button, [role='button']") || byId;
  return $$("button, [role='button']", message).find((b) => {
    const label = (b.getAttribute("aria-label") || "").toLowerCase();
    return REACT_WORDS.includes(label) || icons(b).some((i) => /(^|-)(react|reaction)(-|$)/.test(i));
  }) || null;
}

function clickables() {
  // Every button-like element on the page that is not inside a message or a chat-list row (a reaction already
  // shown under a message is a button too).
  return $$("button, [role='button'], [role='option'], [role='menuitem']")
    .filter((b) => !b.closest(SELECTORS.message) && !inPrivate(b));
}

function newButtons(known) {
  // The buttons that were not there before (`known` is a Set from clickables()): the open picker's buttons. A
  // picker with a known test id counts too, whatever was drawn before.
  const fresh = clickables().filter((b) => !known.has(b));
  const picker = $(SELECTORS.reactPicker);
  return picker ? clickables().filter((b) => picker.contains(b)) : fresh;
}

function pickerButton(emoji, known) {
  // The new buttons' one for this emoji: its label or its words are that emoji. F490 (12-20): the real picker draws
  // each emoji as a picture (<img alt="😂">), which text() skips, so no button ever matched and every reaction failed
  // ("I couldn't find that emoji"): its picture's emoji counts as its words (withEmoji, people.js).
  return newButtons(known).find((b) => plainEmoji(b.getAttribute("aria-label")) === emoji
    || plainEmoji(withEmoji(b)) === emoji) || null;
}

function pressEmoji(button) {
  // F490 (12-20): the picker's emoji took no mouse-event click (found and clicked, nothing changed), so the press is
  // made the way a pointer makes it: pointer events then mouse events, at the button's middle. Only here: every other
  // click stays as it was.
  const box = button.getBoundingClientRect();
  const at = { bubbles: true, cancelable: true, view: window, clientX: box.left + box.width / 2,
               clientY: box.top + box.height / 2, button: 0, buttons: 1, pointerId: 1, pointerType: "mouse", isPrimary: true };
  button.dispatchEvent(new PointerEvent("pointerover", at));
  button.dispatchEvent(new PointerEvent("pointerdown", at));
  button.dispatchEvent(new MouseEvent("mousedown", at));
  button.dispatchEvent(new PointerEvent("pointerup", { ...at, buttons: 0 }));
  button.dispatchEvent(new MouseEvent("mouseup", { ...at, buttons: 0 }));
  button.dispatchEvent(new MouseEvent("click", { ...at, buttons: 0 }));
}

function stateKnown(buttons) {
  // For the probe: does the picker mark the chosen emoji (one button marked chosen)? F490 (12-20): the real picker
  // gives every emoji aria-pressed="false", also the chosen one, so react() asks the message's reactions list instead.
  return buttons.some((b) => chosen(b));
}

function countOf(line, emoji) {
  // How many of this emoji a message's reactions show ("😂 2" -> 2, "😂" -> 1, not there -> 0).
  const at = line.indexOf(emoji);
  if (at < 0) return 0;
  const after = /^\s*(\d+)/.exec(line.slice(at + emoji.length));
  return after ? Number(after[1]) : 1;
}

function chosen(button) {
  // Does the picker mark this emoji as the one already chosen? (aria-pressed, aria-selected or aria-checked)
  return STATE_ATTRS.some((a) => button.getAttribute(a) === "true");
}

function reactionsOf(id) {
  // What the message with this id shows as its reactions now, emoji AND counts ("👍 2"), as one line; looked up
  // again by id because WhatsApp draws a message again after a reaction. A raised count counts as a change.
  const message = messageRows().find((e) => e.getAttribute("data-id") === id);
  const shown = message && $(SELECTORS.messageReactions, message);
  // F490: the reactions under a message are pictures too
  return shown ? plainEmoji(withEmoji(shown) + " " + (shown.getAttribute("aria-label") || "")).replace(/\s+/g, " ") : "";
}

// ---------- react ----------

async function react(group, id, wanted, remove) {
  // React to one message with an emoji from the short list, or take that reaction back. Throws, having changed
  // nothing, when any part isn't found; after the click it checks the reaction really shows (or is gone).
  // 1. the emoji, then the chat (checked by its exact name, and a group) and the message
  const emoji = allowedEmoji(wanted);
  if (!emoji) throw new Error("that emoji isn't one I react with");
  if (!id) throw new Error("I need the message to react to");
  await openChat(group);
  const message = await findMessage(id);
  if (!message) throw new Error("I can't find the message to react to in that chat");
  if (remove) return takeBack(id, emoji, message);  // F490: WhatsApp takes a reaction back from its list
  // 2. an emoji that already shows: the owner's own (nothing to do), or only other people's (the owner's is added).
  // F490 (12-20): the real picker never marks the chosen emoji, so the message's reactions list decides
  if (reactionsOf(id).includes(emoji)) {
    const mine = await ownEntry(id, emoji, message);
    closeMenu();
    if (mine) return { id, emoji, reacted: true, already: true };
    if (mine === null) throw new Error("you may already have reacted with that emoji there, so I left it alone");
  }
  // 3. the reaction button (drawn on hover), then the picker it opens: the buttons that appear after the click
  hoverMessage(message);
  const button = await until(() => reactionButton(message), 2000);
  if (!button) throw new Error("I couldn't find WhatsApp's reaction button");
  const before = reactionsOf(id);
  const known = new Set(clickables());
  click(button);
  const target = await until(() => pickerButton(emoji, known), PICKER_WAIT_MS);
  if (!target) {
    closeMenu();
    throw new Error("I couldn't find that emoji in WhatsApp's reaction picker");
  }
  pressEmoji(target);
  // 4. the postcondition: the message shows the reaction; a raised count counts
  const shown = () => { const now = reactionsOf(id); return now.includes(emoji) && now !== before; };
  let done = await until(shown, 5000);
  closeMenu();  // a picker the page left open is closed (harmless when it already closed itself)
  // F490 (12-20): on the real page the reaction was there but drawn only after the picker closed: looked at again
  if (!done) done = await until(shown, 4000);
  if (!done) {  // what the reactions read before and now: emojis and WhatsApp's own words, never a name
    const emojis = (line) => [...line].filter((c) => /\p{Extended_Pictographic}|\d/u.test(c)).join("") || "none";
    throw new Error(`I clicked the reaction but can't see it on the message (before ${emojis(before)}, now ${emojis(reactionsOf(id))})`);
  }
  return { id, emoji, reacted: true };
}

async function ownEntry(id, emoji, message) {
  // F490 (12-20, the real page): open the reactions under a message (a list of who reacted) and find the owner's own
  // entry ("You … Click to remove") when it shows this emoji. Returns the entry, false when the list has none for
  // this emoji, or null when the list didn't open. The list is left open: the caller closes it (closeMenu).
  const row = messageRows().find((e) => e.getAttribute("data-id") === id) || message;  // drawn again after a reaction
  const bubble = $(SELECTORS.messageReactions, row);
  if (!bubble) return null;
  const known = new Set($$("*"));
  pressEmoji(bubble);
  if (!(await until(() => $(SELECTORS.reactionList), PICKER_WAIT_MS))) return null;
  // the entry is a plain element with those words: the smallest new one; its row's emoji is the nearest one above it
  const entry = await until(() => $$("*").filter((e) => !known.has(e) && !e.closest(SELECTORS.message)
    && REMOVE_WORDS.test(plain(e))).sort((a, b) => plain(a).length - plain(b).length)[0], 1000);
  return entry && entryEmoji(entry) === emoji ? entry : false;
}

function entryEmoji(entry) {
  // The emoji of the row an entry is in: the nearest of its parents (at most 5 up) that shows any emoji, so the
  // emojis of other rows are never read as this one's.
  for (let up = entry, n = 0; up && n < 5; up = up.parentElement, n++) {
    const found = [...plainEmoji(withEmoji(up))].filter((c) => /\p{Extended_Pictographic}/u.test(c)).join("");
    if (found) return found;
  }
  return "";
}

async function takeBack(id, emoji, message) {
  // F490 (12-20, the real page): choosing the same emoji in the picker again doesn't take a reaction back. The
  // owner's way: open the message's reactions and press their own entry. Nothing else is ever pressed.
  // 1. the reaction is drawn a moment after it was made: waited for
  if (!(await until(() => reactionsOf(id).includes(emoji), 3000))) {
    throw new Error("I haven't reacted to that message with that emoji");
  }
  const before = reactionsOf(id);
  // 2. the owner's own entry, pressed; then the emoji is gone or its count dropped
  const entry = await ownEntry(id, emoji, message);
  if (!entry) {
    closeMenu();
    throw new Error(entry === null ? "I couldn't open the message's reactions to take yours back"
                                   : "I haven't reacted to that message with that emoji");
  }
  pressEmoji(entry);
  const gone = await until(() => countOf(reactionsOf(id), emoji) < countOf(before, emoji), 5000);
  closeMenu();  // the reactions list, if it stayed open
  if (!gone) throw new Error("I pressed your reaction but it is still on the message");
  return { id, emoji, reacted: false };
}

// ---------- the probe (probe.js calls it) ----------

function glyph(button) {
  // The button's words only when they are one emoji (a picker's choices); else "" (never names or messages).
  const word = plainEmoji(withEmoji(button));  // F490: a picture's emoji too
  return /^\p{Extended_Pictographic}$/u.test(word) ? word : "";
}

async function reactProbe(message) {
  // Describe, as structure only (test ids, roles, icon words, counts, an emoji glyph; never a label, a name or a
  // message's words), how this message's reaction button and its picker look, so the guesses in selectors.js can be
  // checked on the real page. The picker is the buttons that appear after the click; it is opened, listed and
  // closed: nothing is picked.
  if (!message) return { button: null };
  // F490: what the message shows as reactions (by the selector, and every part whose test id or label says reaction)
  const reactionParts = $$("[data-testid*='reaction'], [aria-label*='eaction']", message)
    .map((e) => ({ shape: shape(e), emoji: [...withEmoji(e)].filter((c) => /\p{Extended_Pictographic}/u.test(c)).join("") }));
  const shownNow = { selector: !!$(SELECTORS.messageReactions, message),
                     reads: [...reactionsOf(message.getAttribute("data-id"))].filter((c) => /\p{Extended_Pictographic}|\d/u.test(c)).join(""),
                     parts: reactionParts.slice(0, 6) };
  hoverMessage(message);
  const button = await until(() => reactionButton(message), 1500);
  if (!button) {
    return { button: null, around: $$("button, [role='button']", message).slice(0, 8)
      .map((b) => ({ shape: shape(b), icons: icons(b) })) };
  }
  const found = { shown: shownNow,
                  button: { shape: shape(button), testId: button.getAttribute("data-testid") || "", icons: icons(button) } };
  const known = new Set(clickables());
  click(button);
  found.opened = !!(await until(() => newButtons(known).length, PICKER_WAIT_MS));
  const fresh = newButtons(known);
  found.picker = $(SELECTORS.reactPicker) ? shape($(SELECTORS.reactPicker)) : "";
  found.pickerButtons = fresh.length;
  found.pickerStateMarked = stateKnown(fresh);
  found.pickerParts = fresh.slice(0, 12).map((b) => ({ shape: shape(b), icons: icons(b), pressed: chosen(b), glyph: glyph(b) }));
  closeMenu();
  await until(() => !newButtons(known).length, 1500);
  return found;
}

// ---------- poll: the newest poll's options and votes (v1.46 part 8, D313) ----------
// NOT yet checked on the real page (R17): the card, its options and their counts are a first guess (selectors.js).
// A read: it clicks nothing but the chat's row.

function pollCardOf(row) {
  // The poll card inside a message: by its test id, else the message has a control labelled "poll" AND at least two
  // checkbox/radio options (one sign alone is not enough: never a text message taken for a poll).
  const byId = $(SELECTORS.pollCard, row);
  if (byId) return byId;
  const marked = $$("[aria-label], [data-icon]", row).some((e) => POLL_WORDS.test(e.getAttribute("aria-label") || "")
    || /poll/.test(e.getAttribute("data-icon") || ""));
  return marked && $$("[role='checkbox'], [role='radio']", row).length >= 2 ? row : null;
}

function optionElements(card) {
  // The poll's option elements: by test id, else its checkbox / radio controls.
  const byId = $$(SELECTORS.pollOption, card);
  return byId.length ? byId : $$("[role='checkbox'], [role='radio']", card);
}

function optionOf(element) {
  // One option as {name, votes, voters}: the name and count parts when found by test id; else the option's words
  // with a trailing number as its count. votes is null when WhatsApp shows none; voters is [] unless names are shown.
  const namePart = $(SELECTORS.pollOptionName, element), countPart = $(SELECTORS.pollOptionCount, element);
  const whole = plain(element);
  const trailing = /^(.*?)\s+(\d{1,4})$/.exec(whole);
  const name = namePart ? plain(namePart) : (trailing ? trailing[1] : whole);
  const counted = countPart ? /\d+/.exec(text(countPart)) : (namePart ? null : trailing && [trailing[2]]);
  const votersPart = $(SELECTORS.pollOptionVoters, element);
  return { name: name.slice(0, 120), votes: counted ? Number(counted[0]) : null,
           voters: votersPart ? plain(votersPart).split(/\s*,\s*/).filter(Boolean).slice(0, 200) : [] };
}

async function poll(group) {
  // The newest poll among the messages drawn in this group: its question and options with their vote counts.
  // {poll: null} when there is none (never a guess); an error when a poll is there but its options aren't read.
  await openChat(group);
  const row = messageRows().reverse().find((r) => pollCardOf(r));
  if (!row) return { poll: null };
  const card = pollCardOf(row);
  const options = optionElements(card).map(optionOf).filter((o) => o.name);
  if (!options.length) throw new Error("I found a poll but couldn't read its options");
  const asked = $(SELECTORS.pollQuestion, card);
  return { poll: { id: row.getAttribute("data-id") || "", question: asked ? plain(asked).slice(0, 200) : "", options } };
}

// ---------- members: the group info panel's member list (v1.46 part 8) ----------
// NOT yet checked on the real page (R17). The panel is opened from the header and ALWAYS closed again by its own
// close button (never Escape: in WhatsApp it closes the chat too). Names are returned only to the daemon, which
// asked for a confirmed group; they are never written to a log.

function infoButton() {
  // The header's way to the group info: a button labelled "Group info" (English, Hindi), else the chat's title,
  // which WhatsApp also opens the info from.
  const header = $(SELECTORS.groupHeader);
  if (!header) return null;
  const labelled = $$("[role='button'], button", header).find((b) => {
    const label = (b.getAttribute("aria-label") || b.getAttribute("title") || "").toLowerCase();
    return INFO_WORDS.some((w) => label.includes(w));
  });
  return labelled || $(SELECTORS.chatTitle, header);
}

function closeButton(panel) {
  // The panel's close button: by its test id or icon, else a button labelled "Close" / "बंद करें".
  const byId = $(SELECTORS.infoClose, panel);
  if (byId) return byId.closest("button, [role='button']") || byId;
  return $$("button, [role='button']", panel).find((b) => ["close", "बंद करें"].includes(
    (b.getAttribute("aria-label") || "").toLowerCase())) || null;
}

async function closeInfo() {
  // Close the group info panel with its own button (a "view all" sub-view may need a second click). true when gone.
  for (let i = 0; i < 3 && $(SELECTORS.infoPanel); i++) {
    const button = closeButton($(SELECTORS.infoPanel));
    if (!button) break;
    click(button);
    await until(() => !$(SELECTORS.infoPanel), 1500);
  }
  return !$(SELECTORS.infoPanel);
}

function memberRows(panel) {
  // The member rows, by their own test id ONLY. A guess from generic list items would also take "Media, links and
  // docs", "Starred messages" or "Exit group" for members, so no marked row = no members (a clear error, R17).
  return $$(SELECTORS.memberRow, panel);
}

function memberName(row) {
  // A member's name as shown: the name part when found by test id, else the row's first line.
  const part = $(SELECTORS.memberName, row);
  const first = text(row).replace(/(wds-)?ic-[a-z0-9-]+/g, " ").split("\n").map((l) => l.trim()).find(Boolean) || "";
  return (part ? plain(part) : first).replace(/\s+/g, " ").trim().slice(0, 100);
}

async function openInfo() {
  // Open the info panel unless it is already open; {panel, opened} (panel null when it never drew). A panel the
  // owner had open is read but never closed (opened: false). Whether it IS the group info (and not a search or
  // starred-messages drawer) is checked by the caller through its marked member rows.
  const already = $(SELECTORS.infoPanel);
  if (already) return { panel: already, opened: false };
  const button = infoButton();
  if (!button) return { panel: null, opened: false };
  click(button);
  return { panel: await until(() => $(SELECTORS.infoPanel), 3000), opened: true };
}

async function members(group) {
  // The group's member names (the owner's own row left out), then the panel closed again in every case.
  await openChat(group);
  let opened = false, result;
  try {
    const info = await openInfo();
    opened = info.opened;  // only a panel this command opened is closed again
    if (!info.panel) throw new Error("I couldn't read the group's members");
    // marked member rows must be drawn: a drawer without them is not the group info (search, starred messages ...)
    const first = await until(() => memberRows($(SELECTORS.infoPanel) || info.panel).length, 3000);
    if (!first) throw new Error("I couldn't read the group's members");
    // a long list ends with a "view all" row: opened once so the whole list is drawn
    const more = $$("button, [role='button'], [role='listitem']", info.panel).find((e) =>
      plain(e).length < 40 && VIEW_ALL_WORDS.test(plain(e)));
    if (more) {
      click(more);
      await until(() => memberRows($(SELECTORS.infoPanel) || info.panel).length > first, 2000);
    }
    const names = memberRows($(SELECTORS.infoPanel) || info.panel).map(memberName)
      .filter((n) => n && !YOU_WORDS.includes(n.toLowerCase()));
    const unique = [...new Map(names.map((n) => [key(n), n])).values()].slice(0, 1024);
    result = { members: unique };
    return result;
  } finally {
    // a panel that won't close is reported (the chat is closed after by handle()), never left silently
    if (opened && !(await closeInfo()) && result) result.panel_left_open = true;
  }
}

// ---------- the probe's part: structure only (probe.js calls them) ----------

function pollProbe(rows) {
  // Describe the newest poll's parts as structure (test ids, roles, icon words, counts; never its question, an option
  // or a name) so the guesses in selectors.js can be checked on the real page.
  const row = rows.slice().reverse().find((r) => pollCardOf(r));
  if (!row) return { found: false };
  const card = pollCardOf(row), options = optionElements(card);
  return { found: true, card: shape(card), inside: insideOf(card), icons: icons(card),
    byTestId: !!$(SELECTORS.pollCard, row), question: $(SELECTORS.pollQuestion, card) ? "by test id" : "none",
    options: options.length, optionParts: options.slice(0, 4).map((o) => ({ shape: shape(o), icons: icons(o),
      namePart: !!$(SELECTORS.pollOptionName, o), countPart: !!$(SELECTORS.pollOptionCount, o),
      votersPart: !!$(SELECTORS.pollOptionVoters, o), parsedVotes: optionOf(o).votes !== null })) };
}

async function infoProbe() {
  // Describe the group info panel and its member list as structure only (no names), opened and closed again.
  const button = infoButton();
  if (!button) return { button: null };
  let opened = false;
  try {
    const info = await openInfo();
    opened = info.opened;
    if (!info.panel) return { button: shape(button), opened: false };
    const rows = memberRows(info.panel), close = closeButton(info.panel);
    return { button: shape(button), opened: true, panel: shape(info.panel), memberRows: rows.length,
      byTestId: !!$(SELECTORS.memberRow, info.panel), rowParts: rows.slice(0, 3).map((r) => ({ shape: shape(r),
        icons: icons(r), namePart: !!$(SELECTORS.memberName, r) })), viewAll: !!$$("button, [role='button'], [role='listitem']",
        info.panel).find((e) => plain(e).length < 40 && VIEW_ALL_WORDS.test(plain(e))), close: close ? shape(close) : "" };
  } finally {
    if (opened) await closeInfo();
  }
}

// ---------- housekeeping: mute, pin, archive, mark read (v1.46 part 10, D313) ----------
// NOT yet checked on the real page (R17): the row's menu button, its items (found by their words, English only) and the
// marks a row shows are a first guess (selectors.js). The action itself only rearranges the owner's list, but opening the chat for the guard marks it read, which others can see. The
// chat is opened first (the group-only guard of openChat), closed again, and its row is the one acted on; a missing
// menu or item is a clear error and nothing is clicked. Every action is checked on the row afterwards.

const OPPOSITE = { mute: "unmute", unmute: "mute", pin: "unpin", unpin: "pin", archive: "unarchive",
  unarchive: "archive", read: "unread", unread: "read" };
const ALREADY = { mute: "muted", unmute: "not muted", pin: "pinned", unpin: "not pinned", archive: "archived",
  unarchive: "not archived", unread: "marked unread" };  // what the chat already is when the menu offers the opposite

function listRow(name) {
  // The chat-list row with exactly this name (not a search result), or null. F447: the search's results are drawn in
  // the chat list itself, so while they show there is no list row to find, and a message row is never a chat's.
  if (searchShowing()) return null;
  return mainRows().find((r) => isChatRow(r) && rowInfo(r).name === name) || null;
}

function rowMenuItem(doing) {
  // One item of the open row menu, by its exact words (icon words taken out), or null.
  return menuItems().find((item) => ROW_MENU_WORDS[doing].includes(plain(item).toLowerCase())) || null;
}

function rowMenuOpen() {
  // Is the open menu a chat row's (it holds one of the eight items)? Never a message's or the chat's own menu.
  return menuItems().length > 0 && Object.keys(ROW_MENU_WORDS).some((d) => rowMenuItem(d));
}

async function openRowMenu(row) {
  // Open the row's menu: hover the row, then click its menu button (drawn on hover). True when a row menu is open.
  for (const type of ["mouseover", "mouseenter", "mousemove"]) {
    row.dispatchEvent(new MouseEvent(type, { bubbles: true, view: window }));
  }
  const button = await until(() => $(SELECTORS.rowMenuButton, row), 1500);
  if (!button) return false;
  click(button.closest("button, [role='button']") || button);
  return !!(await until(rowMenuOpen, 2000));
}

async function closeRowMenu() {
  // Close an open row menu by clicking the empty chat list (never Escape, and never a row).
  const scroller = $(SELECTORS.chatListScroller);
  if (scroller && menuItems().length) click(scroller);
  await until(() => menuItems().length === 0, 1500);
}

function rowShows(name, doing, listedBefore, searched) {
  // Does the row now show the result of `doing`? true, false, or null when it cannot be told (the postcondition; the
  // row is found again, WhatsApp redraws it). A row not drawn in the list is looked for in the search results the
  // action was done from; "gone from the list" proves an archive only when the row WAS in the list before the click,
  // and a chat that comes back to the list may be below the drawn part: then it is unknown, never a guess.
  const row = listRow(name) || (searched ? findRow(name) : null);
  const mark = { mute: [SELECTORS.rowMuted, true], unmute: [SELECTORS.rowMuted, false],
    pin: [SELECTORS.rowPinned, true], unpin: [SELECTORS.rowPinned, false] }[doing];
  if (mark) return !!row && !!$(mark[0], row) === mark[1];
  if (doing === "read") return !!row && rowInfo(row).unread === 0;
  if (doing === "unread") return !!row && rowInfo(row).unread > 0;
  if (doing === "archive") return listedBefore ? !listRow(name) : (listRow(name) ? false : null);
  return listRow(name) ? true : (searched ? null : false);  // unarchive: it is in the list again
}

async function chooseMute(hours) {
  // The mute window: choose how long, then press its Mute button. Throws, with the window closed by its Cancel,
  // when a part isn't found.
  const words = MUTE_CHOICES[hours];
  const window_ = await until(() => dialogs()[0], 3000);
  const choice = window_ && $$("[role='radio'], [role='button'], button, label", window_)
    .find((e) => words.includes(plain(e).toLowerCase()));
  const confirm = window_ && $$("button, [role='button']", window_)
    .find((b) => MUTE_CONFIRM.includes(plain(b).toLowerCase()));
  if (!choice || !confirm) {
    if (window_) cancelDialog();
    throw new Error("I couldn't find WhatsApp's mute window or its choices");
  }
  click(choice);
  click(confirm);
}

async function tidyChat(group, doing, hours, keepOpen) {
  // Do one housekeeping action on this group's chat row and check the row shows it. Throws, having changed nothing,
  // when the row, its menu or the item isn't found, or the chat is already as asked.
  if (!ROW_MENU_WORDS[doing]) throw new Error("I don't know that chat action");
  if (doing === "mute" && !(hours in MUTE_CHOICES)) throw new Error("WhatsApp mutes for 8 hours, 1 week or always");
  // 1. the guard: the chat is opened (exactly one row of that name, and a group), then closed so its row can be used
  // (keepOpen: the owner has this chat open, as when Jarvis puts an archived group back; it is not closed, D315)
  await openChat(group);
  if (!keepOpen) await closeChat({ groups: [group] });
  // 2. its row: in the list, or (an archived chat) among the search results
  let row = listRow(group), searched = false;
  if (!row) {
    typeInSearch(group);
    searched = true;
    row = await until(() => findRow(group), 4000);
  }
  let already = false, confirmed = true;
  const listedBefore = !!listRow(group);  // was the row drawn in the list itself (not only in the search results)?
  try {
    if (!row) throw new Error("I can't find that chat's row in WhatsApp's list");
    if (!(await openRowMenu(row))) throw new Error("I couldn't open the chat's menu in WhatsApp");
    // 3. the item; its opposite shown instead means the chat is already as asked (read: opening it just did that)
    const item = rowMenuItem(doing);
    if (!item) {
      const opposite = !!rowMenuItem(OPPOSITE[doing]);
      if (!opposite) throw new Error("I couldn't find that item in the chat's menu");
      if (doing !== "read") throw new Error("that chat is already " + ALREADY[doing]);
      already = true;
    } else {
      click(item);
      if (doing === "mute") await chooseMute(hours);
    }
    // 4. the postcondition, on the row as drawn now (the search stays up until it has been looked at)
    const shows = () => rowShows(group, doing, listedBefore, searched);
    if (!(await until(() => shows() === true, 5000))) {
      if (shows() === false) throw new Error("I clicked it but can't see the change on the chat's row");
      confirmed = false;  // not drawn in the list: done as far as the click goes, but not seen
    }
  } finally {
    if (searched) typeInSearch("");
    await closeRowMenu();
  }
  const answer = { group, do: doing, done: true, confirmed };
  return already ? { ...answer, already: true } : answer;
}

async function rowMenuProbe(group) {
  // Describe the chat row's menu as structure only (the button's shape, how many items, which of the eight actions
  // were found, each item's icon words; never a chat's name or words): opened, listed and closed, nothing picked.
  const row = listRow(group);
  if (!row) return { row: false };
  const opened = await openRowMenu(row);
  const found = {};
  for (const doing of Object.keys(ROW_MENU_WORDS)) found[doing] = !!rowMenuItem(doing);
  const button = $(SELECTORS.rowMenuButton, row);
  const result = { row: true, button: button ? shape(button) : "", opened, items: menuItems().length, found,
    itemParts: menuItems().slice(0, 10).map((i) => ({ shape: shape(i), icons: icons(i) })),
    marks: { muted: !!$(SELECTORS.rowMuted, row), pinned: !!$(SELECTORS.rowPinned, row) } };
  await closeRowMenu();
  return result;
}
