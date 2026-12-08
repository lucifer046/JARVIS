"""Names Jarvis should hear right: your vocabulary, the cloud keyterms, and sound-alike repair.

vocab.txt (~/.jarvis/config/vocab.txt) is your list of names: contacts, chats, apps, files.
- Before recognition they go to the cloud engine as keyterms (stt.md layer L2).
- After recognition, `repair()` fixes a misheard name when it SOUNDS like exactly one vocabulary
  name (D54): "Reka Verma IKT" -> "Rekha Verma IIKT". Kayra's rules are kept so repair never
  invents things: same first letter only, a tie is left alone, and short/common words are never
  turned into names (Kayra bug B6: "on", "well" became targets).
"""

import json
import re
from difflib import SequenceMatcher

from jarvis.core import config, paths

DEFAULT_VOCAB = """# Names Jarvis should hear correctly: one per line (contacts, WhatsApp chats, apps, files, places).
# The most important ones first: only the first 100 are sent to the cloud engine.
Jarvis
Chrome
Hyprland
Omarchy
WhatsApp
Gmail
LM Studio
Obsidian
Spotify
YouTube
Claude
Groq
"""
# Words that are commands or everyday English: never replaced by a name, whatever they sound like.
COMMON = set("""a an the and or but to of in on at for from by with without into onto off up down out over
it its this that these those is are was be been am i you he she we they me my your our their them him her
open close show hide go move put set turn mute unmute play pause stop next previous back start end cancel
yes no okay ok sure please thanks thank hello hi hey what when where who why how which can could would should
will do does did done send read write call text message email mail search find new tab window workspace
volume brightness up down left right full screen screenshot timer remind me time now today tomorrow
more less louder quieter again repeat undo that wrong said say first last latest one two three four five
six seven eight nine ten all other both chat group file folder page result share sharing meet camera mic
""".split())
# F305 (12-03: "REST API" heard as "Parashat API"): the technical words of study questions, sent last (after your
# names) so both engines know them; they are the first to be cut when the list is full
STUDY_TERMS = ["API", "REST API", "GraphQL", "JSON", "HTTP", "SQL", "Flask", "Vue", "JavaScript", "Python",
               "RNN", "LSTM", "CNN", "transformer", "BLEU", "gradient descent", "loss function", "validation loss",
               "training loss", "overfitting", "regression", "PYQ", "NPTEL", "quiz", "assignment", "algorithm"]
MIN_SCORE = 0.82  # how alike (0..1) a heard phrase must sound to a name before it is replaced
TIE_MARGIN = 0.03  # two names this close in score = ambiguous = leave it alone


def vocab_file():
    """~/.jarvis/config/vocab.txt (created with a starter list on first use)."""
    return paths.folder("config") / "vocab.txt"


def vocabulary() -> list[str]:
    """Your names, in your order (most important first)."""
    file = vocab_file()
    if not file.exists():
        paths.write_text_atomic(file, DEFAULT_VOCAB)
    lines = (line.strip() for line in file.read_text(encoding="utf-8").splitlines())
    return list(dict.fromkeys(line for line in lines if line and not line.startswith("#")))


def save_vocabulary(names: list[str]) -> None:
    """Write your names back to vocab.txt (order kept, duplicates dropped), keeping the explanation at the top."""
    header = "".join(line + "\n" for line in DEFAULT_VOCAB.splitlines() if line.startswith("#"))
    unique = list(dict.fromkeys(n.strip() for n in names if n.strip()))
    paths.write_text_atomic(vocab_file(), header + "".join(f"{n}\n" for n in unique))


def study_terms() -> list[str]:
    """The study words: your own (worktime.study_words, e.g. your course names) then STUDY_TERMS (F305)."""
    own = [str(w) for w in config.get("worktime.study_words") or []]
    return list(dict.fromkeys(own + STUDY_TERMS))


def keyterms(limit: int = 100, extra: list[str] | tuple = ()) -> list[str]:
    """The names sent to the cloud engine before you speak (max 100).

    Ranking (D54): the assistant's own name when you renamed it (v1.42), then names you corrected (most
    corrected, then most recent), then the rest in
    your vocab.txt order, then `extra` (names other parts of Jarvis know, e.g. your WhatsApp groups: F1), then the
    study words (F305), so they are the first to be cut.
    A corrected name you later removed from vocab.txt is not sent.
    TODO(v1.23): names visible in the focused window or tab go first of all.
    """
    names = vocabulary()
    known = {n.lower(): n for n in names}
    counts: dict[str, list] = {}  # name -> [times corrected, position of the latest correction]
    file = paths.folder("data") / "corrections.jsonl"
    lines = file.read_text(encoding="utf-8").splitlines() if file.exists() else []
    for position, line in enumerate(lines):
        try:
            meant = str(json.loads(line).get("meant", "")).lower()
        except (json.JSONDecodeError, AttributeError):
            continue  # a damaged line never stops listening
        if meant in known:
            counts.setdefault(meant, [0, 0])
            counts[meant] = [counts[meant][0] + 1, position]
    corrected = [known[n] for n in sorted(counts, key=lambda n: counts[n], reverse=True)]
    # v1.42 (D274): the assistant's own name first of all, so "hi Friday" is heard as a name, not "fry day"
    own = [config.assistant_name()] if config.assistant_name() != config.NAME_DEFAULT else []
    return list(dict.fromkeys(own + corrected + names + [n for n in extra if n] + study_terms()))[:limit]


def sound_key(text: str) -> str:
    """A rough 'how it sounds' spelling: Rekha/Reka -> mg, IIKT/IKT -> ikt, Kayra/Kira -> kr.

    Lowercase letters only; similar sounds merged (ph=f, c/q=k, z=s, v=w, aspirated bh/dh/gh/kh -> b/d/g/k,
    common in Indian names); vowels after the first letter dropped; doubled letters collapsed.
    """
    text = re.sub(r"[^a-z]", "", text.lower())
    for old, new in (("ph", "f"), ("ck", "k"), ("bh", "b"), ("dh", "d"), ("gh", "g"), ("kh", "k"),
                     ("th", "t"), ("sh", "s"), ("c", "k"), ("q", "k"), ("z", "s"), ("v", "w"), ("x", "ks")):
        text = text.replace(old, new)
    if not text:
        return ""
    head, tail = text[0], re.sub(r"[aeiouyh]", "", text[1:])
    return re.sub(r"(.)\1+", r"\1", head + tail)


def _score(heard: str, name: str) -> float:
    """How alike two phrases sound (0..1): mostly by sound key, partly by plain letters."""
    by_sound = SequenceMatcher(None, sound_key(heard), sound_key(name)).ratio()
    by_letters = SequenceMatcher(None, re.sub(r"\W", "", heard.lower()), re.sub(r"\W", "", name.lower())).ratio()
    return 0.7 * by_sound + 0.3 * by_letters


def _common(word: str) -> bool:
    """An everyday word, also as a contraction ("what's", "it'll" -> "what", "it")."""
    word = word.lower()
    return word in COMMON or word.split("'")[0] in COMMON


def _contains(phrase: list[str], name: str) -> bool:
    """Do the phrase's words already include the name's words, in order (any capitals)?"""
    said, wanted = [w.lower() for w in phrase], name.lower().split()
    return any(said[i:i + len(wanted)] == wanted for i in range(len(said) - len(wanted) + 1))


SPELLED = re.compile(r"(?<!\S)(?:[a-z][.,]?(?:\s*apostrophe\s*|\s+|$)){3,}", re.I)  # "d o n apostrophe t"


def join_spelled(text: str) -> str:
    """Letters spelled out one by one become the word: "it's d o n t" -> "it's dont", "d o n apostrophe t" ->
    "don't". F28 (11-20 22:46): spelled corrections of a dictated WhatsApp message were not understood. Three
    letters or more, so "a I" or "I a" in a sentence stay as they are."""
    def word(found: re.Match) -> str:
        spelled = found.group(0)
        tail = " " if spelled[-1:].isspace() else ""
        return re.sub(r"\s*apostrophe\s*", "'", spelled.strip(), flags=re.I).replace(" ", "") + tail
    return SPELLED.sub(word, text)


def repair(text: str, vocab: list[str], unsure_words: set[str] | None = None) -> tuple[str, list[tuple[str, str]]]:
    """Replace misheard names with vocabulary names. Returns (new text, [(heard, name), …]).

    unsure_words: words the engine marked low-confidence. If given (cloud), a phrase is only
    repaired when it contains one of them; if None (local engine, no confidence), any phrase may be.
    """
    words = join_spelled(text).split()
    clean = [re.sub(r"[^\w.'-]", "", w).strip(".") for w in words]
    candidates = []  # (score, start, end, name)
    for name in vocab:
        size = len(name.split())
        for width in {size - 1, size, size + 1} - {0}:  # engines merge or split words ("ITMBS", "meet up")
            for start in range(len(words) - width + 1):
                phrase = clean[start:start + width]
                heard = " ".join(phrase)
                if not heard or heard.lower() == name.lower() or heard.lower().replace(" ", "") == name.lower():
                    continue
                if all(_common(w) or len(w) <= 2 for w in phrase):
                    continue  # B6: short or everyday words are never names (F20: "what's" became WhatsApp)
                if any(_common(w) for w in phrase) and width > 1:
                    continue  # don't swallow command words into a name ("open reka" is not a name)
                if _contains(phrase, name):
                    continue  # F20: the name is already said; "Jarvis check" became "Jarvis" and lost "check"
                if unsure_words is not None and not any(w.lower() in unsure_words for w in phrase):
                    continue  # the cloud was confident about these words: trust it
                if sound_key(heard)[:1] != sound_key(name)[:1]:
                    continue  # Kayra rule: a different first sound is never corrected
                score = _score(heard, name)
                if score >= MIN_SCORE:
                    candidates.append((score, start, start + width, name))

    # best first; skip overlaps and ties (two names fitting equally well = ask, don't guess)
    candidates.sort(reverse=True)
    chosen, used = [], set()
    for score, start, end, name in candidates:
        span = set(range(start, end))
        if span & used:
            continue
        rivals = [c for c in candidates if c[3] != name and c[1] < end and start < c[2] and score - c[0] < TIE_MARGIN]
        if rivals:
            used |= span
            continue
        chosen.append((start, end, name))
        used |= span
    changes = []
    for start, end, name in sorted(chosen, reverse=True):
        changes.append((" ".join(words[start:end]), name))
        trailing = re.sub(r"^.*?([.,!?]*)$", r"\1", words[end - 1])  # keep the punctuation that followed
        words[start:end] = [name + trailing]
    return " ".join(words), list(reversed(changes))
