// Jarvis for WhatsApp: who the owner is, and which messages @mention them (v1.19 later change, D131).
//
// Read from the WhatsApp account itself, never typed into Jarvis (the owner's wish: no name in the code or the
// settings): the display name and the account id that WhatsApp Web keeps in this page's local storage. The
// daemon also learns the name from the header of the owner's own messages ("[18:15, 16/11/2026] Name: ").
// Nothing is stored; only the names go to Jarvis (the account number stays in this page, used to match tags).
//
// Loaded before content.js (manifest.json), in the same page context.

/* exported whoAmI, mentionsOf */

function storageValue(name) {
  // One local-storage value as text ("" when missing). WhatsApp stores some as JSON strings ("\"…\"").
  try {
    const raw = window.localStorage.getItem(name);
    if (!raw) return "";
    try {
      const value = JSON.parse(raw);
      return typeof value === "string" ? value : "";
    } catch (error) {
      return raw;
    }
  } catch (error) {
    return "";
  }
}

function whoAmI() {
  // {names, number}: the owner's display name(s) and account number. Several keys, because WhatsApp renames them
  // now and then; whatever isn't there is simply left out (never guessed).
  const names = new Set();
  for (const name of ["me-display-name", "WAWebMeDisplayName"]) {
    const value = storageValue(name).trim();
    if (value) names.add(value);
  }
  let number = "";
  for (const name of ["last-wid-md", "last-wid", "WAWebLastWid"]) {
    const match = /^(\d{6,})[:@]/.exec(storageValue(name));
    if (match) {
      number = match[1];
      break;
    }
  }
  return { names: Array.from(names), number };
}

function mentionsOf(textElement, me) {
  // The @mentions in one message: their visible text, and whether one of them is the owner. A real mention is its
  // own small element whose text starts with "@"; WhatsApp may also carry the account id on it, which is checked
  // against the owner's number (exact), then the visible name against the owner's names.
  if (!textElement) return { mentions: [], mentions_me: false };
  const found = [];
  let mine = false;
  for (const element of textElement.querySelectorAll("span, a")) {
    const shown = (element.innerText || element.textContent || "").trim();
    if (!shown.startsWith("@") || shown.length > 60 || element.querySelector("span, a")) continue;
    found.push(shown);
    const attributes = Array.from(element.attributes).map((attribute) => attribute.value).join(" ");
    const name = shown.slice(1).replace(/^~\s*/, "").trim().toLowerCase();
    if ((me.number && attributes.includes(me.number)) || me.names.some((n) => n.toLowerCase() === name)) mine = true;
  }
  return { mentions: found.slice(0, 5), mentions_me: mine };
}
