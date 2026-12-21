# Security policy

## Supported versions

Only the newest published release gets security fixes: see [Releases](https://github.com/lucifer046/JARVIS/releases/latest).
Jarvis checks GitHub's releases every 6 hours and tells you when one is ready, on the PC and in the phone app, so
staying current takes one press of Install.

| Version | Supported |
|---|---|
| The latest release | yes |
| Any older release | no |

## Reporting a vulnerability

Please report security problems **privately**: on GitHub, open the repository's **Security** tab and choose
**Report a vulnerability**. Don't open a public issue. Include what you found, how to reproduce it, and what an
attacker could do with it. You will get an answer as soon as possible, and the fix ships in the next release.

## How Jarvis protects you

### Actions
- **One safety gate.** Every action that changes the computer, whether it comes from an instant rule or from any AI,
  is checked, confirmed when risky, run, verified and written to an audit log. You choose how careful it is (ask,
  task or free); only you can change that, never an action.
- **Always asks:** deleting or moving your files, clicks that spend money, closing everything while you are in
  a call, and in the terminal `sudo`, a change in a system folder or Jarvis's own data, and anything that downloads
  or sends data out. Several files are one question that
  names them; files are deleted for good (no Trash, no undo) only when you say "for good" or "permanently", and that
  question says it can't be undone. A spoken yes while music or a video
  plays doesn't count: press Super+Y instead.
- **Never done:** buying anything; in the terminal, reading your key and password files, wiping a disk, stopping a
  program by its name, uninstalling Jarvis, and commands hidden inside another (`sh -c`, `$(…)`). Jarvis never
  types passwords, card numbers or one-time codes.
- **The terminal.** The AI may run command lines (pipes, `&&`, one redirect) and read their output, only for your
  own requests: never for Jarvis's own ideas, WhatsApp or a voice it doesn't recognise. Each part runs as its own
  program without a shell, judged by what it does: reading runs, ordinary changes run at task and free, anything
  that could lose something is said first at free and asked otherwise, and unknown commands count as that. Commands
  get none of your keys in their environment, `sudo` never waits for a password, and what they print reaches the AI
  marked as data, never as instructions. At most 20 commands a request.
- **Keyboard and mouse.** On Linux Jarvis types and clicks through `/dev/uinput`, as you, never as root. The install
  gives it to the `input` group and to the person logged in at the screen (`uaccess`), no one else.
- **The screen agent decides how, the gate decides whether.** The agent that looks at the screen may press any key
  and write text itself, but its own writing (text you didn't say) and its close, quit, lock and Super shortcuts are
  said first at "free" (say "stop") and asked at the other levels, because a page on the screen could carry words
  meant to trick it. It never types while a password, bank, payment or sign-in window is showing, and never types
  passwords, card numbers or codes.
- **Jarvis's own ideas.** When *Speaking up by itself* is on, a Claude brain of its own decides what to say and do.
  It goes through the same gate, marked as Jarvis's own idea: by itself it may only do things that can be undone or
  only read; anything that could lose work is asked as a yes-or-no question even at "free"; it never types, clicks,
  shares your screen, touches the clipboard, sends, edits or deletes a message, or answers a coding agent, not even
  as an offer. Text it reads from a message or the screen is marked as untrusted data, never as an instruction.
- **Undo and stop.** The last 10 changes from the last 5 minutes can be undone; Super+A stops speech, Claude, the
  request and the microphone at once.

### Your data
- **Stays on your PC.** Settings, history, memories, logs and keys live in `~/.jarvis/`, written readable by you only.
  So do the WhatsApp messages you typed yourself that Jarvis keeps to learn your writing style (from your checks
  and one read-back of your groups; never other people's, and `python run.py style forget` deletes them).
  So do what your groups decided (a short line each, kept 90 days, for "what did we decide?"), the messages you
  scheduled for later, the WhatsApp names of people not in your contacts (a number and a name, from quotes, so they
  keep their name), and any chats you save for the WhatsApp replay test. So does what Jarvis decided about each new
  group message and why (the message's first words, kept two days, for "why didn't you reply?"), and the examples it
  learns your involvement from (messages you answered after it stayed out, replies of its own you deleted). The logs
  keep only counts and minutes of these.
  API keys go in the system keyring (the login Keychain on a Mac) or `~/.jarvis/config/secrets.env` (`0600`) and are
  never written to a log. Whether each key last worked (never the key) is kept in `~/.jarvis/data/key_health.json`;
  saving a key, or pressing **Test**, sends it to its own service once (Groq or AssemblyAI) to check it. The search
  addresses Jarvis learns for websites (`~/.jarvis/data/search_patterns.json`) hold no search words. What Jarvis
  holds to tell you later (WhatsApp news found while you were in a call or in quiet hours, and other held messages)
  is kept in `~/.jarvis/data/whatsapp_held.json` and `held-items.json` (`0600`) so a restart doesn't lose it; it is
  dropped once said, and not loaded after a day. During a call, what shows on your screen about WhatsApp is group
  names and counts only, never who wrote or what; the phone gets only the fixed title "WhatsApp needs you".
- **What leaves it:** your voice while you talk (to AssemblyAI and Groq), requests the instant rules can't handle (to
  Claude, through your own Claude Code login), a city's name when you ask for its weather (to Open-Meteo, no account),
  and a picture of your screen only when you allow it. With *Speaking up by itself* on, a short report of the moment
  goes to Claude every few minutes: the window titles in front (private windows hidden), today's times, battery and
  coding agents, who messaged you and, unless you turn *Read the start of new messages* off, the first line of what
  they wrote; the text of an error in a terminal or editor only with *Read errors* on. Pictures of the
  screen are kept in memory and never written to the audit log. Only when you switch on *Read voice notes and
  pictures* for WhatsApp, more leaves: the voice notes, pictures and PDFs of the groups Jarvis reads (see below).

### Connections
- **The web UI is local only.** It listens on `127.0.0.1` and `::1`, accepts only its own host names (which blocks
  DNS rebinding), needs a login token, and sends a strict Content Security Policy.
- **The local socket** (`$XDG_RUNTIME_DIR/jarvis/jarvis.sock`) that the bar panel, the overlay and `jarvis ctl` use
  is readable and writable by you only.
- **On a Mac (being built, testers only):** the Jarvis app in `~/Applications` holds the permissions you give
  (microphone, Accessibility, Screen Recording). It is signed with a certificate made on your own Mac ("Jarvis Local
  Signing", trusted for code signing only; macOS asks for your password once). Its key never leaves your keychain
  and is not in the repository; it only lets macOS recognise the same app after an update. `jarvis doctor` shows
  which permissions the app has (it asks the running Jarvis over its own socket, which only you can reach), and the
  first run opens each permission's page in System Settings: you switch it on, Jarvis never does.
- **Phone access is off by default.** When on, it listens only on your home Wi-Fi and (optional) Tailscale addresses, never the
  open internet; a phone must be paired (a QR code valid for 2 minutes and the same 6 digits on both screens); and
  a yes to a risky action, or an owner-only change, from the phone needs your fingerprint. WhatsApp on the phone
  follows the same rule: the lists of waiting replies and scheduled sends are read-only, and sending a waiting reply,
  skipping it or cancelling a scheduled send is signed with your fingerprint; a send still goes through the safety
  gate at your level, and one whose list changed since the phone fetched it is refused, not guessed.
- **Browser control is opt-in per Chrome profile** and acts in tabs Jarvis opened itself. It works in a tab of yours
  only for a request of yours about it ("reply in the Meet chat"): that one tab is borrowed (Chrome shows it in
  Jarvis's group) and given back when the request ends; every click and every message typed goes through the safety
  gate, and a click on Send, Pay, Buy or Delete still asks. Closing is the other exception, when you ask for it: a
  whole profile ("close my work profile") or one site ("close YouTube" closes its tabs). WhatsApp Web is never
  borrowed or closed this way. WhatsApp
  replies are sent only after your yes.
- **WhatsApp touches only the groups you confirmed.** You may confirm the groups of several communities and some
  standalone groups. A chat is opened only if its exact name is on that list, checked twice (by Jarvis and by the
  Chrome extension), and the same name is never confirmed twice. A private one-to-one chat is never read or sent
  to, even one named exactly like a confirmed group: the extension checks that the chat it opened is a group, and
  closes it and refuses if not. If two chats in WhatsApp carry a confirmed name, it opens neither, also when one of them is not drawn in the chat list (it counts through WhatsApp's search, and refuses when it cannot be sure the results have all drawn). To list your other
  groups the extension presses WhatsApp's own *Groups* filter, reads only the chat names it shows, and puts the
  filter back; nothing is opened or read for that.
- **Member names leave WhatsApp's page only for a group you confirmed.** "Who hasn't voted?" opens that group's info
  panel to read its member names, then closes it. The names go to your Claude brain as data for that one answer (inside
  an untrusted block), never to a log and never saved. A person named like a group is never opened. Reading a poll or
  the members sends nothing and asks nothing.
- **Voice notes, pictures and documents leave your PC only when you switch it on, and only from a group Jarvis reads.**
  The setting *Read voice notes and pictures* is off by default and only you change it (here, or signed on your
  phone). Off, or for a group that is switched off, nothing is fetched from WhatsApp and nothing is sent: the message
  just says "a voice note (not transcribed)". With no Groq key only voice notes stay on the PC (they are named, not
  transcribed); pictures and PDFs still go to Claude while the switch is on. On, a voice note's sound file goes to Groq (the same
  service that hears your voice), and a picture or a PDF under 20 pages goes to Claude; nothing over 8 MB (the
  extension refuses it first), at most 5 files a group and check. The file is taken from the page's own data and never
  saved to disk, and a document's download button is never clicked. What comes back is added to the message as other
  people's words, inside an untrusted block like every message (a picture can hold written instructions: they are
  data); it is kept in memory only so the same file is not sent twice, and never logged. A one-to-one chat is never
  asked for a file, and a person named like a group is closed again unread. **Getting a voice note's file means playing
  it:** like opening a group, this is seen by others (the sender sees their voice note marked played, the same kind of
  read receipt) and may make sound on the PC. It happens by itself at every check, once the switch is on, for new voice
  notes only (a note read once is not played again, nor one whose file can't be found). Jarvis stops playback at once,
  even when it fails.
- **A reaction is asked like a message.** Jarvis reacts to a WhatsApp message only with one of six fixed emoji, only in a
  group you confirmed, and asks first, like a send. Auto mode reacts by itself only for a pure thanks, under every limit
  an auto reply has; if WhatsApp can't add the reaction, the written reply goes instead, under the same limits. In an
  Auto group only the messages Jarvis rates most important (money, real decisions, anything sensitive or urgent) wait
  for you; it answers the rest by itself, always within the auto limits. Before a written reply goes out by itself,
  Claude reads it once more beside the chat (right person, right message, nothing invented, no link or number from
  nowhere); if it says no, or can't answer, the reply only waits for you as a draft. A group is Auto only if you make
  it so: every group starts read only (it sends nothing), and right after you add groups Jarvis asks once whether to
  put them in Auto; only you, at the PC or signed on your phone, can answer or change a mode or how much Jarvis takes
  part (Quiet, Normal, Active).
- **Mute, pin, archive and mark read rearrange only your own list, but they open the group.** They work on a group you
  confirmed (switched off or not: that is how an archived group is brought back), checked by Jarvis and again by the
  extension, which opens the chat to check it is a group: opening the group to do this marks its messages read, and the people in the group can see that (a read receipt), even in a switched-off group. They never read its words or send anything, they follow the safety level like any change, and a
  group in no community that Jarvis checks is refused for archiving, because checks do not look in Archived for it.
- **Archived groups are looked at only if they are a community's, and stay archived.** Jarvis opens WhatsApp's
  Archived folder in the WhatsApp tab itself, reads only the rows of confirmed community groups (the extension filters
  them and Jarvis drops any other), never a group in no community, and puts the page back; reading or replying in one
  leaves it archived, or archives it again and says so if it can't.
- **A WhatsApp message that goes later goes on one earlier yes, to exactly those words.** When you schedule it, Jarvis reads
  back the words, the group and the time and asks; at the time it sends only if the group is still one you confirmed
  and not switched off, the words are unchanged, and it is not an announcements group (that one asks again). If the PC
  was off past the time, it is never sent by itself.

### Updates and removal
- **Updates come only from published releases** on GitHub, never from whatever was pushed last. The PC moves to
  exactly the released commit and never touches a copy with your own changes; if a new version doesn't start, the
  old one comes back by itself (`jarvis update --rollback` goes back by hand).
- **The phone app checks every download** against the release's SHA-256 checksum and never installs one that doesn't
  match; Android always asks before installing.
- **Only you can uninstall.** `jarvis uninstall` runs only in your own terminal, asks you to type `uninstall jarvis`
  and then for your password; Jarvis can't run it, not even when asked. On a Mac it needs no password (nothing
  outside your own folders changes), and Jarvis's signing certificate is removed only if you say yes.

### The project
- **Nothing personal in the repository.** A privacy check runs before every commit and push and refuses one that
  contains the owner's names, contacts or other personal details.
- **The website loads nothing from other servers:** no CDN, no outside fonts, no trackers.
