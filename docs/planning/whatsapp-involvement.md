# WhatsApp involvement: the AI decides, code keeps the hard limits (v1.49, D336)

**Status:** built 2026-12-21 on the branch `feat/terminal-loop` ([v1.49](../../updates/v1/v1.49.md)); your live day in Auto not run yet.

The owner's request, 2026-12-21 (in short): Jarvis holds back too much in the groups. It doesn't reply by itself to
messages that need a reply, it barely takes part in general chat, and its replies come minutes late. "Reduce the
limitations and make it more free"; "use AI for most of the things so that things are classified better"; "remove the
unnecessary code".

What the log of 12-20 and 12-21 showed: the sorter called 216 new messages "fyi", 37 "can answer", 9 "needs you",
and about 17 replies or reactions went out. Its brief leaned to silence ("a wrong reply is worse than none", "reply
where the owner would, not more", "chatter between others needs nothing"). Code holds then kept back what it did
write: any chat member's name in a reply (33 log lines), the owner having written in that chat in the last 5 minutes
(the 5 to 6 minute delays measured that day), a number or link not in the facts file. A chat was checked only after
60 s of quiet (2 minutes when busy). Join in's own model call and its limits had been paused since D324 and were
dead code.

## The rule

The AI makes every judgement about a message: whether to reply, react, ask the owner or stay quiet; who it is for;
what to say; whether it is safe and right to send. Code notices new messages, keeps the hard limits, sends, and keeps
the reasons. Nothing else in Jarvis changes; the whole test suite passes before and after.

## Part 1: one decision per message, with a reason

- Each group gets an **involvement** (Settings › WhatsApp, per group), replacing the Join in switch:
  - **Quiet:** only what is for the owner.
  - **Normal:** also what is for the whole group (questions to everyone, @all, requests to the council).
  - **Active:** also general chat, the way a friend in the group joins in.
  An old file's Join in on becomes Active, off becomes Normal. It applies in every mode (in Draft the replies are
  offered; in Auto they go within the limits).
- The sorter's brief (SORT_SYSTEM) is rewritten from "stay quiet unless sure" to "act as this group's member at the
  chosen involvement": answer what is for the owner or the group, wish, thank, acknowledge, keep a conversation the
  owner is in going; never answer a question meant for one other person, never decide money or real decisions.
- Every new message gets a decision and a one-line reason (`reason`), "fyi" and "ignore" included. The model reads
  the whole conversation, the owner's own lines and their times, and decides whether the owner is in the middle of
  it.

## Part 2: one AI check before a reply goes out by itself

- `whatsapp_auto.review(group, item)`: one short request (the WhatsApp model) with the chat and the reply: does it
  answer the right person, state nothing that isn't in the chat or the facts, read like the owner, and stay out of
  politics, religion and offensive talk? "ok" sends it; anything else keeps it as a draft for the owner, with the
  reason. Claude unavailable: the reply waits as a draft (never sent unchecked).
- It replaces three code rules: the name check (F484 `misnamed`), the link-or-number check, and the 5-minute hold
  after the owner wrote there (now a 1-minute backstop: `OWNER_HERE_MIN`).
- Party politics stays a code backstop too (`PARTY_POLITICS`, on the message and the reply).

## Part 3: speed

- A chat is checked 20 s after it goes quiet (`realtime.settle_s`, was 60; the owner's file is moved to 20), a busy
  one after 1 minute (`BUSY_MAX_S`, was 2). Sends keep the typing pace (D330).

## Part 4: learning what the owner wants

- `whatsapp_learn` keeps two more kinds of example (on this computer only, 0600):
  - **missed:** a message the sorter left alone (fyi or ignore) that the owner then answered themself (their line
    quotes it);
  - **too much:** a reply Jarvis sent by itself that the owner took back ("undo that", delete).
- The newest few of each go into every sorting request, as examples of the owner's involvement.

## Part 5: seeing why

- Every decision is kept for two days with its reason (`whatsapp_notes`, in memory and in
  `~/.jarvis/data/whatsapp/decisions.json`, 0600); the log gets one line per group with the counts only (no names,
  no words), and each auto send logs how long after the message it went.
- Claude's `whatsapp` tool gets `op why` (group and/or person): what Jarvis decided about those messages and why, and
  today's totals (new, replied, reacted, drafted, held and the reasons).

## Part 6: removed

- `services/whatsapp_join.py`'s own model call and limits (`consider`, `safe_words`, topics, heads-ups, its
  counters), `add_join_in`, the `join` item flag, `join_send` and its setting, `JOIN_CONFIDENCE`/`AUTO_CONFIDENCE`
  and the commented-out D324 code, F484's `misnamed`/`hold`, the link-or-number rule.

## Part 7: measured before it goes live

- `python usertests/whatsapp_replay.py --run --repeat 1` on the 10 saved chats (32 moments), before and after;
  the numbers go in the update log.

## What stays code

The hourly limit and its ten-minute share, quiet hours, only the confirmed groups, never the announcements group,
the owner's rules for people, money and real decisions to the owner ("most" importance), the safety level, undo,
messages older than 48 hours, the reply length.
