# Browser upgrade: what to take from Auren (planned)

Status: **planned 2026-11-21**, not started. Nothing here is built yet. Groups A and B fix open bugs (F78, F79,
F93, F94) and close a safety gap, so they come first, in line with AGENTS.md §0. Group C adds new abilities and
needs a BUILD-ORDER slot and a decision number.

## Why
Today's live browser tests left eight open bugs (F78, F79, F81–F83, F93–F95). Auren (`~/Documents/Auren`,
`src/auren/hands/browser.py`, `hands/obu.py`, `tools.py`) drives the same Chrome through the same Open Browser Use
(OBU) extension and doesn't have most of them. It isn't smarter. It handles a few small things carefully.

Where Jarvis is already ahead (keep as it is): screenshots and the L3 look, the screen agent, recipes, site skills,
screen share, and **real CDP mouse clicks**. Auren clicks with `element.click()` from a page script, which has no
user gesture, so Meet's share button and file choosers ignore it. Jarvis should not copy that.

**A correction to D145:** D145 removed Jarvis's pinned refs on the belief that Auren doesn't pin. Auren does pin.
It clicks by number or label words for ordinary clicks, but when it has to ask the user first, it marks that exact
element (`pin()`, `browser.py:377`) and clicks the marked element after the "yes". It refuses if the page or the
label changed (`tools.py:799-822`). Item A1 brings that back for confirmed actions only, so D145's simple clicks
stay.

## Group A — safety and today's bugs (do first)

### A1. Pin the element when Jarvis asks
- **Gap:** after D145 the click is resolved again when it runs. If the page is read again between the question and
  the "yes", item 12 can be a different element from the one the user approved.
- **Auren:** for a risky label it records the page (`page()`: browser, tab, URL, title) and pins the element with a
  random nonce (`data-auren-pin`). After the yes, `check()` makes sure it's the same page and the pinned element
  still has the same label, then clicks the pin (`tools.py:799-822`, `_same_page` at `tools.py:709`).
- **Jarvis change:** only when `_click_risk` returns `"always"` (Send, Pay, Delete …): when the question is asked,
  resolve `target` to its `backendDOMNodeId` and store it with the tab, the URL and the label in the action's args.
  When it runs, check the tab, the URL and the live label of that node (`page.same_name`), then click that node.
  A mismatch means "the page changed: I'll read it again and ask again". Ordinary clicks keep D145's way.
- **Files:** `jarvis/actions/browser_agent.py` (`_click_risk`, `_click`), `jarvis/browser/page.py`.
- **Test:** a risky click is asked, the page is re-read so the numbers shift, then "yes": the original node is
  clicked, or the click is refused if its label changed. An ordinary click is unchanged.
- **Docs:** decisions (a new D, changes D145), browser.md §5, safety.md.

### A2. Ask before pressing Enter in anything except a search box
- **Gap:** `browser.type` with `submit` has risk `change`, which doesn't ask at the `task` level (`policy.py:81`).
  So typing plus Enter in a comment box, a chat or a form sends or posts without asking.
- **Auren:** `field_of()` (`browser.py:419`) tells a search box apart by its type, role, name, id, aria-label,
  placeholder and form (`search`, `query`, `find`, `name=q`). Submitting a search runs at once; submitting any other
  field asks first and pins the field (`tools.py:825-858`).
- **Jarvis change:** a `risk_of` for `browser.type`: `"always"` when `submit` is set and the field isn't a search
  box. Read the field's attributes with `DOM.describeNode`, as `act.secret_field` already does. Pin the field as
  in A1.
- **Files:** `jarvis/actions/browser_agent.py`, `jarvis/browser/act.py` (an `is_search(...)` beside
  `secret_field`).
- **Test:** Enter in a Google search box runs at once; Enter in a comment box or a chat box asks first.

### A3. Use the right profile (fixes F79)
- **Gap:** with no profile named, `profiles.default()` always takes the `browser.profile` setting (Personal).
- **Auren:** it stays in the profile its current tab is in (`_state["link"]`). When nothing is open, it takes
  Chrome's own last-used profile from `Local State` → `profile.last_used` (`obu.py:504`), and prefers a connected
  profile over one that would need launching (`choose`, `obu.py:517`).
- **Jarvis change:** order for a request with no profile named: (1) the profile of Jarvis's current tab, (2) a
  connected profile, Chrome's last-used one first, (3) `browser.profile`. After a failed open in profile X, say so
  instead of quietly switching to another profile.
- **Files:** `jarvis/actions/browser.py` (`profile_for`), `jarvis/browser/profiles.py` (`default`, a
  `last_used()` read of `Local State`).
- **Test:** open in Work, then "open my email" uses Work; with no tab open and Chrome's last used = Work, Work.

### A4. No blank windows (helps F78, F94)
- **Gap:** when Chrome is running but a profile's extension isn't connected yet, `obu.ensure` launches a window at
  once. After it connects, `open-tab` runs straight away. That gives the "About" page, a blank window, and "no tab
  id" right after profiles reopen.
- **Auren:** if the browser is running, it first waits up to 3 s for the extension to reconnect, because it often
  comes back with a new socket (`browser.py:103`). Only then does it open a window. After a fresh start it waits
  1.5 s (0.5 s otherwise) before using it, so Chrome can finish restoring its windows (`browser.py:115`).
- **Jarvis change:** the same two waits in `obu.ensure`. F94's cleanup (close an `about:blank` tab that a failed
  open left behind) goes here too.
- **Files:** `jarvis/browser/obu.py` (`ensure`, `open_tab`).
- **Test:** an extension that reconnects within 2 s: no window is launched. A fresh launch: `open-tab` runs only
  after the settle wait.

## Group B — fewer wrong clicks

### B1. Tell buttons with the same name apart
- **Gap:** `page.snapshot` merges duplicate links only. Five "More actions" buttons (one per row) look the same, and
  label matching presses the first row's.
- **Auren:** for identical labels it walks up from the element to the first ancestor that holds other text, and
  adds that text's first line: "More actions (Week 3)" (`_READ_JS`, `browser.py:215`).
- **Jarvis change:** in `snapshot`, for repeated `(role, name)`, add the nearest row, list item or cell name from
  the AX tree (the parent chain is in `nodes`) to the label.
- **Files:** `jarvis/browser/page.py`.
- **Test:** three rows with "Delete": labels say "Delete (Report.pdf)" …, and "delete report" picks the right one.

### B2. Keep new-tab links in Jarvis's tab
- **Gap:** a link with `target=_blank` opens a new tab Jarvis doesn't track, so the next read still reads the old
  tab.
- **Auren:** for such a link (not a download) it navigates its own tab to the link's address instead
  (`browser.py:344`).
- **Jarvis change:** in `_click`, if the target node is an `<a target=_blank>` with an `href`, navigate Jarvis's
  tab to it (`obu.navigate`) instead of clicking.
- **Files:** `jarvis/actions/browser_agent.py`, `jarvis/browser/act.py`.
- **Test:** a `_blank` link: the same tab moves to its address; no new tab.

### B3. Touch the owner's own tabs less (helps F93, F75, F76)
- **Auren:** it uses only `name-session`, `open-tab`, `cdp`, `finalize-tabs` and `info`, and never attaches to the
  user's tabs. That's why Chrome's "debugging" bar and the extension's cursor never stay there.
- **Jarvis change:** screen share and "click on this tab" must attach to the owner's tab. Attach only for the step,
  and release it straight after (`turn-ended` on that tab only). `jarvis doctor` checks and reports OBU's WebMCP
  setting (`OPEN_BROWSER_USE_WEBMCP_ENABLED`); with it off, OBU's scripts stop loading in every tab (F95).
- **Files:** `jarvis/browser/share.py`, `jarvis/actions/browser.py`, `jarvis/cli.py` (doctor).

## Group C — new abilities (needs a BUILD-ORDER slot and a D-number)

### C1. Downloads
- **Auren:** `browser_click(expect_download=True)` reads the profile's download folder from `Preferences`
  (`download.default_directory`, else `~/Downloads`), snapshots it, and waits up to 60 s for a new file with no
  `.crdownload` / `.part` beside it. It returns the path, or says Chrome is probably showing its own
  "allow multiple downloads" popup (`browser.py:514-546`). `recent_downloads(minutes)` lists recent files.
- **Jarvis:** an `expect_download` argument on `browser.click`, and a `browser.downloads` read action.

### C2. Bookmarks
- **Auren:** reads the profile's `Bookmarks` JSON; `browser_open("bookmark:<folder/name>")` opens one; long tokens
  in URLs are hidden in output (`browser.py:473-512`).
- **Jarvis:** `browser.open` accepts `bookmark:` words ("open my timetable bookmark"), from the chosen profile.

### C3. Check a message before Send
- **Auren (full access only):** before a Send click it checks that the message box still holds exactly what was
  typed (`value_of`, `browser.py:393`). It also checks the button belongs to that box, with no other text field in
  the smallest part of the page around both (`same_box`, `browser.py:401`).
- **Jarvis:** use the same two checks at the `free` level, in place of the question, for a Send right after Jarvis
  typed the user's own words.

## Not taken
- Script clicks (`element.click()`): Jarvis's real clicks are better (Meet, file choosers).
- Other browsers (Brave, Helium, Edge, Vivaldi): only worth it if the owner uses them.
- Auren's socket-to-profile matching by instance id: Jarvis uses OBU's `profiles` list, which works here.

## Done when
- Group A: A1–A4 built with tests; F79 fixed; F78 and F94 no longer seen in a live open of the Work profile;
  `uv run pytest` and `uv run ruff check .` pass; BUGS.md, decisions.md, browser.md and safety.md updated.
- Group B: B1–B3 with tests; F93 checked live after the WebMCP switch.
- Group C: after the owner picks it in BUILD-ORDER.
