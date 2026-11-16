// Jarvis for WhatsApp: sending (v1.19 parts 5–6, whatsapp.md §6). Loaded after content.js into the same page
// context, so it uses that file's helpers (openChat, until, click, scrollerOf, $, $$, text, plain, icons).
//
// Commands, each asked by Jarvis only after the owner said yes to a read-back (the safety gate):
//   send(group, text, reply_to, dry)  type the text (lines kept, as a quoted reply when reply_to is given) and
//                                     send it. Answers {id, status: sent | pending | unconfirmed, checked, detail}.
//                                     dry = type it, check it, then clear the box: nothing is sent (testing)
//   delete_own(group, message)        "Delete for everyone" on one of the owner's own messages
//   probe_send(group)                 how the chat's sending parts and messages are built: test ids, roles,
//                                     icon names, counts and lengths only; never message text or names
//
// Rules that keep a wrong send from happening:
//   - the group was checked against the allowed list in content.js before this runs;
//   - the chat's text box must be empty and no reply be open: the owner may be typing there, never touched;
//   - the typed text is read back from the box (its words and lines) before Send; a difference clears it;
//   - once Send was pressed this never throws: it answers what it saw ("unconfirmed" + a detail), so Jarvis
//     says "it may have been sent" instead of "failed" (a "failed" invites a second, duplicate send);
//   - no Escape key is ever sent to the page: in WhatsApp it also closes the open chat.
// Lesson from the first live sends (2026-11-16): WhatsApp draws icons as words ("wds-ic-send-filled") and its
// own messages carry other test ids than received ones, so controls are found by icon words too, and texts are
// compared by their letters and digits only (emoji, quote styles and *bold* marks don't matter).

/* global SELECTORS, MENU_WORDS, TICK_WORDS, openChat, openChatName, until, click, scrollerOf, isOwn, tickMarks, $, $$,
   text, plain, icons, ClipboardEvent, DataTransfer, InputEvent */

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
  const icon = { menuReply: /(^|-)reply(-|$)/, menuDelete: /(^|-)delete(-|$)/ }[name];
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

async function openMenu(message) {
  // Open a message's menu: hover it and click its arrow, or right-click its bubble. True when a MESSAGE menu is
  // open (a chat menu that opened instead is closed again).
  const bubble = $("[data-pre-plain-text]", message) || message.firstElementChild || message;
  for (const type of ["mouseover", "mouseenter", "mousemove"]) {
    bubble.dispatchEvent(new MouseEvent(type, { bubbles: true, view: window }));
  }
  const arrow = await until(() => $(SELECTORS.messageMenuButton, message)
    || $$("button, [role='button']", message).find((b) => icons(b).some((i) => /chevron|down-context|menu/.test(i))), 1500);
  if (arrow) {
    click(arrow.closest("button, [role='button']") || arrow);
    if (await until(messageMenuOpen, 1500)) return true;
  }
  bubble.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true, view: window, button: 2 }));
  if (await until(messageMenuOpen, 1500)) return true;
  if (menuItems().length) closeMenu();
  return false;
}

async function pick(message, name) {
  // Open a message's menu and pick one item ("menuReply", "menuDelete").
  if (!(await openMenu(message))) throw new Error("I couldn't open the message's menu");
  const item = menuItem(name);
  if (!item) {
    closeMenu();
    throw new Error(`the message's menu has no "${(MENU_WORDS[name] || [name])[0]}" item that I recognise`);
  }
  click(item);
}

// ---------- send ----------

async function send(group, message, replyTo, dry) {
  // Send `message` to the group (as a reply to `replyTo` when given). With dry, type and check it, then empty
  // the box: {dry: true, lines, sendButton, emptied}.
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
  await typeLines(box, message);
  if (!(await until(() => text(box), 1000)) && (await focusBox(box))) await typeLines(box, message);
  if (!(await until(() => same(text(box), message), 2000))) {
    const why = difference(text(box), message);
    await clearBox(box);
    throw new Error(`the text in WhatsApp's box didn't match (${why}), so I cleared it and sent nothing`);
  }
  const button = await until(sendButton, 2000);
  if (dry) {  // testing: everything up to Send, then the box is emptied
    await clearBox(box);
    return { dry: true, lines: lines(message).length, sendButton: !!button, emptied: !text(box) };
  }
  // 5. send: the Send button, or Enter in the box when the button isn't found. From here on, never throw.
  if (button) click(button);
  else box.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true }));
  // 6. the postcondition: a NEW message below the old ones with these words (waited for first); only after that
  // wait, a new one the bubble says is yours (its words unreadable). Then its tick.
  const match = () => newAfter(before, lastBefore).find((e) => same(shownText(e), message));
  const appeared = (await until(match, 8000))
    || (await until(() => newAfter(before, lastBefore).find((e) => isOwn(e) === true), 2000));
  if (!appeared) {
    const fresh = newAfter(before, lastBefore).length;
    return { id: "", status: "unconfirmed", checked: false,
             detail: `no new message of yours appeared (the box ${text(box) ? "still has text" : "is empty"}; ` +
                     `${messageRows().length} messages drawn, ${fresh} new)` };
  }
  const mine = match() || appeared;
  const checked = same(shownText(mine), message);
  const tick = await until(() => ticked(mine), 15000);
  return { id: mine.getAttribute("data-id"), status: tick ? "sent" : "pending", checked,
           detail: checked ? "" : `a new message of yours appeared, but its text read back differently ` +
                                  `(${difference(shownText(mine), message)})` };
}

// ---------- delete_own ----------

async function deleteOwn(group, id, expected) {
  // "Delete for everyone" on one of the owner's own messages, only after their yes to a read-back of its words
  // (`expected`): the message must be yours AND say those words. Answers {id, deleted: true}.
  await openChat(group);
  toNewest();
  const fits = (e) => e && isOwn(e) === true && (!expected || letters(shownText(e)) === letters(expected));
  // the newest messages first (where it nearly always is), then by its id further up; if the id points at a
  // different bubble, your newest message with exactly those words is the one read back
  let message = messageRows().slice(-30).reverse().find((e) => e.getAttribute("data-id") === id && fits(e));
  if (!message) {
    const byId = await findMessage(id);
    message = fits(byId) ? byId : null;
  }
  if (!message && expected) {
    toNewest();
    message = (await until(() => messageRows().slice(-30).reverse().find(fits), 2000)) || null;
  }
  if (!message) {
    throw new Error(expected ? "I can't find your message with those words in the chat (it may be deleted already)"
                             : "I can't find that message of yours in the chat any more");
  }
  await pick(message, "menuDelete");
  // WhatsApp (2026-11-16) answers the menu's Delete with its "select messages" mode: the message box becomes a
  // toolbar ("Cancel delete", "Delete"), and the toolbar's Delete opens the window with "Delete for everyone"
  const toolbar = await until(() => selectModeButton("delete") || dialogButton("deleteForEveryone"), 3000);
  if (toolbar && toolbar === selectModeButton("delete")) {
    if (selectedCount() > 1) {  // only the one message may ever be deleted
      leaveSelectMode();
      throw new Error("more than one message was selected, so I deleted nothing and pressed Cancel");
    }
    click(toolbar);
  }
  // "Delete for everyone" is a button, or a choice to tick before pressing "Delete" (both seen in WhatsApp)
  const everyone = await until(() => dialogButton("deleteForEveryone") || dialogChoice("deleteForEveryone"), 3000);
  if (!everyone) {
    const offered = dialogWords();
    cancelDialog();
    leaveSelectMode();
    throw new Error(`WhatsApp didn't offer "Delete for everyone" (it may be too late for that message; ` +
                    `the window offered: ${offered.join(", ") || "nothing I could read"}); I pressed Cancel`);
  }
  const choice = !dialogButton("deleteForEveryone");  // decided BEFORE clicking: a clicked button closes the window
  click(everyone);
  if (choice) {  // it was a choice to tick: now press the dialog's own Delete
    const confirm = await until(() => dialogButton("deleteButton"), 2000);
    if (!confirm) {
      cancelDialog();
      throw new Error("I ticked \"Delete for everyone\" but found no Delete button; I pressed Cancel");
    }
    click(confirm);
  }
  // some versions ask once more ("OK")
  const again = await until(() => $$(`${SELECTORS.dialog} button`).find((b) => /^(ok|ठीक है)$/i.test(plain(b))), 1500);
  if (again) click(again);
  const gone = await until(() => {
    const now = messageRows().find((e) => e.getAttribute("data-id") === id);
    return !now || $(SELECTORS.messageDeleted, now) || icons(now).some((i) => /recalled|block/.test(i))
      || /deleted this message|यह मैसेज/i.test(plain(now));
  }, 8000);
  if (!gone) throw new Error("I asked WhatsApp to delete it but can't see it deleted; please check");
  return { id, deleted: true };
}

function dialogs() {
  // The open dialogs: by their roles, or the page's popup layer (the parent of a button reading "Cancel").
  const found = $$(SELECTORS.dialog);
  const cancel = $$("button, [role='button']").find((b) => (MENU_WORDS.cancel || []).includes(plain(b).toLowerCase()));
  if (cancel && !found.some((d) => d.contains(cancel))) found.push(cancel.parentElement.parentElement || cancel.parentElement);
  return found;
}

function dialogButton(name) {
  // A button in an open dialog: by its id first, then by its words (icon words taken out).
  const byId = $(SELECTORS[name]);
  if (byId) return byId.closest("button, [role='button']") || byId;
  const words = MENU_WORDS[name] || [];
  for (const dialog of dialogs()) {
    const found = $$("button, [role='button']", dialog).find((b) => words.includes(plain(b).toLowerCase()));
    if (found) return found;
  }
  return null;
}

function dialogChoice(name) {
  // A choice in an open dialog (a radio button or tick box with these words), or null.
  const words = MENU_WORDS[name] || [];
  for (const dialog of dialogs()) {
    const found = $$("[role='radio'], [role='checkbox'], label, input", dialog)
      .find((c) => words.includes(plain(c.tagName === "INPUT" ? c.parentElement : c).toLowerCase()));
    if (found) return found;
  }
  return null;
}

function dialogWords() {
  // The words on an open dialog's buttons and choices (WhatsApp's own controls, never anyone's text).
  return dialogs().flatMap((d) => $$("button, [role='button'], [role='radio'], [role='checkbox'], label", d))
    .map((b) => plain(b).slice(0, 30)).filter(Boolean);
}

function selectModeButton(kind) {
  // A button of the select-mode toolbar in the open chat (outside every message): "delete" or "cancel".
  const chat = $(SELECTORS.chat);
  if (!chat) return null;
  const words = kind === "delete" ? MENU_WORDS.deleteButton : ["cancel delete", "cancel selection", "close"];
  const icon = kind === "delete" ? /(^|-)delete$/ : /(^|-)close$/;
  return $$("button, [role='button']", chat).filter((b) => !b.closest(SELECTORS.message)).find((b) =>
    words.includes((b.getAttribute("aria-label") || "").trim().toLowerCase()) || icons(b).some((i) => icon.test(i))) || null;
}

function selectedCount() {
  // How many messages are ticked in select mode (their tick boxes), or 0.
  return $$(`${SELECTORS.messages} [role='checkbox'][aria-checked='true'], ${SELECTORS.messages} input[type='checkbox']:checked`).length;
}

function leaveSelectMode() {
  // Leave WhatsApp's select mode with its own "Cancel delete" button (nothing is deleted).
  const cancel = selectModeButton("cancel");
  if (cancel && selectModeButton("delete")) click(cancel);
}

function cancelDialog() {
  // Close a dialog Jarvis opened, with its own Cancel button (never Escape: it also closes the chat).
  const cancel = dialogButton("cancel");
  if (cancel) click(cancel);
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

// ---------- probe_send: how the chat is built (structure only) ----------

function shape(element) {
  // One element as structure: tag, role, test id, id, data-* names, icon words, and its class words that name a
  // part (letters only, so generated class names are left out). Never its text.
  const classes = String(element.className || "").split(/\s+/).filter((c) => /^[a-z-]{4,}$/.test(c) && /-/.test(c));
  return [element.tagName.toLowerCase(), element.getAttribute("role") || "", element.getAttribute("data-testid") || "",
          element.id || "", element.getAttributeNames().filter((a) => a.startsWith("data-")).join(","),
          classes.join(".")].filter(Boolean).join(" ");
}

function insideOf(element) {
  // The test ids, roles and part-classes used anywhere inside an element, counted (structure only).
  const seen = {};
  for (const e of $$("*", element)) {
    for (const key of [e.getAttribute("data-testid"), e.getAttribute("role") && `role=${e.getAttribute("role")}`]
      .concat(String(e.className || "").split(/\s+/).filter((c) => /^[a-z]+(-[a-z]+)+$/.test(c)))) {
      if (key) seen[key] = (seen[key] || 0) + 1;
    }
  }
  return seen;
}

async function probeSend(group) {
  // Open the test chat and describe, without any text or names: how it was found, its messages (the last 4),
  // the footer's buttons, and the menu of the newest OWN message (opened, listed, closed: nothing picked).
  const found = { listedRow: !!$$(SELECTORS.chatRow).find((r) => r.textContent.includes(group)) };
  if (openChatName() !== group) await openChat(group);  // in select mode the chat is open but the box is hidden
  found.opened = true;
  const rows = messageRows();
  const last = rows.slice(-4).map((e) => ({
    own: isOwn(e), idShape: (e.getAttribute("data-id") || "").replace(/[0-9A-F]/g, "x").slice(0, 40),
    element: shape(e), around: [e.parentElement, e.parentElement && e.parentElement.parentElement].filter(Boolean).map(shape),
    inside: insideOf(e), textParts: $$("[data-testid], span[dir], span[class]", e).filter((s) => text(s)).length, icons: icons(e), textPart: !!$(SELECTORS.messageText, e),
    letters: letters(shownText(e)).length, header: !!$("[data-pre-plain-text]", e),
    timeShape: ($("[data-pre-plain-text]", e)?.getAttribute("data-pre-plain-text") || "").replace(/\].*$/, "]").replace(/\d/g, "9"),
    ticked: ticked(e),
    // the tick area: its parts and labels (a label here is WhatsApp's own word, e.g. "Read"; times turned to 9)
    tickArea: $$("*", $("[data-testid='msg-meta']", e) || e).slice(0, 12).map(shape),
    tickMarks: isOwn(e) === true ? tickMarks(e).map((m) => m.replace(/\d/g, "9").slice(0, 30)) : [],
  }));
  // every button of the open chat outside its messages (header, footer or a toolbar that replaced the footer)
  const chat = $(SELECTORS.chat);
  const buttons = chat ? $$("button, [role='button']", chat).filter((b) => !b.closest(SELECTORS.message))
    .map((b) => ({ shape: shape(b), icons: icons(b), words: plain(b).slice(0, 30),
                   label: (b.getAttribute("aria-label") || "").split(/\s+/).slice(0, 3).join(" ") })) : [];
  const own = rows.filter((e) => isOwn(e) === true).pop();
  let menu = null;
  if (own) {
    const opened = await openMenu(own);
    menu = { opened, items: menuItems().map((i) => ({ shape: shape(i), words: plain(i).slice(0, 30), icons: icons(i) })) };
    closeMenu();
    await until(() => menuItems().length === 0, 1500);
  }
  const box = editor();
  // a dialog left open (e.g. by a delete that stopped): describe it, then close it with its Cancel
  const dialog = dialogs().length ? { words: dialogWords(), roles: dialogs().map(shape) } : null;
  if (dialog) cancelDialog();
  const selectMode = !!selectModeButton("delete");
  if (selectMode) leaveSelectMode();  // left over from a delete that stopped: leave it (nothing is deleted)
  return { found, messages: rows.length, last, footerButtons: buttons, sendButtonNow: !!sendButton(), dialog, selectMode,
           box: { editable: !!(box && box.isContentEditable), lexical: !!(box && box.closest("[data-lexical-editor]")),
                  empty: !(box && text(box)) }, ownMenu: menu, chatStillOpen: !!$(SELECTORS.chat) };
}
