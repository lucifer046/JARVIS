// Jarvis for WhatsApp: closing chats and noticing windows (F3, F137, F237, F239). Loaded after content.js into the
// same page context; content.js's handle() calls leaveAsFound() after each command that opens a chat, and its
// "close_chat" command calls closeChat(). Split out of content.js (2026-11-30, the 600-line limit).
//
// Rules: a private chat is never touched; Escape (WhatsApp's own way to close a chat) is pressed only when no
// window covers the chat, since it would close that window instead; a window with its own Cancel is cancelled
// first (nothing chosen in it); a small popup that leaves the chat clear (a new message's) does not count.

/* global SELECTORS, MENU_WORDS, $, $$, plain, until, click, openChatName, menuItems, closeMenu, selectModeButton,
   leaveSelectMode, KeyboardEvent */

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

function messagePopup(window_) {
  // Is this a new message's popup? Its only buttons are the message itself, "Name : text" (F239, F306: "Rohan
  // Team : https://example.", "Rekha : Design_Notes_Draft"). A real WhatsApp window has words like Cancel or OK.
  const buttons = $$("button, [role='button']", window_).map((b) => plain(b));
  return buttons.length > 0 && buttons.length <= 2 && buttons.every((words) => / : /.test(words));
}

function coversChat(window_) {
  // Is this window over the open chat, as a real WhatsApp window is (it dims the whole app)? F239 (11-29 22:53):
  // the small new-message popup ("Rekha : <group>") sits in a corner and leaves the chat clear, so it must not
  // stop a close. F306 (12-03, 12-04): just after a start the popup was still called a window over the chat (the
  // page was being laid out), so a message popup is known by its button first. Otherwise the chat's title is
  // checked: what is drawn on top of its middle. Unsure = it covers (the safe way).
  if (messagePopup(window_)) return false;
  const title = $(SELECTORS.chatTitle);
  const box = title && title.getBoundingClientRect();
  if (!box || !box.width || !box.height) return true;
  const top = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
  return !top || window_.contains(top) || !$(SELECTORS.chat).contains(top);
}

async function closeChat(allowed) {
  // Close the chat that is open (the owner's "close this chat"), only when it is one of the confirmed groups:
  // a private chat is never touched (the boundary, whatsapp.md §4). WhatsApp closes a chat on Escape, so Escape
  // is pressed as the owner would; never while a menu or window is open (Escape would close that instead).
  const name = $(SELECTORS.chat) ? openChatName() : "";
  if (!name) return { closed: false, why: "no chat is open" };
  if (!((allowed && allowed.groups) || []).includes(name)) {
    throw new Error("the open chat isn't one of your chats, so I leave it alone");
  }
  // F137 (11-23 15:53): a window left by a delete stopped "close the chat". A window with a Cancel button is
  // closed with that button first (nothing is chosen in it); a leftover menu or "select messages" mode too.
  // A popup that doesn't cover the chat (F239: a new message's popup) is left alone and doesn't stop the close
  if (menuItems().length) closeMenu();
  if (selectModeButton("delete")) leaveSelectMode();
  const window_ = openWindow();
  if (window_ && coversChat(window_)) {
    const cancel = $$("button, [role='button']", window_)
      .find((b) => (MENU_WORDS.cancel || []).includes(plain(b).toLowerCase()));
    if (cancel) click(cancel);
    if (!(await until(() => !openWindow(), 2000))) {
      const words = $$("button, [role='button']", window_).map((b) => plain(b).slice(0, 30)).filter(Boolean);
      throw new Error(`a WhatsApp window is open (its buttons: ${words.join(", ") || "none with words"}); ` +
                      "close it first");
    }
  }
  // closed = the chat panel is gone (its title alone may linger in the page for a moment). F306 (12-03 17:10,
  // after a send): one Escape was not enough (a popup that came up meanwhile took it), so a second one is pressed,
  // again only when no window covers the chat.
  for (let tries = 0; tries < 2; tries += 1) {
    const covering = openWindow();
    if (tries && covering && coversChat(covering)) break;
    escape();
    if (await until(() => !$(SELECTORS.chat) || openChatName() !== name, tries ? 2000 : 3000)) {
      return { closed: true, group: name };
    }
  }
  throw new Error("WhatsApp didn't close the chat");
}

function escape() {
  // Press Escape where the cursor is, as the owner would (WhatsApp closes the open chat on it).
  const target = document.activeElement || document.body;
  for (const type of ["keydown", "keyup"]) {
    target.dispatchEvent(new KeyboardEvent(type, { key: "Escape", code: "Escape", keyCode: 27, which: 27,
      bubbles: true, cancelable: true }));
  }
}

async function leaveAsFound(before, allowed) {
  // F237: close the chat a command opened, unless the owner had that chat open before. Another chat they had open
  // isn't reopened (that marks it read; a private chat is never touched). "" when done, else why it stays open.
  const now = openChatName();
  if (!now || now === before) return "";
  // after a search the cursor is still in the search box, where Escape only clears the search
  const active = document.activeElement;
  if (active && active.matches && active.matches(SELECTORS.search)) active.blur();
  const inside = { ...allowed, groups: ((allowed && allowed.groups) || []).concat(allowed && allowed.test || [], allowed && allowed.listed || []) };
  try {
    const closed = await closeChat(inside);
    return closed.closed ? "" : closed.why;
  } catch (error) {
    return String(error && error.message ? error.message : error);
  }
}
