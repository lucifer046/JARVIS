# AI-first control: the AI decides, code gives abilities, safety and shortcuts (D331)

**Status:** built 2026-12-21 (BUGS F493 to F501); the real-browser checks are in updates/v1/v1.47.md.

Owner's request, 2026-12-21: "why are the things hard coded? AI can decide which key should be pressed … I don't
want my entire Jarvis to be hard coded." Planned from the 2026-12-20 and 12-21 logs (BUGS F493 to F501).

## The rule this plan follows
- **The AI decides** what to click, which key to press, what to type, where to search and how to do a task.
- **Code gives it general abilities** (open any address, read a page's elements, click, type, keys, scroll, look,
  the screen agent for any app), **safety** (the gate, its questions and countdown, private windows) and
  **shortcuts** that make a common thing fast. A shortcut may never be the only way: when it doesn't know a
  site or a case, the AI does it with the general abilities.
- **Safety stays in code.** The AI reads web pages and screenshots, which can carry text written to trick it; a
  limit the AI could switch off would be no limit.
- **Done means checked.** An action that closes, opens or sends checks that it happened; a key press says it
  can't confirm the result.

## Part C — closing things, and "done" only when it is true (F496, F497)
1. `ui.close` (actions/builtin.py): closes Jarvis's own web UI window (the control panel), found by its own Chrome
   (`--user-data-dir` = paths.ui_chrome_dir) or its address; "close the control panel" in the fast path too.
2. `browser.close_tab` (actions/web_skills.py): closes browser tabs by site or by words of the title, any tab
   in any profile (not only Jarvis's own), through Open Browser Use; several matches = Jarvis asks which; checks
   that the tab is gone. The brain's tool: browser op close_tab (target = site or title words).
3. Every close checks its result: still there = failed ("YouTube is still open").
4. `input.keys` result names the window in front and says it doesn't confirm what happened; the brain prompt says
   never to report closed, sent or done from a key press alone, and to close a tab with op close_tab.
5. The log line of a key press says which keys and the window in front (typed text stays hidden).

## Part E — "open the first result" picks the right tab (F494)
1. `browser.result` uses the tab Jarvis opened in the last 90 s when there is one, else the tab in front.
2. Chrome's own pages (chrome://, about:blank, the New Tab page) are never the results tab.

## Part D — searching any site, decided by the AI (F498; built 2026-12-21)
1. `web.search` takes any site: a known name, a domain ("x.com"), or words ("twitter").
2. Order: a learned search address for that site → a search address the AI gives (`url` with `{q}`) → the site's
   own search box (open the site, find the box, type, Enter) → only then a Google search limited to the site
   (`site:x.com claude`), and the result says so.
3. Jarvis learns: after a search through the search box it reads the address the site shows; if the words are in
   it, the pattern is saved in `~/.jarvis/data/search_patterns.json` and the next search there is one step.
4. The fixed `SEARCH` table goes, with no seeds: the brain knows the common sites' search addresses and gives them
   once, or the site's box teaches it. Sorting goes to the AI (it clicks the site's own sort), `SORT` goes. The
   instant rules for "search X on <site>" go too (they had their own twelve-site list).
6. The page agent presses any key or shortcut (it knew seven).
5. The brain prompt: "search Y on X" = search Y inside X, never a Google search of the sentence; "and open it" =
   then op result.

## Part A — API keys in the web UI (F493, F495)
1. The Groq key's label: "Groq (hearing: Hindi and Hinglish, WhatsApp voice notes)".
2. Key health (core/config.py): a refusal (401/403) from Groq or AssemblyAI marks the key bad with a reason, in
   `~/.jarvis/data/key_health.json` (never the key); a working call or a saved key clears it.
3. Saving a key checks it (one cheap request); each row has a Test button (`check_secret` command).
4. The chip: set / not set / not working, and the reason on one line.
5. While the Groq key is marked bad, hearing doesn't ask Groq.

## Part B — the screen agent in any app (F499, F500, F501)
1. Keys: any key or shortcut, except a blocklist that always asks (Super+…, Alt+F4, Ctrl+Q, Ctrl+W,
   Ctrl+Shift+Q, Ctrl+Alt+Delete/BackSpace).
2. Typing: the AI may write the text (code, a reply) when the goal asks it to write; it goes through the gate's
   countdown, never into a private window, never passwords, card numbers or codes.
3. A `replace` step: select all, then paste, for editors.
4. After typing, the next look checks the text is there once.
5. Writing tasks: 20 steps and 180 s, Sonnet looks first. Clicking tasks keep 8 steps and 60 s.
6. A click by words that finds nothing falls back to the screen agent.
7. The wrong message "wanted to type words you didn't say" for a refused key is fixed.

## Tests
- pytest: only for logic that needs no browser (blocklist, learned pattern from an address, key health record,
  tab choice). Tests replaced by this change are removed (the fixed site list, the key allowlist).
- Real checks in the owner's own Chrome, through the running Jarvis (`python run.py do …` / voice): search on a
  site not on any list, open the first result, close a tab by site, open and close the control panel, the screen
  agent writing into an editor. Results go in the v1.47 update log.
