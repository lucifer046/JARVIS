# memory.md — Memory and context

Covers conversation context, long-term memory (D14), history. Proactive suggestions, emotion and research are in localbrain.md §3.

| Layer | What | Store | Notes |
|---|---|---|---|
| Working context | Haiku process conversation | claude process (~25 k token rollover with carried summary, fresh start after idle — D53) | "start fresh" restarts; brain is disposable, state isn't |
| Conversation context | what the conversation is about: last turns, intent, targets, pending question, topic words | RAM (`conversation_context.py`, never persisted) | feeds transcript repair + proactive |
| **Long-term memory** | facts/preferences from "remember this", stable ids | **SQLite + FTS5** (`memory.db`), atomic writes + backup | delete-one / clear-all / list in UI; recalled facts injected as a short block per turn; **local only** |
| Learned aliases & recipes | answers to "which one?", replayable browser runs | private store (`learning`), keyed by role+name | self-healing |
| Vocabulary | apps, windows, bookmarks, projects, profiles, screen names | built at runtime (never stored with personal data in code) | feeds STT `keyterms` + repair |
| History | turns for UI | local, **redacted/optional** (Auren's plaintext history flagged) | retention setting |
| Machine profile | installed apps, paths, hardware | cached, redacted in prompt | refreshed on change |
**Location:** all of the above live in `~/.jarvis/data/` (never the project folder) and survive deleting/reinstalling the project — see [data-and-persistence.md](data-and-persistence.md).
Import: one-time `jarvis import-kayra` from Kayra's `data/` (read-only).
Privacy: nothing in memory is sent to cloud except the recalled block for the current turn; `memory off` control word.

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
