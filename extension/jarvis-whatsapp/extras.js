// Jarvis for WhatsApp: more things to do in a chat (v1.46 part 7, D313). Loaded after editing.js into the same page
// context, so it uses the helpers of content.js and sending.js (openChat, findMessage, until, click, $, $$ …).
//
// Commands, each asked by Jarvis only after the safety gate agreed (a read-back, or auto mode's own limits):
//   react(group, message, emoji, remove)  react to one message with an emoji from the short list REACTIONS, or take
//                                  that reaction back (remove). Answers {id, emoji, reacted, already?}.
//   reactProbe(message)            for probe_send: describes the reaction button and picker (structure only)
//
// Rules: the chat is opened through openChat() (the group-only guard); the message is found by its id, and nothing
// is clicked unless the reaction button, the picker and the emoji in it were all found (R14: the real page's parts
// are a guess, selectors.js says so). The picker is found as the buttons that are NEW after the reaction button is
// clicked, never by searching the whole page for an emoji. Choosing the emoji you already chose REMOVES it in WhatsApp, so a reaction
// that is already there is never clicked again. A window Jarvis opened is closed by clicking an empty part of the
// message panel, never with Escape (in WhatsApp Escape also closes the chat). Nothing is picked by the probe.

/* global SELECTORS, REACT_WORDS, REACTIONS, openChat, findMessage, messageRows, until, click, hoverMessage, closeMenu,
   inPrivate, $, $$, text, icons, shape */

const PICKER_WAIT_MS = 3000;  // the picker draws within this after the button is clicked

// ---------- finding the parts ----------

const STATE_ATTRS = ["aria-pressed", "aria-selected", "aria-checked"];  // how a picker may mark the chosen emoji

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
  // The new buttons' one for this emoji: its label or its words are that emoji.
  return newButtons(known).find((b) => plainEmoji(b.getAttribute("aria-label")) === emoji
    || plainEmoji(text(b)) === emoji) || null;
}

function stateKnown(buttons) {
  // Does the picker mark the chosen emoji at all? One button with any state attribute says it does. Without one,
  // whether an emoji is already chosen is unknown (never guessed).
  return buttons.some((b) => STATE_ATTRS.some((a) => b.hasAttribute(a)));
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
  return shown ? plainEmoji(text(shown) + " " + (shown.getAttribute("aria-label") || "")).replace(/\s+/g, " ") : "";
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
  // 2. the reaction button (drawn on hover), then the picker it opens: the buttons that appear after the click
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
  // 3. choosing the emoji already chosen takes it away: so adding never clicks one that is there, and removing
  // never clicks one that isn't. Without a state mark in the picker it is unknown: then the message's own reactions
  // decide, and an add of an emoji that already shows is refused (it may be the owner's own)
  const shows = reactionsOf(id).includes(emoji);
  if (stateKnown(newButtons(known))) {
    if (chosen(target) !== remove) {
      closeMenu();
      if (remove) throw new Error("I haven't reacted to that message with that emoji");
      return { id, emoji, reacted: true, already: true };
    }
  } else if (shows !== remove) {
    closeMenu();
    throw new Error(remove ? "I haven't reacted to that message with that emoji"
                           : "you may already have reacted with that emoji there, so I left it alone");
  }
  click(target);
  // 4. the postcondition: the message shows the reaction (or no longer does); a raised count counts
  const done = await until(() => {
    const now = reactionsOf(id);
    return remove ? now !== before : now.includes(emoji) && now !== before;
  }, 5000);
  closeMenu();  // a picker the page left open is closed (harmless when it already closed itself)
  if (!done) throw new Error("I clicked the reaction but can't see it on the message");
  return { id, emoji, reacted: !remove };
}

// ---------- the probe (probe.js calls it) ----------

function glyph(button) {
  // The button's words only when they are one emoji (a picker's choices); else "" (never names or messages).
  const word = plainEmoji(text(button));
  return /^\p{Extended_Pictographic}$/u.test(word) ? word : "";
}

async function reactProbe(message) {
  // Describe, as structure only (test ids, roles, icon words, counts, an emoji glyph; never a label, a name or a
  // message's words), how this message's reaction button and its picker look, so the guesses in selectors.js can be
  // checked on the real page. The picker is the buttons that appear after the click; it is opened, listed and
  // closed: nothing is picked.
  if (!message) return { button: null };
  hoverMessage(message);
  const button = await until(() => reactionButton(message), 1500);
  if (!button) {
    return { button: null, around: $$("button, [role='button']", message).slice(0, 8)
      .map((b) => ({ shape: shape(b), icons: icons(b) })) };
  }
  const found = { button: { shape: shape(button), testId: button.getAttribute("data-testid") || "", icons: icons(button) } };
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
