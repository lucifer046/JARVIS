# Screen share: ask tab / window / screen, and answer Chrome's box locally (D147, F97, F98)

Status: **built 2026-11-21** (log: [updates/v1/v1.30.md](../../updates/v1/v1.30.md)); live test pending.

## Why
- The owner wants sharing to work the way it does on Omarchy by hand: choose a tab, a window or the entire
  screen, then it goes. Today Jarvis never asks: with no choice named it shares the entire screen.
- 5 of 6 shares failed on 2026-11-21 15:51–15:57 (F97). The system picker was answered, but Chrome's own box
  with the **Share** button opens *inside* the call's window, and Jarvis only answers boxes that open as new
  windows. The screen agent used to click it, but it is off because `privacy.screen_to_cloud = never` (the owner's
  choice, kept).
- "Stop everything" didn't stop a running share (F98).

## Goals
1. No choice named ("share my screen", "turn on my screen share") → Jarvis asks "Your entire screen, a window, or
   a tab?". The answer continues the share. A named choice ("entire screen", "this tab", "the LM Studio window")
   goes straight to the yes/no question.
2. Window: by app name as today; "a window" alone → "Which window?" naming the open windows.
3. Tab: "this tab" / "my tab" = the Chrome tab the owner used most recently that isn't the call; "the YouTube
   tab" = by title or address. The yes/no question names it.
4. Chrome's box is answered on this computer: OCR of the call's window (tesseract, nothing leaves the PC), a real
   pointer click on the tab's title (tab share), then on **Share** (the word on the same line as **Cancel**).
5. If no step can answer it: say "Click Share in Chrome's box" at once and keep watching until the budget ends.
6. "Stop everything" ends a share attempt within one tick.

## Non-goals / anti-goals
- No cloud pictures for this: the screen agent stays off while the owner's setting is "never".
- Never a guess between two windows or two tabs: ask.
- No blind Enter (H1): clicks land only on words read in the call's own window.

## Approaches
1. **Local OCR + real pointer (chosen):** works for all three surfaces, respects the privacy setting, reuses
   `hands/screen.py` and the existing pointer clicks. Cost ~0.6–1 s per read.
2. Enter on the call window when the page loses focus: fast, but can't choose a tab, and Enter's target in
   Chrome's box isn't certain.
3. Chrome launch flags (`--auto-select-desktop-capture-source`): skips the box but is fixed per Chrome start
   and changes the owner's system; not per request.

## What's left to the builder
- Exact OCR anchors are checked in the live test (the box's wording on this Chrome).
