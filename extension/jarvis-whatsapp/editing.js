// Jarvis for WhatsApp: changing the owner's OWN messages (whatsapp.md §6). Loaded after sending.js into the same
// page context, so it uses that file's and content.js's helpers (openChat, pick, editor, typeLines, clearBox …).
//
// Commands, each asked by Jarvis only after the owner said yes to a read-back (the safety gate):
//   delete_own(group, message, text)        "Delete for everyone" on one of the owner's own messages
//   edit_own(group, message, text, new)     WhatsApp's own Edit on one of the owner's own messages (F141):
//                                           the words become `new`; WhatsApp allows it for about 15 minutes
//
// Rules: the message must be yours AND say the words read back (`text`); only that one message is touched; a
// window Jarvis opened is closed with its own Cancel button, never Escape (in WhatsApp Escape also closes the
// chat). Split out of sending.js (2026-11-23, the 600-line limit) when edit was added.

/* global SELECTORS, MENU_WORDS, openChat, until, click, isOwn, $, $$, plain, icons, text, letters, same, lines,
   shownText, messageRows, findMessage, toNewest, pick, clearBox, typeLines, focusBox, openWindow, editor,
   difference, KeyboardEvent */

const EDIT_SAVE_WORDS = ["save", "send", "done", "सहेजें", "भेजें"];  // the edit window's own save button

// ---------- finding one of your own messages ----------

async function findOwn(id, expected) {
  // Your message with this id that says `expected` (letters and digits compared), or null. The newest messages
  // first (where it nearly always is), then by its id further up; if the id points at a different bubble, your
  // newest message with exactly those words is the one read back.
  toNewest();
  const fits = (e) => e && e.isConnected && isOwn(e) === true
    && (!expected || letters(shownText(e)) === letters(expected));
  let message = messageRows().slice(-30).reverse().find((e) => e.getAttribute("data-id") === id && fits(e));
  if (!message) {
    const byId = await findMessage(id);
    message = fits(byId) ? byId : null;
  }
  if (!message && expected) {
    toNewest();
    message = (await until(() => messageRows().slice(-30).reverse().find(fits), 2000)) || null;
  }
  return message || null;
}

// ---------- delete_own ----------

async function deleteOwn(group, id, expected) {
  // "Delete for everyone" on one of the owner's own messages, only after their yes to a read-back of its words
  // (`expected`): the message must be yours AND say those words. Answers {id, deleted: true}.
  await openChat(group);
  const message = await findOwn(id, expected);
  if (!message) {
    throw new Error(expected ? "I can't find your message with those words in the chat (it may be deleted already)"
                             : "I can't find that message of yours in the chat any more");
  }
  // F136: a just-sent message may be drawn again by WhatsApp; pick finds it once more if its menu won't open
  await pick(message, "menuDelete", () => findOwn(id, expected));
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
  // F137: a delete window left on the page made the next "close the chat" refuse; wait for it to go, else cancel it
  if (!(await until(() => !openWindow(), 2000))) cancelDialog();
  return { id, deleted: true };
}

// ---------- WhatsApp's windows and its "select messages" mode ----------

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


// ---------- edit_own (F141) ----------

function editBox(before) {
  // The box WhatsApp opens to edit a message: an editable part inside its edit window, else the chat's own box
  // when WhatsApp moved the message's words into it (only when that box was empty before Edit was picked:
  // `before` is its earlier text, so a note the owner is typing is never taken for the edit).
  for (const dialog of $$(SELECTORS.dialog)) {
    const box = $("[contenteditable='true']", dialog);
    if (box) return box;
  }
  const box = editor();
  return box && text(box) && !before ? box : null;
}

function saveButton(box) {
  // The edit window's save button: by its words or its icon (a tick or a send arrow), near the edit box.
  const area = box.closest(SELECTORS.dialog) || box.closest("footer") || box.parentElement;
  return $$("button, [role='button']", area).find((b) => {
    const label = (b.getAttribute("aria-label") || plain(b)).trim().toLowerCase();
    return EDIT_SAVE_WORDS.includes(label) || icons(b).some((i) => /(^|-)(checkmark|check|send|done)(-|$)/.test(i));
  }) || null;
}

function cancelEdit() {
  // Stop an edit without saving: the edit window's own Cancel or close button (never Escape: it closes the chat).
  const cancel = dialogButton("cancel") || $$(`${SELECTORS.dialog} button, ${SELECTORS.dialog} [role='button']`)
    .find((b) => icons(b).some((i) => /(^|-)(close|x)(-|$)/.test(i)));
  if (cancel) click(cancel);
}

async function editOwn(group, id, expected, wanted) {
  // WhatsApp's Edit on one of the owner's own messages, only after their yes to a read-back of the old and new
  // words: the message must be yours AND say `expected`. Answers {id, edited: true, text}.
  // 1. what may be written
  if (!String(wanted).trim()) throw new Error("there's nothing to change it to");
  if (letters(wanted) === letters(expected)) throw new Error("the new words are the same as the old ones");
  // 2. the message, and its menu's Edit (WhatsApp offers it only for your own text messages, for about 15 minutes)
  await openChat(group);
  const chatBox = editor();
  const before = chatBox ? text(chatBox) : "";
  const message = await findOwn(id, expected);
  if (!message) throw new Error("I can't find your message with those words in the chat (it may be deleted)");
  await pick(message, "menuEdit", () => findOwn(id, expected));
  const box = await until(() => editBox(before), 3000);
  if (!box) throw new Error("WhatsApp didn't open the message for editing");
  // 3. replace the words, then read them back from the box before saving (a difference cancels the edit)
  if (!(await focusBox(box))) {
    cancelEdit();
    throw new Error("I couldn't put the cursor in the edit box, so I cancelled the edit");
  }
  await clearBox(box);
  await typeLines(box, wanted);
  if (!(await until(() => same(text(box), wanted), 2000))) {
    const why = difference(text(box), wanted);
    cancelEdit();
    throw new Error(`the edit box didn't show the new words (${why}), so I cancelled the edit`);
  }
  // 4. save: its button, or Enter in the box (WhatsApp saves an edit on Enter, as it sends a message)
  const button = await until(() => saveButton(box), 1500);
  if (button) click(button);
  else box.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true }));
  // 5. the postcondition: the message (by its id, else your newest with the new words) shows the new words
  const changed = await until(() => {
    const now = messageRows().find((e) => e.getAttribute("data-id") === id) || messageRows().slice(-30).reverse()
      .find((e) => isOwn(e) === true && same(shownText(e), wanted));
    return now && same(shownText(now), wanted) ? now : null;
  }, 8000);
  if (!changed) throw new Error("I saved the edit but can't see the new words in the chat; please check");
  if (!(await until(() => !openWindow(), 2000))) cancelDialog();  // F137: never leave its window behind
  return { id, edited: true, text: lines(shownText(changed)).join("\n").slice(0, 500) };
}
