"""The schemas of the cloud brain's grouped tools (D52): the names, words and arguments Claude sees.

    from jarvis.brain.claude.schemas import TOOLS   # sent by mcp_server.py, also used by the backup brains

Only data lives here; what each tool call does is in tools.py (to_actions). Kept apart so the long tool
texts don't push tools.py past the size limit. Every wording here is something Claude reads on each turn,
so a change to a description changes how Claude behaves: tests lock the important sentences.
"""



def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    """One MCP tool schema."""
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties, "required": required,
                            "additionalProperties": False}}


def _enum(*values: str, about: str = "") -> dict:
    """A string argument limited to these values."""
    return {"type": "string", "enum": list(values), **({"description": about} if about else {})}


STR, NUM, BOOL = {"type": "string"}, {"type": "number"}, {"type": "boolean"}
# v1.48 (D334): which apps use the most memory or CPU is the shell tool's (ps adds up each app), not a topic here
TOPICS = ("battery", "cpu_temp", "memory", "disk", "uptime", "ip", "cpu", "wifi",
          "bluetooth", "time", "power_profile", "windows", "timers", "now_playing")

TOOLS = [
    _tool("apps", "Open (or bring forward), focus or close an app by its exact launcher name or a common alias "
          "(files, terminal, browser, vs code). Closing always asks the user first; with workspace, only the app's "
          "windows on that workspace close. op close_workspace closes every window on a workspace (workspace; "
          "keep: app names to leave open, comma separated); op close_all = every window on EVERY workspace in one "
          "step (keep; then: shutdown or restart afterwards): use it for 'close everything (and shut down)', never "
          "one workspace at a time. A terminal running Claude Code is never closed; "
          "the Claude desktop app closes like any app. \"Close WhatsApp\" = op close, name whatsapp (the "
          "whatsapp tool's op close only closes a chat). To know what is on a workspace, ask computer_info "
          "windows first; if several windows could be meant, ask which.",
          {"op": _enum("open", "focus", "close", "close_workspace", "close_all"), "name": STR, "workspace": STR,
           "keep": STR, "then": _enum("shutdown", "restart")},
          ["op"]),
    _tool("window", "Act on a window: the focused one, or the windows of an app. move_to_workspace needs "
          "workspace (1-10 or 'empty'). all=true acts on every window of the app. close shuts the WHOLE window "
          "with all its tabs: for a browser tab use the browser tool's op close_tab instead. Jarvis's own control "
          "panel (web UI) is not in any window list: close it with run_action ui.close (open it with ui.open).",
          {"op": _enum("close", "maximize", "fullscreen", "float", "pin", "minimize", "move_to_workspace",
                       "focus_title"),
           "app": {**STR, "description": "app name; leave out for the focused window"},
           "all": BOOL, "workspace": STR,
           "title": {**STR, "description": "focus_title: words from a window's title or a browser tab's name "
                                           "(\"switch to the Meet tab\"); finds tabs behind other tabs too"}},
          ["op"]),
    _tool("workspace", "Switch the screen to a workspace (1-10, or 'empty' for the first empty one).",
          {"number": STR}, ["number"]),
    _tool("keyboard", "Type text into the focused app, or press one shortcut like ctrl+t, alt+tab, enter, f5.",
          {"op": _enum("type", "keys"), "text": STR, "keys": STR}, ["op"]),
    _tool("mouse", "Click (optionally at x,y screen points) or scroll the mouse wheel.",
          {"op": _enum("click", "double_click", "right_click", "scroll"), "x": NUM, "y": NUM,
           "direction": _enum("up", "down")}, ["op"]),
    _tool("screen", "Look at the focused window: op read = see the "
          "whole window (its picture, or its text when pictures aren't allowed): use it for ANY question about what "
          "is on the screen; "
          "describe it in a line, copy its text, click "
          "visible words (ordinal 2 = the second match, -1 = the last), or save a screenshot. op agent (goal) = the "
          "screen agent: Jarvis looks at the whole screen, moves the real pointer and clicks step by step until the "
          "goal is reached (Chrome's share chooser, an icon with no words, a button on a tab the user opened, any "
          "app). Use it when click_text or the browser can't find the thing; goal in plain words, e.g. 'click the "
          "Join now button' or 'search lofi beats in the YouTube search box'. It works in ANY app (VS Code, a "
          "terminal, a site): it presses any key or shortcut and can write text itself, so a goal may be 'replace the "
          "code in the editor with: <the whole code>' or 'delete the second def line'; put the full text to write in "
          "the goal, and hard=true for writing or fixing text (the stronger model looks from the first step). "
          "op peek = look at a workspace "
          "(workspace 1-10) or one window (app: its name, e.g. chrome), even one that isn't on screen: send false = "
          "say in words what is happening there (nothing is sent); send true = send the picture to the user's "
          "phone; send true and tell true = send it and also say what is on it. Whenever the user asks for a "
          "screenshot, a picture, or to see the screen, send must be true (add tell true if they also ask what is "
          "happening or to tell them). op screenshot saves a file on the PC instead.",
          {"op": _enum("describe", "read", "copy_text", "click_text", "screenshot", "agent", "peek"), "text": STR,
           "goal": STR, "ordinal": NUM, "what": _enum("screen", "window", "region"), "workspace": STR, "app": STR,
           "send": BOOL, "tell": BOOL, "hard": BOOL}, ["op"]),
    _tool("media", "Control the media player that is playing (music, video).",
          {"op": _enum("play", "pause", "toggle", "next", "previous")}, ["op"]),
    _tool("sound", "Set the speaker or microphone volume ('40', '+10', '-10') or mute/unmute it.",
          {"device": _enum("speaker", "microphone"), "level": STR, "mute": BOOL}, ["device"]),
    _tool("display", "Screen brightness ('60', '+10', '-10'; never below 5), night light, do-not-disturb, or "
          "clear all notifications.",
          {"op": _enum("brightness", "night_light", "do_not_disturb", "clear_notifications"), "level": STR,
           "on": BOOL}, ["op"]),
    _tool("connectivity", "Turn Wi-Fi or Bluetooth on or off. Turning Wi-Fi off always asks the user first.",
          {"what": _enum("wifi", "bluetooth"), "on": BOOL}, ["what", "on"]),
    _tool("power", "Lock the screen, sleep / shut down / restart the COMPUTER (these three always ask; never for "
          "Jarvis itself: 'restart yourself' is the user's own control words, F350), set "
          "the power profile, or No-lock mode (on: the PC never locks by itself or sleeps for some hours, so Jarvis "
          "can work while the user is away; the screensaver still runs).",
          {"op": _enum("lock", "sleep", "shutdown", "restart", "profile", "no_lock"),
           "profile": _enum("performance", "balanced", "power-saver"), "on": BOOL, "hours": NUM}, ["op"]),
    _tool("timer", "Set a timer or reminder (in_minutes, or at 'HH:MM' 24-hour local time; text = what to "
          "remind), list them, or cancel the next one / all.",
          {"op": _enum("set", "list", "cancel"), "in_minutes": NUM, "at": STR, "text": STR,
           "which": _enum("next", "all")}, ["op"]),
    _tool("computer_info", "Answer a question about the computer, read-only and instant.",
          {"topic": _enum(*TOPICS)}, ["topic"]),
    _tool("jarvis_voice", "Change how Jarvis sounds: voice F1-F5 / M1-M5, or speaking speed 0.7-1.5.",
          {"voice": STR, "speed": NUM}, []),
    _tool("notify", "Show a desktop notification; phone=true sends it to the user's phone instead (ntfy).",
          {"title": STR, "text": STR, "phone": BOOL}, ["title"]),
    _tool("shell", "The terminal (D334): run a command line and read what it prints, like Claude Code; call it again "
          "for the next step. Pipes, && || ; and one > or >> work; no variables or $(...). A `cd` holds for the "
          "next lines. Reads run at once; other commands are judged by what they do (Jarvis's safety gate says "
          "or asks when it must, so never ask first). Use it for system questions (memory and CPU per app: "
          "ps -eo rss,comm, summed per app; free -h; df -h; journalctl -k for apps killed for memory) and file "
          "work; never to close apps (the apps and window tools do that).", {"command": STR}, ["command"]),
    _tool("find_action", "Search every action Jarvis can do (for anything the other tools don't cover).",
          {"query": STR}, ["query"]),
    _tool("run_action", "Run an action found with find_action, by its kind and arguments.",
          {"kind": STR, "args": {"type": "object"}}, ["kind"]),
    _tool("whatsapp", "The user's confirmed WhatsApp chats (communities' groups and other groups they chose): "
          "op check = what is new in every group, what needs "
          "the user, what you could answer; op summary = one group, by the words the user said for it (group); "
          "op refresh = read one group's day again from scratch, forgetting its saved summaries (\"refresh that "
          "group\"; group: the words for it, or empty for the group in focus); op sent = what Jarvis sent today; "
          "op send = send a message for the user (D335). text: the message EXACTLY as it will be sent, nothing "
          "else (Jarvis never re-words it): when they dictate it, their words, fixing only misheard words and "
          "leaving out \"reply that\"; when they ask you to rewrite, reframe, correct or frame it, or give the "
          "content and say \"frame it yourself\", the finished message from their content: correct grammar, "
          "nothing repeated, every point they made and nothing new, no title or greeting they didn't say (a woman "
          "is ma'am, never sir), in the language they spoke, Hindi in English letters. Or from_clipboard=true when "
          "they ask to send / paste what is on their clipboard: Jarvis reads it and reads it back; group: the "
          "words they used for the group, if any; groups: for ONE message to several groups (\"tell Events Team "
          "and Tech Wing …\") the words for each, comma-separated; to: the person it replies to, if any; style: "
          "funny or contextual ONLY when the user asks Jarvis to write a reply from the chat and gives no content, "
          "e.g. \"reply something funny\", \"send something according to you\"; then text = their wish, if any; "
          "language (with style only): english or hindi when the user names the message's language (\"in "
          "English\", \"in Hindi\", \"Hinglish mein\"); left out = the language of the message answered (Hindi "
          "is written as Hinglish in English letters); "
          "in_minutes or at (HH:MM, 24-hour, like the timer tool): send LATER, once, to ONE group, no tag; "
          "tag: the people to @mention, comma-separated, as the user named them (\"tag Rahul and say …\" -> "
          "tag Rahul, text = the rest), or all for \"tag everyone\" / \"@all\"; never put the @names in text). "
          "Jarvis finds the message, tidies or writes the text and asks the user first. "
          "op react = react to one message with an emoji (emoji: one of 👍 ❤️ 😂 🙏 ONLY; to: who wrote it; "
          "group if said): Jarvis finds the message and asks first. op edit = change the "
          "user's own last message there IN PLACE (\"edit the last message\", \"correct it\", \"it's Rahul not "
          "Hush\"): old = the wrong words, new = the right ones, or text = the whole new message; group if said. "
          "Jarvis reads back old -> new and asks. An edit is NEVER done as delete + send: if editing isn't "
          "possible, tell the user and do a delete + send only after they say yes to that. op delete = delete "
          "the user's own last message there for everyone, typed by them or sent by Jarvis (group: the words for "
          "the group, if said); Jarvis finds it, reads it back and asks. Never anyone else's message. "
          "op later = scheduled sends (op send with in_minutes or at: Jarvis asks once NOW, with the time, then sends "
          "at the time without asking): do list (default), cancel (which: its id, next or all) or send_missed "
          "(which: its id): a scheduled message missed because the PC was off is NOT sent by itself; Jarvis says "
          "so once, and it goes only on \"send it now\", asked as a fresh send. "
          "op decisions = what the groups decided (words: the topic, e.g. fest budget): searched in what Jarvis "
          "saved from past checks, never read from WhatsApp again; say plainly when nothing is found. "
          "op why = what Jarvis decided about recent messages by itself and why, and today's totals (group, to: a "
          "person, both optional): for \"why didn't you reply to X?\" or \"how many did you answer today?\"; "
          "answer from it in a sentence or two. "
          "op poll = the newest poll in a group: its options and vote counts (group; a read, nothing is asked; say "
          "plainly when there is no poll). op unanswered = who has not answered: the members who have not voted in "
          "the group's newest poll, or who wrote nothing after the user's last question (group; about: poll or "
          "question, left out = the poll if there is one); a read, nothing is asked; say so if it cannot tell. "
          "op chat = housekeeping on one group's chat row (it rearranges only the user's own list, but Jarvis "
          "opens the group first, which marks its messages read and others can see that; group; do: mute | "
          "unmute | pin | unpin | archive | unarchive | read | unread; hours: 8, 168 for a week or 0 for always, "
          "for mute, left out "
          "= 8). Archiving a group Jarvis checks is refused with the reason: say it, and offer to switch the group "
          "off first only if the user wants. Jarvis does it and says what happened; \"undo that\" reverses it. "
          "op open = open one of the user's community groups on screen (group: the words they used); op close = "
          "close only the CHAT that is open (\"close this chat\"); WhatsApp stays open: to close WhatsApp itself "
          "use apps op close, name whatsapp (if op close fails, say so; never offer to close WhatsApp unless "
          "asked); op stop = stop a running check (\"skip the check\"; "
          "never say a check was skipped or stopped unless this says done); op links = the links shared in a group "
          "today (group, or empty for the group in focus), newest first: to open \"that Canva link\", call it, "
          "then the browser tool op open with the url. Only community groups: private chats "
          "can't be opened or closed. Never use screen, keyboard, mouse or run_action for WhatsApp.",
          {"op": _enum("check", "summary", "refresh", "sent", "send", "react", "later", "decisions", "why",
                       "poll", "unanswered", "chat", "delete", "edit", "open", "close", "stop", "links"),
           "group": STR, "groups": STR,
           "to": STR,
           "text": STR, "style": _enum("funny", "contextual"), "language": _enum("english", "hindi"),
           "from_clipboard": BOOL, "emoji": STR,
           "tag": STR, "old": STR, "new": STR, "in_minutes": NUM, "at": STR,
           "do": _enum("list", "cancel", "send_missed", "mute", "unmute", "pin", "unpin", "archive", "unarchive",
                       "read", "unread"), "hours": NUM, "which": STR, "words": STR,
           "about": _enum("poll", "question")}, ["op"]),
    _tool("browser", "The user's real Chrome. Pages open in tabs Jarvis opens itself; op result (and the web tool's "
          "search) also work on the tab in front of Chrome, even one the user opened (YouTube results: 'play the "
          "second result' = op result n 2, which starts the video). The user's tabs are closed only by op close all. "
          "op open = a web page (url, e.g. github.com) or a Google search (query), in the profile they name "
          "(profile: Personal, Work, Study …; leave out for their default); 'open Chrome (in Work)' with no site "
          "named = op open with NO url and NO query (a plain Chrome window; never add google.com); a Jarvis tab "
          "already on that site is "
          "re-used (Gmail's All Mail goes to the same Gmail tab), new_tab=true only when they ask for a new tab; "
          "op read = the text of the page "
          "Jarvis opened (elements=true: its numbered links, buttons and fields: [12] button \"Send\"); op tabs = "
          "every open tab, named by profile; op profiles = their profiles; op history = pages they visited, newest "
          "first (query = words of the title or address, e.g. meet.google.com for 'the latest Meet I joined': then op "
          "open that address in the profile shown in [ ]; use it instead of opening the History page unless they ask "
          "to SEE it: url chrome://history); a profile is only ever one of op profiles' names: never a label read off "
          "the screen (Chrome calls some accounts School or Work by itself); op close_tab (target = the site, e.g. "
          "youtube or x.com, or words of the tab's title; all=true for every tab that fits) closes those tabs in any "
          "profile, the user's too, and checks they are gone: use it for 'close YouTube', 'close the Gmail tab'; "
          "op close = close the tabs Jarvis opened; "
          "'close my Work profile' / 'close Chrome in Work' = op close, all=true, profile (every tab of it, one by "
          "one, so its window closes). "
          "op use (tab = words of the title or address of one of the user's open tabs: meet, gmail) = work in "
          "that tab: the steps below then act on it (a call's chat, a doc they have open). "
          "Acting on the page, one step at a time: op result (n: 1 = first result, -1 = last; the fast way for "
          "'open the first result'); op click (target = the item number from read elements, or words from its label; "
          "or mark = a box number from look; or x, y "
          "page pixels from look); op type (target or mark, text = what to type: their words, or your own writing "
          "when they asked you to write it; submit = press Enter); op key (key: any key or shortcut, e.g. Enter, "
          "Delete, Ctrl+A, Shift+Tab); op scroll (direction); op back; op look = a screenshot "
          "with numbered boxes. Recipes (a task that worked, replayed with no model): op recipe_save (name) right "
          "after a task the user wants remembered; op recipe_run (name); op recipes; op recipe_forget (name); if a "
          "run stops at a step, finish it step by step. Order: result or read elements first; if a step says NO "
          "CHANGE or the element isn't in the list, use look and click a box or point; never repeat a step that "
          "didn't work. A click on Send, "
          "Pay, Buy, Delete … asks the user first. For a web app installed as an app (WhatsApp), use apps.",
          {"op": _enum("open", "read", "tabs", "profiles", "history", "close", "close_tab", "use", "result", "click",
                       "type",
                       "key", "scroll", "back", "look", "recipe_save", "recipe_run", "recipes",
                       "recipe_forget"),
           "name": STR, "url": STR, "query": STR, "profile": STR, "elements": BOOL, "n": NUM, "target": STR,
           "mark": NUM,
           "x": NUM, "y": NUM, "text": STR, "submit": BOOL, "key": STR, "direction": _enum("up", "down"),
           "new_tab": BOOL, "all": BOOL, "tab": STR},
          ["op"]),
    _tool("routine", "Routines and system services: op briefing (the morning briefing), op wrapup (the evening "
          "wrap-up), op scene_save (name, steps = instant commands like 'do not disturb on, go to workspace 3, open "
          "obsidian'), op scene_run (name), op scene_list, op scene_delete (name); op status (Jarvis's own "
          "status report), op day (\"how long "
          "have I worked today?\": Jarvis tracks today's work time (the Work Chrome profile), study time and the "
          "daily work limit itself; what = study for study only, what = week for each of the last 7 days, day = "
          "yesterday or a weekday for that one day of the last 7; never guess from uptime), op backup (back up "
          "Jarvis's data now), op tasks (what runs in the background), op cancel_task (kind: research or backup; "
          "empty = all). Files in the user's home folder (never hidden folders): op find_files (name = words of the "
          "file name, type = pdf/document/spreadsheet/presentation/image/video/audio/archive/installer, days, where "
          "= downloads/documents/desktop/pictures/music/videos/home), op open_file (n = number from the last "
          "find_files, or path, or name), op recent_files (days; \"what did I work on today?\"), op disk_space "
          "(where; \"what's taking up space?\"), op duplicates (where; never deletes), op organize_downloads (sorts "
          "Downloads' loose files into type folders; asks the user first; undo puts them back). Changing a file "
          "(chosen like open_file): op trash_file (to the Trash; undo brings it back), op delete_file (deleted for "
          "good, no undo: only when the user says delete for good or permanently). Several files go in ONE call, "
          "never one call per file: all = true for every file the last find_files listed, or pick = '1, 3'. "
          "Jarvis asks the user once by itself, so when they already told you to delete, call the tool at once "
          "and ask nothing first. Op move_file (to = folder), "
          "op rename_file (new_name), op create_file (name, where, text; folder=true for a folder), op convert_file "
          "(to = pdf/docx/png/mp3 …; a copy next to it), op summarize_file (gives you its text: summarize it). "
          "System admin through run_action (find_action shows the args): sys.updates, sys.update and sys.install / "
          "sys.remove (open a terminal; the user types the password), sys.packages, docker.status / start / stop, "
          "git.status (\"did I push my project?\"), system.security (defensive check), system.ports (port = a "
          "number, or empty for all: which program listens there; \"what's on port 5173?\", never a web search). "
          "Also through run_action: "
          "inbox.all (\"who messaged me anywhere?\": WhatsApp, Gmail and other apps in one line), study.quiz (n/path/"
          "name, or nothing for the document open in front: gives you its text; quiz them ONE question at a time, "
          "wait for each answer, say whether it is right and why, keep score), study.deadline_add (text with its "
          "day), study.deadlines (days), study.deadline_remove (text), worktime.snooze (20 more minutes), "
          "worktime.today_off, study.today_off (no study reminders until midnight: when the user won't study "
          "today; never start a focus session to quiet them, F321), worktime.put_away / worktime.reopen (the "
          "work tabs), focus.start (minutes) / "
          "focus.stop / focus.status (a focus session: Jarvis holds everything but urgent things), studymode.start "
          "(minutes, or until as a clock time such as 16:00) / studymode.stop (reason: the user's reason, when "
          "given) / "
          "studymode.status / studymode.break "
          "(minutes) / studymode.allow (the window in front counts as study, a site for good, in study mode or "
          "not; use it only when the user says what is in "
          "front is for study, a lecture or a class so it counts, never for a remark about what is on the screen "
          "(F312), never offer to pause it) / studymode.not_study (the window in "
          "front is not study, for good; when the user says it isn't study) / studymode.reopen (study mode: focus "
          "plus warnings when the user drifts from study, then the distraction put away; always stoppable), "
          "jarvis.setting (key "
          "worktime.limit_minutes, value), localmodel.status / load (name) / unload / "
          "speed (LM Studio).",
          {"op": _enum("briefing", "wrapup", "scene_save", "scene_run", "scene_list", "scene_delete",
                       "status", "day", "backup", "tasks", "cancel_task", "find_files", "open_file", "recent_files",
                       "disk_space", "duplicates", "organize_downloads", "trash_file", "delete_file", "move_file",
                       "rename_file",
                       "create_file", "convert_file", "summarize_file"), "name": STR, "steps": STR, "kind": STR,
           "type": STR, "where": STR, "days": NUM, "n": NUM, "path": STR, "to": STR, "new_name": STR, "text": STR,
           "folder": BOOL, "what": _enum("work", "study", "week"), "day": STR, "pick": STR, "all": BOOL},
          ["op"]),
    _tool("memory", "Long-term memory of what the user asked you to remember (facts, preferences, dated events). "
          "op save (text = what to remember, in their words) only when they ask you to remember or note something; "
          "op recall (text = about what; leave out for everything) when the snapshot's remembered lines don't "
          "answer; op forget (text = words of the memory). A newer fact about the same thing replaces the old one. "
          "op notes (text = words) searches the user's own note files (Markdown, text) and gives you the lines.",
          {"op": _enum("save", "recall", "forget", "notes"), "text": STR}, ["op"]),
    _tool("web", "Skills for web pages (try these before driving a page step by step): op search = search ANY "
          "website: site = its address as you know it (x.com for Twitter/X, youtube.com, reddit.com, amazon.in …), "
          "query = the words, url = optional, the site's search address with {q} for the words when you know it "
          "(https://x.com/search?q={q}); Jarvis remembers it, else uses the site's own search box. To sort or filter "
          "results, click the site's own sort after searching; op page (site gmail name inbox/unread/sent/starred/"
          "drafts/scheduled/spam/all/label <name>, read back; site calendar "
          "name today/week/agenda, read back; site drive name recent/home); op play (query = the song or video "
          "by name, site music = YouTube Music, the default, or youtube) finds it, opens it and starts it: use it "
          "for every 'play <name>'; op youtube on the video already open (action "
          "speed/seek/at/pause/play/skip_ad/captions, value; it also works on a YouTube Music tab); "
          "op call in the open call (action join = press Join on "
          "the open Meet page and check it: use it for every join, never a click, and say you joined only when it says "
          "so; mute/unmute/camera_off/camera_on/leave/admit/hand/end_all; leave = 'leave / end the meet (for me)'; "
          "end_all only when the user says 'for everyone' or 'for all'); a call's chat: browser op use (tab: meet) "
          "and read it, then type in it; op mail opens ONE "
          "Gmail mail and "
          "gives you its sender, date, subject and text "
          "(query = words of its sender or subject, e.g. 'Coding Club'; or n = its number in the list): use it "
          "whenever they ask to open, read or check a mail, then tell them what it says and asks. op compose (to, "
          "subject, body: write the mail for them in their voice) fills Gmail's compose window and gives the draft "
          "back: read it to them and ask whether to send; a change = op compose again with every field; op send_mail "
          "(to, subject) only after they say send (Jarvis asks too); 'keep it as a draft' = do nothing more. op "
          "mail_rule (mode never/always/forget, query = words of the sender or subject) when they say which mails "
          "to never or always tell them about. Mail lists are already sorted: routine mail is only counted, never "
          "list it. profile = a Chrome "
          "profile name. Shopping is search, sort and open only: "
          "never add to cart, buy or pay. op research (question) = deep research in the background (search, read the "
          "top pages, a sourced report; Jarvis says when it is ready), only when asked to research something "
          "thoroughly; op reports = the saved reports.",
          {"op": _enum("search", "page", "play", "youtube", "call", "research", "reports", "mail", "compose",
                       "send_mail", "mail_rule"), "question": STR, "site": STR, "query": STR, "url": STR, "name": STR,
           "profile": STR, "action": STR, "value": NUM, "n": NUM, "to": STR, "subject": STR, "body": STR,
           "mode": STR}, ["op"]),
    _tool("screen_share", "Share the screen in the call that is open in Chrome (Meet, Zoom, Teams, Discord): op start "
          "(for now ONLY the entire screen can be shared: surface screen; a window or a tab is switched off, so say "
          "so instead of trying; monitor: 'second' or a name; audio: with sound; instead: replace the current "
          "share), op stop, op status "
          "(am I sharing?), op check (what could stop sharing from working). Starting always asks the user first. "
          "While it runs say NOTHING about clicking or steps; when op start is done say only 'Screen sharing "
          "started, sir.' (op stop: 'Screen sharing stopped, sir.').",
          {"op": _enum("start", "stop", "status", "check"), "surface": _enum("screen"),
           "monitor": STR, "audio": BOOL, "instead": BOOL}, ["op"]),
    _tool("coding_agent", "Coding agents (Claude Code, Codex) the user works with, each in its own terminal window. "
          "op list (what each is doing); op read (what one said last: report it briefly in your own words); op "
          "show (bring it on screen); op start = a NEW session for a NEW task: project = the project's name as they "
          "said it (Jarvis finds the folder itself: never search for it first; leave it out when the job has no "
          "project, such as looking at the system's logs: it then works in their home folder), task = the first "
          "prompt in their words, ONLY when they said what the agent should do (opening a project is not a task: "
          "leave it out), agent = claude code / codex or leave out, workspace = a number when they say where to "
          "show it ('WP2', 'WS 2', 'workspace two' all mean workspace 2, never a project; 'empty' for an empty or free "
          "workspace or window: Jarvis picks one); op answer (choice = the user's pick, as said, for an agent "
          "that waits with choices: never pick yourself); op "
          "prompt (text = their words for an agent that runs, as said; never write the prompt yourself, but "
          "words that point back, like 'check this issue', mean their earlier message: send it with them); op stop "
          "(interrupt its step); op close (only a job Jarvis started); op talk (talk mode: their words go straight "
          "to it; off = true ends it). agent = claude code / codex or its name; hint = words of its folder or name, "
          "or the number the user picked when Jarvis asked \"which one?\" with numbers (\"2\"). Start and prompt "
          "are shown or read back to the user first; say nothing more until Jarvis reports. An "
          "agent waiting for the user is asking THEM: tell them its question and choices, then op answer with "
          "their pick. Plain 'Claude' is "
          "the Claude Desktop app: for it, agent = claude desktop with op read (what its open chat shows) or op "
          "prompt (text typed into it and sent; read back first), also for 'the agent on my screen' when Claude "
          "Desktop is in front. op copy (text = what to put on the PC's clipboard, e.g. the prompt, for the user "
          "to paste themselves).",
          {"op": _enum("list", "read", "show", "start", "prompt", "answer", "stop", "close", "talk", "copy"),
           "agent": STR,
           "hint": STR, "project": STR, "task": STR, "text": STR, "off": BOOL, "workspace": STR, "choice": STR},
          ["op"]),
    _tool("escalate", "Hand a hard request (maths, code, an assignment, long analysis, step-by-step) to a "
          "stronger model. Give the whole task in your own words; after calling it, say nothing more.",
          {"task": STR, "why": STR}, ["task"]),
]
