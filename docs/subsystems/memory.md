# memory.md — Memory and context

Covers conversation context, long-term memory (D14), history. Proactive suggestions, emotion and research are in localbrain.md §3.

| Layer | What | Store | Notes |
|---|---|---|---|
| Working context | Haiku process conversation | claude process (~25 k token rollover with carried summary, fresh process after idle, the last 3 exchanges carried for an hour — D53, F310) | "start fresh" restarts; brain is disposable, state isn't |
| Conversation context | what the conversation is about: last turns, intent, targets, pending question, topic words | RAM (`conversation_context.py`, never persisted) | feeds transcript repair + proactive |
| **Long-term memory** | facts/preferences from "remember this", stable ids | **SQLite + FTS5** (`memory.db`), atomic writes + backup | delete-one / clear-all / list in UI; recalled facts injected as a short block per turn; **local only** |
| Learned aliases & recipes | answers to "which one?", replayable browser runs | private store (`learning`), keyed by role+name | self-healing |
| Vocabulary | apps, windows, bookmarks, projects, profiles, screen names | built at runtime (never stored with personal data in code) | feeds STT `keyterms` + repair |
| History | turns for UI | local, **redacted/optional** (Auren's plaintext history flagged) | retention setting |
| Machine profile | installed apps, paths, hardware | cached, redacted in prompt | refreshed on change |
**Location:** all of the above live in `~/.jarvis/data/` (never the project folder) and survive deleting/reinstalling the project — see [data-and-persistence.md](data-and-persistence.md).
Import: one-time `jarvis import-kayra` from Kayra's `data/` (read-only).
Privacy: nothing in memory is sent to cloud except the recalled block for the current turn; `memory off` control word.

## As built (v1.24, 2026-11-21, D137)
`jarvis/actions/memory.py` (not `services/`: the actions, the brain's recall and the web UI all need it, and only
the actions layer can be imported by all three) keeps `~/.jarvis/data/memory.db` (SQLite + FTS5). Saving only on
"remember …" (rule), the `memory` brain tool, or the Memory page. Types: event when a day is named (today,
tomorrow, weekdays, "25 November", "in 3 days", "next week" → valid until that day's end), preference for likes,
else fact. Supersede: same subject ("my roll number" before is/are) or similarity ≥ 0.85-0.88 replaces (old row
kept with `superseded_by`); a close match (≥ 0.60 fallback / 0.75 model) asks "replace … with …?" (risk loss).
Recall: meaning + keywords, recency and use; at most 5 lines (~300 tokens) in the brain turn's snapshot, nothing
for T0 commands; expired events are listed as Past. Embeddings: `jarvis/core/embed.py` runs all-MiniLM-L6-v2
(int8 ONNX, 23 MB, pinned; downloaded by `python setup.py` / `usertests/memory.py --model`) with a small WordPiece
tokenizer; until it is on disk, hashed character 3-grams of the content words are the fallback. Settings
`memory.enabled`, `memory.recall`. The Memory page lists, adds, edits and deletes (tabs Remembered / Past /
Replaced). No Kayra import: Kayra's `data/conversation.json` doesn't exist on this PC. Not built yet: the daily
summary row (comes with the evening wrap-up, v1.25), the `memory off` control word (the setting does it).

## Long-term memory model (approved 2026-11-12, D66)
| Aspect | Rule |
|---|---|
| Types | `fact` ("my roll number is …"), `preference` ("I like the male voice"), `event` ("exam on Friday"). Each row: id, type, text, created, last used, use count, source turn |
| Expiry | `event` rows carry `valid_until`, resolved to a date when saved ("Friday" → the actual date). Expired rows are not recalled and are listed under "past" in the UI instead of being deleted |
| Supersede | A new memory about the same subject replaces the old one (old row kept as `superseded_by`), so recall never returns two conflicting facts. Subject match is by embedding similarity above a threshold; a close-but-unsure match asks "replace … with …?" |
| Recall | FTS5 keyword match + embedding similarity, ranked with recency and use count; **at most 5 facts / ~300 tokens** in the per-turn block; nothing recalled for T0 commands |
| Embeddings | One small CPU sentence-embedding model (ONNX), shared with `semantic_match`; vectors stored in a table in `memory.db`. No vector database, no GPU |
| Saving | Only on an explicit trigger ("remember …") for now. Automatic extraction from conversation is not built: it stores wrong or private things silently |
| Follow-up target | The last resolved target (window, tab, file, chat) lives in conversation context (RAM) for "close it / same for the other one" (D65) |
| Learned fast path | Sentence → action pairs live in `learning.db` `fastpath`, not here (D49) |
| Daily summary | At the evening wrap-up, the day's turns are reduced to a few lines and stored as one `event` row, so "what did we do yesterday" works without keeping history in plaintext |
