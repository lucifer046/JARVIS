// Jarvis for WhatsApp: sending (v1.19 parts 5–6, whatsapp.md §6). Loaded after content.js into the same page
// context, so it uses that file's helpers (openChat, until, click, scrollerOf, $, $$, text, plain, icons).
//
// Commands, each asked by Jarvis only after the owner said yes to a read-back (the safety gate):
//   send(group, text, reply_to, dry, tags)  type the text (lines kept, as a quoted reply when reply_to is given)
//                                     and send it. Answers {id, status: sent | pending | unconfirmed, checked,
//                                     detail, text}. dry = type it, check it, then clear the box: nothing is sent.
//                                     tags = people to @mention first (F142): each picked from WhatsApp's own list
//                                     of the group's members (clicked); "all" = WhatsApp's @all row, or the
//                                     plain words "@all" when the group has none (then listed in plain_tags)
//   (delete_own and edit_own live in editing.js, probe_send in probe.js)
//
// Rules that keep a wrong send from happening:
//   - the group was checked against the allowed list in content.js before this runs;
//   - the chat's text box must be empty and no reply be open: the owner may be typing there, never touched;
//   - the typed text is read back from the box (its words and lines) before Send; a difference clears it;
//   - once Send was pressed this never throws: it answers what it saw ("unconfirmed" + a detail), so Jarvis
//     says "it may have been sent" instead of "failed" (a "failed" invites a second, duplicate send);
//   - no Escape key is sent during a send: in WhatsApp it also closes the open chat. (content.js closes the
//     chat on purpose once the send is over, F237.)
// Lesson from the first live sends (2026-11-16): WhatsApp draws icons as words ("wds-ic-send-filled") and its
// own messages carry other test ids than received ones, so controls are found by icon words too, and texts are
// compared by their letters and digits only (emoji, quote styles and *bold* marks don't matter).

/* global SELECTORS, MENU_WORDS, TICK_WORDS, openChat, openChatName, until, click, scrollerOf, isOwn, tickMarks, $, $$,
   text, plain, icons, key, ClipboardEvent, PointerEvent, DataTransfer, InputEvent, dialogs, dialogWords, cancelDialog,
   selectModeButton, leaveSelectMode */

const MAX_TEXT = 4000;  // WhatsApp's own limit is far higher; a longer text here is a mistake

// ---------- comparing texts ----------

function lines(value) {
  // A text as its non-empty lines, each with its spacing tidied.
  return String(value).split("\n").map((l) => l.replace(/\s+/g, " ").trim()).filter(Boolean);
}

function letters(value) {
  // Only the letters and digits, lower case: what two texts are compared by.
  return String(value).normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
}

function same(shown, meant) {
  // Does the text shown in WhatsApp say what was meant? Same letters and digits, and (for more than one line)
  // the same number of lines. Emoji, quotes, spacing and formatting marks may differ.
  const many = lines(meant).length;
  return letters(shown) === letters(meant) && (many < 2 || lines(shown).length === many);
}

function difference(shown, meant) {
  // What differed, without the texts themselves (for the log): lengths and line counts.
  return `the box had ${letters(shown).length} letters in ${lines(shown).length} lines, ` +
         `the message ${letters(meant).length} in ${lines(meant).length}`;
}

// ---------- the chat's parts ----------

function editor() {
  // The editable part of the chat's text box (WhatsApp's box is a contenteditable editor).
  const box = $(SELECTORS.composer);
  if (!box) return null;
  return box.isContentEditable ? box : $("[contenteditable='true']", box) || box;
}

function footer() {
  // The area under the messages: the text box and, while replying, the quoted message above it.
  const box = $(SELECTORS.composer);
  return box ? box.closest("footer") || box.parentElement : null;
}

function replyOpen() {
  // Is a quoted reply waiting above the text box?
  const area = footer();
  return !!(area && $(SELECTORS.messageQuote, area));
}

function sendButton() {
  // The Send button: by its test id or icon attribute, or a button in the footer showing a "send" icon word.
  const found = $(SELECTORS.sendButton);
  if (found) return found.closest("button, [role='button']") || found;
  const area = footer() ? footer().parentElement : document;
  return $$("button, [role='button']", area).find((b) => icons(b).some((i) => /(^|-)send(-|$)/.test(i))) || null;
}

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function selectInside(box, toEnd) {
  // Put the page's selection inside the box: all of its contents, or a caret at its end.
  const range = document.createRange();
  range.selectNodeContents(box);
  if (toEnd) range.collapse(false);
  window.getSelection().removeAllRanges();
  window.getSelection().addRange(range);
}

function backspace(box) {
  // One Backspace press as WhatsApp's editor sees it (it acts on keydown, then on the beforeinput event).
  box.dispatchEvent(new KeyboardEvent("keydown", { key: "Backspace", code: "Backspace", keyCode: 8, which: 8,
                                                   bubbles: true, cancelable: true }));
  box.dispatchEvent(new InputEvent("beforeinput", { inputType: "deleteContentBackward", bubbles: true, cancelable: true }));
}

// ways to empty WhatsApp's editor, tried in this order until one works (CLEARED_BY says which did, for the log)
const CLEARERS = {
  "select and delete": async (box) => { selectInside(box, false); await pause(100); document.execCommand("delete"); },
  "select and type nothing": async (box) => { selectInside(box, false); await pause(100); document.execCommand("insertText", false, ""); },
  "backspace keys": async (box) => {
    selectInside(box, true);
    await pause(100);
    for (let left = text(box).length + 20; left > 0 && text(box); left--) backspace(box);
  },
  "delete one by one": async (box) => {
    selectInside(box, true);
    await pause(100);
    for (let left = text(box).length + 20; left > 0 && text(box); left--) document.execCommand("delete");
  },
};
let CLEARED_BY = "";

async function clearBox(box) {
  // Empty the message box (never the whole page): each way in CLEARERS in turn until the box is empty. Live
  // 2026-11-17: WhatsApp's editor ignored "select all + delete"; the way that works is remembered in CLEARED_BY.
  for (const [name, clear] of Object.entries(CLEARERS)) {
    if (!text(box)) return;
    click(box);
    box.focus();
    await clear(box);
    if (await until(() => !text(box), 600) !== null || !text(box)) {
      CLEARED_BY = name;
      return;
    }
  }
}

function shiftEnter(box) {
  // A new line in the box (Enter alone would send).
  box.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13,
                                                   shiftKey: true, bubbles: true, cancelable: true }));
}

async function focusBox(box) {
  // Put the cursor in the message box and check it is there: after opening a chat through the search box, the
  // cursor stays in the search box and typing went nowhere (live, 2026-11-16).
  return until(() => {
    click(box);
    box.focus();
    const active = document.activeElement;
    return active === box || box.contains(active);
  }, 2000);
}

async function typeLines(box, message) {
  // Put the text in the box. One line: typed (insertText). Several lines: handed over as a paste event, which
  // WhatsApp's editor turns into real line breaks (live 2026-11-17: a pressed Shift+Enter lost the first line).
  // The text travels inside the event itself: the system clipboard is never touched.
  if (String(message).includes("\n")) {
    const data = new DataTransfer();
    data.setData("text/plain", String(message));
    const pasted = box.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }));
    if (!pasted || text(box)) return;  // the editor took the paste (it cancels the event and inserts the text itself)
  }
  const all = String(message).split("\n");
  for (let i = 0; i < all.length; i++) {
    if (all[i]) document.execCommand("insertText", false, all[i]);
    if (i < all.length - 1) {
      const before = text(box).split("\n").length;
      shiftEnter(box);
      // if the editor ignored the key, ask it for a line break directly
      if (!(await until(() => text(box).split("\n").length > before, 300))) document.execCommand("insertLineBreak");
    }
  }
}

// ---------- messages ----------

function messageRows() {
  // Every drawn message element (each carries a data-id).
  return $$(SELECTORS.message);
}

function newAfter(before, lastBefore) {
  // The messages that weren't there before Send, drawn BELOW the newest one that was (WhatsApp also draws older
  // messages while a chat opens: one of those was taken for the sent one, live 2026-11-17), and that aren't
  // someone else's (yours, or not yet marked: a just-sent bubble may draw its tail and ticks a moment later).
  const below = (e) => !lastBefore || !lastBefore.isConnected
    || !!(lastBefore.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING);
  return messageRows().filter((e) => !before.has(e.getAttribute("data-id") || "") && below(e) && isOwn(e) !== false);
}

function toNewest() {
  // Scroll the chat to its newest messages (where a just-sent or the last own message is).
  const panel = $(SELECTORS.messages);
  if (panel) { const box = scrollerOf(panel); box.scrollTop = box.scrollHeight; }
}

function shownText(element) {
  // A message's own words as drawn: its text part that is NOT inside the message it quotes (a reply draws the
  // quoted words first: "Sure" was read for a whole reply, live 2026-11-17), else everything in it without icon
  // words and its time (enough to compare letters with what was sent).
  const quote = $(SELECTORS.messageQuote, element);
  const part = $$(SELECTORS.messageText, element).find((e) => !(quote && quote.contains(e)));
  return part ? text(part) : plain(element).replace(/\d{1,2}[:.]\d{2}(\s?[ap]m)?/gi, " ");
}

function ticked(element) {
  // Has WhatsApp marked the message sent (one or two ticks)? Its icon, or its label ("Sent", "Delivered",
  // "Read"); a clock ("Pending", msg-time) means not yet.
  if ($(SELECTORS.messageSent, element) || icons(element).some((i) => /msg-(dbl)?check/.test(i))) return true;
  return tickMarks(element).some((m) => TICK_WORDS.test(m) || /msg-(dbl)?check|ic-read\b|ic-delivered\b/.test(m));
}

async function findMessage(id) {
  // The drawn element of the message with this id, scrolling up for older ones; null if it can't be found.
  const panel = $(SELECTORS.messages);
  if (!panel) return null;
  const box = scrollerOf(panel);
  const look = () => messageRows().find((e) => e.getAttribute("data-id") === id) || null;
  for (let pass = 0; pass < 10 && !look(); pass++) {
    const first = $(SELECTORS.message);
    const firstId = first ? first.getAttribute("data-id") : "";
    box.scrollTop = 0;
    const more = await until(() => { const f = $(SELECTORS.message); return f && f.getAttribute("data-id") !== firstId; }, 2500);
    if (!more) break;  // the start of the chat
  }
  const found = look();
  if (found) found.scrollIntoView({ block: "center" });
  return found;
}

// ---------- a message's menu ----------

function menuItems() {
  // The items of the open menu (drawn anywhere on the page while it is open).
  return $$(SELECTORS.menuItem);
}

function menuItem(name) {
  // One item of the open menu: by its id, its words (English, Hindi; icon words taken out), or its icon word.
  const byId = $(SELECTORS[name]);
  if (byId) return byId.closest("li, [role='menuitem'], [role='button']") || byId;
  const words = MENU_WORDS[name] || [];
  const icon = { menuReply: /(^|-)reply(-|$)/, menuDelete: /(^|-)delete(-|$)/, menuEdit: /(^|-)edit(-|$)/ }[name];
  return menuItems().find((item) => words.includes(plain(item).toLowerCase()))
    || (icon ? menuItems().find((item) => icons(item).some((i) => icon.test(i))) : null) || null;
}

function messageMenuOpen() {
  // Is the open menu a MESSAGE's menu (it has Reply or Delete)? A right-click elsewhere opens the chat's own
  // menu (Contact info, Search, Close chat …), which must never be used.
  return !!(menuItem("menuReply") || menuItem("menuDelete"));
}

function closeMenu() {
  // Close an open menu by clicking an empty part of the message panel (never Escape: it closes the chat).
  const panel = $(SELECTORS.messages);
  if (panel) click(panel);
}

function hoverMessage(message) {
  // Move the mouse over a message's bubble, so its hover-only buttons are drawn; returns the bubble.
  const bubble = $("[data-pre-plain-text]", message) || message.firstElementChild || message;
  for (const type of ["mouseover", "mouseenter", "mousemove"]) {
    bubble.dispatchEvent(new MouseEvent(type, { bubbles: true, view: window }));
  }
  return bubble;
}

async function openMenu(message, waitMs = 1500) {
  // Open a message's menu: hover it and click its arrow, or right-click its bubble. True when a MESSAGE menu is
  // open (a chat menu that opened instead is closed again). waitMs: how long each way waits for the menu.
  const bubble = hoverMessage(message);
  const arrow = await until(() => $(SELECTORS.messageMenuButton, message)
    || $$("button, [role='button']", message).find((b) => icons(b).some((i) => /chevron|down-context|menu/.test(i))), waitMs);
  if (arrow) {
    click(arrow.closest("button, [role='button']") || arrow);
    if (await until(messageMenuOpen, waitMs)) return true;
  }
  bubble.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true, view: window, button: 2 }));
  if (await until(messageMenuOpen, waitMs)) return true;
  if (menuItems().length) closeMenu();
  return false;
}

async function pick(message, name, refind) {
  // Open a message's menu and pick one item ("menuReply", "menuDelete", "menuEdit"). refind: finds the message
  // again. F136 (11-23 15:51): the menu of a message sent 25 s earlier didn't open; WhatsApp had drawn that
  // bubble again, so the element in hand was stale. One more try on the message found again, waiting longer.
  let opened = await openMenu(message);
  if (!opened && refind) {
    const again = await refind();
    opened = !!again && await openMenu(again, 3000);
  }
  if (!opened) throw new Error("I couldn't open the message's menu");
  const item = menuItem(name);
  if (!item) {
    closeMenu();
    const word = (MENU_WORDS[name] || [name])[0];
    throw new Error(name === "menuEdit"
      ? "the message's menu has no Edit (WhatsApp allows edits only for about 15 minutes after sending)"
      : `the message's menu has no "${word}" item that I recognise`);
  }
  click(item);
}

// ---------- send ----------

async function send(group, message, replyTo, dry, tags) {
  // Send `message` to the group (as a reply to `replyTo` when given), after @mentions of `tags` (F142). With dry,
  // type and check it, then empty the box: {dry: true, lines, sendButton, emptied, typed}.
  // 1. what may be sent at all
  if (!message.trim()) throw new Error("there's nothing to send");
  if (message.length > MAX_TEXT) throw new Error("that message is too long");
  // 2. open the group (checked by its exact name) and make sure the owner isn't typing there
  await openChat(group);
  let box = editor();
  if (!box) throw new Error("WhatsApp changed its page: the text box isn't there");
  if (text(box) || replyOpen()) throw new Error("you have unsent text or a reply open in that chat, so I left it alone");
  // 3. the quoted reply: the exact message, or nothing is sent
  if (replyTo) {
    const original = await findMessage(replyTo);
    if (!original) throw new Error("I can't find the message to reply to in that chat");
    await pick(original, "menuReply");
    if (!(await until(replyOpen, 3000))) throw new Error("WhatsApp didn't open the reply");
    box = editor() || box;  // opening the reply may draw the box again: use the one on the page now
  }
  // 4. type it (once more if nothing landed), then read its words and lines back from the box before sending
  toNewest();
  const drawn = messageRows();
  const before = new Set(drawn.map((e) => e.getAttribute("data-id")));
  const lastBefore = drawn[drawn.length - 1] || null;
  if (!(await focusBox(box))) throw new Error("I couldn't put the cursor in WhatsApp's message box");
  // the @mentions first (each one picked from WhatsApp's list); `typed` = everything the message will show
  const mentioned = await typeMentions(box, tags || []);
  const prefix = mentioned.shown;
  const typed = prefix ? `${prefix} ${message}` : message;
  await typeLines(box, message);
  if (!(await until(() => text(box), 1000)) && (await focusBox(box))) await typeLines(box, message);
  if (!(await until(() => same(text(box), typed), 2000))) {
    const why = difference(text(box), typed);
    await clearBox(box);
    throw new Error(`the text in WhatsApp's box didn't match (${why}), so I cleared it and sent nothing`);
  }
  const button = await until(sendButton, 2000);
  if (dry) {  // testing: everything up to Send, then the box is emptied
    await clearBox(box);
    return { dry: true, lines: lines(message).length, sendButton: !!button, emptied: !text(box), typed,
             plain_tags: mentioned.plain };
  }
  // 5. send: the Send button, or Enter in the box when the button isn't found. From here on, never throw.
  if (button) click(button);
  else box.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true }));
  // 6. the postcondition: a NEW message below the old ones with these words (waited for first); only after that
  // wait, a new one the bubble says is yours (its words unreadable). Then its tick.
  const match = () => newAfter(before, lastBefore).find((e) => same(shownText(e), typed));
  const appeared = (await until(match, 8000))
    || (await until(() => newAfter(before, lastBefore).find((e) => isOwn(e) === true), 2000));
  if (!appeared) {
    const fresh = newAfter(before, lastBefore).length;
    return { id: "", status: "unconfirmed", checked: false, text: typed, plain_tags: mentioned.plain,
             detail: `no new message of yours appeared (the box ${text(box) ? "still has text" : "is empty"}; ` +
                     `${messageRows().length} messages drawn, ${fresh} new)` };
  }
  const mine = match() || appeared;
  const checked = same(shownText(mine), typed);
  const tick = await until(() => ticked(mine), 15000);
  return { id: mine.getAttribute("data-id"), status: tick ? "sent" : "pending", checked, text: typed,
           plain_tags: mentioned.plain,
           detail: checked ? "" : `a new message of yours appeared, but its text read back differently ` +
                                  `(${difference(shownText(mine), typed)})` };
}

// ---------- @mentions (F142, F144) ----------
//
// WhatsApp opens a list of the group's people when "@" is typed in the box; a mention is real (blue, notifies)
// only when a row of that list is CLICKED. F144 (11-23 17:28): "@all" was typed but WhatsApp's @all row was never
// clicked, and the send still said done. The rows were looked for only by a few roles inside the open chat and named
// by their whole text ("@all Notify everyone …" never equals "all"). Now the list is found by what APPEARED after
// "@" (any clickable part, anywhere on the page), the @all row by its words, and nothing is sent when the list
// can't be seen or a click doesn't take.

const EVERYONE = /(^|[\s@])(all|everyone|सभी|सब)(?=$|[\s,.:])/i;  // WhatsApp's own @all row, by its words
// what a row of the list may be marked with (WhatsApp changes these; any one is enough)
const ROW_PARTS = "[role='option'], [role='listitem'], [role='button'], [role='row'], [role='menuitem'], " +
                  "[role='gridcell'], [tabindex], [aria-selected]";

function mentionRows(before) {
  // The rows of the people list: clickable parts that were NOT on the page before "@" was typed (`before`), drawn,
  // with words, and outside the box, the messages, the chat list and the chat's header; the innermost ones.
  const box = $(SELECTORS.composer);
  const outside = (e) => !(box && (box.contains(e) || e.contains(box))) && !e.closest(SELECTORS.messages)
    && !e.closest(SELECTORS.chatListScroller) && !e.closest("header");
  const fresh = $$(ROW_PARTS).filter((e) => !before.has(e) && e.getClientRects().length && plain(e) && outside(e));
  return fresh.filter((e) => !fresh.some((other) => other !== e && e.contains(other) && plain(other)));
}

function optionName(row) {
  // A row's name: its title, else its first piece of words (a row also shows a second line: a status or "~name").
  const titled = row.hasAttribute("title") ? row : $("[title]", row);
  if (titled && titled.getAttribute("title").trim()) return titled.getAttribute("title").trim();
  const first = $$("*", row).find((e) => !e.children.length && plain(e));
  return plain(first || row);
}

function pickOption(rows, name, everyone) {
  // The one row for this name, tried in order: the same whole name; a name with this as one of its words
  // ("Rahul" -> "Rahul Kumar", not "Rahulika Rao"); a name starting with it. The first step that finds rows
  // decides: one row = it; several = their names, to ask about; none = null. everyone: the @all row.
  if (everyone) return rows.find((r) => EVERYONE.test(plain(r))) || null;
  const wanted = key(name);
  const steps = [
    (r) => key(optionName(r)) === wanted,
    (r) => optionName(r).split(/\s+/).some((w) => key(w) === wanted),
    (r) => key(optionName(r)).startsWith(wanted),
  ];
  for (const fits of steps) {
    const found = rows.filter(fits);
    if (found.length === 1) return found[0];
    if (found.length > 1) return found.map(optionName);
  }
  return null;
}

function choose(row) {
  // Click a row the way a hand does: the pointer moves onto it (that also highlights it), then down, up, click.
  for (const type of ["mouseover", "mouseenter", "mousemove"]) {
    row.dispatchEvent(new MouseEvent(type, { bubbles: true, view: window }));
  }
  for (const type of ["pointerdown", "mousedown", "pointerup", "mouseup", "click"]) {
    const make = type.startsWith("pointer") && typeof PointerEvent === "function" ? PointerEvent : MouseEvent;
    row.dispatchEvent(new make(type, { bubbles: true, cancelable: true, view: window, button: 0 }));
  }
}

async function typeMentions(box, tags) {
  // Make each tag a real mention: type "@", wait for WhatsApp's people list, type the name, CLICK its row.
  // "all": WhatsApp's @all row when the group has it; when the list shows but has no @all row, the plain words
  // "@all" stay (the owner's rule, 2026-11-23). Never a guess, never a silent skip: no list after "@", no such
  // person, two of them, or a click that doesn't take -> the box is cleared and nothing is sent.
  // Returns {shown: what the box shows so far ("@Rahul Kumar @all"), plain: tags left as plain words}.
  const plainWords = [];
  for (const tag of tags.map((t) => String(t).trim().replace(/^@/, "")).filter(Boolean)) {
    const everyone = EVERYONE.test(tag);
    const stop = async (why) => { await clearBox(box); throw new Error(`${why}, so I sent nothing`); };
    // 1. "@" alone: the list of everyone in the group must appear (proof the list can be seen at all)
    if (text(box) && !/\s$/.test(box.textContent || "")) document.execCommand("insertText", false, " ");
    const before = new Set($$(ROW_PARTS));
    document.execCommand("insertText", false, "@");
    if (!(await until(() => mentionRows(before).length, 3000))) {
      await stop(`WhatsApp didn't show its list of people after "@" for ${everyone ? "@all" : tag}`);
    }
    // 2. the name narrows the list; the one row that fits is picked
    document.execCommand("insertText", false, everyone ? "all" : tag);
    const found = await until(() => pickOption(mentionRows(before), tag, everyone), 2500);
    if (Array.isArray(found)) {
      await stop(`several people in that group match "${tag}" (${found.slice(0, 5).join(", ")}); say which one`);
    }
    if (!found && !everyone) await stop(`I can't find anyone called "${tag}" in that group's list`);
    if (!found) {  // the list showed, but this group has no @all for you: "@all" stays as words
      plainWords.push("all");
      continue;
    }
    // 3. click it; the list closes when WhatsApp took it (a row still there = the click didn't take)
    choose(found);
    if (!(await until(() => !found.isConnected || !found.getClientRects().length, 1500))) {
      await stop(`I clicked ${everyone ? "@all" : optionName(found)} in WhatsApp's list but it didn't take`);
    }
  }
  const shown = text(box).trim();
  if (shown && !/\s$/.test(box.textContent || "")) document.execCommand("insertText", false, " ");
  return { shown, plain: plainWords };
}

// ---------- clear_box: empty a chat's message box (the usertest's test chat only; the daemon allows no other) ----------

async function clearChatBox(group) {
  // Empty the message box of the test chat (a try that stopped may leave text there). Answers {emptied}.
  await openChat(group);
  const box = editor();
  if (!box) throw new Error("WhatsApp changed its page: the text box isn't there");
  await clearBox(box);
  return { emptied: !text(box), by: CLEARED_BY };
}

// ---------- last_own: the owner's newest message in a chat (typed by them or sent by Jarvis) ----------

async function lastOwn(group) {
  // The newest message of the owner's in the group, for "delete the last message I sent": its id, words and
  // WhatsApp time, so Jarvis can read it back and check its age. {found: false} when none is drawn.
  await openChat(group);
  toNewest();
  await until(() => messageRows().length > 0, 3000);
  const mine = messageRows().filter((e) => isOwn(e) === true).pop();
  if (!mine) return { found: false };
  const header = $("[data-pre-plain-text]", mine);
  const when = header ? (/^\[([^\]]+)\]/.exec(header.getAttribute("data-pre-plain-text") || "") || [])[1] || "" : "";
  return { found: true, id: mine.getAttribute("data-id") || "", text: lines(shownText(mine)).join("\n").slice(0, 500),
           time: when };
}
