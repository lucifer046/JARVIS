# Phone app: Settings (plan, 2026-11-25, approved by the owner the same day)

The owner (2026-11-25): "Some of Jarvis's settings should be there in the phone … a settings button … WhatsApp
controls, brain control … most of the major and advanced settings should be there in mobile phone also."
This plan says what the phone's Settings will hold, how it is built, what stays PC-only, and how it is tested.
**Approved 2026-11-25** with approach A and these answers to §6: (1) the safety level may be changed from the phone
**with the owner's fingerprint** (a signed change, like a signed yes); (2) Advanced holds every non-protected
setting; (3) Settings is built first, as v1.32 part 1.

## 1. Why, and what "done" looks like

- **Why:** today the phone can talk, type, see the reply and approve with a fingerprint, but every setting
  (voice, brain, WhatsApp, safety level …) needs the PC's web UI. Away from the desk, Jarvis can't be tuned.
- **Done:** a Settings button opens a Settings screen on the phone. It changes the same settings the web UI's
  Settings page does (plus the advanced ones), in the app's own look, and a change made on the PC shows on
  the phone at once (and the other way round).
- **Not a goal:** a second copy of every web page (Timeline, History, Memory lists …): those can come later,
  one by one, in v1.32.
- **Must never happen:** the phone becoming a way round the PC's safety (a stolen phone changing who may reach
  Jarvis, or reading API keys). See §5.

## 2. What exists today (from the code)

- The phone already may call `settings` (every setting and its choices) and `set` (change one), except
  protected keys: `safety.level` and every `phone.*` (`ipc/phone.py PHONE_OK`, `policy.protected`).
- Every setting change is published as a `setting` event; the phone already receives all events.
- Not reachable from the phone yet: the WhatsApp commands (`whatsapp_*`), the names list (`vocab`),
  hands-free on/off (`handsfree`), learned shortcuts (`learned`, `unlearn`), API keys (`set_secret`).
- The app has Home and Chat, a menu sheet (your initial, top left) and the top bar's bell. The app's look and
  controls (segmented switch, knob, card, chip) already match the web (D168).

## 3. Ways to build it (pick one; my pick is A)

| | How | Good | Not so good |
|---|---|---|---|
| **A. Native screens** *(recommended)* | Flutter screens in the app's own look, one per section, using `settings` / `set` and the WhatsApp commands. The **Advanced** section is drawn from a list of settings with their kinds (switch, number, choice, text) that the PC sends, so new settings appear there without an app update. | Thumb-sized, fast, works with the link's reconnects, same look as Home and Chat, the fingerprint is at hand for safety changes | The most work (about 6 screens) |
| B. The web UI's Settings page inside the app (a web view) | Open `jarvis.localhost`'s Settings in the app | Least work, always identical to the PC | Made for a mouse and a wide window; needs the web UI's login over the phone link; two different looks; the web UI is only on the PC's own address, not on the phone port |
| C. Everything generic | One screen built from the PC's settings list for every setting | Little phone code | Voice tiles with ▶, WhatsApp groups and lists become plain fields: hard to use |

A uses C's idea only for Advanced, where a plain list is fine.

## 4. What the phone's Settings will hold (approach A)

**Where:** a gear knob in the top bar (beside the bell), and "Settings" in the menu sheet. It opens a Settings
screen: a list of sections (icon, name, one line of what is set now). Tapping a section opens it; back returns.
Every change is saved at once (no Save button) and shows a small "Saved"; a change from the PC updates the
screen live.

```
┌ Settings ───────────────────────┐
│ ◉ Voice        Male 1 · 1.00×   │
│ ◉ Hearing      Groq first       │
│ ◉ Brain        Claude Haiku     │
│ ◉ WhatsApp     watching 4 groups│
│ ◉ Safety       Free             │
│ ◉ Routines     briefing 08:00   │
│ ◉ Look         Jarvis · dark    │
│ ◉ Advanced     38 settings      │
│ ◉ This phone   replies: phone   │
└─────────────────────────────────┘
```

*As built after D184 (2026-11-26):* the list is grouped under four headings, and the crowded Routines and Look
screens are split up. **Jarvis:** Voice, Hearing, Hands-free (hands-free listening and hand gestures), Brain.
**Your day:** Work and study, Speaking up, Routines. **Your PC:** WhatsApp, Safety and privacy (with the screen
pictures), Desktop character. **This phone:** This phone (with light or dark), Advanced. The list below is the
first plan (D175).

1. **Voice** — the 10 voices as tiles with ▶ to hear each on the phone or the PC; speed slider; quality
   (Fast / Balanced / Best); speak replies (out loud / text only); where replies play (phone / PC / both:
   today's switch, moved here too).
2. **Hearing** — speech engine; how you start talking (Super+Z / hands-free); **names Jarvis must hear right**
   (add, remove); hands-free on/off. *Needs `vocab` and `handsfree` on the phone's allowlist.*
3. **Brain** — model brains on/off; model (Haiku / Sonnet); effort; manner (Jarvis / plain); Sonnet on/off;
   pictures of your screen to Claude (ask / always / never); screen agent looks; "who can answer now" (which
   brains are up, read-only); memory on/off.
4. **WhatsApp** — the kill switch; watch my groups (on/off, how often); each group with its mode (off / ask
   me / reply by itself); limits for replies sent by themselves (length, quiet hours); always-ask topics and
   people; "sent today" list; **Check now**. *Needs the WhatsApp commands on the allowlist: read, mode,
   limits, periodic, check, sent. Not the test sends or "forget" (§5).*
5. **Safety** — the level (Ask / Task / Free) with what each means in one line; dry run on/off; undo the last
   action. *Changing the level from the phone is your decision (§6, question 1).*
6. **Routines** — morning briefing time, wrap-up time, proactive on/off, briefing mail/calendar; study reminder
   hour; hand gestures on/off.
7. **Look** — the desktop character (Jarvis, Owl, Panda, Penguin) and its size, bubble, calm, show in shares;
   the phone follows the character's colours (already); light / dark / system for the phone.
8. **Advanced** — every other setting, grouped by section (stt, brain, companion, browser, memory, notes,
   handsfree …), each with the right control: switch, number with its range, choice, or text. Built from a new
   `settings_schema` the PC sends (kind, choices, range and a one-line help per key, kept next to
   `config.DEFAULTS`). Protected keys are shown greyed with "change at the PC".
9. **This phone** — where replies play, the PC it is paired with and the link (Wi-Fi / Tailscale), forget this
   PC. (All of it exists; it moves here from the menu.)

**PC-only, shown on the phone as read-only with "change at the PC":** API keys (only "set" / "not set" is
ever shown, never a value), phone access and its folders (`phone.*`), pairing and removing phones, restart.

## 5. Safety rules for this feature

- The phone keeps calling the same commands with its origin `remote:<id>`; the server's allowlist and the
  protected keys are the only gate (as today). New allowlist entries are listed in §4 and nothing else.
- `phone.*` and API keys stay PC-only, whatever is chosen below.
- WhatsApp "forget" (deletes saved summaries) and test sends stay PC-only.
- Every change from the phone is logged with its origin, like the web UI's.

## 6. Questions for you (they change what gets built)

1. **Safety level from the phone:** today it is PC-only on purpose (a stolen phone could switch Jarvis to
   Free). My pick: allow it **with your fingerprint** (the same signed approval as a yes), so only your finger
   can change it. Or keep it PC-only (shown read-only).
2. **Advanced section:** all non-protected settings (about 40, including technical ones like timeouts and
   model URLs) — my pick — or only a curated short list?
3. **Build order:** this is part of v1.32 (Phone app, part 2). My pick: Settings first as v1.32 part 1, then the
   rest of v1.32 (Screen, Files, Quick buttons, alerts …) after, each with its own plan.

## 7. How it is tested

- **PC:** `tests/test_phone.py`: the new allowlist entries work with a phone origin; protected keys and API
  keys are refused; a signed safety-level change works and an unsigned one is refused (if question 1 is yes);
  `settings_schema` lists every key in `config.DEFAULTS` with a valid kind.
- **App:** `flutter test`: the Settings list, each section drawn from a fake PC, a change sends the right `set`,
  a `setting` event updates the screen, protected rows are read-only; `flutter analyze` clean.
- **By hand:** `python usertests/phone_app.py --build --install`, then on the phone: change the voice and hear
  it, switch a WhatsApp group's mode, change a setting on the PC and see it move on the phone.
- Docs in the same change: decisions.md (next D-number), phone-control.md, USER-MANUAL.md, BUILD-ORDER.md,
  and `updates/v1/v1.32.md`.

## 8. Also in this build (from 2026-11-25)

- The new app with the **fingerprint-only approvals at Free** (F166, D174, already written): built and installed
  with this change.
