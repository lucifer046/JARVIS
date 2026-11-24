// Every part of WhatsApp Web's page that Jarvis looks for, in ONE place (whatsapp.md §6).
//
// WhatsApp changes its page now and then. When it does, health() says which of these is no longer found
// and reading pauses ("WhatsApp changed its page"), instead of Jarvis reading the wrong thing. Fix the
// selector here and nowhere else (`python usertests/whatsapp.py --probe` shows how the page is built).
//
// Checked on the real page 2026-11-16 (WhatsApp Web, Chrome 157), with and without a chat open: the page
// marks its parts with data-testid names, which are steadier than its generated class names.

// eslint-disable-next-line no-unused-vars
const SELECTORS = {
  // logged in and loaded: the main screen, and the list of chats on the left (it scrolls inside #pane-side)
  mainScreen: "[data-testid='wa-web-main-screen']",
  chatList: "[data-testid='chat-list']",
  chatListScroller: "#pane-side",
  // one chat in the list, its name, its unread badge, its time; a community's group carries its community's name
  chatRow: "[data-testid='chat-list'] [role='row']",
  chatRowClick: "[data-testid='cell-frame-container']",
  chatRowTitle: "[data-testid='cell-frame-title']",
  chatRowUnread: "[data-testid='icon-unread-count']",
  chatRowTime: "[data-testid='chat-list-timestamp']",
  chatRowCommunity: "[data-testid='subgroup-identity']",
  chatRowLabel: "[data-testid='cell-frame-label']",   // the small line above a community group's name
  // the search box above the chat list (a plain input now, not an editable div)
  search: "[data-testid='chat-list-search-container'] input",
  // logged out: WhatsApp shows a QR code to link this browser (not checked: the owner is logged in)
  loginQr: "canvas[aria-label*='QR' i], div[data-ref] canvas",
  // the open chat
  chat: "#main",
  chatTitle: "[data-testid='conversation-info-header-chat-title']",
  messages: "[data-testid='conversation-panel-messages']",
  composer: "[data-testid='conversation-compose-box-input']",
  // one message (its data-id; whether it is yours is read from the bubble: content.js isOwn) and its parts
  message: "[data-testid='conversation-panel-messages'] [data-id]",
  messageHeader: "[data-pre-plain-text]",        // "[18:15, 16/11/2026] Name: "
  messageAuthor: "[data-testid='author']",
  messageText: "[data-testid='selectable-text']",
  messageQuote: "[data-testid='quoted-message']",
  messageImage: "[data-testid='image-thumb']",
  // sending (part 5). NOT yet checked on the real page: a first guess with fallbacks, confirmed on the owner's
  // test chat (`python usertests/whatsapp.py --test-probe` and `--test-dry`)
  sendButton: "[data-testid='compose-btn-send'], button[aria-label='Send'], [data-icon='send'], [data-icon='wds-ic-send-filled']",
  messageMenuButton: "[data-testid='icon-down-context'], [data-icon='down-context'], [aria-label='Context menu']",
  menuItem: "[role='application'] li, [role='menu'] [role='menuitem'], [role='menu'] li, li[data-testid^='mi-']",
  // one menu item, found by WhatsApp's own ids and icons first (the same in every language)
  menuReply: "[data-testid='mi-msg-reply'], [data-icon='reply'], [data-icon='reply-refreshed']",
  menuDelete: "[data-testid='mi-msg-delete'], [data-icon='delete'], [data-icon='delete-refreshed']",
  // F141: only its test id (an "edit" icon also appears outside menus); else found by its words or icon in the menu.
  // NOT yet checked on the real page: confirm with `python usertests/whatsapp.py --test-probe`
  menuEdit: "[data-testid='mi-msg-edit']",
  dialog: "[role='dialog'], [role='alertdialog'], [data-animate-modal-popup='true']",
  deleteForEveryone: "[data-testid='popup-controls-delete-for-everyone'], [data-testid='delete-for-everyone']",
  messageSent: "[data-icon='msg-check'], [data-icon='msg-dblcheck'], [data-icon='msg-dblcheck-ack']",
  messagePending: "[data-icon='msg-time']",
  messageDeleted: "[data-icon='recalled']",
};

// what health() must find while logged in (the open-chat parts only once a chat is open)
// eslint-disable-next-line no-unused-vars
const NEEDED_ALWAYS = ["mainScreen", "chatList", "search"];
// eslint-disable-next-line no-unused-vars
const NEEDED_IN_CHAT = ["chat", "chatTitle", "messages", "composer"];

// the words WhatsApp shows when an item can't be found by its id or icon: English and Hindi, matched exactly
// eslint-disable-next-line no-unused-vars
const MENU_WORDS = {
  menuReply: ["reply", "जवाब दें"],
  menuDelete: ["delete", "हटाएं", "डिलीट करें"],
  menuEdit: ["edit", "एडिट करें", "संपादित करें", "बदलें"],
  deleteForEveryone: ["delete for everyone", "सभी के लिए हटाएं", "सभी के लिए डिलीट करें"],
  deleteButton: ["delete", "हटाएं", "डिलीट करें"],
  cancel: ["cancel", "रद्द करें"],
};
