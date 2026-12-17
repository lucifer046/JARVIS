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
- **Always asks:** deleting or moving your files, clicks that spend money, and closing everything while you are in
  a call. Several files are one question that
  names them; files are deleted for good (no Trash, no undo) only when you say "for good" or "permanently", and that
  question says it can't be undone. A spoken yes while music or a video
  plays doesn't count: press Super+Y instead.
- **Never done:** deleting system files, killing processes, `sudo`, buying anything. Jarvis never types passwords,
  card numbers or one-time codes.
- **Undo and stop.** The last 10 changes from the last 5 minutes can be undone; Super+A stops speech, Claude, the
  request and the microphone at once.

### Your data
- **Stays on your PC.** Settings, history, memories, logs and keys live in `~/.jarvis/`, written readable by you only.
  So do the WhatsApp messages you typed yourself that Jarvis keeps to learn your writing style (from your checks
  and one read-back of your groups; never other people's, and `python run.py style forget` deletes them).
  So do what your groups decided (a short line each, kept 90 days, for "what did we decide?") and the messages you
  scheduled for later.
  API keys go in the system keyring (the login Keychain on a Mac) or `~/.jarvis/config/secrets.env` (`0600`) and are
  never written to a log.
- **What leaves it:** your voice while you talk (to AssemblyAI and Groq), requests the instant rules can't handle (to
  Claude, through your own Claude Code login), a city's name when you ask for its weather (to Open-Meteo, no account),
  and a picture of your screen only when you allow it. Pictures of the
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
- **Browser control is opt-in per Chrome profile** and acts only in tabs Jarvis opened itself. The two exceptions are
  closing, when you ask for it: a whole profile ("close my work profile") or one site ("close YouTube" closes its
  tabs). Both go through the safety gate like any change, and WhatsApp Web is never closed this way. WhatsApp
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
  an auto reply has.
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
