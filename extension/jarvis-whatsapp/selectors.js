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
  // F447 (probed on the real page 2026-12-17): the search's results are drawn in the chat list itself: section headers
  // ("Chats", "Messages": rows with no cell-frame-title) and, under "Messages", one row per message found, which holds
  // this test id and is titled with its CHAT's name. Such a row is never a chat: it is never counted or clicked
  chatRowMessageHit: "[data-testid^='chatlist-message-']",
  chatRowUnread: "[data-testid='icon-unread-count']",
  chatRowTime: "[data-testid='chat-list-timestamp']",
  chatRowCommunity: "[data-testid='subgroup-identity']",
  chatRowLabel: "[data-testid='cell-frame-label']",   // the small line above a community group's name
  // v1.46 part 0 (checked on the real page 2026-12-15): a chat row shows nothing that tells a group from a person
  // (its icon words come from the last message's preview), so groups are listed with WhatsApp's own "Groups"
  // filter above the list. Each filter is a div with this test id around a button; aria-pressed="true" marks
  // the one that is on. They are told apart by their words (FILTER_WORDS), since their ids are numbered.
  chatFilter: "[data-testid='filter-button']",
  // the search box above the chat list (a plain input now, not an editable div)
  search: "[data-testid='chat-list-search-container'] input",
  searchContainer: "[data-testid='chat-list-search-container']",
  // logged out: WhatsApp shows a QR code to link this browser (not checked: the owner is logged in)
  loginQr: "canvas[aria-label*='QR' i], div[data-ref] canvas",
  // the open chat
  chat: "#main",
  chatTitle: "[data-testid='conversation-info-header-chat-title']",
  // v1.46 part 0: the open chat is a group when its header's labels say "group" (GROUP_HEADER_WORDS) and none
  // says "contact", or its subtitle lists members, or a message shows its sender (messageAuthor outside a
  // messageQuote). A person's header has a "contact" label and no subtitle unless "online" or "last seen".
  groupHeader: "#main header",
  chatSubtitle: "[data-testid='chat-subtitle']",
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
  // v1.46 part 7 (reactions, D313). NOT yet checked on the real page: nobody has seen how WhatsApp Web draws the
  // reaction button and its emoji picker, so these are a first guess with fallbacks (test ids first, then icon
  // words and labels, English and Hindi: REACT_WORDS). Confirm with `python usertests/whatsapp.py --test-probe`,
  // which describes the newest message's reaction button and picker (structure only), then fix them here.
  reactButton: "[data-testid='msg-react-btn'], [data-testid='react-button'], [data-testid='msg-reaction-btn'], " +
    "[data-icon='react'], [data-icon='react-refreshed'], [data-icon='emoji-react'], [data-icon='reaction']",
  reactPicker: "[data-testid='reaction-picker'], [data-testid='emoji-reaction-picker'], [data-testid='reactions-picker']",
  // what a message shows once it has reactions (a row of the emoji, with counts)
  // F490 (probed on the real page 2026-12-20): a message's reactions are a button with test id reaction-bubble
  // F490: the list a message's reactions open (who reacted) has a count header with this test id
  reactionList: "[data-testid='reaction-count-header']",
  messageReactions: "[data-testid='reaction-bubble'], [data-testid='msg-reactions'], [data-testid='reactions'], [data-testid='message-reactions']",
  // v1.46 part 8 (polls and members, D313). NOT yet checked on the real page: nobody has probed how WhatsApp Web
  // draws a poll card or the group info panel, so these are a first guess with fallbacks (test ids first, then
  // roles, icon words and labels in English and Hindi: POLL_WORDS, INFO_WORDS, VIEW_ALL_WORDS). Confirm with
  // `python usertests/whatsapp.py --test-probe`, which describes the newest poll and the group info panel (structure
  // only), then fix them here.
  pollCard: "[data-testid='poll-message'], [data-testid='msg-poll'], [data-testid='poll-card'], [data-testid='poll']",
  pollQuestion: "[data-testid='poll-title'], [data-testid='poll-question']",
  pollOption: "[data-testid='poll-option'], [data-testid='poll-option-row']",
  pollOptionName: "[data-testid='poll-option-name'], [data-testid='poll-option-text']",
  pollOptionCount: "[data-testid='poll-option-count'], [data-testid='poll-vote-count']",
  pollOptionVoters: "[data-testid='poll-option-voters'], [data-testid='poll-voters']",
  // the group info panel opened from the header, its member rows and a member's name, and its close button
  infoPanel: "[data-testid='group-info-drawer'], [data-testid='chat-info-drawer'], [data-testid='drawer-right']",
  infoClose: "[data-testid='btn-closer-drawer'], [data-testid='drawer-close'], [data-icon='x'], [data-icon='close']",
  memberRow: "[data-testid='group-info-participant'], [data-testid='participant-row'], [data-testid='list-item-participant']",
  memberName: "[data-testid='participant-name'], [data-testid='cell-frame-title']",
  // v1.46 part 10 (housekeeping, D313). NOT yet checked on the real page: nobody has probed a chat row's menu, so these
  // are a first guess (test ids, then icon words). The menu's items are found by their words (ROW_MENU_WORDS). Confirm
  // with `python usertests/whatsapp.py --test-probe`, which describes the row's menu (structure only), then fix them.
  rowMenuButton: "[data-testid='chat-row-menu'], [data-testid='icon-chevron-down-menu'], [data-icon='chevron-down-menu'], " +
    "[data-icon='down']",
  rowMuted: "[data-icon='muted'], [data-testid='icon-muted'], [data-icon='muted-refreshed']",
  rowPinned: "[data-icon='pinned'], [data-icon='pinned2'], [data-testid='icon-pinned'], [data-icon='pinned-refreshed']",
  // v1.46 part 15 (Archived, D315). SEEN on the real page 2026-12-16 (`--probe-archived`, three times): the entry is a
  // button with the test id below (it shows a number); Archived opens as a DRAWER laid over the main list, whose own
  // header (`chatlist-header`) and filter chips stay drawn underneath ("chips drawn" proves nothing); the drawer is a
  // <header> whose <h2> says only "Archived" and, in it, a button labelled "Back" (icon word ic-arrow-back). That header
  // and its Back button are ALWAYS in the page, also while the folder is closed (third probe): "open" is a hit test (the
  // h2 on top, archive.js archivedShown), never "found in the page". NOT yet confirmed: the drawer covering the chips
  // once it has slid in, isolating its panel, the hidden window (the 0.1.65 probe reports them). The older guesses stay
  // as harmless fallbacks.
  archivedEntry: "[data-testid='chatlist-panel-archived-button'], [data-testid='archived-entry'], " +
    "[data-testid='chat-list-archived'], [data-testid='archived-chats']",
  archivedHeading: "header h2, [data-testid='archived-header'], [role='heading']",  // looked at by its words, inside a <header>
  archivedBack: "button[aria-label='Back'], [data-testid='archived-back'], [data-icon='back'], [data-icon='arrow-back']",
  // The open Archived folder's own panel and rows, checked on the real page 2026-12-17 (the fifth probe, 0.1.67): the
  // panel is a div with test id archived-drawer around the header; its list is archived-chatlist, and each chat is a
  // listitem (test id list-item-N) holding the same cell frame as a main row. Not the main list's chat-list rows.
  archivedPanel: "[data-testid='archived-drawer']",
  archivedRow: "[data-testid='archived-chatlist'] [role='listitem']",
  mainHeader: "[data-testid='chatlist-header']",  // the main list's header: never inside the Archived drawer
  // v1.46 part 11 (voice notes, pictures and documents, D313). NOT yet checked on the real page: nobody has probed how
  // WhatsApp Web draws a voice note's player, a picture's full file or a document's link, so these are a first guess
  // (test ids, icon words, blob: addresses). A missing part is a clear error, never a guess. Confirm with
  // `python usertests/whatsapp.py --test-probe`, which describes the parts the newest messages of each kind have
  // (structure only: no names, no words, no file content), then fix them here.
  messageVoice: "[data-testid='audio-play'], [data-testid='ptt-play'], [data-icon='audio-play'], [data-icon='ptt-status'], " +
    "[data-testid='msg-audio'], audio",
  voicePlay: "[data-testid='audio-play'], [data-testid='ptt-play'], [data-icon='audio-play'], button[aria-label*='play' i]",
  messageDocument: "[data-testid='document-thumb'], [data-testid='msg-document'], [data-testid='document-name'], " +
    "[data-icon^='document']",
  documentName: "[data-testid='document-name'], [data-testid='document-title']",
  blobAudio: "audio[src^='blob:']",
  blobImage: "img[src^='blob:']",
  blobLink: "a[href^='blob:']",
};

// what health() must find while logged in (the open-chat parts only once a chat is open)
// eslint-disable-next-line no-unused-vars
const NEEDED_ALWAYS = ["mainScreen", "chatList", "search"];
// eslint-disable-next-line no-unused-vars
const NEEDED_IN_CHAT = ["chat", "chatTitle", "messages", "composer"];

// v1.46 part 0: the chat list's filters by their words (English and Hindi), and the words in the open chat's header
// labels (aria-label, title) that mark a group or a person. Labels holding the chat's own name are skipped.
// eslint-disable-next-line no-unused-vars
const FILTER_WORDS = { all: ["all", "सभी"], groups: ["groups", "ग्रुप", "समूह"], unread: ["unread", "अपठित"] };
// eslint-disable-next-line no-unused-vars
const GROUP_HEADER_WORDS = { group: /group|community|ग्रुप|समूह|कम्युनिटी/, contact: /contact|profile|business|संपर्क|प्रोफ़ाइल/ };

// v1.46 part 7: the words of a message's reaction button (its aria-label or icon word), when no test id fits; and the
// only emoji the extension reacts with (the daemon's list, checked here a second time). NOT yet checked on the real page.
// eslint-disable-next-line no-unused-vars
const REACT_WORDS = ["react", "reaction", "add reaction", "प्रतिक्रिया", "रिएक्ट", "इमोजी"];
// eslint-disable-next-line no-unused-vars
// compared without the variation selector (U+FE0F); F490: only emojis WhatsApp's quick picker shows
const REACTIONS = ["👍", "❤", "😂", "🙏"];

// v1.46 part 8: words (English, Hindi) that mark a poll's card, the header's button for the group info, the panel's
// "view all members" row and a "You" row. NOT yet checked on the real page.
// eslint-disable-next-line no-unused-vars
const POLL_WORDS = /poll|पोल|मतदान/i;
// eslint-disable-next-line no-unused-vars
const INFO_WORDS = ["group info", "ग्रुप की जानकारी", "ग्रुप जानकारी"];
// eslint-disable-next-line no-unused-vars
const VIEW_ALL_WORDS = /view all|see all|सभी देखें/i;
// eslint-disable-next-line no-unused-vars
const YOU_WORDS = ["you", "आप"];

// v1.46 part 10: the words of a chat row's menu items (English only until the real menu is probed: a missing item is
// a clear error, never a guess), how long a mute lasts (hours -> the choice's words; 0 = always) and its confirm button.
// eslint-disable-next-line no-unused-vars
const ROW_MENU_WORDS = { mute: ["mute notifications"], unmute: ["unmute notifications"], pin: ["pin chat"],
  unpin: ["unpin chat"], archive: ["archive chat"], unarchive: ["unarchive chat"], read: ["mark as read"],
  unread: ["mark as unread"] };
// eslint-disable-next-line no-unused-vars
const MUTE_CHOICES = { 8: ["8 hours"], 168: ["1 week"], 0: ["always"] };
// eslint-disable-next-line no-unused-vars
const MUTE_CONFIRM = ["mute"];

// v1.46 part 15: the Archived entry by its words ("Archived", maybe with a number), and the Archived view's heading.
// English only. The entry's test id and the header's <h2> were seen on the real page 2026-12-16; these words are the fallbacks.
// eslint-disable-next-line no-unused-vars
const ARCHIVED_ENTRY_WORDS = /^archived\s*\d*$/i;
// eslint-disable-next-line no-unused-vars
const ARCHIVED_HEADER_WORDS = ["archived"];

// the words WhatsApp shows when an item can't be found by its id or icon: English and Hindi, matched exactly
// eslint-disable-next-line no-unused-vars
const MENU_WORDS = {
  menuReply: ["reply", "जवाब दें"],
  menuDelete: ["delete", "हटाएं", "डिलीट करें"],
  menuEdit: ["edit", "एडिट करें", "संपादित करें", "बदलें"],
  deleteForEveryone: ["delete for everyone", "सभी के लिए हटाएं", "सभी के लिए डिलीट करें"],
  deleteButton: ["delete", "हटाएं", "डिलीट करें"],
  cancel: ["cancel", "रद्द करें"],
  // F486: the chat menu's own item, the only one ever clicked there (the menu also holds Exit group and Clear chat)
  closeChat: ["close chat", "चैट बंद करें"],
  chatMenu: ["menu", "मेनू"],
};
