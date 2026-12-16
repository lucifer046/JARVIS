// Jarvis for WhatsApp: the probes (v1.19, whatsapp.md §6): how the page and the test chat are built, as
// structure only (test ids, roles, icon words, counts and lengths), never anyone's text or names. Used by
// `python usertests/whatsapp.py --probe` / `--test-probe` when WhatsApp changes its page. Loaded last, after
// editing.js, into the same page context, so it uses the other files' helpers. Split out of content.js and
// sending.js (2026-11-23, the 600-line limit).

/* global SELECTORS, NEEDED_ALWAYS, NEEDED_IN_CHAT, reactProbe, pollProbe, infoProbe, mediaProbe, rowMenuProbe, $, $$, text, plain, icons, key, until, openChat, openChatName,
   scanChats, communityTexts, chatName, health, framesPerSecond, isOwn, tickMarks, messageRows, shownText, letters, ticked, editor,
   sendButton, openMenu, closeMenu, menuItems, dialogs, dialogWords, cancelDialog, selectModeButton,
   leaveSelectMode */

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

// ---------- probe_kinds: how a group differs from a person (v1.46 part 0) ----------

// a header line that is only an icon word ("ic-info"), not a subtitle
const ICON_WORDS_ONLY = /^((wds-)?ic-[a-z0-9-]+\s*)+$/;

// The open chat's header subtitle, as a kind and never as words: a group's lists its members ("You, A, B"), a
// person's says "online" or "last seen ...", and a fresh page may show "click here for group info".
function subtitleKind(line) {
  const words = line.toLowerCase();
  if (!words) return "none";
  if (/group info|contact info|click here|tap here|ग्रुप|जानकारी/.test(words)) return "info_hint";
  if (/last seen|online|typing|सक्रिय|ऑनलाइन|आखिरी/.test(words)) return "last_seen_or_online";
  if (words.includes(",") || words.includes("،")) return "member_list";
  return "other";
}

function headerKinds() {
  // The open chat's header: which kind of subtitle it shows and how many comma-separated parts it has (a count,
  // not the names). The title line is skipped and no words are returned.
  const header = $("#main header");
  if (!header) return { open: false, kind: "none", parts: 0, icons: [] };
  const title = text($(SELECTORS.chatTitle, header));
  const lines = (header.innerText || "").split("\n").map((l) => l.trim())
    .filter((l) => l && l !== title && !ICON_WORDS_ONLY.test(l));
  const subtitle = lines[0] || "";
  return { open: true, kind: subtitleKind(subtitle), parts: subtitle ? subtitle.split(/[,،]/).length : 0,
           icons: Array.from(new Set(iconWords(header))),
           // the header's test ids: structure only (a group's header may carry parts a person's doesn't)
           testids: Array.from(new Set($$("[data-testid]", header).map((e) => e.getAttribute("data-testid")))),
           servers: chatServers(), labels: labelKinds(header), message_testids: messageTestIds() };
}

function labelKinds(header) {
  // The header's aria-labels and tooltips, as kinds only: whether one says "group" or "contact" (WhatsApp's own
  // control words, e.g. "Group info"), counted. The words themselves may hold the chat's name: never returned.
  const seen = { group: 0, contact: 0, other: 0 };
  for (const e of $$("[aria-label], [title]", header)) {
    const words = `${e.getAttribute("aria-label") || ""} ${e.getAttribute("title") || ""}`.toLowerCase();
    if (/group|community|समूह|ग्रुप/.test(words)) seen.group += 1;
    else if (/contact|profile|business|संपर्क/.test(words)) seen.contact += 1;
    else seen.other += 1;
  }
  return seen;
}

function messageTestIds() {
  // The test ids used inside the open chat's messages, counted (structure only): a group's incoming messages
  // may carry a sender's name part ("author") that a person's chat never has. One outside a quoted message is
  // counted on its own, since a quote shows its author in any chat. Per-message ids ("conv-msg-<hex>") are
  // folded into one count.
  const seen = { "author outside a quote": 0 };
  for (const e of $$("[data-testid]", $(SELECTORS.chat) || document.createElement("div"))) {
    if (!e.closest(SELECTORS.message)) continue;
    const id = e.getAttribute("data-testid").replace(/[0-9A-Fa-f]{8,}/g, "x");
    seen[id] = (seen[id] || 0) + 1;
    if (id === "author" && !e.closest("[data-testid='quoted-message']")) seen["author outside a quote"] += 1;
  }
  return seen;
}

// A message's data-id starts with the chat's address: "false_<number>@g.us_<id>..." in a group, "@c.us" or
// "@lid" with a person. Only the part after "@" is kept (g.us, c.us, lid ...), counted: never the number.
const CHAT_SERVER = /^(?:true|false)_[^@_]*@([a-z.]+)/;

function chatServers() {
  // Counted per message; an id that doesn't fit is described by its shape instead: every digit and hex letter
  // turned to x (so no number survives), cut to 60 characters, at most 3 different shapes.
  const seen = {};
  for (const row of messageRows()) {
    const id = row.getAttribute("data-id") || "";
    const found = CHAT_SERVER.exec(id);
    const server = found ? found[1] : "shape " + id.replace(/[0-9A-Fa-f]/g, "x").slice(0, 60);
    if (found || seen[server] || Object.keys(seen).length < 3) seen[server] = (seen[server] || 0) + 1;
  }
  return seen;
}

// An element whose whole text is one icon word ("default-group", "wds-ic-info"): WhatsApp's icon font. Only
// whole-element words are taken, so a name or a preview such as "Eric-john" never yields "ic-john".
const ONLY_ICON_WORD = /^(wds-)?ic-[a-z0-9]+(-[a-z0-9]+)*$|^default-[a-z0-9-]+$/;

function iconWords(element) {
  // The icon words of an element (icon-font leaves, plus the older data-icon attribute), never other text.
  const leaves = $$("*", element).filter((e) => e.children.length === 0 && ONLY_ICON_WORD.test(text(e)));
  return leaves.map(text).concat($$("[data-icon]", element).map((e) => e.getAttribute("data-icon")));
}

function rowIcons(row, skip) {
  // A chat row's icon words without those of its title, unread count and time, which say nothing about the
  // kind of chat.
  const left = {};
  for (const word of iconWords(row)) left[word] = (left[word] || 0) + 1;
  for (const part of $$(skip, row)) for (const word of iconWords(part)) left[word] -= 1;
  return Object.keys(left).filter((word) => left[word] > 0);
}

function probeKinds() {
  // Per drawn chat row: its icon words (default-group, default-user ...), whether a community label and a picture
  // are there; for the open chat: its header's subtitle kind, icon words and test ids, and the kind of address its
  // messages carry (g.us for a group). No names, no numbers, no message text: lets the owner see which signal
  // tells a group from a person (Task 2 needs "is this a group?").
  const skip = [SELECTORS.chatRowTitle, SELECTORS.chatRowUnread, SELECTORS.chatRowTime].join(",");
  const rows = $$(SELECTORS.chatRow).map((row) => {
    const kinds = rowIcons(row, skip);
    return { icon: kinds.find((k) => /default-|group|user|person/.test(k)) || "", icons: kinds,
             has_community_label: !!$(SELECTORS.chatRowCommunity, row), has_picture: !!$("img", row) };
  });
  const header = headerKinds();
  return { rows, header, header_words: header.kind, filters: filterKinds() };
}

function filterKinds() {
  // The chat list's filter buttons (All, Unread, Favourites, Groups, then your own lists) as id, kind and
  // whether it is on. Your own lists' words are never returned: they are "other".
  return $$("[data-testid='filter-button']").map((button) => {
    const words = plain(button).toLowerCase();
    const kind = /^(all|सभी)$/.test(words) ? "all" : /^(unread|अपठित)/.test(words) ? "unread"
      : /^(favou?rites|पसंदीदा)/.test(words) ? "favourites" : /^(groups|ग्रुप|समूह)/.test(words) ? "groups" : "other";
    // the button's state attributes (aria-*, data-*) and its shape, so the "on" mark can be found: structure only
    const inner = button.matches("button") ? button : $("button", button) || button;
    const states = {};
    for (const e of [button, inner]) for (const name of e.getAttributeNames()) {
      if (/^aria-(selected|pressed|checked|current)$|^data-(state|selected|active)/.test(name)) states[name] = e.getAttribute(name);
    }
    return { id: inner.id || button.id || "", kind, states, shape: shape(button) };
  });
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
  // always through openChat: it returns at once when the chat is open (also in select mode, where the box is
  // hidden), and its group-only guard runs either way
  await openChat(group);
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
  // v1.46 part 7: the newest message's reaction button and picker (structure only, nothing picked; extras.js)
  const reaction = await reactProbe(rows[rows.length - 1]);
  // v1.46 part 8: the newest poll's parts and the group info panel's member list (structure only; extras.js)
  const pollParts = pollProbe(rows), infoParts = await infoProbe();
  // v1.46 part 10: the chat row's menu (structure only, nothing picked; extras.js)
  const rowMenu = await rowMenuProbe(group);
  // v1.46 part 11: the parts voice notes, pictures and documents have (structure only, nothing played or read; media.js)
  const mediaParts = mediaProbe(rows);
  const box = editor();
  // a dialog left open (e.g. by a delete that stopped): describe it, then close it with its Cancel
  const dialog = dialogs().length ? { words: dialogWords(), roles: dialogs().map(shape) } : null;
  if (dialog) cancelDialog();
  const selectMode = !!selectModeButton("delete");
  if (selectMode) leaveSelectMode();  // left over from a delete that stopped: leave it (nothing is deleted)
  return { found, messages: rows.length, last, footerButtons: buttons, sendButtonNow: !!sendButton(), dialog, selectMode,
           box: { editable: !!(box && box.isContentEditable), lexical: !!(box && box.closest("[data-lexical-editor]")),
                  empty: !(box && text(box)) }, ownMenu: menu, chatStillOpen: !!$(SELECTORS.chat), react: reaction,
           poll: pollParts, groupInfo: infoParts, rowMenu, media: mediaParts };
}
