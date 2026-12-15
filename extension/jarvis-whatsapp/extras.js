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
// are a guess, selectors.js says so). Choosing the emoji you already chose REMOVES it in WhatsApp, so a reaction
// that is already there is never clicked again. A window Jarvis opened is closed by clicking an empty part of the
// message panel, never with Escape (in WhatsApp Escape also closes the chat). Nothing is picked by the probe.

/* global SELECTORS, REACT_WORDS, REACTIONS, openChat, findMessage, messageRows, until, click, $, $$, text, plain,
   icons, shape, MouseEvent */

const PICKER_WAIT_MS = 3000;  // the picker draws within this after the button is clicked

// ---------- finding the parts ----------

function plainEmoji(value) {
  // An emoji without its variation selector, so "❤" and "❤️" are the same.
  return String(value || "").replace(/️/g, "").trim();
}

function allowedEmoji(value) {
  // The emoji from the short list that this is, or "" (the daemon checked once; this is the second time).
  const wanted = plainEmoji(value);
  return REACTIONS.includes(wanted) ? wanted : "";
}

function hover(message) {
  // Move the mouse over a message, so its hover-only buttons are drawn (the same events openMenu() uses).
  const bubble = $("[data-pre-plain-text]", message) || message.firstElementChild || message;
  for (const type of ["mouseover", "mouseenter", "mousemove"]) {
    bubble.dispatchEvent(new MouseEvent(type, { bubbles: true, view: window }));
  }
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

function pickerButtons() {
  // The buttons of the open emoji picker (outside every message: reactions already under messages are buttons too).
  const scope = $(SELECTORS.reactPicker) || document;
  return $$("button, [role='button'], [role='option'], [role='menuitem']", scope)
    .filter((b) => !b.closest(SELECTORS.message));
}

function pickerButton(emoji) {
  // The picker's button for one emoji: its label or its words are that emoji.
  return pickerButtons().find((b) => plainEmoji(b.getAttribute("aria-label")) === emoji
    || plainEmoji(text(b)) === emoji) || null;
}

function chosen(button) {
  // Does the picker mark this emoji as the one already chosen? (aria-pressed, aria-selected or aria-checked)
  return ["aria-pressed", "aria-selected", "aria-checked"].some((a) => button.getAttribute(a) === "true");
}

function closePicker() {
  // Close the open picker by clicking an empty part of the message panel (never Escape: it closes the chat).
  const panel = $(SELECTORS.messages);
  if (panel) click(panel);
}

function reactionsOf(id) {
  // What the message with this id shows as its reactions now (emoji only, no counts), looked up again by id because
  // WhatsApp draws a message again after a reaction.
  const message = messageRows().find((e) => e.getAttribute("data-id") === id);
  const shown = message && $(SELECTORS.messageReactions, message);
  return shown ? plainEmoji(text(shown)).replace(/[\d\s]/g, "") : "";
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
  // 2. the reaction button (drawn on hover), then the picker it opens
  hover(message);
  const button = await until(() => reactionButton(message), 2000);
  if (!button) throw new Error("I couldn't find WhatsApp's reaction button");
  const before = reactionsOf(id);
  click(button);
  const target = await until(() => pickerButton(emoji), PICKER_WAIT_MS);
  if (!target) {
    closePicker();
    throw new Error("I couldn't find that emoji in WhatsApp's reaction picker");
  }
  // 3. choosing the emoji already chosen takes it away: so adding never clicks one that is there, and removing
  // never clicks one that isn't
  if (chosen(target) !== remove) {
    closePicker();
    if (remove) throw new Error("I haven't reacted to that message with that emoji");
    return { id, emoji, reacted: true, already: true };
  }
  click(target);
  // 4. the postcondition: the message shows the reaction (or no longer does)
  const done = await until(() => {
    const now = reactionsOf(id);
    return remove ? now !== before : now.includes(emoji) && now !== before;
  }, 5000);
  closePicker();  // a picker the page left open is closed (harmless when it already closed itself)
  if (!done) throw new Error("I clicked the reaction but can't see it on the message");
  return { id, emoji, reacted: !remove };
}

// ---------- the probe (probe.js calls it) ----------

async function reactProbe(message) {
  // Describe, as structure only (test ids, roles, icon words, label words, counts; never the message's words), how
  // this message's reaction button and its picker look, so the guesses in selectors.js can be checked on the real
  // page. The picker is opened, listed and closed: nothing is picked.
  if (!message) return { button: null };
  hover(message);
  const button = await until(() => reactionButton(message), 1500);
  if (!button) {
    return { button: null, around: $$("button, [role='button']", message).slice(0, 8).map((b) => ({
      shape: shape(b), icons: icons(b), label: (b.getAttribute("aria-label") || "").split(/\s+/).slice(0, 3).join(" ") })) };
  }
  const found = { button: { shape: shape(button), testId: button.getAttribute("data-testid") || "", icons: icons(button),
                            label: (button.getAttribute("aria-label") || "").split(/\s+/).slice(0, 3).join(" ") } };
  click(button);
  found.opened = !!(await until(() => $(SELECTORS.reactPicker) || pickerButtons().length > 2, PICKER_WAIT_MS));
  found.picker = $(SELECTORS.reactPicker) ? shape($(SELECTORS.reactPicker)) : "";
  found.pickerButtons = pickerButtons().length;
  found.pickerParts = pickerButtons().slice(0, 12).map((b) => ({ shape: shape(b), pressed: chosen(b),
    label: (b.getAttribute("aria-label") || "").split(/\s+/).slice(0, 2).join(" "), words: plain(b).slice(0, 8) }));
  closePicker();
  await until(() => !pickerButtons().length || !$(SELECTORS.reactPicker), 1500);
  return found;
}
