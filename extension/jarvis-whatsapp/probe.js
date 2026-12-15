// Jarvis for WhatsApp: the probes (v1.19, whatsapp.md §6): how the page and the test chat are built, as
// structure only (test ids, roles, icon words, counts and lengths), never anyone's text or names. Used by
// `python usertests/whatsapp.py --probe` / `--test-probe` when WhatsApp changes its page. Loaded last, after
// editing.js, into the same page context, so it uses the other files' helpers. Split out of content.js and
// sending.js (2026-11-23, the 600-line limit).

/* global SELECTORS, NEEDED_ALWAYS, NEEDED_IN_CHAT, $, $$, text, plain, icons, key, until, openChat, openChatName,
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
           icons: Array.from(new Set($$("[data-icon]", header).map((e) => e.getAttribute("data-icon")))) };
}

function probeKinds() {
  // Per drawn chat row: the data-icon words of its picture area (default-group, default-user ...) and whether a
  // community label is there; for the open chat: its header's subtitle kind. No names, no message text: lets the
  // owner see which signal tells a group from a person (Task 2 needs "is this a group?").
  const skip = [SELECTORS.chatRowTitle, SELECTORS.chatRowUnread, SELECTORS.chatRowTime].join(",");
  const rows = $$(SELECTORS.chatRow).map((row) => {
    const found = $$("[data-icon]", row).filter((e) => !e.closest(skip)).map((e) => e.getAttribute("data-icon"));
    const kinds = Array.from(new Set(found));
    return { icon: kinds.find((k) => /^default-/.test(k)) || kinds[0] || "", icons: kinds,
             has_community_label: !!$(SELECTORS.chatRowCommunity, row) };
  });
  const header = headerKinds();
  return { rows, header, header_words: header.kind };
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
